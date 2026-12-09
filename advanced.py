"""Local Sketch Engine-inspired tools. UD relations are not Sketch Engine grammars."""
from collections import Counter, defaultdict, OrderedDict
import hashlib
import math
import regex
from icu import BreakIterator, Locale, UnicodeString
from engine import Corpus, HEADER, InputError, integer, normalise
from corpus_tools import documents
import ud_parser

ANNOTATION_BATCH_CHARS = 12_000
ANNOTATION_CACHE = OrderedDict()


def annotation_chunks(text):
    """Keep whole sentences together while bounding ordinary inference batches."""
    source = UnicodeString(text)
    iterator = BreakIterator.createSentenceInstance(Locale.getRoot())
    iterator.setText(source)
    start = iterator.first()
    chunk = []
    size = 0
    for end in iterator:
        part = str(source[start:end])
        if chunk and size + len(part) > ANNOTATION_BATCH_CHARS:
            yield ''.join(chunk)
            chunk, size = [], 0
        chunk.append(part)
        size += len(part)
        start = end
    if chunk:
        yield ''.join(chunk)


def annotate(docs, lang, strip, progress=None):
    lang, _ = ud_parser.language_code(lang)
    signature = hashlib.sha256()
    for doc in docs:
        content = doc['text'].encode('utf-8')
        signature.update(len(content).to_bytes(8, 'big'))
        signature.update(content)
    cache_key = (lang, strip, signature.digest())
    result = []
    total_chars = sum(len(doc['text']) for doc in docs)
    processed = 0
    with ud_parser.LOCK:
        if cache_key in ANNOTATION_CACHE:
            ANNOTATION_CACHE.move_to_end(cache_key)
            if progress is not None:
                progress(total_chars, total_chars)
            return ANNOTATION_CACHE[cache_key]
        pipeline = ud_parser.pipeline_for(lang)
        for i, document in enumerate(docs):
            text = HEADER.sub(' ', document['text']) if strip else document['text']
            for chunk in annotation_chunks(text):
                if progress is not None:
                    progress(processed, total_chars)
                if not chunk.strip():
                    processed += len(chunk)
                    continue
                doc = pipeline(chunk)
                for sentence in doc.sentences:
                    words = [{'word': w.text, 'lemma': w.lemma, 'pos': w.upos,
                              'head': w.head, 'id': w.id, 'relation': w.deprel} for w in sentence.words]
                    result.append((i, words))
                processed += len(chunk)
        if progress is not None:
            progress(total_chars, total_chars)
        annotation = result, ud_parser.model_metadata(lang, ['tokenize', 'pos', 'lemma', 'depparse'])
        ANNOTATION_CACHE[cache_key] = annotation
        while len(ANNOTATION_CACHE) > 2:
            ANNOTATION_CACHE.popitem(last=False)
    return annotation


def index_relations(sentences, fold):
    counts, profiles, examples = Counter(), defaultdict(Counter), {}
    def key(w):
        if w['pos'] in (None, 'PUNCT', 'SYM') or not w['lemma'] or w['lemma'] == '_':
            return None
        return normalise(w['lemma'], fold), w['pos']
    for file_index, sentence in sentences:
        words = {w['id']: w for w in sentence}
        for w in sentence:
            child = key(w)
            if child is None:
                continue
            counts[child] += 1
            head = key(words[w['head']]) if w['head'] in words else None
            if head is None or not w['relation']:
                continue
            for node, other, rel in ((head, child, 'dependent:'+w['relation']), (child, head, 'head:'+w['relation'])):
                feature = (rel, *other)
                profiles[node][feature] += 1
                examples.setdefault((node, feature), {'file_index':file_index, 'sentence':' '.join(x['word'] for x in sentence)})
    return counts, profiles, examples


def resolve(counts, word, pos, fold):
    if not isinstance(word, str) or not word.strip() or len(word)>100:
        raise InputError('Enter a lemma of 1–100 characters.')
    lemma = normalise(word.strip(), fold)
    matches = sorted(k for k in counts if k[0] == lemma and (not pos or k[1] == pos))
    if not matches:
        raise InputError(f'No annotated lemma {lemma!r} with the selected POS.')
    if len(matches) > 1:
        raise InputError('Choose a part of speech for this lemma: '+', '.join(k[1] for k in matches))
    return matches[0]


