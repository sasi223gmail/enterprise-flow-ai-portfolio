"""Tests for bounded PDF upload validation."""

import hashlib
from io import BytesIO

import pytest

from enterprise_flow_ai_api.services.documents.upload_validation import (
    DocumentUploadValidationError,
    validate_pdf_upload,
)


PDF = b"%PDF-1.7\n% synthetic test fixture\n"


def test_valid_pdf_returns_server_computed_integrity_metadata():
    result = validate_pdf_upload(
        BytesIO(PDF),
        declared_media_type="application/pdf",
    )

    assert result.content == PDF
    assert result.media_type == "application/pdf"
    assert result.size_bytes == len(PDF)
    assert result.sha256 == hashlib.sha256(PDF).hexdigest()


def test_pdf_header_may_appear_within_first_1024_bytes():
    payload = b" " * 100 + PDF

    result = validate_pdf_upload(
        BytesIO(payload),
        declared_media_type="application/pdf",
    )

    assert result.content == payload


@pytest.mark.parametrize(
    ("payload", "media_type", "message"),
    [
        (b"", "application/pdf", "empty"),
        (b"not a pdf", "application/pdf", "signature"),
        (PDF, "text/plain", "Only application/pdf"),
        (PDF, None, "Only application/pdf"),
    ],
)
def test_invalid_uploads_are_rejected(payload, media_type, message):
    with pytest.raises(DocumentUploadValidationError, match=message):
        validate_pdf_upload(
            BytesIO(payload),
            declared_media_type=media_type,
        )


def test_upload_over_limit_is_rejected_without_reading_unbounded_content():
    with pytest.raises(DocumentUploadValidationError, match="maximum"):
        validate_pdf_upload(
            BytesIO(PDF + b"x" * 100),
            declared_media_type="application/pdf",
            max_upload_bytes=len(PDF) + 10,
        )


def test_non_binary_stream_is_rejected():
    class TextStream:
        def read(self, size=-1):
            return "not bytes"

    with pytest.raises(DocumentUploadValidationError, match="binary"):
        validate_pdf_upload(
            TextStream(),
            declared_media_type="application/pdf",
        )


def test_non_positive_limit_is_rejected():
    with pytest.raises(ValueError, match="positive"):
        validate_pdf_upload(
            BytesIO(PDF),
            declared_media_type="application/pdf",
            max_upload_bytes=0,
        )



def test_stream_that_ignores_read_limit_is_rejected():
    class OversizedStream:
        def read(self, size=-1):
            return PDF + b"x" * 1000

    with pytest.raises(DocumentUploadValidationError, match="read limit"):
        validate_pdf_upload(
            OversizedStream(),
            declared_media_type="application/pdf",
            max_upload_bytes=len(PDF) + 5,
        )
