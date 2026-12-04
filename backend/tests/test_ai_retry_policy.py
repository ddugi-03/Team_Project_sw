"""Retry budgets, error mapping and wall-clock bounds; no real AI required."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock

import httpx
from app.core.ai_retry import AITimeoutException, AIModelServerException, retry_ai
from app.core.exceptions import AIResponseParseException, OllamaConnectionException, execute_with_retry


def upstream(status):
    request = httpx.Request('POST', 'http://ollama.test/api/generate')
    return httpx.HTTPStatusError('upstream failed', request=request,
                                 response=httpx.Response(status, request=request))


class RetryPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_connection_only_one_retry(self):
        call = AsyncMock(side_effect=httpx.ConnectError('offline'))
        with self.assertRaises(OllamaConnectionException):
            await retry_ai(call, str, delay=0)
        self.assertEqual(call.await_count, 2)

    async def test_connection_recovers(self):
        call = AsyncMock(side_effect=[httpx.ConnectError('offline'), 'ok'])
        self.assertEqual(await retry_ai(call, str, delay=0), 'ok')
        self.assertEqual(call.await_count, 2)

    async def test_model_server_has_two_retries(self):
        for status in (500, 503, 429):
            with self.subTest(status=status):
                call = AsyncMock(side_effect=upstream(status))
                with self.assertRaises(AIModelServerException) as caught:
                    await retry_ai(call, str, delay=0)
                self.assertEqual(caught.exception.upstream_status, status)
                self.assertEqual(call.await_count, 3)

    async def test_permanent_model_failure_not_retried(self):
        for status in (400, 401, 404):
            call = AsyncMock(side_effect=upstream(status))
            with self.assertRaises(AIModelServerException):
                await retry_ai(call, str, delay=0)
            self.assertEqual(call.await_count, 1)

    async def test_timeout_not_retried(self):
        for error in (httpx.ReadTimeout('slow'), httpx.ConnectTimeout('slow'), upstream(504)):
            call = AsyncMock(side_effect=error)
            with self.assertRaises(AITimeoutException):
                await retry_ai(call, str, delay=0)
            self.assertEqual(call.await_count, 1)

    async def test_mixed_errors_share_global_budget(self):
        call = AsyncMock(side_effect=[httpx.ConnectError('offline'), upstream(503), AIResponseParseException('bad'), 'ok'])
        with self.assertRaises(AIResponseParseException):
            await retry_ai(call, str, delay=0)
        self.assertEqual(call.await_count, 3)

    async def test_connection_budget_is_shared_across_mixed_failures(self):
        call = AsyncMock(side_effect=[httpx.ConnectError('offline'), AIResponseParseException('bad'), httpx.ConnectError('offline'), 'ok'])
        with self.assertRaises(OllamaConnectionException):
            await retry_ai(call, str, delay=0)
        self.assertEqual(call.await_count, 3)

    async def test_unexpected_internal_error_not_mapped_or_retried(self):
        call = AsyncMock(side_effect=RuntimeError('bug'))
        with self.assertRaisesRegex(RuntimeError, 'bug'):
            await retry_ai(call, str, delay=0)
        self.assertEqual(call.await_count, 1)

    async def test_absolute_call_deadline(self):
        call = AsyncMock(side_effect=lambda: None)
        async def slow():
            await asyncio.sleep(1)
        call.side_effect = slow
        with self.assertRaises(AITimeoutException):
            await retry_ai(call, str, delay=0, call_timeout=0.02, total_timeout=1)
        self.assertEqual(call.await_count, 1)

    async def test_total_deadline_stops_retry(self):
        call = AsyncMock(side_effect=upstream(503))
        with self.assertRaises(AITimeoutException):
            await retry_ai(call, str, delay=1, total_timeout=0.1)
        self.assertEqual(call.await_count, 1)

    async def test_parse_retry_uses_existing_validator(self):
        good = json.dumps({'ideas': [{'title':'제목','description':'설명','tags':[]}]})
        call = AsyncMock(side_effect=['invalid', good])
        ideas = await execute_with_retry(call, expected_count=1, delay=0)
        self.assertEqual(ideas[0].title, '제목')
        self.assertEqual(call.await_count, 2)

    async def test_cancellation_not_retried(self):
        call = AsyncMock(side_effect=asyncio.CancelledError)
        with self.assertRaises(asyncio.CancelledError):
            await retry_ai(call, str, delay=0)
        self.assertEqual(call.await_count, 1)