def score(n, a, b):
    return 14 + math.log2(2*n/(a+b)) if n else None


def grammatical(p, docs, sentences, index=None):
    tool, fold = p['tool'], p.get('fold', True)
    minimum = integer(p.get('minimum', 2), 'minimum count', 1, 200000)
    counts, profiles, examples = index if index is not None else index_relations(sentences, fold)
    a = resolve(counts, p.get('node'), p.get('pos',''), fold)
    pa = profiles[a]
    # Marginals count relation events (not token occurrences); each arc contributes once per direction.
    node_marginals, other_marginals = Counter(), Counter()
    for node, profile in profiles.items():
        for (relation, lemma, pos), n in profile.items():
            node_marginals[(node, relation)] += n
            other_marginals[(relation, lemma, pos)] += n
    def association(node, feature, n):
        return score(n, node_marginals[(node, feature[0])], other_marginals[feature]) if n else None
    def item(f, n):
        rel, lemma, pos = f
        return {'relation':rel, 'lemma':lemma, 'pos':pos, 'count':n,
                'logdice':association(a,f,n), **examples[(a,f)]}
    common = {'node':a[0], 'pos':a[1], 'node_count':counts[a]}
    if tool == 'sketch':
        rows = [item(f,n) for f,n in pa.items() if n>=minimum]
        rows.sort(key=lambda r:(r['relation'],-r['logdice'],r['lemma'],r['pos']))
        return {**common,'total_rows':len(rows),'rows':rows[:500]}
    if tool == 'difference':
        b = resolve(counts,p.get('other'),p.get('other_pos',''),fold)
        pb = profiles[b]
        rows=[]
        for f in pa.keys()|pb.keys():
            na,nb=pa[f],pb[f]
            if max(na,nb)<minimum: continue
            rel,lemma,pos=f
            rows.append({'relation':rel,'lemma':lemma,'pos':pos,'count_a':na,'count_b':nb,
                         'logdice_a':association(a,f,na),'logdice_b':association(b,f,nb),
                         'per1000_a':1000*na/counts[a],'per1000_b':1000*nb/counts[b],
                         'difference_per1000':1000*(na/counts[a]-nb/counts[b]),
                         'example_a':examples.get((a,f)), 'example_b':examples.get((b,f))})
        rows.sort(key=lambda r:(-abs(r['difference_per1000']),r['relation'],r['lemma'],r['pos']))
        return {**common,'other':b[0],'other_pos':b[1],'other_count':counts[b],'total_rows':len(rows),'rows':rows[:500]}
    # Cosine of nonnegative relation-specific count vectors, not embedding similarity.
    norm=math.sqrt(sum(n*n for n in pa.values()))
    rows=[]
    for b,pb in profiles.items():
        if b==a or b[1]!=a[1] or counts[b]<minimum or not norm: continue
        shared=pa.keys()&pb.keys()
        if not shared: continue
        similarity=sum(pa[f]*pb[f] for f in shared)/(norm*math.sqrt(sum(n*n for n in pb.values())))
        rows.append({'lemma':b[0],'pos':b[1],'count':counts[b],'similarity':min(1.0,similarity),'shared_features':len(shared)})
    rows.sort(key=lambda r:(-r['similarity'],-r['count'],r['lemma']))
    return {**common,'total_rows':len(rows),'rows':rows[:200]}


