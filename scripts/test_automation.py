"""Offline tests of configuration, orchestration and release layout."""
import json
import io
import contextlib
from urllib.error import HTTPError, URLError
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import common as c
import build as builder
import setup as installer
import start as runner
import python_select as selector
import test as smoke


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.be = self.root / 'backend'
        self.fe = self.root / 'frontend'
        self.be.mkdir()
        self.fe.mkdir()
        self.env = self.be / '.env'
        self.manifest = self.root / 'package-manifest.json'
        self.python = self.be / '.venv/python.exe'
        self.env.with_name('.env.example').write_text('OLLAMA_MODEL=qwen2.5:7b\nOLLAMA_DEMO_MODE=false\n# keep\nAPP_PORT=8000\n', encoding='utf-8')
        patcher = patch.multiple(c, ROOT=self.root, BACKEND=self.be, FRONTEND=self.fe,
                                 BACKEND_ENV=self.env, MANIFEST=self.manifest, VENV_PYTHON=self.python)
        patcher.start()
        self.addCleanup(patcher.stop)
        probe = patch.object(selector, 'probe', return_value={'implementation':'cpython', 'version':[3,13,2], 'free_threaded':False, 'releaselevel':'final'})
        probe.start()
        self.addCleanup(probe.stop)

    def init(self, selection=''):
        with patch('builtins.input', return_value=selection):
            c.initialize_env()

    def test_default_demo_no_frontend_env(self):
        self.init()
        s = c.project_settings()
        self.assertTrue(s.demo)
        self.assertEqual(s.model, 'qwen3:1.7b')
        self.assertFalse((self.fe / '.env').exists())

    def test_normal(self):
        self.init('2')
        self.assertFalse(c.project_settings().demo)
        self.assertEqual(c.project_settings().model, 'qwen2.5:7b')

    def test_existing_config_preserved(self):
        original = 'OLLAMA_DEMO_MODE=true\nOLLAMA_MODEL=qwen3:0.6b\n# custom\n'
        self.env.write_text(original, encoding='utf-8')
        self.init()
        self.assertEqual(self.env.read_text(), original)
        self.assertEqual(c.project_settings().model, 'qwen3:0.6b')

    def test_package_mode_fixed(self):
        self.manifest.write_text(json.dumps({'kind':'brainstorming-partial','demo':True}))
        with patch('builtins.input', side_effect=AssertionError('must not ask mode')):
            c.initialize_env()
        self.assertTrue(c.project_settings().demo)
        with self.assertRaisesRegex(RuntimeError, 'fixed frontend mode'):
            c.update_settings({'OLLAMA_DEMO_MODE':'false'})
        self.assertTrue(c.project_settings().demo)

    def test_settings_update_preserves_other_values(self):
        self.init()
        with self.env.open('a') as f:
            f.write('CUSTOM_KEY=keep-me\n')
        c.update_settings({'APP_PORT':'9000','CORS_ALLOW_ORIGINS':''})
        self.assertEqual(c.project_settings().url, 'http://127.0.0.1:9000')
        self.assertEqual(c.project_settings().cors, '')
        self.assertIn('CUSTOM_KEY=keep-me', self.env.read_text())
        self.assertIn('# keep', self.env.read_text())

    def test_invalid_settings_do_not_change_file(self):
        self.init()
        original = self.env.read_text()
        for values in ({'APP_PORT':'11434'}, {'OLLAMA_BASE_URL':'http://example.com:11434'}, {'CORS_ALLOW_ORIGINS':'*'}):
            with self.assertRaises(RuntimeError):
                c.update_settings(values)
        self.assertEqual(self.env.read_text(), original)

    def test_backend_setup_does_not_check_node(self):
        self.init()
        self.python.parent.mkdir()
        self.python.touch()
        with patch.object(c,'node_command',side_effect=AssertionError('Node must not be checked')), patch.object(c,'checked') as run, patch('model.download_model') as download:
            installer.setup()
        run.assert_called_once_with([self.python,'-m','pip','install','-r',self.be/'requirements.txt'])
        download.assert_called_once()

    def test_incompatible_venv_is_not_rebuilt_or_installed(self):
        self.init()
        self.python.parent.mkdir()
        self.python.touch()
        with patch.object(selector, 'probe', return_value={'implementation':'cpython','version':[3,13,2],'free_threaded':True,'releaselevel':'final'}), patch.object(c,'checked') as run:
            with self.assertRaisesRegex(RuntimeError, 'venv incompatible'):
                installer.setup()
            with self.assertRaisesRegex(RuntimeError, 'venv incompatible'):
                c.require_venv()
        run.assert_not_called()
        self.assertTrue(self.python.is_file())

    def test_incomplete_venv_is_not_overwritten(self):
        self.python.parent.mkdir()
        with patch.object(c,'checked') as run:
            with self.assertRaisesRegex(RuntimeError,'venv incomplete'):
                installer.setup()
        run.assert_not_called()

    def test_start_backend_only_no_node_and_reuses_ollama(self):
        self.init()
        self.python.parent.mkdir()
        self.python.touch()
        with patch.object(c,'node_command',side_effect=AssertionError('Node must not be checked')), patch.object(c,'port_in_use',return_value=False), patch.object(c,'ollama_command',return_value='ollama'), patch.object(c,'start_ollama',return_value=None), patch.object(c,'wait_ready'), patch.object(c,'model_installed',return_value=True), patch.object(c,'start_owned',return_value=Mock(runtime_log_paths=(Path('start.out.log'),Path('start.err.log')))) as launch, patch.object(c,'stop_owned') as stop, patch('webbrowser.open') as browser, patch('builtins.input',return_value=''):
            runner.start(web=False)
        self.assertIn('main:app',launch.call_args.args[0])
        browser.assert_called_once_with('http://127.0.0.1:8000/docs')
        self.assertEqual(stop.call_args_list[0].args[0],launch.return_value)
        self.assertIsNone(stop.call_args_list[1].args[0])

    def test_port_conflict_no_process_start(self):
        self.init()
        self.python.parent.mkdir()
        self.python.touch()
        with patch.object(c,'port_in_use',return_value=True), patch.object(c,'start_ollama') as launch:
            with self.assertRaisesRegex(RuntimeError,'사용 중'):
                runner.start(web=False)
        launch.assert_not_called()

    def test_model_match(self):
        with patch.object(c,'get_tags',return_value=[{'name':'qwen3:1.7b'},{'name':'foo:latest'}]):
            self.assertTrue(c.model_installed('foo'))
            self.assertFalse(c.model_installed('qwen3:0.6b'))

    def test_existing_ollama_reused(self):
        with patch.object(c,'get_tags',return_value=[]), patch.object(c,'start_owned',return_value=Mock(runtime_log_paths=(Path('start.out.log'),Path('start.err.log')))) as launch:
            self.assertIsNone(c.start_ollama('ollama.exe',{}))
            launch.assert_not_called()

    def test_build_layout_and_same_origin_no_local_secrets(self):
        self.init()
        with self.env.open('a') as f:
            f.write('SECRET_KEY=never-copy\n')
        (self.fe/'package.json').write_text('{}')
        (self.be/'app').mkdir()
        (self.be/'app/.env').write_text('secret')
        (self.be/'app/__init__.py').touch()
        (self.be/'app/core').mkdir()
        (self.be/'app/core/ai_retry.py').touch()
        (self.be/'app/core/ai_diagnostics.py').touch()
        for filename in ('main.py','web_app.py','requirements.txt'):
            (self.be/filename).touch()
        (self.root/'scripts').mkdir()
        (self.root/'scripts/launcher.py').touch()
        (self.root/'scripts/test.py').touch()
        (self.root/'scripts/web_verify.py').touch()
        (self.root/'scripts/python_select.py').touch()
        (self.root/'scripts/run-python.bat').touch()
        (self.root/'docs').mkdir()
        (self.root/'docs/SETUP.md').touch()
        for filename in ('launcher.bat','setup.bat','start.bat'):
            (self.root/filename).touch()
        def npm(node,args,env=None):
            if args[0]=='run':
                self.assertEqual(env['VITE_API_BASE_URL'],'/')
                self.assertEqual(env['VITE_DEMO_MODE'],'true')
                out=Path(args[-1]);out.mkdir()
                (out/'index.html').write_text('<script type="module" src="/assets/index.js"></script>')
                (out/'assets').mkdir(); (out/'assets/index.js').write_text('console.log(1)')
        with patch.object(c,'node_command',return_value='node'),patch.object(c,'npm_run',side_effect=npm):
            builder.build()
        result,=list((self.root/'dist').iterdir())
        self.assertTrue((result/'backend/web/index.html').is_file())
        self.assertFalse((result/'backend/.env').exists())
        self.assertFalse((result/'backend/app/.env').exists())
        self.assertFalse((result/'frontend').exists())
        self.assertTrue((result/'scripts/python_select.py').is_file())
        self.assertTrue((result/'scripts/run-python.bat').is_file())
        self.assertTrue(json.loads((result/'package-manifest.json').read_text())['demo'])


