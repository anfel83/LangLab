"""Bounded local statistical NLP calculations; no external model or network."""
import math
from collections import Counter, defaultdict
import numpy as np
from scipy import stats, linalg, special, optimize
from engine import Corpus, InputError, normalise


def require(ok, message):
    if not ok: raise InputError(message)


def array(x, ndim=1):
    try: a=np.asarray(x,dtype=float)
    except (ValueError,TypeError) as e: raise InputError('Enter a rectangular numeric array.') from e
    require(a.ndim==ndim and a.size and a.size<=40000 and np.all(np.isfinite(a)) and np.max(np.abs(a))<=1e12,'Invalid, empty or oversized numeric input.')
    return a


def corpus(p):
    return Corpus.from_request(p['corpus'])


def rows(name, columns, data): return {'name':name,'columns':columns,'rows':data}
def graph(name, x, y, kind='line'): return {'name':name,'x':list(x),'y':list(y),'kind':kind}
def result(formula, metrics, tables=(), charts=(), note='', **extra):
    return dict(formula=formula,metrics=metrics,tables=list(tables),charts=list(charts),note=note,**extra)


def probability(p):
    if p.get('source')=='corpus':
        c=corpus(p); a,b=(normalise(str(p.get(k,'')),c.fold) for k in ('a','b'))
        counts=Counter((x,y) for s in c.sentences for x,y in zip(s,s[1:]));n=sum(counts.values());na=sum(v for (x,y),v in counts.items() if x==a);nb=sum(v for (x,y),v in counts.items() if y==b);ab=counts[a,b]
    else:
        n,na,nb,ab=[p.get(k) for k in ('n','a_count','b_count','joint')]
    require(all(type(v)==int for v in (n,na,nb,ab)) and n>0 and 0<=na<=n and 0<=nb<=n and max(0,na+nb-n)<=ab<=min(na,nb),'Counts do not form a valid contingency table.')
    pa,pb,pab=na/n,nb/n,ab/n
    return result('P(A,B)=nAB/N; P(B|A)=nAB/nA; P(A|B)=nAB/nB',{'P(A)':pa,'P(B)':pb,'P(A,B)':pab,'P(B|A)':ab/na if na else None,'P(A|B)':ab/nb if nb else None,'P(A∪B)':pa+pb-pab,'P(A)P(B)':pa*pb},[rows('Contingency table',['','B','not B'],[['A',ab,na-ab],['not A',nb-ab,n-na-nb+ab]])],note='Corpus events are adjacent token positions within segments. Empirical equality is not a statistical test of independence.')


def distribution(p):
    name=p.get('distribution','empirical'); v=p.get('parameters',{})
    if name=='empirical':
        if p.get('source')=='corpus':
            c=corpus(p); x=np.array([len(s) for s in c.sentences],dtype=float)
        else: x=array(p.get('values'))
        vals,counts=np.unique(x,return_counts=True); probs=counts/len(x)
        return result('μ=Σxp(x); Var(X)=Σp(x)(x−μ)²',{'N':len(x),'Mean':x.mean(),'Variance (population)':x.var(),'Sample variance':x.var(ddof=1) if len(x)>1 else None,'SD':x.std()},[rows('Empirical distribution',['x','count','PMF','CDF'],list(zip(vals,counts,probs,np.cumsum(probs))))],[graph('PMF',vals,probs,'bar'),graph('CDF',vals,np.cumsum(probs))])
    if name in ('categorical','multinomial','dirichlet'):
        vals=array(v.get('probabilities') if name!='dirichlet' else v.get('alpha')); require(len(vals)<=100,'Too many categories.')
        if name=='dirichlet':
            require(np.all(vals>0),'Dirichlet α must be positive.'); total=vals.sum(); mean=vals/total;var=mean*(1-mean)/(total+1)
        else:
            require(np.all(vals>=0) and np.isclose(vals.sum(),1,rtol=0,atol=1e-10),'Probabilities must sum to one.'); n=v.get('n',1) if name=='multinomial' else 1;require(type(n)==int and 1<=n<=100000,'Invalid trials.');mean=n*vals;var=n*vals*(1-vals)
        return result('Category-wise expectation and variance',{},[rows(name,['Category','Mean','Variance'],[(i+1,m,d) for i,(m,d) in enumerate(zip(mean,var))])],[graph('Means',range(1,len(mean)+1),mean,'bar')],note='Joint multivariate distribution; chart displays marginal means, not a joint density.')
    require(name in ('bernoulli','binomial','normal','beta','student_t','poisson'),'Unknown distribution.')
    try:
        if name in ('bernoulli','binomial'):
            q=float(v['p']);n=v.get('n',1) if name=='binomial' else 1;require(0<=q<=1 and type(n)==int and 1<=n<=1000,'Invalid trials or probability.');d=stats.binom(n,q);x=np.arange(n+1);discrete=True
        elif name=='poisson':
            mu=float(v['mu']);require(0<mu<=1000,'Poisson mean must be positive and ≤1000.');d=stats.poisson(mu);x=np.arange(int(d.ppf(.999))+1);discrete=True
        else:
            discrete=False
            if name=='normal':
                mu,sigma=float(v['mu']),float(v['sigma']);require(sigma>0,'σ must be positive.');d=stats.norm(mu,sigma)
            elif name=='beta':
                a,b=float(v['a']),float(v['b']);require(a>0 and b>0,'Beta shapes must be positive.');d=stats.beta(a,b)
            else:
                df=float(v['df']);require(df>0,'Degrees of freedom must be positive.');d=stats.t(df)
            x=np.linspace(d.ppf(.005),d.ppf(.995),101)
    except (KeyError,TypeError,ValueError,OverflowError) as e: raise InputError('Invalid distribution parameters.') from e
    y=d.pmf(x) if discrete else d.pdf(x);cdf=d.cdf(x)
    return result('PMF or PDF; F(x)=P(X≤x)',{'Mean':d.mean(),'Variance':d.var()},[rows('Distribution',['x','PMF' if discrete else 'PDF','CDF'],list(zip(x,y,cdf)))],[graph('PMF' if discrete else 'Density',x,y,'bar' if discrete else 'line'),graph('CDF',x,cdf)],note='Continuous PDF height is not a probability. Continuous plots cover central 99%; Poisson plot covers at least 99.9%.')


