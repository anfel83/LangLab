"""Read imported dataset volumes as one logical, owner-scoped corpus.

No database migration: membership follows the batch import's source provenance.
Analysis reads documents individually, never joining the entire corpus in a browser.
"""
from collections import Counter, defaultdict
from contextlib import contextmanager, closing
import csv
import hashlib
import io
import json
import re
import sqlite3
import numpy as np
import engine
import library
from engine import Corpus, InputError


def groups(db, uid):
    grouped = defaultdict(list)
    for row in db.execute('SELECT c.id,c.name,c.folder_id,s.metadata FROM corpora c JOIN corpus_sources s ON s.corpus_id=c.id WHERE c.user_id=? AND c.kind=\'single\' ORDER BY c.id', (uid,)):
        m = json.loads(row['metadata'])
        if type(m.get('volume')) is not int or not m.get('id'):
            continue
        # Different releases/representations must not be silently mixed.
        fields = ('id','version','language','tokenisation','transformation','archive_sha256','database_sha256','lexicon_sha256')
        key = tuple(m.get(k) for k in fields)
        grouped[key].append((row, m))
    result = []
    for members in grouped.values():
        row,m = members[0]
        ids = [r['id'] for r,_ in members]
        marks = ','.join('?' for _ in ids)
        n,chars = db.execute(f'SELECT COUNT(*),COALESCE(SUM(length(text)),0) FROM documents WHERE corpus_id IN ({marks})', ids).fetchone()
        result.append(dict(id=ids[0],member_ids=ids,name=re.sub(r' · volume \d+ \[[0-9a-f]+\]$','',row['name']),folder_id=row['folder_id'],language=m.get('language','und'),mode=m.get('tokenisation','unicode'),document_count=n,character_count=chars,source_id=m['id'],version=m.get('version')))
    return result


@contextmanager
def opened(token, group_id):
    uid = library.get_user(token)
    if type(group_id) is not int:
        raise InputError('Choose a saved whole corpus.')
    with library.connect() as db:
        db.execute('BEGIN')
        group = next((g for g in groups(db,uid) if g['id']==group_id),None)
        if group is None:
            raise library.AccessDenied('Whole corpus not found for this account.')
        ids=group['member_ids'];marks=','.join('?' for _ in ids)
        def documents():
            yield from (dict(r) for r in db.execute(f'SELECT d.id,d.name,d.language,d.text FROM documents d WHERE d.corpus_id IN ({marks}) ORDER BY d.corpus_id,d.id',ids))
        yield group, documents


def settings(p,g):
    return dict(language=g['language'],mode=p.get('mode',g['mode']),fold=p.get('fold',True),strip_headers=p.get('strip_headers',True))


def hashed_docs(docs, digest):
    for doc in docs:
        for field in ('id','name','language','text'):
            b=str(doc[field]).encode('utf-8');digest.update(len(b).to_bytes(8,'big'));digest.update(b)
        yield doc


def parsed(docs, opts):
    for doc in docs:
        try:
            yield Corpus.from_request({**opts,'text':doc['text']})
        except InputError as exc:
            if str(exc)=='No tokens found in corpus.':
                continue
            raise InputError(f"{doc['name']}: {exc}") from exc


def metadata(g, opts, digest=None):
    return dict(language=opts['language'],tokenisation=opts['mode'],casefold=opts['fold'],ignore_corpus_headers=opts['strip_headers'],scope='all stored documents',corpus_group=g['id'],corpus_name=g['name'],documents=g['document_count'],characters=g['character_count'],source_id=g['source_id'],version=g['version'],sha256=digest)


def report(g, docs, opts):
    counts=Counter();nseg=removed=0;warnings=set();digest=hashlib.sha256()
    for c in parsed(hashed_docs(docs(),digest),opts):
        counts.update(c.counts);nseg+=len(c.sentences);removed+=c.headers_removed;warnings.update(c.warnings)
    if not counts:raise InputError('No tokens found in corpus.')
    result=engine.frequency_report(counts,nseg,sorted(warnings),{**metadata(g,opts,digest.hexdigest()),'headers_removed':removed,'tokenisation_detail':opts['mode']+' · all stored documents'})
    return result


def feature_rows(docs,opts):
    i=0
    for c in parsed(docs,opts):
        for s in c.sentences:
            i+=1;n=len(s);types=len(set(s));yield (i,n,types,sum(map(len,s))/n,types/n)


