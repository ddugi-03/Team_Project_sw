from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
from backup_boards import backup
from app.repositories.boards import BoardRepository


class BackupTests(unittest.TestCase):
    def test_backup_includes_committed_wal_and_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory)/'source.sqlite3', Path(directory)/'backup.sqlite3'
            document = json.loads((Path(__file__).resolve().parents[2]/'docs/examples/board-v1.json').read_text(encoding='utf-8'))
            saved = BoardRepository(source).save(document)
            with closing(sqlite3.connect(source, isolation_level=None)) as writer:
                writer.execute('UPDATE boards SET topic=? WHERE id=?', ('WAL에 저장된 주제', saved['id']))
                backup(source, target)
            self.assertEqual(BoardRepository(target).load(saved['id'])['document'].topic, 'WAL에 저장된 주제')
            with self.assertRaises(FileExistsError):
                backup(source, target)

    def test_same_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'same.sqlite3'
            with self.assertRaises(ValueError):
                backup(path, path)

    def test_missing_source_is_not_created(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'missing.sqlite3'
            target = Path(directory)/'out.sqlite3'
            with self.assertRaises(sqlite3.OperationalError):
                backup(path, target)
            self.assertFalse(path.exists())
            self.assertFalse(target.exists())
