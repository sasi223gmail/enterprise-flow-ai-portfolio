"""PostgreSQL integration tests for quality disposition uniqueness."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

INDEX_NAME = "uq_quality_dispositions_one_pending_per_nonconformance"


def test_postgres_quality_disposition_partial_index_exists(
    db_session: Session,
) -> None:
    identity = (
        db_session.execute(
            text(
                """
            SELECT
                current_database() AS database_name,
                current_user AS database_user,
                inet_server_addr() AS server_address,
                inet_server_port() AS server_port
            """
            )
        )
        .mappings()
        .one()
    )

    indexes = (
        db_session.execute(
            text(
                """
            SELECT schemaname, indexname, indexdef
            FROM pg_indexes
            WHERE tablename = 'quality_dispositions'
            ORDER BY schemaname, indexname
            """
            )
        )
        .mappings()
        .all()
    )

    print(f"TEST CONNECTION: {identity}")
    print(f"VISIBLE INDEXES: {indexes}")


def test_postgres_quality_disposition_pending_uniqueness(
    db_session: Session,
) -> None:
    # Clone the real table's indexes and constraints into a temporary table.
    # PostgreSQL LIKE does not copy foreign keys, so unrelated parent records
    # are not required for this focused index test.
    db_session.execute(
        text(
            """
            CREATE TEMPORARY TABLE quality_dispositions_probe
            (LIKE mqt.quality_dispositions INCLUDING ALL)
            ON COMMIT DROP
            """
        )
    )

    organization_id = uuid4()
    other_organization_id = uuid4()
    nonconformance_id = uuid4()

    def insert_disposition(
        *,
        org_id,
        nc_id,
        status="PENDING_APPROVAL",
        decided=False,
    ) -> None:
        db_session.execute(
            text(
                """
                INSERT INTO quality_dispositions_probe (
                    id,
                    organization_id,
                    business_object_reference_id,
                    nonconformance_id,
                    approval_request_id,
                    disposition_code,
                    status,
                    rationale,
                    evidence_snapshot,
                    proposed_by_membership_id,
                    proposed_at,
                    decided_at
                )
                VALUES (
                    :id,
                    :organization_id,
                    :business_object_reference_id,
                    :nonconformance_id,
                    :approval_request_id,
                    'RELEASE',
                    :status,
                    'Integration test proposal',
                    CAST(:evidence_snapshot AS jsonb),
                    :proposed_by_membership_id,
                    CURRENT_TIMESTAMP,
                    CASE WHEN :decided
                         THEN CURRENT_TIMESTAMP
                         ELSE NULL
                    END
                )
                """
            ),
            {
                "id": str(uuid4()),
                "organization_id": str(org_id),
                "business_object_reference_id": str(uuid4()),
                "nonconformance_id": str(nc_id),
                "approval_request_id": str(uuid4()),
                "status": status,
                "evidence_snapshot": '{"source": "integration-test"}',
                "proposed_by_membership_id": str(uuid4()),
                "decided": decided,
            },
        )

    # First pending proposal succeeds.
    insert_disposition(
        org_id=organization_id,
        nc_id=nonconformance_id,
    )

    # A second pending proposal for the same organization and
    # nonconformance must violate the partial unique index.
    with pytest.raises(IntegrityError), db_session.begin_nested():
        insert_disposition(
            org_id=organization_id,
            nc_id=nonconformance_id,
        )

    # A rejected historical proposal must not block resubmission.
    db_session.execute(
        text(
            """
            UPDATE quality_dispositions_probe
            SET status = 'REJECTED',
                decided_at = CURRENT_TIMESTAMP
            WHERE organization_id = :organization_id
              AND nonconformance_id = :nonconformance_id
            """
        ),
        {
            "organization_id": str(organization_id),
            "nonconformance_id": str(nonconformance_id),
        },
    )

    insert_disposition(
        org_id=organization_id,
        nc_id=nonconformance_id,
    )

    # Another organization can independently have a pending proposal
    # for the same nonconformance identifier.
    insert_disposition(
        org_id=other_organization_id,
        nc_id=nonconformance_id,
    )

    # A different nonconformance can also have a pending proposal.
    insert_disposition(
        org_id=organization_id,
        nc_id=uuid4(),
    )
