"""Report environment state without installing or starting anything."""
import common as c


def status():
    c.check_python()
    if c.VENV_PYTHON.is_file():
        info = c.pyselect.probe(c.VENV_PYTHON)
        print(f'Backend venv: {c.pyselect.describe(info)}; '
              f'{"compatible" if c.pyselect.supported(info) else "INCOMPATIBLE (recreate before setup)"}')
    else:
        print('Backend venv:', 'incomplete' if (c.BACKEND / '.venv').exists() else 'missing')
    print('Ollama executable:', c.ollama_command() or 'not found')
    tags = c.get_tags()
    print('Ollama API:', 'ready' if tags is not None else 'not ready')
    print('Frontend source:', 'present' if (c.FRONTEND / 'package.json').is_file() else 'absent (not required to run)')
    print('Packaged web UI:', 'present' if (c.BACKEND / 'web/index.html').is_file() else 'absent')
    if c.BACKEND_ENV.is_file():
        s = c.project_settings()
        print(f'Mode: {"demo" if s.demo else "normal"}; model: {s.model}')
        print('Model:', ('installed' if c.model_installed(s.model) else 'missing') if tags is not None else 'unknown (Ollama not running)')
        print(f'Backend port {s.port}:', 'occupied' if c.port_in_use(s.port) else 'free')
    else:
        print('backend/.env: missing (run setup)')
