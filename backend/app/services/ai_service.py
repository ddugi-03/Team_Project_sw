import os
import uuid
from typing import List, Dict, Any, Optional
from app.clients.ollama import OllamaClient
from app.schemas.idea import IdeaItem
from app.core.exceptions import parse_and_validate_ai_json, AIResponseParseException, OllamaConnectionException, RecombinationConditionException, RecombinationSimilarityException

from app.core.ai_retry import retry_ai, AITimeoutException, AIModelServerException
from app.core import ai_diagnostics as diag
from app.services.output_quality import require_korean_output, require_elements, require_distinct_output, require_complete_descriptions, require_short_tags
from app.services.recombination_guard import require_recombination_conditions, require_condition_terms, excluded_terms


# Compatibility exports for existing AI-part imports.
from app.services.embedding_text import (
    EMBEDDING_MODEL_NAME, EMBEDDING_MAX_CHARS, format_embedding_text,
)

MODEL_NAME = "qwen2.5:7b"


def demo_mode() -> bool:
    return os.getenv("OLLAMA_DEMO_MODE", "").lower() in {"1", "true", "yes"}


DEMO_SYSTEM_PROMPT = """한국어 아이디어를 JSON으로만 답하세요.
각 아이디어는 title, description, tags 필드를 가집니다. tags는 서로 다른 짧은 명사 3개(각 2~8자, 두 단어 이하)입니다. 긴 문장을 태그로 쓰거나 단어를 자르지 마세요.
제목은 15자, 설명은 60~100자 내외의 완결된 한두 문장으로 쓰세요. 문장 중간에 끊지 말고 '합니다.'로 끝내세요.
사용자의 조건을 우선하여 구체적인 제품·서비스·운영 방식을 제안하세요. 앱을 제외하라는 조건이면 앱을 제안하지 마세요. 전문용어 나열과 부연 설명은 쓰지 마세요."""


def demo_response_schema(count: int | None) -> dict:
    return {
        "type": "object", "required": ["ideas"], "additionalProperties": False,
        "properties": {"ideas": {
            "type": "array", "minItems": count or 1, "maxItems": count or 10,
            "items": {
                "type": "object", "required": ["title", "description", "tags"],
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string", "minLength": 1, "maxLength": 30},
                    "description": {"type": "string", "minLength": 1, "maxLength": 240},
                    "tags": {"type": "array", "minItems": 3, "maxItems": 3,
                             "items": {"type": "string", "minLength": 1, "maxLength": 32}},
                },
            },
        }},
    }


# [AI-1 & AI-2 확정] 공통 System Prompt: JSON 규격 강제 및 외국어 혼용 차단
COMMON_SYSTEM_PROMPT = """당신은 한국의 IT 및 비즈니스 아이디어 브레인스토밍 전문가입니다.
사용자의 요청에 따라 독창적이고 실현 가능한 아이디어를 도출하며, 반드시 아래 규칙을 엄격히 준수하여 순수 JSON 객체로만 응답하세요.

[절대 규칙]
1. 언어 제한: 모든 텍스트는 오직 자연스러운 '순수 한국어'로만 작성하세요. 중국어(한자), 일본어, 불필요한 영단어를 절대 섞지 마세요.
2. 출력 형식: 인사말, 마크다운 코드 블록(```json 등), 부연 설명 없이 오직 중괄호({ })로 시작하고 끝나는 유효한 JSON만 출력하세요.
3. 스키마 고정: 최상위 키는 반드시 "ideas" 배열이어야 하며, 배열 안의 각 객체는 반드시 "title", "description", "tags" 3개의 키만 가져야 합니다. (임의로 다른 키를 추가하거나 누락하지 마세요.)
4. 태그 규칙: "tags"는 '#' 기호가 없는 핵심 한국어 명사 키워드 3개로 구성된 문자열 배열(["키워드1", "키워드2", "키워드3"])로 작성하세요."""

COMMON_SYSTEM_PROMPT += '\n태그는 서로 다른 짧은 명사로 각각 2~8자, 두 단어 이하로 쓰세요. 설명 문장을 넣거나 단어를 자르지 마세요.'

