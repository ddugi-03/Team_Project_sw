"""AI diagnostic metadata and privacy checks, without loading a model."""
import asyncio
import json
import os
import unittest
from unittest.mock import patch

from app.core import ai_diagnostics as diag
from app.core.ai_retry import retry_ai, AITimeoutException
from app.core.exceptions import AIResponseParseException


def records(captured):
    return [json.loads(line.split('AI_DIAG ', 1)[1]) for line in captured.output]


class DiagnosticTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_metadata_and_parse_position(self):
        n = 0
        async def call():
            nonlocal n
            n += 1
            raw = '{"x":1 "y":2}' if n == 1 else '{"x":1}'
            diag.record_response({'response':raw, 'done_reason':'length' if n == 1 else 'stop', 'eval_count':600 if n == 1 else 15, 'prompt_eval_count':183})
            return raw
        def validate(raw):
            try:
                return json.loads(raw)
            except json.JSONDecodeError as exc:
                raise AIResponseParseException('bad', raw) from exc
        with patch.dict(os.environ, {'AI_DEBUG_RAW_RESPONSE':'false'}), self.assertLogs('uvicorn.error', 'INFO') as captured:
            token = diag.begin('generate', 'qwen3:1.7b', True, 3)
            try:
                self.assertEqual(await retry_ai(call, validate, delay=0), {'x':1})
            finally:
                diag.end(token, 200)
        rows = records(captured)
        ends = [r for r in rows if r['event']=='attempt_end']
        self.assertEqual(len(ends),2)
        self.assertEqual(ends[0]['done_reason'],'length')
        self.assertEqual(ends[0]['output_tokens'],600)
        self.assertTrue(ends[0]['retry'])
        self.assertGreater(ends[0]['parse_column'],0)
        self.assertEqual(ends[1]['done_reason'],'stop')
        self.assertEqual(len({r['request_id'] for r in rows}),1)
        self.assertFalse(any('output' in r for r in rows))
        self.assertEqual(rows[-1]['http_status'],200)

    async def test_timeout_records_no_retry(self):
        async def slow():
            await asyncio.sleep(1)
        with self.assertLogs('uvicorn.error', 'INFO') as captured:
            token = diag.begin('combine','qwen2.5:7b',False,2)
            try:
                with self.assertRaises(AITimeoutException):
                    await retry_ai(slow,str,call_timeout=.01)
            finally:
                diag.end(token,504,'AI_TIMEOUT')
        rows=records(captured)
        ends=[r for r in rows if r['event']=='attempt_end']
        self.assertEqual(len(ends),1)
        self.assertFalse(ends[0]['retry'])
        self.assertEqual(rows[-1]['http_status'],504)

    async def test_concurrent_sessions_are_isolated(self):
        async def work(model):
            token=diag.begin('generate',model,True,1)
            async def call():
                await asyncio.sleep(0)
                diag.record_response({'eval_count':1 if model=='a' else 2})
                return 'ok'
            try:
                await retry_ai(call,str)
            finally:
                diag.end(token,200)
        with self.assertLogs('uvicorn.error','INFO') as captured:
            await asyncio.gather(work('a'), work('b'))
        ends=[r for r in records(captured) if r['event']=='attempt_end']
        self.assertEqual({r['model']:r['output_tokens'] for r in ends},{'a':1,'b':2})
        self.assertEqual(len({r['request_id'] for r in ends}),2)

    def test_raw_opt_in_is_bounded_and_escaped(self):
        for enabled in ('false','true'):
            with patch.dict(os.environ, {'AI_DEBUG_RAW_RESPONSE':enabled}), self.assertLogs('uvicorn.error','INFO') as captured:
                token=diag.begin('generate','qwen3:1.7b',True,1)
                try:
                    diag.record_response({'response':'secret\n\x1b'+('x'*5000)})
                finally:
                    diag.end(token,200)
            outputs=[r for r in records(captured) if r['event']=='debug_model_output']
            self.assertEqual(len(outputs),int(enabled=='true'))
            if outputs:
                self.assertEqual(len(outputs[0]['output']),4096)
                self.assertTrue(outputs[0]['truncated'])
                self.assertNotIn('\x1b', '\n'.join(captured.output))
