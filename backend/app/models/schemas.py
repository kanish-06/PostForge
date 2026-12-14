"""Pydantic request/response contracts and platform metadata."""

from __future__ import annotations

from enum import StrEnum
from typing import Any
from urllib.parse import urlsplit

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SOURCE_URL_ERROR = "source_url must be a normal http:// or https:// URL."


def validated_source_url(value: str | None) -> str | None:
    """Validate a source link syntactically without resolving or fetching it."""

    if value is None:
        return None

    candidate = value.strip()
    if not candidate:
        raise ValueError(SOURCE_URL_ERROR)
    if any(ord(char) < 32 or ord(char) == 127 for char in candidate) or "\\" in candidate:
        raise ValueError(SOURCE_URL_ERROR)
    if any(char.isspace() for char in candidate):
        raise ValueError(SOURCE_URL_ERROR)

    try:
        parsed = urlsplit(candidate)
    except ValueError as exc:
        raise ValueError(SOURCE_URL_ERROR) from exc

    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError(SOURCE_URL_ERROR)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(SOURCE_URL_ERROR)

    return candidate


DEFAULT_BANNED_WORDS: list[str] = [
    "delve",
    "game-changer",
    "unlock",
    "leverage",
    "seamless",
    "elevate",
    "in today's fast-paced world",
]

VOICE_PROFILE_MAX_TOTAL_CHARS = 4000
VOICE_SAMPLES_MIN = 1
VOICE_SAMPLES_MAX = 5
VOICE_SAMPLES_MAX_TOTAL_CHARS = 10_000


def _trimmed_string_list(values: list[str]) -> list[str]:
    cleaned = [value.strip() for value in values]
    if any(not value for value in cleaned):
        raise ValueError("List items must not be empty.")
    return cleaned


def validated_banned_words(values: list[str]) -> list[str]:
    """Trim, drop empties, and dedupe banned terms case-insensitively."""

    seen: set[str] = set()
    cleaned: list[str] = []
    for value in values:
        term = " ".join(value.split())
        key = term.lower()
        if term and key not in seen:
            seen.add(key)
            cleaned.append(term)
    return cleaned


def validated_your_take(value: str | None) -> str | None:
    """Trim the optional opinion text; whitespace-only counts as absent."""

    if value is None:
        return None
    candidate = value.strip()
    return candidate or None


class Platform(StrEnum):
    X = "x"
    LINKEDIN = "linkedin"
    INSTAGRAM = "instagram"


class SourceType(StrEnum):
    URL = "url"
    TEXT = "text"


class Tone(StrEnum):
    NEUTRAL = "neutral"
    CASUAL = "casual"
    PROFESSIONAL = "professional"
    STORY = "story"
    OPINIONATED = "opinionated"


class PointOfView(StrEnum):
    SUMMARY = "summary"
    OWN = "own"
    SHARED = "shared"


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


