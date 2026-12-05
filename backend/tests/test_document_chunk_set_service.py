from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.documents.document_chunk_set_service import (
    DocumentChunkSetConflictError,
    DocumentChunkSetNotFoundError,
    cancel_chunk_set,
    complete_chunk_set,
    fail_chunk_set,
    start_chunk_set_processing,
)


@pytest.fixture
def identifiers(chunk_set):
    return {
        "organization_id": chunk_set.organization_id,
        "chunk_set_id": uuid4(),
    }

@pytest.fixture
def chunk_set():
    return SimpleNamespace(
        organization_id=uuid4(),
        document_id=uuid4(),
        document_version_id=uuid4(),
        extraction_id=uuid4(),
        status="PENDING",
        chunk_count=0,
        completed_at=None,
        error_code=None,
        facility_id=None,
        error_message=None,
    )

@pytest.fixture
def db(chunk_set):
    session = MagicMock()
    session.scalar.return_value = chunk_set
    return session


def test_start_processing_transitions_pending_to_processing(
    db, chunk_set, identifiers
):
    db.scalar.side_effect = [chunk_set, object()]

    result = start_chunk_set_processing(db, **identifiers)

    assert result is chunk_set
    assert chunk_set.status == "PROCESSING"
    db.flush.assert_called_once()
    assert db.scalar.call_count == 2

def test_start_processing_rejects_non_pending_state(
    db, chunk_set, identifiers
):
    chunk_set.status = "CHUNKED"

    with pytest.raises(DocumentChunkSetConflictError):
        start_chunk_set_processing(db, **identifiers)

    db.flush.assert_not_called()


def test_missing_chunk_set_raises_not_found(db, identifiers):
    db.scalar.return_value = None

    with pytest.raises(DocumentChunkSetNotFoundError):
        start_chunk_set_processing(db, **identifiers)


def test_complete_requires_persisted_chunks(db, chunk_set, identifiers):
    chunk_set.status = "PROCESSING"
    db.scalar.side_effect = [chunk_set, 0]

    with pytest.raises(DocumentChunkSetConflictError):
        complete_chunk_set(db, **identifiers)

    assert chunk_set.status == "PROCESSING"
    db.flush.assert_not_called()


def test_complete_records_persisted_chunk_count(
    db, chunk_set, identifiers
):
    chunk_set.status = "PROCESSING"
    db.scalar.side_effect = [chunk_set, 3]

    result = complete_chunk_set(db, **identifiers)

    assert result is chunk_set
    assert chunk_set.status == "CHUNKED"
    assert chunk_set.chunk_count == 3
    assert chunk_set.completed_at is not None
    db.flush.assert_called_once()


def test_fail_requires_error_code(db, identifiers):
    with pytest.raises(DocumentChunkSetConflictError):
        fail_chunk_set(
            db,
            **identifiers,
            error_code=" ",
        )

    db.flush.assert_not_called()


def test_fail_records_error_details(db, chunk_set, identifiers):
    chunk_set.status = "PROCESSING"

    result = fail_chunk_set(
        db,
        **identifiers,
        error_code="EMBEDDING_FAILED",
        error_message="Provider request failed.",
    )

    assert result is chunk_set
    assert chunk_set.status == "FAILED"
    assert chunk_set.error_code == "EMBEDDING_FAILED"
    assert chunk_set.error_message == "Provider request failed."
    assert chunk_set.completed_at is not None
    db.flush.assert_called_once()


@pytest.mark.parametrize("initial_status", ["PENDING", "PROCESSING"])
def test_cancel_accepts_pending_or_processing(
    db, chunk_set, identifiers, initial_status
):
    chunk_set.status = initial_status

    result = cancel_chunk_set(db, **identifiers)

    assert result is chunk_set
    assert chunk_set.status == "CANCELLED"
    assert chunk_set.completed_at is not None
    db.flush.assert_called_once()


@pytest.mark.parametrize("terminal_status", ["CHUNKED", "FAILED", "CANCELLED"])
def test_cancel_rejects_terminal_states(
    db, chunk_set, identifiers, terminal_status
):
    chunk_set.status = terminal_status

    with pytest.raises(DocumentChunkSetConflictError):
        cancel_chunk_set(db, **identifiers)

def test_start_processing_requires_eligible_source(
    db, chunk_set, identifiers
):
    chunk_set.organization_id = identifiers["organization_id"]
    chunk_set.document_id = uuid4()
    chunk_set.document_version_id = uuid4()
    chunk_set.extraction_id = uuid4()

    eligible_version = SimpleNamespace(id=chunk_set.document_version_id)
    db.scalar.side_effect = [chunk_set, eligible_version]

    result = start_chunk_set_processing(db, **identifiers)

    assert result is chunk_set
    assert chunk_set.status == "PROCESSING"
    assert db.scalar.call_count == 2
    db.flush.assert_called_once()


def test_start_processing_rejects_ineligible_source(
    db, chunk_set, identifiers
):
    db.scalar.side_effect = [chunk_set, None]

    with pytest.raises(DocumentChunkSetConflictError):
        start_chunk_set_processing(db, **identifiers)

    assert chunk_set.status == "PENDING"
    db.flush.assert_not_called()
    assert db.scalar.call_count == 2


def test_start_processing_checks_status_before_source_eligibility(
    db, chunk_set, identifiers
):
    chunk_set.status = "CHUNKED"

    with pytest.raises(DocumentChunkSetConflictError):
        start_chunk_set_processing(db, **identifiers)

    db.scalar.assert_called_once()
    db.flush.assert_not_called()


def test_source_eligibility_query_uses_row_lock(
    db, chunk_set, identifiers
):
    chunk_set.organization_id = identifiers["organization_id"]
    chunk_set.document_id = uuid4()
    chunk_set.document_version_id = uuid4()
    chunk_set.extraction_id = uuid4()
    db.scalar.side_effect = [chunk_set, None]

    with pytest.raises(DocumentChunkSetConflictError):
        start_chunk_set_processing(db, **identifiers)

    eligibility_statement = db.scalar.call_args_list[1].args[0]
    assert eligibility_statement._for_update_arg is not None
