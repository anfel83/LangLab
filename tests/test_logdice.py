import unittest, math
from collections import Counter
from snlp_lab import analyse, ld_counts, ld_row, InputError
from engine import Corpus
from corpus_tools import explore

class LogDiceTests(unittest.TestCase):
    def test_exact_counts_and_scores(self):
        c=Corpus.from_request({'text':'x y x y','mode':'segmented'})
        r=ld_row(ld_counts([c],'x',1,1),'x','y')
        self.assertEqual((r['node_frequency'],r['collocate_frequency'],r['count'],r['left'],r['right']),(2,2,3,1,2))
        self.assertEqual((r['node_events'],r['collocate_events'],r['events']),(3,3,6))
        self.assertAlmostEqual(r['logdice'],14+math.log2(1.5));self.assertEqual(r['event_logdice'],14);self.assertEqual(r['pmi'],1);self.assertTrue(r['overlapping_marginals'])
    def test_asymmetric_oracle(self):
        texts=['x x y z y\ny x z','z y y x\nx']
        for left,right in [(0,2),(2,0),(1,3),(3,1),(2,2)]:
            cs=[Corpus.from_request({'text':t,'mode':'segmented'}) for t in texts];events=Counter((s[i],s[j]) for c in cs for s in c.sentences for i in range(len(s)) for j in range(max(0,i-left),min(len(s),i+right+1)) if i!=j)
            acc=ld_counts(cs,'x',left,right)
            for w in ['x','y','z','absent']:
                r=ld_row(acc,'x',w);self.assertEqual(r['count'],events['x',w]);self.assertEqual(r['node_events'],sum(v for (a,b),v in events.items() if a=='x'));self.assertEqual(r['collocate_events'],sum(v for (a,b),v in events.items() if b==w));self.assertEqual(r['events'],sum(events.values()));self.assertTrue(r['event_logdice'] is None or r['event_logdice']<=14)
    def test_existing_collocates_integration(self):
        p={'tool':'collocates','node':'dog','window':1,'documents':[{'name':'one','text':'cat dog cat.'},{'name':'two','text':'dog bird.'}]}
        r=explore(p);self.assertEqual([x['text'] for x in r['rows']],['cat','bird']);self.assertEqual(r['occurrences'],2);self.assertEqual(r['rows'][0]['count'],2);self.assertEqual(r['rows'][0]['files'],1);self.assertEqual(r['rows'][0]['logdice'],14);self.assertEqual(r['rows'][0]['event_logdice'],14+math.log2(4/5));self.assertEqual(r['rows'][0]['pmi'],1)
        for sort in ['logdice','event_logdice','pmi','count']:self.assertEqual(explore(dict(p,collocate_sort=sort))['sort'],sort)
        with self.assertRaises(InputError):explore(dict(p,collocate_sort='bad'))
    def test_sort_before_truncation(self):
        # Many common low-association distractors, then a single strongly associated term.
        words=[f'w{i}' for i in range(220)];text='\n'.join(['x '+w for w in words for _ in range(2)]+[' '.join([w]*30) for w in words]+['x rare'])
        p={'tool':'collocates','node':'x','mode':'segmented','window':1,'documents':[{'name':'one','text':text}]}
        r=explore(dict(p,collocate_sort='pmi'));self.assertEqual(len(r['rows']),200);self.assertEqual(r['rows'][0]['text'],'rare')
    def request(self,**kw):
        docs=[dict(name='A',text='x y x y',region='Ontario',variety='Canadian English',genre='news',year=1990),dict(name='B',text='x y z z',region='Ontario',variety='Canadian English',genre='news',year=2020),dict(name='C',text='x z. y',region='London',variety='British English',genre='news',year=2020)]
        return dict(tool='logdice_comparison',documents=docs,node='x',collocate='y',**kw)
    def test_cross_corpus_and_zero(self):
        r=analyse(self.request());a,b,c=r['groups'];self.assertEqual([a['count'],b['count'],c['count']],[3,1,0]);self.assertEqual(c['dice'],0);self.assertIsNone(c['logdice']);self.assertIsNone(c['event_logdice']);self.assertIsNone(c['pmi']);self.assertIsNone(r['comparisons'][1]['logdice_change']);self.assertAlmostEqual(r['comparisons'][0]['logdice_change'],14-a['logdice'])
    def test_pooled_region_and_historical(self):
        r=analyse(self.request(group='region'));g=r['groups'][1];self.assertEqual((g['count'],g['node_frequency'],g['collocate_frequency'],g['tokens']),(4,3,3,8));self.assertAlmostEqual(g['logdice'],14+math.log2(8/6));r=analyse(self.request(group='region_period'));self.assertEqual(len(r['changes']),1);self.assertAlmostEqual(r['changes'][0]['logdice_change'],-math.log2(1.5))
    def test_minimum_and_missing_metadata(self):
        p=self.request(group='period',min_frequency=2);p['documents'][2]['year']=None;r=analyse(p);self.assertEqual(len(r['excluded']),1);self.assertFalse(r['groups'][1]['meets_minimum']);self.assertIsNone(r['changes'][0]['logdice_change'])
    def test_validation(self):
        for kwargs in [dict(window_left=0,window_right=0),dict(window_left=21),dict(period=3),dict(group='bad'),dict(min_frequency=0),dict(filters={'bad':'X'})]:
            with self.subTest(kwargs=kwargs),self.assertRaises(InputError):analyse(self.request(**kwargs))
        p=self.request();p['node']='two words';self.assertRaises(InputError,analyse,p)
