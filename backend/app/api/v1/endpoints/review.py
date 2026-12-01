from fastapi import APIRouter
from app.schemas.review import ReviewRequest, ReviewResponse
from app.services.source_review import review_sources

router = APIRouter(tags=['review'])


@router.post('/review', response_model=ReviewResponse)
async def review(request: ReviewRequest):
    return await review_sources(request)
