"""Curated public corpus discovery and explicitly requested bounded downloads."""
import hashlib
import io
import re
import zipfile
import json
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode, urlsplit
from engine import Corpus, InputError, MAX_CHARS, integer
import library

RELEASE = 'r2.18'
MAX_BYTES = 16_000_000

# The source page describes the treebank; the pinned repository supplies release-specific terms.
def ud(code, repo, slug, language, licence, genre, *, readme='README.md'):
    root = f'https://github.com/UniversalDependencies/UD_{repo}/tree/{RELEASE}'
    return dict(id='ud-'+slug, name='UD '+repo, languages=language, language=code,
                category='Annotated treebank', access='Direct test split', licence=licence,
                source=f'https://universaldependencies.org/treebanks/{slug}/',
                terms=root+'/LICENSE.txt', attribution=root+'/'+readme, genre=genre,
                version=RELEASE, download=f'https://raw.githubusercontent.com/UniversalDependencies/UD_{repo}/{RELEASE}/{slug}-ud-test.conllu',
                note='Imports sentence text from the test split only; annotations are not imported. Review the release-specific licence and citation instructions.')


def entry(id, name, languages, category, source, access, note):
    return dict(id=id, name=name, languages=languages, category=category, source=source,
                access=access, licence='Check individual dataset terms', note=note)


def wikipedia(language, name):
    dataset_page = 'https://huggingface.co/datasets/wikimedia/wikipedia'
    return {
        'id': f'hf-wikipedia-{language}', 'name': f'Wikipedia ({name}) on Hugging Face',
        'languages': name, 'language': language, 'category': 'Encyclopaedia',
        'access': 'Direct article import', 'licence': 'CC BY-SA 3.0 / GFDL as listed in the dataset card',
        'source': dataset_page, 'terms': dataset_page + '#licensing-information',
        'attribution': 'https://dumps.wikimedia.org/legal.html', 'genre': 'Encyclopaedia',
        'version': '20231101', 'hf_config': '20231101.' + language,
        'download': 'https://datasets-server.huggingface.co/rows',
        'note': 'Imports full article text from the chosen rows. Article titles and original URLs are saved for attribution.',
    }


