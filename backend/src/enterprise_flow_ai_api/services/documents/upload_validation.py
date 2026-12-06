"""Bounded validation helpers for the initial MQT PDF intake format."""

from dataclasses import dataclass
from hashlib import sha256
from typing import BinaryIO

PDF_MEDIA_TYPE = "application/pdf"
PDF_HEADER = b"%PDF-"
DEFAULT_MAX_UPLOAD_BYTES = 25 * 1024 * 1024
_READ_SIZE = 64 * 1024


class DocumentUploadValidationError(ValueError):
    """The uploaded document violates intake validation rules."""


@dataclass(frozen=True, slots=True)
class ValidatedDocumentUpload:
    """Validated PDF bytes and server-computed integrity metadata."""

    content: bytes
    media_type: str
    size_bytes: int
    sha256: str


def validate_pdf_upload(
    content: BinaryIO,
    *,
    declared_media_type: str | None,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> ValidatedDocumentUpload:
    """Read a PDF within a strict byte limit and compute its SHA-256.

    The helper intentionally buffers only up to max_upload_bytes + 1 bytes.
    Callers must persist the result to private storage and keep the database
    version in PENDING_SCAN until a real scanner returns CLEAN.
    """
    if max_upload_bytes <= 0:
        raise ValueError("Maximum upload size must be positive.")

    normalized_media_type = (declared_media_type or "").split(";", 1)[0].strip().lower()
    if normalized_media_type != PDF_MEDIA_TYPE:
        raise DocumentUploadValidationError(
            "Only application/pdf uploads are supported."
        )

    chunks: list[bytes] = []
    total_bytes = 0

    while True:
        remaining = max_upload_bytes + 1 - total_bytes
        if remaining <= 0:
            raise DocumentUploadValidationError(
                "The uploaded document exceeds the maximum allowed size."
            )

        chunk = content.read(min(_READ_SIZE, remaining))
        if not chunk:
            break
        if not isinstance(chunk, bytes):
            raise DocumentUploadValidationError(
                "The uploaded document stream must contain binary data."
            )
        if len(chunk) > remaining:
            raise DocumentUploadValidationError(
                "The uploaded document stream exceeded the requested read limit."
            )

        chunks.append(chunk)
        total_bytes += len(chunk)

        if total_bytes > max_upload_bytes:
            raise DocumentUploadValidationError(
                "The uploaded document exceeds the maximum allowed size."
            )

    payload = b"".join(chunks)
    if not payload:
        raise DocumentUploadValidationError("The uploaded document is empty.")

    # PDF readers permit a header near the beginning of the file. Search only
    # the first 1 KiB rather than trusting the client-supplied MIME type.
    if PDF_HEADER not in payload[:1024]:
        raise DocumentUploadValidationError(
            "The uploaded file does not have a valid PDF signature."
        )

    return ValidatedDocumentUpload(
        content=payload,
        media_type=PDF_MEDIA_TYPE,
        size_bytes=len(payload),
        sha256=sha256(payload).hexdigest(),
    )
