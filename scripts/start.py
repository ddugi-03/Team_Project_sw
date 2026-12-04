"""Launch API or matching packaged web without triggering AI requests."""
import sys
import webbrowser
from pathlib import Path
import common as c
from web_verify import verify_package, verify_served_web


def start(web=None, *, manual_check=None):
    settings = c.project_settings()
    c.require_venv()
    if web is None:
        web = c.MANIFEST.is_file()
    package = select_package(settings) if web else None
    if web:
        print(f'실행 대상: {package}')
        print('빌드된 시점의 소스입니다. 코드 변경 시 원본 프로젝트 메뉴 7에서 다시 빌드하세요.')
    backend_dir = package / 'backend' if web else c.BACKEND
    if c.port_in_use(settings.port):
        raise RuntimeError(f'포트 {settings.port}가 사용 중입니다. 기존 서버를 직접 종료하거나 메뉴 4에서 포트를 변경하세요.')
    owned = backend = None
    try:
        print('[1/3] Ollama 연결 및 모델 확인 (추론은 실행하지 않음)')
        owned = c.start_ollama(c.ollama_command(), settings.environment())
        c.wait_ready(f'{c.OLLAMA_URL}/api/tags', 'Ollama', 60, owned)
        if not c.model_installed(settings.model):
            raise RuntimeError(f'모델 {settings.model}이 없습니다. 메뉴 3에서 다운로드하세요.')
        print('[2/3] FastAPI 서버 시작')
        app = 'web_app:app' if web else 'main:app'
        backend = c.start_owned([c.VENV_PYTHON, '-m', 'uvicorn', app, '--host', '127.0.0.1',
                                 '--port', str(settings.port), '--env-file', str(c.BACKEND_ENV.resolve())], backend_dir, 'web-test' if manual_check else 'backend', settings.environment())
        c.wait_ready(settings.url + '/openapi.json', 'FastAPI', 45, backend)
        url = settings.url + ('/' if web else '/docs')
        print('[3/3] 접속 준비 확인')
        if web:
            verify_served_web(settings.url)
        print(f'[준비 완료] {url} | {c.mode_label(settings.demo)} | {settings.model}')
        print('AI는 직접 요청을 보낼 때만 호출합니다. 요청이 끝나면 반복해서 사용할 수 있습니다.')
        c.print_owned_logs(backend, 'FastAPI')
        if manual_check:
            manual_check(settings.url)
        else:
            open_browser(url)
            input('브라우저 사용 중에는 이 창을 유지하세요. Enter를 누르면 서버가 종료됩니다: ')
    finally:
        c.stop_owned(backend)
        c.stop_owned(owned)
        c.print_owned_logs(backend, 'FastAPI')
        c.print_owned_logs(owned, 'Ollama')
        if owned is None:
            print('기존 Ollama 서버는 종료하지 않습니다. (CLI 관리 로그 없음)')


def select_package(settings):
    if c.MANIFEST.is_file():
        package = c.ROOT
    else:
        mode = 'demo' if settings.demo else 'normal'
        packages = sorted((p for p in (c.ROOT / 'dist').glob(f'brainstorming-partial-{mode}-*') if p.is_dir()),
                          key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
        if not packages:
            raise RuntimeError('현재 모드의 패키지가 없습니다. 원본 프로젝트 메뉴 7에서 먼저 빌드하세요. Node.js는 빌드할 때만 필요합니다.')
        package = packages[0]
    verify_package(package, settings.demo)
    return package


def open_browser(url):
    try:
        if webbrowser.open(url):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f'브라우저가 자동으로 열리지 않으면 주소를 직접 입력하세요: {url}')


def start_menu():
    print('\n=== 프로그램 실행 ===')
    print('[1] 백엔드 단독 실행 — Swagger에서 API 직접 요청 (Node.js 불필요)')
    print('[2] 웹 애플리케이션 실행 및 수동 검증 — 현재 모드 최신 패키지, 사전 AI 호출 없음')
    print('    원본 프로젝트에서는 메뉴 7로 먼저 패키지를 생성하세요.')
    print('[0] 이전 메뉴')
    choice = input('선택: ').strip()
    if choice == '1':
        start(web=False)
    elif choice == '2':
        start(web=True, manual_check=manual_web)
    elif choice != '0':
        raise RuntimeError('잘못된 메뉴 번호입니다.')


def manual_web(url):
    print('사전 AI 요청은 수행하지 않았습니다. 브라우저에서 원하는 주제와 개수로 반복 요청하세요.')
    open_browser(url + '/')
    print('확인 항목: 생성, 카드 2개 선택, 조합·재조합, 연결선, 오류 안내.')
    print('브라우저 테스트를 마칠 때까지 CMD에서 Enter를 누르지 마세요.')
    while True:
        answer = input('수동 검증 결과 [p=성공 / f=실패 / Enter=미검증 후 종료]: ').strip().lower()
        if answer in ('p', 'f', ''):
            break
        print('p, f 또는 Enter를 입력하세요.')
    if answer == 'p':
        print('Manual UI: PASS (사용자 확인).')
    elif answer == 'f':
        raise RuntimeError('Manual UI: FAIL (사용자 확인).')
    else:
        print('Manual UI: NOT VERIFIED (미검증).')


if __name__ == '__main__':
    from launcher import run_action
    sys.exit(run_action(start))