ENTRIES = [
    *(wikipedia(code, label) for code, label in [
        ('en', 'English'), ('fr', 'French'), ('de', 'German'), ('es', 'Spanish'),
        ('pt', 'Portuguese'), ('it', 'Italian'),
        ('nl', 'Dutch'), ('sv', 'Swedish'), ('fi', 'Finnish'),
        ('ar', 'Arabic'), ('zh', 'Chinese'), ('ja', 'Japanese'),
    ]),
    ud('en','English-EWT','en_ewt','English','CC BY-SA 4.0','Web'),
    ud('fr','French-GSD','fr_gsd','French','CC BY-SA 4.0','Mixed'),
    ud('de','German-GSD','de_gsd','German','CC BY-SA 4.0','News, reviews, wiki'),
    ud('es','Spanish-AnCora','es_ancora','Spanish','CC BY 4.0','News'),
    ud('pt','Portuguese-Bosque','pt_bosque','Portuguese','CC BY-SA 4.0','News'),
    ud('nl','Dutch-Alpino','nl_alpino','Dutch','CC BY-SA 4.0','Mixed',readme='README.txt'),
    ud('sv','Swedish-Talbanken','sv_talbanken','Swedish','CC BY-SA 4.0','News, nonfiction'),
    ud('fi','Finnish-TDT','fi_tdt','Finnish','CC BY-SA 4.0','Mixed',readme='README.txt'),
    ud('it','Italian-ISDT','it_isdt','Italian','CC BY-NC-SA 3.0','Mixed'),
    ud('ar','Arabic-PADT','ar_padt','Arabic','CC BY-NC-SA 3.0','News'),
    ud('zh','Chinese-GSD','zh_gsd','Chinese','CC BY-SA 4.0','Traditional Chinese news and web'),
    ud('ja','Japanese-GSD','ja_gsd','Japanese','CC BY-SA 4.0','News, blogs'),
    entry('ud-all','Universal Dependencies — all treebanks','Multilingual','Annotated treebank','https://universaldependencies.org/download.html','Source directory','All releases and languages; individual treebank terms vary. CoNLL-U needs conversion to plain text for manual import.'),
    entry('opus','OPUS — all parallel corpora','Multilingual','Parallel','https://opus.nlpl.eu/corpora','Source directory','Browse individual collections, language pairs, releases and formats. Select permitted text extracts; this importer does not preserve alignments.'),
    entry('leipzig','Leipzig Corpora Collection','Multilingual','General text','https://cls.wortschatz-leipzig.de/en','Source directory','Download a chosen corpus; extract sentence text, not numeric IDs or frequency lists.'),
    entry('tatoeba','Tatoeba','Multilingual','Parallel','https://tatoeba.org/en/downloads','Manual download','Sentence and translation exports; preserve attribution and check per-sentence terms. Remove TSV metadata for plain text.'),
    entry('gutenberg','Project Gutenberg','Multilingual','Literature','https://www.gutenberg.org/','Manual download','Choose an ebook and its UTF-8 text. Check local copyright and the book licence. No automated crawling of the main site.'),
    entry('wiki','Wikimedia dumps','Multilingual','General text','https://dumps.wikimedia.org/','Manual download','Extract article text from a chosen language dump; keep attribution and observe project terms.'),
    entry('wikisource','Wikisource','Multilingual','Literature','https://wikisource.org/','Manual download','Source texts and transcriptions; check work-specific rights and project terms.'),
    entry('commoncrawl','Common Crawl','Multilingual','Web','https://commoncrawl.org/overview','Manual download','Large web archives; select WET text extracts and assess underlying rights and data quality.'),
    entry('hplt','HPLT datasets','Multilingual','Web','https://hplt-project.org/datasets/v2.0','Manual download','Web-derived monolingual and multilingual datasets; select bounded extracts and review dataset-specific terms.'),
    entry('paracrawl','ParaCrawl (via OPUS)','Multilingual','Parallel','https://opus.nlpl.eu/corpora','Source directory','Web-derived parallel data; find ParaCrawl in OPUS, check release terms.'),
    entry('europarl','Europarl (via OPUS)','European languages','Parallel','https://opus.nlpl.eu/corpora','Source directory','Parliamentary proceedings; choose Europarl and language pair in OPUS.'),
    entry('subtitles','OpenSubtitles (via OPUS)','Multilingual','Parallel','https://opus.nlpl.eu/corpora','Source directory','Subtitle translations; underlying text rights and quality require review.'),
    entry('bnc2014-written','BNC2014 Written','English','Reference','https://cass.lancs.ac.uk/bnc2014/','Restricted / online','Non-commercial research access through approved tools; full written texts are not currently released. No direct import.'),
    entry('bnc2014-spoken','BNC2014 Spoken','English','Spoken','https://corpora.lancs.ac.uk/bnc2014/licence.php','Registration required','Agree to the spoken user licence and register with the provider before obtaining data; XML requires conversion.'),
    entry('childes','CHILDES','Multilingual','Spoken','https://talkbank.org/childes/access/','Registration required','Child language transcripts; follow TalkBank access, citation and privacy rules. CHAT files require conversion.'),
    entry('clarin','CLARIN Virtual Language Observatory','Multilingual','Discovery','https://vlo.clarin.eu/','Source directory','Search participating repositories; filter by corpus and access terms. Not all indexed datasets are free.'),
    entry('clarin-uk','CLARIN UK resources','English, Welsh and others','Discovery','https://www.clarin.ac.uk/resources','Source directory','Discover British, Irish and other language resources; terms differ.'),
    entry('acl','ACL Wiki — corpora for English','English','Discovery','https://www.aclweb.org/aclwiki/Corpora_for_English','Source directory','Includes free downloadable and restricted corpora; follow original provider terms.'),
    entry('gucorpling','Georgetown corpus search','English and others','Discovery','https://gucorpling.org/cqp/','Restricted / online','Guest and restricted corpus searches; download rights differ from search access.'),
    entry('nltk','NLTK data collections','Multilingual','Discovery','https://www.nltk.org/nltk_data/','Source directory','Includes Brown, Gutenberg and other corpus packages; check each package licence and format.'),
]
# Bonn discovery entries. Access to an institutional search interface is not
# permission to obtain a complete local copy. No university credentials collected.
BONN_RCAL = 'https://www.iaak.uni-bonn.de/bael/en/resources-for-students/student-resource/rcal'
BONN_ROMANISTIK = 'https://www.romanistik.uni-bonn.de/studium/infos-1/materialien'

