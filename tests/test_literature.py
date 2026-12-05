import io, json, unittest
from urllib.error import URLError
from engine import InputError
from literature import search

class LiteratureSearchTests(unittest.TestCase):
    def test_metadata_and_direct_doi(self):
        data={'message':{'items':[{'DOI':'10.1234/abc','title':['Test & Study'],'author':[{'given':'A','family':'Researcher'}],'published':{'date-parts':[[2020]]},'container-title':['Journal']},{'title':['Missing DOI']}]}}
        def opener(request,timeout):
            self.assertIn('query.bibliographic=',request.full_url);self.assertEqual(timeout,15)
            return io.BytesIO(json.dumps(data).encode())
        result=search('learner English',opener)
        self.assertEqual(len(result['results']),1)
        self.assertEqual(result['results'][0]['url'],'https://doi.org/10.1234/abc')
        self.assertEqual(result['results'][0]['authors'],['A Researcher'])
    def test_empty_and_network_error(self):
        with self.assertRaises(InputError):search('')
        def fail(*args,**kwargs):raise URLError('offline')
        with self.assertRaises(InputError):search('test',fail)
