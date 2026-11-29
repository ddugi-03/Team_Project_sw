"""Launch FastAPI in API-only or bundled web mode; stop only owned processes."""
import sys
import webbrowser
import common as c


def start(web=None):
    settings = c.project_settings()
    c.require_venv()
    has_web = (c.BACKEND / 'web/index.html').is_file()
    if web is None:
        web = has_web
    if web and not has_web:
        raise RuntimeError('No packaged frontend. Build a partial package and run its launcher.')
    if c.port_in_use(settings.port):
        raise RuntimeError(f'Port {settings.port} already in use. Existing process will not be stopped.')
    owned = backend = None
    try:
        owned = c.start_ollama(c.ollama_command(), settings.environment())
        c.wait_ready(f'{c.OLLAMA_URL}/api/tags', 'Ollama', 60, owned)
        if not c.model_installed(settings.model):
            raise RuntimeError(f'Model {settings.model} missing. Run setup or model download.')
        app = 'web_app:app' if web else 'main:app'
        backend = c.start_owned([c.VENV_PYTHON, '-m', 'uvicorn', app, '--host', '127.0.0.1',
                                 '--port', str(settings.port), '--env-file', '.env'], c.BACKEND, 'backend', settings.environment())
        c.wait_ready(settings.url + '/openapi.json', 'FastAPI', 45, backend)
        url = settings.url + ('/' if web else '/docs')
        if web:
            c.wait_ready(url, 'Web UI', 10, backend)
        print(f'READY: {url}; model: {settings.model}. Logs: .runtime/*.log')
        try:
            webbrowser.open(url)
        except (OSError, webbrowser.Error):
            pass
        input('Press Enter to stop owned servers and return: ')
    finally:
        c.stop_owned(backend)
        c.stop_owned(owned)


if __name__ == '__main__':
    from launcher import run_action
    sys.exit(run_action(start))
