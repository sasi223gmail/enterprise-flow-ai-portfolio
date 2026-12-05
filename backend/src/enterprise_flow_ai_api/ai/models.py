from dataclasses import dataclass
from enum import StrEnum


class EmbeddingTaskType(StrEnum):
    """Supported retrieval embedding task types."""

    RETRIEVAL_DOCUMENT = "RETRIEVAL_DOCUMENT"
    RETRIEVAL_QUERY = "RETRIEVAL_QUERY"


@dataclass(frozen=True, slots=True)
class EmbeddingRequest:
    text: str
    task_type: EmbeddingTaskType


@dataclass(frozen=True, slots=True)
class EmbeddingResponse:
    values: tuple[float, ...]
    provider: str
    model: str
    dimensions: int

@dataclass(frozen=True, slots=True)
class AIRequest:
    prompt: str
    system_instruction: str | None = None


@dataclass(frozen=True, slots=True)
class AIResponse:
    text: str
    provider: str
    model: str
