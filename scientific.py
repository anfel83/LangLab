"""Entry point and provenance for the first scientific analysis milestone."""
from collections import Counter
from dataclasses import replace
import hashlib
import json
from time import monotonic
import platform

import numpy
import scipy
import regex

from engine import Corpus, HEADER, InputError, MAX_VOCAB, integer, normalise
import information
import lexical
import ud_parser

METHOD_VERSION = 4
CONTENT_POS = {'NOUN', 'PROPN', 'VERB', 'ADJ', 'ADV'}


def bounded_number(value, name, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise InputError(f'{name} must be between {low} and {high}.')
    return value


def filter_settings(request):
    mode = request.get('filter_mode', 'contains')
    query = request.get('filter_query', '')
    if mode not in ('contains', 'whole', 'prefix', 'suffix', 'regex'):
        raise InputError('Choose a valid text filter.')
    if not isinstance(query, str) or len(query) > 500:
        raise InputError('Enter an expression of at most 500 characters.')
    return {'mode': mode, 'query': query if query.strip() else ''}


def suggest_words(request):
    corpus = Corpus.from_request(request)
    settings = filter_settings(request)
    matches = word_filter(settings, corpus.fold)
    if matches is None:
        return {'words': []}
    return {'words': [
        {'word': word, 'count': corpus.counts[word]}
        for word in sorted(corpus.counts) if matches(word)
    ]}



def word_filter(selection, fold):
    """Reuse the literal search rules for filters that target one word."""
    chosen = set(selection.get('selected_words', ()))
    if chosen:
        return lambda word: normalise(word, fold) in chosen
    query = selection['query'].strip()
    if not query or selection['mode'] == 'regex' or any(character.isspace() for character in query):
        return None
    target = normalise(query, fold)
    mode = selection['mode']

    def matches(word):
        word = normalise(word, fold)
        if mode == 'whole':
            return word == target
        if mode == 'prefix':
            return word.startswith(target)
        if mode == 'suffix':
            return word.endswith(target)
        return target in word

    return matches



def annotation(corpus, requested, selection):
    if not requested:
        return {'status': 'unavailable', 'reason': 'Enable annotation for lemma frequencies and lexical density.'}
    language = corpus.language.lower()
    filtered = bool(selection['query'])
    if filtered:
        texts = corpus.source_segments
    else:
        texts = [HEADER.sub(' ', corpus.text) if corpus.strip_headers else corpus.text]
    try:
        language, _ = ud_parser.language_code(language)
        result = ud_parser.lexical_words(texts, language)
    except InputError as error:
        return {'status': 'unavailable', 'reason': str(error)}
    words = [w for w in result['words'] if w['pos'] not in {None, 'PUNCT', 'SYM'}]
    if not words:
        return {'status': 'unavailable', 'reason': 'No annotated words outside punctuation or symbols.'}
    matches = word_filter(selection, corpus.fold)
    matching_lemmas = None
    if matches is not None:
        matching_lemmas = lexical.frequency_rows(Counter(
            w['lemma'] for w in words if w['lemma'] not in (None, '', '_') and matches(w['word'])))
    lemmas = Counter(w['lemma'] for w in words if w['lemma'] not in (None, '', '_'))
    content = sum(w['pos'] in CONTENT_POS for w in words)
    return {
        'status': 'ok', 'source': 'automatically predicted Stanza UD', 'package': result['package'],
        'scope': 'retained_segments' if filtered else 'whole_text', 'input_characters': sum(map(len, texts)),
        'retained_segments': selection['retained_segments'] if filtered else None,
        'processors': result['processors'],
        'stanza_version': result['stanza_version'], 'resources_version': result['resources_version'], 'language': language,
        'eligible_words': len(words), 'lemma_coverage_words': sum(lemmas.values()),
        'lexical_density': content / len(words), 'content_words': content,
        'content_pos': sorted(CONTENT_POS), 'lemma_frequencies': lexical.frequency_rows(lemmas),
        'matching_lemma_frequencies': matching_lemmas,
    }


def select_segments(corpus, request):
    settings = filter_settings(request)
    mode, query = settings['mode'], settings['query']
    picked = request.get('selected_words', [])
    if not isinstance(picked, list) or len(picked) > MAX_VOCAB or not all(isinstance(word, str) for word in picked):
        raise InputError('Choose words from the list of matches.')
    chosen = {normalise(word, corpus.fold) for word in picked}
    if chosen:
        matches = word_filter(settings, corpus.fold)
        if matches is None or any(word not in corpus.counts or not matches(word) for word in chosen):
            raise InputError('The selected words no longer match. Choose them again from the list.')
    settings['selected_words'] = sorted(chosen)
    source_segments = len(corpus.sentences)
    if not query:
        return corpus, {**settings, 'source_segments': source_segments, 'retained_segments': source_segments}
    expression = query if mode == 'regex' else regex.escape(normalise(query.strip(), corpus.fold))
    if mode in ('whole', 'prefix'):
        expression = r'(?<!\S)' + expression
    if mode in ('whole', 'suffix'):
        expression += r'(?!\S)'
    try:
        # Patterns apply to the processed token stream of each segment.
        pattern = regex.compile(expression) if not chosen else None
        deadline = monotonic() + 2
        selected, sources = [], []
        for segment, source in zip(corpus.sentences, corpus.source_segments, strict=True):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError
            keep = any(word in chosen for word in segment) if chosen else pattern.search(' '.join(segment), timeout=remaining)
            if keep:
                selected.append(segment)
                sources.append(source)
    except regex.error as error:
        raise InputError(f'Invalid regular expression: {error}') from error
    except TimeoutError as error:
        raise InputError('The filter took too long. Use a simpler expression.') from error
    if not selected:
        raise InputError('No segments matched the filter.')
    checksum = hashlib.sha256(json.dumps(selected, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    info = {**settings, 'source_segments': source_segments,
            'retained_segments': len(selected), 'processed_sha256': checksum}
    return replace(corpus, sentences=selected, source_segments=sources, counts=Counter(w for s in selected for w in s),
                   warnings=[*corpus.warnings, 'The text filter selects segments before analysis and splitting. Its results describe that subset.']), info


def analyse(request):
    corpus = Corpus.from_request(request)
    corpus, selection = select_segments(corpus, request)
    report = corpus.report()
    matches = word_filter(selection, corpus.fold)
    matching_words = lexical.frequency_rows(Counter(
        {word: frequency for word, frequency in corpus.counts.items() if matches(word)}
    )) if matches is not None else None
    params = {
        'mattr_window': integer(request.get('mattr_window', 50), 'MATTR window', 2, 200_000),
        'hdd_draw_size': integer(request.get('hdd_draw_size', 42), 'HD-D draw size', 2, 200_000),
        'mtld_threshold': bounded_number(request.get('mtld_threshold', .72), 'MTLD threshold', .5, .95),
        'ngram_order': integer(request.get('ngram_order', 2), 'Distribution n-gram order', 2, 5),
        'lm_order': integer(request.get('lm_order', 3), 'Language-model order', 1, 4),
        'alpha': bounded_number(request.get('alpha', .5), 'Additive smoothing', .001, 10),
        'test_fraction': bounded_number(request.get('test_fraction', .2), 'Test fraction', .1, .5),
        'lm_min_count': integer(request.get('lm_min_count', 2), 'Minimum training count', 1, 100),
    }
    annotated = request.get('annotate', False)
    if type(annotated) is not bool:
        raise InputError('Annotation must be enabled or disabled.')
    params['annotate'] = annotated
    profile = lexical.analyse(corpus, report, window=params['mattr_window'], draw_size=params['hdd_draw_size'],
                              threshold=params['mtld_threshold'], order=params['ngram_order'])
    profile['matching_word_frequencies'] = matching_words
    info = information.empirical(corpus, params['lm_order'])
    info['held_out'] = information.held_out(corpus.sentences, order=params['lm_order'], alpha=params['alpha'],
                                           test_fraction=params['test_fraction'], min_count=params['lm_min_count'])
    info['compression'] = information.compression(corpus.sentences)
    reference = None
    if 'reference_text' in request:
        reference = Corpus.from_request({**request, 'text': request['reference_text'],
                                         'language': request.get('reference_language', 'und')})
    info['reference'] = information.distributions(corpus.counts, reference.counts) if reference else None
    return {
        'schema_version': 1, 'method_set': 'langlab.lexical_information', 'method_version': METHOD_VERSION,
        'parameters': params, 'selection': selection, 'lexical': profile, 'information': info,
        'annotation': annotation(corpus, annotated, selection),
        'warnings': report['warnings'],
        'provenance': {'target': report['provenance'], 'reference': reference.report()['provenance'] if reference else None,
                       'python': platform.python_version(), 'numpy': numpy.__version__, 'scipy': scipy.__version__},
    }