# Qwen2.5 최적화 파라미터
OPTIMIZED_OPTIONS = {
    "temperature": 0.7,
    "top_p": 0.9,
    "repeat_penalty": 1.1,
    "num_ctx": 4096,
    "num_predict": 800,
}


async def _call_ollama(
    system_prompt: str, 
    user_prompt: str, 
    task_name: str,
    temperature: Optional[float] = None,
    expected_count: int | None = None,
    required_elements: list[str] | None = None,
    avoid_ideas: list[IdeaItem] | None = None,
    recombination_condition: str | None = None,
    originals: list[IdeaItem] | None = None,
    condition_terms: dict | None = None,
) -> List[IdeaItem]:
    """
    Ollama API 공통 호출, 응답 속도(Latency) 측정 및 JSON 파싱 검증 헬퍼 함수
    """
    generation_settings = {}
    if demo_mode():
        system_prompt = DEMO_SYSTEM_PROMPT
        generation_settings["think"] = False
    
    request_options = dict(OPTIMIZED_OPTIONS)
    request_options['num_predict'] = max(request_options['num_predict'], min(4096, (expected_count or 3) * 320))
    if temperature is not None:
        request_options["temperature"] = temperature
    if recombination_condition:
        request_options['num_ctx'] = 4096

    model = os.getenv("OLLAMA_MODEL", "qwen3:1.7b" if demo_mode() else MODEL_NAME)
    # Qwen3's reasoning can exhaust the answer budget in normal mode as well.
    if model.rsplit('/', 1)[-1].split(':', 1)[0] == 'qwen3':
        generation_settings['think'] = False
    token = diag.begin("generation" if task_name.startswith("아이디어 생성") else "combination", model, demo_mode(), expected_count)
    status, error_code = 500, "INTERNAL_ERROR"
    retry_feedback = ""
    try:
        # Conditional recombination performs generation AND a second review call.
        # Keep its HTTP/attempt budgets below the frontend's 240-second deadline.
        async with OllamaClient(timeout=120.0 if recombination_condition else 60.0) as client:
            async def request_ai_text() -> str:
                nonlocal retry_feedback
                try:
                    data = await client.generate(
                        model=model,
                        prompt=user_prompt + retry_feedback,
                        system=system_prompt,
                        format=demo_response_schema(expected_count),
                        options=request_options,
                        **generation_settings,
                    )
                except ValueError as e:
                    raise AIResponseParseException("Ollama HTTP 응답 JSON 형식이 올바르지 않습니다.") from e
                diag.record_response(data)
                if not isinstance(data, dict):
                    raise AIResponseParseException("Ollama 응답이 객체가 아닙니다.")
                if data.get('done_reason') == 'length':
                    request_options['num_predict'] = min(4096, request_options['num_predict'] + 400)
                    retry_feedback = '\n[재시도] 직전 응답이 출력 한도에 도달했습니다. 개수와 필수 조건은 유지하고 설명을 짧은 완결 문장으로 다시 작성하세요.\n'
                    raise AIResponseParseException('AI 출력 한도에 도달하여 미완성일 수 있는 결과를 추가하지 않았습니다.')
                raw_response = data.get("response")
                if not isinstance(raw_response, str):
                    raise AIResponseParseException("Ollama 응답의 response 필드가 문자열이 아닙니다.")
                if recombination_condition:
                    items = parse_and_validate_ai_json(raw_response)
                    try:
                        require_korean_output(items)
                        require_short_tags(items)
                        require_complete_descriptions(items)
                        require_elements(items, required_elements or [])
                        require_condition_terms(items, (condition_terms or {}).get('include'), (condition_terms or {}).get('exclude'))
                        require_distinct_output(items, avoid_ideas or [])
                        if expected_count is not None and len(items) != expected_count:
                            raise AIResponseParseException('요청한 개수와 응답 개수가 다릅니다.')
                        await require_recombination_conditions(client, model, items, avoid_ideas or [], recombination_condition, originals or [])
                    except AIResponseParseException as exc:
                        retry_feedback = f'\n[재시도 실패 이유] {exc.message[:400]}\n새 조건: {recombination_condition}\n제목만 바꾸지 말고 조건을 충족하는 대상·작동 방법을 설명에 작성하세요.\n'
                        raise
                return raw_response

            def validate(raw):
                nonlocal retry_feedback
                items = parse_and_validate_ai_json(raw)
                require_korean_output(items)
                try:
                    require_short_tags(items)
                except AIResponseParseException as exc:
                    retry_feedback = f'\n[태그 재시도] {exc.message}\n제목·설명과 필수 조건은 유지하고 태그를 짧은 핵심 명사로 작성하세요.\n'
                    raise
                try:
                    require_complete_descriptions(items)
                except AIResponseParseException as exc:
                    retry_feedback = f'\n[재시도] {exc.message}\n개수와 필수 조건을 유지하고 설명은 100자 내외로 간결하게 마무리하세요.\n'
                    raise
                require_elements(items, required_elements or [])
                require_condition_terms(items, (condition_terms or {}).get('include'), (condition_terms or {}).get('exclude'))
                if avoid_ideas:
                    try:
                        require_distinct_output(items, avoid_ideas)
                    except AIResponseParseException:
                        retry_feedback = '\n[재시도] 직전 응답은 기존 설명을 반복하여 거절되었습니다. 제목만 바꾸지 말고 새 사용 상황에 맞춰 대상·작동 방법·혜택을 바꾸세요.\n'
                        raise
                if expected_count is not None and len(items) != expected_count:
                    raise AIResponseParseException("요청한 아이디어 개수와 응답 개수가 다릅니다.")
                return items
            ideas = await retry_ai(request_ai_text, validate, **(
                {'call_timeout': 220.0, 'total_timeout': 225.0}
                if recombination_condition else {}))

        status, error_code = 200, None
        return ideas
    except AITimeoutException:
        status, error_code = 504, "AI_TIMEOUT"
        raise
    except AIModelServerException:
        status, error_code = 503, "AI_SERVER_ERROR"
        raise
    except OllamaConnectionException:
        status, error_code = 503, "OLLAMA_CONNECTION_ERROR"
        raise
    except RecombinationConditionException as exc:
        status, error_code = 502, 'RECOMBINATION_TOO_SIMILAR' if isinstance(exc, RecombinationSimilarityException) else 'RECOMBINATION_CONDITION_NOT_MET'
        raise
    except AIResponseParseException:
        status, error_code = 502, "AI_PARSE_ERROR"
        raise
    except (ValueError, AttributeError, TypeError) as exc:
        status, error_code = 502, "AI_PARSE_ERROR"
        raise AIResponseParseException("Ollama 응답 형식이 올바르지 않습니다.") from exc
    finally:
        diag.end(token, status, error_code)


