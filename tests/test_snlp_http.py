import json, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from app import Handler

class StatisticalHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.url=f'http://127.0.0.1:{cls.server.server_port}';cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def post(self,p,origin=None):
        headers={'Content-Type':'application/json'}
        if origin:headers['Origin']=origin
        req=Request(self.url+'/api/snlp',json.dumps(p).encode(),headers)
        try:
            with urlopen(req,timeout=30) as r:return r.status,json.load(r)
        except HTTPError as e:return e.code,json.load(e)
    def test_assets_and_navigation(self):
        for path,marker in [('/','id="snlpLab"'),('/snlp.js','Statistical'),('/snlp.css','.snlp-lab'),('/navigation.js','Statistical NLP Lab')]:
            with urlopen(self.url+path) as r:self.assertEqual(r.status,200);self.assertIn(marker,r.read().decode())
    def test_numeric_api(self):
        code,r=self.post({'tool':'regression','X':[[4],[2]],'y':[1,2],'intercept':False});self.assertEqual(code,200,r);self.assertAlmostEqual(r['metrics']['SSE'],1.8)
    def test_invalid_and_cross_origin(self):
        self.assertEqual(self.post({'tool':'matrix','operation':'inverse','A':[[0]]})[0],400);self.assertEqual(self.post({'tool':'edit','a':'a','b':'b'},'https://example.com')[0],403)
    def test_missing_model(self):self.assertEqual(self.post({'tool':'pca','source':'model','model_id':'absent'})[0],400)
