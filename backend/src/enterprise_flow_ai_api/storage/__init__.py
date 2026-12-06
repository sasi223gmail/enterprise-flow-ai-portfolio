"""Document storage interfaces, implementations, and scan contracts."""

from enterprise_flow_ai_api.storage.base import (
    DocumentStorage,
    StoredObject,
)
from enterprise_flow_ai_api.storage.local_filesystem import (
    LocalFilesystemStorage,
)
from enterprise_flow_ai_api.storage.scanning import (
    MalwareScanner,
    ScanResult,
    ScannerNotConfiguredError,
    ScanVerdict,
    UnavailableMalwareScanner,
)

__all__ = [
    "DocumentStorage",
    "LocalFilesystemStorage",
    "MalwareScanner",
    "ScanResult",
    "ScannerNotConfiguredError",
    "ScanVerdict",
    "StoredObject",
    "UnavailableMalwareScanner",
]
