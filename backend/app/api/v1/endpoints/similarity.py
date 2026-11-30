"""Independent similarity inspection; never changes generated cards or boards."""
import os
from typing import Literal

import httpx
from fastapi import APIRouter, Depends
from pydantic import Field, model_validator

from app.schemas.board import BoardModel, BoardIdea
from app.services.embedding_text import format_embedding_text, EMBEDDING_FORMAT_VERSION
from app.services.similarity import VectorCache, compare_vectors

router = APIRouter(tags=["similarity"])
cache = VectorCache()


class SimilarityRequest(BoardModel):
    target: BoardIdea
    candidates: list[BoardIdea] = Field(max_length=500)
    threshold: float = Field(ge=-1, le=1, allow_inf_nan=False,
                             description="AI 파트가 평가 후 정한 기준. 확률이 아닙니다.")
    top_k: int = Field(default=3, ge=1, le=5)

    @model_validator(mode="after")
    def validate_cards(self):
        if len(self.target.parent_ids) < 2:
            raise ValueError("비교 대상은 조합 결과여야 합니다.")
        ids = [idea.id for idea in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("비교 후보의 ID가 중복됩니다.")
        return self


class SimilarityMatch(BoardModel):
    idea_id: str
    score: float
    is_similar: bool


class SimilarityResponse(BoardModel):
    target_id: str
    status: Literal["checked", "no_candidates", "unavailable"]
    model: str | None = None
    threshold: float
    compared_count: int = 0
    matches: list[SimilarityMatch] = Field(default_factory=list)
    error_code: str | None = None


class OllamaEmbeddings:
    def __init__(self, model, base_url):
        self.model = model
        self.base_url = base_url.rstrip('/')
        self.namespace = ("ollama", self.base_url, model, EMBEDDING_FORMAT_VERSION)

    async def embed(self, texts):
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(self.base_url + '/api/embed', json={
                "model": self.model, "input": texts, "truncate": False,
            })
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError("Invalid embedding response")
            return body.get("embeddings")


def get_embedding_provider():
    model = os.getenv('EMBEDDING_MODEL', '').strip()
    if not model:
        return None
    return OllamaEmbeddings(model, os.getenv('EMBEDDING_BASE_URL',
                             os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')))


@router.post('/similarity', response_model=SimilarityResponse, response_model_exclude_none=True)
async def similarity(request: SimilarityRequest, provider=Depends(get_embedding_provider)):
    excluded = {request.target.id, *request.target.parent_ids}
    candidates = [idea for idea in request.candidates
                  if idea.id not in excluded and len(idea.parent_ids) >= 2]
    base = dict(target_id=request.target.id, threshold=request.threshold)
    if not candidates:
        return SimilarityResponse(**base, status='no_candidates')
    if provider is None:
        return SimilarityResponse(**base, status='unavailable', error_code='EMBEDDING_NOT_CONFIGURED')
    texts = [format_embedding_text(idea.title, idea.description) for idea in [request.target, *candidates]]
    try:
        scores = await compare_vectors(texts, provider, cache)
    except (httpx.HTTPError, ValueError, TypeError, OverflowError):
        return SimilarityResponse(**base, status='unavailable', model=provider.model,
                                  error_code='EMBEDDING_FAILED')
    matches = [SimilarityMatch(idea_id=idea.id, score=score, is_similar=score >= request.threshold)
               for idea, score in zip(candidates, scores)]
    matches.sort(key=lambda match: (-match.score, match.idea_id))
    return SimilarityResponse(**base, status='checked', model=provider.model,
                              compared_count=len(candidates), matches=matches[:request.top_k])
