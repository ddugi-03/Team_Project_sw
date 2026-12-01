"""Deterministic output constraints; these are not semantic quality guarantees."""
import re
import unicodedata

from app.core.exceptions import AIResponseParseException

FOREIGN_SCRIPT = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af\u3040-\u30ff\uff66-\uff9f]')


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