COLUMNS=['segment','tokens','types','mean_word_length','ttr']


def analytics(p,g,docs,opts):
    op=p.get('operation','inspect');digest=hashlib.sha256()
    def all_rows():
        yield from feature_rows(hashed_docs(docs(),digest),opts)
    def provenance():
        return metadata(g,opts,digest.hexdigest())
    def verify_snapshot():
        expected=p.get('expected_sha256')
        if expected is not None and expected!=digest.hexdigest():
            raise InputError('The stored corpus changed after extraction. Extract corpus features again before SQL or export.')
    # Compact numeric arrays rather than millions of Python strings/objects.
    if op=='inspect':
        from array import array
        values=array('d');preview=[]
        for row in all_rows():
            values.extend(row)
            if len(preview)<100:preview.append(list(row))
        n=len(values)//5
        if not n:raise InputError('No corpus segments found.')
        a=np.frombuffer(values,dtype=np.float64).reshape(-1,5);summary=[];hist=[]
        for j,c in enumerate(COLUMNS):
            v=a[:,j];summary.append([c,'Numeric',0,int(len(np.unique(v))),n,float(v.mean()),float(np.median(v)),float(v.std(ddof=1)) if n>1 else None,float(v.min()),float(v.max())]);counts,edges=np.histogram(v,bins=min(15,max(1,int(np.sqrt(n)))));hist.append(dict(name=c,edges=edges.tolist(),counts=counts.tolist()))
        return dict(columns=COLUMNS,numeric=COLUMNS,row_count=n,preview=preview,summary=summary,histograms=hist,duplicates=0,provenance=provenance(),server_dataset=True)
    if op=='csv':
        out=io.StringIO();w=csv.writer(out);w.writerow(COLUMNS);w.writerows(all_rows());verify_snapshot();return {'csv':out.getvalue(),'provenance':provenance()}
    if op=='sql':
        # Temporary isolated DB; no access to the user's library tables.
        from snlp_lab import analytics_sql
        with closing(sqlite3.connect('')) as db:
            db.execute('PRAGMA temp_store=FILE')
            db.execute('CREATE TABLE dataset (segment INTEGER,tokens INTEGER,types INTEGER,mean_word_length REAL,ttr REAL)')
            db.executemany('INSERT INTO dataset VALUES (?,?,?,?,?)',all_rows())
            verify_snapshot()
            db.commit()
            try:return analytics_sql(db,p.get('query'))
            except sqlite3.Error as exc:raise InputError('Read-only SQL: '+str(exc)) from exc
    raise InputError('Whole-corpus features support statistics, read-only SQL and CSV export. Use an explicitly selected labelled dataset for machine learning.')


class WholeSentences:
    """Reopen the saved corpus for every pass without retaining all its text."""
    def __init__(self, token, group_id, opts, expected):
        self.token, self.group_id, self.opts, self.expected = token, group_id, opts, expected

    def __iter__(self):
        digest = hashlib.sha256()
        with opened(self.token, self.group_id) as (_, docs):
            for corpus in parsed(hashed_docs(docs(), digest), self.opts):
                yield from corpus.sentences
        if digest.hexdigest() != self.expected:
            raise InputError('The corpus changed during training. Train again.')


def train_group(p, token):
    with opened(token, p.get('corpus_group')) as (group, docs):
        opts = settings(p, group)
        digest = hashlib.sha256()
        counts = Counter()
        warnings = set()
        removed = 0
        for corpus in parsed(hashed_docs(docs(), digest), opts):
            counts.update(corpus.counts)
            warnings.update(corpus.warnings)
            removed += corpus.headers_removed
        if not counts:
            raise InputError('No tokens found in corpus.')
        checksum = digest.hexdigest()
        source = metadata(group, opts, checksum)
        source['headers_removed'] = removed
        sentences = WholeSentences(token, group['id'], opts, checksum)
        corpus = Corpus('', group['language'], opts['mode'], opts['fold'], sentences, counts,
                        sorted(warnings), opts['strip_headers'], removed, [])
        models, info = engine.train(corpus, p.get('params', {}), max_work=250_000_000)
        return corpus, models, info, source


