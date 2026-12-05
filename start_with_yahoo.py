"""Start the local app with a Yahoo app password entered privately at the terminal."""
import getpass
import os
import re
import sys
from pathlib import Path


def main():
    address = input('Yahoo email address: ').strip()
    if not re.fullmatch(r'[^\s@<>]+@yahoo\.[^\s@<>]+', address, re.IGNORECASE):
        sys.exit('Enter your complete Yahoo email address.')
    password = getpass.getpass('Yahoo app password (input is hidden): ').strip()
    if not password:
        sys.exit('An app password is required.')
    env = os.environ.copy()
    env.update(LANGLAB_SMTP_HOST='smtp.mail.yahoo.com', LANGLAB_SMTP_PORT='465',
               LANGLAB_SMTP_FROM=address, LANGLAB_SMTP_USER=address,
               LANGLAB_SMTP_PASSWORD=password, PYTHONHASHSEED='0')
    root = Path(__file__).resolve().parent
    os.chdir(root)
    os.execve(sys.executable, [sys.executable, str(root / 'app.py'), '--port', '8765'], env)


if __name__ == '__main__':
    main()
