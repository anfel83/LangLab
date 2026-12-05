"""Real loopback HTTP integration; uses an ephemeral port."""
import json, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from app import Handler, MODELS

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.root=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();MODELS.clear()
    def get(self,path):
        with urlopen(self.root+path,timeout=10) as r:return r.read().decode()
    def post(self,path,p,origin=None):
        headers={'Content-Type':'application/json'}
        if origin:headers['Origin']=origin
        req=Request(self.root+path,data=json.dumps(p).encode(),headers=headers)
        try:
            with urlopen(req,timeout=30) as r:return r.status,json.load(r)
        except HTTPError as e:return e.code,json.load(e)
    def test_static(self):
        self.assertIn('LangLab',self.get('/'));self.assertIn('async function api',self.get('/app.js'));self.assertIn(':root',self.get('/style.css'))
    def test_multilingual_end_to_end(self):
        for lang,a,b,mode in [('en','dog','wolf','unicode'),('fr','chien','loup','unicode'),('de','hund','wolf','unicode'),('zh','狗','狼','segmented')]:
            with self.subTest(lang=lang):
                p={'text':self.get('/samples/'+lang),'language':lang,'mode':mode}
                status,r=self.post('/api/analyse',p);self.assertEqual(status,200);self.assertGreater(r['tokens'],0)
                status,m=self.post('/api/train',{**p,'params':{'dimensions':16,'epochs':8,'runs':3}});self.assertEqual(status,200);self.assertEqual(m['provenance'],r['provenance']);self.assertGreater(m['vocabulary'],1)
                status,c=self.post('/api/compare',{'model_id':m['model_id'],'a':a,'b':b});self.assertEqual(status,200);self.assertEqual(c['a'],a);self.assertEqual(len(c['runs']),3);self.assertAlmostEqual(c['distance'],1-c['similarity'])
                status,e=self.post('/api/compare',{'model_id':m['model_id'],'a':'not_present','b':b});self.assertEqual(status,400);self.assertIn('Out of model vocabulary',e['error'])
    def test_invalid_requests(self):
        self.assertEqual(self.post('/api/analyse',{'text':'!!!'})[0],400)
        self.assertEqual(self.post('/api/compare',{'model_id':'expired','a':'a','b':'b'})[0],400)
        self.assertEqual(self.post('/api/analyse',{'text':'a b'},'https://example.invalid')[0],403)
        self.assertEqual(self.post('/api/train',{'text':'a a b b','params':[]})[0],400)
if __name__=='__main__':unittest.main()
