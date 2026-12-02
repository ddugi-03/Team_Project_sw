import json
import os
import unittest
from functools import partial
from unittest.mock import patch

import httpx

from app.clients.ollama import OllamaClient
from app.services import ai_service


class ConditionalTimeoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_generation_and_review_share_extended_bounded_budget(self):
        requests = []
        description = '학교 정원의 수분 센서와 태양광 전기로 자동 급수 시설을 운영합니다.'
        def handler(request):
            requests.append(request)
            if len(requests) == 1:
                result = {'ideas': [{'title': '태양광 급수 시설', 'description': description,
                                     'tags': ['태양광', '급수', '정원']}]}
            else:
                result = {'checks': [{'index': 0, 'evidence': description, 'reason': '학교 시설로 운영합니다.',
                    'condition_status': 'met', 'change_status': 'changed', 'combination_mode': 'new_method'}]}
            return httpx.Response(200, json={'response': json.dumps(result), 'done_reason': 'stop'})
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3:1.7b', 'OLLAMA_DEMO_MODE': 'false'}):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as upstream:
                with patch.object(ai_service, 'OllamaClient', side_effect=partial(OllamaClient, http_client=upstream)), \
                     patch.object(ai_service, 'retry_ai', wraps=ai_service.retry_ai) as retry:
                    result = await ai_service._call_ollama('system', 'prompt', '아이디어 조합',
                        expected_count=1, recombination_condition='학교 시설로 운영')
        self.assertEqual(result[0].description, description)
        self.assertEqual(len(requests), 2)
        self.assertEqual([r.extensions['timeout']['read'] for r in requests], [120.0, 120.0])
        self.assertEqual(retry.call_args.kwargs['call_timeout'], 220.0)
        self.assertEqual(retry.call_args.kwargs['total_timeout'], 225.0)
        self.assertLess(retry.call_args.kwargs['total_timeout'], 240)
