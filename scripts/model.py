"""Inspect or download the currently selected model; preserve existing Ollama."""
import common as c


def model():
    settings = c.project_settings()
    print(f'선택된 모델: {settings.model}')
    print('[1] 설치된 모델 목록 (필요하면 Ollama 실행)')
    print('[2] 선택 모델 다운로드 (필요하면 Ollama 설치)')
    print('[0] 이전 메뉴')
    choice = input('선택: ').strip()
    if choice == '1':
        with_server(settings, list_models)
    elif choice == '2':
        download_model(settings)
    elif choice != '0':
        raise RuntimeError('잘못된 선택입니다.')


def download_model(settings):
    command = c.ensure_ollama()
    def pull():
        if not c.model_installed(settings.model):
            print(f'{settings.model} 다운로드 중. 인터넷 연결 및 저장 공간이 필요합니다.')
            c.checked([command, 'pull', settings.model], env=settings.environment())
        if not c.model_installed(settings.model):
            raise RuntimeError('다운로드 후 모델을 확인할 수 없습니다.')
        print(f'모델 준비 완료: {settings.model}')
    with_server(settings, pull, command)


def with_server(settings, action, command=None):
    owned = None
    try:
        owned = c.start_ollama(command or c.ollama_command(), settings.environment())
        c.wait_ready(f'{c.OLLAMA_URL}/api/tags', 'Ollama', 60, owned)
        action()
    finally:
        c.stop_owned(owned)


def list_models():
    tags = c.get_tags()
    if tags is None:
        raise RuntimeError('모델 목록을 조회하지 못했습니다.')
    for tag in tags:
        if isinstance(tag, dict):
            print(tag.get('name', '(unnamed)'))
    if not tags:
        print('설치된 모델이 없습니다.')
