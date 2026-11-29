"""Inspect or download the currently selected model; preserve existing Ollama."""
import common as c


def model():
    settings = c.project_settings()
    print(f'Selected model: {settings.model}')
    print('1. List installed models (starts installed Ollama if needed)')
    print('2. Download selected model (install Ollama if needed)')
    print('0. Back')
    choice = input('Select: ').strip()
    if choice == '1':
        with_server(settings, list_models)
    elif choice == '2':
        download_model(settings)
    elif choice != '0':
        raise RuntimeError('Invalid selection.')


def download_model(settings):
    command = c.ensure_ollama()
    def pull():
        if not c.model_installed(settings.model):
            print(f'Downloading {settings.model}. Internet and disk space are required.')
            c.checked([command, 'pull', settings.model], env=settings.environment())
        if not c.model_installed(settings.model):
            raise RuntimeError('Selected model not found after download.')
        print(f'Model ready: {settings.model}')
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
        raise RuntimeError('Could not read models.')
    for tag in tags:
        if isinstance(tag, dict):
            print(tag.get('name', '(unnamed)'))
    if not tags:
        print('No installed models.')
