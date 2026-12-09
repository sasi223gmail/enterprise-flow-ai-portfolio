"""Central catalogue of standard EnterpriseFlow AI permissions."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class PermissionDefinition:
    """Immutable definition of a standard application permission."""

    code: str
    name: str
    description: str

    def __post_init__(self) -> None:
        """Validate metadata against the identity permission model."""
        if not self.code or not self.code.strip():
            raise ValueError("Permission code must not be blank.")
        if len(self.code) > 150:
            raise ValueError("Permission code must not exceed 150 characters.")

        if not self.name or not self.name.strip():
            raise ValueError("Permission name must not be blank.")
        if len(self.name) > 150:
            raise ValueError("Permission name must not exceed 150 characters.")

        if not self.description or not self.description.strip():
            raise ValueError("Permission description must not be blank.")
        if len(self.description) > 500:
            raise ValueError("Permission description must not exceed 500 characters.")


def build_permission_index(
    definitions: Iterable[PermissionDefinition],
) -> Mapping[str, PermissionDefinition]:
    """Build an immutable permission lookup and reject duplicate codes."""
    index: dict[str, PermissionDefinition] = {}

    for definition in definitions:
        if definition.code in index:
            raise ValueError(f"Duplicate permission code: {definition.code}")
        index[definition.code] = definition

    return MappingProxyType(index)


ORGANIZATIONS_READ = PermissionDefinition(
    code="organizations.read",
    name="Read organization",
    description=(
        "Read details of the organization associated with the "
        "authenticated user's active membership."
    ),
)

QUALITY_INSPECTIONS_CREATE = PermissionDefinition(
    code="quality.inspections.create",
    name="Create quality inspection",
    description="Start a physical quality inspection sample for an eligible production batch.",
)

QUALITY_INSPECTION_MEASUREMENTS_RECORD = PermissionDefinition(
    code="quality.inspections.measurements.record",
    name="Record inspection measurement",
    description="Record a measurement against an in-progress quality inspection.",
)

QUALITY_CUSTOMERS_READ = PermissionDefinition(
    code="quality.customers.read",
    name="Read quality customer catalogue",
    description=("Read active customer names and codes for the authenticated organization; "
                 "does not grant access to inspection or sample records."),
)

QUALITY_INSPECTIONS_READ = PermissionDefinition(
    code="quality.inspections.read",
    name="Read quality inspection",
    description="Read a quality inspection and its recorded measurement results.",
)

QUALITY_DISPOSITIONS_PROPOSE = PermissionDefinition(
    code="quality.dispositions.propose",
    name="Propose quality disposition",
    description=(
        "Propose a formal disposition for a nonconformance and submit "
        "it for independent human approval."
    ),
)

QUALITY_DISPOSITIONS_APPROVE = PermissionDefinition(
    code="quality.dispositions.approve",
    name="Approve quality disposition",
    description=(
        "Approve or reject a pending quality disposition assigned to "
        "the authenticated organization member."
    ),
)

QUALITY_DISPOSITIONS_READ = PermissionDefinition(
    code="quality.dispositions.read",
    name="Read quality disposition",
    description=(
        "Read quality dispositions, their evidence snapshots, and "
        "approval outcomes within the authenticated organization."
    ),
)

DOCUMENTS_RAG_APPROVE = PermissionDefinition(
    code="documents.rag.approve",
    name="Approve document for RAG retrieval",
    description=(
        "Approve an eligible, chunked MQT quality document version "
        "for retrieval by the AI system."
    ),
)

DOCUMENTS_RAG_REVOKE = PermissionDefinition(
    code="documents.rag.revoke",
    name="Revoke document RAG retrieval approval",
    description=(
        "Revoke a previously approved MQT quality document version "
        "from AI retrieval."
    ),
)

DOCUMENTS_RAG_RETRIEVE = PermissionDefinition(
    code="documents.rag.retrieve",
    name="Retrieve approved quality documents",
    description=(
        "Search approved MQT quality-document chunks within the "
        "authenticated organization and authorized facility scope."
    ),
)

PERMISSION_CATALOGUE = (
    ORGANIZATIONS_READ,
    QUALITY_INSPECTIONS_CREATE,
    QUALITY_INSPECTION_MEASUREMENTS_RECORD,
    QUALITY_INSPECTIONS_READ,
    QUALITY_CUSTOMERS_READ,
    QUALITY_DISPOSITIONS_PROPOSE,
    QUALITY_DISPOSITIONS_APPROVE,
    QUALITY_DISPOSITIONS_READ,
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_REVOKE,
    DOCUMENTS_RAG_RETRIEVE,
)

PERMISSIONS_BY_CODE = build_permission_index(PERMISSION_CATALOGUE)


def get_permission_definition(
    permission_code: str,
) -> PermissionDefinition | None:
    """Return a standard permission definition by its code."""
    return PERMISSIONS_BY_CODE.get(permission_code)
