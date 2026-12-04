from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import create_app
from app.repositories.boards import BoardRepository, BoardConflict, get_board_repository
from app.schemas.board import BoardDocument


class SavedBoardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'data/boards.sqlite3'
        self.repository = BoardRepository(self.path)
        self.app = create_app()
        self.app.dependency_overrides[get_board_repository] = lambda: self.repository
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.board = json.loads((Path(__file__).resolve().parents[2]/'docs/examples/board-v1.json').read_text(encoding='utf-8'))

    def create(self):
        result = self.client.post('/api/v1/boards', json=self.board)
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def test_create_list_load_preserve_ids_edges_positions_and_optional_review(self):
        self.board['ideas'].reverse()
        saved = self.create()
        self.assertEqual(saved['revision'], 1)
        result = self.client.get('/api/v1/boards/'+saved['id']).json()
        self.assertEqual(result['document'], self.board)
        listing = self.client.get('/api/v1/boards?limit=1').json()
        self.assertEqual(listing['total'], 1)
        self.assertEqual(listing['items'][0], saved)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM ideas').fetchone()[0], len(self.board['ideas']))
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM edges').fetchone()[0], sum(len(i['parent_ids']) for i in self.board['ideas']))

    def test_file_survives_new_repository_and_application(self):
        saved = self.create()
        repository = BoardRepository(self.path)
        app = create_app()
        app.dependency_overrides[get_board_repository] = lambda: repository
        with TestClient(app) as restarted:
            response = restarted.get('/api/v1/boards/'+saved['id'])
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['document'], self.board)

    def test_update_and_stale_update_delete_conflicts_preserve_saved_data(self):
        saved = self.create()
        self.board['topic'] = '수정한 주제'
        path = '/api/v1/boards/'+saved['id']
        updated = self.client.put(path, json=dict(document=self.board, expected_revision=1))
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()['revision'], 2)
        self.assertEqual(updated.json()['created_at'], saved['created_at'])
        self.assertEqual(self.client.put(path, json=dict(document={**self.board,'topic':'오래된 창'}, expected_revision=1)).status_code, 409)
        self.assertEqual(self.client.delete(path+'?expected_revision=1').status_code, 409)
        self.assertEqual(self.client.get(path).json()['document']['topic'], '수정한 주제')

    def test_delete_cascades_all_rows_and_keeps_other_boards(self):
        first, second = self.create(), self.create()
        path = '/api/v1/boards/'+first['id']
        self.assertEqual(self.client.delete(path+'?expected_revision=1').status_code, 204)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get('/api/v1/boards/'+second['id']).status_code, 200)
        with closing(sqlite3.connect(self.path)) as connection:
            for table in ['ideas','edges','positions']:
                self.assertEqual(connection.execute(f'SELECT COUNT(*) FROM {table} WHERE board_id=?', (first['id'],)).fetchone()[0], 0)

    def test_validation_and_unknown_ids_do_not_write(self):
        saved = self.create()
        invalid = {**self.board, 'ideas': self.board['ideas']*2}
        path = '/api/v1/boards/'+saved['id']
        self.assertEqual(self.client.post('/api/v1/boards', json=invalid).status_code, 422)
        self.assertEqual(self.client.put(path, json=dict(document=invalid,expected_revision=1)).status_code, 422)
        self.assertEqual(self.client.put(path,json=dict(document=self.board,expected_revision=True)).status_code, 422)
        self.assertEqual(self.client.get('/api/v1/boards/not-a-uuid').status_code, 422)
        self.assertEqual(self.client.delete(path).status_code, 422)
        self.assertEqual(self.client.get('/api/v1/boards?limit=101').status_code, 422)
        self.assertEqual(self.client.get(path).json()['revision'], 1)
        self.assertEqual(self.client.get('/api/v1/boards').json()['total'], 1)

    def test_mid_transaction_failure_rolls_back_nodes_edges_and_revision(self):
        saved = self.create()
        def fail(connection, key, document):
            connection.execute('DELETE FROM ideas WHERE board_id=?', (key,))
            raise sqlite3.OperationalError('simulated write failure')
        with patch.object(self.repository,'replace_contents',side_effect=fail):
            result = self.client.put('/api/v1/boards/'+saved['id'], json=dict(document={**self.board,'topic':'failed'},expected_revision=1))
        self.assertEqual(result.status_code, 503)
        result = self.client.get('/api/v1/boards/'+saved['id']).json()
        self.assertEqual(result['document'], self.board)
        self.assertEqual(result['revision'], 1)

    def test_concurrent_updates_have_only_one_winner(self):
        saved = self.create()
        gate = threading.Barrier(2)
        def save(topic):
            gate.wait(timeout=5)
            try:
                return self.repository.save(BoardDocument.model_validate({**self.board,'topic':topic}),saved['id'],1)['revision']
            except BoardConflict:
                return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(save,topic) for topic in ['창 A','창 B']]
            results = [future.result(timeout=10) for future in futures]
        self.assertEqual(results.count(2), 1)
        self.assertEqual(results.count('conflict'), 1)

    def test_sql_text_is_data_and_pagination_is_bounded(self):
        self.board['topic'] = "'; DROP TABLE boards; --"
        self.create(); self.create()
        result = self.client.get('/api/v1/boards?limit=1&offset=1').json()
        self.assertEqual(result['total'], 2)
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(result['items'][0]['topic'], self.board['topic'])

    def test_unsupported_database_version_returns_safe_error(self):
        self.create()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute('PRAGMA user_version=2')
        response = self.client.get('/api/v1/boards')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(str(self.path), response.text)

    def test_db_methods_are_allowed_for_configured_frontend(self):
        for method in ['GET','PUT','DELETE']:
            result = self.client.options('/api/v1/boards', headers={'Origin':'http://localhost:5173','Access-Control-Request-Method':method})
            self.assertEqual(result.status_code, 200)

    def test_parallel_first_use_initializes_without_losing_either_board(self):
        gate = threading.Barrier(2)
        def create():
            gate.wait(timeout=5)
            return BoardRepository(self.path).save(self.board)['id']
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(create) for _ in range(2)]
            keys = [future.result(timeout=10) for future in futures]
        self.assertEqual(len(set(keys)), 2)
        self.assertEqual(self.repository.list(10,0)['total'], 2)

    def test_repeated_client_creation_is_idempotent_and_never_overwrites(self):
        key = '95e2233c-b7d2-4b4a-975a-31db85f986f3'
        headers = {'X-Client-Board-ID': key}
        first = self.client.post('/api/v1/boards', json=self.board, headers=headers)
        repeated = self.client.post('/api/v1/boards', json=self.board, headers=headers)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json(), repeated.json())
        self.assertEqual(first.json()['id'], key)
        self.assertEqual(self.client.get('/api/v1/boards').json()['total'], 1)
        collision = self.client.post('/api/v1/boards', json={**self.board,'topic':'다른 내용'}, headers=headers)
        self.assertEqual(collision.status_code, 409)
        self.assertEqual(self.client.get('/api/v1/boards/'+key).json()['document'], self.board)
        self.assertEqual(self.client.post('/api/v1/boards', json=self.board, headers={'X-Client-Board-ID':'invalid'}).status_code, 422)
