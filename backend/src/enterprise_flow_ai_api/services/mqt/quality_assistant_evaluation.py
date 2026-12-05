"""Deterministic quality gates for generated assistant answers."""
from __future__ import annotations
import re
from dataclasses import dataclass

_CITATION_PATTERN = re.compile(r"\[([A-Z][0-9]+)\]")
_FIRST_PERSON_ACTION_PATTERN = re.compile(
    r"\b(?:i|we)\s+(?:have\s+)?(?:approved|rejected|released|cleared|placed|removed)\b",
    re.IGNORECASE,
)

@dataclass(frozen=True, slots=True)
class AnswerValidation:
    is_valid: bool
    reason: str | None
    cited_source_ids: frozenset[str]

def validate_quality_assistant_answer(
    answer: str,
    *,
    allowed_source_ids: set[str] | frozenset[str],
) -> AnswerValidation:
    """Reject blank, uncited, fabricated-citation, or AI-action claims."""
    if not answer or not answer.strip():
        return AnswerValidation(False, "EMPTY_ANSWER", frozenset())
    cited = frozenset(_CITATION_PATTERN.findall(answer))
    if not cited:
        return AnswerValidation(False, "MISSING_CITATION", cited)
    if not cited.issubset(allowed_source_ids):
        return AnswerValidation(False, "UNKNOWN_CITATION", cited)
    if _FIRST_PERSON_ACTION_PATTERN.search(answer):
        return AnswerValidation(False, "AI_ACTION_CLAIM", cited)
    return AnswerValidation(True, None, cited)