ENTRIES.extend([
    entry('bonn-rcal', 'Uni Bonn — RCAL corpus collection', 'English', 'Discovery', BONN_RCAL, 'Source directory', 'University-listed corpus resources; contact RCAL about access and local-use permissions. Import only an explicitly authorised UTF-8 extract.'),
    entry('bonn-corpora', 'Uni Bonn — BonnCorpora / CORDIAL', 'English', 'Discovery', 'https://www.iaak.uni-bonn.de/bael/en/research/cordial', 'Restricted / online', 'Official project information, not a corpus download or API endpoint. Ask the university for approved access.'),
    entry('bonn-romanistik', 'Uni Bonn — Romanistik corpus directory', 'French, Spanish', 'Discovery', BONN_ROMANISTIK, 'Source directory', 'University directory of historical, contemporary, spoken and learner corpora. Check each original provider before importing a permitted text extract.'),
    entry('bonn-data', 'Uni Bonn — bonndata research repository', 'Multilingual', 'Discovery', 'https://bonndata.uni-bonn.de/catalog/', 'Source directory', 'Discover research datasets; access, reuse and format differ by dataset. Import authorised plain-text extracts, not statistics tables as corpus text.'),
    entry('bonn-sketch', 'Uni Bonn — Sketch Engine institutional access', 'Multilingual', 'Discovery', 'https://www.ulb.uni-bonn.de/de/forschen-und-publizieren/digital-humanities', 'Restricted / online', 'Use the university licence link. Preloaded corpora cannot generally be downloaded in full; result exports also have limits. No automatic extraction or login in LangLab.'),
    entry('bonn-sketch-own', 'Uni Bonn — Sketch Engine user-owned corpus export', 'Multilingual', 'General text', 'https://www.sketchengine.eu/guide/download-a-corpus/', 'Manual download', 'Download your own corpus from Manage corpus > Download as plain text, if rights permit. Do not treat preloaded corpora, word lists or concordance results as complete corpus text.'),
    entry('bonn-frtenten', 'Uni Bonn — frTenTen via Sketch Engine', 'French', 'Web', BONN_ROMANISTIK, 'Restricted / online', 'Institutional access to French web corpus listed by Romanistik; full local download is not enabled.'),
    entry('bonn-estenten', 'Uni Bonn — esTenTen via Sketch Engine', 'Spanish', 'Web', BONN_ROMANISTIK, 'Restricted / online', 'Institutional access to Spanish web corpus listed by Romanistik; full local download is not enabled.'),
    entry('bonn-welsh16', 'Uni Bonn — 16th Century Welsh Translations: POS Tagged Corpus', 'Welsh', 'Annotated text', 'https://bonndata.uni-bonn.de/catalog/datasets/10.60507/FK2/N9MZ8E/', 'Source directory', 'Historical Welsh dataset; inspect the dataset licence and format before converting an authorised text extract. File access and licence not independently verified.'),
])
for slug, name, category in [
    ('ace', 'Australian Corpus of English (ACE)', 'Reference'),
    ('brown', 'Brown Corpus', 'Reference'),
    ('buckeye', 'Buckeye Corpus', 'Spoken'),
    ('ceecs', 'Corpus of Early English Correspondence Sampler (CEECS)', 'Historical'),
    ('colt', 'Bergen Corpus of London Teenage Language (COLT)', 'Spoken'),
    ('flob', 'Freiburg-LOB (FLOB)', 'Reference'),
    ('frown', 'Freiburg-Brown (FROWN)', 'Reference'),
    ('helsinki', 'Helsinki Corpus: Diachronic Part', 'Historical'),
    ('icamet', 'Innsbruck Computer Archive of Machine-readable English Texts (ICAMET)', 'Historical'),
    ('ice', 'International Corpus of English (ICE) / SPICE-Ireland', 'Reference'),
    ('icle', 'International Corpus of Learner English (ICLE)', 'Learner'),
    ('kolhapur', 'Kolhapur Corpus', 'Reference'),
    ('lampeter', 'Lampeter Corpus of Early Modern English Tracts', 'Historical'),
    ('lindsei', 'Louvain International Database of Spoken English Interlanguage (LINDSEI)', 'Learner'),
    ('llc', 'London-Lund Corpus (LLC)', 'Spoken'),
    ('lob', 'Lancaster/Oslo-Bergen Corpus (LOB)', 'Reference'),
    ('newdigate', 'Newdigate Newsletter Corpus', 'Historical'),
    ('pow', 'Polytechnic of Wales Corpus (PoW)', 'Spoken'),
    ('sb', 'Santa Barbara Corpus of Spoken American English', 'Spoken'),
    ('sec', 'Lancaster / IBM Spoken English Corpus (SEC)', 'Spoken'),
    ('wellington-written', 'Wellington Corpus of Written New Zealand English', 'Reference'),
    ('wellington-spoken', 'Wellington Corpus of Spoken New Zealand English', 'Spoken'),
]:
    ENTRIES.append(entry('bonn-rcal-'+slug, 'Uni Bonn RCAL — '+name, 'English', category, BONN_RCAL, 'Restricted / online', 'Listed by RCAL; see its access instructions. Local download and reuse rights have not been established. No automatic import.'))

