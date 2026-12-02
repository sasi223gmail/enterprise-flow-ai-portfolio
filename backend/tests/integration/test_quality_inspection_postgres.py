"""PostgreSQL integration tests for quality sample identity."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def test_postgres_quality_sample_number_uniqueness(
    db_session: Session,
) -> None:
    db_session.execute(
        text(
            """
            CREATE TEMPORARY TABLE business_object_references_probe
            (LIKE platform.business_object_references INCLUDING ALL)
            ON COMMIT DROP
            """
        )
    )

    organization_id = uuid4()
    other_organization_id = uuid4()
    sample_number = "SMP-BAT-2026-000125-001"

    def insert_reference(org_id, external_record_id):
        db_session.execute(
            text(
                """
                INSERT INTO business_object_references_probe (
                    id,
                    organization_id,
                    source_system_code,
                    object_type_code,
                    external_record_id
                )
                VALUES (
                    :id,
                    :organization_id,
                    'ENTERPRISE_FLOW_AI',
                    'QUALITY_INSPECTION',
                    :external_record_id
                )
                """
            ),
            {
                "id": str(uuid4()),
                "organization_id": str(org_id),
                "external_record_id": external_record_id,
            },
        )

    # First Sample Number succeeds.
    insert_reference(organization_id, sample_number)

    # Duplicate Sample Number within the same organization and object
    # type must violate the existing unique constraint.
    with pytest.raises(IntegrityError), db_session.begin_nested():
        insert_reference(organization_id, sample_number)

    # The same external identifier is permitted in another organization.
    insert_reference(other_organization_id, sample_number)
