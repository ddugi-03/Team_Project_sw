"""Select a standard CPython interpreter before launching any CLI action."""
import json
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

MIN_VERSION = (3, 10)
PROBE = (
    "import json,sys,sysconfig; "
    "print(json.dumps({'implementation':sys.implementation.name,"
    "'version':list(sys.version_info[:3]),'free_threaded':"
    "bool(sysconfig.get_config_var('Py_GIL_DISABLED'))," 
    "'releaselevel':sys.version_info.releaselevel}))"
)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('launcher', 'setup', 'start'):
        print('Invalid manager entry point.', file=sys.stderr)
        return 1
    try:
        executable = select_python()
        if executable is None:
            raise RuntimeError('Install standard CPython 3.10+ (not free-threaded): https://www.python.org/downloads/windows/')
        script = Path(__file__).with_name(sys.argv[1] + '.py')
        return subprocess.call([executable, str(script)])
    except (OSError, RuntimeError) as exc:
        print(f'FAILED: {exc}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def current_info():
    return {'implementation': sys.implementation.name,
            'version': list(sys.version_info[:3]),
            'free_threaded': bool(sysconfig.get_config_var('Py_GIL_DISABLED')),
            'releaselevel': sys.version_info.releaselevel}


def supported(info):
    if not isinstance(info, dict):
        return False
    version = info.get('version')
    return (isinstance(version, list) and len(version) == 3
            and all(type(n) is int for n in version)
            and info.get('implementation') == 'cpython'
            and MIN_VERSION <= tuple(version[:2]) < (4, 0)
            and info.get('free_threaded') is False
            and info.get('releaselevel') == 'final')


def describe(info):
    if info is None:
        return 'unavailable / invalid interpreter'
    version = '.'.join(map(str, info.get('version', [])))
    build = 'free-threaded' if info.get('free_threaded') else 'standard'
    return f"{info.get('implementation')} {version} ({build}, {info.get('releaselevel')})"


def probe(executable):
    try:
        result = subprocess.run([str(executable), '-I', '-c', PROBE],
                                capture_output=True, text=True, timeout=10, check=True)
        info = json.loads(result.stdout)
        return info if isinstance(info, dict) else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def launcher_paths(output):
    # Legacy py.exe and Python install manager both support `py -0p`.
    for line in output.splitlines():
        match = re.match(r'^\s*-\S+\s+(?:\*\s+)?(.+?)\s*$', line)
        if match:
            path = match.group(1).strip('"')
            if path.lower().endswith('.exe'):
                yield path


def candidates():
    yield sys.executable
    launcher = shutil.which('py')
    if launcher:
        try:
            result = subprocess.run([launcher, '-0p'], capture_output=True,
                                    text=True, errors='replace', timeout=10, check=True)
            yield from launcher_paths(result.stdout)
        except (OSError, subprocess.SubprocessError):
            pass
    for name in ('python', 'python3'):
        path = shutil.which(name)
        if path:
            yield path


def select_python():
    # Probe actual ABI, not the command name or version label. Stable sort
    # preserves the first candidate when installed versions are identical.
    compatible = []
    seen = set()
    for candidate in candidates():
        path = Path(candidate)
        if not path.is_file():
            continue
        key = str(path.resolve()).casefold() if sys.platform == 'win32' else str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        info = probe(path)
        if supported(info):
            compatible.append((tuple(info['version']), str(path)))
    return max(compatible, key=lambda item: item[0])[1] if compatible else None


if __name__ == '__main__':
    sys.exit(main())
