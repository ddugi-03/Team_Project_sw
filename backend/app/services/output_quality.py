"""Deterministic output constraints; these are not semantic quality guarantees."""
import re
import unicodedata

from app.core.exceptions import AIResponseParseException, RecombinationSimilarityException

FOREIGN_SCRIPT = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af\u3040-\u30ff\uff66-\uff9f]')
DANGLING_ENDING = re.compile(r'(?:[가-힣]{2,}(?:을|를|의|에서|으로)|(?:방식|방법)에|하여|하며|하고|해서|하도록|면서|으며|있고|위해|통해|그리고|하지만|또는|때문에|함께)$')


def require_complete_descriptions(ideas):
    """Catch explicit Korean dangling endings; this is not a grammar guarantee."""
    for idea in ideas:
        text = idea.description.strip()
        ending = text.rstrip(' .!?。\"\'”’)]}')
        if text.endswith(('...', '…')) or DANGLING_ENDING.search(ending) or text.count('(') > text.count(')'):
            raise AIResponseParseException('아이디어 설명이 문장 중간에서 끊겼습니다. 핵심만 짧게 정리하여 완결된 문장으로 다시 작성해 주세요.')


def require_korean_output(ideas):
    for idea in ideas:
        if FOREIGN_SCRIPT.search(' '.join([idea.title, idea.description, *idea.tags])):
            raise AIResponseParseException('한국어 출력 조건을 벗어난 한자·일본어 문자가 포함되어 있습니다.')


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def require_elements(ideas, elements):
    for idea in ideas:
        text = normalized(idea.title + '\n' + idea.description)
        if any(normalized(element) not in text for element in elements):
            raise AIResponseParseException('사용자가 지정한 필수 표현이 결과 제목·설명에서 누락되었습니다.')


def require_distinct_output(ideas, previous):
    """Reject copied descriptions, ignoring spacing and punctuation; not semantic similarity."""
    def key(text):
        return ''.join(char for char in normalized(text) if char.isalnum())
    seen = {key(idea.description) for idea in previous if key(idea.description)}
    for idea in ideas:
        description = key(idea.description)
        if description in seen:
            raise RecombinationSimilarityException('기존 카드와 같은 설명이 반복되어 추가하지 않았습니다. 새로운 대상이나 작동 방식을 더 구체적으로 지정해 주세요.')
        seen.add(description)
