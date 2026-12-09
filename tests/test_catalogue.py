import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import catalogue
import library
from engine import InputError

FIXTURE = ('# sent_id = fixture-1\n# text = Cats run.\n'
           '1\tCats\tcat\tNOUN\t_\t_\t2\tnsubj\t_\t_\n'
           '2\trun\trun\tVERB\t_\t_\t0\troot\t_\t_\n'
           '3\t.\t.\tPUNCT\t_\t_\t2\tpunct\t_\t_\n\n').encode()
PROFILE={'age':24,'university':'Test University','country':'Germany','study_field':'Linguistics'}
ARTICLES = ['Les chats courent.\n\nLes chiens aussi.', 'Les oiseaux volent.']
WIKI_ROWS = [{'row_idx': i + 4, 'truncated_cells': [], 'row': {
    'id': str(i + 10), 'title': f'Article {i + 1}',
    'url': f'https://fr.wikipedia.org/wiki/Article_{i + 1}', 'text': text,
}} for i, text in enumerate(ARTICLES)]
WIKI_FIXTURE = json.dumps({'rows': WIKI_ROWS}).encode()

class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=patch.object(library,'DB',Path(self.temp.name)/'library.sqlite3'); self.db.start()
        self.token,_=library.sign_in({'username':'researcher','password':'test password',**PROFILE},True)
    def tearDown(self):
        library.SESSIONS.clear(); self.db.stop(); self.temp.cleanup()
    def test_entries(self):
        self.assertEqual(len(catalogue.ENTRIES),len(catalogue.BY_ID))
        direct=[e for e in catalogue.ENTRIES if e['id'].startswith('ud-') and 'download' in e]
        self.assertEqual(len(direct),12)
        for e in direct:
            self.assertTrue(e['download'].startswith('https://raw.githubusercontent.com/UniversalDependencies/'))
            self.assertIn('/r2.18/',e['download'])
        self.assertEqual(len([e for e in catalogue.ENTRIES if e.get('format') == 'brown']), 15)
        self.assertEqual({e['hf_config'] for e in catalogue.ENTRIES if 'hf_config' in e},
                         {f'20231101.{language}' for language in ('en', 'fr', 'de', 'es', 'pt', 'it', 'nl', 'sv', 'fi', 'ar', 'zh', 'ja')})

    def test_wikipedia_preserves_articles_and_attribution(self):
        with patch.object(catalogue, 'download', return_value=WIKI_FIXTURE) as fetch:
            cid = catalogue.import_corpus({'source_id': 'hf-wikipedia-fr', 'accepted': True,
                                            'start_article': 5, 'article_count': 2}, self.token)['id']
            fetch.assert_called_once_with('https://datasets-server.huggingface.co/rows?'
                                          'dataset=wikimedia%2Fwikipedia&config=20231101.fr&split=train&offset=4&length=2')
        saved = library.operation('/api/library/get', {'id': cid}, self.token)
        self.assertEqual([doc['text'] for doc in saved['documents']], ARTICLES)
        source = saved['source']
        self.assertEqual(source['dataset'], 'wikimedia/wikipedia')
        self.assertEqual(source['retrieved_articles'], 2)
        self.assertEqual(source['documents'][0]['source'], 'https://fr.wikipedia.org/wiki/Article_1')
        self.assertEqual(source['documents'][1]['sha256'], hashlib.sha256(ARTICLES[1].encode()).hexdigest())
        self.assertEqual(source['source_sha256'], hashlib.sha256(WIKI_FIXTURE).hexdigest())

    def test_wikipedia_rejects_truncated_articles_before_saving(self):
        raw = json.dumps({'rows': [WIKI_ROWS[0], {**WIKI_ROWS[1], 'truncated_cells': ['text']}]}).encode()
        with patch.object(catalogue, 'download', return_value=raw):
            with self.assertRaisesRegex(InputError, 'No corpus was saved'):
                catalogue.import_corpus({'source_id': 'hf-wikipedia-fr', 'accepted': True,
                                         'start_article': 5, 'article_count': 2}, self.token)
        self.assertEqual(library.operation('/api/library/list', {}, self.token)['corpora'], [])
    def test_import_persists_metadata(self):
        with patch.object(catalogue,'download',return_value=FIXTURE) as fetch:
            cid=catalogue.import_corpus({'source_id':'ud-en_ewt','accepted':True},self.token)['id']
            fetch.assert_called_once_with(catalogue.BY_ID['ud-en_ewt']['download'])
        saved=library.operation('/api/library/get',{'id':cid},self.token)
        self.assertEqual(saved['documents'][0]['text'],'Cats run.\n')
        self.assertEqual(saved['source']['source_sha256'],hashlib.sha256(FIXTURE).hexdigest())
        self.assertEqual(saved['source']['imported_text_sha256'],hashlib.sha256(b'Cats run.\n').hexdigest())
        other,_=library.sign_in({'username':'other','password':'test password',**PROFILE},True)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/get',{'id':cid},other)
    def test_no_fetch_before_permission(self):
        with patch.object(catalogue,'download') as fetch:
            for payload,token in [({'source_id':'ud-en_ewt','accepted':True},'bad'),({'source_id':'ud-en_ewt'},self.token),({'source_id':'opus','accepted':True},self.token),({'source_id':'https://example.com','accepted':True},self.token)]:
                with self.assertRaises(ValueError):catalogue.import_corpus(payload,token)
            fetch.assert_not_called()
    def test_invalid_source_no_write(self):
        with patch.object(catalogue,'download',return_value=b'<html>not a corpus</html>'):
            with self.assertRaises(InputError):catalogue.import_corpus({'source_id':'ud-en_ewt','accepted':True},self.token)
        self.assertEqual(library.operation('/api/library/list',{},self.token)['corpora'],[])
        with self.assertRaises(InputError):catalogue.sentence_text(FIXTURE.replace(b'# text = Cats run.\n',b''))
    def test_local_extract(self):
        payload={'source_id':'opus','accepted':True,'name':'My extract','version':'example release','licence':'user-declared terms','dataset_url':'https://opus.nlpl.eu/corpora','language':'zh','mode':'segmented','documents':[{'name':'one.txt','text':'猫 跑\n狗 跑'}]}
        with patch.object(catalogue,'download') as fetch:
            cid=catalogue.import_local(payload,self.token)['id']; fetch.assert_not_called()
        data=library.operation('/api/library/get',{'id':cid},self.token)
        self.assertEqual(data['source']['tokenisation'],'segmented');self.assertEqual(data['documents'][0]['text'],'猫 跑\n狗 跑')
        self.assertIn('User-supplied',data['source']['licence_note'])
        with self.assertRaises(InputError):catalogue.import_local({**payload,'source_id':'bnc2014-written'},self.token)
        with self.assertRaises(InputError):catalogue.import_local({**payload,'dataset_url':'javascript:alert(1)'},self.token)
