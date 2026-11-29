"""Run existing backend tests, or a real API smoke test in an owned session."""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request
import common as c


def test():
    print('1. Backend unittest (no Ollama required)')
    print('2. Real AI smoke test (generate, combine, recombine)')
    print('0. Back')
    choice = input('Select: ').strip()
    if choice == '1':
        c.checked([c.require_venv(), '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=c.BACKEND)
    elif choice == '2':
        smoke_test()
    elif choice != '0':
        raise RuntimeError('Invalid selection.')


def smoke_test():
    s = c.project_settings()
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
        backend = c.start_owned([c.VENV_PYTHON, '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', str(s.port), '--env-file', '.env'], c.BACKEND, 'smoke', s.environment())
        c.wait_ready(s.url + '/openapi.json', 'FastAPI', 45, backend)
        print('[Setup] READY (server availability only).', flush=True)

        a, b = run_step('1/3 Generate (2 ideas)', lambda: post(s.url, 'generate', {'keyword': '대학생 시간 관리', 'count': 2}, 2))
        def combine():
            result, = post(s.url, 'combine', {'selected_ideas': [a, b], 'count': 1}, 1)
            if result.get('parent_ids') != [a['id'], b['id']]:
                raise RuntimeError('Incorrect parent ids after combine.')
            return result
        result = run_step('2/3 Combine (1 idea)', combine)

        def recombine():
            final, = post(s.url, 'combine', {'selected_ideas': [a, result], 'count': 1}, 1)
            if final.get('parent_ids') != [a['id'], result['id']]:
                raise RuntimeError('Incorrect parent ids after recombine.')
            return final
        run_step('3/3 Recombine (1 idea)', recombine)
        print('PASS: real generation, combination, recombination and parent IDs.')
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
        # Keep the original CLI request timeout; upstream backend limits are unchanged.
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
