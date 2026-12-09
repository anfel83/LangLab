"""Local integration tests using the real server, cached synthetic vectors, no downloads."""
import json, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
import numpy as np
from gensim.models import KeyedVectors
from app import Handler, PRETRAINED
import app, parallel, ud_parser
from engine import InputError
from corpus_search import search

class MultilingualHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.worker=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.worker.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.worker.join()
    def request(self,path,p=None):
        req=Request(self.base+path,data=None if p is None else json.dumps(p).encode(),headers={'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=45) as r:return r.status,json.load(r)
        except HTTPError as e:return e.code,json.load(e)
    def test_pretrained_guard(self):
        name='glove-wiki-gigaword-50'
        vectors=KeyedVectors(2);vectors.add_vectors(['dog','cat'],np.array([[1.,0.],[0.,1.]],dtype=np.float32))
        with patch.dict(PRETRAINED,{name:vectors}):
            for lang in ['de','ar','zh','ja','und']:
                code,data=self.request('/api/pretrained',{'text':'hund katze hund','language':lang,'model_name':name})
                self.assertEqual(code,400,data);self.assertIn('English GloVe',data['error'])
            code,data=self.request('/api/pretrained',{'text':'dog cat dog','language':'en','model_name':name})
            self.assertEqual(code,200,data)
    def test_chinese_train(self):
        code,data=self.request('/api/train',{'text':'我喜欢学习语言。语言学习很有趣。'*60,'language':'zh','params':{'dimensions':8,'epochs':12,'runs':1}})
        self.assertEqual(code,200,data);self.assertEqual(data['provenance']['language'],'zh');self.assertIn('ICU',data['provenance']['tokenisation_detail'])
        self.assertGreater(data['vocabulary'],2)
    def test_missing_stanza_catalogue(self):
        with patch.object(ud_parser,'languages',side_effect=InputError('Catalogue unavailable')):
            code,data=self.request('/api/ud/languages')
            self.assertEqual(code,400);self.assertIn('Catalogue unavailable',data['error'])
    def test_contextual_outside_coverage(self):
        if not parallel.MODEL_ID.lower().endswith('paraphrase-multilingual-minilm-l12-v2'):
            self.skipTest('Different local encoder: this test is specific to documented MiniLM coverage')
        code,data=self.request('/api/contextual',{'a':'hello','b':'nuqneH','language_a':'en','language_b':'tlh'})
        self.assertEqual(code,400,data);self.assertIn('Outside documented language coverage',data['error'])
    def test_stanza_processor_coverage(self):
        packages={'default':{'tokenize':'default','pos':'default','lemma':'default','depparse':'default'}}
        with patch.object(ud_parser,'available_languages',return_value={'de':{'packages':packages},'xx':{'packages':{'default':{'tokenize':'default'}}}}):
            self.assertEqual(ud_parser.language_code('de')[0],'de')
            with self.assertRaises(InputError):ud_parser.language_code('xx')
    def test_whole_word_offsets(self):
        s='😀我喜欢学习语言。'
        r=search({'text':s,'query':'学习','whole_word':True})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['results'][0]['offset'],s.index('学习'))

if __name__=='__main__':unittest.main()
