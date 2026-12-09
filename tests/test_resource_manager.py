import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
from types import SimpleNamespace, ModuleType
import unittest
from unittest.mock import patch
from contextlib import closing
import resource_manager as rm


class LibraryError(ValueError):
    pass
class AccessDenied(LibraryError):
    pass


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'library.sqlite3'
        self.connection = sqlite3.connect(self.db)
        self.addCleanup(self.connection.close)
        self.connection.executescript('CREATE TABLE users(id INTEGER); CREATE TABLE corpora(id INTEGER); CREATE TABLE documents(id INTEGER,text TEXT); INSERT INTO users VALUES (1); INSERT INTO documents VALUES (1,"private corpus");')
        self.connection.commit()
        self.library = SimpleNamespace(DB=self.db, LibraryError=LibraryError, AccessDenied=AccessDenied,
            get_user=lambda token: {'admin':1,'user':2}[token] if token in ('admin','user') else self.denied(),
            connect=lambda: closing(sqlite3.connect(self.db)), is_administrator=lambda db,uid: uid==1)
        self.parallel = SimpleNamespace(MODEL_ID='test/encoder', MODEL_REVISION='abc', ENCODER=None, WORD_ALIGNER=None, LOCK=threading.Lock())
        self.parallel.get_models=lambda: setattr(self.parallel,'ENCODER',object())
        self.ud = SimpleNamespace(PIPELINES={}, LOCK=threading.Lock(), language_code=lambda code:(code,{}), languages=lambda:{'languages':[{'code':'fr'}]})
        self.ud.pipeline_for=lambda code:self.ud.PIPELINES.update({code:object()})
        self.pretrained = {}
        self.train_lock = threading.Lock()

    def denied(self):
        raise LibraryError('Not signed in')

    def op(self, action, token='admin', **payload):
        return rm.operation('/api/library/resource-'+action,payload,token,library=self.library,parallel=self.parallel,ud=self.ud,pretrained=self.pretrained,train_lock=self.train_lock)

    def test_backup_live_wal_and_restore(self):
        self.connection.execute('PRAGMA journal_mode=WAL')
        self.connection.execute('INSERT INTO documents VALUES (2,"committed in WAL")')
        self.connection.commit()
        result=self.op('backup')
        snapshot=self.db.parent/'backups'/result['backup']
        self.assertTrue(snapshot.is_file())
        if os.name=='posix': self.assertEqual(snapshot.stat().st_mode & 0o777,0o600)
        self.assertNotIn('private corpus',json.dumps(result))
        restored=self.db.parent/'restored.sqlite3'
        rm.copy_database(snapshot,restored)
        with closing(sqlite3.connect(restored)) as db:
            self.assertEqual(db.execute('SELECT text FROM documents ORDER BY id').fetchall(), [('private corpus',),('committed in WAL',)])
        with self.assertRaises(FileExistsError): rm.copy_database(snapshot,self.db)
        self.assertEqual(self.connection.execute('SELECT count(*) FROM documents').fetchone()[0],2)

    def test_invalid_database_not_installed(self):
        bad=self.db.parent/'bad.sqlite3'
        with closing(sqlite3.connect(bad)) as db: db.execute('CREATE TABLE unrelated(x)')
        target=self.db.parent/'not-created.sqlite3'
        with self.assertRaises(ValueError): rm.copy_database(bad,target)
        self.assertFalse(target.exists())

    def test_symlink_restore_not_overwritten(self):
        if os.name != 'posix': self.skipTest('POSIX symlink')
        target=self.db.parent/'link.sqlite3';target.symlink_to(self.db)
        with self.assertRaises(FileExistsError): rm.copy_database(self.db,target)
        self.assertTrue(target.is_symlink())

    def test_private_directory(self):
        if os.name != 'posix': self.skipTest('POSIX permissions')
        directory=self.db.parent/'backups';directory.mkdir(mode=0o755);directory.chmod(0o755)
        with self.assertRaises(LibraryError): self.op('backup')
        self.assertEqual(list(directory.iterdir()),[])

    def test_auth_and_no_secret_values(self):
        with patch.dict(os.environ, {'LANGLAB_SMTP_PASSWORD':'never-expose-me'}):
            admin=self.op('status'); user=self.op('status','user')
        self.assertTrue(admin['smtp_configured_fields']['LANGLAB_SMTP_PASSWORD'])
        self.assertNotIn('never-expose-me',json.dumps(admin))
        self.assertNotIn('smtp_configured_fields',user)
        for path in ('status','load','backup'):
            with self.assertRaises(AccessDenied): self.op(path,'anonymous')
        for path in ('load','backup'):
            with self.assertRaises(AccessDenied): self.op(path,'user')

    def test_consent_and_allowlist(self):
        with self.assertRaises(LibraryError): self.op('load',kind='encoder',name='active',accepted=False)
        with self.assertRaises(LibraryError): self.op('load',kind='glove',name='arbitrary-model',accepted=True)
        self.assertIsNone(self.parallel.ENCODER)
        self.assertTrue(self.op('load',kind='encoder',name='active',accepted=True)['encoder']['loaded'])
        self.assertEqual(self.op('load',kind='stanza',name='fr',accepted=True)['stanza_loaded'],['fr'])
        with self.assertRaises(LibraryError): self.op('load',kind='stanza',name='zz',accepted=True)

    def test_lock_busy_and_failure_releases(self):
        self.parallel.LOCK.acquire()
        try:
            with self.assertRaises(LibraryError): self.op('load',kind='encoder',name='active',accepted=True)
        finally: self.parallel.LOCK.release()
        self.parallel.get_models=lambda: (_ for _ in ()).throw(RuntimeError('private token'))
        with self.assertRaisesRegex(LibraryError,'Sentence encoder load failed') as failure:
            self.op('load',kind='encoder',name='active',accepted=True)
        self.assertNotIn('private token',str(failure.exception));self.assertFalse(self.parallel.LOCK.locked())

    def test_shared_glove_loader(self):
        fake=ModuleType('gensim');down=ModuleType('gensim.downloader');calls=[]
        down.load=lambda name: calls.append(name) or object();fake.downloader=down
        with patch.dict(sys.modules, {'gensim':fake,'gensim.downloader':down}):
            for i in range(2): self.op('load',kind='glove',name=rm.GLOVE[0],accepted=True)
        self.assertEqual(calls,[rm.GLOVE[0]])
        self.assertIn(rm.GLOVE[0],self.pretrained)

    def test_optional_simalign_loader(self):
        fake=ModuleType('simalign'); fake.SentenceAligner=lambda **kwargs: object()
        with patch.dict(sys.modules, {'simalign':fake}):
            self.assertTrue(self.op('load',kind='simalign',name='bert',accepted=True)['simalign_loaded'])

if __name__=='__main__': unittest.main()
