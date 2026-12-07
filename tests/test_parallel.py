import unittest
from unittest.mock import patch

import library
import parallel


class ParallelTests(unittest.TestCase):
    def test_only_verified_reviews_replace_correct_occurrence(self):
        pair={'file_a':'a','file_b':'b','a':'hello','b':'bonjour','score':0.5}
        original={key:pair[key] for key in ('file_a','file_b','a','b')}
        correction={'a':'greetings','b':'salut','words':'greetings = salut','verified':True}
        reviews=[{'original':{**original,'occurrence':2},'correction':correction}]
        first,second=list(parallel.reviewed_pairs([pair,pair],reviews))
        self.assertEqual(first['a'],'hello');self.assertFalse(first['reviewed'])
        self.assertEqual(second['a'],'greetings');self.assertTrue(second['reviewed'])
        correction['verified']=False
        self.assertEqual(list(parallel.reviewed_pairs([pair,pair],reviews))[1]['a'],'hello')

    def test_search_uses_verified_passages_and_labels_suggestions(self):
        pair={'file_a':'a','file_b':'b','a':'hello','b':'bonjour','score':0.5}
        original={key:pair[key] for key in ('file_a','file_b','a','b')};original['occurrence']=1
        review={'original':original,'correction':{'a':'greetings','b':'salut','words':'greetings = salut','verified':True}}
        class FakeTokenizer:
            def __call__(self,row,**kwargs): return {'input_ids':[1]*len(row)}
        class FakeAligner:
            embed_loader=type('Loader',(),{'tokenizer':FakeTokenizer(),'emb_model':type('Model',(),{'config':type('Config',(),{'max_position_embeddings':100})()})()})()
            def get_word_aligns(self,*args): return {'itermax':[(0,0)]}
        with patch.object(parallel,'CACHE',{(1,2):{'languages':['en','fr'],'pairs':[pair]}}), patch.object(parallel,'WORD_ALIGNER',FakeAligner()), patch.object(library,'operation',return_value={'reviews':[review]}):
            result=parallel.search(1,2,'greetings','en','token')['results'][0]
        self.assertEqual((result['source'],result['target']),('greetings','salut'))
        self.assertTrue(result['reviewed']);self.assertEqual(result['review_notes'],'greetings = salut')
    def test_highlights_only_aligned_occurrences_and_preserves_text(self):
        pair = {'file_a':'a','file_b':'b','a':'📚 book, book!','b':'📖 livre, livre!','score':0.8}
        class FakeTokenizer:
            def __call__(self, row, **kwargs): return {'input_ids':[1] * len(row)}
        class FakeAligner:
            embed_loader = type('Loader', (), {'tokenizer':FakeTokenizer(), 'emb_model':type('Model', (), {'config':type('Config', (), {'max_position_embeddings':100})()})()})()
            def get_word_aligns(self, source, target):
                return {'itermax':[(1, 3)]}
        with patch.object(parallel, 'CACHE', {(1,2):{'languages':['en','fr'],'pairs':[pair]}}), patch.object(parallel, 'WORD_ALIGNER', FakeAligner()), patch.object(library, 'operation', return_value={'reviews':[]}):
            row = parallel.search(1,2,'book','en','token')['results'][0]
        self.assertEqual(''.join(part['text'] for part in row['source_segments']), pair['a'])
        self.assertEqual(''.join(part['text'] for part in row['target_segments']), pair['b'])
        self.assertEqual([part['text'] for part in row['source_segments'] if part['highlight']], ['book','book'])
        self.assertEqual([part['text'] for part in row['target_segments'] if part['highlight']], ['livre'])
        self.assertEqual(row['matches'], ['livre'])

    def test_translation_phrase_includes_unaligned_continuation(self):
        target = parallel.words('La cérémonie de noces commence.')
        links = [(0, 0), (1, 1), (2, 4), (3, 5)]
        indices = parallel.phrase_targets(target, links, {1})
        self.assertEqual(indices, [1, 2, 3])
        segments = parallel.highlighted_segments('La cérémonie de noces commence.', set(indices))
        self.assertEqual(''.join(part['text'] for part in segments if part['highlight']), 'cérémonie de noces')
        self.assertEqual(parallel.phrase_targets(parallel.words('livre, autre'), [(0, 0)], {0}), [0])

    def test_french_noun_phrase_with_competing_word_links(self):
        target = parallel.words('À la cérémonie de noces, Claudio arrive.')
        links = [(2, 2), (4, 0), (5, 1), (6, 4), (7, 5), (8, 6), (12, 3)]
        indices = parallel.phrase_targets(target, links, {6}, 'fr')
        parts = parallel.highlighted_segments('À la cérémonie de noces, Claudio arrive.', set(indices))
        self.assertEqual(''.join(part['text'] for part in parts if part['highlight']), 'cérémonie de noces')
        self.assertEqual(parallel.phrase_targets(target, links, {6}, 'en'), [4])

    def test_sentence_and_word_boundaries_across_scripts(self):
        self.assertEqual(parallel.sentences('📚他说话。她来了！\nأين الكتاب؟'),
                         ['📚他说话。', '她来了！', 'أين الكتاب؟'])
        self.assertEqual(parallel.words('เด็กอ่านหนังสือ'), ['เด็ก', 'อ่าน', 'หนังสือ'])
        self.assertEqual(parallel.query_indices(parallel.words('Ein Buch. Ein BUCH.'), ['ein', 'buch']), {0, 1, 3, 4})

    def test_alignment_pairs_alphabetically_in_each_saved_language(self):
        documents = [
            {'name': '2.txt', 'language': 'de', 'text': 'Zwei.'},
            {'name': '1.txt', 'language': 'de', 'text': 'Eins.'},
            {'name': 'b.txt', 'language': 'es', 'text': 'Dos.'},
            {'name': 'a.txt', 'language': 'es', 'text': 'Uno.'},
        ]
        data = {'corpus': {'kind': 'parallel'}, 'documents': documents}
        with patch.object(parallel, 'CACHE', {}), patch.object(library, 'operation', return_value=data):
            with patch.object(parallel, 'align_pair', side_effect=lambda a, b: [{'a': a, 'b': b, 'score': .9}]):
                result = parallel.align(1, 2, 'token')
            self.assertEqual(result['languages'], ['de', 'es'])
            self.assertEqual([(row['a'], row['b']) for row in result['pairs']], [('Eins.', 'Uno.'), ('Zwei.', 'Dos.')])
            self.assertEqual((result['pairs'][0]['file_a'], result['pairs'][0]['file_b']), ('1.txt', 'a.txt'))
            with self.assertRaisesRegex(library.LibraryError, 'search language'):
                parallel.search(1, 2, 'Uno', 'en')

