from pydantic import BaseModel, ConfigDict, Field
from app.schemas.board import BoardDocument


class SavedBoardSummary(BaseModel):
    id: str
    topic: str
    revision: int
    created_at: str
    updated_at: str
    idea_count: int


class SavedBoard(SavedBoardSummary):
    document: BoardDocument


class SavedBoardList(BaseModel):
    items: list[SavedBoardSummary]
    total: int
    limit: int
    offset: int


class UpdateBoardRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_revision: int = Field(ge=1, strict=True)
    document: BoardDocument
