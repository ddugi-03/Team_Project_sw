"""Shared configuration, prerequisite and process helpers (standard library)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.request import ProxyHandler, build_opener
import python_select as pyselect

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
FRONTEND = ROOT / 'frontend'
BACKEND_ENV = BACKEND / '.env'
VENV_PYTHON = BACKEND / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
OLLAMA_URL = 'http://127.0.0.1:11434'
RUNTIME = ROOT / '.runtime'
MANIFEST = ROOT / 'package-manifest.json'
DEFAULT_CORS = 'http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000'
HTTP = build_opener(ProxyHandler({}))
MODELS = {False: 'qwen2.5:7b', True: 'qwen3:1.7b'}

@dataclass(frozen=True)
class Settings:
    demo: bool
    model: str
    ollama: str
    port: int
    cors: str
    debug_raw: bool = False
    embedding_model: str = ""
    embedding_url: str = OLLAMA_URL
    board_db_path: str = ""

    @property
    def url(self):
        return f'http://127.0.0.1:{self.port}'

    def environment(self):
        return {**os.environ, 'OLLAMA_DEMO_MODE': str(self.demo).lower(),
                'OLLAMA_MODEL': self.model, 'OLLAMA_BASE_URL': self.ollama,
                'CORS_ALLOW_ORIGINS': self.cors, 'OLLAMA_HOST': '127.0.0.1:11434', 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8',
                'EMBEDDING_MODEL': self.embedding_model, 'EMBEDDING_BASE_URL': self.embedding_url,
                **({'BOARD_DB_PATH': self.board_db_path} if self.board_db_path else {}),
                'APP_PORT': str(self.port), 'AI_DEBUG_RAW_RESPONSE': str(self.debug_raw).lower()}


def mode_label(demo):
    return "시연 모드 (DEMO)" if demo else "일반 모드 (NORMAL)"


def checked(args, **kwargs):
    args = [str(arg) for arg in args]
    try:
        subprocess.run(args, check=True, **kwargs)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f'{Path(args[0]).name} failed (exit {exc.returncode}).') from exc


def check_python():
    info = pyselect.current_info()
    if not pyselect.supported(info):
        raise RuntimeError(f'Unsupported Python: {pyselect.describe(info)}. Use standard CPython 3.10+; run launcher.bat.')
    print(f'Python: {pyselect.describe(info)}')
    print(f'Interpreter: {sys.executable}')


def installed_exe(name, candidates=()):
    found = shutil.which(name)
    if found:
        return found
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    if os.name == 'nt':
        import winreg
        paths = [os.environ.get('PATH', '')]
        for hive, location in ((winreg.HKEY_CURRENT_USER, 'Environment'),
                               (winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment')):
            try:
                with winreg.OpenKey(hive, location) as key:
                    path, _ = winreg.QueryValueEx(key, 'Path')
                paths.append(os.path.expandvars(path))
            except OSError:
                pass
        return shutil.which(name, path=os.pathsep.join(paths))
    return None


def ollama_command():
    local = os.environ.get('LOCALAPPDATA')
    paths = [Path(local) / 'Programs/Ollama/ollama.exe'] if local else []
    return installed_exe('ollama.exe' if os.name == 'nt' else 'ollama', paths)


def node_command():
    paths = [Path(os.environ[key]) / 'nodejs/node.exe' for key in ('ProgramFiles', 'ProgramFiles(x86)') if os.environ.get(key)]
    node = installed_exe('node.exe' if os.name == 'nt' else 'node', paths)
    if not node:
        raise RuntimeError('Node.js is required only for building. Install Node.js LTS: https://nodejs.org/')
    version = subprocess.check_output([node, '--version'], text=True).strip()
    match = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', version)
    if not match:
        raise RuntimeError(f'Cannot determine Node.js version: {version}')
    major, minor, _ = map(int, match.groups())
    if not ((major == 20 and minor >= 19) or (major == 22 and minor >= 12) or major > 22):
        raise RuntimeError(f'Unsupported Node.js: {version}. Use Node.js 22.12+ LTS.')
    print(f'Node.js: {version}')
    return node


def npm_run(node, args, env=None):
    candidates = [Path(node).parent / 'node_modules/npm/bin/npm-cli.js']
    npm = installed_exe('npm.cmd' if os.name == 'nt' else 'npm')
    if npm:
        candidates.append(Path(npm).parent / 'node_modules/npm/bin/npm-cli.js')
        if os.name != 'nt':
            candidates.append(Path(npm).resolve())
    cli = next((path for path in candidates if path.is_file()), None)
    if cli is None:
        raise RuntimeError('npm CLI not found. Repair the Node.js installation.')
    build_env = dict(env or os.environ)
    build_env['PATH'] = str(Path(node).parent) + os.pathsep + build_env.get('PATH', '')
    checked([node, cli, *args], cwd=FRONTEND, env=build_env)


def install_winget(package, label, url):
    winget = installed_exe('winget.exe')
    if not winget:
        raise RuntimeError(f'WinGet not found. Install {label} from {url}, then retry.')
    if input(f'WinGet 공식 패키지로 {label}을 설치하시겠습니까? [y/N]: ').strip().lower() != 'y':
        raise RuntimeError('설치를 취소했습니다.')
    checked([winget, 'install', '--id', package, '--exact', '--source', 'winget'])


def ensure_ollama():
    command = ollama_command()
    if not command:
        install_winget('Ollama.Ollama', 'Ollama', 'https://ollama.com/download/windows')
        command = ollama_command()
        if not command:
            raise RuntimeError('Ollama를 찾을 수 없습니다. CMD를 다시 열고 시도하세요.')
    return command


def read_env(path):
    values = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        match = re.fullmatch(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*', line)
        if not match:
            continue
        key, value = match.groups()
        if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
            value = value[1:-1]
        else:
            value = re.split(r'\s+#', value, maxsplit=1)[0].strip()
        values[key] = value
    return values


def package_mode():
    if not MANIFEST.is_file():
        return None
    data = json.loads(MANIFEST.read_text(encoding='utf-8'))
    if data.get('kind') != 'brainstorming-partial' or type(data.get('demo')) is not bool:
        raise RuntimeError('Invalid package manifest.')
    return data['demo']


def choose_mode():
    choice = input('1. 시연 (qwen3:1.7b)  2. 일반 (qwen2.5:7b) [기본 1]: ').strip()
    if choice not in ('', '1', '2'):
        raise RuntimeError('Invalid mode selection.')
    return choice != '2'


def updated_text(content, updates):
    for key, value in updates.items():
        if '\n' in value or '\r' in value:
            raise RuntimeError('Multiline configuration is not supported.')
        pattern = rf'(?m)^[ 	]*{re.escape(key)}\s*=.*$'
        if re.search(pattern, content):
            content = re.sub(pattern, lambda _: f'{key}={value}', content)
        else:
            content = content.rstrip() + f'\n{key}={value}\n'
    return content


def initialize_env():
    if BACKEND_ENV.exists():
        return
    fixed = package_mode()
    demo = choose_mode() if fixed is None else fixed
    template = BACKEND_ENV.with_name('.env.example').read_text(encoding='utf-8-sig')
    text = updated_text(template, {'OLLAMA_DEMO_MODE': str(demo).lower(), 'OLLAMA_MODEL': MODELS[demo]})
    try:
        with BACKEND_ENV.open('x', encoding='utf-8', newline='\n') as file:
            file.write(text)
    except FileExistsError:
        pass


def parse_settings(values):
    flag = values.get('OLLAMA_DEMO_MODE', 'false')
    if flag not in ('true', 'false'):
        raise RuntimeError('OLLAMA_DEMO_MODE must be true or false.')
    demo = flag == 'true'
    fixed = package_mode()
    if fixed is not None and demo != fixed:
        raise RuntimeError('This package has a fixed frontend mode. Match OLLAMA_DEMO_MODE to its manifest.')
    model = values.get('OLLAMA_MODEL', MODELS[demo])
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]*', model):
        raise RuntimeError('Invalid OLLAMA_MODEL.')
    ollama = values.get('OLLAMA_BASE_URL', OLLAMA_URL).rstrip('/')
    if ollama not in (OLLAMA_URL, 'http://localhost:11434'):
        raise RuntimeError('Manager supports local Ollama on port 11434 only.')
    port = int(values.get('APP_PORT', '8000'))
    if not 1024 <= port <= 65535 or port == 11434:
        raise RuntimeError('APP_PORT must be 1024-65535, excluding 11434.')
    cors = values.get('CORS_ALLOW_ORIGINS', DEFAULT_CORS)
    if any(origin.strip() and not re.fullmatch(r'https?://(?:localhost|127\.0\.0\.1)(?::\d{1,5})?', origin.strip()) for origin in cors.split(',')):
        raise RuntimeError('Manager accepts only local HTTP(S) CORS origins, or an empty value.')
    debug = values.get('AI_DEBUG_RAW_RESPONSE', 'false')
    if debug not in ('true', 'false'):
        raise RuntimeError('AI_DEBUG_RAW_RESPONSE must be true or false.')
    embedding_model = values.get('EMBEDDING_MODEL', '').strip()
    if embedding_model and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]*', embedding_model):
        raise RuntimeError('Invalid EMBEDDING_MODEL.')
    embedding_url = values.get('EMBEDDING_BASE_URL', OLLAMA_URL).rstrip('/')
    if embedding_url not in (OLLAMA_URL, 'http://localhost:11434'):
        raise RuntimeError('Manager supports local embeddings on port 11434 only.')
    board_db_path = values.get('BOARD_DB_PATH', '').strip()
    if '\x00' in board_db_path:
        raise RuntimeError('Invalid BOARD_DB_PATH.')
    return Settings(demo, model, OLLAMA_URL, port, cors, debug == 'true', embedding_model, embedding_url, board_db_path)


def project_settings():
    if not BACKEND_ENV.is_file():
        raise RuntimeError('backend/.env가 없습니다. 메뉴 2에서 초기 설치하세요.')
    return parse_settings(read_env(BACKEND_ENV))


def update_settings(updates):
    original = BACKEND_ENV.read_text(encoding='utf-8-sig')
    settings = parse_settings({**read_env(BACKEND_ENV), **updates})
    temp = BACKEND_ENV.with_name('.env.manager.tmp')
    # Exclusive temporary creation and atomic replace. Never overwrite an unrelated temp file.
    with temp.open('x', encoding='utf-8', newline='\n') as file:
        try:
            file.write(updated_text(original, updates))
        except BaseException:
            file.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if BACKEND_ENV.read_text(encoding='utf-8-sig') != original:
            raise RuntimeError('Configuration changed concurrently. Retry.')
        os.replace(temp, BACKEND_ENV)
    finally:
        temp.unlink(missing_ok=True)
    return settings


def port_in_use(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(('127.0.0.1', port)) == 0


def get_tags():
    try:
        with HTTP.open(f'{OLLAMA_URL}/api/tags', timeout=2) as response:
            data = json.load(response)
        if isinstance(data, dict) and isinstance(data.get('models'), list):
            return data['models']
    except (OSError, ValueError):
        pass
    return None


def model_installed(model):
    name = model if ':' in model.rsplit('/', 1)[-1] else f'{model}:latest'
    tags = get_tags()
    return tags is not None and any(isinstance(tag, dict) and tag.get('name') == name for tag in tags)


def start_owned(args, cwd, name, env):
    RUNTIME.mkdir(exist_ok=True)
    stamp = f'{time.time_ns()}-{os.getpid()}'
    stdout_path = RUNTIME / f'{name}-{stamp}.out.log'
    stderr_path = RUNTIME / f'{name}-{stamp}.err.log'
    with stdout_path.open('wb') as out, stderr_path.open('wb') as err:
        flags = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
        process = subprocess.Popen([str(arg) for arg in args], cwd=cwd, env=env,
                                   stdin=subprocess.DEVNULL, stdout=out, stderr=err, **flags)
    process.runtime_log_paths = (stdout_path, stderr_path)
    return process


def print_owned_logs(process, name):
    paths = getattr(process, 'runtime_log_paths', None)
    if paths:
        stdout_path, stderr_path = paths
        print(f'{name} stdout: {stdout_path}')
        print(f'{name} stderr: {stderr_path}')


def wait_ready(url, name, seconds=45, process=None):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(f'{name} exited early. Check .runtime logs.')
        try:
            if url == f'{OLLAMA_URL}/api/tags':
                if get_tags() is not None:
                    return
            else:
                with HTTP.open(url, timeout=2) as response:
                    if response.status == 200:
                        return
        except OSError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f'{name} did not become ready: {url}. Check .runtime logs.')


def start_ollama(ollama, env):
    if get_tags() is not None:
        print('기존 Ollama 서버를 재사용합니다.')
        return None
    if port_in_use(11434):
        wait_ready(f'{OLLAMA_URL}/api/tags', 'Existing Ollama', 20)
        return None
    if not ollama:
        raise RuntimeError('Ollama를 찾을 수 없습니다. 메뉴 2에서 초기 설치하세요.')
    return start_owned([ollama, 'serve'], ROOT, 'ollama', env)


def stop_owned(process):
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == 'nt':
            taskkill = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/taskkill.exe'
            result = subprocess.run([str(taskkill), '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=10)
            if result.returncode != 0 and process.poll() is None:
                process.terminate()
        else:
            process.terminate()
        process.wait(timeout=10)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f'WARNING: Could not fully stop owned PID {process.pid}: {exc}')


def require_venv():
    if not VENV_PYTHON.is_file():
        if (BACKEND / '.venv').exists():
            raise RuntimeError('Backend venv incomplete. Rename backend/.venv to an unused backup name, then run initial setup.')
        raise RuntimeError('Backend venv missing. Run initial setup.')
    info = pyselect.probe(VENV_PYTHON)
    if not pyselect.supported(info):
        raise RuntimeError(f'Backend venv incompatible: {pyselect.describe(info)}. '
                           'Close project processes, rename backend/.venv to an unused backup name, '
                           'and run initial setup again. Existing files are not modified.')
    return VENV_PYTHON
