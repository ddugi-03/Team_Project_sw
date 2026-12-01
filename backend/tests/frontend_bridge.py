"""Frontend contract check helper: real FastAPI schemas/routes, mocked AI only."""
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.schemas.idea import IdeaItem
from main import create_app
from app.api.v1.endpoints.similarity import get_embedding_provider
from app.schemas.review import ReviewResponse, SourceFinding

class TestEmbeddingProvider:
    model = 'mock-embedding'
    namespace = ('frontend-contract',)

    async def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]

payload = json.load(sys.stdin)
results = [
    IdeaItem(title="학습 도우미", description="학습 일정을 관리합니다.", tags=["학습"]),
    IdeaItem(title="집중 타이머", description="집중 시간을 관리합니다.", tags=["집중"]),
]
async def mock_review(request):
    return ReviewResponse(result_id=request.result.id, model='mock-review', sources=[
        SourceFinding(source_id=idea.id, status='unclear', evidence='', reason='계약 검사입니다.')
        for idea in request.selected_ideas])

with patch("app.services.ai_service._call_ollama", new_callable=AsyncMock, return_value=results), \
        patch('app.api.v1.endpoints.review.review_sources', side_effect=mock_review):
    application = create_app()
    application.dependency_overrides[get_embedding_provider] = lambda: TestEmbeddingProvider()
    with TestClient(application) as client:
        response = client.request(payload.get('method', 'POST').upper(), payload['url'], json=payload.get('body'), headers=payload.get('headers', {}))
print(json.dumps({"status": response.status_code, "data": response.json() if response.content else None}, ensure_ascii=False))
