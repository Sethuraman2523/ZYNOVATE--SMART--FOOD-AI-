"""Shared response envelopes and pagination helpers."""

from typing import Generic, List, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated list response for the React frontend."""

    items: List[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    pages: int = Field(ge=0)


class MessageResponse(BaseModel):
    """Simple confirmation response."""

    message: str


class ErrorResponse(BaseModel):
    """Standardized error envelope."""

    error: str
    detail: str | list | dict
    status_code: int
    timestamp: str
