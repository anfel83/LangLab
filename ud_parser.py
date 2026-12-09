"""Universal Dependencies parsing for installed Stanza language models."""
import threading
import json
from pathlib import Path

from engine import HEADER, InputError

LOCK = threading.Lock()
PIPELINES = {}
PROCESSORS = {
    'en': {'tokenize': 'ewt', 'mwt': 'ewt', 'pos': 'ewt_nocharlm',
           'lemma': 'ewt_nocharlm', 'depparse': 'ewt_nocharlm'},
    'fr': 'tokenize,mwt,pos,lemma,depparse',
}
PACKAGES = {'en': 'ewt', 'fr': 'gsd'}
LEXICAL_PROCESSORS = ('tokenize', 'mwt', 'pos', 'lemma')
MAX_LEXICAL_CHARS = 200_000
MAX_LEXICAL_WORDS = 40_000


def available_languages():
    import stanza.resources.common as resources
    installed = Path.home() / '.cache' / 'stanza' / str(resources.__resources_version__) / 'resources.json'
    try:
        catalogue = json.loads(installed.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        try:
            catalogue = resources.load_resources_json()
        except Exception as error:
            raise InputError("Stanza language catalogue unavailable. Install or initialise the Stanza resources, then retry.") from error
    return {code: details for code, details in catalogue.items()
            if isinstance(code, str) and len(code) <= 8 and isinstance(details, dict)
            and details.get('packages')}


def language_code(value):
    languages = available_languages()
    if not isinstance(value, str):
        raise InputError('Choose a language code.')
    code = value.strip().casefold()
    if code not in languages:
        aliases = {info.get('lang_name', '').casefold(): key for key, info in languages.items() if info.get('lang_name')}
        code = aliases.get(code, code)
    if code not in languages:
        raise InputError('Choose a language in the Stanza model catalogue.')
    details = languages[code]
    packages = details['packages']
    selected = packages.get('default') or packages.get('default_fast')
    processors = packages.get(selected,{}) if isinstance(selected,str) else selected or {}
    if not all(name in processors for name in ('tokenize','pos','lemma','depparse')):
        raise InputError('No complete Stanza annotation pipeline for this language. Import annotated CoNLL-U or choose another supported language.')
    return code, details


def languages():
    result=[]
    for code,details in available_languages().items():
        packages=details['packages']
        package_name=packages.get('default') or packages.get('default_fast')
        package=packages.get(package_name,{}) if isinstance(package_name,str) else package_name or {}
        processors=package
        if all(name in processors for name in ('tokenize','pos','lemma','depparse')):
            result.append({'code':code,'name':details.get('lang_name',code),'package':package.get('package','default')})
    result.sort(key=lambda row:(row['name'].casefold(),row['code']))
    return {'languages':result}


def pipeline_for(language):
    """Call under LOCK so each shared pipeline is constructed and used serially."""
    if language not in PIPELINES:
        try:
            import stanza
            import torch

            torch.set_num_threads(2)
            language, details = language_code(language)
            packages = details['packages']
            package_name=packages.get('default') or packages.get('default_fast')
            package=packages.get(package_name,{}) if isinstance(package_name,str) else package_name or {}
            processors = {key: package.get(key, 'default') for key in ('tokenize','mwt','pos','lemma','depparse') if package.get(key)}
            PIPELINES[language] = stanza.Pipeline(
                lang=language, package=package_name if isinstance(package_name,str) else None,
                processors=processors or 'tokenize,pos,lemma,depparse',
                use_gpu=False, logging_level='ERROR', download_method=stanza.DownloadMethod.REUSE_RESOURCES,
            )
        except Exception as error:
            raise InputError('Could not load the UD language models. Check that Stanza is installed and the model download is available.') from error
    return PIPELINES[language]


def model_metadata(language, processors):
    from stanza import __resources_version__, __version__

    _, details = language_code(language)
    packages=details.get('packages',{}); package_name=packages.get('default') or packages.get('default_fast') or 'default'
    return {'language': language, 'package': package_name, 'processors': processors,
            'stanza_version': __version__, 'resources_version': __resources_version__}


def lexical_words(texts, language):
    if sum(map(len, texts)) > MAX_LEXICAL_CHARS:
        raise InputError(f'Lemma analysis supports up to {MAX_LEXICAL_CHARS:,} characters. Filter the corpus or choose a smaller text.')
    rows = []
    with LOCK:
        pipeline = pipeline_for(language)
        for start in range(0, len(texts), 128):
            batch = texts[start:start + 128]
            docs = pipeline.bulk_process(batch, processors=LEXICAL_PROCESSORS)
            for doc in docs:
                for sentence in doc.sentences:
                    for word in sentence.words:
                        rows.append({'word': word.text, 'lemma': word.lemma, 'pos': word.upos})
                        if len(rows) > MAX_LEXICAL_WORDS:
                            raise InputError(f'Lemma analysis supports up to {MAX_LEXICAL_WORDS:,} annotated words. Filter the corpus or choose a smaller text.')
    processors = ','.join(LEXICAL_PROCESSORS)
    return {**model_metadata(language, processors), 'words': rows}


def analyse(p):
    text, lang = p.get('text'), p.get('language')
    lang, details = language_code(lang)
    if not isinstance(text, str) or not text.strip() or len(text) > 5000:
        raise InputError('Enter up to 5,000 characters for UD analysis.')
    if p.get('strip_headers', True):
        text = HEADER.sub(' ', text)
    with LOCK:
        doc = pipeline_for(lang)(text)
        rows = []
        for number, sentence in enumerate(doc.sentences, 1):
            for word in sentence.words:
                head = 'ROOT' if word.head == 0 else sentence.words[word.head - 1].text
                rows.append({'sentence': number, 'id': word.id, 'word': word.text, 'lemma': word.lemma,
                             'pos': word.upos, 'xpos': word.xpos, 'feats': word.feats, 'head': head,
                             'head_id': word.head, 'relation': word.deprel})
                if len(rows) > 500:
                    raise InputError('UD analysis is limited to 500 words at a time; use a shorter text.')
    trees = [{'sentence': index, 'words': [{'id': word.id, 'form': word.text, 'lemma': word.lemma,
              'upos': word.upos, 'xpos': word.xpos, 'feats': word.feats, 'head': word.head,
              'deprel': word.deprel} for word in sentence.words]} for index, sentence in enumerate(doc.sentences, 1)]
    return {**model_metadata(lang, ['tokenize','mwt','pos','lemma','depparse']), 'sentences': len(doc.sentences),
            'words': rows, 'trees': trees, 'method': 'Stanza Universal Dependencies; automatic analysis may contain errors.'}


def inspect_conllu(p):
    text=p.get('text')
    if not isinstance(text,str) or not text.strip() or len(text)>2_000_000:
        raise InputError('Choose a non-empty CoNLL-U file under 2 MB.')
    trees=[]
    for block in text.replace('\r\n','\n').split('\n\n'):
        words=[]; comments=[]
        for line in block.splitlines():
            if line.startswith('#'):
                comments.append(line); continue
            cols=line.split('\t')
            if len(cols)!=10: raise InputError('Invalid CoNLL-U sentence. Every token row must contain ten tab-separated fields.')
            if '-' in cols[0] or '.' in cols[0]: continue
            try: ident,head=int(cols[0]),int(cols[6])
            except ValueError as error: raise InputError('CoNLL-U word IDs and heads must be integers.') from error
            feats={} if cols[5]=='_' else dict(item.split('=',1) for item in cols[5].split('|'))
            words.append({'id':ident,'form':cols[1],'lemma':None if cols[2]=='_' else cols[2],
                          'upos':None if cols[3]=='_' else cols[3],'xpos':None if cols[4]=='_' else cols[4],
                          'feats':feats,'head':head,'deprel':None if cols[7]=='_' else cols[7]})
        if words: trees.append({'sentence':len(trees)+1,'comments':comments,'words':words})
    if not trees: raise InputError('No CoNLL-U sentences found.')
    return {'sentences':len(trees),'trees':trees,'source':'Manually annotated CoNLL-U'}
