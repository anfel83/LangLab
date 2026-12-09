"""Multilingual sentence alignment and contextual word correspondence."""
import threading
import json
from collections import Counter
from unicodedata import normalize

from icu import BreakIterator, Locale, UnicodeString
import numpy as np
import library
from language_compat import coverage
from engine import HEADER

LOCK = threading.Lock()
ENCODER = None
MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
WORD_ALIGNER = None
CACHE = {}

def segments(text, iterator):
    # ICU boundaries count UTF-16 code units, including for non-BMP characters.
    source = UnicodeString(text)
    iterator.setText(source)
    start = iterator.first()
    for end in iterator:
        value = str(source[start:end]).strip()
        if value:
            yield value
        start = end


def sentences(text):
    iterator = BreakIterator.createSentenceInstance(Locale.getRoot())
    return [part for line in HEADER.sub(' ', text).splitlines() for part in segments(line, iterator)]


def words(text):
    return list(segments(text, BreakIterator.createWordInstance(Locale.getRoot())))


def phrase_targets(tokens, links, source_indices, target_language=None):
    """Include short unaligned continuations after a model-linked target word.

    Other source links and punctuation bound the guess; this remains a suggestion.
    """
    anchors = {j for i, j in links if i in source_indices and 0 <= j < len(tokens)
               and any(c.isalnum() for c in tokens[j])}
    linked = {j for _, j in links}
    result = set(anchors)
    for anchor in anchors:
        for j in range(anchor + 1, min(len(tokens), anchor + 4)):
            if j in linked or not any(c.isalnum() for c in tokens[j]):
                break
            result.add(j)
    # French noun + de + noun can express one translation (e.g. "cérémonie de noces").
    # The word aligner may link its components to unrelated source words.
    if str(target_language or '').lower().split('-')[0] in ('fr', 'french', 'français'):
        for anchor in anchors:
            if anchor >= 2 and tokens[anchor - 1].casefold() == 'de' and any(c.isalpha() for c in tokens[anchor - 2]):
                result.update((anchor - 2, anchor - 1))
    return sorted(result)

def highlighted_segments(text, indices):
    """Preserve the exact passage while marking the ICU tokens at these indices."""
    source = UnicodeString(text)
    iterator = BreakIterator.createWordInstance(Locale.getRoot())
    iterator.setText(source)
    start = iterator.first()
    token_index = 0
    result = []
    for end in iterator:
        part = str(source[start:end])
        stripped = part.strip()
        if stripped:
            leading = len(part) - len(part.lstrip())
            trailing = len(part.rstrip())
            if leading: result.append({'text': part[:leading], 'highlight': False})
            result.append({'text': part[leading:trailing], 'highlight': token_index in indices})
            if trailing < len(part): result.append({'text': part[trailing:], 'highlight': False})
            token_index += 1
        elif part:
            result.append({'text': part, 'highlight': False})
        start = end
    for position in range(1, len(result) - 1):
        part = result[position]
        if part['text'].isspace() and result[position - 1]['highlight'] and result[position + 1]['highlight']:
            part['highlight'] = True
    return result

def query_indices(tokens, query):
    folded = [normalize('NFC', token).casefold() for token in tokens]
    size = len(query)
    return {i for start in range(len(folded) - size + 1) if folded[start:start + size] == query
            for i in range(start, start + size)}

def get_models():
    global ENCODER
    if ENCODER is None:
        import torch
        torch.set_num_threads(2)
        from sentence_transformers import SentenceTransformer
        options = dict(device='cpu', revision=MODEL_REVISION, token=False,
                       trust_remote_code=False, model_kwargs={'use_safetensors': True})
        try:
            ENCODER = SentenceTransformer(MODEL_ID, local_files_only=True, **options)
        except OSError:
            ENCODER = SentenceTransformer(MODEL_ID, **options)
        ENCODER.eval()
    return ENCODER

