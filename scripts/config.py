"""Interactive edits of backend execution settings, with explicit confirmation."""
import common as c


def config():
    c.initialize_env()
    s = c.project_settings()
    fixed = c.package_mode()
    print(f'Mode: {"demo" if s.demo else "normal"}; model: {s.model}')
    print(f'Backend: {s.url}; Ollama: {s.ollama}; CORS: {s.cors or "disabled"}')
    print('1. Change mode and select its default model' if fixed is None else '1. Mode fixed by package build (unavailable)')
    print('2. Change model name')
    print('3. Change backend port')
    print('4. Change allowed local CORS origins')
    print('0. Back')
    choice = input('Select: ').strip()
    if choice == '0':
        return
    if choice == '1' and fixed is None:
        demo = c.choose_mode()
        updates = {'OLLAMA_DEMO_MODE': str(demo).lower(), 'OLLAMA_MODEL': c.MODELS[demo]}
    elif choice == '2':
        updates = {'OLLAMA_MODEL': input('Model name (e.g. qwen3:1.7b): ').strip()}
    elif choice == '3':
        updates = {'APP_PORT': input('Backend port: ').strip()}
    elif choice == '4':
        updates = {'CORS_ALLOW_ORIGINS': input('Comma-separated local origins (blank disables CORS): ').strip()}
    else:
        raise RuntimeError('Invalid or unavailable selection.')
    c.parse_settings({**c.read_env(c.BACKEND_ENV), **updates})
    print('Changes:', updates)
    if input('Save to backend/.env? [y/N]: ').strip().lower() == 'y':
        c.update_settings(updates)
        print('Saved. Download the selected model before starting if necessary.')
    else:
        print('No changes saved.')
