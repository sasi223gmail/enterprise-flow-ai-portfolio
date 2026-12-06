"""Tests for the document malware-scanning contract."""

from io import BytesIO

from enterprise_flow_ai_api.storage.scanning import (
    ScanVerdict,
    UnavailableMalwareScanner,
)


def test_unconfigured_scanner_never_marks_a_document_clean():
    result = UnavailableMalwareScanner().scan(BytesIO(b"%PDF-1.7"))

    assert result.verdict is ScanVerdict.UNAVAILABLE
    assert result.engine == "unconfigured"
    assert result.diagnostic_code == "SCANNER_NOT_CONFIGURED"