def matrix(p):
    a=array(p.get('A'),2);m,n=a.shape;require(max(m,n)<=50,'Matrix dimensions limited to 50.');op=p.get('operation','svd'); tables=[];metrics={};charts=[];extra={};note=''
    def mat(name,z):
        z=np.atleast_2d(z);return rows(name,[str(i+1) for i in range(z.shape[1])],z.tolist())
    if op in ('rref','inverse','solve'):
        aug=a.copy()
        if op=='inverse':require(m==n,'Inverse requires square matrix.');aug=np.column_stack([a,np.eye(n)])
        if op=='solve':
            b=array(p.get('b'));require(len(b)==m,'b must match rows.');aug=np.column_stack([a,b])
        steps=[];r=0;tol=max(a.shape)*np.finfo(float).eps*max(1,np.linalg.norm(a,ord=np.inf));piv=[]
        for j in range(n):
            if r==m:break
            i=r+int(np.argmax(np.abs(aug[r:,j])))
            if abs(aug[i,j])<=tol:continue
            if i!=r:aug[[r,i]]=aug[[i,r]];steps.append(f'Swap R{r+1}, R{i+1}')
            div=aug[r,j];aug[r]/=div;steps.append(f'R{r+1} ← R{r+1} / {div:.8g}')
            for i in range(m):
                if i!=r and abs(aug[i,j])>tol:
                    f=aug[i,j];aug[i]-=f*aug[r];steps.append(f'R{i+1} ← R{i+1} − ({f:.8g}) R{r+1}')
            piv.append(j+1);r+=1
        metrics={'Rank':r};tables=[mat('Reduced row echelon form',aug),rows('Row operations',['Step'],[[s] for s in steps])];extra={'pivots':piv}
        if op=='inverse':require(r==n,'Matrix is singular; use pseudoinverse.');tables.append(mat('Inverse',aug[:,n:]))
        if op=='solve':
            w,res,rank,s=linalg.lstsq(a,b);error=np.linalg.norm(a@w-b);metrics.update({'Residual norm':error,'Exact solution status':'No exact solution' if not np.allclose(a@w,b,rtol=1e-8,atol=1e-10) else 'Unique' if rank==n else 'Infinitely many'});tables.append(mat('Least-squares minimum-norm solution',w[:,None]))
        formula='Elementary row operations; Ax=b'
    elif op=='lu':
        P,L,U=linalg.lu(a);tables=[mat('P',P),mat('L',L),mat('U',U)];metrics={'Reconstruction error':np.linalg.norm(a-P@L@U)};formula='A = P L U (SciPy permutation convention)'
    elif op=='eigen':
        require(m==n,'Eigenvalues require square matrix.');v,q=np.linalg.eig(a);fmt=lambda x: float(x.real) if abs(x.imag)<1e-12 else str(complex(x));tables=[rows('Eigenvalues and eigenvectors',['λ',*[f'v{i+1}' for i in range(n)]],[[fmt(v[i]),*[fmt(x) for x in q[:,i]]] for i in range(n)])];metrics={'Determinant':np.linalg.det(a),'Rank':np.linalg.matrix_rank(a)};formula='Av=λv; det(A−λI)=0';
        if m==n==2 and np.all(np.abs(q.imag)<1e-12):charts=[{'name':'Eigenvector directions (unit vectors)','kind':'vectors','x':q[0].real.tolist(),'y':q[1].real.tolist(),'labels':[f'λ={fmt(i)}' for i in v]}]
        note='Eigenvectors are unit normalised, up to scale and sign/phase.'
    elif op in ('multiply','add','subtract','dot','projection','norm'):
        if op=='norm':metrics={'Frobenius / vector L2 norm':np.linalg.norm(a),'Entrywise L1 norm':np.sum(abs(a)),'Rank':np.linalg.matrix_rank(a)};formula='||A||F = √Σaᵢⱼ²'
        else:
            b=array(p.get('B'),2)
            if op=='multiply':require(n==b.shape[0],'Inner dimensions must match.');z=a@b;formula='Cᵢⱼ=Σ AᵢₖBₖⱼ'
            elif op=='projection':require(m==b.shape[0],'Projection requires matching rows.');z=a@np.linalg.pinv(a)@b;formula='P=A A⁺ B'
            else:
                require(a.shape==b.shape,'Array dimensions must match.');z=a+b if op=='add' else a-b if op=='subtract' else np.array([[np.sum(a*b)]]);formula={'add':'A+B','subtract':'A−B','dot':'Σ Aᵢⱼ Bᵢⱼ'}[op]
            tables=[mat('Result',z)]
    else:
        require(op in ('svd','pinv'),'Unknown matrix operation.');u,s,v=np.linalg.svd(a,full_matrices=False);rank=int(np.linalg.matrix_rank(a));k=p.get('k',min(2,len(s)));require(type(k)==int and 1<=k<=len(s),'Invalid retained rank.');recon=(u[:,:k]*s[:k])@v[:k];pinv=np.linalg.pinv(a);metrics={'Rank':rank,'Condition number':s[0]/s[-1] if rank==min(m,n) else None,'Retained energy':sum(s[:k]**2)/sum(s**2) if sum(s**2)>0 else None,'Reconstruction error':np.linalg.norm(a-recon)};tables=[mat('U',u),mat('Σ',np.diag(s)),mat('Vᵀ',v),mat('Rank-k approximation',recon),mat('Pseudoinverse',pinv)];charts=[graph('Singular values',range(1,len(s)+1),s,'bar')];formula='A=UΣVᵀ; Aₖ=UₖΣₖVₖᵀ; A⁺=VΣ⁺Uᵀ';note='Retained energy is squared singular-value energy, not centred PCA variance.'
    return result(formula,metrics,tables,charts,note,**extra)


def regression(p):
    if p.get('source')=='corpus':
        c=corpus(p); X=np.array([[len(w)] for w in c.counts]);y=np.log10(list(c.counts.values()))
    else:X=array(p.get('X'),2);y=array(p.get('y'))
    require(len(X)==len(y) and 2<=len(y)<=10000 and X.shape[1]<=30,'Predictor and response sizes must match; at least two observations.')
    intercept=p.get('intercept',True);require(type(intercept)==bool,'Intercept must be boolean.');D=np.column_stack([np.ones(len(X)),X]) if intercept else X;w,_,rank,s=linalg.lstsq(D,y);pred=D@w;e=y-pred;sse=float(e@e);sst=float(np.sum((y-y.mean())**2));m=len(y)
    metrics={'N':m,'Rank':rank,'SSE':sse,'RMSE':math.sqrt(sse/m),'MAE':np.mean(abs(e)),'R² (centred)':1-sse/sst if sst>0 else None,'Gaussian σ MLE':math.sqrt(sse/m),'Gaussian log likelihood':-m/2*(math.log(2*math.pi*sse/m)+1) if sse>1e-25 else None}
    if p.get('weights') is not None:
        trial=array(p['weights']);require(len(trial)==D.shape[1],'Manual weights must match parameter count.');trial_pred=D@trial;metrics['Manual SSE']=np.sum((y-trial_pred)**2);metrics['Manual RMSE']=np.sqrt(np.mean((y-trial_pred)**2))
    else: trial_pred=None
    if X.shape[1]==1 and np.std(X[:,0])>0 and np.std(y)>0:metrics.update({'Pearson r':stats.pearsonr(X[:,0],y).statistic,'Spearman ρ':stats.spearmanr(X[:,0],y).statistic,'Sample covariance':np.cov(X[:,0],y,ddof=1)[0,1]})
    tables=[rows('Coefficients',['Parameter','Estimate'],[[('Intercept' if intercept and i==0 else f'x{i if intercept else i+1}'),v] for i,v in enumerate(w)]),rows('Predictions and residuals',['Observed','Predicted','Residual'],list(zip(y,pred,e)))]
    charts=[graph('Residuals',pred,e,'scatter')];
    if X.shape[1]==1:charts.insert(0,{'name':'Trial regression fit' if trial_pred is not None else 'Regression fit','x':X[:,0].tolist(),'y':y.tolist(),'fit':(trial_pred if trial_pred is not None else pred).tolist(),'kind':'fit'})
    return result('w=X⁺y; ŷ=Xw; e=y−ŷ; SSE=eᵀe',metrics,tables,charts,note=('Rank deficient: minimum-norm solution; coefficients not uniquely identified. ' if rank<D.shape[1] else '')+'In-sample descriptive fit. Centred R² may be negative without intercept. Gaussian MLE assumes independent equal-variance errors; perfect fit has no finite positive variance MLE.')


def optimise(p):
    X=array(p.get('X'),2);y=array(p.get('y'));require(len(X)==len(y) and X.shape[1]<=30,'Invalid predictor sizes.');D=np.column_stack([np.ones(len(y)),X]) if p.get('intercept',False) else X
    w=array(p.get('initial',[0.]*D.shape[1]));require(len(w)==D.shape[1],'Initial weights must match parameter count.');eta=float(p.get('rate',.02));steps=p.get('steps',20);require(0<eta<=10 and type(steps)==int and 1<=steps<=1000,'Invalid learning rate or steps.')
    hist=[];loss=[]
    for i in range(steps+1):
        e=D@w-y;E=float(e@e);g=2*D.T@e;require(np.isfinite(E) and E<1e100,'Gradient descent diverged; lower the learning rate or scale predictors.');loss.append(E);hist.append([i,E,float(np.linalg.norm(g)),*w]);
        if i<steps:w=w-eta*g
    exact=np.linalg.lstsq(D,y,rcond=None)[0];return result('E(w)=||Xw−y||²; ∇E=2Xᵀ(Xw−y); w←w−η∇E',{'Final SSE':loss[-1],'Optimal SSE':np.sum((D@exact-y)**2),'Gradient norm':hist[-1][2]},[rows('Iterations',['Step','SSE','Gradient norm',*[f'w{i}' for i in range(len(w))]],hist)],[graph('Loss by iteration',range(len(loss)),loss)],note='Batch gradient descent on sum of squared errors. Learning rate is not automatically scaled.')


def mle(p):
    name=p.get('distribution','bernoulli');x=array(p.get('values'));n=len(x)
    if name=='bernoulli':
        require(np.all((x==0)|(x==1)),'Bernoulli observations must be 0 or 1.');h=x.sum();t=n-h;prior=array(p.get('prior',[1,1]));require(len(prior)==2 and np.all(prior>=1),'Use two Beta prior shapes ≥1 for interior or boundary MAP.');ph=h/n;den=n+prior.sum()-2;mapv=(h+prior[0]-1)/den;grid=np.linspace(.001,.999,199);ll=special.xlogy(h,grid)+special.xlog1py(t,-grid);return result('ℓ(p)=h ln p+t ln(1−p); pMLE=h/n',{'MLE p':ph,'MAP p':mapv,'Log likelihood':special.xlogy(h,ph)+special.xlog1py(t,-ph)},charts=[graph('Log likelihood',grid,ll)],note='Beta prior; MAP is the posterior mode, not the posterior mean.')
    if name=='normal':
        mu=x.mean();sigma=x.std();require(sigma>0,'Constant sample: no finite positive-variance normal MLE.');grid=np.linspace(mu-3*sigma,mu+3*sigma,101);ll=-n*np.log(sigma*np.sqrt(2*np.pi))-np.array([np.sum((x-g)**2) for g in grid])/(2*sigma**2);return result('μMLE=Σx/n; σ²MLE=Σ(x−μ)²/n',{'μ':mu,'σ':sigma,'σ²':sigma**2,'Log likelihood':np.sum(stats.norm.logpdf(x,mu,sigma))},charts=[graph('Profile with σ fixed at MLE',grid,ll)])
    require(name=='categorical','Choose Bernoulli, normal or categorical.');vals,counts=np.unique(x,return_counts=True);probs=counts/n;return result('pMLE(i)=nᵢ/n',{'Log likelihood':np.sum(special.xlogy(counts,probs))},[rows('MLE probabilities',['Category','Count','Probability'],list(zip(vals,counts,probs)))],[graph('MLE probabilities',vals,probs,'bar')])

