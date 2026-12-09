import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import corpus_batch as batch
import catalogue
import library
from engine import Corpus, InputError
from corpus_tools import explore
from test_catalogue import FIXTURE, PROFILE


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = patch.object(library,'DB',self.root/'library.sqlite3')
        self.db.start()
        self.token,_=library.sign_in({'username':'researcher','password':'test password',**PROFILE},True)
        self.meta={'id':'fixture','version':'1','language':'en','tokenisation':'unicode'}

    def tearDown(self):
        library.SESSIONS.clear();self.db.stop();self.tmp.cleanup()

    def zip(self, name, text, encoding='utf-8'):
        p=self.root/(name+'.zip')
        with zipfile.ZipFile(p,'w') as archive:
            archive.writestr(name+'.txt',text.encode(encoding))
        return p

    def list(self):
        return library.operation('/api/library/list',{},self.token)['corpora']

    def save(self, docs, meta=None):
        return batch.save_volumes('Fixture','en',docs,meta or self.meta,self.token,folder_name='Downloaded corpora')

    def test_starter_catalogue_sources(self):
        for lang,slug in batch.STARTER.items():
            self.assertEqual(catalogue.BY_ID['hf-wikipedia-'+lang]['language'],lang)
            self.assertEqual(catalogue.BY_ID['ud-'+slug]['language'],lang)
        self.assertEqual(len(batch.STARTER),12)

    def test_volume_save_and_real_analysis(self):
        docs=[{'name':f'doc-{i}.txt','text':f'Cat runs with dog number {i}.','language':'en'} for i in range(5)]
        with patch.object(batch,'VOLUME_DOCS',2): result=self.save(docs)
        self.assertEqual(len(result['ids']),3);self.assertEqual(result['documents'],5)
        read=[]
        for cid in result['ids']:
            saved=library.operation('/api/library/get',{'id':cid},self.token)
            read += [{k:d[k] for k in ('name','text','language')} for d in saved['documents']]
            self.assertEqual(saved['source']['volume_count'],3)
            self.assertEqual(saved['source']['document_count'],len(saved['documents']))
            c=Corpus.from_request({'text':'\n\n'.join(d['text'] for d in saved['documents']),'language':'en'})
            self.assertEqual(c.counts['cat'],len(saved['documents']))
            r=explore({'tool':'collocates','node':'dog','window':3,'documents':saved['documents']})
            self.assertEqual(r['occurrences'],len(saved['documents']))
        self.assertEqual(read,docs)
        repeat=self.save(docs)
        self.assertEqual(repeat['documents'],0);self.assertEqual(repeat['duplicates'],5)
        self.assertEqual(len(self.list()),3)

    def test_owner_scoped_duplicate_and_no_overwrite(self):
        existing=library.operation('/api/library/create',{'name':'Original','documents':[{'name':'old.txt','text':'Same text.','language':'en'}]},self.token)['id']
        result=self.save([{'name':'different.txt','text':'Same text.\n'},{'name':'new.txt','text':'Another document.'}])
        self.assertEqual((result['documents'],result['duplicates']),(2,0))
        repeated=self.save([{'name':'different.txt','text':'Same text.\n'}])
        self.assertEqual((repeated['documents'],repeated['duplicates']),(0,1))
        self.assertEqual(library.operation('/api/library/get',{'id':existing},self.token)['documents'][0]['text'],'Same text.')
        other,_=library.sign_in({'username':'other','password':'test password',**PROFILE},True)
        r=batch.save_volumes('Other','en',[{'name':'x','text':'Same text.'}],self.meta,other)
        self.assertEqual(r['documents'],1)

    def test_distinct_source_documents_with_identical_text_are_preserved(self):
        docs=[{'name':'one','text':'Same text.'},{'name':'two','text':'Same text.'}]
        result=self.save(docs)
        self.assertEqual((result['documents'],result['duplicates']),(2,0))
        self.assertEqual(self.save(docs)['duplicates'],2)
        with self.assertRaisesRegex(InputError,'Existing source document differs'):
            self.save([{'name':'one','text':'Changed text.'}])

    def test_invalid_last_document_rolls_back_even_after_flush(self):
        docs=[{'name':'a','text':'One cat.'},{'name':'b','text':'Two cats.'},{'name':'c','text':''}]
        with patch.object(batch,'VOLUME_DOCS',1),self.assertRaises(InputError):self.save(docs)
        self.assertEqual(self.list(),[])
        self.assertEqual(library.operation('/api/library/list',{},self.token)['folders'],[])

    def test_repeated_id_with_conflicting_text_rolls_back(self):
        with self.assertRaisesRegex(InputError,'Conflicting'):
            self.save([{'name':'a','text':'One cat.'},{'name':'a','text':'Different cat.'}])
        self.assertEqual(self.list(),[])

    def test_catalogue_batch_uses_real_persistence(self):
        with patch.object(catalogue,'download',return_value=FIXTURE):
            result=batch.catalogue_source('ud-en_ewt',self.token,'Downloaded corpora')
        saved=library.operation('/api/library/get',{'id':result['ids'][0]},self.token)
        self.assertEqual(saved['documents'][0]['text'],'Cats run.\n')
        self.assertEqual(saved['source']['id'],'ud-en_ewt')

    def test_linear_source_markers_and_reject_database_rows(self):
        p=self.zip('linear','##42 Cats run @ @ dogs run. <p> Birds fly.\n##43 Another text.\n')
        docs=list(batch.linear_documents(p,'en'))
        self.assertEqual([x['name'] for x in docs],['text-42.txt','text-43.txt'])
        self.assertIn('\n@ @\n',docs[0]['text'])
        self.assertNotIn('<p>',docs[0]['text'])
        with self.assertRaisesRegex(InputError,'token database'):
            list(batch.linear_documents(self.zip('wrong','1\t1\t2\n'),'en'))

    def test_known_continuation_preserved_with_provenance(self):
        import hashlib
        first='@@42 A discussion.'
        continuation='@@ More of the same discussion.'
        p=self.zip('text_blog',first+'\n'+continuation+'\n@@43 Separate text.\n')
        fixture=('text_blog.txt',1,'42',*(hashlib.sha256(x.encode()).hexdigest() for x in (first,continuation)))
        with patch.object(batch,'COCA_CONTINUATION',fixture):
            docs=list(batch.linear_documents(p,'en'))
            self.assertEqual(len(docs),2)
            self.assertEqual(docs[0]['text'],'A discussion.\n'+continuation)
            result=self.save(docs)
            saved=library.operation('/api/library/get',{'id':result['ids'][0]},self.token)
            self.assertEqual(saved['source']['documents'][0]['source_record']['continuation_line'],2)
            self.assertEqual(saved['documents'][0]['text'],docs[0]['text'])
            altered=self.zip('text_blog',first+'\n@@ Unknown text.\n')
            with self.assertRaisesRegex(InputError,'expected textID'):
                list(batch.linear_documents(altered,'en'))
        with self.assertRaisesRegex(InputError,'expected textID'):
            list(batch.linear_documents(p,'en'))

    def test_unidentified_line_in_new_member_is_not_attached(self):
        p=self.root/'two-members.zip'
        with zipfile.ZipFile(p,'w') as archive:
            archive.writestr('a.txt','@@42 A document.\n')
            archive.writestr('b.txt','@@ Missing ID.\n')
        with self.assertRaisesRegex(InputError,'b.txt:1'):
            self.save(batch.linear_documents(p,'en'))
        self.assertEqual(self.list(),[])

    def test_lexicon_reconstruction_bom_encoding_and_missing_rows(self):
        lex=self.zip('lexicon','wordID\tword\tlemma\tpos\n-----\t-----\t-----\t-----\n1\tGato\tgato\tn\n2\tcafé\tcafé\tn\n3\t\t$\tn\n',encoding='utf-16')
        db=self.zip('database','textID\tID\twordID\n42\t500\t1\n42\t501\t3\n42\t502\t2\n43\t503\t2\n')
        docs=list(batch.paired_documents(db,lex,'es'))
        self.assertEqual(docs[0]['text'],'Gato \n café');self.assertEqual(docs[1]['text'],'café')
        with self.assertRaisesRegex(InputError,'missing from lexicon'):
            list(batch.paired_documents(self.zip('unknown','42\t1\t99\n'),lex,'es'))
        with self.assertRaisesRegex(InputError,'unordered offset'):
            list(batch.paired_documents(self.zip('unordered','42\t2\t1\n42\t1\t2\n'),lex,'es'))

    def test_identical_lexicon_id_is_accepted_but_conflict_is_rejected(self):
        # Repeat an ID after another row as well as adjacently. A differing
        # lemma does not change the surface mapping used by this importer.
        db=self.zip('db','42\t1\t1\n42\t2\t2\n42\t3\t1\n')
        lex=self.zip('lex','1\tCat\tcat\tn\n1\tCat\tcat\tn\n2\truns\trun\tv\n1\tCat\tCAT\tn\n')
        self.assertEqual(list(batch.paired_documents(db,lex,'en'))[0]['text'],'Cat runs Cat')
        conflict=self.zip('conflict','1\tCat\tcat\tn\n2\truns\trun\tv\n1\tDog\tdog\tn\n')
        import sqlite3
        with self.assertRaisesRegex(sqlite3.IntegrityError,'Conflicting surface'):
            self.save(batch.paired_documents(db,conflict,'en'))
        self.assertEqual(self.list(),[])

    def test_legacy_encoding_is_explicit(self):
        lex=self.zip('legacy','1\tcafé\tcafé\tn\n',encoding='cp1252')
        db=self.zip('db','1\t1\t1\n')
        with self.assertRaises(UnicodeDecodeError):list(batch.paired_documents(db,lex,'fr'))
        self.assertEqual(list(batch.paired_documents(db,lex,'fr',lex_encoding='cp1252'))[0]['text'],'café')

    def test_linear_fallback_rolls_back_first_attempt(self):
        p=self.zip('legacy-linear','##42 The café opened.\n##43 Another text.\n',encoding='cp1252')
        result=batch.sample_import('coca',self.token,'Downloaded corpora','auto',p,legacy_encoding='cp1252')
        self.assertEqual(result['documents'],2)
        saved=library.operation('/api/library/get',{'id':result['ids'][0]},self.token)
        self.assertEqual(saved['documents'][0]['text'],'The café opened.')
        self.assertEqual(saved['source']['encoding'],'cp1252')
        self.assertEqual(len(self.list()),1)


if __name__=='__main__':unittest.main()
