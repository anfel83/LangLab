import unittest, math
import numpy as np
from snlp_lab import analyse
from engine import InputError

class SemanticQueryTests(unittest.TestCase):
    def calc(self, **kw):
        return analyse(dict(tool='semantics',source='corpus',corpus={'text':'gobierno debate leyes. gobierno aprueba leyes. perro come carne. perro gato come. gobierno debate reformas. perro gato carne.','language':'es'},vocabulary=50,window=2,k=2,reduce=False,weighting='counts',**kw))
    def test_1000_word_vocabulary_and_query(self):
        text=' '.join('word'+str(i) for i in range(1000))
        result=analyse({'tool':'semantics','corpus':{'text':text,'language':'en'},
                        'vocabulary':1000,'window':1,'k':2,'weighting':'ppmi',
                        'reduce':False,'query':'word999'})
        self.assertEqual(len(result['semantic_query']['vocabulary']),1000)
        self.assertEqual(result['semantic_query']['word'],'word999')
        self.assertGreater(len(result['semantic_query']['neighbours']),0)
        with self.assertRaises(InputError):
            analyse({'tool':'semantics','corpus':{'text':text},'vocabulary':1001})

    def test_query_changes_neighbours_not_global(self):
        a=self.calc(query='gobierno')['semantic_query'];b=self.calc(query='perro')['semantic_query']
        self.assertEqual(a['word'],'gobierno');self.assertEqual(b['word'],'perro')
        self.assertNotEqual(a['neighbours'][0]['word'],b['neighbours'][0]['word'])
        self.assertEqual(a['count'],3);self.assertEqual(b['count'],3)
        self.assertEqual(self.calc(query='gobierno')['metrics'],self.calc(query='perro')['metrics'])
    def test_exact_cosine_and_coordinate_audit(self):
        a=self.calc(query='gobierno',neighbours=3)['semantic_query'];self.assertEqual(len(a['neighbours']),3)
        for n in a['neighbours']:
            self.assertAlmostEqual(n['target_norm']*n['neighbour_norm'],n['denominator'])
            self.assertAlmostEqual(n['dot']/n['denominator'],n['cosine'])
        p=a['pair'];r=np.array([row[1:] for row in p['components']['rows']]);self.assertAlmostEqual(r[:,2].sum(),p['dot']);self.assertAlmostEqual(np.linalg.norm(r[:,0]),p['target_norm']);self.assertAlmostEqual(np.linalg.norm(r[:,1]),p['neighbour_norm'])
        self.assertEqual(p['word'],a['neighbours'][0]['word'])
    def test_vocabulary_matches_calculation(self):
        a=self.calc(vocabulary_only=True)['vocabulary'];b=self.calc(query='gobierno')['semantic_query']['vocabulary'];self.assertEqual(a,b);self.assertIn({'word':'gobierno','count':3},a)
    def test_invalid_query_and_limit(self):
        for kw in [dict(query='not-present'),dict(neighbours=0),dict(neighbours=51)]:
            with self.assertRaises(InputError):self.calc(**kw)
    def test_weighting_audit(self):
        p=dict(tool='semantics',source='corpus',corpus={'text':'gobierno leyes. gobierno leyes. perro gato. perro carne.','language':'es'},vocabulary=50,window=1,k=2,reduce=False,query='gobierno')
        for weighting in ('counts','pmi','ppmi','tfidf'):
            s=analyse({**p,'weighting':weighting})['semantic_query'];audit=s['context_audit']['rows']
            if weighting=='tfidf':
                for _,tf,df,D,idf,weight in audit:self.assertAlmostEqual(idf,math.log((1+D)/(1+df))+1);self.assertAlmostEqual(weight,tf*idf)
            else:
                for _,joint,rm,cm,N,pmi,ppmi,weight in audit:
                    if joint:self.assertAlmostEqual(pmi,math.log2(joint*N/(rm*cm)));self.assertAlmostEqual(ppmi,max(0,pmi))
                    else:self.assertIsNone(pmi)
                    self.assertAlmostEqual(weight,{'counts':joint,'pmi':pmi or 0,'ppmi':ppmi}[weighting])
        s=analyse({**p,'weighting':'counts','reduce':True,'k':1})['semantic_query'];self.assertEqual(s['dimensions'],1)
    def test_zero_vector(self):
        s=analyse({'tool':'semantics','corpus':{'text':'solo. a b. a b.','language':'en'},'query':'solo','weighting':'counts','reduce':False})['semantic_query'];self.assertEqual(s['norm'],0);self.assertEqual(s['neighbours'],[]);self.assertIn('undefined',s['warning'])

class SemanticQueryHTTPTests(unittest.TestCase):
    def test_vocabulary_and_query_http(self):
        import json, threading
        from http.server import ThreadingHTTPServer
        from urllib.request import urlopen, Request
        from app import Handler
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}/api/snlp'
        try:
            p={'tool':'semantics','source':'corpus','corpus':{'text':'gobierno leyes. gobierno debate leyes. perro gato. perro come gato.','language':'es'},'vocabulary':50,'window':2,'weighting':'counts','reduce':False}
            def post(params):
                with urlopen(Request(base,json.dumps(params).encode(),{'Content-Type':'application/json'}),timeout=15) as response:
                    self.assertEqual(response.status,200);return json.load(response)
            v=post({**p,'vocabulary_only':True})['vocabulary']
            a=post({**p,'query':'gobierno','neighbours':2})['semantic_query'];b=post({**p,'query':'perro','neighbours':2})['semantic_query']
            self.assertEqual(v,a['vocabulary']);self.assertEqual(a['word'],'gobierno');self.assertEqual(b['word'],'perro')
            self.assertNotEqual(a['neighbours'][0]['word'],b['neighbours'][0]['word']);self.assertEqual(len(a['neighbours']),2)
        finally:server.shutdown();server.server_close();thread.join()