def semantics(p):
    c=corpus(p)
    size=p.get('vocabulary',50);window=p.get('window',3);k=p.get('k',2)
    require(type(size)==int and 2<=size<=1000 and type(window)==int and 1<=window<=10,'Vocabulary 2–1,000, window 1–10.')
    words=[w for w,_ in c.counts.most_common(size)];ids={w:i for i,w in enumerate(words)};n=len(words)
    vocabulary=[{'word':w,'count':c.counts[w]} for w in words]
    if p.get('vocabulary_only') is True:
        return {'vocabulary':vocabulary,'language':c.language,'tokenisation':c.report()['provenance']['tokenisation']}
    require(n>=2,'Need at least two words.')
    limit=p.get('neighbours',10);reduce=p.get('reduce',True)
    require(type(limit)==int and 1<=limit<=50,'Choose 1–50 neighbours.')
    require(type(reduce)==bool,'Choose whether to use reduced vectors.')
    mode=p.get('weighting','ppmi');query=p.get('query','')
    require(isinstance(query,str),'Enter a target word.')
    query=normalise(query.strip(),c.fold) or words[0]
    require(query in ids,'Target word not in retained vocabulary. Choose a suggestion or increase vocabulary (up to 1,000).')
    qi=ids[query];A=np.zeros((n,n));context_audit=[]
    if mode=='tfidf':
        docs=c.sentences;require(len(docs)<=5000,'TF-IDF limited to 5,000 segments.')
        raw=np.array([[count.get(w,0) for w in words] for count in map(Counter,docs)],dtype=float).T
        df=(raw>0).sum(axis=1);idf=np.log((1+len(docs))/(1+df))+1
        A=raw*idf[:,None];labels=[f'Segment {i+1}' for i in range(len(docs))]
        context_audit=rows('Target TF-IDF calculation',['Segment','Term count','Document frequency','Documents','IDF','TF-IDF'],[[label,raw[qi,j],df[qi],len(docs),idf[qi],A[qi,j]] for j,label in enumerate(labels)])
    else:
        require(mode in ('counts','pmi','ppmi'),'Choose counts, PMI, PPMI or TF-IDF.');labels=words
        for segment in c.sentences:
            for i,w in enumerate(segment):
                if w not in ids:continue
                for j in range(max(0,i-window),min(len(segment),i+window+1)):
                    if j!=i and segment[j] in ids:A[ids[w],ids[segment[j]]]+=1
        require(A.sum()>0,'No retained context events.');raw=A.copy()
        total=raw.sum();row_counts=raw.sum(axis=1);col_counts=raw.sum(axis=0)
        denom=row_counts[:,None]*col_counts[None,:];valid=raw>0
        pmi=np.zeros_like(raw);pmi[valid]=np.log2(raw[valid]*total/denom[valid])
        if mode=='pmi':A=pmi
        elif mode=='ppmi':A=np.maximum(pmi,0)
        context_audit=rows('Target context calculation',['Context','Joint count','Target marginal','Context marginal','Total events','PMI (bits)','PPMI (bits)','Selected weight'],[[w,raw[qi,j],row_counts[qi],col_counts[j],total,pmi[qi,j] if valid[qi,j] else None,max(0,pmi[qi,j]) if valid[qi,j] else 0,A[qi,j]] for j,w in enumerate(words)])
    u,s,v=np.linalg.svd(A,full_matrices=False)
    require(type(k)==int and 1<=k<=len(s),f'Choose SVD dimensions from 1 to {len(s)}.')
    reduced=u[:,:k]*s[:k];z=reduced if reduce else A
    q=z[qi];qnorm=np.linalg.norm(q);norms=np.linalg.norm(z,axis=1);dots=z@q;denom=norms*qnorm
    scores=np.divide(dots,denom,out=np.zeros(n),where=denom>0);scores=np.clip(scores,-1,1)
    order=sorted((i for i in range(n) if i!=qi and denom[i]>0),key=lambda i:(-scores[i],words[i]))
    selected=order[:limit];neighbours=[{'word':words[i],'count':c.counts[words[i]],'cosine':scores[i],'dot':dots[i],'target_norm':qnorm,'neighbour_norm':norms[i],'denominator':denom[i]} for i in selected]
    components=[f'SVD dimension {i+1}' for i in range(k)] if reduce else labels
    # Full per-coordinate audit of the highest ranked returned neighbour, including zero components.
    pair=None
    if selected:
        i=selected[0];pair={'word':words[i],'components':rows('Dot product components',['Dimension / context','Target coordinate','Neighbour coordinate','Product'],[[label,q[j],z[i,j],q[j]*z[i,j]] for j,label in enumerate(components)]),'dot':dots[i],'target_norm':qnorm,'neighbour_norm':norms[i],'denominator':denom[i],'cosine':scores[i]}
    charts=[graph('Singular values',range(1,len(s)+1),s,'bar')]
    if k>=2:charts.append({'name':'LSA semantic map','kind':'scatter','x':reduced[:,0].tolist(),'y':reduced[:,1].tolist(),'labels':words})
    else:charts.append({'name':'LSA semantic map (one dimension)','kind':'scatter','x':reduced[:,0].tolist(),'y':[0.0]*n,'labels':words})
    energy=np.sum(s**2)
    return result('PPMI=max(0, log₂(nwc N/(nw nc))); TF-IDF=tf·(ln((1+D)/(1+df))+1); Z=UₖΣₖ',{'Vocabulary':n,'Rank':int(np.count_nonzero(s > s[0]*max(A.shape)*np.finfo(s.dtype).eps)) if len(s) else 0,'Retained energy':np.sum(s[:k]**2)/energy if energy>0 else None},[rows('Weighted word-context / segment matrix (preview)',['Word',*labels[:20]],[[w,*A[i,:20]] for i,w in enumerate(words[:50])]),rows('Neighbours of '+query,['Word','Cosine'],[[words[i],scores[i]] for i in order])],charts,note='Counts exclude context outside the retained vocabulary. Unobserved PMI cells are represented as zero for the finite matrix; not a claim that PMI=0. TF-IDF uses corpus segments as documents. SVD axes have arbitrary signs. Map coordinates show the first two retained SVD dimensions, not cosine distances.',provenance=c.report()['provenance'],semantic_query={'word':query,'count':c.counts[query],'weighting':mode,'window':window,'dimensions':z.shape[1],'retained_dimensions':k,'reduced':reduce,'norm':qnorm,'neighbours':neighbours,'available_neighbours':len(order),'requested_neighbours':limit,'context_audit':context_audit,'pair':pair,'vocabulary':vocabulary,'warning':'The target vector is zero; cosine similarity is undefined. Try disabling reduction, changing weighting or choosing another word.' if qnorm==0 else ('No other nonzero vectors are available.' if not order else '')})


def pca(p,entry=None):
    if entry:
        c,models,parameters=entry;model=models[0];words=model.index_to_key[:min(150,len(model.index_to_key))];a=np.array([model[w] for w in words]);source=parameters.get('model_name','Corpus Word2Vec');provenance=c.report()['provenance']
    else:a=array(p.get('A'),2);words=[str(i+1) for i in range(len(a))];source='Manual matrix';provenance=None
    require(min(a.shape)>=2,'PCA needs at least two rows and columns.');
    if p.get('normalise',False):
        norm=np.linalg.norm(a,axis=1);require(np.all(norm>0),'Cannot normalise zero vectors.');a=a/norm[:,None]
    a=a-a.mean(axis=0);u,s,v=np.linalg.svd(a,full_matrices=False);energy=s*s;require(energy.sum()>0,'No variation.');var=energy/energy.sum();axes=p.get('axes',[1,2]);require(isinstance(axes,list) and len(axes)==2 and all(type(i)==int and 1<=i<=len(s) for i in axes) and axes[0]!=axes[1],'Choose two distinct available axes.');z=u*s;i,j=[x-1 for x in axes];return result('Xc=X−mean(X); Xc=UΣVᵀ; scores=UΣ; variance ratio=σ²/Σσ²',{'Source':source,'PC'+str(i+1):var[i],'PC'+str(j+1):var[j],'Retained variance':var[i]+var[j]},[rows('Component diagnostics',['PC','Singular value','Variance ratio'],[[i+1,x,var[i]] for i,x in enumerate(s)])],[graph('Explained variance',range(1,len(s)+1),var,'bar'),{'name':f'PC{axes[0]} vs PC{axes[1]}','kind':'scatter','x':z[:,i].tolist(),'y':z[:,j].tolist(),'labels':words}],note='Centred PCA on displayed sample, not the full model. Normalised vectors are optionally used before centring. Distances in 2D are not original cosine similarity.',provenance=provenance)


