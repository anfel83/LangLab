import unittest
from collections import Counter
from engine import Corpus, train, ngrams
from language_compat import coverage, word_spans, word_boundaries, english_glove

class MultilingualTests(unittest.TestCase):
    def test_dictionary_word_boundaries(self):
        for lang,text in [('zh','我喜欢学习语言'),('ja','私は日本語を勉強します'),('th','ภาษาไทยเป็นภาษาที่สวยงาม'),('lo','ພາສາລາວເປັນພາສາ'),('km','ភាសាខ្មែរជាភាសាជាតិ'),('my','မြန်မာဘာသာစကား')]:
            with self.subTest(lang=lang):
                c=Corpus.from_request({'text':text,'language':lang})
                self.assertGreater(sum(c.counts.values()),1)
                self.assertEqual(''.join(c.sentences[0]),text)
                self.assertIn('ICU',c.report()['provenance']['tokenisation_detail'])
    def test_utf16_offsets(self):
        s='😀𠀀我喜欢学习语言。'
        self.assertEqual(''.join(p for a,b,p in word_spans(s)),s)
        for a,b,p in word_spans(s): self.assertEqual(s[a:b],p)
        self.assertIn(len(s),word_boundaries(s))
    def test_presegmented_and_latin_unchanged(self):
        c=Corpus.from_request({'text':'我 喜欢 学习\n语言','language':'zh','mode':'segmented'})
        self.assertEqual(c.counts,Counter({'我':1,'喜欢':1,'学习':1,'语言':1}))
        c=Corpus.from_request({'text':"Straße STRASSE l’amour हिन्दी العربية"})
        self.assertEqual(c.counts['strasse'],2);self.assertEqual(c.counts['l’amour'],1)
        self.assertEqual(c.counts['हिन्दी'],1);self.assertEqual(c.counts['العربية'],1)
    def test_model_coverage(self):
        for lang in ['de','ar','zh-Hant','ja','en-GB']:
            self.assertEqual(coverage('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',[lang])['status'],'documented_training_coverage')
        self.assertEqual(coverage('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',['und','tlh'])['unsupported'],['und','tlh'])
        self.assertEqual(coverage('mbert',['cy'])['unsupported'],[])
        self.assertEqual(coverage('mbert',['tlh'])['unsupported'],['tlh'])
        self.assertEqual(coverage('unknown-model',['de'])['status'],'unverified')
        self.assertTrue(english_glove('en-GB'));self.assertFalse(english_glove('de'))
    def test_real_word2vec_with_dictionary_tokens(self):
        text='我喜欢学习语言。语言学习很有趣。'*60
        c=Corpus.from_request({'text':text,'language':'zh'})
        _,info=train(c,{'dimensions':8,'epochs':12,'runs':1,'min_count':2})
        self.assertGreater(info['vocabulary'],2)
        self.assertTrue({p['word'] for p in info['projection']['points']}<=set(c.counts))
        self.assertGreater(ngrams(c,2)['total'],0)

if __name__=='__main__': unittest.main()