# Deliberately small CQL-like grammar: sequences of single-attribute predicates or [].
ATOM=regex.compile(r'\[\s*(?:(word|lemma|pos|tag)\s*=\s*"((?:\\.|[^"\\])*)"\s*)?\]')
def compile_query(query, fold):
    if not isinstance(query,str) or not query.strip() or len(query)>500:
        raise InputError('Enter a token query of at most 500 characters.')
    atoms=[]; i=0
    while i<len(query):
        if query[i:].isspace(): break
        i+=len(query[i:])-len(query[i:].lstrip())
        m=ATOM.match(query,i)
        if not m: raise InputError('Supported query: [word="..."] [lemma="..."] [pos="..."] or []. No quantifiers or Boolean operators.')
        attr, expr=m.groups(); i=m.end()
        try: atoms.append((('pos' if attr=='tag' else attr),regex.compile(expr,regex.IGNORECASE|regex.FULLCASE if fold and attr in ('word','lemma') else 0)) if attr else (None,None))
        except regex.error as e: raise InputError('Invalid token regular expression: '+str(e)) from e
    if not 1<=len(atoms)<=10: raise InputError('Use 1–10 token conditions.')
    return atoms


def token_query(p,sentences):
    from time import monotonic
    atoms=compile_query(p.get('query'),p.get('fold',True)); rows=[]; total=0; deadline=monotonic()+3
    try:
        for fi, words in sentences:
            for i in range(len(words)-len(atoms)+1):
                remain=deadline-monotonic()
                if remain<=0: raise TimeoutError
                if all(attr is None or pattern.fullmatch(words[i+j].get(attr) or '', timeout=max(.000001,deadline-monotonic())) for j,(attr,pattern) in enumerate(atoms)):
                    total+=1
                    if len(rows)<200:
                        rows.append({'file_index':fi,'left':' '.join(w['word'] for w in words[:i]),'match':' '.join(w['word'] for w in words[i:i+len(atoms)]),'right':' '.join(w['word'] for w in words[i+len(atoms):])})
    except TimeoutError as e: raise InputError('Token query timed out. Use a simpler expression.') from e
    return {'rows':rows,'total_rows':total}


def distribution(p,docs):
    node=p.get('node'); fold=p.get('fold',True)
    if not isinstance(node,str) or not node.strip() or len(node)>100: raise InputError('Enter an exact processed word.')
    node=normalise(node.strip(),fold); rows=[]
    for d in docs:
        if not d['text'].strip(): continue
        try: c=Corpus.from_request({**p,'text':d['text']})
        except InputError as e:
            if str(e)=='No tokens found in corpus.': continue
            raise
        n=sum(c.counts.values()); v=c.counts[node]
        rows.append({'file':d['name'],'tokens':n,'count':v,'per_million':v*1e6/n})
    if not rows: raise InputError('No corpus tokens.')
    n=sum(r['tokens'] for r in rows); hits=sum(r['count'] for r in rows)
    if n>200000: raise InputError('Corpus limit is 200,000 tokens.')
    dp=.5*sum(abs(r['count']/hits-r['tokens']/n) for r in rows) if hits else None
    return {'node':node,'total_rows':len(rows),'rows':rows,'tokens':n,'count':hits,'dp':dp}


def analyse(p, progress=None):
    tool=p.get('tool'); docs=documents(p); lang=p.get('language','und'); strip=p.get('strip_headers',True)
    if type(strip) is not bool or type(p.get('fold',True)) is not bool: raise InputError('Invalid preprocessing option.')
    if tool=='distribution': result=distribution(p,docs); meta=None
    elif tool in ('sketch','difference','thesaurus','query'):
        if tool=='query': compile_query(p.get('query'),p.get('fold',True))
        sentences,meta=annotate(docs,lang,strip,progress=progress) if progress is not None else annotate(docs,lang,strip)
        result=token_query(p,sentences) if tool=='query' else grammatical(p,docs,sentences)
    else: raise InputError('Choose an advanced corpus tool.')
    return {**result,'tool':tool,'method_version':1,'annotation':meta,'documents':[{'name':d['name'],'sha256':hashlib.sha256(d['text'].encode()).hexdigest()} for d in docs], 'parameters':{k:v for k,v in p.items() if k not in ('text','documents')},'limitations':'Automatic UD annotation; not Sketch Engine grammar equivalence. Token queries use UD words, not original character spans.' if meta else 'Exact processed token counts; DP depends on document partition.'}