def edit(p):
    import regex
    a,b=[regex.findall(r'\X',str(p.get(k,''))) for k in ('a','b')];require(max(len(a),len(b))<=100,'Up to 100 graphemes per input.');d=np.zeros((len(a)+1,len(b)+1),dtype=int);d[:,0]=np.arange(len(a)+1);d[0,:]=np.arange(len(b)+1);trans=p.get('transpose',False)
    for i,x in enumerate(a,1):
        for j,y in enumerate(b,1):
            d[i,j]=min(d[i-1,j]+1,d[i,j-1]+1,d[i-1,j-1]+(x!=y))
            if trans and i>1 and j>1 and a[i-1]==b[j-2] and a[i-2]==b[j-1]:d[i,j]=min(d[i,j],d[i-2,j-2]+1)
    return result('Dᵢⱼ=min(Dᵢ₋₁,ⱼ+1, Dᵢ,ⱼ₋₁+1, Dᵢ₋₁,ⱼ₋₁+[aᵢ≠bⱼ])',{'Distance':d[-1,-1]},[rows('Dynamic programming matrix',['','∅',*b],[[x,*r.tolist()] for x,r in zip(['∅',*a],d)])],note='Unit costs; Unicode grapheme clusters. '+('Adjacent transpositions use optimal string alignment (restricted Damerau–Levenshtein).' if trans else 'Levenshtein distance.'))


def classify(p):
    texts=p.get('texts');labels=p.get('labels');test=p.get('test');require(isinstance(texts,list) and isinstance(labels,list) and len(texts)==len(labels) and 2<=len(texts)<=500 and all(isinstance(t,str) and 0<len(t)<=10000 for t in texts) and all(isinstance(t,str) for t in labels) and isinstance(test,list) and 1<=len(test)<=100 and all(isinstance(t,str) and 0<len(t)<=10000 for t in test),'Supply labelled training texts and held-out texts.');classes=sorted(set(labels));require(2<=len(classes)<=20,'Need 2–20 classes.');settings=p.get('corpus',{});settings={k:settings[k] for k in ('language','mode','fold','strip_headers') if k in settings};settings['language']=p.get('language',settings.get('language','und'));settings['mode']=p.get('mode',settings.get('mode','unicode'));token=lambda t:Corpus.from_request({**settings,'text':t}).counts;train=[token(t) for t in texts];te=[token(t) for t in test];vocab=sorted(set().union(*train));require(len(vocab)<=5000,'Training vocabulary limited to 5,000.');X=np.array([[c.get(w,0) for w in vocab] for c in train],float);T=np.array([[c.get(w,0) for w in vocab] for c in te],float);Y=np.array([classes.index(c) for c in labels]);method=p.get('method','naive_bayes');alpha=float(p.get('alpha',1));require(alpha>0,'Positive smoothing/regularisation required.')
    if method=='naive_bayes':
        weights=np.array([X[Y==i].sum(axis=0)+alpha for i in range(len(classes))]);W=np.log(weights/weights.sum(axis=1)[:,None]);bias=np.log(np.bincount(Y)/len(Y));scores=T@W.T+bias;formula='log P(c)+Σ count(w) log P(w|c)';status='Closed-form multinomial Naive Bayes'
    else:
        require(method=='logistic','Choose naive_bayes or logistic.');require(X.shape[1]<=1500,'Logistic vocabulary limited to 1,500.');D=np.column_stack([np.ones(len(X)),X]);K=len(classes);hot=np.eye(K)[Y]
        def objective(v):
            w=v.reshape(D.shape[1],K);s=D@w;logp=s-special.logsumexp(s,axis=1,keepdims=True);loss=-np.sum(hot*logp)+alpha/2*np.sum(w[1:]**2);g=D.T@(np.exp(logp)-hot);g[1:]+=alpha*w[1:];return loss,g.ravel()
        opt=optimize.minimize(objective,np.zeros(D.shape[1]*K),jac=True,method='L-BFGS-B',options={'maxiter':200});w=opt.x.reshape(D.shape[1],K);bias=w[0];W=w[1:].T;scores=T@W.T+bias;formula='softmax(XW+b); cross-entropy + λ||W||²/2';status='Converged' if opt.success else 'Optimiser did not converge: '+str(opt.message)
    probs=np.exp(scores-special.logsumexp(scores,axis=1,keepdims=True));pred=[classes[i] for i in np.argmax(probs,axis=1)];tables=[rows('Predictions',['Text','Prediction',*classes],[[t,c,*v] for t,c,v in zip(test,pred,probs)]),rows('Class weights (first 50 terms)',['Term',*classes],[[w,*W[:,i]] for i,w in enumerate(vocab[:50])])];metrics={'Training documents':len(texts),'Vocabulary':len(vocab),'Status':status};gold=p.get('gold');
    if gold is not None:
        ev=evaluation({'gold':gold,'predicted':pred});metrics.update(ev['metrics']);tables+=ev['tables']
    return result(formula,metrics,tables,note='User supplies training and held-out data; unseen terms ignored. No automatic labels or sentiment dictionary. Do not mix train and test documents.')


def evaluation(p):
    gold=p.get('gold');pred=p.get('predicted');require(isinstance(gold,list) and isinstance(pred,list) and 0<len(gold)==len(pred)<=100000 and all(isinstance(v,str) for v in gold+pred),'Supply equal nonempty lists of label strings.');labels=sorted(set(gold+pred));require(len(labels)<=100,'Too many labels.');ids={v:i for i,v in enumerate(labels)};C=np.zeros((len(labels),len(labels)),int)
    for a,b in zip(gold,pred):C[ids[a],ids[b]]+=1
    table=[]
    for i,l in enumerate(labels):
        tp=int(C[i,i]);pr=tp/int(C[:,i].sum()) if C[:,i].sum() else 0;re=tp/int(C[i].sum()) if C[i].sum() else 0;table.append([l,pr,re,2*pr*re/(pr+re) if pr+re else 0,int(C[i].sum())])
    return result('precision=TP/(TP+FP); recall=TP/(TP+FN); F1=2PR/(P+R)',{'Accuracy':np.trace(C)/C.sum(),'Macro F1':np.mean([r[3] for r in table])},[rows('Confusion matrix (rows gold)',['Gold',*labels],[[l,*r] for l,r in zip(labels,C)]),rows('Per class',['Label','Precision','Recall','F1','Support'],table)],note='Undefined precision/recall set to zero; macro F1 includes labels present in either list.')


def hmm(p):
    states=p.get('states');obs=p.get('observations');vocab=p.get('symbols');require(all(isinstance(x,list) and x and all(isinstance(y,str) for y in x) for x in (states,obs,vocab)) and len(states)<=50 and len(obs)<=500 and len(set(states))==len(states) and len(set(vocab))==len(vocab),'Invalid state or observation lists.');s=array(p.get('start'));A=array(p.get('transition'),2);B=array(p.get('emission'),2);n=len(states);require(s.shape==(n,) and A.shape==(n,n) and B.shape==(n,len(vocab)) and np.all(s>=0) and np.all(A>=0) and np.all(B>=0) and np.isclose(s.sum(),1) and np.allclose(A.sum(1),1) and np.allclose(B.sum(1),1) and all(o in vocab for o in obs),'Invalid probability matrices or unknown observation.');idx=[vocab.index(o) for o in obs];log=lambda x:np.log(x,where=x>0,out=np.full_like(x,-np.inf));dp=[log(s)+log(B[:,idx[0]])];back=[]
    for o in idx[1:]:
        a=dp[-1][:,None]+log(A);back.append(np.argmax(a,axis=0));dp.append(np.max(a,axis=0)+log(B[:,o]))
    require(np.isfinite(dp[-1]).any(),'All paths impossible.');path=[int(np.argmax(dp[-1]))]
    for a in reversed(back):path.append(int(a[path[-1]]))
    path.reverse();return result('δₜ(j)=maxᵢ δₜ₋₁(i) aᵢⱼ bⱼ(oₜ)',{'Best log probability':max(dp[-1])},[rows('Viterbi path',['Observation','State'],list(zip(obs,[states[i] for i in path]))),rows('Log scores',['Observation',*states],[[o,*r] for o,r in zip(obs,dp)])],note='Manual HMM probabilities; this is not a pretrained POS tagger.')


