"""Exercise the actual LangLab HTTP handler and session checks with a temporary library."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import app, library

class ResourceHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.patch=patch.object(library,'DB',Path(self.tmp.name)/'library.sqlite3'); self.patch.start();self.addCleanup(self.patch.stop)
        self.sessions=patch.object(library,'SESSIONS',{});self.sessions.start();self.addCleanup(self.sessions.stop)
        library.provision_admin('test-only-password-123')
        with library.connect() as db:
            uid=db.execute('SELECT user_id FROM administrator WHERE slot=1').fetchone()[0]
            db.execute('INSERT INTO users(username,salt,password) VALUES(?,?,?)',('resource-test-user',b'fake-salt',b'fake-hash'))
            user=db.execute('SELECT id FROM users WHERE username=?',('resource-test-user',)).fetchone()[0]
        library.SESSIONS.update({'resource-admin-test':uid,'resource-user-test':user})
        self.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        self.root=f'http://127.0.0.1:{self.server.server_port}'
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop)
    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def request(self,path,payload=None,token=None,origin=None):
        headers={}
        if payload is not None: headers['Content-Type']='application/json'
        if token: headers['Cookie']='langlab_session='+token
        if origin: headers['Origin']=origin
        req=Request(self.root+path,data=None if payload is None else json.dumps(payload).encode(),headers=headers)
        try:
            with urlopen(req,timeout=20) as res:return res.status,res.read().decode(),res.headers
        except HTTPError as error:return error.code,error.read().decode(),error.headers
    def test_resource_navigation_assets(self):
        status,html,headers=self.request('/')
        self.assertEqual(status,200);self.assertIn('id="resourceManager"',html);self.assertIn('src="/resources.js"',html)
        self.assertIn("script-src 'self'",headers['Content-Security-Policy'])
        status,js,_=self.request('/resources.js');self.assertEqual(status,200);self.assertIn('/api/library/resource-load',js)
        status,nav,_=self.request('/navigation.js');self.assertEqual(status,200);self.assertIn("['Resource Manager', ['Resource Manager']]",nav)
    def test_permissions_and_real_backup(self):
        path='/api/library/resource-'
        self.assertEqual(self.request(path+'status',{})[0],403)
        self.assertEqual(self.request(path+'backup',{},'resource-user-test')[0],403)
        self.assertEqual(self.request(path+'load',{'accepted':True,'kind':'encoder','name':'active'},'resource-user-test')[0],403)
        self.assertEqual(self.request(path+'backup',{},'resource-admin-test','https://example.invalid')[0],403)
        status,body,_=self.request(path+'status',{},'resource-user-test');self.assertEqual(status,200);self.assertFalse(json.loads(body)['administrator']);self.assertNotIn('smtp_configured_fields',json.loads(body))
        status,body,_=self.request(path+'backup',{},'resource-admin-test');self.assertEqual(status,200,body)
        self.assertTrue((library.DB.parent/'backups'/json.loads(body)['backup']).is_file())
        self.assertEqual(self.request(path+'load',{'kind':'encoder','name':'active','accepted':False},'resource-admin-test')[0],400)
