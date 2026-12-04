"""Verify packaged HTML and its local JavaScript/CSS assets (no browser automation)."""
import json
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, unquote
import common as c


class EntryAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []
        self.modules = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and attrs.get('src'):
            self.paths.append(attrs['src'])
            if attrs.get('type') == 'module':
                self.modules += 1
        elif tag == 'link' and attrs.get('rel') in ('stylesheet', 'modulepreload') and attrs.get('href'):
            self.paths.append(attrs['href'])


def entry_assets(html):
    parser = EntryAssets()
    parser.feed(html)
    if not parser.modules:
        raise RuntimeError('No module entry script found in built index.html.')
    assets = []
    for value in parser.paths:
        url = urlsplit(value)
        path = PurePosixPath(unquote(url.path).lstrip('/'))
        if url.scheme or url.netloc or not path.parts or '..' in path.parts or '\\' in str(path):
            raise RuntimeError(f'Invalid/non-local entry asset: {value}')
        assets.append(('/' + str(path), path))
    return assets


def verify_package(root, expected_demo):
    root = Path(root)
    manifest = json.loads((root / 'package-manifest.json').read_text(encoding='utf-8'))
    if manifest.get('kind') != 'brainstorming-partial' or manifest.get('demo') is not expected_demo:
        raise RuntimeError('Package manifest or build mode does not match current settings.')
    for name in ('backend/main.py', 'backend/web_app.py', 'backend/requirements.txt', 'backend/.env.example',
                 'backend/app/core/ai_retry.py', 'backend/app/core/ai_diagnostics.py', 'scripts/test.py', 'scripts/web_verify.py', 'launcher.bat'):
        if not (root / name).is_file():
            raise RuntimeError(f'Missing package file: {name}. Rebuild with the current source.')
    web = root / 'backend/web'
    html = (web / 'index.html').read_text(encoding='utf-8')
    for _, path in entry_assets(html):
        asset = web.joinpath(*path.parts)
        if not asset.is_file() or asset.stat().st_size == 0:
            raise RuntimeError(f'Missing or empty frontend asset: {path}')


def verify_served_web(url):
    with c.HTTP.open(url + '/', timeout=10) as response:
        if response.headers.get_content_type() != 'text/html':
            raise RuntimeError('Web root did not return HTML.')
        html = response.read(1024 * 1024).decode('utf-8')
    assets = entry_assets(html)
    for route, _ in assets:
        with c.HTTP.open(url + route, timeout=10) as response:
            if response.status != 200 or response.headers.get_content_type() == 'text/html' or not response.read(1):
                raise RuntimeError(f'Invalid served asset: {route}')
    with c.HTTP.open(url + '/openapi.json', timeout=10) as response:
        paths = json.load(response).get('paths', {})
    for route in ('/api/v1/generate', '/api/v1/combine'):
        if 'post' not in paths.get(route, {}):
            raise RuntimeError(f'Missing API route: {route}')
    print(f'PASS: web HTML, {len(assets)} entry assets, and generation/combination API routes.')
