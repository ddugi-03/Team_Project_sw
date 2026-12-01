"""CI-only seed/verify of a disposable Docker volume across container replacement."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from container_smoke import check


def request(base, path, method='GET', body=None, expected=200):
    data = None if body is None else json.dumps(body).encode()
    call = Request(base.rstrip('/') + '/api/v1/boards' + path, data=data, method=method,
                   headers={'Content-Type': 'application/json'})
    try:
        with urlopen(call, timeout=10) as response:
            assert response.status == expected
            return json.load(response) if response.status != 204 else None
    except HTTPError as error:
        if error.code != expected:
            raise
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['seed','verify'])
    parser.add_argument('--url', default='http://127.0.0.1:8080')
    parser.add_argument('--state', type=Path, required=True)
    args = parser.parse_args()
    check(args.url)
    if args.phase == 'seed':
        board = json.loads((Path(__file__).resolve().parents[1]/'docs/examples/board-v1.json').read_text(encoding='utf-8'))
        saved = request(args.url, '', 'POST', board, 201)
        key = '/'+saved['id']
        assert request(args.url, key)['document'] == board
        board['topic'] = 'CI persistence after container replacement'
        updated = request(args.url, key, 'PUT', dict(document=board,expected_revision=1))
        assert updated['revision'] == 2
        args.state.write_text(json.dumps(dict(id=saved['id'],document=board)), encoding='utf-8')
    else:
        saved = json.loads(args.state.read_text(encoding='utf-8'))
        key = '/'+saved['id']
        loaded = request(args.url, key)
        assert loaded['revision'] == 2 and loaded['document'] == saved['document']
        assert any(item['id'] == saved['id'] for item in request(args.url, '')['items'])
        request(args.url, key+'?expected_revision=1', 'DELETE', expected=409)
        assert request(args.url, key)['revision'] == 2
        request(args.url, key+'?expected_revision=2', 'DELETE', expected=204)
        request(args.url, key, expected=404)
    print('PASS: database container '+args.phase)


if __name__ == '__main__':
    main()