class PythonSelectionTests(unittest.TestCase):
    @staticmethod
    def info(major=3, minor=13, patchlevel=2, free=False, implementation='cpython', releaselevel='final'):
        return {'implementation':implementation,'version':[major,minor,patchlevel],
                'free_threaded':free,'releaselevel':releaselevel}

    def test_supported_versions_and_abi(self):
        for minor in range(10, 20):
            self.assertTrue(selector.supported(self.info(minor=minor)))
            self.assertFalse(selector.supported(self.info(minor=minor,free=True)))
        for info in (self.info(minor=9), self.info(major=4,minor=0),
                     self.info(implementation='pypy'), self.info(releaselevel='beta'), None):
            self.assertFalse(selector.supported(info))

    def test_launcher_paths_with_spaces_and_star(self):
        paths = ['C:\\Program Files\\Python313\\python.exe', 'C:\\Python313t\\python.exe']
        output = f' -V:3.13t * {paths[1]}\n -V:3.13 "{paths[0]}"\n'
        self.assertEqual(list(selector.launcher_paths(output)), paths[::-1])

    def test_selects_highest_standard_and_rejects_threaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b,d = [Path(tmp)/name for name in ('python313t.exe','python313.exe','python312.exe')]
            for path in (a,b,d): path.touch()
            infos = {a:self.info(free=True), b:self.info(), d:self.info(minor=12)}
            with patch.object(selector,'candidates',return_value=[a,d,b]), patch.object(selector,'probe',side_effect=infos.get):
                self.assertEqual(selector.select_python(),str(b))
            with patch.object(selector,'candidates',return_value=[a]), patch.object(selector,'probe',side_effect=infos.get):
                self.assertIsNone(selector.select_python())

    def test_actual_interpreter_probe(self):
        import sys
        self.assertEqual(selector.probe(sys.executable), selector.current_info())


