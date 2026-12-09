"""Corpus and embedding calculations. No network or UI dependencies."""
from collections import Counter
from dataclasses import dataclass
import hashlib, math, unicodedata, os, platform, random
import numpy as np
import regex
from language_compat import dictionary_tokens
import gensim
import scipy
from gensim.models import KeyedVectors, Word2Vec

MAX_CHARS = 2_000_000
MAX_TOKENS = 200_000
MAX_VOCAB = 30_000
TOKEN = regex.compile(r"[\p{L}\p{N}][\p{L}\p{M}\p{N}]*(?:['’][\p{L}\p{N}][\p{L}\p{M}\p{N}]*)*")
HEADER = regex.compile(r"<[A-Za-z][A-Za-z0-9_.:]*(?:-[A-Za-z0-9_.:]+)+>")
BOUNDARY = regex.compile(r"[.!?。！？؟\r\n]+")
UNSEGMENTED = regex.compile(r"[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}\p{Script=Myanmar}]")

class InputError(ValueError):
    pass

def normalise(text, fold):
    return unicodedata.normalize('NFC', text.casefold() if fold else text)

def integer(value, name, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise InputError(f'{name} must be an integer from {lo} to {hi}.')
    return value

def source_segments(text, mode):
    if mode == 'segmented':
        yield from text.splitlines()
        return
    start = 0
    for boundary in BOUNDARY.finditer(text):
        # Keep terminal punctuation for linguistic annotation.
        yield text[start:boundary.end()]
        start = boundary.end()
    yield text[start:]


@dataclass
class Corpus:
    text: str
    language: str
    mode: str
    fold: bool
    sentences: list
    counts: Counter
    warnings: list
    strip_headers: bool
    headers_removed: int
    source_segments: list[str]

    @classmethod
    def from_request(cls, p):
        text, language = p.get('text'), p.get('language', 'und')
        mode, fold = p.get('mode', 'unicode'), p.get('fold', True)
        strip_headers = p.get('strip_headers', True)
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
            raise InputError(f'Provide non-empty text of at most {MAX_CHARS:,} characters.')
        if not isinstance(language, str) or len(language) > 80:
            raise InputError('Language label must be at most 80 characters.')
        if mode not in ('unicode', 'segmented') or type(fold) is not bool or type(strip_headers) is not bool:
            raise InputError('Invalid tokenisation or case option.')
        cleaned, removed = HEADER.subn(' ', text) if strip_headers else (text, 0)
        sentences, sources = [], []
        for source in source_segments(cleaned, mode):
            segment = normalise(source, fold)
            tokens = (segment.split() if mode == 'segmented' else
                      dictionary_tokens(segment, TOKEN) if UNSEGMENTED.search(segment) else TOKEN.findall(segment))
            if tokens:
                sentences.append(tokens)
                sources.append(source.strip())
        counts = Counter(w for s in sentences for w in s)
        if not counts:
            raise InputError('No tokens found in corpus.')
        warnings = []
        if mode == 'unicode' and UNSEGMENTED.search(cleaned):
            warnings.append('ICU dictionary segmentation applied to text in scripts requiring word splitting. Boundaries are approximate; use pre-segmented text for reviewed tokens.')
        if any(len(s) > 10000 for s in sentences):
            warnings.append('A sentence exceeds 10,000 tokens. Training is disabled until you split long lines/sentences.')
        return cls(text, language or 'und', mode, fold, sentences, counts, warnings, strip_headers, removed, sources)

    def report(self):
        return frequency_report(self.counts,len(self.sentences),self.warnings,dict(sha256=hashlib.sha256(self.text.encode()).hexdigest(),language=self.language,tokenisation=self.mode,tokenisation_detail=('ICU dictionary segmentation + Unicode word runs' if self.mode == 'unicode' and UNSEGMENTED.search(self.text) else 'Pre-segmented whitespace' if self.mode == 'segmented' else 'Unicode word runs'),casefold=self.fold,ignore_corpus_headers=self.strip_headers,headers_removed=self.headers_removed,normalisation='NFC',unicode_version=unicodedata.unidata_version,regex_version=regex.__version__))


def frequency_report(counts_map,sentence_count,warnings,provenance):
    n = sum(counts_map.values())
    rows = [{'word':w, 'count':c, 'ppm':c/n*1e6, 'rank':i} for i,(w,c) in enumerate(sorted(counts_map.items(), key=lambda x:(-x[1],x[0])),1)]
    entropy = -sum((c/n)*math.log2(c/n) for c in counts_map.values())
    ranks = np.arange(1,len(rows)+1,dtype=float)
    counts = np.array([r['count'] for r in rows], dtype=float)
    fit = None
    if len(rows) >= 3 and np.ptp(counts) > 0:
        x,y = np.log10(ranks),np.log10(counts)
        slope,intercept = np.polyfit(x,y,1)
        pred = intercept+slope*x
        fit = dict(slope=float(slope),intercept=float(intercept),r2=float(1-np.sum((y-pred)**2)/np.sum((y-y.mean())**2)),rmse=float(np.sqrt(np.mean((y-pred)**2))))
    return dict(tokens=n,types=len(rows),sentences=sentence_count,entropy=entropy,ttr=len(rows)/n,hapax=sum(c==1 for c in counts_map.values()),rows=rows,fit=fit,warnings=warnings,provenance=provenance)


def ngrams(corpus, n):
    n=integer(n,'n',2,5)
    counts=Counter(tuple(s[i:i+n]) for s in corpus.sentences for i in range(len(s)-n+1))
    ranked=sorted(counts.items(), key=lambda x:(-x[1],x[0]))
    return {'n':n,'total':sum(counts.values()),'unique':len(counts),'rows':[{'text':' '.join(words),'count':count} for words,count in ranked[:200]]}

def matched_token_sample(corpus, size, seed):
    """Sample token positions without replacement; this is not a sentence sample."""
    tokens = [word for sentence in corpus.sentences for word in sentence]
    integer(size, 'sample size', 1, len(tokens))
    integer(seed, 'sample seed', 0, 2147483640)
    frequencies = Counter(tokens[i] for i in random.Random(seed).sample(range(len(tokens)), size))
    return {'tokens': size, 'types': len(frequencies), 'ttr': len(frequencies)/size,
            'entropy': -sum((n/size)*math.log2(n/size) for n in frequencies.values()),
            'hapax': sum(n == 1 for n in frequencies.values()), 'seed': seed,
            'method': 'Random token positions without replacement; sentence order and genre balance are not preserved.'}

def train(corpus, p, *, max_work=25_000_000):
    if not isinstance(p, dict):
        raise InputError("Training parameters must be an object.")
    if any(len(s)>10000 for s in corpus.sentences):
        raise InputError('Split sentences longer than 10,000 tokens before training.')
    params = {k:integer(p.get(k,d),k,lo,hi) for k,d,lo,hi in [('dimensions',40,8,128),('window',5,1,15),('min_count',2,1,100),('epochs',40,1,100),('seed',42,0,2147483640),('runs',3,1,5)]}
    algorithm = p.get('algorithm','skipgram')
    if algorithm not in ('skipgram','cbow'):
        raise InputError('Choose skipgram or cbow.')
    if sum(c>=params['min_count'] for c in corpus.counts.values())<2:
        raise InputError('At least two vocabulary words must meet minimum count.')
    retained = {w for w,c in corpus.counts.items() if c >= params['min_count']}
    if not any(sum(w in retained for w in s)>=2 for s in corpus.sentences):
        raise InputError('No sentence contains two retained tokens; no context to train on.')
    if sum(corpus.counts.values())*params['epochs']*params['runs'] > max_work:
        raise InputError('Training budget exceeded; reduce corpus size, epochs or runs.')
    models = []
    unchanged = set()
    seeds = [params['seed']+i for i in range(params['runs'])]
    for seed in seeds:
        model = Word2Vec(vector_size=params['dimensions'], window=params['window'],
                         min_count=params['min_count'], epochs=params['epochs'],
                         sg=int(algorithm == 'skipgram'), workers=1, seed=seed,
                         negative=5, sample=0, hs=0)
        model.build_vocab(corpus.sentences)
        initial = model.wv.vectors.copy()
        model.train(corpus.sentences, total_examples=model.corpus_count,
                    total_words=model.corpus_total_words, epochs=model.epochs)
        changed = np.any(initial != model.wv.vectors, axis=1)
        if not np.isfinite(model.wv.vectors).all():
            raise InputError('Training produced invalid vectors. Try a different training configuration.')
        unchanged.update(word for word, updated in zip(model.wv.index_to_key, changed) if not updated)
        models.append(model.wv)
    if unchanged:
        words = [word for word in models[0].index_to_key if word not in unchanged]
        if len(words) < 2:
            raise InputError('Fewer than two words learned vectors in every run. Try more training epochs or a corpus with more repeated context.')
        for i, original in enumerate(models):
            updated = KeyedVectors(vector_size=original.vector_size)
            updated.add_vectors(words, original[words])
            models[i] = updated
    primary=models[0]
    # PCA on at most 150 most frequent retained vectors, no per-run alignment.
    words=primary.index_to_key[:150]
    matrix=np.asarray([primary[w] for w in words],dtype=float)
    centered=matrix-matrix.mean(axis=0)
    _,s,vt=np.linalg.svd(centered,full_matrices=False)
    xy=centered@vt[:2].T
    variance=float(np.sum(s[:2]**2)/np.sum(s**2)) if np.sum(s**2)>0 else None
    warnings = list(corpus.warnings)
    if sum(corpus.counts.values()) < 10000:
        warnings.append('Word2Vec was trained on fewer than 10,000 words. Its word similarities may be unreliable; a larger corpus with varied contexts can help.')
    if unchanged:
        warnings.append(f'{len(unchanged):,} words were excluded because their vectors stayed at their initial values in at least one run.')
    info = {
        'vocabulary': len(primary),
        'excluded_types': len(corpus.counts) - len(primary),
        'unchanged_types': len(unchanged),
        'parameters': {
            **params, 'algorithm': algorithm, 'seeds': seeds, 'workers': 1,
            'negative': 5, 'sample': 0, 'gensim_version': gensim.__version__,
            'numpy_version': np.__version__, 'scipy_version': scipy.__version__,
            'python_version': platform.python_version(),
            'python_hash_seed': os.environ.get('PYTHONHASHSEED', 'unset'),
            'platform': platform.platform(), 'exclude_unchanged_vectors': True,
        },
        'projection': {
            'points': [dict(word=w, x=float(x), y=float(y), count=corpus.counts[w])
                       for w, (x, y) in zip(words, xy)],
            'explained_variance': variance,
        },
        'warnings': warnings,
    }
    return models,info

def vector_calculation(a, b):
    # Gensim stores float32, but the dot product, norms and distance use float64.
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise InputError('Invalid vector: distances require finite components.')
    norm_a, norm_b = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if not norm_a or not norm_b:
        raise InputError('Zero-norm vector: cosine undefined.')
    dot = float(np.dot(a, b))
    similarity = 1.0 if np.array_equal(a, b) else float(np.clip(dot / (norm_a * norm_b), -1, 1))
    return {'dot_product': dot, 'norm_a': norm_a, 'norm_b': norm_b,
            'similarity': similarity, 'distance': 1 - similarity,
            'euclidean': float(np.linalg.norm(a - b))}


def cosine(a, b):
    return vector_calculation(a, b)['similarity']


def compare(corpus, models, a, b, parameters=None):
    if not isinstance(a, str) or not isinstance(b, str):
        raise InputError('Enter two words.')
    parameters = parameters or {}
    pretrained = parameters.get('source') == 'gensim-data'
    fold = corpus.fold or pretrained
    a, b = (normalise(word.strip(), fold) for word in (a, b))
    primary = models[0]
    missing = list(dict.fromkeys(word for word in (a, b) if word not in primary))
    if missing:
        excluded = [word for word in missing
                    if parameters.get('exclude_unchanged_vectors') and corpus.counts[word] >= parameters['min_count']]
        if excluded:
            names = ', '.join(repr(word) for word in excluded)
            raise InputError(f'No learned vector for {names}. Training left its vector unchanged in at least one run.')
        message = 'Try a word covered by the pretrained model.' if pretrained else 'Check spelling, tokenisation or minimum count.'
        raise InputError(f"Out of model vocabulary: {', '.join(repr(word) for word in missing)}. {message}")
    va, vb = primary[a], primary[b]
    calculation = vector_calculation(va, vb)
    scores = [calculation['similarity'], *(cosine(model[a], model[b]) for model in models[1:])]
    # GloVe lookup is uncased. On a case-sensitive corpus, sum the observed spellings
    # sharing the same lookup key so the displayed count matches the queried word.
    counts = corpus.counts
    if pretrained and not corpus.fold:
        counts = Counter()
        for word, frequency in corpus.counts.items():
            counts[normalise(word, True)] += frequency
    neighborhoods = [{'word': word, 'similarity': cosine(va, primary[word])}
                     for word, _ in primary.most_similar(a, topn=min(12, len(primary) - 1))]
    neighborhoods.sort(key=lambda neighbor: (-neighbor['similarity'], neighbor['word']))
    map_words = list(dict.fromkeys([a, b] + [item['word'] for item in neighborhoods] +
                                   [word for word, _ in primary.most_similar(b, topn=min(12, len(primary)-1))]))
    matrix = np.asarray([primary[word] for word in map_words], dtype=np.float64)
    centered = matrix - matrix.mean(axis=0)
    _, singular, axes = np.linalg.svd(centered, full_matrices=False)
    coordinates = centered @ axes[:2].T
    if coordinates.shape[1] == 1:
        coordinates = np.column_stack((coordinates, np.zeros(len(map_words))))
    variance = float(np.sum(singular[:2] ** 2) / np.sum(singular ** 2)) if np.sum(singular ** 2) else None
    semantic_map = {'points': [{'word': word, 'x': float(x), 'y': float(y),
                                'count': corpus.counts.get(word, 0), 'queried': True,
                                'similarity': cosine(va, primary[word])}
                               for word, (x, y) in zip(map_words, coordinates)],
                    'explained_variance': variance}
    context_counts = None
    if parameters.get('exclude_unchanged_vectors'):
        retained = {word for word, count in corpus.counts.items() if count >= parameters['min_count']}
        context_counts = Counter()
        for sentence in corpus.sentences:
            known = [word for word in sentence if word in retained]
            if len(known) > 1:
                context_counts.update(word for word in known if word == a or word == b)
    return {
        'a': a, 'b': b, 'similarity': calculation['similarity'],
        'distance': calculation['distance'], 'euclidean': calculation['euclidean'],
        'runs': scores, 'mean': float(np.mean(scores)),
        'sd': float(np.std(scores, ddof=1)) if len(scores) > 1 else None,
        'minimum': min(scores), 'maximum': max(scores),
        'neighbors': neighborhoods, 'semantic_map': semantic_map,
        'count_a': counts[a], 'count_b': counts[b],
        'training_context_occurrences': None if context_counts is None else {'a': context_counts[a], 'b': context_counts[b]},
        'calculation': {**calculation, 'vector_a': va.tolist(), 'vector_b': vb.tolist(),
                        'dimensions': len(va), 'seed': parameters.get('seed')},
    }


def pretrained_info(corpus, vectors, name):
    words=vectors.index_to_key[:150]
    matrix=np.asarray([vectors[w] for w in words],dtype=float)
    centered=matrix-matrix.mean(axis=0)
    _,s,vt=np.linalg.svd(centered,full_matrices=False)
    xy=centered@vt[:2].T
    variance=float(np.sum(s[:2]**2)/np.sum(s**2)) if np.sum(s**2)>0 else None
    return {'vocabulary':len(vectors),'excluded_types':None,
            'parameters':{'source':'gensim-data','model_name':name,'algorithm':'pretrained GloVe','dimensions':vectors.vector_size,'runs':1,'seeds':[None]},
            'projection':{'points':[{'word':w,'x':float(x),'y':float(y),'count':corpus.counts.get(w,0)} for w,(x,y) in zip(words,xy)],'explained_variance':variance},
            'warnings':['Pretrained GloVe reflects its original training data, not your corpus. Frequency counts refer to your current corpus.']}
