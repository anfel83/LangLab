import unittest
from corpus_tools import explore
from engine import InputError
from scipy.stats import chi2_contingency

class CorpusToolsTests(unittest.TestCase):
    def test_concordance_accepts_larger_multifile_corpus(self):
        docs=[{'name':'one','text':'x ' * 510000 + 'needle'}, {'name':'two','text':'y ' * 510000 + 'needle'}]
        result=explore({'documents':docs,'tool':'concordance','query':'needle','search_mode':'literal'})
        self.assertEqual(result['total'],2)
        self.assertEqual([row['file'] for row in result['rows']],['one','two'])
    def setUp(self):
        self.base={'documents':[{'name':'one.txt','text':'cat dog cat.'},{'name':'two.txt','text':'dog bird.'}], 'mode':'unicode','fold':True,'strip_headers':True}
    def test_concordance_files_and_counts(self):
        result=explore({**self.base,'tool':'concordance','query':'dog','search_mode':'literal'})
        self.assertEqual(result['total'],2)
        self.assertEqual([x['file'] for x in result['rows']],['one.txt','two.txt'])
        self.assertEqual([x['file_index'] for x in result['rows']],[0,1])
        self.assertEqual([x['total'] for x in result['plots']],[1,1])
    def test_concordance_context_length(self):
        data=explore({**self.base,'tool':'concordance','query':'dog','search_mode':'literal','context_chars':2})
        self.assertTrue(all(len(r['left'])<=2 and len(r['right'])<=2 for r in data['rows']))
    def test_concordance_pages_across_files(self):
        docs=[{'name':'one','text':'word '*150},{'name':'two','text':'word '*150}]
        req={**self.base,'documents':docs,'tool':'concordance','query':'word','search_mode':'literal'}
        first=explore(req);second=explore({**req,'page_start':200})
        self.assertEqual((first['total'],len(first['rows']),len(second['rows'])),(300,200,100))
        self.assertTrue(first['truncated']);self.assertFalse(second['truncated'])
        self.assertTrue(all(x['file']=='two' for x in second['rows']))
        self.assertEqual(second['rows'][0]['offset'],250)
    def test_collocates_support_more_than_200000_tokens(self):
        data=explore({'documents':[{'name':'one','text':'cat dog. '*100001}],
                      'tool':'collocates','node':'dog','window':1})
        self.assertEqual(data['occurrences'],100001)
        self.assertEqual(data['rows'][0]['count'],100001)

    def test_collocates_do_not_cross_file_or_sentence(self):
        data=explore({**self.base,'tool':'collocates','node':'dog','window':1})
        self.assertEqual(data['occurrences'],2)
        self.assertEqual({x['text']:x['count'] for x in data['rows']},{'cat':2,'bird':1})
    def test_clusters_count_each_position_once(self):
        data=explore({**self.base,'tool':'clusters','node':'cat','size':2})
        self.assertEqual({x['text']:x['count'] for x in data['rows']},{'cat dog':1,'dog cat':1})
        repeated=explore({**self.base,'documents':[{'name':'x','text':'cat cat cat.'}],'tool':'clusters','node':'cat','size':2})
        self.assertEqual(repeated['rows'],[{'text':'cat cat','count':2,'files':1}])
    def test_keyness(self):
        data=explore({**self.base,'tool':'keywords','reference':'bird bird bird dog'})
        rows={r['word']:r for r in data['rows']}
        self.assertGreater(rows['cat']['log_likelihood'],0)
        self.assertLess(rows['bird']['log_likelihood'],0)
        self.assertEqual((data['target_tokens'],data['reference_tokens']),(5,4))
    def test_keyness_statistics_match_2x2_contingency(self):
        data=explore({**self.base,'tool':'keywords','reference':'bird bird bird dog'})
        cat=next(r for r in data['rows'] if r['word']=='cat')
        table=[[2,3],[0,4]]
        ll=chi2_contingency(table,correction=False,lambda_='log-likelihood').statistic
        chi=chi2_contingency(table,correction=False).statistic
        self.assertAlmostEqual(cat['log_likelihood'],ll,places=10)
        self.assertAlmostEqual(cat['chi_squared'],chi,places=10)
        alternate=explore({**self.base,'tool':'keywords','reference':'bird bird bird dog','statistic':'chi_squared','min_target':1})
        self.assertTrue(all(r['target']>=1 for r in alternate['rows']))
        self.assertAlmostEqual(next(r['score'] for r in alternate['rows'] if r['word']=='cat'),chi)
    def test_asymmetric_windows_and_cluster_position(self):
        left=explore({**self.base,'tool':'collocates','node':'dog','window_left':1,'window_right':0})
        self.assertEqual({r['text']:(r['left'],r['right'],r['files']) for r in left['rows']},{'cat':(1,0,1)})
        end=explore({**self.base,'tool':'clusters','node':'cat','size':2,'cluster_position':'end'})
        self.assertEqual([r['text'] for r in end['rows']],['dog cat'])
        start=explore({**self.base,'tool':'clusters','node':'cat','size':2,'cluster_position':'start'})
        self.assertEqual([r['text'] for r in start['rows']],['cat dog'])
    def test_invalid_inputs(self):
        with self.assertRaises(InputError):explore({**self.base,'tool':'collocates','node':'two words'})
        with self.assertRaises(InputError):explore({**self.base,'tool':'keywords','reference':''})