class SmokeDiagnosticsTests(unittest.TestCase):
    def test_http_503_reports_body_and_preserves_timeout(self):
        payload = {'status':'error','error_code':'OLLAMA_CONNECTION_ERROR','message':'AI 응답 대기 시간을 초과했습니다.','detail':None}
        error = HTTPError('http://127.0.0.1:8000/api/v1/generate', 503, 'Service Unavailable', {}, io.BytesIO(json.dumps(payload).encode()))
        with patch.object(c.HTTP, 'open', side_effect=error) as request:
            with self.assertRaises(RuntimeError) as caught:
                smoke.run_step('1/3 Generate', lambda: smoke.post('http://127.0.0.1:8000', 'generate', {}, 2))
        message = str(caught.exception)
        for expected in ('1/3 Generate', 'failed after', 'HTTP 503', 'OLLAMA_CONNECTION_ERROR', payload['message']):
            self.assertIn(expected, message)
        self.assertEqual(request.call_args.kwargs['timeout'], 240)
        self.assertTrue(error.fp.closed)

    def test_cli_timeout_is_not_http_503(self):
        with patch.object(c.HTTP, 'open', side_effect=URLError(TimeoutError('timed out'))):
            with self.assertRaisesRegex(RuntimeError, 'CLI HTTP timeout'):
                smoke.post('http://127.0.0.1:8000', 'generate', {}, 2)

    def test_non_json_error_body_is_bounded_and_escaped(self):
        raw = b'\x1b[31m' + b'x' * 9000
        error = HTTPError('http://localhost', 500, 'error', {}, io.BytesIO(raw))
        with error:
            output = smoke.error_body(error)
        self.assertIn('truncated', output)
        self.assertIn('\\u001b', output)
        self.assertNotIn('\x1b', output)
        self.assertLess(len(output), 8300)

    def test_smoke_success_and_logs(self):
        settings = c.Settings(False,'qwen2.5:7b',c.OLLAMA_URL,8000,'')
        backend = Mock(runtime_log_paths=(Path('smoke.out.log'),Path('smoke.err.log')))
        a, b = {'id':'a'}, {'id':'b'}
        combined = {'id':'c','parent_ids':['a','b']}
        final = {'id':'d','parent_ids':['a','c']}
        with patch.object(c,'project_settings',return_value=settings), patch.object(c,'require_venv'), patch.object(c,'port_in_use',return_value=False), patch.object(c,'ollama_command'), patch.object(c,'start_ollama',return_value=None), patch.object(c,'wait_ready'), patch.object(c,'model_installed',return_value=True), patch.object(c,'start_owned',return_value=backend), patch.object(c,'stop_owned') as stop, patch.object(smoke,'post',side_effect=[[a,b],[combined],[final]]) as post, contextlib.redirect_stdout(io.StringIO()) as output:
            smoke.smoke_test()
        for expected in ('normal', 'qwen2.5:7b', '1/3 Generate (2 ideas)] PASS', '2/3 Combine (1 idea)] PASS', '3/3 Recombine (1 idea)] PASS', 'smoke.err.log', 'No CLI-owned Ollama log'):
            self.assertIn(expected, output.getvalue())
        self.assertEqual(post.call_count,3)
        self.assertEqual([call.args[0] for call in stop.call_args_list], [backend,None])

    def test_smoke_failure_stops_and_displays_current_logs(self):
        settings = c.Settings(True,'qwen3:1.7b',c.OLLAMA_URL,8000,'')
        backend = Mock(runtime_log_paths=(Path('current.out.log'),Path('current.err.log')))
        with patch.object(c,'project_settings',return_value=settings), patch.object(c,'require_venv'), patch.object(c,'port_in_use',return_value=False), patch.object(c,'ollama_command'), patch.object(c,'start_ollama',return_value=None), patch.object(c,'wait_ready'), patch.object(c,'model_installed',return_value=True), patch.object(c,'start_owned',return_value=backend), patch.object(c,'stop_owned') as stop, patch.object(smoke,'post',side_effect=RuntimeError('HTTP 503')) as post, contextlib.redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(RuntimeError, r'1/3 Generate.*HTTP 503'):
                smoke.smoke_test()
        self.assertIn('current.err.log',output.getvalue())
        self.assertNotIn('2/3 Combine',output.getvalue())
        self.assertEqual(post.call_count,1)
        self.assertEqual([call.args[0] for call in stop.call_args_list],[backend,None])

    def test_start_owned_records_exact_log_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / '.runtime'
            proc = Mock()
            with patch.object(c,'RUNTIME',runtime), patch.object(c.subprocess,'Popen',return_value=proc):
                self.assertIs(c.start_owned(['python'],Path(tmp),'smoke',{}),proc)
            out, err = proc.runtime_log_paths
            self.assertTrue(out.is_file())
            self.assertTrue(err.is_file())
            self.assertTrue(out.name.endswith('.out.log'))
            self.assertTrue(err.name.endswith('.err.log'))


