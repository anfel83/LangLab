import math
import os
import subprocess
import sys
import unittest
from pathlib import Path
import numpy as np
from engine import Corpus, InputError, train, compare, cosine, ngrams, matched_token_sample
from gensim.models import KeyedVectors
from scipy.spatial import distance

ROOT=Path(__file__).resolve().parents[1]
class CorpusTests(unittest.TestCase):
    def test_matched_sample_is_repeatable_and_bounded(self):
        corpus = Corpus.from_request({'text': 'cat dog cat bird fish dog.'})
        sample = matched_token_sample(corpus, 4, 42)
        self.assertEqual(sample, matched_token_sample(corpus, 4, 42))
        self.assertEqual(sample['tokens'], 4)
        self.assertLessEqual(sample['types'], 4)
        self.assertEqual(matched_token_sample(corpus, 6, 42)['types'], 4)
        with self.assertRaises(InputError): matched_token_sample(corpus, 7, 42)
    def test_exact_counts(self):
        c=Corpus.from_request({'text':'Cat cat dog. Dog! Bird'})
        r=c.report(); self.assertEqual((r['tokens'],r['types'],r['sentences'],r['hapax']),(5,3,3,1))
        self.assertEqual(c.counts,{'cat':2,'dog':2,'bird':1})
        self.assertAlmostEqual(sum(x['ppm'] for x in r['rows']),1e6)
        self.assertAlmostEqual(r['entropy'],-2*.4*math.log2(.4)-.2*math.log2(.2))
        self.assertIsNotNone(r['fit'])
    def test_unicode(self):
        c=Corpus.from_request({'text':'Ä a\u0308 Straße STRASSE Ελληνικά العربية हिन्दी'})
        self.assertEqual(c.counts['ä'],2);self.assertEqual(c.counts['strasse'],2);self.assertEqual(c.counts['हिन्दी'],1)
    def test_segmented(self):
        r=Corpus.from_request({'text':'狗 狼 狗\n猫 狼','mode':'segmented'}).report()
        self.assertEqual(r['tokens'],5);self.assertEqual(r['types'],3)
        self.assertTrue(any('segmentation' in s for s in Corpus.from_request({'text':'狗和狼'}).warnings))
    def test_failures(self):
        for p in ({'text':''},{'text':'!!!'},{'text':'a','fold':'true'},{'text':'a','mode':'bad'}):
            with self.assertRaises(InputError):Corpus.from_request(p)
        self.assertIsNone(Corpus.from_request({'text':'a b c'}).report()['fit'])
    def test_corpus_can_exceed_old_token_and_type_caps(self):
        corpus=Corpus.from_request({'text':'word '*200001})
        self.assertEqual(corpus.counts['word'],200001)
        words=[f'word{i}' for i in range(30001)]
        corpus=Corpus.from_request({'text':' '.join(words)})
        self.assertEqual(len(corpus.counts),30001)

    def test_headers_and_ngrams(self):
        c=Corpus.from_request({'text':'<ICLE-GE-AUG-0008.1> The cat sat. The cat slept.'})
        self.assertNotIn('icle',c.counts)
        self.assertEqual(c.report()['provenance']['headers_removed'],1)
        r=ngrams(c,2); self.assertEqual(r['rows'][0],{'text':'the cat','count':2})
        self.assertNotIn('sat the',[x['text'] for x in r['rows']])
        self.assertIn('icle',Corpus.from_request({'text':'<ICLE-GE-AUG-0008.1> The cat','strip_headers':False}).counts)
    def test_cosine(self):
        self.assertAlmostEqual(cosine(np.array([1.,0.]),np.array([0.,1.])),0)
        self.assertAlmostEqual(cosine(np.array([1.,0.]),np.array([-1.,0.])), -1)
        with self.assertRaises(InputError):cosine(np.zeros(2),np.ones(2))
class TrainingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=Corpus.from_request({'text':(ROOT/'samples/en.txt').read_text()})
        cls.params={'dimensions':16,'epochs':8,'runs':3,'seed':42}
        cls.models,cls.info=train(cls.c,cls.params)
    def test_comparison(self):
        r=compare(self.c,self.models,'DOG','wolf');self.assertEqual(r['a'],'dog')
        self.assertAlmostEqual(r['distance'],1-r['similarity']);self.assertAlmostEqual(r['mean'],np.mean(r['runs']));self.assertAlmostEqual(r['sd'],np.std(r['runs'],ddof=1));self.assertEqual(len(r['runs']),3)
        self.assertAlmostEqual(compare(self.c,self.models,'dog','dog')['similarity'],1,places=6)
        self.assertAlmostEqual(compare(self.c,self.models,'dog','dog')['euclidean'],0)
        self.assertNotIn('dog',[n['word'] for n in r['neighbors']])
    def test_reported_vector_metrics_match_scipy(self):
        comparison = compare(self.c, self.models, 'dog', 'wolf', self.info['parameters'])
        audit = comparison['calculation']
        a, b = audit['vector_a'], audit['vector_b']
        self.assertAlmostEqual(comparison['distance'], distance.cosine(a, b), places=14)
        self.assertAlmostEqual(comparison['euclidean'], distance.euclidean(a, b), places=14)
        self.assertAlmostEqual(comparison['similarity'], audit['dot_product']/(audit['norm_a']*audit['norm_b']), places=14)
        self.assertEqual(audit['seed'], self.params['seed'])
        self.assertGreater(comparison['training_context_occurrences']['a'], 0)

    def test_word_unchanged_from_random_initialisation_is_excluded(self):
        corpus = Corpus.from_request({'text': 'solo. solo. cat dog. cat dog.'})
        models, info = train(corpus, {'runs': 2})
        self.assertEqual(info['unchanged_types'], 1)
        self.assertTrue(all('solo' not in model for model in models))
        self.assertNotIn('solo', {row['word'] for row in info['projection']['points']})
        with self.assertRaisesRegex(InputError, 'No learned vector'):
            compare(corpus, models, 'solo', 'dog', info['parameters'])
        result = compare(corpus, models, 'cat', 'dog', info['parameters'])
        self.assertEqual(result['training_context_occurrences'], {'a': 2, 'b': 2})

    def test_pretrained_lookup_and_counts_are_uncased(self):
        corpus = Corpus.from_request({'text': 'Dog dog WOLF', 'fold': False})
        model = KeyedVectors(vector_size=2)
        model.add_vectors(['dog', 'wolf'], np.array([[1., 0.], [1., 1.]]))
        result = compare(corpus, [model], 'Dog', 'WOLF', {'source': 'gensim-data'})
        self.assertAlmostEqual(result['similarity'], math.sqrt(.5))
        self.assertEqual((result['count_a'], result['count_b']), (2,1))
        self.assertIsNone(result['training_context_occurrences'])

    def test_training_repeats_between_processes(self):
        script = """
import json
from pathlib import Path
from engine import Corpus, compare, train
corpus = Corpus.from_request({'text': Path('samples/en.txt').read_text()})
vectors, model = train(corpus, {'runs': 2, 'dimensions': 16, 'epochs': 8})
result = compare(corpus, vectors, 'dog', 'wolf', model['parameters'])
print(json.dumps((result['calculation'], result['runs'])))
"""
        outputs = [
            subprocess.check_output([sys.executable, '-c', script], cwd=ROOT, timeout=30,
                                    env={**os.environ, 'PYTHONHASHSEED': hash_seed, 'OPENBLAS_NUM_THREADS': '2'})
            for hash_seed in ['0', '17']
        ]
        self.assertEqual(*outputs)

    def test_projection(self):
        self.assertEqual(len(self.info['projection']['points']),len(self.models[0]));self.assertTrue(0<=self.info['projection']['explained_variance']<=1.000001)
    def test_reproducibility(self):
        ms,_=train(self.c,self.params);np.testing.assert_allclose(ms[0]['dog'],self.models[0]['dog'],atol=1e-7)
    def test_failure_cases(self):
        with self.assertRaises(InputError):compare(self.c,self.models,'not_in_corpus','wolf')
        with self.assertRaises(InputError):train(self.c,{'min_count':100})
        with self.assertRaises(InputError):train(self.c,{'epochs':0})
        with self.assertRaises(InputError):train(Corpus.from_request({'text':'a\nb'}),{'min_count':1})
    def test_cbow_single_run(self):
        ms,_=train(self.c,{'algorithm':'cbow','dimensions':8,'epochs':2,'runs':1});self.assertIsNone(compare(self.c,ms,'dog','wolf')['sd'])
if __name__=='__main__':unittest.main()
