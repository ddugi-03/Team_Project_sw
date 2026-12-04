from typing import List, Optional, Literal
from pydantic import BaseModel, Field, field_validator, ConfigDict, model_validator
import uuid

# ==========================================
# 1. 요청 스키마 (Request)
# ==========================================

class IdeaGenerateRequest(BaseModel):
    keyword: str = Field(..., min_length=1, description="브레인스토밍 주제 또는 핵심 키워드", example="AI 기반 브레인스토밍")
    category: Optional[str] = Field(default="일반", description="아이디어 분야", example="IT/소프트웨어")
    count: int = Field(default=3, ge=1, le=10, description="생성할 아이디어 개수", example=3)
    creativity_level: float = Field(default=0.7, ge=0.0, le=1.0, description="창의성 수치 (Temperature)")

class IdeaCombineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_ideas: List["IdeaItem"] = Field(
        ..., 
        min_length=2, 
        description="조합할 기존 아이디어 객체 리스트 (최소 2개 이상 - ID뿐만 아니라 제목/설명을 AI에 넘기기 위함)"
    )
    direction: Optional[str] = Field(
        default="두 아이디어의 장점을 결합하여 새로운 서비스 구상", 
        description="조합 방향성 및 추가 요구조건"
    )

    required_elements: dict[str, list[str]] = Field(default_factory=dict, max_length=6)

    @model_validator(mode="after")
    def check_required_elements(self):
        if self.required_elements:
            if set(self.required_elements) != {idea.id for idea in self.selected_ideas}:
                raise ValueError("필수 표현은 모든 원본 ID에 하나 이상 지정해 주세요.")
            for key, phrases in self.required_elements.items():
                if not 1 <= len(phrases) <= 3 or any(not phrase.strip() or len(phrase) > 80 for phrase in phrases):
                    raise ValueError("원본별 필수 표현은 1~3개, 각각 1~80자로 지정해 주세요.")
                self.required_elements[key] = [phrase.strip() for phrase in phrases]
        return self

    overlap_point: Optional[str] = Field(default=None, max_length=2000)
    avoid_ideas: List["IdeaItem"] = Field(default_factory=list, max_length=20)
    must_include: List[str] = Field(default_factory=list, max_length=10)
    must_avoid: List[str] = Field(default_factory=list, max_length=10)

    @field_validator('must_include', 'must_avoid')
    @classmethod
    def validate_condition_terms(cls, values):
        if any(not value.strip() or len(value) > 80 for value in values):
            raise ValueError('필수·제외 표현은 각각 1~80자로 입력해 주세요.')
        return list(dict.fromkeys(value.strip() for value in values))

    @model_validator(mode='after')
    def no_conflicting_terms(self):
        included = {''.join(value.casefold().split()) for value in self.must_include}
        excluded = {''.join(value.casefold().split()) for value in self.must_avoid}
        if included & excluded:
            raise ValueError('같은 표현을 필수와 제외에 동시에 지정할 수 없습니다.')
        return self
    new_situation: Optional[str] = Field(default=None, max_length=2000)
    count: int = Field(default=2, ge=1, le=5)

    @field_validator("selected_ideas", mode="before")
    @classmethod
    def require_existing_ids(cls, ideas):
        if isinstance(ideas, list) and any(
            isinstance(idea, dict) and not idea.get("id") for idea in ideas
        ):
            raise ValueError("선택한 아이디어의 원본 ID가 필요합니다.")
        return ideas

    @field_validator("selected_ideas")
    @classmethod
    def validate_selection(cls, ideas):
        ids = [idea.id for idea in ideas]
        if any(not idea.id.strip() or not idea.title.strip() or not idea.description.strip() for idea in ideas):
            raise ValueError("선택한 아이디어의 id, title, description은 비어 있을 수 없습니다.")
        if len(ids) != len(set(ids)):
            raise ValueError("서로 다른 아이디어를 선택해 주세요.")
        return ideas

# ==========================================
# 2. 핵심 엔티티 스키마 (Core Entity)
# ==========================================

class IdeaItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="아이디어 고유 식별자")
    title: str = Field(..., description="아이디어 제목")
    description: str = Field(..., description="아이디어 상세 설명")
    tags: List[str] = Field(default_factory=list, description="관련 태그")
    parent_ids: List[str] = Field(default_factory=list, description="조합 원본 ID 리스트 (Excalidraw 엣지 연결용)")

    @field_validator("title", "description")
    @classmethod
    def require_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("제목과 설명은 비어 있을 수 없습니다.")
        return value

# ==========================================
# 3. 응답 및 공통 에러 스키마 (Response)
# ==========================================

class IdeaResponse(BaseModel):
    status: Literal["success"] = "success"
    message: Optional[str] = Field(default=None, description="안내 메시지")
    ideas: List[IdeaItem] = Field(default_factory=list, description="아이디어 목록")

class ErrorResponse(BaseModel):
    status: Literal["error"] = "error"
    error_code: str = Field(..., description="에러 식별 코드 (예: AI_PARSE_ERROR, OLLAMA_TIMEOUT)")
    message: str = Field(..., description="사용자에게 보여줄 에러 메시지")
    detail: Optional[str] = Field(default=None, description="디버깅용 상세 에러 내역")
