"""Local account and corpus library for the loopback-only prototype."""
import hashlib, hmac, json, os, secrets, sqlite3, threading
from collections import Counter
from pathlib import Path
from unicodedata import normalize

DB = Path(os.environ.get('LANGLAB_DB_PATH', Path(__file__).resolve().parent / 'data' / 'library.sqlite3'))
ADMIN_USERNAME = os.environ.get('LANGLAB_ADMIN_USERNAME', 'admin')
SESSIONS = {}
SESSION_LOCK = threading.Lock()

class LibraryError(ValueError):
    pass


class AccessDenied(LibraryError):
    pass

class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

def connect():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=30, factory=ClosingConnection)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, password BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL, UNIQUE(user_id,name));
    CREATE TABLE IF NOT EXISTS corpora(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), folder_id INTEGER REFERENCES folders(id), name TEXT NOT NULL, kind TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, corpus_id INTEGER NOT NULL REFERENCES corpora(id) ON DELETE CASCADE, name TEXT NOT NULL, language TEXT NOT NULL, text TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS preferences(
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        hide_username INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS registration_profiles(
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        age INTEGER NOT NULL CHECK(age BETWEEN 1 AND 130),
        university TEXT NOT NULL,
        country TEXT NOT NULL,
        study_field TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS email_accounts(
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        first_name TEXT NOT NULL, last_name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE, phone TEXT NOT NULL,
        token_hash TEXT UNIQUE, expires_at INTEGER NOT NULL,
        verified INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS saved_comparisons(
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL, result TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS research_sessions(
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL, snapshot TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS research_session_models(
        session_id INTEGER PRIMARY KEY REFERENCES research_sessions(id) ON DELETE CASCADE,
        model_data BLOB NOT NULL
    );
    CREATE TABLE IF NOT EXISTS concordance_tables(
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL, data TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS parallel_reviews(
        corpus_id INTEGER NOT NULL REFERENCES corpora(id) ON DELETE CASCADE,
        pair_key TEXT NOT NULL, review TEXT NOT NULL,
        PRIMARY KEY(corpus_id,pair_key)
    );
    CREATE TABLE IF NOT EXISTS administrator(
        slot INTEGER PRIMARY KEY CHECK(slot = 1),
        user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS corpus_sources(
        corpus_id INTEGER PRIMARY KEY REFERENCES corpora(id) ON DELETE CASCADE,
        metadata TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS highlights(
        id INTEGER PRIMARY KEY,
        document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        start_offset INTEGER NOT NULL,
        end_offset INTEGER NOT NULL,
        UNIQUE(document_id, start_offset, end_offset)
    );
    ''')
    try: os.chmod(DB, 0o600)
    except OSError: pass
    return db

def required(value, label, maximum=120):
    if not isinstance(value, str) or not value.strip() or len(value)>maximum:
        raise LibraryError(f'{label} must contain 1–{maximum} characters.')
    return value.strip()

def language_key(label):
    return normalize('NFC', label).casefold()

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 310000)

def registration_profile(p):
    age = p.get('age')
    if type(age) is not int or not 1 <= age <= 130:
        raise LibraryError('Enter your age in whole years.')
    return (age, required(p.get('university'), 'University', 200),
            required(p.get('country'), 'Country', 120),
            required(p.get('study_field'), 'Linguistics-related study or research', 200))


def is_administrator(db, uid):
    return db.execute('SELECT 1 FROM administrator WHERE slot=1 AND user_id=?', (uid,)).fetchone() is not None


def provision_admin(password):
    """Set up the sole administrator from a local console."""
    if not isinstance(password, str) or not 8 <= len(password) <= 1024:
        raise LibraryError('Password must be 8–1024 characters.')
    salt = secrets.token_bytes(16)
    digest = password_hash(password, salt)
    with SESSION_LOCK:
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO users(username,salt,password) VALUES(?,?,?) '
                       'ON CONFLICT(username) DO UPDATE SET salt=excluded.salt,password=excluded.password',
                       (ADMIN_USERNAME, salt, digest))
            uid = db.execute('SELECT id FROM users WHERE username=?', (ADMIN_USERNAME,)).fetchone()['id']
            db.execute('INSERT INTO administrator(slot,user_id) VALUES(1,?) '
                       'ON CONFLICT(slot) DO UPDATE SET user_id=excluded.user_id', (uid,))
        for session in [session for session, owner in SESSIONS.items() if owner == uid]:
            del SESSIONS[session]


def sign_in(p, register=False):
    username=required(p.get('username'),'Username',60)
    password=p.get('password')
    if not isinstance(password,str) or not 8 <= len(password) <= 1024:
        raise LibraryError('Password must be 8–1024 characters.')
    if register and username.casefold() == ADMIN_USERNAME.casefold():
        raise LibraryError('This username is reserved for the administrator.')
    profile = registration_profile(p) if register else None
    with SESSION_LOCK:
        with connect() as db:
            if register:
                salt=secrets.token_bytes(16)
                try:
                    cur=db.execute('INSERT INTO users(username,salt,password) VALUES(?,?,?)',(username,salt,password_hash(password,salt)))
                    user_id=cur.lastrowid
                except sqlite3.IntegrityError:
                    raise LibraryError('That username already exists.')
                db.execute('INSERT INTO registration_profiles(user_id,age,university,country,study_field) '
                           'VALUES(?,?,?,?,?)', (user_id, *profile))
            else:
                row=db.execute('SELECT id,salt,password FROM users WHERE username=?',(username,)).fetchone()
                if row is None or not hmac.compare_digest(password_hash(password,row['salt']),row['password']):
                    raise LibraryError('Incorrect username or password.')
                user_id=row['id']
                email_account=db.execute('SELECT verified FROM email_accounts WHERE user_id=?',(user_id,)).fetchone()
                if email_account is not None and not email_account['verified']:
                    raise LibraryError('Confirm your email using the link in your inbox before signing in.')
        token=secrets.token_urlsafe(32)
        SESSIONS[token]=user_id
    return token, {'username':username}

def get_user(token):
    with SESSION_LOCK: uid=SESSIONS.get(token)
    if not uid: raise LibraryError('Please sign in first.')
    return uid

def sign_out(token):
    with SESSION_LOCK: SESSIONS.pop(token,None)

def change_password(db, uid, token, p):
    old, new = p.get('current_password'), p.get('new_password')
    if not isinstance(old, str) or not 8 <= len(old) <= 1024:
        raise LibraryError('Enter your current password.')
    if not isinstance(new, str) or not 8 <= len(new) <= 1024:
        raise LibraryError('The new password must be 8–1024 characters.')
    with SESSION_LOCK:
        if SESSIONS.get(token) != uid:
            raise LibraryError('Please sign in first.')
        user = db.execute('SELECT salt,password FROM users WHERE id=?', (uid,)).fetchone()
        if not hmac.compare_digest(password_hash(old, user['salt']), user['password']):
            raise LibraryError('Incorrect current password.')
        salt = secrets.token_bytes(16)
        changed = db.execute('UPDATE users SET salt=?, password=? WHERE id=? AND password=?',
                             (salt, password_hash(new, salt), uid, user['password']))
        if changed.rowcount != 1:
            raise LibraryError('Your password changed. Try again with the current password.')
        db.commit()
        for session in [session for session, owner in SESSIONS.items() if owner == uid and session != token]:
            del SESSIONS[session]
    return {'ok': True}


def text_revision(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def document_highlights(db, doc_id):
    return [dict(row) for row in db.execute(
        'SELECT id,start_offset,end_offset FROM highlights WHERE document_id=? ORDER BY start_offset,id', (doc_id,))]


def save_edited_text(db, doc, content):
    old = doc['text']
    if old == content:
        return 0
    # Treat edits as a replacement between the shared prefix and suffix.
    prefix = 0
    while prefix < min(len(old), len(content)) and old[prefix] == content[prefix]:
        prefix += 1
    old_end, new_end = len(old), len(content)
    while old_end > prefix and new_end > prefix and old[old_end - 1] == content[new_end - 1]:
        old_end -= 1
        new_end -= 1
    removed = db.execute(
        'DELETE FROM highlights WHERE document_id=? AND start_offset<? AND end_offset>?',
        (doc['id'], old_end, prefix)).rowcount
    shift = new_end - old_end
    if shift:
        # Update in the direction of movement to avoid transient unique-key collisions.
        order = 'DESC' if shift > 0 else 'ASC'
        rows = db.execute(f'SELECT id FROM highlights WHERE document_id=? AND start_offset>=? ORDER BY start_offset {order}',
                          (doc['id'], old_end)).fetchall()
        db.executemany('UPDATE highlights SET start_offset=start_offset+?, end_offset=end_offset+? WHERE id=?',
                       [(shift, shift, row['id']) for row in rows])
    db.execute('UPDATE documents SET text=? WHERE id=?', (content, doc['id']))
    return removed


def operation(path,p,token, *, source_metadata=None):
    uid=get_user(token)
    with connect() as db:
        if path=='/api/library/concordances/save':
            name=required(p.get('name'),'Table name',120); data=p.get('data')
            if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('payload'),dict) or not isinstance(data.get('columns'),list) or not isinstance(data.get('annotations'),dict):
                raise LibraryError('Invalid concordance table.')
            encoded=json.dumps(data,ensure_ascii=False,allow_nan=False)
            if len(encoded.encode('utf-8'))>8_000_000: raise LibraryError('Table is too large to save (8 MB limit).')
            table_id=p.get('id')
            if table_id is None:
                cur=db.execute('INSERT INTO concordance_tables(user_id,name,data) VALUES(?,?,?)',(uid,name,encoded))
                table_id=cur.lastrowid
            else:
                cur=db.execute('UPDATE concordance_tables SET name=?,data=? WHERE id=? AND user_id=?',(name,encoded,table_id,uid))
                if cur.rowcount!=1: raise LibraryError('Saved table not found.')
            return {'id':table_id}
        if path=='/api/library/concordances/list':
            return {'tables':[dict(row) for row in db.execute('SELECT id,name,created FROM concordance_tables WHERE user_id=? ORDER BY id DESC',(uid,))]}
        if path=='/api/library/concordances/get':
            row=db.execute('SELECT id,name,data FROM concordance_tables WHERE id=? AND user_id=?',(p.get('id'),uid)).fetchone()
            if row is None: raise LibraryError('Saved table not found.')
            return {'id':row['id'],'name':row['name'],'data':json.loads(row['data'])}
        if path in ('/api/library/parallel-reviews/save','/api/library/parallel-reviews/list'):
            cid=p.get('id')
            corpus=db.execute('SELECT kind FROM corpora WHERE id=? AND user_id=?',(cid,uid)).fetchone()
            if corpus is None or corpus['kind']!='parallel': raise LibraryError('Parallel corpus not found.')
            if path.endswith('/list'):
                return {'reviews':[json.loads(row['review']) for row in db.execute('SELECT review FROM parallel_reviews WHERE corpus_id=?',(cid,))]}
            original=p.get('original'); correction=p.get('correction')
            if not isinstance(original,dict) or not isinstance(correction,dict): raise LibraryError('Invalid review.')
            fields=('file_a','file_b','a','b')
            if any(not isinstance(original.get(key),str) or len(original[key])>20000 for key in fields): raise LibraryError('Invalid original alignment.')
            if type(original.get('occurrence')) is not int or original['occurrence']<1: raise LibraryError('Invalid alignment occurrence.')
            if any(not isinstance(correction.get(key),str) or len(correction[key])>20000 for key in ('a','b','words')): raise LibraryError('Invalid correction.')
            if type(correction.get('verified')) is not bool: raise LibraryError('Choose whether the correction is verified.')
            original={key:original[key] for key in fields}
            original['occurrence']=p['original']['occurrence']
            correction={key:correction[key] for key in ('a','b','words','verified')}
            pair_key=hashlib.sha256(json.dumps(original,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            review={'original':original,'correction':correction}
            db.execute('INSERT INTO parallel_reviews(corpus_id,pair_key,review) VALUES(?,?,?) ON CONFLICT(corpus_id,pair_key) DO UPDATE SET review=excluded.review',(cid,pair_key,json.dumps(review,ensure_ascii=False)))
            return {'ok':True}
        if path=='/api/library/sessions/save':
            name=required(p.get('name'),'Session name',120)
            snapshot=p.get('snapshot')
            if not isinstance(snapshot,dict) or snapshot.get('version') != 1 or not isinstance(snapshot.get('input'),dict) or not isinstance(snapshot.get('analysis'),dict):
                raise LibraryError('Run a corpus analysis before saving a session.')
            encoded=json.dumps(snapshot,ensure_ascii=False,allow_nan=False)
            if len(encoded.encode('utf-8'))>8_000_000: raise LibraryError('Session is too large to save.')
            cur=db.execute('INSERT INTO research_sessions(user_id,name,snapshot) VALUES(?,?,?)',(uid,name,encoded))
            return {'id':cur.lastrowid}
        if path=='/api/library/sessions/list':
            rows=db.execute('SELECT id,name,created FROM research_sessions WHERE user_id=? ORDER BY id DESC',(uid,))
            return {'sessions':[dict(row) for row in rows]}
        if path=='/api/library/sessions/get':
            row=db.execute('SELECT name,snapshot,created FROM research_sessions WHERE id=? AND user_id=?',(p.get('id'),uid)).fetchone()
            if row is None: raise LibraryError('Saved session not found.')
            return {'name':row['name'],'created':row['created'],'snapshot':json.loads(row['snapshot'])}
        if path=='/api/library/comparisons/save':
            name=required(p.get('name'),'Comparison name',120)
            result=p.get('result')
            if not isinstance(result,dict) or not isinstance(result.get('corpora'),list) or len(result['corpora'])!=2:
                raise LibraryError('Run a corpus comparison before saving.')
            encoded=json.dumps(result,ensure_ascii=False,allow_nan=False)
            if len(encoded)>200_000:
                raise LibraryError('Comparison result is too large to save.')
            cur=db.execute('INSERT INTO saved_comparisons(user_id,name,result) VALUES(?,?,?)',(uid,name,encoded))
            return {'id':cur.lastrowid}
        if path=='/api/library/comparisons/list':
            rows=db.execute('SELECT id,name,created FROM saved_comparisons WHERE user_id=? ORDER BY id DESC',(uid,))
            return {'comparisons':[dict(row) for row in rows]}
        if path=='/api/library/comparisons/get':
            row=db.execute('SELECT name,result,created FROM saved_comparisons WHERE id=? AND user_id=?',(p.get('id'),uid)).fetchone()
            if row is None:
                raise LibraryError('Saved comparison not found.')
            return {'name':row['name'],'created':row['created'],'result':json.loads(row['result'])}
        if path=='/api/library/admin/registrations':
            if not is_administrator(db, uid):
                raise AccessDenied('Administrator access required.')
            rows = db.execute('SELECT u.username, p.age, p.university, p.country, p.study_field '
                              'FROM users u JOIN registration_profiles p ON p.user_id=u.id '
                              'ORDER BY u.username COLLATE NOCASE')
            return {'registrations': [dict(row) for row in rows]}
        if path=='/api/library/change-password':
            return change_password(db, uid, token, p)
        if path=='/api/library/preferences':
            hide_username = p.get('hide_username')
            if type(hide_username) is not bool:
                raise LibraryError('Choose whether to display the username.')
            db.execute('INSERT INTO preferences(user_id,hide_username) VALUES(?,?) '
                       'ON CONFLICT(user_id) DO UPDATE SET hide_username=excluded.hide_username',
                       (uid, hide_username))
            return {'hide_username': hide_username}
        if path=='/api/library/list':
            user=db.execute('SELECT username FROM users WHERE id=?',(uid,)).fetchone()
            folders=[dict(x) for x in db.execute('SELECT id,name FROM folders WHERE user_id=? ORDER BY name',(uid,))]
            corpora=[dict(x) for x in db.execute('SELECT id,name,kind,folder_id,created FROM corpora WHERE user_id=? ORDER BY id DESC',(uid,))]
            preference = db.execute('SELECT hide_username FROM preferences WHERE user_id=?', (uid,)).fetchone()
            return {'username':user['username'], 'hide_username':bool(preference and preference['hide_username']),
                    'is_admin': is_administrator(db, uid), 'folders':folders,'corpora':corpora, 'whole_corpora': __import__('whole_corpus').groups(db,uid)}
        if path=='/api/library/folder':
            name=required(p.get('name'),'Folder name')
            try: db.execute('INSERT INTO folders(user_id,name) VALUES(?,?)',(uid,name))
            except sqlite3.IntegrityError: raise LibraryError('A folder with that name already exists.')
            return {'ok':True}
        if path=='/api/library/create':
            name=required(p.get('name'),'Corpus name'); kind=p.get('kind','single'); folder=p.get('folder_id')
            if kind not in ('single','parallel'): raise LibraryError('Invalid corpus type.')
            if folder is not None and not db.execute('SELECT 1 FROM folders WHERE id=? AND user_id=?',(folder,uid)).fetchone(): raise LibraryError('Folder not found.')
            docs=p.get('documents')
            if not isinstance(docs,list) or not docs or len(docs)>1000: raise LibraryError('Add between 1 and 1,000 text files.')
            prepared=[]
            for d in docs:
                if not isinstance(d,dict): raise LibraryError('Invalid document.')
                filename=required(d.get('name'),'File name',255); language=required(d.get('language'),'Language',30); content=d.get('text')
                if not isinstance(content,str) or not content.strip() or len(content)>2_000_000: raise LibraryError('Each file must contain 1–2 million characters.')
                prepared.append((filename,language,content))
            if kind == 'parallel':
                counts = Counter(language_key(language) for _, language, _ in prepared)
                if len(counts) != 2 or len(set(counts.values())) != 1:
                    raise LibraryError('Choose two different languages and add the same number of files for each.')
                labels = {language_key(language): language for _, language, _ in reversed(prepared)}
                prepared = [(filename, labels[language_key(language)], content) for filename, language, content in prepared]
            cur=db.execute('INSERT INTO corpora(user_id,folder_id,name,kind) VALUES(?,?,?,?)',(uid,folder,name,kind)); cid=cur.lastrowid
            db.executemany('INSERT INTO documents(corpus_id,name,language,text) VALUES(?,?,?,?)',[(cid,*x) for x in prepared])
            if source_metadata is not None:
                db.execute('INSERT INTO corpus_sources(corpus_id,metadata) VALUES(?,?)', (cid,json.dumps(source_metadata,ensure_ascii=False)))
            return {'id':cid}
        if path in ('/api/library/save-document','/api/library/add-documents',
                    '/api/library/highlight','/api/library/remove-highlight','/api/library/update-corpus'):
            db.execute('BEGIN IMMEDIATE')
            cid=p.get('id')
            corpus=db.execute('SELECT id,kind FROM corpora WHERE id=? AND user_id=?',(cid,uid)).fetchone()
            if corpus is None: raise LibraryError('Corpus not found.')
            if path == '/api/library/update-corpus':
                name = required(p.get('name'), 'Corpus name')
                folder = p.get('folder_id')
                if folder is not None and not db.execute(
                    'SELECT 1 FROM folders WHERE id=? AND user_id=?', (folder, uid)).fetchone():
                    raise LibraryError('Folder not found.')
                db.execute('UPDATE corpora SET name=?, folder_id=? WHERE id=?', (name, folder, cid))
                return {'ok': True}
            if path != '/api/library/add-documents':
                doc = db.execute('SELECT id,text FROM documents WHERE id=? AND corpus_id=?',
                                 (p.get('document_id'), cid)).fetchone()
                if doc is None:
                    raise LibraryError('Document not found.')
                if 'base_revision' in p and p['base_revision'] != text_revision(doc['text']):
                    raise LibraryError('This document changed in another tab. Reopen it before making changes.')
                if path == '/api/library/save-document':
                    content = p.get('text')
                    if not isinstance(content, str) or not content.strip() or len(content)>2_000_000:
                        raise LibraryError('Each file must contain 1–2 million characters.')
                    removed = save_edited_text(db, doc, content)
                    return {'ok': True, 'removed_highlights': removed, 'revision': text_revision(content), 'highlights': document_highlights(db, doc['id'])}
                if path == '/api/library/highlight':
                    start, end = p.get('start_offset'), p.get('end_offset')
                    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(doc['text']):
                        raise LibraryError('Select a passage in the saved document.')
                    count = db.execute('SELECT COUNT(*) FROM highlights WHERE document_id=?', (doc['id'],)).fetchone()[0]
                    if count >= 2000:
                        raise LibraryError('A document can contain up to 2,000 highlights.')
                    db.execute('INSERT OR IGNORE INTO highlights(document_id,start_offset,end_offset) VALUES(?,?,?)',
                               (doc['id'], start, end))
                else:
                    db.execute('DELETE FROM highlights WHERE id=? AND document_id=?',
                               (p.get('highlight_id'), doc['id']))
                return {'highlights': document_highlights(db, doc['id'])}
            else:
                docs=p.get('documents')
                if not isinstance(docs,list) or not docs: raise LibraryError('Choose text files to add.')
                existing=db.execute('SELECT COUNT(*) FROM documents WHERE corpus_id=?',(cid,)).fetchone()[0]
                if existing+len(docs)>1000: raise LibraryError('A corpus can contain at most 1,000 files.')
                if corpus['kind'] == 'parallel':
                    labels = {language_key(row['language']): row['language'] for row in db.execute(
                        'SELECT DISTINCT language FROM documents WHERE corpus_id=?', (cid,))}
                for d in docs:
                    if not isinstance(d,dict): raise LibraryError('Invalid document.')
                    name=required(d.get('name'),'File name',255); language=required(d.get('language'),'Language',30); text=d.get('text')
                    if corpus['kind'] == 'parallel':
                        if language_key(language) not in labels:
                            raise LibraryError('Choose one of the two languages already in this parallel corpus.')
                        language = labels[language_key(language)]
                    if not isinstance(text,str) or not text.strip() or len(text)>2_000_000: raise LibraryError('Each file must contain 1–2 million characters.')
                    db.execute('INSERT INTO documents(corpus_id,name,language,text) VALUES(?,?,?,?)',(cid,name,language,text))
            return {'ok':True}
        if path=='/api/library/get':
            corpus=db.execute('SELECT id,name,kind,folder_id FROM corpora WHERE id=? AND user_id=?',(p.get('id'),uid)).fetchone()
            if corpus is None: raise LibraryError('Corpus not found.')
            docs = [dict(x) for x in db.execute(
                'SELECT id,name,language,text FROM documents WHERE corpus_id=? ORDER BY id', (corpus['id'],))]
            for doc in docs:
                doc['highlights'] = document_highlights(db, doc['id'])
                doc['revision'] = text_revision(doc['text'])
            source = db.execute('SELECT metadata FROM corpus_sources WHERE corpus_id=?', (corpus['id'],)).fetchone()
            return {'corpus': dict(corpus), 'documents': docs, 'source': json.loads(source['metadata']) if source else None}
    raise LibraryError('Unknown library operation.')