def advanced_group(p, token, progress=None):
    import advanced
    tool = p.get('tool')
    if tool not in ('sketch', 'difference', 'thesaurus'):
        raise InputError('Whole-corpus grammatical analysis supports sketch, difference and thesaurus.')
    fold, strip = p.get('fold', True), p.get('strip_headers', True)
    if type(fold) is not bool or type(strip) is not bool:
        raise InputError('Invalid preprocessing option.')
    with opened(token, p.get('corpus_group')) as (group, docs):
        counts, profiles, examples = Counter(), defaultdict(Counter), {}
        documents = []
        done = 0
        model_meta = None
        for i, doc in enumerate(docs()):
            if progress: progress(done, group['character_count'])
            sentences, model_meta = advanced.annotate([doc], group['language'], strip,
                progress=(lambda processed, total: progress(done + processed, group['character_count'])) if progress else None)
            sentences = ((i, sentence) for _, sentence in sentences)
            c, ps, ex = advanced.index_relations(sentences, fold)
            counts.update(c)
            for node, features in ps.items(): profiles[node].update(features)
            for key, example in ex.items(): examples.setdefault(key, example)
            documents.append({'name':doc['name'], 'sha256':hashlib.sha256(doc['text'].encode()).hexdigest()})
            done += len(doc['text'])
        if progress: progress(done, group['character_count'])
        result = advanced.grammatical(p, documents, (), index=(counts,profiles,examples))
        return {**result, 'tool':tool, 'method_version':1, 'annotation':model_meta, 'documents':documents,
                'parameters':{k:v for k,v in p.items() if k not in ('text','documents')},
                'limitations':'Automatic UD annotation across all saved documents; not Sketch Engine grammar equivalence.'}


def operation(path,p,token):
    with opened(token,p.get('corpus_group')) as (g,docs):
        opts=settings(p,g)
        if path=='/api/library/whole/info':
            first=next(docs(),None)
            return {**g,'preview':first['text'][:600] if first else ''}
        if path=='/api/analyse':return report(g,docs,opts)
        if path=='/api/ngrams':
            n=engine.integer(p.get('n'), 'n',2,5)
            # Disk-backed aggregation: even millions of distinct 5-grams must
            # not require an equally large Python dictionary.
            with closing(sqlite3.connect('')) as temp:
                temp.execute('PRAGMA temp_store=FILE')
                temp.execute('CREATE TABLE grams (gram TEXT PRIMARY KEY, n INTEGER NOT NULL) WITHOUT ROWID')
                total=0
                for c in parsed(docs(),opts):
                    counts=Counter(tuple(s[i:i+n]) for s in c.sentences for i in range(len(s)-n+1))
                    total+=sum(counts.values())
                    temp.executemany('INSERT INTO grams VALUES (?,?) ON CONFLICT(gram) DO UPDATE SET n=n+excluded.n', ((json.dumps(w,ensure_ascii=False,separators=(',',':')),v) for w,v in counts.items()))
                unique=temp.execute('SELECT COUNT(*) FROM grams').fetchone()[0]
                # Match original tie ordering by JSON-encoded token sequence;
                # all equal-frequency entries have equal statistical standing.
                rows=[{'text':' '.join(json.loads(w)),'count':v} for w,v in temp.execute('SELECT gram,n FROM grams ORDER BY n DESC,gram LIMIT 200')]
                return {'n':n,'total':total,'unique':unique,'rows':rows}
        if path=='/api/search':
            from corpus_search import search
            total=0;rows=[];passages=[];clipped=False
            for doc in docs():
                if not doc['text']:continue
                remaining=max(0,200-len(rows))
                r=search({**p,**opts,'text':doc['text'],'page_start':0},result_limit=remaining)
                total+=r['total'];rows.extend(r['results']);passages.extend(r['passages']);clipped=clipped or r['sentence_truncated']
            return dict(results=rows,passages=passages,total=total,truncated=total>len(rows),sentence_truncated=clipped)
        if path=='/api/corpus-tools':
            import corpus_tools
            return corpus_tools.explore({**p,**opts}, document_iter=docs(),document_count=g['document_count'])
        if path=='/api/library/whole/document':
            doc=next((d for d in docs() if d['id']==p.get('document_id')),None)
            if not doc:raise InputError('Document not found in this corpus.')
            return doc
        if path=='/api/library/whole/analytics':return analytics(p,g,docs,opts)
        raise InputError('This tool is not yet enabled for whole-corpus streaming. Select an individual stored part for this tool.')