def align_pair(text_a, text_b):
    a,b=sentences(text_a),sentences(text_b)
    if not a or not b: raise library.LibraryError('Both files must contain sentences.')
    if len(a)>400 or len(b)>400: raise library.LibraryError('The prototype supports up to 400 sentences per document. Split larger documents into paired files.')
    enc=get_models()
    av=enc.encode(a,normalize_embeddings=True,show_progress_bar=False)
    bv=enc.encode(b,normalize_embeddings=True,show_progress_bar=False)
    # Dynamic programming supports missing, split and merged sentences. Scores
    # come from multilingual semantic embeddings, not sentence length.
    n,m=len(a),len(b); dp=np.full((n+1,m+1),-1e9); dp[0,0]=0; back={}
    for i in range(n+1):
        for j in range(m+1):
            if i==0 and j==0: continue
            options=[]
            if i: options.append((dp[i-1,j]-.3,(i-1,j,0)))
            if j: options.append((dp[i,j-1]-.3,(i,j-1,0)))
            for x,y in ((1,1),(1,2),(2,1)):
                if i<x or j<y: continue
                v=av[i-x:i].mean(axis=0);w=bv[j-y:j].mean(axis=0)
                sim=float(np.dot(v,w)/(np.linalg.norm(v)*np.linalg.norm(w)+1e-12))
                options.append((dp[i-x,j-y]+sim-.40-.08*(x+y-2),(i-x,j-y,sim)))
            dp[i,j],back[i,j]=max(options,key=lambda k:k[0])
    pairs=[];i,j=n,m
    while i or j:
        pi,pj,score=back[i,j]
        pairs.append({'a':' '.join(a[pi:i]),'b':' '.join(b[pj:j]),'score':round(score,3) if pi<i and pj<j else None})
        i,j=pi,pj
    return list(reversed(pairs))

def align_lines(text_a, text_b):
    a,b=text_a.splitlines(),text_b.splitlines()
    if not a or not b or any(not line.strip() for line in a+b):
        raise library.LibraryError('Line-aligned files must have one non-empty passage per line; remove blank lines in copies first.')
    if len(a)!=len(b): raise library.LibraryError(f'Line counts differ ({len(a)} and {len(b)}). Use files with matching line counts.')
    if len(a)>400: raise library.LibraryError('At most 400 lines per document. Split larger documents into paired files.')
    return [{'a':x.strip(),'b':y.strip(),'score':None} for x,y in zip(a,b)]


def align(user_id,corpus_id,token,method='semantic'):
    if method not in ('semantic','lines'): raise library.LibraryError('Unknown alignment method.')
    with LOCK:
        data = library.operation('/api/library/get', {'id': corpus_id}, token)
        if data['corpus']['kind'] != 'parallel':
            raise library.LibraryError('Open a parallel corpus first.')
        groups = {}
        for doc in data['documents']:
            groups.setdefault(doc['language'], []).append(doc)
        if len(groups) != 2 or len({len(group) for group in groups.values()}) != 1:
            raise library.LibraryError('Use the same number of files for both languages. Files are paired alphabetically.')
        checked = coverage(MODEL_ID, list(groups)) if method=='semantic' else {'status':'not_required','message':'Manual line pairing does not require a language model.'}
        if checked.get('unsupported'): raise library.LibraryError(checked['message']+' Use line pairing or choose an appropriate model.')
        sources = [sorted(group, key=lambda doc: doc['name']) for group in groups.values()]
        pairs = []
        for a, b in zip(*sources):
            aligned=align_pair(a['text'],b['text']) if method=='semantic' else align_lines(a['text'],b['text'])
            pairs.extend({**pair, 'file_a': a['name'], 'file_b': b['name']} for pair in aligned)
        result = {'languages': list(groups), 'pairs': pairs, 'method': 'Multilingual MiniLM sentence embeddings' if method=='semantic' else 'User-supplied line pairing', 'alignment_type':method}
        result['language_coverage']=checked
        CACHE[(user_id, corpus_id)] = result
    return result


def reviewed_pairs(pairs, reviews):
    lookup={json.dumps(review['original'],sort_keys=True,ensure_ascii=False):review['correction'] for review in reviews}
    occurrences=Counter()
    for pair in pairs:
        original={key:pair[key] for key in ('file_a','file_b','a','b')}
        signature=json.dumps(original,sort_keys=True,ensure_ascii=False)
        occurrences[signature]+=1
        original['occurrence']=occurrences[signature]
        review=lookup.get(json.dumps(original,sort_keys=True,ensure_ascii=False))
        if review and review['verified']:
            yield {**pair,'a':review['a'],'b':review['b'],'reviewed':True,'review_notes':review['words']}
        else:
            yield {**pair,'reviewed':False,'review_notes':''}

