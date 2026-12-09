"""Local resource management; no credential values or database contents in HTTP responses."""
import argparse
import importlib.metadata
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from contextlib import closing

GLOVE = ('glove-wiki-gigaword-50', 'glove-wiki-gigaword-100')
SMTP_KEYS = ('LANGLAB_SMTP_HOST', 'LANGLAB_SMTP_PORT', 'LANGLAB_SMTP_FROM',
             'LANGLAB_SMTP_USER', 'LANGLAB_SMTP_PASSWORD')


def version(package):
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


def copy_database(source, destination):
    """Consistent SQLite snapshot, private mode, never overwrite a file."""
    source, destination = Path(source).resolve(), Path(destination).absolute()
    if not source.is_file():
        raise ValueError('Source database does not exist.')
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # O_EXCL also rejects symlinks. Do not write to arbitrary paths via HTTP.
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=30)) as src:
            tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'users', 'corpora', 'documents'} <= tables:
                raise ValueError('Not a LangLab library database.')
            with closing(sqlite3.connect(destination, timeout=30)) as dst:
                src.backup(dst)
                if dst.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise ValueError('Database integrity check failed.')
        return destination
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def backup_database(source):
    source = Path(source).resolve()
    directory = source.parent / 'backups'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Refuse a pre-existing broadly accessible directory or a redirected one.
    if directory.is_symlink() or (os.name == 'posix' and directory.stat().st_mode & 0o077):
        raise ValueError('Backup directory must be private (mode 0700) and not a symlink.')
    import uuid
    from datetime import datetime, timezone
    name = 'library-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:12] + '.sqlite3'
    return copy_database(source, directory / name)


def authorised(library, token):
    try:
        uid = library.get_user(token)
    except library.LibraryError:
        raise library.AccessDenied('Sign in to manage resources.') from None
    with library.connect() as db:
        return library.is_administrator(db, uid)


def status(library, parallel, ud, pretrained, admin):
    packages = {name: version(name) for name in ('gensim', 'stanza', 'sentence-transformers', 'simalign')}
    db = Path(library.DB)
    result = {'packages': packages, 'espeak': bool(shutil.which('espeak-ng')),
              'glove_loaded': [name for name in GLOVE if name in pretrained],
              'encoder': {'id': parallel.MODEL_ID, 'revision': parallel.MODEL_REVISION,
                          'loaded': parallel.ENCODER is not None},
              'stanza_loaded': sorted(list(ud.PIPELINES)),
              'simalign_loaded': parallel.WORD_ALIGNER is not None,
              'administrator': admin, 'library_exists': db.is_file(),
              'free_bytes_home': shutil.disk_usage(Path.home()).free}
    if admin:
        result['smtp_configured_fields'] = {key: bool(os.environ.get(key, '').strip()) for key in SMTP_KEYS}
    return result


def operation(path, payload, token, *, library, parallel, ud, pretrained, train_lock):
    admin = authorised(library, token)
    if path == '/api/library/resource-status':
        return status(library, parallel, ud, pretrained, admin)
    if path == '/api/library/resource-backup':
        if not admin:
            raise library.AccessDenied('Only the local administrator can back up all accounts.')
        try:
            backup = backup_database(library.DB)
        except (OSError, sqlite3.Error, ValueError):
            raise library.LibraryError('Backup failed. Check database integrity, free space and private backup-directory permissions.') from None
        return {'backup': backup.name, 'location': 'backups beside the active database'}
    if path != '/api/library/resource-load':
        raise library.LibraryError('Unknown resource operation.')
    if not admin:
        raise library.AccessDenied('Only the local administrator can preload shared models. Ordinary analysis still uses the existing model loaders.')
    if payload.get('accepted') is not True:
        raise library.LibraryError('Review the model terms and confirm the download first.')
    kind = payload.get('kind')
    name = payload.get('name')
    if kind == 'glove' and name in GLOVE:
        if not train_lock.acquire(blocking=False):
            raise library.LibraryError('A word model is already loading or training.')
        try:
            if name not in pretrained:
                import gensim.downloader
                pretrained[name] = gensim.downloader.load(name)
        except Exception:
            raise library.LibraryError('GloVe load failed. Check model availability, network and local disk space.') from None
        finally:
            train_lock.release()
    elif kind == 'encoder' and name == 'active':
        if not parallel.LOCK.acquire(blocking=False):
            raise library.LibraryError('Parallel/contextual analysis is busy.')
        try:
            parallel.get_models()
        except Exception:
            raise library.LibraryError('Sentence encoder load failed. Check model dependencies, network and local disk space.') from None
        finally:
            parallel.LOCK.release()
    elif kind == 'stanza' and isinstance(name, str) and 1 <= len(name) <= 8:
        if not ud.LOCK.acquire(blocking=False):
            raise library.LibraryError('Stanza is busy.')
        try:
            code, _ = ud.language_code(name)
            if code not in {row['code'] for row in ud.languages()['languages']}:
                raise ValueError('Unsupported UD language')
            ud.pipeline_for(code)
        except Exception:
            raise library.LibraryError('Stanza load failed. Choose a supported language and check dependencies, network and disk space.') from None
        finally:
            ud.LOCK.release()
    elif kind == 'simalign' and name == 'bert':
        if not parallel.LOCK.acquire(blocking=False):
            raise library.LibraryError('Parallel analysis is busy.')
        try:
            if parallel.WORD_ALIGNER is None:
                from simalign import SentenceAligner
                parallel.WORD_ALIGNER = SentenceAligner(model='bert', token_type='bpe', matching_methods='i', device='cpu')
        except Exception:
            raise library.LibraryError('SimAlign load failed. Install the optional dependency and check network and disk space.') from None
        finally:
            parallel.LOCK.release()
    else:
        raise library.LibraryError('Choose a supported model.')
    return status(library, parallel, ud, pretrained, admin)


def main():
    parser = argparse.ArgumentParser(description='Local, non-destructive LangLab database restoration')
    parser.add_argument('backup', type=Path)
    parser.add_argument('new_database', type=Path)
    args = parser.parse_args()
    try:
        result = copy_database(args.backup, args.new_database)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f'Restore failed: {error}\n')
    print('Restored to new database:', result)
    print('Original database unchanged. Start LangLab with LANGLAB_DB_PATH set to the new file.')


if __name__ == '__main__':
    main()
