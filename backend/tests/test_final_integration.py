"""Boundary coverage for embedding input, alternate conditions and active diagnostics."""
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from main import create_app
from app.services import ai_service
from app.schemas.idea import IdeaItem
from app.api.v1.endpoints import similarity
from app.services.similarity import VectorCache


class FinalIntegrationTests(unittest.TestCase):
    def test_alternate_conditions_reach_prompt_and_preserve_parents(self):
        payload = dict(selected_ideas=[dict(id=key, title=key, description='설명') for key in ['a', 'b']],
                       overlap_point='포인트 보상', new_situation='학교 시설 운영', count=1)
        with TestClient(create_app()) as client, patch.object(ai_service, '_call_ollama',
                new_callable=AsyncMock, return_value=[IdeaItem(title='새 방향', description='설명')]) as call:
            response = client.post('/api/v1/combine', json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['ideas'][0]['parent_ids'], ['a', 'b'])
            prompt = call.call_args.args[1]
            self.assertIn('포인트 보상', prompt)
            self.assertIn('학교 시설 운영', prompt)
            payload['new_situation'] = '가' * 2001
            self.assertEqual(client.post('/api/v1/combine', json=payload).status_code, 422)
            self.assertEqual(call.await_count, 1)

    def test_embedding_route_uses_ai_format_and_character_limit(self):
        app = create_app()
        provider = type('Provider', (), {'model': 'test', 'namespace': ('format-test',)})()
        provider.embed = AsyncMock(return_value=[[1, 0], [0, 1]])
        app.dependency_overrides[similarity.get_embedding_provider] = lambda: provider
        target = dict(id='new', title='  제목  ', description='가' * 600, parent_ids=['a', 'b'])
        old = dict(id='old', title='기존', description='설명', parent_ids=['a', 'b'])
        with patch.object(similarity, 'cache', VectorCache()), TestClient(app) as client:
            self.assertEqual(client.post('/api/v1/similarity', json=dict(
                target=target, candidates=[old], threshold=0.65)).json()['status'], 'checked')
        texts = provider.embed.call_args.args[0]
        self.assertEqual(texts[0], ai_service.format_embedding_text(target['title'], target['description']))
        self.assertEqual(len(texts[0]), 500)
        self.assertEqual(texts[1], '제목: 기존\n설명: 설명')

    def test_active_generation_logs_metadata_without_topic_or_model_output(self):
        response = {'response': json.dumps({'ideas': [{'title': '비밀 결과', 'description': '비밀 설명'}]}),
                    'eval_count': 15, 'done_reason': 'stop'}
        fake = AsyncMock()
        fake.__aenter__.return_value = fake
        fake.generate.return_value = response
        with patch.object(ai_service, 'OllamaClient', return_value=fake), patch.dict(os.environ,
                {'AI_DEBUG_RAW_RESPONSE': 'false'}), self.assertLogs('uvicorn.error', 'INFO') as logs:
            with TestClient(create_app()) as client:
                result = client.post('/api/v1/generate', json={'keyword': '비밀 주제', 'count': 1})
        self.assertEqual(result.status_code, 200, result.text)
        records = [json.loads(line.split('AI_DIAG ', 1)[1]) for line in logs.output if 'AI_DIAG ' in line]
        self.assertEqual(records[0]['task'], 'generation')
        self.assertEqual(records[-1]['http_status'], 200)
        self.assertTrue(any(record.get('output_tokens') == 15 for record in records))
        serialized = json.dumps(records, ensure_ascii=False)
        for text in ['비밀 주제', '비밀 결과', '비밀 설명']:
            self.assertNotIn(text, serialized)