class ParallelPassageSearchTests(unittest.TestCase):
    def test_line_pairing_and_mismatch(self):
        rows=parallel.align_lines('Hello.\nGoodbye.','Bonjour.\nAu revoir.')
        self.assertEqual([(x['a'],x['b']) for x in rows],[('Hello.','Bonjour.'),('Goodbye.','Au revoir.')])
        with self.assertRaisesRegex(library.LibraryError,'Line counts differ'):parallel.align_lines('one\ntwo','un')
        with self.assertRaisesRegex(library.LibraryError,'non-empty'):parallel.align_lines('one\n\ntwo','un\n\ndeux')
    def test_passage_search_no_model_and_reports_total_and_unmatched(self):
        pair={'file_a':'a','file_b':'b','a':'Hello world.','b':'Bonjour monde.','score':None}
        missing={**pair,'b':''}
        pairs=[missing]+[pair]*105
        with patch.object(parallel,'CACHE',{(1,2):{'languages':['en','fr'],'pairs':pairs}}), patch.object(parallel,'WORD_ALIGNER',None), patch.object(library,'operation',return_value={'reviews':[]}):
            result=parallel.search(1,2,'hello','en','token',False)
            self.assertEqual(result['total'],106);self.assertEqual(len(result['results']),100);self.assertTrue(result['truncated'])
            self.assertFalse(result['word_matching']);self.assertEqual(result['results'][0]['target'],'');self.assertIsNone(parallel.WORD_ALIGNER)
    def test_line_alignment_does_not_load_model(self):
        data={'corpus':{'kind':'parallel'},'documents':[{'name':'en.txt','language':'en','text':'one\ntwo'},{'name':'fr.txt','language':'fr','text':'un\ndeux'}]}
        with patch.object(parallel,'CACHE',{}),patch.object(library,'operation',return_value=data),patch.object(parallel,'get_models',side_effect=AssertionError('model loaded')):
            result=parallel.align(1,2,'token','lines')
        self.assertEqual(result['alignment_type'],'lines');self.assertEqual(len(result['pairs']),2)

class ParallelWorkflowTests(unittest.TestCase):
    def test_line_alignment_search_and_review_in_isolated_library(self):
        import tempfile
        from pathlib import Path
        old_db,old_cache=library.DB,parallel.CACHE
        with tempfile.TemporaryDirectory() as folder:
            library.DB=Path(folder)/'library.sqlite3';parallel.CACHE={}
            try:
                profile={'age':30,'university':'Example','country':'Example','study_field':'Linguistics'}
                token,_=library.sign_in({'username':'paralleltest','password':'a valid password',**profile},True)
                user=library.get_user(token)
                cid=library.operation('/api/library/create',{'name':'Translations','kind':'parallel','documents':[{'name':'en.txt','language':'en','text':'Hello world.\nGoodbye.'},{'name':'fr.txt','language':'fr','text':'Bonjour monde.\nAu revoir.'}]},token)['id']
                alignment=parallel.align(user,cid,token,'lines')
                before=parallel.search(user,cid,'hello','en',token,False)
                self.assertEqual((before['total'],before['results'][0]['target']),(1,'Bonjour monde.'))
                pair=alignment['pairs'][0];original={key:pair[key] for key in ('file_a','file_b','a','b')};original['occurrence']=1
                correction={'a':'Greetings world.','b':'Salut monde.','words':'greetings = salut','verified':True}
                library.operation('/api/library/parallel-reviews/save',{'id':cid,'original':original,'correction':correction},token)
                after=parallel.search(user,cid,'greetings','en',token,False)
                self.assertEqual(after['results'][0]['target'],'Salut monde.');self.assertTrue(after['results'][0]['reviewed'])
                exported=parallel.report(user,cid,token)
                self.assertEqual(exported['rows'][0]['original_a'],'Hello world.')
                self.assertEqual(exported['rows'][0]['accepted_a'],'Greetings world.')
                self.assertEqual(exported['rows'][0]['review_status'],'verified')
                self.assertEqual(exported['rows'][1]['review_status'],'not reviewed')
                self.assertEqual(parallel.search(user,cid,'hello','en',token,False)['total'],0)
                correction['verified']=False
                library.operation('/api/library/parallel-reviews/save',{'id':cid,'original':original,'correction':correction},token)
                pending=parallel.report(user,cid,token)['rows'][0]
                self.assertEqual((pending['review_status'],pending['accepted_a'],pending['review_a']),('unverified review','Hello world.','Greetings world.'))
            finally:
                library.SESSIONS.clear();library.DB=old_db;parallel.CACHE=old_cache