def ngram(p):
    c=corpus(p);order=p.get('order',2);require(type(order)==int and 1<=order<=4,'Order 1–4.');method=p.get('method','interpolation');require(method in ('interpolation','additive','kneser_ney'),'Unknown smoothing.');require(len(c.sentences)>=2,'Need at least two segments.');split=max(1,int(len(c.sentences)*.8));train=c.sentences[:split];test=c.sentences[split:];vocab=set(w for s in train for w in s);V=len(vocab)+1;counts=[Counter() for _ in range(order+1)];hist=[Counter() for _ in counts];followers=[defaultdict(set) for _ in counts]
    for s in train:
        for i,w in enumerate(s):
            for k in range(1,min(order,i+1)+1):
                seq=tuple(s[i-k+1:i+1]);counts[k][seq]+=1;hist[k][seq[:-1]]+=1;followers[k][seq[:-1]].add(w)
    alpha=float(p.get('alpha',.5));discount=float(p.get('discount',.75));require(alpha>0 and 0<discount<1,'α>0 and discount in (0,1).');
    # Interpolated KN: lower orders use distinct left extensions. Add a uniform
    # unknown mass to the base so unseen test words have finite probability.
    if method=='kneser_ney' and order>1:
        for k in range(1,order):
            counts[k]=Counter(seq[1:] for seq in counts[k+1]);hist[k]=Counter();followers[k]=defaultdict(set)
            # Rebuild from distinct original (k+1)-grams, before higher order is replaced.
            for seq,n in counts[k].items():hist[k][seq[:-1]]+=n;followers[k][seq[:-1]].add(seq[-1])
    def prob(h,w):
        k=len(h)+1;n=hist[k][h];f=counts[k][h+(w,)]
        if k==1:return (f+alpha)/(n+alpha*V)
        if method=='additive':return (f+alpha)/(n+alpha*V)
        low=prob(h[1:],w)
        if not n:return low
        if method=='interpolation':return .7*f/n+.3*low
        return max(f-discount,0)/n+discount*len(followers[k][h])/n*low
    data=[]
    for s in test:
        mapped=[w if w in vocab else None for w in s]
        for i,w in enumerate(mapped):
            q=prob(tuple(mapped[max(0,i-order+1):i]),w);data.append([s[i],q,-math.log2(q)])
    mean=float(np.mean([r[2] for r in data]));return result('P(w|h) via '+method+'; PP=2^(mean surprisal)',{'Perplexity':2**mean,'Cross entropy (bits)':mean,'Test tokens':len(data),'Train segments':len(train),'Unknown rate':sum(r[0] not in vocab for r in data)/len(data)},[rows('Held-out probabilities',['Word','Probability','Surprisal'],data[:1000])],note='Ordered 80/20 segment split; no end-of-segment event; unknown tokens use uniform additive base. KN variant uses continuation counts with additive base, not modified KN.',provenance=c.report()['provenance'])


def annotation_eval(p):
    gold=p.get('gold');pred=p.get('predicted');require(isinstance(gold,list) and isinstance(pred,list) and 0<len(gold)==len(pred)<=100000 and all(isinstance(x,list) and len(x)==2 and type(x[0])==int and isinstance(x[1],str) for x in gold+pred),'Use equal lists of [head index, relation] pairs.');n=len(gold);return result('UAS=correct heads/N; LAS=correct heads and labels/N',{'UAS':sum(a[0]==b[0] for a,b in zip(gold,pred))/n,'LAS':sum(a==b for a,b in zip(gold,pred))/n,'Tokens':n},note='Inputs must share tokenisation and ordering. All supplied tokens counted; remove punctuation yourself if required.')


def bleu(p):
    import regex
    # Explicit whitespace tokenisation; caller can supply pre-segmented data.
    refs=p.get('references');hyps=p.get('hypotheses');require(isinstance(refs,list) and isinstance(hyps,list) and 0<len(refs)==len(hyps)<=1000 and all(isinstance(x,str) for x in refs+hyps),'Supply one reference per hypothesis.');order=p.get('order',4);require(type(order)==int and 1<=order<=4,'Order 1–4.');matches=[0]*order;totals=[0]*order;rlen=hlen=0
    for r,h in zip(refs,hyps):
        r,h=r.split(),h.split();rlen+=len(r);hlen+=len(h)
        for k in range(1,order+1):
            rc=Counter(tuple(r[i:i+k]) for i in range(len(r)-k+1));hc=Counter(tuple(h[i:i+k]) for i in range(len(h)-k+1));matches[k-1]+=sum((rc&hc).values());totals[k-1]+=sum(hc.values())
    require(hlen>0,'Empty hypotheses.');ps=[a/b if b else 0 for a,b in zip(matches,totals)];bp=min(1,math.exp(1-rlen/hlen));score=bp*math.exp(sum(math.log(x) for x in ps)/order) if all(ps) else 0;return result('BLEU=BP·exp(mean(log modified precision))',{'BLEU (0–1)':score,'Brevity penalty':bp},[rows('Clipped n-gram precision',['n','Matched','Total','Precision'],[[i+1,a,b,q] for i,(a,b,q) in enumerate(zip(matches,totals,ps))])],note='Corpus BLEU, single reference per hypothesis, whitespace tokens, no smoothing or effective-order adjustment.')


def uncertainty(p):
    if p.get('source')=='corpus':
        c=corpus(p);x=np.array([len(s) for s in c.sentences],float)
    else:x=array(p.get('values'))
    require(2<=len(x)<=10000,'Need 2–10,000 sampling units.');n=p.get('replicates',1000);seed=p.get('seed',42);require(type(n)==int and 100<=n<=5000 and type(seed)==int and 0<=seed<=2**32-1,'Replicates 100–5,000; nonnegative integer seed.');rng=np.random.default_rng(seed);means=np.array([rng.choice(x,size=len(x),replace=True).mean() for _ in range(n)]);lo,hi=np.quantile(means,[.025,.975]);counts,edges=np.histogram(means,bins=30);return result('Percentile bootstrap: resample units with replacement; 2.5% and 97.5% quantiles',{'Mean':x.mean(),'Lower 95%':lo,'Upper 95%':hi,'Bootstrap SE':means.std(ddof=1),'Replicates':n},charts=[graph('Bootstrap mean distribution',(edges[:-1]+edges[1:])/2,counts,'bar')],note='Assumes supplied units are independent and representative. Corpus mode resamples segments, not documents; use manual document-level summaries for dependent segments.')


def crossval(p):
    texts=p.get('texts');labels=p.get('labels');folds=p.get('folds',3);seed=p.get('seed',42)
    require(isinstance(texts,list) and isinstance(labels,list) and len(texts)==len(labels) and 4<=len(texts)<=150 and all(isinstance(t,str) for t in texts+labels) and type(folds)==int and 2<=folds<=10 and type(seed)==int and 0<=seed<=2**32-1,'Provide 4–150 labelled independent documents and 2–10 folds.');groups=defaultdict(list)
    for i,c in enumerate(labels):groups[c].append(i)
    require(len(groups)>=2 and min(map(len,groups.values()))>=folds,'Each class needs at least one document per fold.');rng=np.random.default_rng(seed);splits=[[] for _ in range(folds)]
    for indices in groups.values():
        rng.shuffle(indices)
        for j,i in enumerate(indices):splits[j%folds].append(i)
    predicted=[None]*len(texts);summary=[]
    for f,indices in enumerate(splits):
        tr=[i for i in range(len(texts)) if i not in indices];req={**p,'texts':[texts[i] for i in tr],'labels':[labels[i] for i in tr],'test':[texts[i] for i in indices],'gold':[labels[i] for i in indices]};r=classify(req)
        for i,row in zip(indices,r['tables'][0]['rows']):predicted[i]=row[1]
        summary.append([f+1,len(tr),len(indices),r['metrics']['Accuracy'],r['metrics']['Status']])
    r=evaluation({'gold':labels,'predicted':predicted});r['tables'].insert(0,rows('Stratified folds',['Fold','Train','Test','Accuracy','Training status'],summary));r['note']='Vocabulary and model fitted separately inside each training fold. Independent documents assumed; do not split related excerpts across folds.';return r


def clean(x):
    if isinstance(x,np.generic):return clean(x.item())
    if isinstance(x,float):return x if math.isfinite(x) else None
    if isinstance(x,dict):return {str(k):clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple,np.ndarray)):return [clean(v) for v in x]
    return x


