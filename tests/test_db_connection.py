import sqlite3
import tempfile
import unittest
from pathlib import Path
import library

class ConnectionLifecycleTests(unittest.TestCase):
    def test_commit_rollback_and_close(self):
        previous=library.DB
        with tempfile.TemporaryDirectory() as folder:
            library.DB=Path(folder)/'library.sqlite3'
            try:
                with library.connect() as db:
                    db.execute("INSERT INTO users(username,salt,password) VALUES('a',X'00',X'00')")
                with self.assertRaises(sqlite3.ProgrammingError): db.execute('SELECT 1')
                with self.assertRaises(RuntimeError):
                    with library.connect() as failed:
                        failed.execute("INSERT INTO users(username,salt,password) VALUES('b',X'00',X'00')")
                        raise RuntimeError('abort')
                with self.assertRaises(sqlite3.ProgrammingError): failed.execute('SELECT 1')
                with library.connect() as checked:
                    self.assertEqual([r['username'] for r in checked.execute('SELECT username FROM users')],['a'])
            finally:
                library.DB=previous
