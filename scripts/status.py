"""Report environment state without installing or starting anything."""
import common as c


def status():
    c.check_python()
    if c.VENV_PYTHON.is_file():
        info = c.pyselect.probe(c.VENV_PYTHON)
        print(f'백엔드 가상환경: {c.pyselect.describe(info)}; '
              f'{"compatible" if c.pyselect.supported(info) else "INCOMPATIBLE (recreate before setup)"}')
    else:
        print('Backend venv:', 'incomplete' if (c.BACKEND / '.venv').exists() else 'missing')
    print('Ollama 실행 파일:', c.ollama_command() or 'not found')
    tags = c.get_tags()
    print('Ollama API:', 'ready' if tags is not None else 'not ready')
    print('프론트엔드 소스:', 'present' if (c.FRONTEND / 'package.json').is_file() else 'absent (not required to run)')
    print('현재 폴더의 패키지 웹 UI:', '있음' if (c.BACKEND / 'web/index.html').is_file() else '없음 (원본 프로젝트에서는 정상)')
    if not c.MANIFEST.is_file():
        packages = list((c.ROOT / 'dist').glob('brainstorming-partial-*'))
        print('dist 내 빌드 패키지:', sum(p.is_dir() for p in packages), '개 (메뉴 5 → 2에서 현재 모드 실행)')
    if c.BACKEND_ENV.is_file():
        s = c.project_settings()
        print(f'실행 모드: {"demo" if s.demo else "normal"} | 모델: {s.model}')
        print('모델 상태:', ('installed' if c.model_installed(s.model) else 'missing') if tags is not None else 'unknown (Ollama not running)')
        print(f'백엔드 포트 {s.port}:', 'occupied' if c.port_in_use(s.port) else 'free')
    else:
        print('backend/.env 없음 (메뉴 2에서 설치)')
