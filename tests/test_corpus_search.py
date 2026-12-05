import unittest
from corpus_search import search
from engine import InputError
from ud_parser import analyse

class SearchTests(unittest.TestCase):
    def test_literal_and_word_boundaries(self):
        p={'text':'<ICLE-GE-AUG-0008.1> Cat cats cat.','query':'cat','whole_word':True}
        r=search(p);self.assertEqual(len(r['results']),2);self.assertEqual(r['results'][0]['match'],'Cat')
        p['case_sensitive']=True;self.assertEqual(len(search(p)['results']),1)
    def test_regex_and_invalid(self):
        r=search({'text':'walk walked walking','query':r'walk\w*','search_mode':'regex'})
        self.assertEqual([x['match'] for x in r['results']],['walk','walked','walking'])
        with self.assertRaises(InputError):search({'text':'text','query':'(','search_mode':'regex'})
        with self.assertRaises(InputError):search({'text':'text','query':r'\b','search_mode':'regex'})
    def test_cap_and_cleaning(self):
        self.assertTrue(search({'text':'word '*210,'query':'word'})['truncated'])
        self.assertEqual(search({'text':'<ICLE-GE-AUG-0008.1> hello','query':'ICLE'})['results'],[])
    def test_all_context_matches_are_marked(self):
        text='The people saw people. Other People spoke to people.'
        r=search({'text':text,'query':'people','whole_word':True})
        self.assertEqual(len(r['results']),4)
        for row in r['results']:
            displayed=row['left_parts']+[{'text':row['match'],'matched':True}]+row['right_parts']
            self.assertEqual(''.join(x['text'] for x in displayed),row['left']+row['match']+row['right'])
            self.assertEqual(sum(x['matched'] for x in displayed),4)
        regex_result=search({'text':'walking walk walked','query':r'walk\w*','search_mode':'regex'})
        self.assertEqual(sum(x['matched'] for x in regex_result['results'][1]['left_parts']),1)
        self.assertEqual(sum(x['matched'] for x in regex_result['results'][1]['right_parts']),1)
    def test_sentence_results_have_exact_count(self):
        text='The stream flows near the stream. We see the stream at sunrise.'
        r=search({'text':text,'query':'stream'})
        self.assertEqual(r['total'],3)
        self.assertEqual(len(r['passages']),2)
        displayed=[''.join(p['text'] for p in sentence['parts']) for sentence in r['passages']]
        self.assertEqual(displayed,['The stream flows near the stream.','We see the stream at sunrise.'])
        self.assertEqual(sum(p['matched'] for sentence in r['passages'] for p in sentence['parts']),3)
        separated='stream. '+('nothing '*40)+'stream.'
        self.assertEqual(len(search({'text':separated,'query':'stream'})['passages']),2)
    def test_total_beyond_display_limit(self):
        result=search({'text':'word '*210,'query':'word'})
        self.assertEqual(result['total'],210)
        self.assertTrue(result['truncated'])
        self.assertTrue(result['sentence_truncated'])
        self.assertEqual(sum(p['matched'] for g in result['passages'] for p in g['parts']),200)
    def test_ud_validation(self):
        with self.assertRaises(InputError):analyse({'language':'unknown-zzz','text':'Hi.'})
        with self.assertRaises(InputError):analyse({'language':'en','text':'x'*5001})
