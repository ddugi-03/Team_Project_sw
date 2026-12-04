from fastapi import APIRouter

from app.schemas.idea import IdeaCombineRequest, IdeaResponse
from app.services.ai_service import combine_ideas_service

router = APIRouter(tags=["combine"])


@router.post("/combine", response_model=IdeaResponse)
async def combine(request: IdeaCombineRequest) -> IdeaResponse:
    """BE-B 공식 스키마로 검증한 아이디어를 조합해 반환한다."""
    ideas = await combine_ideas_service(
        selected_ideas=request.selected_ideas,
        direction=(
            request.direction
            if request.direction is not None
            else IdeaCombineRequest.model_fields["direction"].default
        ),
        count=request.count,
        overlap_point=request.overlap_point,
        new_situation=request.new_situation,
        required_elements=request.required_elements,
        **({"avoid_ideas": request.avoid_ideas} if request.avoid_ideas else {}),
        **({"must_include": request.must_include} if request.must_include else {}),
        **({"must_avoid": request.must_avoid} if request.must_avoid else {}),
    )

    return IdeaResponse(
        status="success",
        message="아이디어 조합 완료",
        ideas=ideas,
    )
