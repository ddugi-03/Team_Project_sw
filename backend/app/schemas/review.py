from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.idea import IdeaItem


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    selected_ideas: list[IdeaItem] = Field(min_length=2, max_length=6)
    result: IdeaItem

    @model_validator(mode='after')
    def check_sources(self):
        ids = [idea.id for idea in self.selected_ideas]
        if len(set(ids)) != len(ids) or any(not key.strip() for key in ids):
            raise ValueError('서로 다른 원본 ID가 필요합니다.')
        if len(self.result.parent_ids) != len(ids) or set(self.result.parent_ids) != set(ids):
            raise ValueError('결과의 직접 부모와 점검할 원본이 일치해야 합니다.')
        return self


class SourceFinding(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_id: str
    status: Literal['reflected', 'missing', 'unclear']
    evidence: str = Field(max_length=4000)
    reason: str = Field(min_length=1, max_length=1000)


class ReviewResponse(BaseModel):
    result_id: str
    model: str
    needs_human_review: Literal[True] = True
    sources: list[SourceFinding]