# Brown is also listed by Bonn RCAL. Use NLTK's independent non-commercial
# distribution, not the institutional corpus computer. Split by genre to fit
# the existing analysis limits; each source document remains separate.
BROWN_URL = 'https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/brown.zip'
BROWN_SHA256 = '9b275f9b3b95d7bd66ccfb7cd259f445a13bbe5d1f4107aba09fd3e8364bafa6'
BROWN_GENRES = dict(zip('abcdefghjklmnpr', ('news','editorial','reviews','religion','hobbies','lore','belles_lettres','government','learned','fiction','mystery','science_fiction','adventure','romance','humor'), strict=True))
for prefix, genre in BROWN_GENRES.items():
    ENTRIES.append(dict(id='brown-'+genre, name='Brown Corpus — '+genre.replace('_',' '),
        languages='English', language='en', category='Reference', access='Direct import',
        source=BONN_RCAL, terms='https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/brown.xml',
        attribution='https://www.nltk.org/book/ch02.html', genre=genre, version='1961 / NLTK archive '+BROWN_SHA256[:12],
        download=BROWN_URL, format='brown', prefix=prefix, split=genre,
        licence='Non-commercial use only (NLTK package terms)',
        note='Also listed by Bonn RCAL. Imports the entire selected genre from the independent NLTK distribution, preserving document names but removing POS tags. Not the full Brown Corpus.'))
BY_ID = {e['id']: e for e in ENTRIES}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(url):
    # Only called with a fixed, catalogue-owned URL; no arbitrary URL or redirects.
    try:
        req = Request(url, headers={'User-Agent':'LangLab corpus importer/0.1','Accept-Encoding':'identity'})
        with build_opener(NoRedirect()).open(req, timeout=30) as response:
            raw = response.read(MAX_BYTES + 1)
    except (OSError, URLError, HTTPError) as error:
        raise InputError('Download failed. Check your internet connection and try again. No corpus was saved.') from error
    if len(raw) > MAX_BYTES:
        raise InputError('Source exceeds the 16 MB download limit. Prepare a smaller text extract manually.')
    return raw


def sentence_text(raw):
    try:
        decoded = raw.decode('utf-8-sig')
    except UnicodeError as error:
        raise InputError('Source is not valid UTF-8.') from error
    # Require exactly one original text comment per sentence block with token rows.
    lines = []
    for block in decoded.replace('\r\n','\n').split('\n\n'):
        records = block.splitlines()
        tokens = [line for line in records if line and not line.startswith('#')]
        if not tokens:
            continue
        if any(len(line.split('\t')) != 10 for line in tokens):
            raise InputError('Unexpected CoNLL-U format; no corpus was saved.')
        texts = [line[len('# text = '):] for line in records if line.startswith('# text = ')]
        if len(texts) != 1 or not texts[0].strip():
            raise InputError('A sentence lacks an original text field; no partial corpus was saved.')
        lines.append(texts[0])
    if not lines:
        raise InputError('No CoNLL-U sentence text found.')
    return '\n'.join(lines)+'\n'


def brown_documents(raw, prefix):
    if hashlib.sha256(raw).hexdigest() != BROWN_SHA256:
        raise InputError('Brown archive checksum changed. Review the upstream package before importing.')
    docs = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = sorted((m for m in archive.infolist() if re.fullmatch(r'brown/c'+prefix+r'\d{2}', m.filename)), key=lambda m:m.filename)
            if not members or len(members)>200 or sum(m.file_size for m in members)>MAX_BYTES:
                raise InputError('Unexpected Brown archive contents.')
            for member in members:
                lines=[]
                for line in archive.read(member).decode('ascii').splitlines():
                    if not line.strip(): continue
                    words=[]
                    for token in line.split():
                        word, sep, tag=token.rpartition('/')
                        if not sep or not word or not tag: raise InputError('Unexpected Brown tagged-token format.')
                        words.append(word)
                    lines.append(' '.join(words))
                if not lines: raise InputError('Empty Brown document.')
                docs.append({'name':member.filename.split('/')[-1]+'.txt','language':'en','text':'\n'.join(lines)+'\n'})
    except (zipfile.BadZipFile, UnicodeError, OSError, RuntimeError) as error:
        raise InputError('Invalid Brown archive; no corpus was saved.') from error
    return docs


