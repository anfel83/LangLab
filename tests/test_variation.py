import unittest
from snlp_lab import analyse,InputError

def doc(text,region='Ontario',year=1990,**kw):
    return dict(name=kw.pop('name','example'),text=text,region=region,year=year,variety='Canadian English',genre=kw.pop('genre','news'),language='en',mode='unicode',**kw)

def request(**kw):
    return dict(tool='variation',documents=[doc('colour colour color centre'),doc('colour color',year=2020),doc('color center',region='Alberta',year=2020)],forms=['colour','color'],**kw)

class VariationTests(unittest.TestCase):
    def test_pooled_counts_and_denominators(self):
        r=analyse(request(group='region'));a,b=r['groups'];self.assertEqual(a['label'],'Alberta');self.assertEqual(b['label'],'Ontario');self.assertEqual(b['counts'],[3,2]);self.assertEqual(b['tokens'],6);self.assertEqual(b['documents'],2);self.assertEqual(b['rates'],[500000,2/6*1000000]);self.assertEqual(b['shares'],[60,40]);self.assertEqual(len(r['documents'][0]['sha256']),64)
    def test_history(self):
        r=analyse(request(group='region_period',period=10,base=1000));g=r['groups'];self.assertEqual([x['label'] for x in g],['Alberta · 2020–2029','Ontario · 1990–1999','Ontario · 2020–2029']);self.assertEqual(r['changes'][0]['difference'],0);self.assertEqual(r['changes'][1]['difference'],250);self.assertEqual(r['changes'][1]['relative_percent'],100)
    def test_filters_and_missing(self):
        p=request(group='period',filters={'genre':'news'},from_year=1990,to_year=2020);p['documents']+=[doc('color',year=None),doc('colour',genre='fiction'),doc('colour',year=1980)];r=analyse(p);self.assertEqual(len(r['excluded']),3);self.assertEqual(len(r['groups']),2)
        p=request(group='region');p['documents'].append(doc('colour',region=''));r=analyse(p);self.assertEqual(r['excluded'][0]['reason'],'Missing grouping metadata')
    def test_phrases_and_exact_tokens(self):
        p=request();p['documents']=[doc('Colour colourful color. New York. new. York new york')];p['forms']=['colour','new york'];r=analyse(p);self.assertEqual(r['groups'][0]['counts'],[1,2]);self.assertEqual(r['groups'][0]['tokens'],9);self.assertTrue(any('Phrase occurrences' in x for x in r['warnings']))
    def test_zero_and_case(self):
        p=request(fold=False);p['documents']=[doc('Colour colourful')];r=analyse(p);self.assertEqual(r['groups'][0]['counts'],[0,0]);self.assertEqual(r['groups'][0]['shares'],[None,None])
    def test_zero_baseline(self):
        p=request(group='period');p['documents']=[doc('color',year=1990),doc('colour',year=2000)];r=analyse(p);self.assertIsNone(r['changes'][0]['relative_percent']);self.assertEqual(r['changes'][0]['difference'],1000000)
    def test_invalid_inputs(self):
        for kw in [dict(period=3),dict(group='unknown'),dict(from_year=2020,to_year=1900),dict(filters={'unknown':'X'}),dict(base=0)]:
            with self.subTest(kw=kw),self.assertRaises(InputError):analyse(request(**kw))
        p=request();p['forms']=['colour','COLOUR'];self.assertRaises(InputError,analyse,p)
        p=request();p['documents']=[doc('color',year='1990')];self.assertRaises(InputError,analyse,p)
    def test_no_matching_documents(self):
        self.assertRaises(InputError,analyse,request(filters={'region':'Missing'}))
    def test_duplicate_warning(self):
        p=request();p['documents']=[doc('color'),doc('color',region='Alberta')];self.assertTrue(any('Duplicate document' in w for w in analyse(p)['warnings']))
