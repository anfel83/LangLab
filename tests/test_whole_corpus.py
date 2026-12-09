import csv
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import library
import corpus_batch as batch
import whole_corpus as whole
import snlp_lab
from engine import InputError
from test_catalogue import PROFILE


class WholeCorpusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=patch.object(library,'DB',Path(self.tmp.name)/'db.sqlite3');self.db.start()
        self.token,_=library.sign_in({'username':'whole-user','password':'test password',**PROFILE},True)
        self.meta={'id':'fixture','version':'1','language':'en','tokenisation':'unicode'}
        docs=[{'name':'one','text':'Cat runs. '*2100+'Final first.'},{'name':'two','text':'Dog runs. '*1200+'Final second.'}]
        with patch.object(batch,'VOLUME_DOCS',1):self.ids=batch.save_volumes('Fixture','en',docs,self.meta,self.token)['ids']
        self.gid=self.ids[0]
    def tearDown(self):
        library.SESSIONS.clear();self.db.stop();self.tmp.cleanup()
    def run_group(self,path,**p):return whole.operation(path,{'corpus_group':self.gid,**p},self.token)
    def test_group_discovery_and_owner(self):
        r=library.operation('/api/library/list',{},self.token)
        self.assertEqual(len(r['corpora']),2);self.assertEqual(len(r['whole_corpora']),1)
        g=r['whole_corpora'][0];self.assertEqual(g['member_ids'],self.ids);self.assertEqual(g['name'],'Fixture');self.assertEqual(g['document_count'],2)
        self.assertIn('Cat runs',self.run_group('/api/library/whole/info')['preview'])
        other,_=library.sign_in({'username':'other','password':'test password',**PROFILE},True)
        with self.assertRaises(library.AccessDenied):whole.operation('/api/analyse',{'corpus_group':self.gid},other)
    def test_pooled_counts_and_boundary(self):
        r=self.run_group('/api/analyse');self.assertEqual(r['tokens'],6604);self.assertEqual(r['sentences'],3302)
        self.assertEqual(r['rows'][0]['word'],'runs');self.assertEqual(r['rows'][0]['count'],3300)
        n=self.run_group('/api/ngrams',n=2);self.assertEqual(n['total'],3302)
        self.assertEqual({x['text']:x['count'] for x in n['rows']},{'cat runs':2100,'dog runs':1200,'final first':1,'final second':1})
        r=self.run_group('/api/corpus-tools',tool='collocates',node='runs',window_left=1,window_right=1)
        self.assertEqual(r['occurrences'],3300);self.assertEqual({x['text']:x['count'] for x in r['rows']},{'cat':2100,'dog':1200})
    def test_concordance_pages_and_file(self):
        r=self.run_group('/api/corpus-tools',tool='concordance',query='runs',page_start=2000)
        self.assertEqual(r['total'],3300);self.assertEqual(len(r['rows']),200);self.assertEqual(r['rows'][99]['file'],'one');self.assertEqual(r['rows'][100]['file'],'two')
        d=self.run_group('/api/library/whole/document',document_id=r['rows'][100]['document_id']);self.assertIn('Dog runs',d['text'])
        r=self.run_group('/api/search',query='runs');self.assertEqual(r['total'],3300);self.assertEqual(len(r['results']),200)
    def test_full_analytics_and_csv_sql(self):
        path='/api/library/whole/analytics';r=self.run_group(path,operation='inspect')
        self.assertEqual(r['row_count'],3302);self.assertEqual(len(r['preview']),100);self.assertEqual(sum(r['histograms'][0]['counts']),3302)
        self.assertAlmostEqual(r['summary'][1][5],2.)
        digest=r['provenance']['sha256'];x=self.run_group(path,operation='csv',expected_sha256=digest);self.assertEqual(len(list(csv.reader(io.StringIO(x['csv'])))),3303)
        x=self.run_group(path,operation='sql',query='SELECT COUNT(*) AS n, SUM(tokens) AS total FROM dataset',expected_sha256=digest);self.assertEqual(x['records'],[(3302,6604)])
        for query in ('SELECT * FROM sqlite_master','DROP TABLE dataset','SELECT * FROM dataset'):
            with self.assertRaises(InputError):self.run_group(path,operation='sql',query=query,expected_sha256=digest)
        with library.connect() as db:db.execute("UPDATE documents SET text='Changed text.' WHERE corpus_id=?",(self.ids[1],))
        with self.assertRaisesRegex(InputError,'changed after extraction'):self.run_group(path,operation='csv',expected_sha256=digest)
    def test_old_analytics_limit_removed(self):
        r=snlp_lab.analyse({'tool':'analytics','operation':'corpus','corpus':{'text':'Cat runs. '*3000}})
        stats=snlp_lab.analyse({'tool':'analytics','operation':'inspect','csv':r['csv']})
        self.assertEqual(stats['row_count'],3000)
        with self.assertRaisesRegex(InputError,'2,000 labelled'):snlp_lab.analyse({'tool':'analytics','operation':'knn','csv':r['csv']})
    def test_whole_word2vec_includes_every_document(self):
        corpus, models, info, provenance = whole.train_group(
            {'corpus_group':self.gid,'params':{'dimensions':8,'window':2,'min_count':1,'epochs':3,'runs':1,'seed':42}}, self.token)
        self.assertEqual(provenance['documents'], 2)
        self.assertEqual(sum(corpus.counts.values()), 6604)
        self.assertIn('cat', models[0]); self.assertIn('dog', models[0])
        from engine import compare
        result=compare(corpus,models,'cat','dog',info['parameters'])
        self.assertEqual((result['count_a'],result['count_b']),(2100,1200))
        with library.connect() as db: db.execute("UPDATE documents SET text='Changed text.' WHERE corpus_id=?",(self.ids[1],))
        with self.assertRaisesRegex(InputError,'changed during training'):
            list(corpus.sentences)

    def test_whole_sketch_and_difference_cover_both_documents(self):
        import advanced
        from test_advanced import sentence
        def annotate(docs, lang, strip, progress=None):
            if progress: progress(len(docs[0]['text']),len(docs[0]['text']))
            if docs[0]['name']=='one': return [(0,sentence('cat','run'))], {'language':lang}
            return [(0,sentence('dog','run'))], {'language':lang}
        p={'corpus_group':self.gid,'tool':'sketch','node':'cat','pos':'NOUN','minimum':1}
        with patch.object(advanced,'annotate',side_effect=annotate):
            sketch=whole.advanced_group(p,self.token)
            diff=whole.advanced_group({**p,'tool':'difference','other':'dog'},self.token)
        self.assertEqual(len(sketch['documents']),2)
        self.assertEqual(sketch['rows'][0]['lemma'],'run')
        self.assertEqual((diff['node_count'],diff['other_count']),(1,1))
        self.assertEqual((diff['rows'][0]['count_a'],diff['rows'][0]['count_b']),(1,1))
        self.assertEqual(diff['rows'][0]['example_b']['file_index'],1)

    def test_whole_train_http_dispatch_without_socket(self):
        import json
        from email.message import Message
        from types import SimpleNamespace
        from app import Handler, MODELS
        payload={'corpus_group':self.gid,'params':{'dimensions':8,'window':2,'min_count':1,'epochs':3,'runs':1}}
        body=json.dumps(payload).encode()
        handler=Handler.__new__(Handler)
        handler.path='/api/train'; handler.server=SimpleNamespace(server_port=8765)
        handler.headers=Message(); handler.headers['Content-Type']='application/json'
        handler.headers['Content-Length']=str(len(body)); handler.headers['Cookie']='langlab_session='+self.token
        handler.rfile=io.BytesIO(body); result=[]; handler.result=lambda status, data:result.append((status,data))
        try:
            handler.do_POST()
            self.assertEqual(result[0][0],200)
            self.assertEqual(result[0][1]['provenance']['documents'],2)
            self.assertIn(result[0][1]['model_id'],MODELS)
        finally: MODELS.clear()

    def test_release_separation(self):
        batch.save_volumes('Other release','en',[{'name':'new','text':'Another source.'}],{**self.meta,'version':'2'},self.token)
        r=library.operation('/api/library/list',{},self.token);self.assertEqual(len(r['whole_corpora']),2)
    def test_aggregate_above_old_text_limit(self):
        doc1=('a'*50+' b. ')*21000;doc2=('c'*50+' d. ')*21000
        with patch.object(batch,'VOLUME_DOCS',1):ids=batch.save_volumes('Big','en',[{'name':'big1','text':doc1},{'name':'big2','text':doc2}],{**self.meta,'id':'big'},self.token)['ids']
        r=whole.operation('/api/analyse',{'corpus_group':ids[0]},self.token);self.assertGreater(r['provenance']['characters'],2_000_000);self.assertEqual(r['tokens'],84000)

if __name__=='__main__':unittest.main()
