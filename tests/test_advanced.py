import unittest
from unittest.mock import patch
import advanced
from engine import InputError


def sentence(animal, verb):
    return [{'id':1,'word':animal,'lemma':animal,'pos':'NOUN','head':2,'relation':'nsubj'},
            {'id':2,'word':verb,'lemma':verb,'pos':'VERB','head':0,'relation':'root'}]

class AdvancedTests(unittest.TestCase):
    def setUp(self):
        self.docs=[{'name':'one','text':'dog runs dog runs'},{'name':'two','text':'wolf runs cat sleeps'}]
        self.parsed=[(0,sentence('dog','run')),(0,sentence('dog','run')),(1,sentence('wolf','run')),(1,sentence('cat','sleep'))]
        self.p={'documents':self.docs,'language':'en','node':'dog','pos':'NOUN','minimum':1}
    def test_sketch(self):
        r=advanced.grammatical({**self.p,'tool':'sketch'},self.docs,self.parsed)
        self.assertEqual(r['node_count'],2)
        self.assertEqual(r['rows'][0]['relation'],'head:nsubj')
        self.assertEqual(r['rows'][0]['count'],2)
        self.assertAlmostEqual(r['rows'][0]['logdice'],advanced.score(2,2,3))
    def test_difference(self):
        r=advanced.grammatical({**self.p,'tool':'difference','other':'cat'},self.docs,self.parsed)
        self.assertEqual(len(r['rows']),2)
        self.assertEqual({x['difference_per1000'] for x in r['rows']},{1000,-1000})
        self.assertIsNone(next(x for x in r['rows'] if x['lemma']=='run')['logdice_b'])
    def test_thesaurus(self):
        r=advanced.grammatical({**self.p,'tool':'thesaurus'},self.docs,self.parsed)
        self.assertEqual([x['lemma'] for x in r['rows']],['wolf'])
        self.assertAlmostEqual(r['rows'][0]['similarity'],1)
    def test_query(self):
        r=advanced.token_query({'query':'[pos="NOUN"] [lemma="run"]'},self.parsed)
        self.assertEqual(r['total_rows'],3)
        self.assertEqual(r['rows'][2]['match'],'wolf run')
        self.assertEqual(advanced.token_query({'query':'[lemma="run"] []'},self.parsed)['total_rows'],0)
        for q in ['[pos="NOUN"]+','[bogus="foo"]','[word="("]']:
            with self.assertRaises(InputError): advanced.compile_query(q,True)
    def test_distribution(self):
        r=advanced.analyse({**self.p,'tool':'distribution'})
        self.assertEqual(r['count'],2);self.assertEqual(r['tokens'],8);self.assertAlmostEqual(r['dp'],.5)
        self.assertEqual(r['rows'][0]['per_million'],500000)
        self.assertIsNone(advanced.analyse({**self.p,'tool':'distribution','node':'missing'})['dp'])
    def test_dispatch_and_provenance(self):
        with patch.object(advanced,'annotate',return_value=(self.parsed,{'language':'en'})):
            r=advanced.analyse({**self.p,'tool':'sketch'})
        self.assertEqual(r['annotation']['language'],'en')
        self.assertEqual(len(r['documents'][0]['sha256']),64)
    def test_unsupported(self):
        with self.assertRaises(InputError): advanced.analyse({**self.p,'tool':'sketch','language':'unknown-zzz'})

if __name__=='__main__': unittest.main()
