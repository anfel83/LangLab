"""Exercise the modified production search, contextual and parallel code without downloads."""
import unittest
from unittest.mock import patch
from engine import InputError
from corpus_search import search
from language_compat import word_spans
import contextual
import library
import parallel

class MultilingualIntegrationTests(unittest.TestCase):
    def test_dictionary_search(self):
        text='😀我喜欢学习语言。'
        self.assertEqual(search({'text':text,'query':'学习','whole_word':True})['results'][0]['offset'],text.index('学习'))
        self.assertEqual(search({'text':text,'query':'学','whole_word':True})['total'],0)
        self.assertEqual(search({'text':text,'query':'学','whole_word':False})['total'],1)
        with self.assertRaises(InputError):search({'text':text,'query':'(?=学)','search_mode':'regex','whole_word':True})
    def test_target_span(self):
        text='😀我喜欢学习语言。'
        self.assertEqual(contextual.target_span(text,'学习','A'),(text.index('学习'),text.index('学习')+2))
        with self.assertRaises(InputError):contextual.target_span(text,'学','A')
    def test_manual_alignment_outside_model_coverage(self):
        data={'corpus':{'kind':'parallel'},'documents':[{'name':'one','language':'en','text':'hello world.'},{'name':'two','language':'tlh','text':'nuqneH.'}]}
        with patch.object(parallel,'CACHE',{}),patch.object(parallel,'MODEL_ID','sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'),patch.object(library,'operation',return_value=data),patch.object(parallel,'get_models',side_effect=AssertionError('unexpected model loading')):
            with self.assertRaisesRegex(library.LibraryError,'Outside documented language coverage'):
                parallel.align(1,2,'test','semantic')
            result=parallel.align(1,2,'test','lines')
            self.assertEqual(result['alignment_type'],'lines')
            self.assertEqual(result['language_coverage']['status'],'not_required')
    def test_contextual_rejects_unsupported_before_loading(self):
        with patch.object(parallel,'MODEL_ID','sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'),patch.object(parallel,'get_models',side_effect=AssertionError('unexpected model loading')):
            with self.assertRaisesRegex(InputError,'Outside documented language coverage'):
                contextual.compare({'a':'hello','b':'nuqneH','language_a':'en','language_b':'tlh'})
    def test_word_suggestions_disabled_when_mbert_has_no_coverage(self):
        from pathlib import Path
        if "SentenceAligner(model='bert'" not in Path(parallel.__file__).read_text():
            self.skipTest('Local aligner is not the documented mBERT integration')
        pair={'file_a':'a','file_b':'b','a':'hello world','b':'nuqneH','score':None}
        with patch.object(parallel,'CACHE',{(1,2):{'languages':['en','tlh'],'pairs':[pair],'alignment_type':'lines'}}),patch.object(parallel,'WORD_ALIGNER',None):
            result=parallel.search(1,2,'hello','en',None,True)
            self.assertEqual(result['total'],1)
            self.assertFalse(result['word_matching'])
            self.assertIn('tlh',result['word_coverage']['unsupported'])
            self.assertIsNone(parallel.WORD_ALIGNER)

if __name__=='__main__':unittest.main()