# Data Analytics Lab: bounded, ephemeral data and read-only SQL.
def analytics_sql(db,query):
    import csv,io,sqlite3,time
    require(isinstance(query,str) and 0<len(query)<=4000,'Enter one read-only SQL query (up to 4,000 characters).')
    # No other databases, mutations, filesystem operations, extension loading or unbounded functions.
    functions={'count','sum','avg','min','max','round','abs','length','lower','upper','trim','coalesce','ifnull','nullif','typeof','substr','replace','instr','like','glob','total','cast'}
    def auth(action,a,b,db_name,source):
        if action==sqlite3.SQLITE_SELECT or (action==sqlite3.SQLITE_READ and a=='dataset' and (db_name=='main' or (db_name is None and b==''))) or (action==sqlite3.SQLITE_FUNCTION and (b or '').lower() in functions):return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,1000000);db.set_authorizer(auth);deadline=time.monotonic()+2;db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
    cursor=db.execute(query);require(cursor.description is not None,'SELECT query required.');names=[x[0] for x in cursor.description];require(len(names)<=30 and len({x.strip().casefold() for x in names})==len(names) and all(x.strip() and len(x)<=100 for x in names),'Select at most 30 uniquely named columns; use AS for aliases.');records=cursor.fetchmany(2001);require(len(records)<=2000,'Query returns over 2,000 rows. Use LIMIT or aggregation.');require(all(all(not isinstance(x,bytes) and (x is None or len(str(x))<=4000) for x in row) for row in records),'SQL output contains oversized or binary values.')
    out=io.StringIO();w=csv.writer(out);w.writerow(names);w.writerows(records);require(len(out.getvalue())<=250000,'SQL output exceeds CSV size limit.');return {'columns':names,'records':records,'csv':out.getvalue()}


def analytics(p):
    import csv, io, sqlite3, time
    op=p.get('operation','inspect')
    require(op in ('inspect','sql','knn','pr','corpus'),'Unknown analytics operation.')
    if op=='corpus':
        c=corpus(p)
        out=io.StringIO();w=csv.writer(out);w.writerow(['segment','tokens','types','mean_word_length','ttr'])
        for i,s in enumerate(c.sentences):w.writerow([i+1,len(s),len(set(s)),sum(map(len,s))/len(s),len(set(s))/len(s)])
        return {'csv':out.getvalue(),'provenance':c.report()['provenance']}
    raw=p.get('csv');require(isinstance(raw,str) and 0<len(raw)<=8_000_000,'Import CSV up to 8 million characters.')
    try:
        parsed=list(csv.reader(io.StringIO(raw.lstrip('\ufeff')),strict=True))
    except csv.Error as e:raise InputError('Invalid CSV: '+str(e)) from e
    require(2<=len(parsed)<=200001,'CSV needs a header and 1–200,000 data rows.')
    cols=[x.strip() for x in parsed[0]];data=parsed[1:];n=len(data)
    require(1<=len(cols)<=30 and all(cols) and len({x.casefold() for x in cols})==len(cols) and all(len(x)<=100 and '\x00' not in x for x in cols),'Use 1–30 unique, nonempty column names (case-insensitive).')
    require(all(len(r)==len(cols) and all(len(x)<=4000 and '\x00' not in x for x in r) for r in data),'Rows must match the header; cells limited to 4,000 characters.')
    def num(x):
        try:v=float(x);return v if math.isfinite(v) and abs(v)<=1e12 else None
        except (ValueError,TypeError):return None
    numeric=[j for j in range(len(cols)) if any(r[j].strip() for r in data) and all(not r[j].strip() or num(r[j]) is not None for r in data)]
    def column(name):
        require(isinstance(name,str) and name in cols,'Choose an existing column.');return cols.index(name)
    def values(j):
        a=[num(r[j]) for r in data];require(all(x is not None for x in a),f'Column {cols[j]} needs complete finite numeric values. Clean missing/invalid cells first.');return np.array(a,float)
    def ratio(a,b):return a/b if b else None
    def pr(y,s,t):
        y=np.asarray(y,dtype=bool);s=np.asarray(s,float);require(y.any() and (~y).any(),'Precision–recall requires both positive and negative evaluation examples.')
        def counts(th):
            pred=s>=th;tp=int(np.sum(y&pred));fp=int(np.sum(~y&pred));fn=int(np.sum(y&~pred));tn=int(np.sum(~y&~pred));return [th,tp,fp,fn,tn,ratio(tp,tp+fp),ratio(tp,tp+fn),ratio(2*tp,2*tp+fp+fn)]
        # Equal scores enter together. The origin uses the conventional plotting precision=1, no predictions.
        points=[[None,0,0,int(y.sum()),int((~y).sum()),1.,0.,0.]]+[counts(float(th)) for th in sorted(set(s),reverse=True)]
        ap=sum((b[6]-a[6])*b[5] for a,b in zip(points,points[1:]))
        return {'points':points,'ap':ap,'baseline':float(y.mean()),'selected':counts(t),'threshold':t,'scores':s.tolist(),'truth':y.astype(int).tolist()}
    if op=='inspect':
        summary=[];hist=[]
        for j,c in enumerate(cols):
            a=np.array([num(r[j]) for r in data if r[j].strip() and num(r[j]) is not None]);missing=sum(not r[j].strip() for r in data)
            if j in numeric:
                summary.append([c,'Numeric',missing,len(set(r[j] for r in data if r[j].strip())),len(a),a.mean(),np.median(a),a.std(ddof=1) if len(a)>1 else None,a.min(),a.max()])
                counts,edges=np.histogram(a,bins=min(15,max(1,int(np.sqrt(len(a))))));hist.append({'name':c,'edges':edges.tolist(),'counts':counts.tolist()})
            else:summary.append([c,'Text',missing,len(set(r[j] for r in data if r[j].strip())),None,None,None,None,None,None])
        return {'columns':cols,'numeric':[cols[j] for j in numeric],'row_count':n,'preview':data[:100],'summary':summary,'histograms':hist,'duplicates':n-len(set(map(tuple,data)))}
    if op=='sql':
        query=p.get('query');require(isinstance(query,str) and 0<len(query)<=4000,'Enter one read-only SQL query (up to 4,000 characters).')
        db=sqlite3.connect(':memory:');quote=lambda x:'"'+x.replace('"','""')+'"'
        try:
            db.execute('CREATE TABLE dataset ('+','.join(quote(c)+(' REAL' if j in numeric else ' TEXT') for j,c in enumerate(cols))+')')
            db.executemany('INSERT INTO dataset VALUES ('+','.join('?' for _ in cols)+')',[[num(x) if j in numeric else (x if x.strip() else None) for j,x in enumerate(r)] for r in data])
            return analytics_sql(db,query)
        except sqlite3.Error as e:raise InputError('Read-only SQL: '+str(e)) from e
        finally:db.close()
    require(n<=2000,'Machine learning accepts up to 2,000 labelled rows. Use SQL to create a deliberate subset; statistics use all rows.')
    threshold=p.get('threshold',.5);require(type(threshold) in (float,int) and math.isfinite(threshold) and 0<=threshold<=1,'Threshold must be between 0 and 1.')
    label=column(p.get('label'));positive=p.get('positive');labels=[r[label] for r in data];require(isinstance(positive,str) and positive.strip() and positive in labels and all(x.strip() for x in labels),'Choose a positive label from a complete target column.')
    if op=='pr':
        score=column(p.get('score'));require(score!=label,'Score column must differ from the target.');s=values(score);require(np.all((s>=0)&(s<=1)),'Scores must be probabilities or rankings in [0,1].');return {'pr':pr([x==positive for x in labels],s,threshold),'positive':positive,'evaluation_rows':[[i+1,x,float(v)] for i,(x,v) in enumerate(zip(labels,s))],'note':'One-vs-rest evaluation of supplied scores. Use independent held-out predictions, not training scores.'}
    features=p.get('features');require(isinstance(features,list) and 1<=len(features)<=15 and all(isinstance(x,str) for x in features) and len(set(features))==len(features),'Select 1–15 distinct numeric features.');js=[column(x) for x in features];require(label not in js,'Do not use the target as a feature.');X=np.column_stack([values(j) for j in js]);classes=sorted(set(labels));require(2<=len(classes)<=20,'KNN needs 2–20 target classes.');k=p.get('k',3);seed=p.get('seed',42);fraction=p.get('test_fraction',.3);scale=p.get('scale',True);metric=p.get('metric','euclidean')
    require(type(k)==int and 1<=k<=50 and type(seed)==int and 0<=seed<=2**32-1 and type(fraction) in (int,float) and .1<=fraction<=.5 and type(scale)==bool and metric in ('euclidean','manhattan'),'Invalid KNN parameters.')
    rng=np.random.default_rng(seed);train=[];test=[]
    for c in classes:
        ix=np.array([i for i,x in enumerate(labels) if x==c]);require(len(ix)>=2,'Each class needs at least two rows for a stratified holdout.');rng.shuffle(ix);n_test=max(1,min(len(ix)-1,round(len(ix)*fraction)));test.extend(ix[:n_test]);train.extend(ix[n_test:])
    train=sorted(train);test=sorted(test);require(k<=len(train),'k exceeds training row count.');require(len(test)*k*len(js)<=150000,'Neighbour audit exceeds budget; reduce k, features or test rows.');require(len(train)*len(test)*len(js)<=1500000,'KNN distance calculation exceeds budget; reduce dataset or features.')
    mean=X[train].mean(axis=0) if scale else np.zeros(len(js));sd=X[train].std(axis=0) if scale else np.ones(len(js));sd=np.where(sd==0,1,sd);Z=(X-mean)/sd;preds=[];scores=[];audit=[];predrows=[]
    for i in test:
        delta=Z[train]-Z[i];d=np.linalg.norm(delta,axis=1) if metric=='euclidean' else np.abs(delta).sum(axis=1);order=sorted(range(len(train)),key=lambda j:(float(d[j]),train[j]))[:k];votes=Counter(labels[train[j]] for j in order);pred=min(votes,key=lambda c:(-votes[c],c));score=votes[positive]/k;preds.append(pred);scores.append(score);predrows.append([int(i)+1,labels[i],pred,score]);audit.append({'row':int(i)+1,'query':Z[i].tolist(),'neighbours':[{'row':int(train[j])+1,'label':labels[train[j]],'distance':float(d[j]),'coordinates':Z[train[j]].tolist(),'contributions':(delta[j]**2 if metric=='euclidean' else np.abs(delta[j])).tolist()} for j in order],'votes':dict(votes)})
    return {'pr':pr([labels[i]==positive for i in test],scores,threshold),'positive':positive,'predictions':predrows,'accuracy':sum(labels[i]==a for i,a in zip(test,preds))/len(test),'train_rows':[int(i)+1 for i in train],'test_rows':[int(i)+1 for i in test],'features':features,'means':mean.tolist(),'scales':sd.tolist(),'audit':audit,'coordinates':Z.tolist(),'labels':labels,'metric':metric,'k':k,'note':'Seeded stratified row holdout; scaling fitted only on training rows. Equal distances use original row order; tied class votes use lexicographic label order. Positive-class score is fraction of votes, not a calibrated probability. Rows must be independent; related documents or excerpts require external group-aware splits.'}


