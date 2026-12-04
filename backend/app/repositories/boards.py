"""Transactional SQLite board storage. Every operation owns and closes its connection."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from app.schemas.board import BoardDocument


class BoardNotFound(Exception):
    pass


class BoardConflict(Exception):
    pass


SCHEMA = [
    '''CREATE TABLE boards (
        id TEXT PRIMARY KEY, topic TEXT NOT NULL, format TEXT NOT NULL,
        schema_version INTEGER NOT NULL, revision INTEGER NOT NULL CHECK(revision > 0),
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''',
    '''CREATE TABLE ideas (
        board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
        id TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL,
        tags_json TEXT NOT NULL, review_json TEXT, sort_order INTEGER NOT NULL,
        PRIMARY KEY(board_id, id))''',
    '''CREATE TABLE edges (
        board_id TEXT NOT NULL, child_id TEXT NOT NULL, parent_id TEXT NOT NULL,
        sort_order INTEGER NOT NULL, PRIMARY KEY(board_id, child_id, parent_id),
        FOREIGN KEY(board_id, child_id) REFERENCES ideas(board_id, id) ON DELETE CASCADE,
        FOREIGN KEY(board_id, parent_id) REFERENCES ideas(board_id, id) ON DELETE CASCADE)''',
    '''CREATE TABLE positions (
        board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
        node_id TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
        PRIMARY KEY(board_id, node_id))''',
    'CREATE INDEX boards_recent ON boards(updated_at DESC, id)',
]


class BoardRepository:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connection(self, write=False):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA foreign_keys=ON')
            version = connection.execute('PRAGMA user_version').fetchone()[0]
            if version == 0:
                # Switching journal mode can return BUSY immediately during concurrent first use.
                deadline = time.monotonic() + 5
                while True:
                    try:
                        connection.execute('PRAGMA journal_mode=WAL')
                        break
                    except sqlite3.OperationalError as exc:
                        code = getattr(exc, 'sqlite_errorcode', 0) & 0xff
                        if code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or time.monotonic() >= deadline:
                            raise
                        time.sleep(0.02)
                connection.execute('BEGIN IMMEDIATE')
                if connection.execute('PRAGMA user_version').fetchone()[0] == 0:
                    for statement in SCHEMA:
                        connection.execute(statement)
                    connection.execute('PRAGMA user_version=1')
                connection.commit()
            if connection.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise sqlite3.DatabaseError('Unsupported database version')
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def metadata(row, idea_count):
        return dict(id=row['id'], topic=row['topic'], revision=row['revision'],
                    created_at=row['created_at'], updated_at=row['updated_at'], idea_count=idea_count)

    @staticmethod
    def replace_contents(connection, key, document):
        # Document validation runs before the transaction. Insert all nodes before edges.
        connection.execute('DELETE FROM ideas WHERE board_id=?', (key,))
        connection.execute('DELETE FROM positions WHERE board_id=?', (key,))
        connection.executemany('INSERT INTO ideas VALUES (?, ?, ?, ?, ?, ?, ?)', [
            (key, idea.id, idea.title, idea.description, json.dumps(idea.tags, ensure_ascii=False),
             idea.combination_review.model_dump_json() if idea.combination_review is not None else None, index)
            for index, idea in enumerate(document.ideas)])
        connection.executemany('INSERT INTO edges VALUES (?, ?, ?, ?)', [
            (key, idea.id, parent, index) for idea in document.ideas for index, parent in enumerate(idea.parent_ids)])
        connection.executemany('INSERT INTO positions VALUES (?, ?, ?, ?)', [
            (key, node, position.x, position.y) for node, position in document.positions.items()])

    def save(self, document, key=None, expected_revision=None, client_id=None):
        document = BoardDocument.model_validate(document)
        now = datetime.now(timezone.utc).isoformat()
        with self.connection(write=True) as connection:
            if key is None:
                key = client_id or str(uuid4())
                if client_id:
                    previous = connection.execute('SELECT * FROM boards WHERE id=?', (key,)).fetchone()
                    if previous is not None:
                        if self.read_document(connection, previous).model_dump() != document.model_dump():
                            raise BoardConflict()
                        return self.metadata(previous, len(document.ideas))
                connection.execute('INSERT INTO boards VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (key, document.topic, document.format, document.schema_version, 1, now, now))
            else:
                previous = connection.execute('SELECT * FROM boards WHERE id=?', (key,)).fetchone()
                if previous is None:
                    raise BoardNotFound()
                if previous['revision'] != expected_revision:
                    raise BoardConflict()
                connection.execute('UPDATE boards SET topic=?, format=?, schema_version=?, revision=revision+1, updated_at=? WHERE id=?',
                    (document.topic, document.format, document.schema_version, now, key))
            self.replace_contents(connection, key, document)
            row = connection.execute('SELECT * FROM boards WHERE id=?', (key,)).fetchone()
            return self.metadata(row, len(document.ideas))

    def list(self, limit, offset):
        with self.connection() as connection:
            total = connection.execute('SELECT COUNT(*) FROM boards').fetchone()[0]
            rows = connection.execute('''SELECT b.*, (SELECT COUNT(*) FROM ideas i WHERE i.board_id=b.id) AS idea_count
                FROM boards b ORDER BY b.updated_at DESC, b.id LIMIT ? OFFSET ?''', (limit, offset)).fetchall()
            return dict(items=[self.metadata(row, row['idea_count']) for row in rows], total=total, limit=limit, offset=offset)

    def load(self, key):
        with self.connection() as connection:
            row = connection.execute('SELECT * FROM boards WHERE id=?', (key,)).fetchone()
            if row is None:
                raise BoardNotFound()
            document = self.read_document(connection, row)
            return dict(**self.metadata(row, len(document.ideas)), document=document)

    @staticmethod
    def read_document(connection, row):
        parents = {}
        for edge in connection.execute('SELECT * FROM edges WHERE board_id=? ORDER BY child_id, sort_order', (row['id'],)):
            parents.setdefault(edge['child_id'], []).append(edge['parent_id'])
        ideas = [dict(id=idea['id'], title=idea['title'], description=idea['description'],
                     tags=json.loads(idea['tags_json']), parent_ids=parents.get(idea['id'], []),
                     **({'combination_review': json.loads(idea['review_json'])} if idea['review_json'] else {}))
                 for idea in connection.execute('SELECT * FROM ideas WHERE board_id=? ORDER BY sort_order', (row['id'],))]
        positions = {position['node_id']: dict(x=position['x'], y=position['y'])
                     for position in connection.execute('SELECT * FROM positions WHERE board_id=?', (row['id'],))}
        document = BoardDocument.model_validate(dict(format=row['format'], schema_version=row['schema_version'],
                                                     topic=row['topic'], ideas=ideas, positions=positions))
        return document

    def delete(self, key, expected_revision):
        with self.connection(write=True) as connection:
            row = connection.execute('SELECT revision FROM boards WHERE id=?', (key,)).fetchone()
            if row is None:
                raise BoardNotFound()
            if row['revision'] != expected_revision:
                raise BoardConflict()
            connection.execute('DELETE FROM boards WHERE id=?', (key,))


def get_board_repository():
    default = Path(__file__).resolve().parents[2] / '.runtime' / 'idea-note.sqlite3'
    return BoardRepository(os.getenv('BOARD_DB_PATH') or default)
