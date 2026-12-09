#!/usr/bin/env python3
"""Import authentic corpus data into an existing local LangLab account.

No network access or writes until the user confirms terms and signs in.
Large imports are split into analysable volumes; exact duplicate text is skipped.
"""
import argparse
import getpass
import hashlib
import io
import json
import re
import sqlite3
import tempfile
import unicodedata
import zipfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen

import catalogue
import library
from engine import Corpus, MAX_CHARS, MAX_TOKENS, MAX_VOCAB, InputError

STARTER = {
    'en':'en_ewt', 'fr':'fr_gsd', 'de':'de_gsd', 'es':'es_ancora',
    'pt':'pt_bosque', 'it':'it_isdt', 'nl':'nl_alpino', 'sv':'sv_talbanken',
    'fi':'fi_tdt', 'ar':'ar_padt', 'zh':'zh_gsd', 'ja':'ja_gsd',
}
# Direct linear-text sample archive links from corpusdata.org/formats.asp.
SAMPLE_ROOT = 'https://www.corpusdata.org/'
SAMPLES = {
    'coca': ('COCA', 'en', 'coca/samples/coca-samples-text.zip'),
    'glowbe': ('GloWbE', 'en', 'glowbe/samples/text.zip'),
    'coha': ('COHA', 'en', 'coha/samples/text.zip'),
    'corona': ('Coronavirus', 'en', 'corona/samples/text.zip'),
    'wiki': ('English-Corpora Wikipedia', 'en', 'wiki/samples/text.zip'),
    'tv': ('TV', 'en', 'tv/samples/tv-text.zip'),
    'movies': ('Movies', 'en', 'movies/samples/movies-text.zip'),
    'soap': ('SOAP', 'en', 'soap/samples/soap-text.zip'),
    'span': ('Corpus del Español', 'es', 'span/samples/text.zip'),
    'port': ('Corpus do Português', 'pt', 'port/samples/text.zip'),
}
# Only explicitly named matching archives; generic database(1).zip names cannot establish source identity.
KNOWN_PAIRS = {
    'coca': ('coca-samples-db.zip','coca-samples-lexicon.zip'),
    'soap': ('soap-db.zip','soap-lexicon.zip'),
    'tv': ('tv-db.zip','tv-lexicon.zip'),
    'movies': ('movies-db.zip','movies-lexicon.zip'),
}
MAX_ARCHIVE = 2_000_000_000
MAX_LINE = 16_000_000
VOLUME_CHARS = min(MAX_CHARS, 1_500_000)
VOLUME_DOCS = 200


