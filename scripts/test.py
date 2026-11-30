"""Run existing backend tests, or a real API smoke test in an owned session."""
import json
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request
import common as c
from web_verify import verify_package, verify_served_web


def test():
    print('1. Backend unittest (no Ollama required)')
    print('2. Real AI smoke test (generate, combine, recombine)')
    print('3. Full-stack integration test (packaged Web UI)')
    print('0. Back')
    choice = input('Select: ').strip()
    if choice == '1':
        c.checked([c.require_venv(), '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=c.BACKEND)
    elif choice == '2':
        smoke_test()
    elif choice == '3':
        fullstack_test()
    elif choice != '0':
        raise RuntimeError('Invalid selection.')


def fullstack_test():
    s = c.project_settings()
    if c.MANIFEST.is_file():
        package = c.ROOT
    else:
        mode = 'demo' if s.demo else 'normal'
        packages = sorted((c.ROOT / 'dist').glob(f'brainstorming-partial-{mode}-*'), reverse=True)
        packages = [p for p in packages if p.is_dir()]
        if not packages:
            raise RuntimeError('No matching partial package. Build one using main menu 8 first.')
        package = packages[0]
        print(f'Using latest matching package snapshot: {package}')
        print('Rebuild using menu 8 after code changes. The source virtual environment is reused.')
        if input('Test this snapshot? [y/N]: ').strip().lower() != 'y':
            return
    verify_package(package, s.demo)
    smoke_test(package=package)


def smoke_test(package=None):
    s = c.project_settings()
    web = package is not None
    backend_dir = Path(package) / 'backend' if web else c.BACKEND
    c.require_venv()
    if c.port_in_use(s.port):
        raise RuntimeError('Backend port occupied; stop the existing project first.')
    print(f'Real AI smoke test | mode: {"demo" if s.demo else "normal"} | model: {s.model}', flush=True)
    print(f'FastAPI: {s.url} | Ollama: {s.ollama}', flush=True)
    owned = backend = None
    total_started = time.monotonic()
    try:
        print('[Setup] Checking Ollama and selected model...', flush=True)
        owned = c.start_ollama(c.ollama_command(), s.environment())
        c.wait_ready(c.OLLAMA_URL + '/api/tags', 'Ollama', 60, owned)
        if not c.model_installed(s.model):
            raise RuntimeError(f'Selected model {s.model} missing. Run setup or model download.')
        print('[Setup] Starting FastAPI...', flush=True)
        app = 'web_app:app' if web else 'main:app'
        env_file = str(c.BACKEND_ENV.resolve()) if web else '.env'
        backend = c.start_owned([c.VENV_PYTHON, '-m', 'uvicorn', app, '--host', '127.0.0.1', '--port', str(s.port), '--env-file', env_file], backend_dir, 'web-smoke' if web else 'smoke', s.environment())
        c.wait_ready(s.url + '/openapi.json', 'FastAPI', 45, backend)
        print('[Setup] READY (server availability only).', flush=True)

        if web:
            run_step('Web readiness', lambda: verify_served_web(s.url))
        # Browser runs with this same server and fixed frontend build mode.
        # Match the actual UI count for normal mode; API-only smoke remains lightweight.
        try:
            verify_ai_flow(s, count=2 if web and not s.demo else 1)
        except RuntimeError as exc:
            if not web:
                raise
            print(f'AUTO AI FAILED: {exc}', flush=True)
            manual_web(s.url)
            raise RuntimeError('Automatic AI check failed; manual UI check does not override it.') from exc
        if web:
            manual_web(s.url)
    finally:
        c.stop_owned(backend)
        c.stop_owned(owned)
        print(f'Total smoke session (including setup/cleanup): {time.monotonic() - total_started:.2f}s')
        c.print_owned_logs(backend, 'FastAPI')
        c.print_owned_logs(owned, 'Ollama')
        if owned is None:
            print('No CLI-owned Ollama log for this session (existing server or startup failed).')
        if backend is None:
            print(f'No CLI-owned FastAPI process for this session. Log directory: {c.RUNTIME}')


def verify_ai_flow(s, count=1):
    a, b = run_step('1/3 Generate (2 ideas)', lambda: post(s.url, 'generate', {'keyword': '대학생 시간 관리', 'count': 2}, 2))

    def combine():
        results = post(s.url, 'combine', {'selected_ideas': [a, b], 'count': count}, count)
        if any(result.get('parent_ids') != [a['id'], b['id']] for result in results):
            raise RuntimeError('Incorrect parent ids after combine.')
        return results[0]
    label = '1 idea' if count == 1 else f'{count} ideas'
    result = run_step(f'2/3 Combine ({label})', combine)

    def recombine():
        results = post(s.url, 'combine', {'selected_ideas': [a, result], 'count': count}, count)
        if any(final.get('parent_ids') != [a['id'], result['id']] for final in results):
            raise RuntimeError('Incorrect parent ids after recombine.')
    run_step(f'3/3 Recombine ({label})', recombine)
    print('PASS: real generation, combination, recombination and parent IDs.')


def manual_web(url):
    print(f'Open {url}/ to test the UI (same running backend).')
    try:
        if not webbrowser.open(url + '/'):
            print('Browser did not open automatically. Use the URL above.')
    except (OSError, webbrowser.Error):
        print('Open the URL manually.')
    print('Manual checks: generate cards; select two; combine and recombine; inspect links and errors.')
    answer = input('Manual UI result [p=pass / f=fail / Enter=not tested]: ').strip().lower()
    if answer == 'p':
        print('Manual UI: PASS (user reported).')
    elif answer == 'f':
        raise RuntimeError('Manual UI: FAIL (user reported).')
    else:
        print('Manual UI: NOT VERIFIED.')


def run_step(label, action):
    print(f'[{label}] Running...', flush=True)
    started = time.monotonic()
    try:
        result = action()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f'[{label}] failed after {time.monotonic() - started:.2f}s: {exc}') from exc
    print(f'[{label}] PASS ({time.monotonic() - started:.2f}s)', flush=True)
    return result


def post(base_url, path, body, count):
    req = Request(base_url + '/api/v1/' + path, data=json.dumps(body).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
    try:
        # CLI timeout exceeds the bounded backend request time.
        with c.HTTP.open(req, timeout=240) as response:
            data = json.load(response)
    except HTTPError as exc:
        try:
            body_text = error_body(exc)
        finally:
            exc.close()
        raise RuntimeError(f'POST /api/v1/{path}: HTTP {exc.code} {exc.reason}\nResponse body: {body_text}') from exc
    except (TimeoutError, URLError) as exc:
        reason = exc.reason if isinstance(exc, URLError) else exc
        kind = 'CLI HTTP timeout' if isinstance(reason, TimeoutError) else 'CLI HTTP transport error'
        raise RuntimeError(f'POST /api/v1/{path}: {kind}: {reason}') from exc
    if not isinstance(data, dict) or data.get('status') != 'success' or not isinstance(data.get('ideas'), list) or len(data['ideas']) != count:
        raise RuntimeError(f'POST /api/v1/{path}: unexpected response (expected {count} ideas).')
    if any(not isinstance(idea, dict) for idea in data['ideas']):
        raise RuntimeError(f'POST /api/v1/{path}: invalid idea object.')
    return data['ideas']


def error_body(error):
    # Bound output; escape control characters rather than sending raw text to CMD.
    limit = 8192
    try:
        raw = error.read(limit + 1)
    except OSError as exc:
        return f'<unreadable: {exc}>'
    if not raw:
        return '<empty>'
    truncated = len(raw) > limit
    decoded = raw[:limit].decode('utf-8', errors='replace')
    try:
        value = json.loads(decoded)
    except ValueError:
        value = decoded
    return json.dumps(value, ensure_ascii=False) + (' [truncated]' if truncated else '')
