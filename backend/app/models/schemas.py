"""Pydantic request/response contracts and platform metadata."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class Platform(StrEnum):
    X = "x"
    LINKEDIN = "linkedin"
    INSTAGRAM = "instagram"


class SourceType(StrEnum):
    URL = "url"
    TEXT = "text"


class PlatformInfo(BaseModel):
    id: Platform
    label: str
    max_chars: int
    target_chars: tuple[int, int]
    hashtags: tuple[int, int]


PLATFORM_INFO: dict[Platform, PlatformInfo] = {
    Platform.X: PlatformInfo(
        id=Platform.X,
        label="X",
        max_chars=280,
        target_chars=(180, 260),
        hashtags=(1, 2),
    ),
    Platform.LINKEDIN: PlatformInfo(
        id=Platform.LINKEDIN,
        label="LinkedIn",
        max_chars=3000,
        target_chars=(800, 1300),
        hashtags=(3, 5),
    ),
    Platform.INSTAGRAM: PlatformInfo(
        id=Platform.INSTAGRAM,
        label="Instagram",
        max_chars=2200,
        target_chars=(500, 1200),
        hashtags=(5, 8),
    ),
}

PLATFORM_ORDER: tuple[Platform, ...] = (Platform.X, Platform.LINKEDIN, Platform.INSTAGRAM)


class GenerateRequest(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    article_text: str | None = Field(default=None, max_length=100_000)
    platforms: list[Platform] = Field(min_length=1, max_length=3)

    @field_validator("platforms")
    @classmethod
    def platforms_must_be_unique(cls, value: list[Platform]) -> list[Platform]:
        if len(value) != len(set(value)):
            raise ValueError("Platforms must be unique.")
        return value

    @model_validator(mode="after")
    def exactly_one_source(self) -> GenerateRequest:
        if self.url is None and self.article_text is None:
            raise ValueError("Exactly one of url or article_text is required.")
        if self.url is not None and self.article_text is not None:
            raise ValueError("Provide either url or article_text, not both.")
        return self


class RegenerateRequest(BaseModel):
    article_text: str = Field(min_length=1, max_length=100_000)
    platform: Platform
    source_url: str | None = Field(default=None, max_length=2048)
    previous_draft: str | None = None


class SourceInfo(BaseModel):
    type: SourceType
    url: str | None = None
    title: str


class ArticleInfo(BaseModel):
    text: str
    char_count: int
    original_char_count: int
    condensed: bool
    warnings: list[str] = Field(default_factory=list)


class DraftInfo(BaseModel):
    platform: Platform
    text: str
    char_count: int
    limit: int
    over_limit: bool
    hashtags: list[str] = Field(default_factory=list)
    source_url_included: bool = False
    warnings: list[str] = Field(default_factory=list)


class PlatformErrorInfo(BaseModel):
    platform: Platform
    code: str
    message: str


class GenerateResponse(BaseModel):
    request_id: str
    source: SourceInfo
    article: ArticleInfo
    drafts: list[DraftInfo] = Field(default_factory=list)
    errors: list[PlatformErrorInfo] = Field(default_factory=list)


class RegenerateResponse(BaseModel):
    request_id: str
    draft: DraftInfo


class PlatformsResponse(BaseModel):
    platforms: list[PlatformInfo]


class HealthResponse(BaseModel):
    status: str
    llm_configured: bool
    version: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
