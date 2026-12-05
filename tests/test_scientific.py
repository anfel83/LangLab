"""Small analytical cases for the scientific workbench."""
from collections import Counter
import math
import unittest
from unittest.mock import patch

from engine import Corpus, InputError
from information import distributions, empirical, held_out
from lexical import mattr, mtld_direction
from scientific import analyse, suggest_words


class ScientificTests(unittest.TestCase):
    def test_lexical_and_hypergeometric(self):
        result = analyse({'text': 'a a b c.', 'mattr_window': 2, 'hdd_draw_size': 2})['lexical']
        self.assertAlmostEqual(result['ttr'], .75)
        self.assertAlmostEqual(result['mattr'], 5/6)
        # When drawing two of four tokens, only one of six unordered pairs repeats a type.
        self.assertAlmostEqual(result['hdd'], 11/6)
        self.assertAlmostEqual(result['concentration_hhi'], .375)
        self.assertEqual((result['hapax'], result['dis_legomena']), (2, 1))
        self.assertEqual(result['coverage_required_types']['50%'], 1)
        self.assertEqual(result['heaps']['points'][-1]['types'], 3)
        self.assertAlmostEqual(sum(r['residual'] for r in result['zipf']['residuals']), 0)
        self.assertIsNone(mattr(['a'], 2))
        self.assertEqual(mtld_direction(['a', 'a', 'a', 'a'], .72), 2)
        self.assertAlmostEqual(mtld_direction(list('aabab'), .6), 5/(1+(1-2/3)/.4))
        self.assertIsNone(mtld_direction(['a', 'b', 'c'], .72))

    def test_graphemes_and_segment_boundaries(self):
        result = analyse({'text': 'e\u0301 猫\n猫', 'mode': 'segmented'})['lexical']
        self.assertEqual(result['word_lengths']['rows'], [{'length': 1, 'count': 3}])
        self.assertEqual(result['ngrams']['total'], 1)
        self.assertEqual(result['character_frequencies'][1]['item'], 'é')
        self.assertIsNone(result['hdd'])

    def test_adjacent_information_and_zeros(self):
        result = empirical(Corpus.from_request({'text': 'a a. b b.'}), 3)
        adj = result['adjacent']
        self.assertEqual(adj['events'], 2)
        self.assertAlmostEqual(adj['joint_entropy_bits'], 1)
        self.assertAlmostEqual(adj['conditional_entropy_bits'], 0)
        self.assertAlmostEqual(adj['mutual_information_bits'], 1)
        self.assertAlmostEqual(adj['pmi'][0]['pmi_bits'], 1)
        self.assertIsNone(result['conditional_curve'][-1]['bits_per_token'])
        disjoint = distributions(Counter(a=1), Counter(b=5))
        self.assertEqual(disjoint['kl_and_cross_entropy_status'], 'infinite_zero_reference_probability')
        self.assertIsNone(disjoint['kl_target_reference_bits'])
        self.assertAlmostEqual(disjoint['js_divergence_bits'], 1)
        comparison = distributions(Counter(a=1), Counter(a=1, b=3))
        self.assertAlmostEqual(comparison['cross_entropy_target_reference_bits'], 2)
        self.assertAlmostEqual(comparison['js_distance_sqrt_bits']**2, comparison['js_divergence_bits'])

    def test_holdout_probability_and_no_vocabulary_leakage(self):
        result = held_out([['a','a'], ['a','b']], order=1, alpha=1, test_fraction=.5, min_count=1)
        self.assertEqual(result['prediction_vocabulary_size'], 2)
        self.assertEqual(result['unknown_tokens'], 1)
        self.assertEqual([r['probability'] for r in result['surprisal']], [.75, .25])
        self.assertAlmostEqual(result['perplexity'], 1/math.sqrt(.75*.25))
        result = held_out([['a','b'], ['x','a']], order=2, alpha=1, test_fraction=.5, min_count=1)
        self.assertAlmostEqual(result['surprisal'][1]['probability'], 1/3)  # unseen context
        self.assertEqual(held_out([['a']], order=1, alpha=1, test_fraction=.5, min_count=1)['status'], 'unavailable')

    def test_filtered_annotations_use_only_matching_original_segments(self):
        tagged = {'package': 'ewt', 'processors': 'test', 'stanza_version': 'test',
                  'resources_version': 'test', 'words': [{'word': 'Alice', 'lemma': 'Alice', 'pos': 'PROPN'},
                                                        {'word': 'she', 'lemma': 'she', 'pos': 'PRON'}]}
        with patch('scientific.ud_parser.lexical_words', return_value=tagged) as annotate:
            result = analyse({'text': '<ICLE-GE-AUG-0008.1> Alice ran! Bob stayed. ALICE smiled?',
                              'language': 'en', 'filter_mode': 'prefix', 'filter_query': 'alice',
                              'annotate': True})
        annotate.assert_called_once_with(['Alice ran!', 'ALICE smiled?'], 'en')
        self.assertEqual(result['lexical']['tokens'], 4)
        self.assertEqual(result['annotation']['retained_segments'], 2)
        self.assertEqual(result['annotation']['lexical_density'], .5)
        self.assertEqual([(row['item'], row['count']) for row in result['lexical']['matching_word_frequencies']],
                         [('alice', 2)])
        self.assertEqual([row['item'] for row in result['annotation']['matching_lemma_frequencies']], ['Alice'])
        self.assertEqual({row['item'] for row in result['annotation']['lemma_frequencies']}, {'Alice', 'she'})

    def test_pick_multiple_prefix_words(self):
        request = {'text': 'Fish swim. Fresh fish and flowers. Fruits are sweet. I like waffles.',
                   'filter_mode': 'prefix', 'filter_query': 'f'}
        choices = suggest_words(request)
        self.assertEqual(choices['words'], [{'word': 'fish', 'count': 2}, {'word': 'flowers', 'count': 1},
                                            {'word': 'fresh', 'count': 1}, {'word': 'fruits', 'count': 1}])
        result = analyse({**request, 'selected_words': ['fish', 'fresh']})
        self.assertEqual(result['selection']['retained_segments'], 2)
        self.assertEqual(result['selection']['selected_words'], ['fish', 'fresh'])
        # Flowers shares a sentence with the selected words but is excluded from their counts.
        self.assertEqual([(r['item'], r['count']) for r in result['lexical']['matching_word_frequencies']],
                         [('fish', 2), ('fresh', 1)])
        with self.assertRaises(InputError):
            analyse({**request, 'selected_words': ['waffles']})

    def test_filter_provenance(self):
        request = {'text': "Walk here. A walker. Cats walk.", 'filter_query': 'walk'}
        result = analyse({**request, 'filter_mode': 'whole'})
        self.assertEqual(result['selection']['retained_segments'], 2)
        self.assertEqual(result['lexical']['tokens'], 4)
        self.assertEqual(result['provenance']['target']['sha256'], analyse(request)['provenance']['target']['sha256'])
        self.assertEqual(analyse({**request, 'filter_mode': 'regex', 'filter_query': r'^walk'})['selection']['retained_segments'], 1)
        with self.assertRaises(InputError):
            analyse({**request, 'filter_mode': 'regex', 'filter_query': '('})
