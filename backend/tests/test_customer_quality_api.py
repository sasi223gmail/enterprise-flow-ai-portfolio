"""API tests for standalone customer-aware MQT Quality Assistant."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import customer_quality as api
from enterprise_flow_ai_api.core.permission_catalog import DOCUMENTS_RAG_RETRIEVE
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app
from enterprise_flow_ai_api.services.documents.quality_rag_service import (
    QualityRAGAnswer,
)


@pytest.fixture
def db():
    return SimpleNamespace(
        commit=Mock(), rollback=Mock(), scalars=Mock(), scalar=Mock()
    )


@pytest.fixture
def principal():
    return SimpleNamespace(
        organization=SimpleNamespace(id=uuid4()), membership=SimpleNamespace(id=uuid4())
    )


@pytest.fixture(autouse=True)
def default_quality_scope(monkeypatch):
    monkeypatch.setattr(
        api, "resolve_authorized_facility_scope", Mock(return_value=None)
    )


@pytest.fixture
def client(db, principal):
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_principal] = lambda: principal
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_standalone_assistant_works_without_sample_number(
    client, db, principal, monkeypatch
):
    chunk_set_id = uuid4()
    citation = SimpleNamespace(
        source_id="S1",
        document_id=uuid4(),
        document_title="Northstar Quality Standard",
        document_version=2,
        chunk_id=uuid4(),
        chunk_set_id=chunk_set_id,
        page_start=4,
        page_end=4,
        section_path="4.2",
    )
    answer = QualityRAGAnswer(
        "The approved criteria are in [S1].",
        "ANSWERED",
        (citation,),
        "gemini",
        "gemini-test",
        retrieved_source_ids=(str(chunk_set_id),),
    )
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generate = AsyncMock(return_value=answer)
    monkeypatch.setattr(api, "answer_quality_question", generate)
    response = client.post(
        "/api/v1/quality/assistant", json={"question": "What are the criteria?"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ANSWERED"
    assert (
        response.json()["citations"][0]["document_title"]
        == "Northstar Quality Standard"
    )
    assert response.json()["retrieved_source_ids"] == [str(chunk_set_id)]
    assert generate.await_args.kwargs["customer_chunk_set_id"] is None
    assert generate.await_args.kwargs["before_generation"] == db.rollback
    db.commit.assert_not_called()


def test_standalone_assistant_uses_facility_scope_for_general_questions(
    client, db, principal, monkeypatch
):
    facility_id = uuid4()
    resolver = Mock(return_value=frozenset({facility_id}))
    monkeypatch.setattr(api, "resolve_authorized_facility_scope", resolver)
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    answer = AsyncMock(
        return_value=QualityRAGAnswer("See [S1].", "ANSWERED", (), "gemini", "test")
    )
    monkeypatch.setattr(api, "answer_quality_question", answer)
    response = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Explain the quality hold process."},
    )
    assert response.status_code == 200
    resolver.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        membership_id=principal.membership.id,
        permission_codes=("quality.inspections.read", DOCUMENTS_RAG_RETRIEVE.code),
    )
    assert answer.await_args.kwargs["authorization_permission_codes"] == (
        "quality.inspections.read",
        DOCUMENTS_RAG_RETRIEVE.code,
    )


def test_customer_context_scopes_retrieval_to_selected_customer_spec(
    client, db, monkeypatch
):
    from datetime import date

    chunk_set_id = uuid4()
    spec = SimpleNamespace(
        source_chunk_set_id=chunk_set_id,
        specification_number="MARS-CHIPS-001",
        title="Mars Semi-Sweet Chips Specification",
        revision="1",
        effective_from=date(2026, 1, 1),
        effective_to=None,
        source_document_version=1,
    )
    requirement = SimpleNamespace(
        requirement_code="MOISTURE",
        requirement_name="Moisture",
        minimum_value=0,
        maximum_value=2,
        unit_of_measure_code="PCT",
        test_method_code=None,
        source_page=1,
        source_section="1.1",
        source_snapshot=None,
    )
    resolved = SimpleNamespace(
        specification=spec,
        requirements=(requirement,),
        resolution_level="CUSTOMER_PRODUCT",
        customer_code="MARS01",
    )
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(
        api, "resolve_customer_specification", Mock(return_value=resolved)
    )
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generated = QualityRAGAnswer("See [S1].", "ANSWERED", (), "gemini", "gemini-test")
    answer = AsyncMock(return_value=generated)
    monkeypatch.setattr(api, "answer_quality_question", answer)
    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What is the moisture limit?",
            "customer_code": "MARS01",
            "product_code": "NS-CHIPS",
            "effective_on": "2026-12-05",
        },
    )
    assert response.status_code == 200
    assert answer.await_args.kwargs["customer_chunk_set_id"] == chunk_set_id
    assert response.json()["specification_resolution"] == "CUSTOMER_PRODUCT"


def test_customer_question_abstains_when_no_approved_specification(
    client, db, monkeypatch
):
    resolved = SimpleNamespace(
        specification=None, resolution_level="NORTHSTAR_SOURCE_REQUIRED"
    )
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(
        api, "resolve_customer_specification", Mock(return_value=resolved)
    )
    answer = AsyncMock()
    monkeypatch.setattr(api, "answer_quality_question", answer)
    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What is the customer moisture limit?",
            "customer_code": "MARS01",
            "product_code": "NS-CHIPS",
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "INSUFFICIENT_EVIDENCE"
    assert response.json()["citations"] == []
    answer.assert_not_awaited()
    db.commit.assert_not_called()


def test_customer_and_product_context_must_be_supplied_together(client, monkeypatch):
    monkeypatch.setattr(api, "require_permission", Mock())
    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What does this customer require?",
            "customer_code": "MARS01",
        },
    )
    assert response.status_code == 422


def test_assistant_rejects_mismatched_sample_and_batch_context(client, monkeypatch):
    monkeypatch.setattr(
        api,
        "authorize_quality_sample",
        Mock(
            return_value=SimpleNamespace(
                id=uuid4(), facility_id=uuid4(), batch_number="BAT-2026-000126"
            )
        ),
    )
    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What happened?",
            "sample_number": "SMP-BAT-2026-000125-001",
            "batch_number": "BAT-2026-000125",
        },
    )
    assert response.status_code == 409


def test_batch_context_is_facility_authorized_and_loads_coa_evidence(
    client, db, principal, monkeypatch
):
    facility_id = uuid4()
    batch = SimpleNamespace(id=uuid4(), facility_id=facility_id)
    context = SimpleNamespace(
        batch_id=batch.id,
        facility_id=facility_id,
        coa_chunk_set_ids=(uuid4(),),
        evidence={"batch": {"batch_number": "BAT-2026-000125"}},
    )
    db.scalar.return_value = batch
    monkeypatch.setattr(api, "authorize_production_batch", Mock(return_value=batch))
    monkeypatch.setattr(
        api, "build_quality_assistant_evidence_context", Mock(return_value=context)
    )
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generated = QualityRAGAnswer(
        "The batch has approved COA evidence [S1].", "ANSWERED", (), "gemini", "test"
    )
    answer = AsyncMock(return_value=generated)
    monkeypatch.setattr(api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What does the COA say?",
            "batch_number": "BAT-2026-000125",
        },
    )

    assert response.status_code == 200
    api.authorize_production_batch.assert_called_once()
    assert api._require_authorized_human.call_args.kwargs["facility_id"] == facility_id
    assert answer.await_args.kwargs["facility_id"] == facility_id
    assert answer.await_args.kwargs["quality_evidence"] == context.evidence
    assert (
        answer.await_args.kwargs["additional_chunk_set_ids"]
        == context.coa_chunk_set_ids
    )
    assert response.json()["batch_number"] == "BAT-2026-000125"
    db.commit.assert_not_called()


def test_customer_specification_not_found_is_404(client, monkeypatch):
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(
        api,
        "resolve_customer_specification",
        Mock(
            side_effect=api.CustomerSpecificationNotFoundError(
                "Customer was not found."
            )
        ),
    )
    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What does this customer require?",
            "customer_code": "MARS01",
            "product_code": "NS-CHIPS",
        },
    )
    assert response.status_code == 404


def test_ambiguous_customer_specification_is_409(client, monkeypatch):
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(
        api,
        "resolve_customer_specification",
        Mock(
            side_effect=api.CustomerSpecificationAmbiguousError(
                "Multiple specifications matched."
            )
        ),
    )
    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What does this customer require?",
            "customer_code": "MARS01",
            "product_code": "NS-CHIPS",
        },
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    ("payload", "expected_detail"),
    [
        (
            {
                "question": "Explain SMP-BAT-2026-000126-001.",
                "sample_number": "SMP-BAT-2026-000125-001",
            },
            "sample number in the question conflicts",
        ),
        (
            {
                "question": "Explain BAT-2026-000126.",
                "batch_number": "BAT-2026-000125",
            },
            "batch number in the question conflicts",
        ),
    ],
)
def test_assistant_rejects_question_context_conflicting_with_selected_context(
    client, payload, expected_detail, monkeypatch
):
    authorize_sample = Mock()
    authorize_batch = Mock()
    monkeypatch.setattr(api, "authorize_quality_sample", authorize_sample)
    monkeypatch.setattr(api, "authorize_production_batch", authorize_batch)

    response = client.post("/api/v1/quality/assistant", json=payload)

    assert response.status_code == 409
    assert expected_detail in response.json()["detail"]
    authorize_sample.assert_not_called()
    authorize_batch.assert_not_called()


def test_sample_context_is_facility_authorized_and_read_only(
    client, db, principal, monkeypatch
):
    facility_id = uuid4()
    batch = SimpleNamespace(
        id=uuid4(),
        facility_id=facility_id,
        batch_number="BAT-2026-000125",
    )
    context = SimpleNamespace(
        batch_id=batch.id,
        batch_number=batch.batch_number,
        facility_id=facility_id,
        coa_chunk_set_ids=(),
        evidence={"sample": {"sample_number": "SMP-BAT-2026-000125-001"}},
    )
    authorize = Mock(return_value=batch)
    monkeypatch.setattr(api, "authorize_quality_sample", authorize)
    build_context = Mock(return_value=context)
    monkeypatch.setattr(api, "build_quality_assistant_evidence_context", build_context)
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generated = QualityRAGAnswer(
        "The sample evidence is recorded in the MQT system.",
        "ANSWERED",
        (),
        "gemini",
        "test",
    )
    answer = AsyncMock(return_value=generated)
    monkeypatch.setattr(api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "Summarize the sample.",
            "sample_number": "smp-bat-2026-000125-001",
        },
    )

    assert response.status_code == 200
    authorize.assert_called_once()
    assert authorize.call_args.kwargs["sample_number"] == "SMP-BAT-2026-000125-001"
    assert build_context.call_args.kwargs["batch_number"] is None
    assert api._require_authorized_human.call_args.kwargs["facility_id"] == facility_id
    assert answer.await_args.kwargs["facility_id"] == facility_id
    assert answer.await_args.kwargs["quality_evidence"] == context.evidence
    assert response.json()["sample_number"] == "SMP-BAT-2026-000125-001"
    db.commit.assert_not_called()


@pytest.mark.parametrize("field", ["sample_number", "batch_number"])
def test_assistant_rejects_blank_explicit_operational_context(client, field):
    response = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Summarize quality evidence.", field: "   "},
    )
    assert response.status_code == 422
    assert f"{field} cannot be blank." in response.json()["detail"]


def test_sample_specification_question_uses_authorized_product_and_sampling_date(
    client, db, principal, monkeypatch
):
    from datetime import date
    from uuid import uuid4

    facility_id = uuid4()
    batch = SimpleNamespace(
        id=uuid4(), facility_id=facility_id, batch_number="BAT-2026-000125"
    )
    context = SimpleNamespace(
        batch_id=batch.id,
        batch_number=batch.batch_number,
        facility_id=facility_id,
        coa_chunk_set_ids=(),
        evidence={
            "sample": {
                "sample_number": "SMP-BAT-2026-000125-001",
                "sampled_at": "2026-02-10T09:30:00",
            },
            "batch": {"batch_number": batch.batch_number},
            "product": {
                "product_code": "NS-DARK-70",
                "product_name": "Dark Chocolate 70%",
            },
        },
    )
    monkeypatch.setattr(api, "authorize_quality_sample", Mock(return_value=batch))
    monkeypatch.setattr(
        api, "build_quality_assistant_evidence_context", Mock(return_value=context)
    )
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    chunk_set_id = uuid4()
    specification = SimpleNamespace(
        source_chunk_set_id=chunk_set_id,
        specification_number="NS-DARK-70-SPEC-001",
        title="Dark Chocolate 70% Quality Specification",
        revision="1",
        effective_from=date(2026, 1, 1),
        effective_to=None,
        source_document_version=1,
    )
    requirement = SimpleNamespace(
        requirement_code="MOISTURE",
        requirement_name="Moisture",
        minimum_value=0,
        maximum_value=1.5,
        unit_of_measure_code="PCT",
        test_method_code="MOISTURE-METHOD",
        source_page=2,
        source_section="3.1",
        source_snapshot={"synthetic": True},
    )
    resolve = Mock(
        return_value=SimpleNamespace(
            specification=specification,
            requirements=(requirement,),
            resolution_level="NORTHSTAR_PRODUCT",
            customer_code="NORTHSTAR_DEFAULT",
        )
    )
    monkeypatch.setattr(api, "resolve_northstar_product_specification", resolve)
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generated = QualityRAGAnswer(
        "Moisture criteria are 0–1.5 PCT [S1].", "ANSWERED", (), "gemini", "test"
    )
    answer = AsyncMock(return_value=generated)
    monkeypatch.setattr(api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "Compare this sample to the approved product specification.",
            "sample_number": "SMP-BAT-2026-000125-001",
        },
    )

    assert response.status_code == 200
    resolve.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        product_code="NS-DARK-70",
        effective_on=date(2026, 2, 10),
    )
    assert answer.await_args.kwargs["customer_chunk_set_id"] == chunk_set_id
    assert (
        context.evidence["applicable_product_specification"]["structured_requirements"][
            0
        ]["requirement_code"]
        == "MOISTURE"
    )
    assert response.json()["product_code"] == "NS-DARK-70"


def test_sample_specification_question_abstains_without_structured_requirements(
    client, db, monkeypatch
):
    batch = SimpleNamespace(
        id=uuid4(), facility_id=uuid4(), batch_number="BAT-2026-000125"
    )
    context = SimpleNamespace(
        batch_id=batch.id,
        batch_number=batch.batch_number,
        facility_id=batch.facility_id,
        coa_chunk_set_ids=(),
        evidence={
            "sample": {"sampled_at": "2026-02-10T09:30:00"},
            "batch": {"batch_number": batch.batch_number},
            "product": {"product_code": "NS-DARK-70"},
        },
    )
    monkeypatch.setattr(api, "authorize_quality_sample", Mock(return_value=batch))
    monkeypatch.setattr(
        api, "build_quality_assistant_evidence_context", Mock(return_value=context)
    )
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    specification = SimpleNamespace(source_chunk_set_id=uuid4())
    resolve = Mock(
        return_value=SimpleNamespace(
            specification=specification,
            requirements=(),
            resolution_level="NORTHSTAR_PRODUCT",
            customer_code="NORTHSTAR_DEFAULT",
        )
    )
    monkeypatch.setattr(api, "resolve_northstar_product_specification", resolve)
    answer = AsyncMock()
    monkeypatch.setattr(api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "What are the approved specification limits?",
            "sample_number": "SMP-BAT-2026-000125-001",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "INSUFFICIENT_EVIDENCE"
    assert response.json()["citations"] == []
    assert "no structured requirement records" in response.json()["answer"]
    assert "NS-DARK-70" in response.json()["answer"]
    answer.assert_not_awaited()
    db.commit.assert_not_called()


def test_sample_specification_request_rejects_a_different_product(
    client, db, monkeypatch
):
    batch = SimpleNamespace(
        id=uuid4(), facility_id=uuid4(), batch_number="BAT-2026-000125"
    )
    context = SimpleNamespace(
        batch_id=batch.id,
        batch_number=batch.batch_number,
        facility_id=batch.facility_id,
        coa_chunk_set_ids=(),
        evidence={
            "sample": {"sampled_at": "2026-02-10T09:30:00"},
            "batch": {"batch_number": batch.batch_number},
            "product": {"product_code": "NS-DARK-70"},
        },
    )
    monkeypatch.setattr(api, "authorize_quality_sample", Mock(return_value=batch))
    monkeypatch.setattr(
        api, "build_quality_assistant_evidence_context", Mock(return_value=context)
    )
    resolve = Mock()
    monkeypatch.setattr(api, "resolve_customer_specification", resolve)

    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "Compare this sample with the approved specification.",
            "sample_number": "SMP-BAT-2026-000125-001",
            "customer_code": "MARS01",
            "product_code": "NS-CHIPS",
        },
    )

    assert response.status_code == 409
    assert "does not match the product recorded" in response.json()["detail"]
    resolve.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "expected_status", "expected_detail"),
    [
        (
            AIConfigurationError("private configuration detail"),
            503,
            "Quality Assistant is not configured.",
        ),
        (
            AITimeoutError("private timeout detail"),
            504,
            "Quality Assistant provider timed out.",
        ),
        (
            AIProviderError("private provider detail"),
            502,
            "Quality Assistant provider failed.",
        ),
    ],
)
def test_standalone_assistant_maps_provider_failures_safely_without_writes(
    client, db, monkeypatch, failure, expected_status, expected_detail
):
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generate = AsyncMock(side_effect=failure)
    monkeypatch.setattr(api, "answer_quality_question", generate)

    response = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Explain the MQT quality hold review process."},
    )

    assert response.status_code == expected_status
    assert response.json()["detail"] == expected_detail
    assert "private" not in response.text
    generate.assert_awaited_once()
    db.rollback.assert_called()
    db.commit.assert_not_called()


def test_standalone_assistant_recovers_on_a_subsequent_request_after_provider_failure(
    client, db, monkeypatch
):
    """A transient provider failure must not poison the next assistant request."""
    citation = SimpleNamespace(
        source_id="S1",
        document_id=uuid4(),
        document_title="Northstar Quality Standard",
        document_version=1,
        chunk_id=uuid4(),
        chunk_set_id=uuid4(),
        page_start=1,
        page_end=1,
        section_path="1.0",
    )
    recovered_answer = QualityRAGAnswer(
        "The approved quality guidance is available in [S1].",
        "ANSWERED",
        (citation,),
        "gemini",
        "gemini-test",
    )
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generate = AsyncMock(
        side_effect=[
            AIProviderError("temporary private provider failure"),
            recovered_answer,
        ]
    )
    monkeypatch.setattr(api, "answer_quality_question", generate)

    failed = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Explain the MQT quality hold review process."},
    )
    recovered = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Explain the MQT quality hold review process."},
    )

    assert failed.status_code == 502
    assert failed.json()["detail"] == "Quality Assistant provider failed."
    assert "temporary private provider failure" not in failed.text
    assert recovered.status_code == 200
    assert recovered.json()["status"] == "ANSWERED"
    assert recovered.json()["citations"][0]["source_id"] == "S1"
    assert generate.await_count == 2
    db.rollback.assert_called()
    db.commit.assert_not_called()


def test_standalone_sample_assistant_performs_no_quality_or_disposition_writes(
    client, db, monkeypatch
):
    """Sample investigation may read evidence but must not mutate quality state."""
    facility_id = uuid4()
    batch = SimpleNamespace(
        id=uuid4(),
        facility_id=facility_id,
        batch_number="BAT-2026-000125",
    )
    context = SimpleNamespace(
        batch_id=batch.id,
        batch_number=batch.batch_number,
        facility_id=facility_id,
        coa_chunk_set_ids=(),
        evidence={
            "sample": {
                "sample_number": "SMP-BAT-2026-000125-001",
                "status": "FAILED",
            },
            "batch": {"batch_number": batch.batch_number},
        },
    )
    monkeypatch.setattr(api, "authorize_quality_sample", Mock(return_value=batch))
    monkeypatch.setattr(
        api, "build_quality_assistant_evidence_context", Mock(return_value=context)
    )
    monkeypatch.setattr(api, "_require_authorized_human", Mock())
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    answer = QualityRAGAnswer(
        "The sample is recorded as failed in the quality system.",
        "ANSWERED",
        (),
        "gemini",
        "gemini-test",
    )
    monkeypatch.setattr(api, "answer_quality_question", AsyncMock(return_value=answer))

    # Track every SQLAlchemy write primitive on the request-scoped session.
    db.add = Mock()
    db.add_all = Mock()
    db.delete = Mock()
    db.flush = Mock()
    db.execute = Mock()
    db.commit = Mock()

    response = client.post(
        "/api/v1/quality/assistant",
        json={
            "question": "Summarize the recorded sample evidence.",
            "sample_number": "SMP-BAT-2026-000125-001",
        },
    )

    assert response.status_code == 200
    assert response.json()["sample_number"] == "SMP-BAT-2026-000125-001"
    db.add.assert_not_called()
    db.add_all.assert_not_called()
    db.delete.assert_not_called()
    db.flush.assert_not_called()
    db.execute.assert_not_called()
    db.commit.assert_not_called()


def test_standalone_assistant_denies_missing_required_quality_permission(
    client, db, principal, monkeypatch
):
    resolver = Mock(
        side_effect=api.DocumentRetrievalGovernanceAuthorizationError(
            "The membership lacks documents.rag.retrieve permission."
        )
    )
    monkeypatch.setattr(api, "resolve_authorized_facility_scope", resolver)
    embedding_factory = Mock()
    ai_factory = Mock()
    answer = AsyncMock()
    monkeypatch.setattr(api, "create_embedding_gateway", embedding_factory)
    monkeypatch.setattr(api, "create_ai_gateway", ai_factory)
    monkeypatch.setattr(api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Explain the quality hold review process."},
    )

    assert response.status_code == 403
    assert "documents.rag.retrieve" in response.json()["detail"]
    resolver.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        membership_id=principal.membership.id,
        permission_codes=("quality.inspections.read", DOCUMENTS_RAG_RETRIEVE.code),
    )
    embedding_factory.assert_not_called()
    ai_factory.assert_not_called()
    answer.assert_not_awaited()
    db.commit.assert_not_called()
    db.rollback.assert_called()


def test_standalone_assistant_allows_organization_documents_without_shared_facility_scope(
    client, db, principal, monkeypatch
):
    # Both permissions exist, but their facility assignments do not overlap.
    # Organization-level documents remain available; facility documents do not.
    resolver = Mock(return_value=frozenset())
    monkeypatch.setattr(api, "resolve_authorized_facility_scope", resolver)
    monkeypatch.setattr(api, "create_embedding_gateway", Mock(return_value=Mock()))
    monkeypatch.setattr(api, "create_ai_gateway", Mock(return_value=Mock()))
    generated = QualityRAGAnswer(
        "The organization-wide quality policy is available in [S1].",
        "ANSWERED",
        (),
        "gemini",
        "gemini-test",
    )
    answer = AsyncMock(return_value=generated)
    monkeypatch.setattr(api, "answer_quality_question", answer)

    response = client.post(
        "/api/v1/quality/assistant",
        json={"question": "Summarize the organization quality policy."},
    )

    assert response.status_code == 200
    resolver.assert_called_once_with(
        db,
        organization_id=principal.organization.id,
        membership_id=principal.membership.id,
        permission_codes=("quality.inspections.read", DOCUMENTS_RAG_RETRIEVE.code),
    )
    assert answer.await_args.kwargs["facility_id"] is None
    assert answer.await_args.kwargs["authorization_permission_codes"] == (
        "quality.inspections.read",
        DOCUMENTS_RAG_RETRIEVE.code,
    )
    db.commit.assert_not_called()


def test_customer_catalog_requires_dedicated_organization_permission(
    client, db, principal, monkeypatch
):
    customers = [
        SimpleNamespace(
            customer_code="MARS01",
            display_name="Mars",
            is_synthetic=True,
        )
    ]
    db.scalars.return_value.all.return_value = customers
    permission = Mock()
    monkeypatch.setattr(api, "require_permission", permission)

    response = client.get("/api/v1/quality/customers")

    assert response.status_code == 200
    assert response.json() == [
        {
            "customer_code": "MARS01",
            "display_name": "Mars",
            "is_synthetic": True,
        }
    ]
    permission.assert_called_once_with(
        db,
        principal=principal,
        permission_code="quality.customers.read",
        facility_id=None,
    )


def test_customer_catalog_denies_members_without_organization_permission(
    client, db, principal, monkeypatch
):
    from fastapi import HTTPException

    permission = Mock(
        side_effect=HTTPException(
            status_code=403,
            detail="The required permission is not assigned for this resource.",
        )
    )
    monkeypatch.setattr(api, "require_permission", permission)

    response = client.get("/api/v1/quality/customers")

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "The required permission is not assigned for this resource."
    )
    db.scalars.assert_not_called()