def digest(text):
    return hashlib.sha256(unicodedata.normalize('NFC', text.replace('\r\n', '\n').replace('\r', '\n')).strip().encode('utf-8')).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def save_volumes(name, language, documents, metadata, token, *, folder_name=None):
    """One atomic transaction per dataset. Keep document boundaries and original names.

    Check document identities and text within this owner's matching dataset.
    Identical documents in different datasets remain part of each dataset. Never remove/overwrite any existing data.
    Validate the same engine limits used when opening a saved corpus.
    """
    uid = library.get_user(token)
    name = library.required(name, 'Corpus name', 95)
    language = library.required(language, 'Language', 30)
    source_id = library.required(metadata.get('id'), 'Dataset ID', 200)
    with library.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        identities = {}
        for row in db.execute('SELECT c.id,s.metadata FROM corpus_sources s JOIN corpora c ON c.id=s.corpus_id WHERE c.user_id=? AND c.kind=\'single\'', (uid,)):
            old = json.loads(row['metadata'])
            fields = ('id', 'version', 'language', 'tokenisation', 'transformation', 'archive_sha256', 'database_sha256', 'lexicon_sha256')
            if all(old.get(k) == metadata.get(k) for k in fields):
                for document in db.execute('SELECT name,text FROM documents WHERE corpus_id=?', (row['id'],)):
                    identities[document['name']] = digest(document['text'])
        folder_id = None
        if folder_name:
            folder_name = library.required(folder_name, 'Folder name')
            db.execute('INSERT OR IGNORE INTO folders(user_id,name) VALUES(?,?)', (uid, folder_name))
            folder_id = db.execute('SELECT id FROM folders WHERE user_id=? AND name=?', (uid, folder_name)).fetchone()['id']
        originals = {d['name']:d for d in metadata.get('documents', [])}
        ids, batch, chars, tokens, types = [], [], 0, 0, set()
        seen_names = {}
        skipped, stored, total_chars = 0, 0, 0
        mode = metadata.get('tokenisation', 'unicode')
        def flush():
            nonlocal batch, chars, tokens, types, stored, total_chars
            if not batch: return
            combined = '\n\n'.join(d['text'] for d in batch)
            # Final actual validation, not just a length estimate.
            Corpus.from_request({'text':combined, 'language':language, 'mode':mode, 'strip_headers':False})
            label = f'{name} · volume {len(ids)+1} [{digest(combined)[:10]}]'
            cid = db.execute('INSERT INTO corpora(user_id,folder_id,name,kind) VALUES(?,?,?,?)', (uid,folder_id,label,'single')).lastrowid
            db.executemany('INSERT INTO documents(corpus_id,name,language,text) VALUES(?,?,?,?)', [(cid,d['name'],language,d['text']) for d in batch])
            info = dict(metadata, documents=[dict(originals.get(d['name'], {}), **({'source_record':d['source_record']} if 'source_record' in d else {}), name=d['name'], sha256=hashlib.sha256(d['text'].encode()).hexdigest()) for d in batch],
                        imported_text_sha256=hashlib.sha256(combined.encode()).hexdigest(), volume=len(ids)+1,
                        volume_count=None, document_count=len(batch), character_count=len(combined))
            db.execute('INSERT INTO corpus_sources(corpus_id,metadata) VALUES(?,?)', (cid,json.dumps(info,ensure_ascii=False)))
            ids.append(cid); stored += len(batch); total_chars += len(combined)
            batch, chars, tokens, types = [], 0, 0, set()
        for d in documents:
            filename = library.required(d.get('name'), 'File name', 255)
            text = d.get('text')
            if not isinstance(text,str) or not text.strip() or '\x00' in text:
                raise InputError(f'Empty or invalid document: {filename}. No partial import saved.')
            if d.get('language', language) != language:
                raise InputError(f'Language mismatch in {filename}.')
            key = digest(text)
            if filename in seen_names and seen_names[filename] != key:
                raise InputError(f'Conflicting source document ID: {filename}. No partial import saved.')
            seen_names[filename] = key
            if filename in identities:
                if identities[filename] != key:
                    raise InputError(f'Existing source document differs: {filename}. No partial import saved.')
                skipped += 1
                continue
            if len(text) > VOLUME_CHARS:
                raise InputError(f'{filename} exceeds the whole-document limit ({VOLUME_CHARS:,} characters). No partial import saved.')
            c = Corpus.from_request({'text':text,'language':language,'mode':mode,'strip_headers':False})
            n = sum(c.counts.values()); vocab = set(c.counts)
            if batch and (len(batch)>=VOLUME_DOCS or chars+2+len(text)>VOLUME_CHARS or tokens+n>MAX_TOKENS or len(types|vocab)>MAX_VOCAB):
                flush()
            chars += len(text) + (2 if batch else 0); tokens += n; types.update(vocab)
            batch.append({'name':filename,'text':text, **({'source_record':d['source_record']} if 'source_record' in d else {})}); identities[filename] = key
        flush()
        for cid in ids:
            info = json.loads(db.execute('SELECT metadata FROM corpus_sources WHERE corpus_id=?',(cid,)).fetchone()['metadata'])
            info['volume_count'] = len(ids)
            db.execute('UPDATE corpus_sources SET metadata=? WHERE corpus_id=?',(json.dumps(info,ensure_ascii=False),cid))
        if not ids and not skipped:
            raise InputError('No documents found. Nothing imported.')
    return {'ids':ids,'documents':stored,'duplicates':skipped,'characters':total_chars}


def catalogue_source(source_id, token, folder, count=10):
    def save(path, p, tok, *, source_metadata):
        return save_volumes(p['name'], source_metadata['language'], p['documents'], source_metadata, tok, folder_name=folder)
    return catalogue.import_corpus({'source_id':source_id,'accepted':True,'article_count':count}, token, save=save)


