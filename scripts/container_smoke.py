"""Check the actual container UI/API; intentionally does not call an AI model."""
import json
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from web_verify import entry_assets


def check(base_url):
    base_url = base_url.rstrip('/')
    deadline = time.monotonic() + 60
    while True:
        try:
            with urlopen(base_url + '/openapi.json', timeout=3) as response:
                schema = json.load(response)
            break
        except (URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            if time.monotonic() >= deadline:
                raise RuntimeError('Container API did not become ready within 60 seconds.')
            time.sleep(1)
    for route in ['/api/v1/generate', '/api/v1/combine', '/api/v1/similarity', '/api/v1/review', '/api/v1/board/validate', '/api/v1/boards']:
        assert route in schema['paths'], f'Missing API route: {route}'
    with urlopen(base_url + '/', timeout=5) as response:
        html = response.read().decode('utf-8')
    for url, _ in entry_assets(html):
        with urlopen(base_url + url, timeout=5) as response:
            assert response.status == 200, f'Missing UI asset: {url}'
    board = Path(__file__).resolve().parents[1] / 'docs/examples/board-v1.json'
    request = Request(base_url + '/api/v1/board/validate', data=board.read_bytes(),
                      headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=5) as response:
        assert json.load(response)['schema_version'] == 1
    print('PASS: container API routes, built UI assets and board validation (AI not called)')


if __name__ == '__main__':
    check(sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8080')
