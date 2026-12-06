"""Malware-scanning contract for private document intake.

A document is not eligible for extraction or RAG until a configured scanner
returns CLEAN for the exact uploaded bytes. Missing scanner integrations must
never be interpreted as a clean result.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import BinaryIO, Protocol


class ScanVerdict(StrEnum):
    """Explicit outcomes from a content-scanning provider."""

    CLEAN = "CLEAN"
    INFECTED = "INFECTED"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class ScanResult:
    """Outcome and non-sensitive diagnostic from scanning one object."""

    verdict: ScanVerdict
    engine: str
    signature_version: str | None = None
    diagnostic_code: str | None = None


class MalwareScanner(Protocol):
    """Provider-neutral scanner contract."""

    def scan(self, content: BinaryIO) -> ScanResult:
        """Scan the complete stream without modifying it.

        Implementations must rewind the stream before returning. Exceptions
        are treated as unavailable by callers and must fail closed.
        """
        ...


class ScannerNotConfiguredError(RuntimeError):
    """Raised when document intake has no configured scanner."""


class UnavailableMalwareScanner:
    """Safe default that refuses to claim uploaded content is clean."""

    def scan(self, content: BinaryIO) -> ScanResult:
        del content
        return ScanResult(
            verdict=ScanVerdict.UNAVAILABLE,
            engine="unconfigured",
            diagnostic_code="SCANNER_NOT_CONFIGURED",
        )
