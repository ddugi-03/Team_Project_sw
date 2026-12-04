import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from main import create_app
from app.schemas.idea import IdeaItem
from app.services import ai_service
from app.services.source_review import validate_findings
from app.core.exceptions import AIResponseParseException
from app.services import recombination_guard


def item(key, title=None, description='설명', parents=None):
    return dict(id=key, title=title or key, description=description, parent_ids=parents or [])


class OutputQualityTests(unittest.IsolatedAsyncioTestCase):
    async def test_truncated_long_duplicate_and_sentence_like_tags_retry(self):
        for tags in [['자전거 활용 태양광 충전 시', '교육', '환경'], ['태양광 충전 시', '교육', '환경'],
                     ['태양광', ' 태양광 ', '환경'], ['#환경', '교육', '에너지']]:
            with self.subTest(tags=tags):
                results, attempts = await self.invoke([
                    {**item('bad', description='환경 교육을 제공합니다.'), 'tags': tags},
                    {**item('good', description='환경 교육을 제공합니다.'), 'tags': ['태양광', '체험 수업', '환경 교육']},
                ])
                self.assertEqual(attempts, 2)
                self.assertEqual(results[0].tags, ['태양광', '체험 수업', '환경 교육'])

    async def test_valid_short_tags_containing_si_are_preserved(self):
        tags = ['도시', '전시', '충전 시설']
        results, attempts = await self.invoke([{**item('good', description='충전 시설을 제공합니다.'), 'tags': tags}])
        self.assertEqual(attempts, 1)
        self.assertEqual(results[0].tags, tags)

    async def test_dangling_explanation_retries_without_adding_a_period_to_the_fragment(self):
        good = '초등학생이 자전거와 태양광 패널로 전기를 만들어 보며 에너지 절약을 배우는 체험 수업을 제공합니다.'
        for ending in ['녹지 공간 확장을 촉진하는 방식을', '녹지 공간 확장을 촉진하는 방식을.', '에너지 절약을 배우면서', '태양광 패널을 설치하여', '수업을 제공합니다...']:
            with self.subTest(ending=ending):
                results, attempts = await self.invoke([item('bad', description=ending), item('good', description=good)])
                self.assertEqual(attempts, 2)
                self.assertEqual(results[0].description, good)

    async def test_repeated_incomplete_descriptions_stop_in_existing_retry_budget(self):
        with self.assertRaises(AIResponseParseException):
            await self.invoke([item('bad', description='체험 수업을 진행하는 방식을')] * 3)

    async def test_valid_json_still_retries_when_upstream_reports_length_limit(self):
        raw = json.dumps({'ideas': [item('good', description='에너지 절약을 배우는 수업을 제공합니다.')]})
        fake = AsyncMock()
        fake.__aenter__.return_value = fake
        fake.generate.side_effect = [{'response': raw, 'done_reason': 'length'}, {'response': raw, 'done_reason': 'stop'}]
        with patch.object(ai_service, 'OllamaClient', return_value=fake), patch('app.core.ai_retry.asyncio.sleep', new_callable=AsyncMock):
            results = await ai_service._call_ollama('system', 'prompt', 'test', expected_count=1)
        self.assertEqual(len(results), 1)
        self.assertEqual(fake.generate.await_count, 2)
        self.assertIn('출력 한도', fake.generate.call_args_list[1].kwargs['prompt'])

    def test_explicit_terms_override_an_optimistic_model_judgement(self):
        bad = IdeaItem(**item('bad', description='앱에서 자전거 이용량과 태양광 발전량을 보여줍니다.'))
        good = IdeaItem(**item('good', description='학교 자전거 거치대에 태양광 충전 시설을 설치합니다.'))
        terms = recombination_guard.excluded_terms('앱 대신 학교 시설로 제안', [])
        self.assertEqual(terms, ['앱'])
        with self.assertRaises(AIResponseParseException):
            recombination_guard.require_condition_terms([bad], ['학교', '충전 시설'], terms)
        recombination_guard.require_condition_terms([good], ['학교', '충전시설'], terms)
        without = IdeaItem(**item('without', description='앱 없이 학교 충전 시설을 운영합니다.'))
        recombination_guard.require_condition_terms([without], ['학교'], terms)

    async def test_condition_violation_is_retried_without_trusting_a_reviewer(self):
        with self.assertRaises(AIResponseParseException):
            await self.invoke([item('bad', description='앱에서 사용량을 보여줍니다.')] * 3,
                recombination_condition='앱 대신 시설', condition_terms={'include': [], 'exclude': ['앱']})

    def checked_fixture(self):
        old = IdeaItem(**item('old', description='앱에서 자전거와 태양광 발전량을 함께 보여줍니다.'))
        new = IdeaItem(**item('new', description='학교 자전거 거치대에 태양광 패널을 설치하여 전기 자전거를 충전합니다.'))
        check = dict(index=0, condition_status='met', change_status='changed', combination_mode='a_problem_b_method',
                     evidence=new.description, reason='자전거의 전력 문제를 태양광으로 해결합니다.')
        return old, new, check

    def test_same_topic_can_pass_any_of_three_combination_modes_without_embedding_veto(self):
        old, new, check = self.checked_fixture()
        for mode in recombination_guard.MODES[:-1]:
            result = recombination_guard.validate_checks(json.dumps({'checks': [{**check, 'combination_mode': mode}]}), [new], [old])
            self.assertEqual(result[0]['combination_mode'], mode)

    def test_unmet_condition_paraphrase_unclear_and_invented_evidence_are_rejected(self):
        old, new, check = self.checked_fixture()
        for changes in [dict(condition_status='not_met'), dict(condition_status='unclear'), dict(change_status='paraphrase'),
                        dict(change_status='unclear'), dict(combination_mode='unclear'), dict(evidence='없는 인용'),
                        dict(evidence=''), dict(index=True)]:
            with self.subTest(changes=changes), self.assertRaises(AIResponseParseException):
                recombination_guard.validate_checks(json.dumps({'checks': [{**check, **changes}]}), [new], [old])
        with self.assertRaises(AIResponseParseException):
            recombination_guard.validate_checks(json.dumps({'checks': [check, check]}), [new, new], [old])

    async def test_failed_condition_retries_with_feedback_within_generation_budget(self):
        old, new, check = self.checked_fixture()
        fake = AsyncMock()
        fake.__aenter__.return_value = fake
        generated = {'response': json.dumps({'ideas': [new.model_dump()]})}
        fake.generate.side_effect = [generated, {'response': json.dumps({'checks': [{**check, 'condition_status': 'not_met'}]})},
                                     generated, {'response': json.dumps({'checks': [check]})}]
        with patch.object(ai_service, 'OllamaClient', return_value=fake), patch('app.core.ai_retry.asyncio.sleep', new_callable=AsyncMock):
            result = await ai_service._call_ollama('system', 'prompt', 'test', expected_count=1,
                avoid_ideas=[old], recombination_condition='앱 대신 학교 충전 시설', originals=[old, new])
        self.assertEqual(len(result), 1)
        self.assertEqual(fake.generate.await_count, 4)
        self.assertIn('[재시도 실패 이유]', fake.generate.call_args_list[2].kwargs['prompt'])
        self.assertIn('새 조건', fake.generate.call_args_list[2].kwargs['prompt'])

    async def test_recombination_rejects_copied_description_with_new_title(self):
        previous = IdeaItem(**item('old', description='교재를 교환합니다.'))
        results, attempts = await self.invoke([
            item('copy', title='새로운 제목', description='교재를  교환합니다!'),
            item('new', description='학교 도서관에 교재 교환대를 설치합니다.'),
        ], avoid_ideas=[previous])
        self.assertEqual(attempts, 2)
        self.assertIn('도서관', results[0].description)

    async def test_repeated_copied_results_are_not_returned(self):
        previous = IdeaItem(**item('old', description='교재를 교환합니다.'))
        with self.assertRaises(AIResponseParseException):
            await self.invoke([item('copy', description=previous.description)] * 3, avoid_ideas=[previous])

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
    def test_invalid_and_conflicting_condition_terms_are_rejected_before_ai(self):
        payload = dict(selected_ideas=[item('a'), item('b')])
        with TestClient(create_app()) as client, patch.object(ai_service, '_call_ollama', new_callable=AsyncMock) as call:
            for invalid in [dict(must_include=[' ']), dict(must_avoid=['가' * 81]), dict(must_include=['앱'], must_avoid=['앱'])]:
                self.assertEqual(client.post('/api/v1/combine', json={**payload, **invalid}).status_code, 422)
            call.assert_not_awaited()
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
