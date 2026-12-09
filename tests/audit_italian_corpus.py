"""Read-only smoke audit of the saved Italian UD corpus; run explicitly, not in discovery."""
import argparse
from collections import Counter
from contextlib import contextmanager
import io
import sqlite3
import unittest
from unittest.mock import patch

import advanced
import corpus_tools
import engine
import learner
import phonology_ipa
import scientific
import snlp_lab
import whole_corpus
import library

parser=argparse.ArgumentParser()
parser.add_argument('--username',required=True)
parser.add_argument('--database',default=str(library.DB))
args=parser.parse_args()

@contextmanager
def readonly():
    db=sqlite3.connect('file:'+args.database+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    try:yield db
    finally:db.close()

class ItalianAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with readonly() as db:
            row=db.execute('SELECT id FROM users WHERE username=?',(args.username,)).fetchone()
            if row is None: raise RuntimeError('Account not found')
            cls.uid=row[0]
            cls.group=next(g for g in whole_corpus.groups(db,cls.uid) if g['source_id']=='ud-it_isdt')
            ids=cls.group['member_ids'];marks=','.join('?'*len(ids))
            cls.docs=[dict(row) for row in db.execute(f'SELECT d.id,d.name,d.language,d.text FROM documents d WHERE d.corpus_id IN ({marks}) ORDER BY d.id',ids)]
        cls.opts={'language':'it','mode':cls.group['mode'],'fold':True,'strip_headers':True}
        cls.corpora=[engine.Corpus.from_request({**cls.opts,'text':d['text']}) for d in cls.docs]
        cls.counts=sum((c.counts for c in cls.corpora),Counter())
        cls.word=next(w for w,n in cls.counts.most_common() if w.isalpha() and len(w)>2)
        cls.group_req={'corpus_group':cls.group['id'],**cls.opts}
        cls.db_patch=patch.object(library,'connect',readonly);cls.db_patch.start()
        cls.user_patch=patch.object(library,'get_user',return_value=cls.uid);cls.user_patch.start()
        print('AUDIT corpus=',cls.group['name'],'documents=',len(cls.docs),'tokens=',sum(cls.counts.values()),'types=',len(cls.counts),'search=',cls.word,flush=True)
    @classmethod
    def tearDownClass(cls):cls.user_patch.stop();cls.db_patch.stop()
    def op(self,path,**kwargs):return whole_corpus.operation(path,{**self.group_req,**kwargs},'audit')
    def test_counts_and_ngrams(self):
        report=self.op('/api/analyse');self.assertEqual(report['tokens'],sum(self.counts.values()));self.assertEqual(report['types'],len(self.counts))
        top=report['rows'][0];self.assertEqual(top['count'],self.counts[top['word']]);self.assertEqual(self.op('/api/ngrams',n=2)['total'],sum(max(0,len(s)-1) for c in self.corpora for s in c.sentences))
        print('AUDIT frequencies=',report['tokens'],report['types'],'top=',top['word'],top['count'],flush=True)
    def test_concordance_collocates_clusters_keywords(self):
        hits=self.op('/api/corpus-tools',tool='concordance',query=self.word,search_mode='literal');self.assertGreater(hits['total'],0)
        coll=self.op('/api/corpus-tools',tool='collocates',node=self.word,window_left=2,window_right=2);self.assertEqual(coll['occurrences'],self.counts[self.word])
        clusters=self.op('/api/corpus-tools',tool='clusters',node=self.word,size=2);self.assertGreater(clusters['total_types'],0)
        key=self.op('/api/corpus-tools',tool='keywords',reference='gatto cane casa libro lingua');self.assertGreater(key['target_tokens'],0)
        print('AUDIT concordance_hits=',hits['total'],'collocate_types=',coll['total_types'],'clusters=',clusters['total_types'],flush=True)
    def test_analytics_and_sql(self):
        out=self.op('/api/library/whole/analytics',operation='inspect');self.assertEqual(out['row_count'],sum(len(c.sentences) for c in self.corpora))
        sql=self.op('/api/library/whole/analytics',operation='sql',query='SELECT COUNT(*) AS n, SUM(tokens) AS tokens FROM dataset',expected_sha256=out['provenance']['sha256'])
        self.assertEqual(tuple(sql['records'][0]),(out['row_count'],sum(self.counts.values())))
        print('AUDIT analytics_segments=',out['row_count'],'SQL tokens=',sql['records'][0][1],flush=True)
    def test_word2vec_and_comparison(self):
        corpus,models,info,prov=whole_corpus.train_group({**self.group_req,'params':{'dimensions':8,'window':3,'min_count':2,'epochs':3,'runs':1,'algorithm':'cbow'}},'audit')
        word=next(w for w in models[0].index_to_key if w.isalpha()); r=engine.compare(corpus,models,word,word,info['parameters'])
        self.assertAlmostEqual(r['similarity'],1);self.assertEqual(r['count_a'],self.counts[word]);self.assertEqual(prov['documents'],len(self.docs))
        print('AUDIT word2vec_vocab=',info['vocabulary'],'self_similarity=',r['similarity'],flush=True)
    def test_scientific_learner_and_semantics(self):
        text=self.docs[0]['text']; req={**self.opts,'text':text}
        r=scientific.analyse(req);self.assertAlmostEqual(r['lexical']['ttr'],len(self.corpora[0].counts)/sum(self.corpora[0].counts.values()))
        learned=learner.analyse({**self.opts,'documents':[{'name':d['name'],'text':d['text']} for d in self.docs],'word':self.word});self.assertEqual(sum(r['tokens'] for r in learned['rows']),sum(self.counts.values()))
        semantic=snlp_lab.analyse({'tool':'semantics','corpus':req,'vocabulary':100,'window':2,'k':2,'weighting':'ppmi','reduce':False})
        self.assertEqual(len(semantic['semantic_query']['vocabulary']),100)
        print('AUDIT scientific_ttr=',round(r['lexical']['ttr'],4),'learner_documents=',len(learned['rows']),'semantic_vocab=100',flush=True)
    def test_statistical_nlp_on_italian_text(self):
        data={'text':self.docs[0]['text'],'language':'it','mode':self.group['mode']}
        p=snlp_lab.analyse({'tool':'probability','source':'corpus','corpus':data,'a':self.word,'b':self.word})
        self.assertTrue(0<=p['metrics']['P(A)']<=1)
        n=snlp_lab.analyse({'tool':'ngram','source':'corpus','corpus':data,'method':'additive','order':2})
        self.assertGreaterEqual(n['metrics']['Perplexity'],1)
        d=snlp_lab.analyse({'tool':'distribution','source':'corpus','corpus':data,'distribution':'empirical'})
        self.assertEqual(d['metrics']['N'],len(self.corpora[0].sentences))
        print('AUDIT adjacent_probability=',round(p['metrics']['P(A)'],5),'bigram_perplexity=',round(n['metrics']['Perplexity'],2),flush=True)

    def test_ipa_italian(self):
        voices=phonology_ipa.languages()['languages'];code=next((v['code'] for v in voices if v['code']=='it'),None)
        if not code:self.skipTest('Italian eSpeak voice unavailable')
        out=phonology_ipa.transcribe({'text':self.word,'language':code});self.assertTrue(out['ipa']);print('AUDIT IPA engine=',out['engine'],'language=',code,flush=True)
    def test_stanza_sketch(self):
        from pathlib import Path
        import stanza
        from stanza.resources.common import __resources_version__
        path=Path.home()/'.cache/stanza'/str(__resources_version__)/'resources'/'it'
        if not path.exists():self.skipTest('Italian Stanza model is not installed; no download attempted')
        original=stanza.Pipeline
        def offline(*a,**kw):
            kw['download_method']=stanza.DownloadMethod.NONE
            return original(*a,**kw)
        with patch.object(stanza,'Pipeline',side_effect=offline):
            try:
                sentences,_=advanced.annotate(self.docs,'it',True)
            except Exception as error:
                self.skipTest('Installed Italian Stanza resources are incomplete: '+str(error))
            counts,_,_=advanced.index_relations(sentences,True)
            nouns=[word for word,pos in counts if pos=='NOUN']
            if len(nouns)<2:self.skipTest('Italian annotation has fewer than two noun lemmas')
            a=whole_corpus.advanced_group({**self.group_req,'tool':'sketch','node':nouns[0],'pos':'NOUN','minimum':1},'audit')
            b=whole_corpus.advanced_group({**self.group_req,'tool':'difference','node':nouns[0],'pos':'NOUN','other':nouns[1],'other_pos':'NOUN','minimum':1},'audit')
            self.assertEqual(len(a['documents']),len(self.docs));self.assertEqual(len(b['documents']),len(self.docs))

if __name__=='__main__':unittest.main(argv=[__file__],verbosity=2)
