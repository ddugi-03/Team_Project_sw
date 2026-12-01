import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from main import create_app
from app.schemas.idea import IdeaItem
from app.services import ai_service
from app.services.source_review import validate_findings
from app.core.exceptions import AIResponseParseException


def item(key, title=None, description='설명', parents=None):
    return dict(id=key, title=title or key, description=description, parent_ids=parents or [])


class OutputQualityTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, texts, **kwargs):
        fake = AsyncMock()
        fake.__aenter__.return_value = fake
        fake.generate.side_effect = [{'response': json.dumps({'ideas': [entry]}, ensure_ascii=False)} for entry in texts]
        with patch.object(ai_service, 'OllamaClient', return_value=fake), patch('app.core.ai_retry.asyncio.sleep', new_callable=AsyncMock):
            result = await ai_service._call_ollama('system', 'prompt', 'test', expected_count=1, **kwargs)
        return result, fake.generate.await_count

    async def test_language_violation_retries_in_the_shared_attempt_budget(self):
        result, attempts = await self.invoke([item('bad', description='편의점 食谱优惠'), item('good', description='레시피를 추천합니다.')])
        self.assertEqual(attempts, 2)
        self.assertEqual(result[0].description, '레시피를 추천합니다.')

    async def test_repeated_language_violation_stops_after_three_attempts(self):
        with self.assertRaises(AIResponseParseException):
            await self.invoke([item('bad', description='混入')] * 3)

    async def test_required_expression_in_tags_does_not_count(self):
        bad = {**item('bad', description='세탁 주기를 알려줍니다.'), 'tags': ['코디 추천']}
        good = item('good', description='코디 추천과 세탁 주기를 함께 관리합니다.')
        results, attempts = await self.invoke([bad, good], required_elements=['코디 추천', '세탁 주기'])
        self.assertEqual(attempts, 2)
        self.assertIn('코디 추천', results[0].description)


class SourceReviewTests(unittest.TestCase):
    def test_findings_require_all_sources_and_real_quotations(self):
        findings = [dict(source_id='a', status='reflected', evidence='코디 추천', reason='코디 기능을 설명합니다.'),
                    dict(source_id='b', status='missing', evidence='', reason='세탁 기능이 보이지 않습니다.')]
        self.assertEqual(len(validate_findings(json.dumps({'sources': findings}), ['a', 'b'], '코디 추천 앱')), 2)
        for bad in [findings[:1], [findings[0], findings[0]],
                    [{**findings[0], 'evidence': '없는 인용문'}, findings[1]],
                    [{**findings[0], 'evidence': ''}, findings[1]]]:
            with self.assertRaises(AIResponseParseException):
                validate_findings(json.dumps({'sources': bad}), ['a', 'b'], '코디 추천 앱')

    def test_review_route_returns_checked_judgement_without_mutating_cards(self):
        payload = dict(selected_ideas=[item('a'), item('b')], result=item('c', description='함께 작동합니다.', parents=['a','b']))
        body = dict(sources=[dict(source_id=key, status='unclear', evidence='', reason='판단 근거가 부족합니다.') for key in ['a','b']])
        fake = AsyncMock()
        fake.__aenter__.return_value = fake
        fake.generate.return_value = {'response': json.dumps(body)}
        with TestClient(create_app()) as client, patch('app.services.source_review.OllamaClient', return_value=fake):
            result = client.post('/api/v1/review', json=payload)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertTrue(result.json()['needs_human_review'])
            self.assertEqual(result.json()['result_id'], 'c')
            payload['result']['parent_ids'] = ['a', 'other']
            self.assertEqual(client.post('/api/v1/review', json=payload).status_code, 422)
            self.assertEqual(fake.generate.await_count, 1)

    def test_required_expressions_must_cover_exactly_all_parents(self):
        payload = dict(selected_ideas=[item('a'),item('b')], required_elements={'a':['코디 추천']})
        with TestClient(create_app()) as client, patch.object(ai_service, '_call_ollama', new_callable=AsyncMock) as call:
            for invalid in [{'a':['코디 추천']}, {'a':[' '],'b':['세탁']}, {'a':['가'*81],'b':['세탁']}]:
                payload['required_elements'] = invalid
                self.assertEqual(client.post('/api/v1/combine', json=payload).status_code, 422)
            call.assert_not_awaited()
