"""接收独立于报告的产品建议。"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ...storage.repository import get_repository
from ._access import owner_key, viewer
from .errors import ApiError

router = APIRouter()


class ProductSuggestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    submission_id: UUID
    category: Literal["feature", "experience", "other"]
    content: str = Field(min_length=1, max_length=800)


@router.post("/api/v1/suggestions")
def submit_product_suggestion(req: ProductSuggestionRequest, request: Request) -> dict[str, str]:
    viewer(request)
    suggestion_id = str(req.submission_id)
    if not get_repository().add_product_suggestion(suggestion_id, owner_key(request), req.category, req.content):
        raise ApiError("FEEDBACK_CONFLICT", "该提交标识已使用，请重新提交。", 409)
    return {"id": suggestion_id}