# Language Variation Lab — document-level descriptive comparisons.
def variation(p):
    import hashlib
    docs=p.get('documents'); forms=p.get('forms'); group=p.get('group','region'); width=p.get('period',10); base=p.get('base',1000000); fold=p.get('fold',True)
    require(isinstance(docs,list) and 1<=len(docs)<=200,'Provide 1–200 documents.')
    require(isinstance(forms,list) and 1<=len(forms)<=12 and all(isinstance(s,str) and 0<len(s.strip())<=100 for s in forms),'Provide 1–12 nonempty search forms.')
    require(group in ('region','variety','genre','period','region_period','variety_period'),'Unknown grouping.')
    require(type(width)==int and width in (1,5,10,20,50,100) and type(base)==int and base in (1000,10000,100000,1000000) and type(fold)==bool,'Invalid frequency or period settings.')
    fields=('name','region','variety','genre','source','language','mode'); allowed_filters=('region','variety','genre')
    filters=p.get('filters',{}); require(isinstance(filters,dict) and all(k in allowed_filters and isinstance(v,str) for k,v in filters.items()),'Invalid metadata filter.')
    start,end=p.get('from_year'),p.get('to_year')
    require(all(v is None or type(v)==int and 1<=v<=9999 for v in (start,end)) and (start is None or end is None or start<=end),'Invalid year range.')
    require(all(isinstance(d,dict) and isinstance(d.get('text'),str) for d in docs) and sum(len(d['text']) for d in docs)<=1500000,'Maximum combined document text: 1,500,000 characters.')
    records=[]; excluded=[]; groups={}; warnings=set(); keys=None; seen=set()
    for i,d in enumerate(docs):
        require(all(isinstance(d.get(k,''),str) and len(d.get(k,''))<=500 for k in fields),'Invalid document metadata.')
        meta={k:d.get(k,'').strip() for k in fields}; meta['name']=meta['name'] or f'Document {i+1}'; meta['language']=meta['language'] or 'und'; meta['mode']=meta['mode'] or 'unicode'
        require(meta['mode'] in ('unicode','segmented'),'Invalid tokenisation mode.')
        year=d.get('year');require(year is None or type(year)==int and 1<=year<=9999,'Year must be an integer from 1–9999 or blank.')
        meta['year']=year
        reason=None
        if any(v and meta[k]!=v for k,v in filters.items()):reason='Metadata filter'
        elif (start is not None or end is not None) and (year is None or (start is not None and year<start) or (end is not None and year>end)):reason='Outside year range or undated'
        elif group in ('period','region_period','variety_period') and year is None:reason='Undated document excluded from historical analysis'
        elif group!='period' and not meta[group.split('_')[0]]:reason='Missing grouping metadata'
        if reason:excluded.append({'document':meta['name'],'reason':reason});continue
        c=Corpus.from_request({'text':d['text'],'language':meta['language'],'mode':meta['mode'],'fold':fold})
        # Tokenise search forms by the same engine, not substring matching.
        patterns=[]
        for f in forms:
            query=Corpus.from_request({'text':f,'language':meta['language'],'mode':meta['mode'],'fold':fold})
            require(len(query.sentences)==1,'Each search form must be one token sequence, not multiple sentences.')
            patterns.append(tuple(query.sentences[0]))
        require(len(set(patterns))==len(patterns),'Duplicate search forms after tokenisation / case normalisation.')
        if keys is None:keys=patterns
        elif keys!=patterns:warnings.add('Search-form tokenisation differs by document language/mode; interpret cross-language comparisons carefully.')
        n=sum(c.counts.values());counts=[]
        for pat in patterns:
            if len(pat)==1:counts.append(c.counts[pat[0]])
            else:counts.append(sum(sum(tuple(s[j:j+len(pat)])==pat for j in range(len(s)-len(pat)+1)) for s in c.sentences))
        if any(len(x)>1 for x in patterns):warnings.add('Phrase occurrences are counted independently (including overlapping matches), never across sentence/segment boundaries. Form shares are shares of summed hits, not necessarily exclusive alternatives.')
        sha=hashlib.sha256(d['text'].encode()).hexdigest()
        if sha in seen:warnings.add('Duplicate document text detected; repeated documents are included as supplied.')
        seen.add(sha)
        warnings.update(c.warnings)
        period=year//width*width if year is not None else None
        category='' if group=='period' else meta[group.split('_')[0]]
        bucket=period if group in ('period','region_period','variety_period') else None
        k=(category,bucket);g=groups.setdefault(k,{'category':category,'period':bucket,'documents':0,'tokens':0,'counts':[0]*len(forms)})
        g['documents']+=1;g['tokens']+=n;g['counts']=[a+b for a,b in zip(g['counts'],counts)]
        records.append(dict(meta,tokens=n,counts=counts,sha256=sha,patterns=[list(x) for x in patterns]))
    require(records,'No documents match the grouping and filters. Supply metadata or change the selection.')
    def finish(g):
        hits=sum(g['counts']);g['rates']=[v/g['tokens']*base for v in g['counts']];g['shares']=[v/hits*100 if hits else None for v in g['counts']];return g
    result_groups=[]
    for k,g in sorted(groups.items(),key=lambda z:(z[0][0],z[0][1] if z[0][1] is not None else -1)):
        period=g['period'];g['label']=(g['category']+' · ' if g['category'] and period is not None else g['category'])+(str(period) if width==1 else f'{period}–{period+width-1}') if period is not None else g['category']
        result_groups.append(finish(g))
    for r in records:finish(r)
    changes=[]
    if group in ('period','region_period','variety_period'):
        for category in sorted({g['category'] for g in result_groups}):
            series=[g for g in result_groups if g['category']==category]
            for a,b in zip(series,series[1:]):
                for j,f in enumerate(forms):
                    x,y=a['rates'][j],b['rates'][j];changes.append({'category':category,'form':f,'from':a['period'],'to':b['period'],'from_rate':x,'to_rate':y,'difference':y-x,'relative_percent':(y-x)/x*100 if x else None})
    return {'forms':forms,'group':group,'period':width,'base':base,'fold':fold,'filters':filters,'from_year':start,'to_year':end,'groups':result_groups,'documents':records,'excluded':excluded,'changes':changes,'warnings':sorted(warnings),'note':'Descriptive pooled counts. Rate = count / group tokens × base; share = count / sum of selected-form hits × 100. Missing years and grouping metadata are excluded explicitly; unobserved periods are not zeroes. Match genre, sampling, date and source before interpreting differences as dialect or historical effects. No significance or causality claim.'}

# LogDice: ordered, within-segment positional events and explicit token marginals.
def ld_counts(parsed, node, left, right):
    tokens=Counter(); incoming=Counter(); joint=Counter(); lcounts=Counter(); rcounts=Counter(); files=Counter(); a=total=0
    for c in parsed:
        tokens.update(c.counts); seen=set()
        for s in c.sentences:
            length=len(s)
            for i,w in enumerate(s):
                slots=min(i,left)+min(length-1-i,right)
                total+=slots
                incoming[w]+=min(i,right)+min(length-1-i,left)
                if w==node:
                    a+=slots
                    ls=s[max(0,i-left):i]; rs=s[i+1:i+1+right]
                    lcounts.update(ls);rcounts.update(rs);seen.update(ls);seen.update(rs)
        files.update(seen)
    joint=lcounts+rcounts
    return {'tokens':tokens,'incoming':incoming,'joint':joint,'left':lcounts,'right':rcounts,'files':files,'node_events':a,'events':total,'token_total':sum(tokens.values())}


