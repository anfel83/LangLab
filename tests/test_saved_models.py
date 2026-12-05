import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import library
import saved_models
from engine import Corpus, train, compare, InputError

PROFILE={'age':24,'university':'Example','country':'Germany','study_field':'Linguistics'}

class SavedModelTests(unittest.TestCase):
    def test_roundtrip_isolation_and_mismatched_corpus(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(library,'DB',Path(tmp)/'db.sqlite3'):
            token,_=library.sign_in({'username':'alice','password':'correct horse',**PROFILE},True)
            uid=library.get_user(token)
            text='cat dog bird. dog bird cat. bird cat dog. '*30
            data={'text':text,'language':'en','mode':'unicode','fold':True,'strip_headers':True}
            corpus=Corpus.from_request(data)
            models,info=train(corpus,{'dimensions':8,'runs':2,'epochs':3})
            sid=library.operation('/api/library/sessions/save',{'name':'Model','snapshot':{'version':1,'input':data,'analysis':corpus.report(),'model':info}},token)['id']
            saved_models.save(uid,sid,(corpus,models,info['parameters']))
            restored,loaded,params,_=saved_models.load(uid,sid)
            for a,b in zip(models,loaded):np.testing.assert_array_equal(a.vectors,b.vectors)
            self.assertEqual(compare(corpus,models,'cat','dog',info['parameters'])['runs'],compare(restored,loaded,'cat','dog',params)['runs'])
            other,_=library.sign_in({'username':'bob','password':'another pass',**PROFILE},True)
            with self.assertRaises(library.LibraryError):saved_models.load(library.get_user(other),sid)
            with self.assertRaises(InputError):saved_models.save(uid,sid,(Corpus.from_request({**data,'text':'different text'}),models,params))
            library.SESSIONS.clear()

if __name__=='__main__':unittest.main()
