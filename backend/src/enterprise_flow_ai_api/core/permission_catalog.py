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

QUALITY_INSPECTIONS_READ = PermissionDefinition(
    code="quality.inspections.read",
    name="Read quality inspection",
    description="Read a quality inspection and its recorded measurement results.",
)

PERMISSION_CATALOGUE = (
    ORGANIZATIONS_READ,
    QUALITY_INSPECTIONS_CREATE,
    QUALITY_INSPECTION_MEASUREMENTS_RECORD,
    QUALITY_INSPECTIONS_READ,
)

PERMISSIONS_BY_CODE = build_permission_index(PERMISSION_CATALOGUE)


def get_permission_definition(
    permission_code: str,
) -> PermissionDefinition | None:
    """Return a standard permission definition by its code."""
    return PERMISSIONS_BY_CODE.get(permission_code)