def ld_row(c,node,w):
    n=c['joint'][w]; fx=c['tokens'][node];fy=c['tokens'][w];a=c['node_events'];b=c['incoming'][w];t=c['events']
    dice=2*n/(fx+fy) if fx+fy else None
    event_dice=2*n/(a+b) if a+b else None
    return {'text':w,'count':n,'left':c['left'][w],'right':c['right'][w],'files':c['files'][w],
            'node_frequency':fx,'collocate_frequency':fy,'tokens':c['token_total'],
            'node_events':a,'collocate_events':b,'events':t,'dice':dice,'logdice':14+math.log2(dice) if dice else None,
            'event_dice':event_dice,'event_logdice':14+math.log2(event_dice) if event_dice else None,
            'pmi':math.log2(n*t/(a*b)) if n and a and b else None,
            'overlapping_marginals':n>min(fx,fy)}


LD_METHOD='Token-marginal logDice = 14 + log2(2 × positional pairs / (node tokens + collocate tokens)). Repeated/overlapping windows can count a token several times: this window version may exceed 14 and is not a bounded Dice coefficient. Pair-event logDice uses matching outgoing and incoming context-slot marginals and is bounded above by 14. PMI = log2(joint pairs × all pairs / (node slots × collocate slots)). All ordered pairs are within a sentence/segment and document. Zero joint count has no finite logarithmic score; it is not zero. Use identical tokenisation, windows and sampling for comparisons; neither score is a significance test.'


def logdice_comparison(p):
    import hashlib
    docs=p.get('documents');group=p.get('group','document');width=p.get('period',10);fold=p.get('fold',True)
    left=p.get('window_left',1);right=p.get('window_right',1);minimum=p.get('min_frequency',1)
    require(isinstance(docs,list) and 1<=len(docs)<=200 and all(isinstance(d,dict) and isinstance(d.get('text'),str) for d in docs),'Provide 1–200 text documents.')
    require(sum(len(d['text']) for d in docs)<=1500000,'Maximum 1,500,000 characters.')
    require(group in ('document','region','variety','genre','period','region_period','variety_period'),'Unknown grouping.')
    require(type(width)==int and width in (1,5,10,20,50,100) and type(fold)==bool,'Invalid period or case option.')
    require(type(left)==int and type(right)==int and 0<=left<=20 and 0<=right<=20 and left+right>0,'Choose 0–20 words on each side, at least one overall.')
    require(type(minimum)==int and 1<=minimum<=200000,'Invalid minimum joint frequency.')
    raw=[p.get('node'),p.get('collocate')];require(all(isinstance(x,str) and 0<len(x.strip())<=100 for x in raw),'Enter two single tokens.')
    fields=('name','region','variety','genre','source','language','mode');filters=p.get('filters',{});start,end=p.get('from_year'),p.get('to_year')
    require(isinstance(filters,dict) and all(k in ('region','variety','genre') and isinstance(v,str) for k,v in filters.items()),'Invalid metadata filters.')
    require(all(v is None or type(v)==int and 1<=v<=9999 for v in (start,end)) and (start is None or end is None or start<=end),'Invalid year range.')
    grouped={};records=[];excluded=[];warnings=set();seen=set();pair=None;token_total=0
    historical=group in ('period','region_period','variety_period')
    for i,d in enumerate(docs):
        require(all(isinstance(d.get(k,''),str) and len(d.get(k,''))<=500 for k in fields),'Invalid metadata.')
        m={k:d.get(k,'').strip() for k in fields};m['name']=m['name'] or f'Document {i+1}';m['mode']=m['mode'] or 'unicode';m['language']=m['language'] or 'und'
        year=d.get('year');require(year is None or type(year)==int and 1<=year<=9999,'Invalid publication year.');m['year']=year
        reason=None
        if any(v and m[k]!=v for k,v in filters.items()):reason='Metadata filter'
        elif (start is not None or end is not None) and (year is None or (start is not None and year<start) or (end is not None and year>end)):reason='Outside year range or undated'
        elif historical and year is None:reason='Undated document excluded'
        elif group not in ('period','document') and not m[group.split('_')[0]]:reason='Missing grouping metadata'
        if reason:excluded.append({'document':m['name'],'reason':reason});continue
        options={'language':m['language'],'mode':m['mode'],'fold':fold}
        parsed=Corpus.from_request(dict(options,text=d['text']))
        patterns=[Corpus.from_request(dict(options,text=x)).sentences for x in raw]
        require(all(len(s)==1 and len(s[0])==1 for s in patterns),'Each query must tokenise to exactly one token in every included document.')
        current=tuple(s[0][0] for s in patterns)
        require(pair is None or pair==current,'Query tokenisation differs across documents; choose comparable tokenisation.')
        pair=current;token_total+=sum(parsed.counts.values());require(token_total<=400000,'Maximum 400,000 included tokens.')
        sha=hashlib.sha256(d['text'].encode()).hexdigest()
        if sha in seen:warnings.add('Duplicate document text included as supplied.')
        seen.add(sha);warnings.update(parsed.warnings)
        bucket=year//width*width if historical else None
        category='' if group=='period' else (f'{m["name"]} [document {i+1}]' if group=='document' else m[group.split('_')[0]])
        key=(category,bucket);g=grouped.setdefault(key,{'parsed':[],'category':category,'period':bucket});g['parsed'].append(parsed)
        c=ld_counts([parsed],pair[0],left,right);records.append(dict(m,sha256=sha,**ld_row(c,*pair)))
    require(records,'No documents match the grouping and filters.')
    groups=[]
    for (category,bucket),g in sorted(grouped.items(),key=lambda z:(z[0][0],z[0][1] if z[0][1] is not None else -1)):
        cs=ld_counts(g['parsed'],pair[0],left,right);row=ld_row(cs,*pair)
        label=category if bucket is None else ((category+' · ') if category else '')+(str(bucket) if width==1 else f'{bucket}–{bucket+width-1}')
        groups.append(dict(row,label=label,category=category,period=bucket,documents=len(g['parsed']),meets_minimum=row['count']>=minimum))
    changes=[]
    def delta(a,b,k):return b[k]-a[k] if a['meets_minimum'] and b['meets_minimum'] and a[k] is not None and b[k] is not None else None
    for category in sorted({g['category'] for g in groups}) if historical else []:
        series=[g for g in groups if g['category']==category]
        for a,b in zip(series,series[1:]):changes.append({'category':category,'from':a['period'],'to':b['period'],'logdice_change':delta(a,b,'logdice'),'event_logdice_change':delta(a,b,'event_logdice'),'pmi_change':delta(a,b,'pmi')})
    comparisons=[{'reference':groups[0]['label'],'group':g['label'],'logdice_change':delta(groups[0],g,'logdice'),'event_logdice_change':delta(groups[0],g,'event_logdice'),'pmi_change':delta(groups[0],g,'pmi')} for g in groups[1:]]
    return {'node':pair[0],'collocate':pair[1],'group':group,'period':width,'fold':fold,'filters':filters,'from_year':start,'to_year':end,'window_left':left,'window_right':right,'min_frequency':minimum,'groups':groups,'documents':records,'excluded':excluded,'changes':changes,'comparisons':comparisons,'warnings':sorted(warnings),'note':LD_METHOD}

def analyse(p,entry=None):
    require(isinstance(p,dict),'Request must be an object.');tool=p.get('tool');tools={'logdice_comparison':logdice_comparison,'variation':variation,'analytics':analytics,'probability':probability,'distribution':distribution,'matrix':matrix,'regression':regression,'optimise':optimise,'mle':mle,'semantics':semantics,'edit':edit,'classify':classify,'evaluation':evaluation,'hmm':hmm,'ngram':ngram,'annotation':annotation_eval,'bleu':bleu,'pca':pca,'uncertainty':uncertainty,'crossval':crossval};require(tool in tools,'Unknown Statistical NLP tool.')
    try:r=pca(p,entry) if tool=='pca' else tools[tool](p)
    except (KeyError,TypeError,ValueError,OverflowError, np.linalg.LinAlgError) as e:
        if isinstance(e,InputError):raise
        raise InputError('Invalid calculation input: '+str(e)) from e
    if p.get('source')=='corpus' and 'provenance' not in r:r['provenance']=corpus(p).report()['provenance']
    r['tool']=tool;r['schema_version']=1;r['numpy_version']=np.__version__;return clean(r)
