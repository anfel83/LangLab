import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import library

PROFILE = {'age': 24, 'university': 'Example University',
           'country': 'Germany', 'study_field': 'Corpus linguistics'}


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=patch.object(library,'DB',Path(self.tmp.name)/'db.sqlite3'); self.db.start()
        self.token,_=library.sign_in({'username':'alice','password':'correct horse', **PROFILE},True)
    def tearDown(self): self.db.stop(); self.tmp.cleanup(); library.SESSIONS.clear()
    def test_create_corpus_with_over_200_files(self):
        docs=[{'name':f'{i}.txt','language':'en','text':'one two'} for i in range(437)]
        cid=library.operation('/api/library/create',{'name':'Learner texts','documents':docs},self.token)['id']
        self.assertEqual(len(library.operation('/api/library/get',{'id':cid},self.token)['documents']),437)
    def test_research_session_persistence_and_isolation(self):
        snapshot={'version':1,'input':{'text':'example'},'analysis':{'tokens':1},'notes':'my notes'}
        sid=library.operation('/api/library/sessions/save',{'name':'Study','snapshot':snapshot},self.token)['id']
        other,_=library.sign_in({'username':'bob','password':'another pass',**PROFILE},True)
        self.assertEqual(library.operation('/api/library/sessions/list',{},other)['sessions'],[])
        with self.assertRaises(library.LibraryError):library.operation('/api/library/sessions/get',{'id':sid},other)
        library.sign_out(self.token)
        token,_=library.sign_in({'username':'alice','password':'correct horse'})
        self.assertEqual(library.operation('/api/library/sessions/get',{'id':sid},token)['snapshot'],snapshot)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/sessions/save',{'name':'bad','snapshot':{}},token)
    def test_parallel_reviews_persist_and_are_owner_scoped(self):
        cid=library.operation('/api/library/create',{'name':'Pair','kind':'parallel','documents':[{'name':'a.txt','language':'en','text':'Hello.'},{'name':'b.txt','language':'fr','text':'Bonjour.'}]},self.token)['id']
        original={'file_a':'a.txt','file_b':'b.txt','a':'Hello.','b':'Bonjour.','occurrence':1}
        correction={'a':'Hello.','b':'Salut.','words':'hello = salut','verified':True}
        library.operation('/api/library/parallel-reviews/save',{'id':cid,'original':original,'correction':correction},self.token)
        other,_=library.sign_in({'username':'bob','password':'another pass',**PROFILE},True)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/parallel-reviews/list',{'id':cid},other)
        library.sign_out(self.token)
        token,_=library.sign_in({'username':'alice','password':'correct horse'})
        self.assertEqual(library.operation('/api/library/parallel-reviews/list',{'id':cid},token)['reviews'],[{'original':original,'correction':correction}])
        with self.assertRaises(library.LibraryError):library.operation('/api/library/parallel-reviews/save',{'id':cid,'original':original,'correction':{**correction,'verified':'yes'}},token)
    def test_concordance_table_persists_updates_and_isolation(self):
        data={'version':1,'payload':{'query':'cat','documents':[{'name':'one','text':'cat dog'}]},'columns':['Category','Score'],'annotations':{'[0,0,"cat"]':{'Category':'A','Score':'3'}}}
        table_id=library.operation('/api/library/concordances/save',{'name':'Study','data':data},self.token)['id']
        other,_=library.sign_in({'username':'bob','password':'another pass',**PROFILE},True)
        self.assertEqual(library.operation('/api/library/concordances/list',{},other)['tables'],[])
        with self.assertRaises(library.LibraryError):library.operation('/api/library/concordances/get',{'id':table_id},other)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/concordances/save',{'id':table_id,'name':'Overwrite','data':data},other)
        data['annotations']['[0,0,"cat"]']['Score']='4'
        library.operation('/api/library/concordances/save',{'id':table_id,'name':'Study','data':data},self.token)
        library.sign_out(self.token)
        token,_=library.sign_in({'username':'alice','password':'correct horse'})
        self.assertEqual(library.operation('/api/library/concordances/get',{'id':table_id},token)['data'],data)
    def test_persistence_and_isolation(self):
        library.operation('/api/library/folder',{'name':'Books'},self.token)
        folder=library.operation('/api/library/list',{},self.token)['folders'][0]['id']
        cid=library.operation('/api/library/create',{'name':'My corpus','kind':'single','folder_id':folder,'documents':[{'name':'a.txt','language':'en','text':'hello world'},{'name':'b.txt','language':'en','text':'another document'}]},self.token)['id']
        docs=library.operation('/api/library/get',{'id':cid},self.token)['documents']
        self.assertEqual(len(docs),2)
        library.operation('/api/library/save-document',{'id':cid,'document_id':docs[0]['id'],'text':'updated text'},self.token)
        library.operation('/api/library/add-documents',{'id':cid,'documents':[{'name':'c.txt','language':'en','text':'third document'}]},self.token)
        docs=library.operation('/api/library/get',{'id':cid},self.token)['documents']
        self.assertEqual((len(docs),docs[0]['text']),(3,'updated text'))
        token,_=library.sign_in({'username':'bob','password':'another pass', **PROFILE},True)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/get',{'id':cid},token)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/save-document',{'id':cid,'document_id':docs[0]['id'],'text':'stolen'},token)
        library.sign_out(self.token)
        token,_=library.sign_in({'username':'alice','password':'correct horse'})
        self.assertEqual(library.operation('/api/library/get',{'id':cid},token)['corpus']['name'],'My corpus')
    def test_validation(self):
        with self.assertRaises(library.LibraryError):library.sign_in({'username':'alice','password':'wrong pass'})
        with self.assertRaises(library.LibraryError):library.operation('/api/library/create',{'name':'bad','kind':'parallel','documents':[{'name':'en.txt','language':'en','text':'text'}]},self.token)
        with self.assertRaises(library.LibraryError):library.operation('/api/library/list',{},'unknown')

    def test_parallel_storage_supports_arbitrary_language_pairs(self):
        left = {'name': 'left.txt', 'language': 'Русский', 'text': 'Добрый день!'}
        right = {'name': 'right.txt', 'language': 'ไทย', 'text': 'สวัสดีค่ะ'}
        payload = {'name': 'Translations', 'kind': 'parallel', 'documents': [left, right]}
        with self.assertRaisesRegex(library.LibraryError, 'same number'):
            library.operation('/api/library/create', {**payload, 'documents': [left, right, right]}, self.token)
        cid = library.operation('/api/library/create', payload, self.token)['id']
        with self.assertRaisesRegex(library.LibraryError, 'already in this parallel corpus'):
            library.operation('/api/library/add-documents', {'id': cid, 'documents': [right, {**left, 'language': 'en'}]}, self.token)
        saved = library.operation('/api/library/get', {'id': cid}, self.token)['documents']
        self.assertEqual([doc['language'] for doc in saved], ['Русский', 'ไทย'])
        library.operation('/api/library/add-documents', {'id': cid, 'documents': [{**left, 'language': 'русский'}]}, self.token)
        self.assertEqual(library.operation('/api/library/get', {'id': cid}, self.token)['documents'][-1]['language'], 'Русский')

    def test_highlight_persistence_and_document_changes(self):
        cid = library.operation('/api/library/create', {
            'name': 'Corpus', 'documents': [{'name': 'a.txt', 'language': 'en', 'text': '😀 cat and dog'}],
        }, self.token)['id']
        where = {'id': cid, 'document_id': library.operation('/api/library/get', {'id': cid}, self.token)['documents'][0]['id']}
        first = library.operation('/api/library/highlight', {**where, 'start_offset': 2, 'end_offset': 5}, self.token)['highlights'][0]
        library.operation('/api/library/highlight', {**where, 'start_offset': 10, 'end_offset': 13}, self.token)
        revision = library.operation('/api/library/get', {'id': cid}, self.token)['documents'][0]['revision']
        changes = library.operation('/api/library/save-document', {**where, 'text': '😀 a cat and dog', 'base_revision': revision}, self.token)
        self.assertEqual(changes['removed_highlights'], 0)
        self.assertEqual([x['start_offset'] for x in changes['highlights']], [4, 12])
        with self.assertRaisesRegex(library.LibraryError, 'another tab'):
            library.operation('/api/library/highlight', {**where, 'start_offset': 0, 'end_offset': 1, 'base_revision': revision}, self.token)
        other, _ = library.sign_in({'username': 'bob', 'password': 'other password', **PROFILE}, True)
        with self.assertRaises(library.LibraryError):
            library.operation('/api/library/remove-highlight', {**where, 'highlight_id': first['id']}, other)
        changes = library.operation('/api/library/save-document', {**where, 'text': '😀 a kitten and dog'}, self.token)
        self.assertEqual(changes['removed_highlights'], 1)
        remaining = library.operation('/api/library/get', {'id': cid}, self.token)['documents'][0]['highlights']
        self.assertEqual(len(remaining), 1)
        self.assertEqual(changes['highlights'], remaining)
        self.assertEqual(remaining[0]['start_offset'], 15)

    def test_privacy_preference_and_password(self):
        other, _ = library.sign_in({'username': 'alice', 'password': 'correct horse'})
        library.operation('/api/library/preferences', {'hide_username': True}, self.token)
        self.assertTrue(library.operation('/api/library/list', {}, other)['hide_username'])
        library.operation('/api/library/change-password', {
            'current_password': 'correct horse', 'new_password': 'different password',
        }, self.token)
        self.assertTrue(library.operation('/api/library/list', {}, self.token)['hide_username'])
        with self.assertRaises(library.LibraryError):
            library.operation('/api/library/list', {}, other)
        with self.assertRaises(library.LibraryError):
            library.sign_in({'username': 'alice', 'password': 'correct horse'})
        new, _ = library.sign_in({'username': 'alice', 'password': 'different password'})
        self.assertTrue(library.operation('/api/library/list', {}, new)['hide_username'])

    def test_registration_requires_profile_and_admin_is_reserved(self):
        for key in PROFILE:
            incomplete = {name: value for name, value in PROFILE.items() if name != key}
            with self.assertRaises(library.LibraryError):
                library.sign_in({'username': 'candidate', 'password': 'another password', **incomplete}, True)
        with self.assertRaises(library.LibraryError):
            library.sign_in({'username': library.ADMIN_USERNAME.upper(), 'password': 'another password', **PROFILE}, True)
        library.provision_admin('temporary test password')
        admin, _ = library.sign_in({'username': library.ADMIN_USERNAME, 'password': 'temporary test password'})
        self.assertTrue(library.operation('/api/library/list', {}, admin)['is_admin'])
        ordinary, _ = library.sign_in({'username': 'candidate', 'password': 'another password',
                                       'is_admin': True, **PROFILE}, True)
        self.assertFalse(library.operation('/api/library/list', {}, ordinary)['is_admin'])
        with self.assertRaises(library.AccessDenied):
            library.operation('/api/library/admin/registrations', {}, ordinary)
        profiles = library.operation('/api/library/admin/registrations', {}, admin)['registrations']
        self.assertIn({'username': 'candidate', **PROFILE}, profiles)
        self.assertFalse(any(row['username'] == library.ADMIN_USERNAME for row in profiles))
        with library.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM administrator').fetchone()[0], 1)
