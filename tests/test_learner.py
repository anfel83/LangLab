import unittest
from engine import InputError
from learner import analyse

class LearnerTests(unittest.TestCase):
    def test_document_counts_and_header_cleanup(self):
        result=analyse({'documents':[{'name':'one.txt','text':'<ICLE-GE-AUG-0008.1> Cat cat dog.'},
                                     {'name':'two.txt','text':'Dog bird.'}, {'name':'empty.txt','text':' ' }],
                        'word':'CAT','fold':True,'strip_headers':True})
        a,b=result['rows']
        self.assertEqual((a['tokens'],a['types'],a['word_count']),(3,2,2))
        self.assertAlmostEqual(a['per_thousand'],2000/3)
        self.assertEqual((b['tokens'],b['word_count']),(2,0))
        self.assertEqual(result['skipped'],['empty.txt'])
        self.assertEqual(len(a['sha256']),64)
    def test_invalid_queries_and_no_tokens(self):
        with self.assertRaises(InputError):analyse({'documents':[{'name':'a','text':'word'}],'word':'two words'})
        with self.assertRaises(InputError):analyse({'documents':[{'name':'a','text':'!!!'}]})
    def test_more_than_200_documents(self):
        docs=[{'name':f'{i}.txt','text':'one two'} for i in range(437)]
        self.assertEqual(len(analyse({'documents':docs})['rows']),437)
        with self.assertRaises(InputError):analyse({'documents':docs*3})

if __name__=='__main__':unittest.main()

class GroupComparisonTests(unittest.TestCase):
    def test_group_matching_weighted_rates_and_missing(self):
        from learner import compare_groups
        rows=[{'file':'a.txt','tokens':100,'word_count':10},{'file':'b.txt','tokens':900,'word_count':0},{'file':'c.txt','tokens':20,'word_count':1},{'file':'d.txt','tokens':5,'word_count':0}]
        result=compare_groups({'metadata':'file,task\na.txt,writing\nb.txt,writing\nc.txt,\nextra.txt,speech\n','column':'task','rows':rows})
        self.assertEqual(result['groups'][0],{'group':'writing','documents':2,'tokens':1000,'word_count':10,'per_thousand':10.0})
        self.assertEqual(result['unmatched'],['d.txt']);self.assertEqual(result['missing_group'],['c.txt']);self.assertEqual(result['unused_metadata'],['extra.txt'])
    def test_duplicate_and_ambiguous_names_rejected(self):
        from learner import compare_groups
        row={'file':'a','tokens':1,'word_count':None}
        with self.assertRaises(InputError):compare_groups({'metadata':'file,task\na,x\na,y','column':'task','rows':[row]})
        with self.assertRaises(InputError):compare_groups({'metadata':'file,task\na,x','column':'task','rows':[row,row]})