def report(user_id, corpus_id, token):
    """Export all current pairs with original text and separate user reviews."""
    with LOCK:
        alignment=CACHE.get((user_id,corpus_id))
        if alignment is None: raise library.LibraryError('Prepare this corpus first.')
        reviews=library.operation('/api/library/parallel-reviews/list',{'id':corpus_id},token)['reviews']
        lookup={json.dumps(review['original'],sort_keys=True,ensure_ascii=False):review['correction'] for review in reviews}
        occurrences=Counter();rows=[]
        for pair in alignment['pairs']:
            original={key:pair[key] for key in ('file_a','file_b','a','b')}
            signature=json.dumps(original,sort_keys=True,ensure_ascii=False);occurrences[signature]+=1
            original['occurrence']=occurrences[signature]
            correction=lookup.get(json.dumps(original,sort_keys=True,ensure_ascii=False))
            verified=bool(correction and correction['verified'])
            rows.append({'file_a':pair['file_a'],'file_b':pair['file_b'],'original_a':pair['a'],'original_b':pair['b'],
                         'accepted_a':correction['a'] if verified else pair['a'],'accepted_b':correction['b'] if verified else pair['b'],
                         'review_status':'verified' if verified else 'unverified review' if correction else 'not reviewed',
                         'review_a':correction['a'] if correction else '', 'review_b':correction['b'] if correction else '',
                         'review_notes':correction['words'] if correction else '', 'score':pair['score']})
        return {'languages':alignment['languages'],'method':alignment.get('method','Unknown'),'rows':rows}

def search(user_id, corpus_id, query, language=None, token=None, suggest_words=True):
    if type(suggest_words) is not bool: raise library.LibraryError('Invalid word matching option.')
    global WORD_ALIGNER
    query = normalize('NFC', library.required(query, 'Search word or phrase', 100))
    query_tokens = [token.casefold() for token in words(query)]
    with LOCK:
        alignment = CACHE.get((user_id, corpus_id))
        if alignment is None:
            raise library.LibraryError('Align this corpus first.')
        first, second = alignment['languages']
        word_coverage = coverage('mbert', [first,second]) if suggest_words else None
        if word_coverage and word_coverage['unsupported']: suggest_words=False
        if language is None:
            language = first
        if language not in (first, second):
            raise library.LibraryError('Choose a search language from this corpus.')
        source, target = ('a', 'b') if language == first else ('b', 'a')
        matching = []
        total = 0
        reviews=library.operation('/api/library/parallel-reviews/list',{'id':corpus_id},token)['reviews'] if token else []
        for pair in reviewed_pairs(alignment['pairs'],reviews):
            if not pair[source]:
                continue
            tokens = words(pair[source])
            indices = query_indices(tokens, query_tokens)
            if indices:
                total += 1
                if len(matching) < 100: matching.append((pair, tokens, indices))
        if suggest_words and any(pair[target] for pair,_,_ in matching) and WORD_ALIGNER is None:
            try:
                from simalign import SentenceAligner
            except ImportError as error:
                raise library.LibraryError('Word suggestions require SimAlign. Install it with the command in the README, or turn off word suggestions to search passages.') from error
            WORD_ALIGNER = SentenceAligner(model='bert', token_type='bpe', matching_methods='i', device='cpu')
        results = []
        for pair, tokens, indices in matching:
            translated = words(pair[target])
            matches = []
            targets = []
            estimate_available = suggest_words and bool(pair[target]) and len(tokens) <= 150 and len(translated) <= 150
            if estimate_available:
                tokenizer = WORD_ALIGNER.embed_loader.tokenizer
                limit = WORD_ALIGNER.embed_loader.emb_model.config.max_position_embeddings
                sizes = (len(tokenizer(row, is_split_into_words=True, verbose=False)['input_ids'])
                         for row in (tokens, translated))
                estimate_available = all(size <= limit for size in sizes)
            if estimate_available:
                links = WORD_ALIGNER.get_word_aligns(tokens, translated)['itermax']
                targets = phrase_targets(translated, links, indices, second if language == first else first)
                matches = [translated[j] for j in targets]
            results.append({'source': pair[source], 'target': pair[target],
                            'source_file': pair['file_' + source], 'target_file': pair['file_' + target],
                            'matches': matches, 'estimate_available': estimate_available,
                            'source_segments': highlighted_segments(pair[source], indices),
                            'target_segments': highlighted_segments(pair[target], set(targets)),
                            'reviewed': pair['reviewed'], 'review_notes': pair['review_notes']})
    return {'results': results, 'total': total, 'truncated': total > len(results), 'word_matching': suggest_words, 'word_coverage':word_coverage,
            'alignment_type':alignment.get('alignment_type','semantic'), 'source_language': language, 'target_language': second if language == first else first,
            'method': 'SimAlign multilingual BERT' if suggest_words else 'Passage search'}
