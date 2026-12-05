"""Deterministic citation validation integration tests."""
import pytest

from enterprise_flow_ai_api.services.mqt.quality_assistant_evaluation import (
    validate_quality_assistant_answer,
)


@pytest.mark.parametrize(
    ("answer", "allowed", "valid", "reason"),
    [
        ("The inspection failed [I1].", {"I1"}, True, None),
        ("The requirement is in [D1].", {"I1", "D1"}, True, None),
        ("The answer cites [D9].", {"I1", "D1"}, False, "UNKNOWN_CITATION"),
        ("The answer has no citation.", {"I1"}, False, "MISSING_CITATION"),
    ],
)
def test_orchestration_answer_citations_are_allow_listed(
    answer: str,
    allowed: set[str],
    valid: bool,
    reason: str | None,
) -> None:
    result = validate_quality_assistant_answer(
        answer,
        allowed_source_ids=allowed,
    )
    assert result.is_valid is valid
    assert result.reason == reason