class WebIntegrationTests(unittest.TestCase):
    def test_entry_assets_reject_external_and_missing_module(self):
        from web_verify import entry_assets
        for html in ('<html></html>', '<script type="module" src="https://example.com/x.js"></script>',
                     '<script type="module" src="/../x.js"></script>'):
            with self.assertRaises(RuntimeError):
                entry_assets(html)
        self.assertEqual(entry_assets('<script type="module" src="/assets/x.js"></script>')[0][0], '/assets/x.js')

    def test_web_test_uses_packaged_backend_without_ai_calls(self):
        for demo in (False, True):
            settings = c.Settings(demo, c.MODELS[demo], c.OLLAMA_URL, 8000, '')
            backend = Mock(runtime_log_paths=(Path('web.out.log'),Path('web.err.log')))
            with patch.object(c,'project_settings',return_value=settings), patch.object(c,'require_venv'), patch.object(c,'port_in_use',return_value=False), patch.object(c,'ollama_command'), patch.object(c,'start_ollama',return_value=None), patch.object(c,'wait_ready'), patch.object(c,'model_installed',return_value=True), patch.object(c,'start_owned',return_value=backend) as launch, patch.object(c,'stop_owned') as stop, patch.object(runner,'select_package',return_value=Path('dist/example')), patch.object(runner,'verify_served_web') as static, patch.object(smoke,'verify_ai_flow') as ai, patch.object(smoke,'post') as post, patch.object(runner,'manual_web') as manual, patch('builtins.input',return_value='2'):
                runner.start_menu()
            self.assertIn('web_app:app',launch.call_args.args[0])
            self.assertEqual(launch.call_args.args[1],Path('dist/example/backend'))
            static.assert_called_once_with(settings.url)
            ai.assert_not_called()
            post.assert_not_called()
            manual.assert_called_once_with(settings.url)
            self.assertEqual([call.args[0] for call in stop.call_args_list],[backend,None])

    def test_manual_not_verified_is_not_pass(self):
        with patch.object(runner.webbrowser,'open',return_value=True), patch('builtins.input',return_value=''), contextlib.redirect_stdout(io.StringIO()) as output:
            runner.manual_web('http://127.0.0.1:8000')
        self.assertIn('NOT VERIFIED', output.getvalue())
        self.assertNotIn('Manual UI: PASS', output.getvalue())

    def test_execution_menu_swagger_and_web_dispatch(self):
        for choice, kwargs in [('1', {'web': False}), ('2', {'web': True, 'manual_check': runner.manual_web})]:
            with self.subTest(choice=choice), patch('builtins.input', return_value=choice), patch.object(runner, 'start') as run:
                runner.start_menu()
                run.assert_called_once_with(**kwargs)

    def test_test_menu_only_automated_tests(self):
        with patch('builtins.input', return_value='3'), patch.object(smoke, 'smoke_test') as ai, patch.object(c, 'checked') as run, contextlib.redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(RuntimeError, '잘못된 메뉴 번호'):
                smoke.test()
        ai.assert_not_called()
        run.assert_not_called()
        self.assertNotIn('[3]', output.getvalue())
        self.assertIn('5 → 2', output.getvalue())
        with patch('builtins.input', return_value='2'), patch.object(smoke, 'smoke_test') as ai:
            smoke.test()
            ai.assert_called_once_with()
        with patch('builtins.input', return_value='1'), patch.object(c, 'require_venv', return_value='python'), patch.object(c, 'checked') as run:
            smoke.test()
            run.assert_called_once_with(['python', '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=c.BACKEND)

    def test_manual_success_and_failure(self):
        with patch.object(runner, 'open_browser') as browser, patch('builtins.input', side_effect=['bad', 'p']), contextlib.redirect_stdout(io.StringIO()) as output:
            runner.manual_web('http://127.0.0.1:8000')
        browser.assert_called_once_with('http://127.0.0.1:8000/')
        self.assertIn('Manual UI: PASS', output.getvalue())
        with patch.object(runner, 'open_browser'), patch('builtins.input', return_value='f'):
            with self.assertRaisesRegex(RuntimeError, 'Manual UI: FAIL'):
                runner.manual_web('http://127.0.0.1:8000')

    def test_package_selection_latest_matching_mode(self):
        settings = c.Settings(True,c.MODELS[True],c.OLLAMA_URL,8000,'')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); dist = root/'dist'; dist.mkdir()
            old = dist/'brainstorming-partial-demo-1'; old.mkdir()
            new = dist/'brainstorming-partial-demo-2'; new.mkdir()
            other = dist/'brainstorming-partial-normal-3'; other.mkdir()
            with patch.object(c,'ROOT',root), patch.object(c,'MANIFEST',root/'package-manifest.json'), patch.object(runner,'verify_package') as verify:
                self.assertEqual(runner.select_package(settings),new)
                verify.assert_called_once_with(new,True)
                (root/'package-manifest.json').touch()
                self.assertEqual(runner.select_package(settings),root)

    def test_no_package_explains_build_menu(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(c,'ROOT',root), patch.object(c,'MANIFEST',root/'package-manifest.json'):
                with self.assertRaisesRegex(RuntimeError,'메뉴 7'):
                    runner.select_package(c.Settings(True,c.MODELS[True],c.OLLAMA_URL,8000,''))


class EmbeddingLauncherTests(unittest.TestCase):
    def test_database_path_is_forwarded_without_changing_it(self):
        settings = c.parse_settings({'BOARD_DB_PATH': 'C:/project data/boards.sqlite3'})
        self.assertEqual(settings.environment()['BOARD_DB_PATH'], 'C:/project data/boards.sqlite3')

    def test_environment_forwards_embedding_settings(self):
        settings = c.parse_settings({'EMBEDDING_MODEL': 'bge-m3',
                                     'EMBEDDING_BASE_URL': 'http://localhost:11434'})
        self.assertEqual(settings.environment()['EMBEDDING_MODEL'], 'bge-m3')
        self.assertEqual(settings.environment()['EMBEDDING_BASE_URL'], 'http://localhost:11434')
        with self.assertRaises(RuntimeError):
            c.parse_settings({'EMBEDDING_MODEL': 'invalid model'})

    def test_embedding_download_enables_config_only_after_success(self):
        import model
        settings = c.Settings(True, 'qwen3:1.7b', c.OLLAMA_URL, 8000, '')
        with patch.object(c, 'ensure_ollama', return_value='ollama'), \
                patch.object(c, 'start_ollama'), patch.object(c, 'wait_ready'), \
                patch.object(c, 'stop_owned'), patch.object(c, 'checked') as pull, \
                patch.object(c, 'model_installed', side_effect=[False, True]), \
                patch.object(c, 'update_settings') as update:
            model.download_embedding(settings)
        self.assertEqual(pull.call_args.args[0], ['ollama', 'pull', 'bge-m3'])
        update.assert_called_once_with({'EMBEDDING_MODEL': 'bge-m3', 'EMBEDDING_BASE_URL': c.OLLAMA_URL})
        with patch.object(c, 'ensure_ollama', return_value='ollama'), \
                patch.object(c, 'start_ollama'), patch.object(c, 'wait_ready'), \
                patch.object(c, 'stop_owned'), patch.object(c, 'checked'), \
                patch.object(c, 'model_installed', return_value=False), \
                patch.object(c, 'update_settings') as update:
            with self.assertRaises(RuntimeError):
                model.download_embedding(settings)
        update.assert_not_called()


if __name__ == '__main__':
    unittest.main()