def import_wikipedia(entry, p, token, *, save=None):
    save = library.operation if save is None else save
    amount = integer(p.get('article_count', 10), 'Number of articles', 1, 100)
    start = integer(p.get('start_article', 1), 'First article', 1, 10_000_000)
    query = urlencode({
        'dataset': 'wikimedia/wikipedia', 'config': entry['hf_config'],
        'split': 'train', 'offset': start - 1, 'length': amount,
    })
    endpoint = entry['download'] + '?' + query
    raw = download(endpoint)
    try:
        rows = json.loads(raw)['rows']
    except (ValueError, KeyError, TypeError) as error:
        raise InputError('Hugging Face did not return valid article data.') from error
    if not isinstance(rows, list) or not rows or len(rows) > amount:
        raise InputError('No valid articles are available for this range.')
    documents, attribution = [], []
    expected_host = entry['language'] + '.wikipedia.org'
    for index, record in enumerate(rows, start - 1):
        try:
            article = record['row']
            ident, title, source, text = (article[key] for key in ('id', 'title', 'url', 'text'))
            if not all(isinstance(value, str) and value.strip() for value in (ident, title, source, text)):
                raise ValueError('Missing article field')
            parsed = urlsplit(source)
            if (record['row_idx'] != index or record.get('truncated_cells') or
                parsed.scheme != 'https' or parsed.netloc != expected_host or not ident.isdecimal()):
                raise ValueError('Unexpected article record')
        except (ValueError, KeyError, TypeError) as error:
            raise InputError('Hugging Face returned incomplete or unexpected article data. No corpus was saved.') from error
        name = f'wikipedia-{entry["language"]}-{ident}.txt'
        documents.append({'name': name, 'language': entry['language'], 'text': text})
        attribution.append({'name': name, 'title': title, 'source': source, 'row': index + 1,
                            'sha256': hashlib.sha256(text.encode()).hexdigest()})
    combined = '\n\n'.join(doc['text'] for doc in documents)
    if save is library.operation:
        Corpus.from_request({'text': combined, 'language': entry['language'], 'strip_headers': False})
    metadata = {k: entry[k] for k in ('id','name','source','terms','attribution','licence','genre','version','language')}
    metadata.update(provider='Hugging Face Dataset Viewer', dataset='wikimedia/wikipedia',
                    config=entry['hf_config'], split='train', first_article=start, requested_articles=amount,
                    retrieved_articles=len(documents), download=endpoint, documents=attribution,
                    source_sha256=hashlib.sha256(raw).hexdigest(),
                    imported_text_sha256=hashlib.sha256(combined.encode()).hexdigest(),
                    imported_at=datetime.now(timezone.utc).isoformat(), tokenisation='unicode',
                    transformation='Extract full text fields from the response. One file per article.',
                    licence_note='Licence labels from the dataset card. Original article URLs provide per-article attribution.')
    return save('/api/library/create', {
        'name': f'{entry["name"]} · articles {start}–{start + len(documents) - 1}', 'kind': 'single',
        'folder_id': p.get('folder_id'), 'documents': documents,
    }, token, source_metadata=metadata)


