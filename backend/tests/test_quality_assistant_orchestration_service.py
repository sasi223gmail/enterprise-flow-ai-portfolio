"""Deterministic citation token parser tests."""
import pytest

from enterprise_flow_ai_api.services.mqt.quality_assistant_orchestration_service import (
    _CITATION_PATTERN,
)


@pytest.mark.parametrize(("answer", "expected"), [
    ("Moisture failed [I1].", {"I1"}),
    ("Requirement [D2].", {"D2"}),
    ("Evidence [I1] and [D1].", {"I1", "D1"}),
    ("No evidence was found.", set()),
])
def test_citation_parser_extracts_reference_tokens(answer: str, expected: set[str]) -> None:
    assert set(_CITATION_PATTERN.findall(answer)) == expected
