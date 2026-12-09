import json, unittest, math
import numpy as np
from snlp_lab import analyse
from engine import InputError

def calc(tool,**p):return analyse({'tool':tool,**p})

class StatisticalLabTests(unittest.TestCase):
    def test_probability(self):
        r=calc('probability',n=10000,a_count=500,b_count=400,joint=40);self.assertAlmostEqual(r['metrics']['P(B|A)'],.08);self.assertAlmostEqual(r['metrics']['P(A,B)'],.004)
        with self.assertRaises(InputError):calc('probability',n=5,a_count=4,b_count=4,joint=1)
    def test_probability_corpus(self):
        r=calc('probability',source='corpus',corpus={'text':'der Hund. der Wolf. der Hund.','language':'de'},a='der',b='hund');self.assertAlmostEqual(r['metrics']['P(B|A)'],2/3)
    def test_distributions(self):
        r=calc('distribution',distribution='empirical',values=[1,2,3]);self.assertEqual(r['metrics']['Mean'],2);self.assertAlmostEqual(r['charts'][1]['y'][-1],1)
        for name,params in [('normal',{'mu':2,'sigma':3}),('bernoulli',{'p':.6}),('binomial',{'n':10,'p':.6}),('beta',{'a':2,'b':5}),('student_t',{'df':5}),('poisson',{'mu':3}),('categorical',{'probabilities':[.3,.7]}),('multinomial',{'n':2,'probabilities':[.3,.7]}),('dirichlet',{'alpha':[2,3]})]:
            with self.subTest(name=name):json.dumps(calc('distribution',distribution=name,parameters=params),allow_nan=False)
    def test_eigen_assignment(self):
        a=np.array([[7,1],[-4,2]]);r=calc('matrix',operation='eigen',A=a.tolist());self.assertAlmostEqual(r['metrics']['Determinant'],18);self.assertEqual(sorted(round(row[0],8) for row in r['tables'][0]['rows']),[3,6]);
        for value,*v in r['tables'][0]['rows']:np.testing.assert_allclose(a@v,value*np.array(v))
    def test_svd(self):
        a=np.array([[1.,2.,3.],[2.,4.,6.]]);r=calc('matrix',operation='svd',A=a.tolist(),k=1);self.assertEqual(r['metrics']['Rank'],1);self.assertLess(r['metrics']['Reconstruction error'],1e-10);pinv=np.array(r['tables'][-1]['rows']);np.testing.assert_allclose(a@pinv@a,a)
    def test_elimination(self):
        a=[[4,0,-2],[5,1,0],[6,1,3]];r=calc('matrix',operation='inverse',A=a);np.testing.assert_allclose(np.array(a)@np.array(r['tables'][-1]['rows']),np.eye(3),atol=1e-12)
        self.assertEqual(calc('matrix',operation='solve',A=[[1,1],[2,2]],b=[1,2])['metrics']['Exact solution status'],'Infinitely many')
        self.assertEqual(calc('matrix',operation='solve',A=[[1,1],[2,2]],b=[1,3])['metrics']['Exact solution status'],'No exact solution')
    def test_matrix_operations(self):
        a=[[0,1],[2,3]];r=calc('matrix',operation='lu',A=a);P,L,U=[np.array(t['rows']) for t in r['tables']];np.testing.assert_allclose(P@L@U,a);self.assertEqual(calc('matrix',operation='multiply',A=a,B=[[1,0],[0,1]])['tables'][0]['rows'],a)
    def test_regression_lecture(self):
        r=calc('regression',X=[[4],[2]],y=[1,2],intercept=False);self.assertAlmostEqual(r['tables'][0]['rows'][0][1],.4);self.assertAlmostEqual(r['metrics']['SSE'],1.8)
        r=calc('regression',X=[[4],[2]],y=[1,2],intercept=True);np.testing.assert_allclose([r[1] for r in r['tables'][0]['rows']],[3,-.5])
    def test_regression_assignment(self):
        r=calc('regression',X=[[1,1,0],[0,1,1],[1,0,1]],y=[2,4,1],intercept=False);np.testing.assert_allclose([r[1] for r in r['tables'][0]['rows']],[-.5,2.5,1.5])
    def test_gradient(self):
        r=calc('optimise',X=[[4],[2]],y=[1,2],initial=[0],rate=.02,steps=20);self.assertAlmostEqual(r['metrics']['Final SSE'],1.8);self.assertGreaterEqual(r['metrics']['Gradient norm'],0)
    def test_mle(self):
        r=calc('mle',distribution='bernoulli',values=[0,1,1,0,1,1,0,0,1,1]);self.assertEqual(r['metrics']['MLE p'],.6);self.assertAlmostEqual(calc('mle',distribution='normal',values=[1,2,3])['metrics']['σ²'],2/3)
    def test_edit(self):
        self.assertEqual(calc('edit',a='Huas',b='Haus')['metrics']['Distance'],2);self.assertEqual(calc('edit',a='Huas',b='Haus',transpose=True)['metrics']['Distance'],1);self.assertEqual(calc('edit',a='猫',b='犬')['metrics']['Distance'],1)
    def test_semantics(self):
        c={'text':'hund tier katze. katze tier hund. computer code. computer software.','language':'de'}
        for w in ['counts','ppmi','pmi','tfidf']:
            r=calc('semantics',corpus=c,weighting=w,query='hund',k=2);self.assertGreaterEqual(r['metrics']['Rank'],1);self.assertEqual(r['provenance']['language'],'de')
    def test_pca(self):
        r=calc('pca',A=[[1,0],[0,1],[2,0]],normalise=True);self.assertAlmostEqual(r['metrics']['Retained variance'],1)
    def test_classification(self):
        for method in ['naive_bayes','logistic']:
            r=calc('classify',method=method,texts=['hund katze','hund tier','code software','computer code'],labels=['animal','animal','tech','tech'],test=['hund','code'],gold=['animal','tech']);self.assertEqual(r['metrics']['Accuracy'],1)
    def test_evaluation(self):
        r=calc('evaluation',gold=['N','V','N','V'],predicted=['N','V','V','V']);self.assertEqual(r['metrics']['Accuracy'],.75);self.assertAlmostEqual(r['metrics']['Macro F1'],(2/3+.8)/2)
        self.assertAlmostEqual(calc('annotation',gold=[[0,'root'],[1,'obj']],predicted=[[0,'root'],[1,'dep']])['metrics']['LAS'],.5)
        self.assertEqual(calc('bleu',references=['the dog is sleeping'],hypotheses=['the dog is sleeping'])['metrics']['BLEU (0–1)'],1)
    def test_viterbi(self):
        r=calc('hmm',states=['N','V'],symbols=['dogs','run'],observations=['dogs','run'],start=[.8,.2],transition=[[.2,.8],[.7,.3]],emission=[[.9,.1],[.1,.9]]);self.assertEqual(r['tables'][0]['rows'],[['dogs','N'],['run','V']])
    def test_ngram(self):
        c={'text':'hund tier katze. katze tier hund. hund tier katze. hund tier katze. hund tier katze.','language':'de'}
        for m in ['additive','interpolation','kneser_ney']:
            r=calc('ngram',corpus=c,method=m,order=3);self.assertGreaterEqual(r['metrics']['Perplexity'],1);self.assertTrue(all(0<row[1]<=1 for row in r['tables'][0]['rows']))
    def test_bootstrap(self):
        a=calc('uncertainty',values=[1,2,3],replicates=100,seed=5);self.assertEqual(a,calc('uncertainty',values=[1,2,3],replicates=100,seed=5));self.assertEqual(a['metrics']['Mean'],2)
    def test_crossval(self):
        r=calc('crossval',texts=['dog pet','dog animal','cat pet','computer code','software code','computer software'],labels=['a','a','a','b','b','b'],folds=3);self.assertEqual(r['metrics']['Accuracy'],1)
    def test_manual_regression(self):
        r=calc('regression',X=[[4],[2]],y=[1,2],intercept=False,weights=[0]);self.assertEqual(r['metrics']['Manual SSE'],5)
    def test_invalid_inputs(self):
        for tool,p in [('matrix',{'operation':'inverse','A':[[1,1],[1,1]]}),('distribution',{'distribution':'binomial','parameters':{'n':2,'p':2}}),('regression',{'X':[[1],[2]],'y':[1]}),('pca',{'A':[[0,0],[1,1]],'normalise':True})]:
            with self.subTest(tool=tool),self.assertRaises(InputError):calc(tool,**p)
if __name__=='__main__':unittest.main()