def import_corpus(p, token, *, save=None):
    save = library.operation if save is None else save
    library.get_user(token)  # authenticate before any download
    source_id = p.get('source_id')
    if not isinstance(source_id,str) or source_id not in BY_ID:
        raise InputError('Select a catalogue source.')
    e = BY_ID[source_id]
    if p.get('accepted') is not True:
        raise InputError('Review the source terms and confirm permitted use before importing.')
    if 'download' not in e:
        raise InputError('This source requires manual access. Import permitted plain text using the corpus library.')
    if 'hf_config' in e:
        return import_wikipedia(e, p, token, save=save)
    raw = download(e['download'])
    if e.get('format') == 'brown':
        docs=brown_documents(raw,e['prefix'])
        if save is library.operation:
            Corpus.from_request({'text':'\n\n'.join(d['text'] for d in docs),'language':'en','mode':'unicode','strip_headers':False})
        metadata={k:e[k] for k in ('id','name','source','terms','attribution','licence','genre','version','download','language','split')}
        metadata.update(imported_at=datetime.now(timezone.utc).isoformat(),source_sha256=hashlib.sha256(raw).hexdigest(),
                        documents=[{'name':d['name'],'sha256':hashlib.sha256(d['text'].encode()).hexdigest()} for d in docs],
                        transformation='Strip Brown POS tags and reconstruct spacing. One source sentence per line.',tokenisation='unicode')
        return save('/api/library/create',{'name':e['name'],'kind':'single','folder_id':p.get('folder_id'),'documents':docs},token,source_metadata=metadata)
    text = sentence_text(raw)
    # Reject, rather than silently truncate, corpora that cannot fit current analysis limits.
    if save is library.operation:
        Corpus.from_request({'text':text,'language':e['language'],'mode':'unicode','strip_headers':False})
    metadata = {k:e[k] for k in ('id','name','source','terms','attribution','licence','genre','version','download','language')}
    metadata.update(imported_at=datetime.now(timezone.utc).isoformat(), split='test',
                    source_sha256=hashlib.sha256(raw).hexdigest(), imported_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                    transformation='Extract # text comments, one sentence per line; CoNLL-U annotations omitted.',
                    tokenisation='unicode', licence_note='Licence shown by upstream project; release-specific terms and attribution linked. User confirmed permitted use.')
    return save('/api/library/create', {'name':e['name']+' '+RELEASE+' test','kind':'single',
        'folder_id':p.get('folder_id'), 'documents':[{'name':e['id']+'-test.txt','language':e['language'],'text':text}]}, token, source_metadata=metadata)


def import_local(p, token):
    """Record provenance for a user-obtained, permitted text extract; never fetch user URLs."""
    library.get_user(token)
    source_id = p.get('source_id')
    if not isinstance(source_id,str) or source_id not in BY_ID:
        raise InputError('Select a catalogue source.')
    e = BY_ID[source_id]
    if e['access'] == 'Restricted / online':
        raise InputError('Use the provider’s approved tools for this entry; no catalogue import is enabled.')
    if p.get('accepted') is not True:
        raise InputError('Confirm the provider permits your local use.')
    name = library.required(p.get('name'), 'Corpus name')
    version = library.required(p.get('version'), 'Dataset release or date', 200)
    licence = library.required(p.get('licence'), 'Dataset licence or use terms', 500)
    dataset = library.required(p.get('dataset_url'), 'Exact dataset source URL', 1000)
    parsed = urlsplit(dataset)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
        raise InputError('Enter an HTTP(S) source URL without credentials.')
    lang = library.required(p.get('language'), 'Language', 30)
    mode = p.get('mode','unicode')
    docs = p.get('documents')
    if not isinstance(docs,list) or not 1<=len(docs)<=200:
        raise InputError('Select 1–200 permitted UTF-8 text files.')
    prepared=[]; hashes=[]; total=0
    for d in docs:
        if not isinstance(d,dict): raise InputError('Invalid document.')
        filename = library.required(d.get('name'),'File name',255)
        content=d.get('text')
        if not isinstance(content,str) or not content.strip(): raise InputError('Every document must contain text.')
        total+=len(content)+2
        if total>MAX_CHARS: raise InputError('Combined corpus exceeds the current character limit; prepare a smaller extract.')
        prepared.append({'name':filename,'text':content,'language':lang})
        hashes.append({'name':filename,'sha256':hashlib.sha256(content.encode()).hexdigest()})
    Corpus.from_request({'text':'\n\n'.join(d['text'] for d in prepared),'language':lang,'mode':mode,'strip_headers':False})
    metadata=dict(id=e['id'], name=name, source=e['source'], dataset_url=dataset, version=version, licence=licence,
                  licence_note='User-supplied licence, dataset URL and release; not independently verified.', language=lang,
                  split='user-selected extract', tokenisation=mode, imported_at=datetime.now(timezone.utc).isoformat(),
                  documents=hashes, transformation='User-prepared UTF-8 text; no source-format conversion by LangLab.')
    return library.operation('/api/library/create',{'name':name,'kind':'single','folder_id':p.get('folder_id'),'documents':prepared},token,source_metadata=metadata)
