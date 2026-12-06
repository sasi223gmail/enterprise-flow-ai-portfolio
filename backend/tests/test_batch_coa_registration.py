import pytest

from scripts.register_batch_coa import (
    validate_coa_document_type,
    validate_facility_scope,
)


@pytest.mark.parametrize("document_type", ["COA", "CERTIFICATE_OF_ANALYSIS", "coa"])
def test_accepts_coa_document_types(document_type):
    validate_coa_document_type(document_type)


@pytest.mark.parametrize("document_type", ["SPECIFICATION", "INVOICE", "QUALITY_MANUAL"])
def test_rejects_non_coa_document_types(document_type):
    with pytest.raises(ValueError, match="document must have type"):
        validate_coa_document_type(document_type)


def test_facility_scope_accepts_global_or_matching_facility():
    validate_facility_scope(None, "facility-a")
    validate_facility_scope("facility-a", "facility-a")


def test_facility_scope_rejects_different_facility():
    with pytest.raises(ValueError, match="does not match"):
        validate_facility_scope("facility-a", "facility-b")
