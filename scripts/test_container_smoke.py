"""Regression coverage for connections reset while a container starts."""
import io
import json
import unittest
from unittest.mock import patch

import container_smoke as smoke


class ContainerStartupTests(unittest.TestCase):
    def test_startup_reset_retries_before_checking_real_routes_and_assets(self):
        schema = {'paths': {path: {} for path in ['/api/v1/generate', '/api/v1/combine',
                  '/api/v1/similarity', '/api/v1/review', '/api/v1/board/validate', '/api/v1/boards']}}
        responses = [ConnectionResetError('still starting'),
                     io.BytesIO(json.dumps(schema).encode()),
                     io.BytesIO(b'<script type="module" src="/assets/app.js"></script>'),
                     io.BytesIO(b'console.log("ready")'),
                     io.BytesIO(b'{"schema_version": 1}')]
        responses[3].status = 200
        with patch.object(smoke, 'urlopen', side_effect=responses) as request, \
                patch.object(smoke.time, 'sleep') as sleep:
            smoke.check('http://127.0.0.1:8080')
        sleep.assert_called_once_with(1)
        self.assertEqual(request.call_args_list[0].args[0], request.call_args_list[1].args[0])
        self.assertEqual(request.call_args_list[-1].args[0].method, 'POST')

    def test_permanent_startup_failure_still_has_a_deadline(self):
        with patch.object(smoke, 'urlopen', side_effect=ConnectionResetError), \
                patch.object(smoke.time, 'monotonic', side_effect=[0, 61]):
            with self.assertRaisesRegex(RuntimeError, '60 seconds'):
                smoke.check('http://127.0.0.1:8080')