class VoiceProfile(BaseModel):
    """Compact style-only voice profile. Strict: no extra keys, tight sizes."""

    model_config = ConfigDict(extra="forbid")

    tone: Annotated[str, Field(min_length=1, max_length=120)]
    sentence_length: Annotated[str, Field(min_length=1, max_length=80)]
    formatting_habits: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=80)]], Field(max_length=6)
    ]
    emoji_use: Annotated[str, Field(min_length=1, max_length=120)]
    hashtag_use: Annotated[str, Field(min_length=1, max_length=120)]
    typical_openings: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=60)]], Field(max_length=5)
    ]
    typical_endings: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=60)]], Field(max_length=5)
    ]
    favoured_words: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=40)]], Field(max_length=8)
    ]

    @field_validator("tone", "sentence_length", "emoji_use", "hashtag_use", mode="before")
    @classmethod
    def _trim_scalars(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator(
        "formatting_habits", "typical_openings", "typical_endings", "favoured_words", mode="before"
    )
    @classmethod
    def _trim_list_items(cls, value: object) -> object:
        if isinstance(value, list):
            return _trimmed_string_list([v for v in value if isinstance(v, str)]) if all(
                isinstance(v, str) for v in value
            ) else value
        return value

    @model_validator(mode="after")
    def _total_size_within_limit(self) -> VoiceProfile:
        total = len(self.tone) + len(self.sentence_length) + len(self.emoji_use) + len(self.hashtag_use)
        for items in (
            self.formatting_habits,
            self.typical_openings,
            self.typical_endings,
            self.favoured_words,
        ):
            total += sum(len(item) for item in items)
        if total > VOICE_PROFILE_MAX_TOTAL_CHARS:
            raise ValueError("Voice profile is too large.")
        return self


class VoiceProfileRequest(BaseModel):
    """Samples used once to derive a voice profile; nothing is stored."""

    model_config = ConfigDict(extra="forbid")

    samples: Annotated[list[str], Field(min_length=VOICE_SAMPLES_MIN, max_length=VOICE_SAMPLES_MAX)]
    confirmed_wrote_samples: bool

    @model_validator(mode="after")
    def _validate_samples(self) -> VoiceProfileRequest:
        cleaned = [sample.strip() for sample in self.samples]
        if any(not sample for sample in cleaned):
            raise ValueError("Each sample must not be empty.")
        if sum(len(sample) for sample in cleaned) > VOICE_SAMPLES_MAX_TOTAL_CHARS:
            raise ValueError("Samples exceed 10,000 characters in total.")
        if not self.confirmed_wrote_samples:
            raise ValueError("Confirm that you wrote these samples yourself.")
        object.__setattr__(self, "samples", cleaned)
        return self


class GenerateRequest(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    article_text: str | None = Field(default=None, max_length=100_000)
    source_url: str | None = Field(default=None, max_length=2048)
    platforms: list[Platform] = Field(min_length=1, max_length=3)
    tone: Tone = Tone.NEUTRAL
    point_of_view: PointOfView = PointOfView.SUMMARY
    your_take: str | None = Field(default=None, max_length=500)
    voice_profile: VoiceProfile | None = None
    banned_words: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        default_factory=lambda: list(DEFAULT_BANNED_WORDS), max_length=50
    )

    @field_validator("banned_words", mode="before")
    @classmethod
    def _clean_banned(cls, value: object) -> object:
        return validated_banned_words(value) if isinstance(value, list) else value

    @field_validator("your_take")
    @classmethod
    def your_take_must_be_trimmed(cls, value: str | None) -> str | None:
        return validated_your_take(value)

    @field_validator("source_url")
    @classmethod
    def source_url_must_be_http(cls, value: str | None) -> str | None:
        return validated_source_url(value)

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
        if self.url is not None and self.source_url is not None:
            raise ValueError("source_url can only be used with article_text.")
        return self


class RegenerateRequest(BaseModel):
    article_text: str = Field(min_length=1, max_length=100_000)
    platform: Platform
    source_url: str | None = Field(default=None, max_length=2048)
    previous_draft: str | None = None
    tone: Tone = Tone.NEUTRAL
    point_of_view: PointOfView = PointOfView.SUMMARY
    your_take: str | None = Field(default=None, max_length=500)
    voice_profile: VoiceProfile | None = None
    banned_words: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        default_factory=lambda: list(DEFAULT_BANNED_WORDS), max_length=50
    )

    @field_validator("banned_words", mode="before")
    @classmethod
    def _clean_banned(cls, value: object) -> object:
        return validated_banned_words(value) if isinstance(value, list) else value

    @field_validator("your_take")
    @classmethod
    def your_take_must_be_trimmed(cls, value: str | None) -> str | None:
        return validated_your_take(value)

    @field_validator("source_url")
    @classmethod
    def source_url_must_be_http(cls, value: str | None) -> str | None:
        return validated_source_url(value)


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


class VoiceProfileResponse(BaseModel):
    request_id: str
    voice_profile: VoiceProfile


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