async def generate_ideas_service(
    topic: str,
    count: int = 3,
    category: str = "일반",
    creativity_level: float = 0.7
) -> List[IdeaItem]:
    """
    [AI 1] 주제를 받아 Ollama AI를 통해 아이디어를 생성하고 Pydantic 객체 리스트로 반환
    """
    user_prompt = f"""사용자가 입력한 핵심 주제 '{topic}'와 직접적으로 깊게 연관된 실용적이고 창의적인 아이디어 {count}개를 생성하세요.

[입력 조건]
- 핵심 주제(키워드): {topic}
- 적용 분야(카테고리): {category}
- 생성 개수: 정확히 {count}개

[연관성 극대화 규칙]
1. 주제 밀착: 모든 아이디어는 반드시 '{topic}'의 실제 특징, 활용 상황, 또는 사용자가 '{topic}'을 이용할 때 겪는 불편함을 직접 해결하는 내용이어야 합니다. (주제와 동떨어진 뜬구름 잡는 기술 나열 금지)
2. 관점 다각화: {count}개의 아이디어는 각각 다른 접근(예: 제품/기능 혁신, 맞춤형 서비스, 새로운 소비 경험 등)으로 겹치지 않게 도출하세요.
3. title: '{topic}'과의 연관성이 즉시 드러나는 직관적인 제목 (20자 이내)
4. description: '{topic}'을 어떻게 새롭게 활용하거나 개선하는지 핵심만 1~2문장(공백 포함 70자 이내)으로 간결하게 작성
5. tags: '{topic}' 및 해당 아이디어와 직접 연관된 핵심 한국어 명사 키워드 3개

[출력 JSON 형식]
{{
  "ideas": [
    {{
      "title": "{topic} 관련 구체적 아이디어 제목",
      "description": "핵심 기능과 사용자 혜택을 담은 간결한 설명입니다.",
      "tags": ["연관키워드1", "연관키워드2", "연관키워드3"]
    }}
  ]
}}"""

    if demo_mode():
        user_prompt = f"주제: {topic}\n분야: {category}\n서로 다른 아이디어를 정확히 {count}개 생성하세요."

    return await _call_ollama(
        COMMON_SYSTEM_PROMPT, 
        user_prompt, 
        f"아이디어 생성({topic}, {count}개)",
        temperature=creativity_level,
        expected_count=count,
    )
    