def archive_lines(path, encoding='auto'):
    """Yield (member, line number, decoded line) without extracting ZIP paths."""
    with zipfile.ZipFile(path) as z:
        members = [m for m in z.infolist() if not m.is_dir() and Path(m.filename).suffix.lower() in ('.txt','.tsv','.csv')]
        if not members or sum(m.file_size for m in members)>MAX_ARCHIVE:
            raise InputError(f'{path.name}: no supported text members or expanded size exceeds 2 GB.')
        for member in sorted(members, key=lambda x:x.filename):
            with z.open(member) as raw:
                with io.BufferedReader(raw) as stream:
                    prefix = stream.peek(4)[:4]
                    codec = ('utf-16' if prefix.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig') if encoding == 'auto' else encoding
                    with io.TextIOWrapper(stream, encoding=codec, errors='strict', newline=None) as text:
                        num=0
                        while True:
                            line = text.readline(MAX_LINE+1)
                            if not line: break
                            num += 1
                            if len(line)>MAX_LINE: raise InputError(f'{member.filename}:{num}: line too large.')
                            yield member.filename,num,line.rstrip('\r\n')


def mark_boundaries(text):
    # The provider documents standalone @ as omitted-word markers. Keep them
    # visible, but insert sentence boundaries to avoid artificial adjacency.
    text = re.sub(r'(?<!\S)(?:@(?:[ \t]+@)*)(?!\S)', lambda m: '\n'+m.group(0)+'\n', text)
    return re.sub(r'(?<!\S)<p>(?!\S)', '\n', text)


# Match the two exact decoded lines of the known COCA anomaly. Do not
# treat arbitrary unidentified records as continuations.
COCA_CONTINUATION = (
    'text_blog.txt', 261, '5134241',
    'a0f718f30ce08648f78a687d626fba790fe80319dd6f11461e268dceed91d53d',
    'dda04d885770f89fdb7f5c35a26491a4eb759664470a52b29453e90c916b5e34',
)


def linear_documents(path, language, encoding='auto'):
    """Provider textID records; accept only the verified COCA anomaly."""
    pattern = re.compile(r'^\s*(?:@@|##\s*)?(\d+)\s+(\S.*)$')
    pending = None
    for member,num,line in archive_lines(path,encoding):
        if pending and member != pending['member']:
            yield pending['document']; pending = None
        if not line.strip() or re.fullmatch(r'[-\s]+',line) or re.fullmatch(r'textid\s+text',line,re.I): continue
        m=pattern.fullmatch(line)
        if not m:
            if pending and language == 'en' and (
                member, num-1, pending['id'], pending['line_sha256'],
                hashlib.sha256(line.encode('utf-8')).hexdigest()
            ) == COCA_CONTINUATION and pending['line'] == num-1:
                # Preserve the literal unnumbered @@ and newline. Attachment
                # to the preceding record is inferred, not provider-confirmed.
                pending['document']['text'] += '\n'+mark_boundaries(line)
                pending['document']['source_record'] = {
                    'member':member,'numbered_line':num-1,'continuation_line':num,
                    'interpretation':'Unnumbered @@ line retained as continuation of preceding document (inferred from source context).',
                    'numbered_line_sha256':pending['line_sha256'],
                    'continuation_line_sha256':COCA_CONTINUATION[-1],
                }
                continue
            raise InputError(f'{member}:{num}: expected textID followed by complete text. Not a supported linear sample.')
        ident,text=m.groups()
        if re.fullmatch(r'\d+\s+\d+',text): raise InputError(f'{member}:{num}: this looks like a token database, not linear text. Use --pair.')
        if pending: yield pending['document']
        pending = {'member':member,'line':num,'id':ident,
                   'line_sha256':hashlib.sha256(line.encode('utf-8')).hexdigest(),
                   'document':{'name':f'text-{ident}.txt','language':language,'text':mark_boundaries(text)}}
    if pending: yield pending['document']


def paired_documents(database, lexicon, language, encoding='auto', lex_encoding='auto'):
    """Decode the provider's textID / offset / wordID tables using a disk index.

    The caller must identify the matching release and corpus. IDs alone cannot
    establish that a lexicon belongs to the token table. POS/lemma are not added
    to working text, which LangLab tokenises and annotates normally.
    """
    with tempfile.TemporaryDirectory(prefix='langlab-lexicon-') as tmp:
        conn=sqlite3.connect(Path(tmp)/'words.sqlite3')
        try:
            conn.execute('CREATE TABLE lex(id INTEGER PRIMARY KEY, surface TEXT NOT NULL)')
            # Some provider lexicons repeat an identical word ID. Ignore only
            # the same surface mapping; never select one of conflicting forms.
            conn.execute("""CREATE TRIGGER reject_conflicting_surface
                BEFORE UPDATE OF surface ON lex
                WHEN OLD.surface IS NOT NEW.surface
                BEGIN SELECT RAISE(ABORT, 'Conflicting surface forms for a lexicon word ID'); END""")
            insert = ('INSERT INTO lex VALUES(?,?) ON CONFLICT(id) DO UPDATE '
                      'SET surface=excluded.surface WHERE lex.surface IS NOT excluded.surface')
            rows=[]
            for member,num,line in archive_lines(lexicon,lex_encoding):
                fields=line.split('\t')
                if not line.strip() or re.fullmatch(r'[-\s]+',line) or fields[0].strip().lower() in ('wordid','wid'): continue
                if len(fields)<4 or not fields[0].strip().isdigit():
                    raise InputError(f'{member}:{num}: invalid lexicon row.')
                rows.append((int(fields[0]),fields[1]))
                if len(rows)>=20000:
                    conn.executemany(insert,rows); rows.clear()
            conn.executemany(insert,rows); conn.commit()
            if conn.execute('SELECT COUNT(*) FROM lex').fetchone()[0]==0: raise InputError('Empty lexicon.')
            @lru_cache(maxsize=100000)
            def word(wid):
                row=conn.execute('SELECT surface FROM lex WHERE id=?',(wid,)).fetchone()
                if row is None: raise InputError(f'Word ID {wid} missing from lexicon. Check corpus/release pairing.')
                return row[0] if row[0].strip() else '\n'
            current=None; last=None; words=[]; closed=set(); doc_chars=0
            for member,num,line in archive_lines(database,encoding):
                if not line.strip() or re.fullmatch(r'[-\s]+',line) or re.fullmatch(r'textid\s+id\s+wordid',line,re.I): continue
                fields=line.split()
                if len(fields)!=3 or not all(v.isascii() and v.isdigit() for v in fields):
                    raise InputError(f'{member}:{num}: expected textID, offset, wordID; check database format.')
                doc,offset,wid=map(int,fields)
                if current is not None and doc!=current:
                    yield {'name':f'text-{current}.txt','language':language,'text':mark_boundaries(' '.join(words))}
                    closed.add(current); words=[]; last=None; doc_chars=0
                if doc in closed: raise InputError(f'{member}:{num}: non-contiguous textID {doc}; order the database by document and offset first.')
                if last is not None and offset<=last: raise InputError(f'{member}:{num}: repeated or unordered offset in textID {doc}.')
                current,last=doc,offset
                surface=word(wid); doc_chars+=len(surface)+1
                if doc_chars>VOLUME_CHARS+1: raise InputError(f'Text {doc} exceeds whole-document size limit.')
                words.append(surface)
            if current is not None: yield {'name':f'text-{current}.txt','language':language,'text':mark_boundaries(' '.join(words))}
        finally:
            conn.close()


def provider_metadata(id,name,language,transformation,**extra):
    return dict(id=id,name=name,language=language,source=SAMPLE_ROOT+'formats.asp',
                licence='Provider sample; review local-use and redistribution restrictions',
                terms=SAMPLE_ROOT+'restrictions.asp',attribution=SAMPLE_ROOT+'formats.asp',
                version='Provider sample (release not stated)',split='sample',genre='Provider corpus',
                imported_at=datetime.now(timezone.utc).isoformat(),tokenisation='unicode',
                transformation=transformation,**extra)


def download_sample(url, path):
    req=Request(url,headers={'User-Agent':'LangLab local corpus importer/1.0','Accept-Encoding':'identity'})
    # Only fixed provider URLs are accepted by the CLI.
    with urlopen(req, timeout=60) as response, open(path,'wb') as out:
        if not response.geturl().startswith(('https://www.corpusdata.org/','https://corpusdata.org/')):
            raise InputError('Unexpected redirect away from corpusdata.org.')
        size=0
        for chunk in iter(lambda:response.read(1024*1024),b''):
            size+=len(chunk)
            if size>MAX_ARCHIVE: raise InputError('Download exceeds 2 GB.')
            out.write(chunk)
    if not zipfile.is_zipfile(path): raise InputError('Provider returned something other than a ZIP archive.')


def sample_import(key, token, folder, encoding, local=None, *, legacy_encoding=None):
    name,lang,rel=SAMPLES[key]; url=SAMPLE_ROOT+rel
    with tempfile.TemporaryDirectory(prefix='langlab-sample-') as tmp:
        path=Path(local) if local else Path(tmp)/'sample.zip'
        if not local: download_sample(url,path)
        info=provider_metadata('corpusdata-'+key,name,lang,'Extract original textID and linear text; retain @ masking and add boundaries at @ runs and paragraph markers. No POS/lemma imported.',download=url,archive_sha256=file_digest(path),archive_name=path.name)
        info['encoding']=encoding
        try:
            return save_volumes(name+' sample',lang,linear_documents(path,lang,encoding),info,token,folder_name=folder)
        except UnicodeDecodeError:
            if encoding!='auto' or not legacy_encoding: raise
            print(f'  Strict UTF-8/UTF-16 decoding failed; retrying with your selected {legacy_encoding} encoding.',flush=True)
            info['encoding']=legacy_encoding
            return save_volumes(name+' sample',lang,linear_documents(path,lang,legacy_encoding),info,token,folder_name=folder)


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--starter',action='store_true',help='Wikipedia + UD test split for 12 initial languages')
    ap.add_argument('--languages',nargs='+',choices=STARTER,help='Limit starter languages')
    ap.add_argument('--articles',type=int,default=10,help='Wikipedia articles per language (1–100)')
    ap.add_argument('--samples',action='store_true',help='Download ten public linear-text samples (excluding very large NOW and iWeb)')
    ap.add_argument('--downloaded',action='store_true',help='Prefer explicitly named local database/lexicon pairs; never guess generic database.zip matches')
    ap.add_argument('--archive-dir',type=Path,default=Path.home()/'Downloads',help='Directory containing local archives (default: ~/Downloads)')
    ap.add_argument('--sample',action='append',choices=SAMPLES,default=[],help='Download an additional provider sample; repeatable')
    ap.add_argument('--local-sample',nargs=2,action='append',default=[],metavar=('SAMPLE_ID','ZIP'),help='Import a previously downloaded linear-text sample ZIP')
    ap.add_argument('--pair',nargs=4,action='append',default=[],metavar=('NAME','LANG','DATABASE_ZIP','LEXICON_ZIP'),help='Import matched local database and lexicon ZIPs; repeatable')
    ap.add_argument('--encoding',default='auto',choices=['auto','utf-8-sig','utf-16','cp1252','cp850','latin-1'],help='Database/linear archive encoding; auto uses BOM or UTF-8')
    ap.add_argument('--lex-encoding',default='auto',choices=['auto','utf-8-sig','utf-16','cp1252','cp850','latin-1'])
    ap.add_argument('--legacy-encoding',choices=['cp1252','cp850','latin-1'],help='Explicit fallback for linear sample files if strict auto decoding fails')
    ap.add_argument('--folder',default='Downloaded corpora')
    ap.add_argument('--list',action='store_true',help='List sources without signing in or downloading')
    a=ap.parse_args(argv)
    langs=a.languages or list(STARTER)
    jobs=[]
    if a.starter:
        for lang in langs:
            for id in ('hf-wikipedia-'+lang,'ud-'+STARTER[lang]):
                e=catalogue.BY_ID[id]
                jobs.append((e['name'],lambda id=id:catalogue_source(id,token,a.folder,a.articles),e['terms']))
    matched = {}
    if a.downloaded:
        for key,(db_name,lex_name) in KNOWN_PAIRS.items():
            db,lex=a.archive_dir/db_name,a.archive_dir/lex_name
            if db.is_file() and lex.is_file(): matched[key]=(db,lex)
        print('Recognised local pairs:', ', '.join(matched) or 'none')
        print('Generic database*.zip files are not guessed; use --pair for those.')
    def run_pair(name,lang,db,lex,key=None):
        db_hash,lex_hash=file_digest(db),file_digest(lex)
        ident='corpusdata-'+key if key else 'corpusdata-local-'+hashlib.sha256((name+'\0'+lang+'\0'+lex_hash).encode()).hexdigest()[:24]
        meta=provider_metadata(ident,name,lang,'Reconstruct surface tokens in original offset order with spaces; blank surface rows become line breaks. Retain @ masking and add boundaries at @ runs and paragraph markers; original lemma/POS and source metadata not imported.',database_name=db.name,database_sha256=db_hash,lexicon_name=lex.name,lexicon_sha256=lex_hash,matching_note='Pair identified by explicit archive names or user; matching IDs alone do not prove compatibility.',database_encoding=a.encoding,lexicon_encoding=a.lex_encoding)
        return save_volumes(name,lang,paired_documents(db,lex,lang,a.encoding,a.lex_encoding),meta,token,folder_name=a.folder)
    def local_or_remote(key,db,lex):
        name,lang,_=SAMPLES[key]
        try:
            return run_pair(name+' sample',lang,db,lex,key)
        except (OSError,ValueError,RuntimeError,sqlite3.Error,zipfile.BadZipFile) as error:
            if not (a.samples or key in a.sample): raise
            print(f'  Local pair failed: {error}. Trying provider linear sample instead.',flush=True)
            return sample_import(key,token,a.folder,a.encoding,legacy_encoding=a.legacy_encoding)
    for key,(db,lex) in matched.items():
        name,lang,_=SAMPLES[key]
        jobs.append((name+' downloaded database',lambda key=key,db=db,lex=lex:local_or_remote(key,db,lex),SAMPLE_ROOT+'restrictions.asp'))
    for key in dict.fromkeys((list(SAMPLES) if a.samples else [])+a.sample):
        if key in matched: continue
        jobs.append((SAMPLES[key][0]+' sample',lambda key=key:sample_import(key,token,a.folder,a.encoding,legacy_encoding=a.legacy_encoding),SAMPLE_ROOT+'formats.asp'))
    for key,path in a.local_sample:
        if key not in SAMPLES: ap.error('Unknown sample ID: '+key)
        jobs.append((SAMPLES[key][0]+' local sample',lambda key=key,path=path:sample_import(key,token,a.folder,a.encoding,path,legacy_encoding=a.legacy_encoding),SAMPLE_ROOT+'formats.asp'))
    for name,lang,db,lex in a.pair:
        jobs.append((name,lambda name=name,lang=lang,db=Path(db),lex=Path(lex):run_pair(name,lang,db,lex),SAMPLE_ROOT+'restrictions.asp'))
    if a.list:
        for lang,slug in STARTER.items(): print(lang, 'Wikipedia / UD '+slug)
        for key,(name,lang,rel) in SAMPLES.items(): print(key,lang,name,SAMPLE_ROOT+rel)
        return 0
    if not jobs: ap.error('Choose --starter, --downloaded, --samples, --sample, --local-sample or --pair. Use --list to view available sources.')
    if not 1<=a.articles<=100: ap.error('--articles must be 1–100.')
    print('Database:',library.DB.resolve())
    if not library.DB.is_file(): ap.error('Existing LangLab database not found. Run from the installed project or set LANGLAB_DB_PATH. No database created.')
    for name,_,terms in jobs: print(f'  {name}: {terms}')
    print('Sources are not full commercial corpora. Review the release licences and permitted local use; some are non-commercial. Existing documents will not be overwritten. Large sources will be split into volumes; exact duplicates skipped.')
    if input('Confirm you have reviewed terms and may import these sources locally (type YES): ').strip()!='YES': return 1
    username=input('Existing LangLab username: ').strip(); password=getpass.getpass('LangLab password (hidden): ')
    try: token,_=library.sign_in({'username':username,'password':password})
    finally: del password
    failures=0; imported=0
    try:
        for name,action,_ in jobs:
            print(f'Importing {name} ...',flush=True)
            try:
                result=action(); imported+=result['documents']
                print(f'  Saved {result["documents"]} documents in {len(result["ids"])} volumes; skipped {result["duplicates"]} duplicates; IDs {result["ids"]}',flush=True)
            except (OSError,ValueError,RuntimeError,sqlite3.Error,zipfile.BadZipFile,ImportError) as error:
                failures+=1; print(f'  FAILED: {error}',flush=True)
    finally: library.sign_out(token)
    print(f'Finished: {imported} documents added; {failures} source(s) failed. Refresh the browser library and select a saved volume in {a.folder!r}.')
    return int(bool(failures))


if __name__=='__main__':
    try: raise SystemExit(main())
    except (ValueError,OSError,EOFError,KeyboardInterrupt) as e: raise SystemExit(f'Import stopped: {e}')
