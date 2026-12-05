import hashlib, io, zipfile, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import catalogue, library, remote_corpus
from engine import InputError

class CorpusAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=patch.object(library,'DB',Path(self.temp.name)/'db');self.db.start()
        self.token,_=library.sign_in({'username':'test','password':'test password','age':24,'university':'Test','country':'DE','study_field':'linguistics'},True)
    def tearDown(self):
        library.SESSIONS.clear();self.db.stop();self.temp.cleanup()
    def test_brown_import(self):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as archive:
            archive.writestr('brown/ca01','Cats/nns run/vb ./.\n')
            archive.writestr('brown/ca02','Dogs/nns run/vb ./.\n')
            archive.writestr('brown/cb01','Other/jj words/nns ./.\n')
        raw=buffer.getvalue()
        with patch.object(catalogue,'BROWN_SHA256',hashlib.sha256(raw).hexdigest()),patch.object(catalogue,'download',return_value=raw):
            cid=catalogue.import_corpus({'source_id':'brown-news','accepted':True},self.token)['id']
        saved=library.operation('/api/library/get',{'id':cid},self.token)
        self.assertEqual([d['text'] for d in saved['documents']],['Cats run .\n','Dogs run .\n'])
        self.assertEqual(saved['source']['split'],'news')
    def test_checksum(self):
        with self.assertRaises(InputError):catalogue.brown_documents(b'bad','a')
    def test_remote_wordlist_and_permissions(self):
        p={'key':'testkey123','corpus':'preloaded/bnc2','method':'wordlist','accepted':True}
        with patch.object(remote_corpus,'fetch',return_value={'Items':[{'str':'test','freq':42}]}) as fetch:
            for invalid,token in [(p,'invalid'),({**p,'accepted':False},self.token),({**p,'corpus':'https://example.com'},self.token),({**p,'method':'download'},self.token)]:
                with self.assertRaises(ValueError):remote_corpus.query(invalid,token)
            fetch.assert_not_called()
            r=remote_corpus.query(p,self.token)
            self.assertEqual(r['rows'],[{'word':'test','frequency':42}]);self.assertEqual(fetch.call_args.args[1]['wlmaxitems'],100)
            self.assertNotIn(p['key'],str(r))
    def test_remote_concordance(self):
        p={'key':'testkey123','corpus':'preloaded/bnc2','method':'view','term':'[lemma="book"]','accepted':True}
        with patch.object(remote_corpus,'fetch',return_value={'Lines':[{'Left':[{'str':'the '}],'Kwic':[{'str':'book'}],'Right':[{'str':' is here'}]}],'concsize':42,'finished':1}) as fetch:
            result=remote_corpus.query(p,self.token)
            self.assertEqual(result['rows'][0],{'left':'the ','match':'book','right':' is here'});self.assertEqual(fetch.call_args.args[1]['pagesize'],50)
