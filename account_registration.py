"""Local account registration with SMTP email verification."""
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.parse import urlsplit

import library


def register(data, base_url):
    username = library.required(data.get('username'), 'Username', 60)
    password = data.get('password')
    if not isinstance(password, str) or not 8 <= len(password) <= 1024:
        raise library.LibraryError('Password must be 8–1024 characters.')
    if username.casefold() == library.ADMIN_USERNAME.casefold():
        raise library.LibraryError('This username is reserved for the administrator.')
    profile = library.registration_profile(data)
    first = library.required(data.get('first_name'), 'First name', 100)
    last = library.required(data.get('last_name'), 'Last name', 100)
    email = library.required(data.get('email'), 'Email', 254).casefold()
    phone = library.required(data.get('phone'), 'Phone number', 40)
    if not re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+', email):
        raise library.LibraryError('Enter a valid email address.')
    host = os.environ.get('LANGLAB_SMTP_HOST', '').strip()
    sender = os.environ.get('LANGLAB_SMTP_FROM', '').strip()
    user = os.environ.get('LANGLAB_SMTP_USER', '').strip()
    password_smtp = os.environ.get('LANGLAB_SMTP_PASSWORD', '')
    if not all((host, sender, user, password_smtp)):
        raise library.LibraryError('Email registration is not configured yet. Configure SMTP before registering.')
    try:
        port = int(os.environ.get('LANGLAB_SMTP_PORT', '587'))
    except ValueError as error:
        raise library.LibraryError('SMTP port is invalid.') from error
    parsed = urlsplit(base_url)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost'):
        raise library.LibraryError('Open LangLab on this computer to register.')
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    message = EmailMessage()
    message['Subject'] = 'Confirm your LangLab email address'
    message['From'] = sender
    message['To'] = email
    message.set_content(f'Hello {first},\n\nConfirm your LangLab account by opening this link on the computer running LangLab:\n\n{base_url}/#verify={token}\n\nThis link expires in 24 hours.\n')
    salt = secrets.token_bytes(16)
    with library.SESSION_LOCK, library.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        # Expired requests can be registered again without changing existing accounts.
        expired = [row['user_id'] for row in db.execute('SELECT user_id FROM email_accounts WHERE verified=0 AND expires_at<?', (int(time.time()),))]
        for uid in expired:
            db.execute('DELETE FROM registration_profiles WHERE user_id=?', (uid,))
            db.execute('DELETE FROM users WHERE id=?', (uid,))
        try:
            cur = db.execute('INSERT INTO users(username,salt,password) VALUES(?,?,?)', (username, salt, library.password_hash(password, salt)))
            uid = cur.lastrowid
            db.execute('INSERT INTO registration_profiles(user_id,age,university,country,study_field) VALUES(?,?,?,?,?)', (uid, *profile))
            db.execute('INSERT INTO email_accounts(user_id,first_name,last_name,email,phone,token_hash,expires_at,verified) VALUES(?,?,?,?,?,?,?,0)',
                       (uid, first, last, email, phone, digest, int(time.time()) + 86400))
        except Exception as error:
            import sqlite3
            if isinstance(error, sqlite3.IntegrityError):
                raise library.LibraryError('That username or email is already registered.') from error
            raise
        try:
            context = ssl.create_default_context()
            if port == 465:
                connection = smtplib.SMTP_SSL(host, port, timeout=30, context=context)
            else:
                connection = smtplib.SMTP(host, port, timeout=30)
            with connection as smtp:
                if port != 465:
                    smtp.starttls(context=context)
                smtp.login(user, password_smtp)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise library.LibraryError('Could not send the confirmation email. Check the SMTP settings and try again.') from error
    return {'verification_required': True}


def verify(token):
    if not isinstance(token, str) or not 20 <= len(token) <= 200:
        raise library.LibraryError('Invalid confirmation link.')
    digest = hashlib.sha256(token.encode()).hexdigest()
    with library.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT user_id, token_hash, expires_at FROM email_accounts WHERE token_hash=? AND verified=0', (digest,)).fetchone()
        if row is None or not hmac.compare_digest(row['token_hash'], digest) or row['expires_at'] < int(time.time()):
            raise library.LibraryError('This confirmation link is invalid or expired. Register again if it expired.')
        db.execute('UPDATE email_accounts SET verified=1,token_hash=NULL WHERE user_id=?', (row['user_id'],))
    return {'verified': True}
