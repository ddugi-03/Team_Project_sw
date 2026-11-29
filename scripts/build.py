"""Build a transferable Python+Ollama partial distribution from source."""
import json
import shutil
import tempfile
import time
from pathlib import Path
import common as c


def build():
    if not (c.FRONTEND / 'package.json').is_file():
        raise RuntimeError('Build from a full source checkout, not a partial package.')
    c.initialize_env()
    s = c.project_settings()
    try:
        node = c.node_command()
    except RuntimeError as exc:
        print(exc)
        c.install_winget('OpenJS.NodeJS.LTS', 'Node.js LTS', 'https://nodejs.org/')
        node = c.node_command()
    c.npm_run(node, ['ci'])
    dist = c.ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    mode = 'demo' if s.demo else 'normal'
    name = f'brainstorming-partial-{mode}-{time.time_ns()}'
    with tempfile.TemporaryDirectory(prefix='.build-', dir=dist) as tmp:
        target = Path(tmp) / name
        target.mkdir()
        be = target / 'backend'
        be.mkdir()
        ignore = shutil.ignore_patterns('__pycache__', '*.pyc', '.env', '.env.*', '*.log', '.venv')
        for folder in ('app', 'tests'):
            if (c.BACKEND / folder).is_dir():
                shutil.copytree(c.BACKEND / folder, be / folder, ignore=ignore)
        for file in ('main.py', 'web_app.py', 'requirements.txt', '.env.example'):
            shutil.copy2(c.BACKEND / file, be / file)
        template = (be / '.env.example').read_text(encoding='utf-8-sig')
        # Do not copy local .env or custom configuration into a release.
        (be / '.env.example').write_text(c.updated_text(template, {
            'OLLAMA_DEMO_MODE': str(s.demo).lower(), 'OLLAMA_MODEL': c.MODELS[s.demo]}), encoding='utf-8')
        shutil.copytree(c.ROOT / 'scripts', target / 'scripts', ignore=ignore)
        for file in ('launcher.bat', 'setup.bat', 'start.bat'):
            shutil.copy2(c.ROOT / file, target / file)
        (target / 'docs').mkdir()
        shutil.copy2(c.ROOT / 'docs/SETUP.md', target / 'docs/SETUP.md')
        (target / 'package-manifest.json').write_text(json.dumps({'kind': 'brainstorming-partial', 'demo': s.demo, 'model_default': c.MODELS[s.demo]}, indent=2), encoding='utf-8')
        # Vite gives process environment priority over local env files. Same-origin API uses '/'.
        env = {**s.environment(), 'VITE_API_BASE_URL': '/', 'VITE_DEMO_MODE': str(s.demo).lower()}
        c.npm_run(node, ['run', 'build', '--', '--outDir', str(be / 'web')], env=env)
        if not (be / 'web/index.html').is_file():
            raise RuntimeError('Frontend build did not produce index.html.')
        final = dist / name
        if final.exists():
            raise RuntimeError('Output directory already exists.')
        target.rename(final)
    print(f'BUILD COMPLETE: {final}')
    print('Copy the entire folder to another Windows PC. Run setup.bat once, then start.bat.')
    print('No Node.js required on the target PC. Python and Ollama are still required.')