async def combine_ideas_service(
    selected_ideas: List[IdeaItem],
    direction: str = "두 아이디어의 장점을 결합하여 새로운 서비스 구상",
    count: int = 2,
    overlap_point: Optional[str] = None,
    new_situation: Optional[str] = None,
    required_elements: dict[str, list[str]] | None = None,
    avoid_ideas: list[IdeaItem] | None = None,
    must_include: list[str] | None = None,
    must_avoid: list[str] | None = None,
) -> List[IdeaItem]:
    """
    [AI 2] 선택된 2개 이상의 아이디어를 문제·대상·방법 관점으로 결합 (유사 후보 발생 시 다른 방향 재조합 지원)
    """
    selected_ideas = [IdeaItem.model_validate(idea) for idea in selected_ideas]
    if len(selected_ideas) < 2 or len({idea.id for idea in selected_ideas}) != len(selected_ideas):
        raise ValueError("서로 다른 아이디어를 두 개 이상 선택해 주세요.")
    
    parent_ids = [idea.id for idea in selected_ideas]
    ideas_formatted = "\n".join(
        [
            f"- 원본 {idx + 1}: [{idea.title}] {idea.description} (키워드: {', '.join(idea.tags)})"
            for idx, idea in enumerate(selected_ideas)
        ]
    )

    # 유사 후보가 나왔을 때 '다른 방향(재조합)' 요청 시 붙는 조건
    recombine_rule = ""
    if overlap_point or new_situation:
        recombine_rule = f"""
[다른 방향 재조합 필수 조건]
- 피해야 할 겹치는 요소: {overlap_point or '기존 결과와 동일한 기능 방식'}
- 새롭게 설정할 사용 상황: {new_situation or '기존과 전혀 다른 사용 환경 및 활용 시점'}
- 위 겹치는 요소를 반복하지 말고, 새로운 사용 상황에서 모든 원본 요소가 함께 작동하도록 전환하세요."""

    user_prompt = f"""아래에 제시된 원본 아이디어들의 구조를 분석하고, 모든 원본의 핵심 요소가 함께 작동하는 새로운 융합 아이디어 {count}개를 도출하세요.

[결합할 원본 아이디어 목록]
{ideas_formatted}

[융합 방향성 및 요구사항]
- 기본 방향: {direction}
- 필수 생성 개수: 정확히 {count}개
{recombine_rule}

[단계별 결합 규칙]
1. 요소 분리 분석: 각 원본의 ① 해결하려는 문제, ② 핵심 대상(타깃), ③ 작동 방법을 각각 구분하여 파악하세요.
2. 양쪽 요소 결합: 한쪽 아이디어만 중심이 되거나 'A와 B를 함께 제공한다'는 식의 단순 나열을 금지합니다. 모든 원본의 핵심 요소가 맞물려 작동해야 합니다.
3. title: 융합된 작동 방식이 드러나는 직관적인 제목 (20자 이내 권장)
4. description: 원본 1과 원본 2의 어떤 요소(문제·대상·방법)가 어떻게 결합되어 사용자에게 어떤 새로운 혜택을 주는지 2~3문장(공백 포함 80~130자 내외)으로 구체적으로 설명하세요. (단순히 "잘 결합했습니다" 같은 자평 문구 금지)
5. tags: 융합된 아이디어를 대표하는 핵심 한국어 명사 키워드 정확히 3개

[출력 JSON 형식]
{{
  "ideas": [
    {{
      "title": "융합된 시너지 아이디어 제목",
      "description": "원본 1의 핵심 문제 해결 방식과 원본 2의 타깃 맞춤형 보상 구조를 결합한 서비스입니다. 사용자가 특정 상황에서 행동하면 즉시 맞춤형 혜택을 제공합니다.",
      "tags": ["핵심키워드1", "핵심키워드2", "핵심키워드3"]
    }}
  ]
}}"""

    if demo_mode():
        ideas_formatted = "\n".join(
            f"{idx + 1}. {idea.title}: {idea.description}" for idx, idea in enumerate(selected_ideas)
        )
        user_prompt = (
            f"다음 아이디어들의 요소를 모두 결합한 새 아이디어를 정확히 {count}개 만드세요.\n"
            f"{ideas_formatted}\n방향: {direction}"
        )
        if overlap_point or new_situation:
            user_prompt += f"\n제외할 중복: {overlap_point or '기존 방식'} / 새 상황: {new_situation or '다른 사용 환경'}"

    required_phrases = [phrase for phrases in (required_elements or {}).values() for phrase in phrases]
    include, exclude = must_include or [], excluded_terms(new_situation, must_avoid)
    if any(''.join(blocked.casefold().split()) in ''.join(term.casefold().split()) for term in include for blocked in exclude):
        raise RecombinationConditionException('필수 표현과 제외 조건이 충돌합니다. 조건을 수정해 주세요.')
    if include:
        user_prompt += '\n[반드시 제목·설명에 포함할 표현] ' + ', '.join(include)
    if exclude:
        user_prompt += '\n[결과에서 제외할 표현·방식] ' + ', '.join(exclude)
    if new_situation:
        user_prompt += f'\n[최우선 변경 조건] {new_situation}\n이 조건이 결과 설명에서 구체적인 대상과 작동 방법으로 드러나야 합니다. 기존 설명을 복사하거나 제목만 바꾸지 마세요.'
    user_prompt += '\n[결합 방식] 다음 중 하나를 사용하세요: A의 문제를 B의 방법으로 해결 / B의 문제를 A의 방법으로 해결 / 원본들의 핵심 요소를 활용한 새로운 작동 방식. 첫 원본이 A, 둘째가 B입니다. 태그만 나열하지 말고 설명에서 문제와 해결 방법이 어떻게 연결되는지 드러내세요.'
    if avoid_ideas:
        user_prompt += '\n[반복 금지 결과]\n' + '\n'.join(f'- {idea.title}: {idea.description}' for idea in avoid_ideas)
    if required_phrases:
        user_prompt += "\n다음 원본별 필수 표현을 결과마다 제목 또는 설명에 그대로 포함하고, 각 기능이 함께 작동하는 방식을 설명하세요:\n" + str(required_elements)

    results = await _call_ollama(
        COMMON_SYSTEM_PROMPT, 
        user_prompt, 
        f"아이디어 조합({len(selected_ideas)}개 결합 -> {count}개 생성)", 
        expected_count=count,
        **({"required_elements": required_phrases} if required_phrases else {}),
        **({"avoid_ideas": avoid_ideas} if avoid_ideas else {}),
        **({"recombination_condition": new_situation, "originals": selected_ideas} if new_situation else {}),
        **({"condition_terms": {'include': include, 'exclude': exclude}} if include or exclude else {}),
    )
    
    return [
        idea.model_copy(update={"id": str(uuid.uuid4()), "parent_ids": list(parent_ids)})
        for idea in results
    ]
