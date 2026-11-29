"""Install backend dependencies and selected model; never require Node.js."""
import sys
import common as c


def setup():
    c.check_python()
    if (c.BACKEND / '.venv').exists():
        c.require_venv()
    c.initialize_env()
    settings = c.project_settings()
    print(f'Mode: {"demo" if settings.demo else "normal"}; model: {settings.model}')
    if not c.VENV_PYTHON.is_file():
        c.checked([sys.executable, '-m', 'venv', c.BACKEND / '.venv'])
    c.checked([c.require_venv(), '-m', 'pip', 'install', '-r', c.BACKEND / 'requirements.txt'])
    from model import download_model
    download_model(settings)
    print('SETUP COMPLETE. Use start.bat or launcher.bat.')


if __name__ == '__main__':
    from launcher import run_action
    sys.exit(run_action(setup))
