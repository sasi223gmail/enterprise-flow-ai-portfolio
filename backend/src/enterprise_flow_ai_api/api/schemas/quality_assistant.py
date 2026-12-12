"""Typed Quality Team Assistant request and response contracts."""
from pydantic import BaseModel, ConfigDict, Field, field_validator


class QualityAssistantInvestigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sample_number: str = Field(min_length=1, max_length=255)
    question: str = Field(min_length=3, max_length=1200)
    @field_validator("sample_number", "question")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be blank.")
        return value

class QualityAssistantCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    source_type: str
    title: str
    document_version: int | None = None
    page_start: int | None = None
    page_end: int | None = None
    section_path: str | None = None
    chunk_ordinal: int | None = None

class QualityAssistantInvestigationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sample_number: str
    answer: str
    citations: list[QualityAssistantCitation]
    evidence_gaps: list[str]
    provider: str
    model: str
    trace_id: str
