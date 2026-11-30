"""Run existing backend tests, or a real API smoke test in an owned session."""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request
import common as c


def test():
    print('\n=== 기능 검증 및 테스트 ===')
    print('[1] 백엔드 단위 테스트 — 실제 AI 호출 없음')
    print('[2] 실제 AI 자동 테스트 — 고정 입력으로 생성·조합·재조합 각 1회; 완료 후 종료')
    print('웹 UI 수동 통합 검증은 프로그램 실행 메뉴 5 → 2에서 진행하세요.')
    print('[0] 이전 메뉴')
    choice = input('선택: ').strip()
    if choice == '1':
        c.checked([c.require_venv(), '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=c.BACKEND)
    elif choice == '2':
        smoke_test()
    elif choice != '0':
        raise RuntimeError('잘못된 메뉴 번호입니다.')


def smoke_test():
    s = c.project_settings()
    c.require_venv()
    if c.port_in_use(s.port):
        raise RuntimeError('백엔드 포트가 사용 중입니다. 기존 서버를 종료하거나 포트를 변경하세요.')
    print(f'실제 AI 자동 테스트 | mode: {"demo" if s.demo else "normal"} | model: {s.model}', flush=True)
    print('고정 주제로 생성 2개 → 조합 1개 → 재조합 1개를 각각 검증합니다. 완료하면 서버가 종료됩니다.')
    print(f'FastAPI: {s.url} | Ollama: {s.ollama}', flush=True)
    owned = backend = None
    total_started = time.monotonic()
    try:
        print('[준비] Ollama 및 선택 모델 확인...', flush=True)
        owned = c.start_ollama(c.ollama_command(), s.environment())
        c.wait_ready(c.OLLAMA_URL + '/api/tags', 'Ollama', 60, owned)
        if not c.model_installed(s.model):
            raise RuntimeError(f'모델 {s.model}이 없습니다. 메뉴 3에서 다운로드하세요.')
        print('[준비] FastAPI 시작...', flush=True)
        backend = c.start_owned([c.VENV_PYTHON, '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', str(s.port), '--env-file', '.env'], c.BACKEND, 'smoke', s.environment())
        c.wait_ready(s.url + '/openapi.json', 'FastAPI', 45, backend)
        verify_ai_flow(s)
    finally:
        c.stop_owned(backend)
        c.stop_owned(owned)
        print(f'전체 테스트 시간(준비/종료 포함): {time.monotonic() - total_started:.2f}s')
        c.print_owned_logs(backend, 'FastAPI')
        c.print_owned_logs(owned, 'Ollama')
        if owned is None:
            print('No CLI-owned Ollama log (기존 서버 사용 또는 시작 실패).')
        if backend is None:
            print(f'FastAPI 실행 로그 폴더: {c.RUNTIME}')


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
