"""
Pydantic models for input validation, Gemini response parsing,
and inter-module data transfer.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator, HttpUrl


# ─── Enums ───────────────────────────────────────────────────────────────────

class FitCategory(str, Enum):
    STRONG_FIT = "strong_fit"
    POSSIBLE_FIT = "possible_fit"
    WEAK_FIT = "weak_fit"
    UNKNOWN = "unknown"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ProcessingStatus(str, Enum):
    PENDING = "pending"
    SCRAPED = "scraped"
    SCORED = "scored"
    EMAIL_DRAFTED = "email_drafted"
    FAILED = "failed"


# ─── Input ───────────────────────────────────────────────────────────────────

class CompanyInput(BaseModel):
    """One row from the companies CSV."""
    name: str = Field(..., min_length=1, description="Company name")
    website: Optional[str] = Field(None, description="Company website URL")
    description: str = Field("", description="Short company description")

    @field_validator("website", mode="before")
    @classmethod
    def normalise_website(cls, v: Optional[str]) -> Optional[str]:
        if not v or str(v).strip() == "" or str(v).lower() == "nan":
            return None
        v = str(v).strip()
        if not v.startswith(("http://", "https://")):
            v = "https://" + v
        return v

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return str(v).strip()


# ─── Gemini response ────────────────────────────────────────────────────────

class GeminiAnalysis(BaseModel):
    """
    Exact schema that Gemini must return.
    Pydantic validates & coerces the raw JSON.
    """
    industry: str = Field(..., description="Primary industry classification")
    fit: str = Field(
        ...,
        description="Fit category: strong_fit | possible_fit | weak_fit",
    )
    score: int = Field(
        ..., ge=0, le=10,
        description="Fit score 0-10",
    )
    evidence: list[str] = Field(
        default_factory=list,
        description="Bullet-pointed evidence from scraped content",
    )
    missing_info: list[str] = Field(
        default_factory=list,
        description="Signals the agent could not verify",
    )
    confidence: str = Field(
        ...,
        description="Confidence level: high | medium | low",
    )
    reasoning: str = Field(
        ...,
        description="One-paragraph reasoning for the score",
    )

    @field_validator("fit", mode="before")
    @classmethod
    def normalise_fit(cls, v: str) -> str:
        v = str(v).strip().lower().replace(" ", "_")
        allowed = {"strong_fit", "possible_fit", "weak_fit"}
        return v if v in allowed else "weak_fit"

    @field_validator("confidence", mode="before")
    @classmethod
    def normalise_confidence(cls, v: str) -> str:
        v = str(v).strip().lower()
        allowed = {"high", "medium", "low"}
        return v if v in allowed else "low"


# ─── Internal DTOs ───────────────────────────────────────────────────────────

class CompanyRecord(BaseModel):
    """Full company record as stored in SQLite."""
    id: Optional[int] = None
    name: str
    website: Optional[str] = None
    description: str = ""
    scraped_text: Optional[str] = None
    industry: Optional[str] = None
    fit: str = FitCategory.UNKNOWN.value
    score: int = 0
    evidence: str = "[]"
    missing_info: str = "[]"
    confidence: str = "low"
    reasoning: str = ""
    email_draft: str = ""
    review_status: str = ReviewStatus.PENDING.value
    processing_status: str = ProcessingStatus.PENDING.value
    error_message: str = ""
