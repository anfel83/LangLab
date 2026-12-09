"""Core corpus exploration tools; all calculations run on provided local text."""
from collections import Counter
import math
from engine import Corpus, InputError, MAX_CHARS, MAX_TOKENS, integer, normalise
from corpus_search import search


CONCORDANCE_MAX_CHARS = 5_000_000

def documents(p, max_chars=MAX_CHARS):
    docs=p.get('documents')
    if not isinstance(docs,list) or not 1<=len(docs)<=1000: raise InputError('Load a corpus of 1–1,000 documents.')
    total=0; result=[]
    for d in docs:
        if not isinstance(d,dict) or not isinstance(d.get('name'),str) or not 1<=len(d['name'])<=255 or not isinstance(d.get('text'),str): raise InputError('Invalid corpus document.')
        total+=len(d['text'])
        if total>max_chars: raise InputError(f'Corpus limit is {max_chars:,} characters.')
        result.append(d)
    return result

def parsed_documents(p,docs):
    parsed=[];total=0
    for d in docs:
        if not d['text'].strip(): continue
        c=Corpus.from_request({**p,'text':d['text']});total+=sum(c.counts.values());parsed.append(c)
    if not parsed: raise InputError('The corpus has no text to analyse.')
    return parsed,total

def explore(p, *, document_iter=None, document_count=None):
    tool=p.get('tool');whole=document_iter is not None
    docs=document_iter if whole else documents(p, CONCORDANCE_MAX_CHARS if tool=='concordance' else MAX_CHARS)
    if tool=='concordance':
        results=[];plots=[];total=0
        page_start=integer(p.get('page_start',0),'page_start',0,2**53-1 if whole else CONCORDANCE_MAX_CHARS)
        for file_index,doc in enumerate(docs):
            if not doc['text']: continue
            if len(doc['text'])>MAX_CHARS: raise InputError(f'Each concordance document is limited to {MAX_CHARS:,} characters; split this file into smaller documents.')
            out=search({**p,'text':doc['text'],'page_start':0})
            local_start=max(0,page_start-total)
            total+=out['total']
            positions=[r['offset']/len(doc['text']) for r in out['results']]
            if not whole or (out['total'] and len(plots)<100):plots.append({'file_index':file_index,'name':doc['name'],'total':out['total'],'positions':positions,'truncated':out['truncated']})
            page=search({**p,'text':doc['text'],'page_start':local_start}) if 0<local_start<out['total'] else out
            for row in page['results'] if local_start<out['total'] else []:
                if len(results)<200: results.append({'file_index':file_index,'file':doc['name'],'left':row['left'],'match':row['match'],'right':row['right'],'offset':row['offset'],**({'document_id':doc['id']} if whole else {})})
        return {'tool':tool,'total':total,'rows':results,'plots':plots,'truncated':total>page_start+len(results),'page_start':page_start,'document_count':document_count,'plots_limited':whole}
    if whole:
        from whole_corpus import parsed as stream_parsed
        parsed=stream_parsed(docs,p);total=None
    else:parsed,total=parsed_documents(p,docs)
    if tool in ('collocates','clusters'):
        raw=p.get('node');fold=p.get('fold',True)
        if not isinstance(raw,str) or not raw.strip() or len(raw)>100: raise InputError('Enter one search word.')
        node=normalise(raw.strip(),fold)
        if len(node.split())!=1: raise InputError('Enter a single word for collocates or clusters.')
        minimum=integer(p.get('min_frequency',1),'minimum frequency',1,MAX_TOKENS)
        size=integer(p.get('size',2),'size',2,5) if tool=='clusters' else None
        left=integer(p.get('window_left',p.get('window',5)),'left window',0,20) if tool=='collocates' else 0
        right=integer(p.get('window_right',p.get('window',5)),'right window',0,20) if tool=='collocates' else 0
        if tool=='collocates' and left+right==0: raise InputError('Choose at least one word on the left or right.')
        if tool=='collocates':
            from snlp_lab import ld_counts,ld_row,LD_METHOD
            sort=p.get('collocate_sort','count')
            if sort not in ('count','logdice','event_logdice','pmi'):raise InputError('Invalid collocate ranking.')
            c=ld_counts(parsed,node,left,right)
            rows=[ld_row(c,node,w) for w,n in c['joint'].items() if n>=minimum]
            rows.sort(key=lambda r:(-r[sort],-r['count'],r['text']))
            return {'tool':tool,'node':node,'occurrences':c['tokens'][node],'total_types':len(rows),'rows':rows[:200],'sort':sort,'association_method':LD_METHOD,'window_left':left,'window_right':right}
        position=p.get('cluster_position','any')
        if position not in ('any','start','end'): raise InputError('Invalid cluster position.')
        counts=Counter();left_counts=Counter();right_counts=Counter();ranges=Counter();occurrences=0
        for c in parsed:
            seen_in_file=set()
            for sentence in c.sentences:
                for i,word in enumerate(sentence):
                    if word!=node:continue
                    occurrences+=1
                    if tool=='collocates':
                        left_words=sentence[max(0,i-left):i];right_words=sentence[i+1:i+1+right]
                        left_counts.update(left_words);right_counts.update(right_words);seen_in_file.update(left_words);seen_in_file.update(right_words)
                    else:
                        for start in range(max(0,i-size+1),min(i,len(sentence)-size)+1):
                            segment=sentence[start:start+size];offset=i-start
                            # Count each window once, even when it contains the node repeatedly.
                            if position=='start' and offset!=0: continue
                            if position=='end' and offset!=size-1: continue
                            if position=='any' and node in segment[:offset]: continue
                            counts[tuple(segment)]+=1;seen_in_file.add(tuple(segment))
            ranges.update(seen_in_file)
        if tool=='collocates': counts=left_counts+right_counts
        sorted_rows=sorted(((w,n) for w,n in counts.items() if n>=minimum),key=lambda x:(-x[1],x[0]))
        return {'tool':tool,'node':node,'occurrences':occurrences,'total_types':len(sorted_rows),'rows':[{'text':' '.join(w) if isinstance(w,tuple) else w,'count':n,'files':ranges[w],**({'left':left_counts[w],'right':right_counts[w]} if tool=='collocates' else {})} for w,n in sorted_rows[:200]]}
    if tool=='keywords':
        reference=p.get('reference')
        if not isinstance(reference,str) or not reference.strip(): raise InputError('Choose a reference .txt file.')
        ref=Corpus.from_request({**p,'text':reference});ref_total=sum(ref.counts.values())
        target=Counter()
        for c in parsed:target.update(c.counts)
        total=sum(target.values())
        if not total:raise InputError('No tokens found in corpus.')
        statistic=p.get('statistic','log_likelihood')
        if statistic not in ('log_likelihood','chi_squared'): raise InputError('Invalid keyness measure.')
        minimum=integer(p.get('min_target',0),'minimum target frequency',0,MAX_TOKENS)
        rows=[];grand=total+ref_total
        for word in target.keys()|ref.counts.keys():
            a=target[word];b=ref.counts[word]
            if a<minimum: continue
            observed=(a,total-a,b,ref_total-b)
            col=a+b;nonword=grand-col
            expected=(total*col/grand,total*nonword/grand,ref_total*col/grand,ref_total*nonword/grand)
            ll=max(0.0,2*sum(o*math.log(o/e) for o,e in zip(observed,expected) if o and e))
            chi=sum((o-e)**2/e for o,e in zip(observed,expected) if e)
            sign=1 if a/total>=b/ref_total else -1
            rows.append({'word':word,'target':a,'reference':b,'target_per_million':a/total*1e6,'reference_per_million':b/ref_total*1e6,'log_likelihood':ll*sign,'chi_squared':chi*sign,'score':(ll if statistic=='log_likelihood' else chi)*sign})
        direction=p.get('direction','positive')
        if direction not in ('positive','negative'): raise InputError('Invalid keyword order.')
        rows.sort(key=lambda r:((-r['score'] if direction=='positive' else r['score']),r['word']))
        return {'tool':tool,'target_tokens':total,'reference_tokens':ref_total,'rows':rows[:200],'statistic':statistic,'method':'Signed 2×2 statistic; positive means relatively more frequent in target. No multiple-testing adjustment.'}
    raise InputError('Choose a corpus tool.')
