"""Smoke-test the authenticated Quality Team Assistant against demo data.

This script is read-only. It does not seed/reset data or submit a disposition.
The failed inspection and active hold must already exist in the demo database.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import quote

import httpx


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Required environment variable is missing: {name}")
    return value


def main() -> int:
    base_url = os.getenv("EF_DEMO_API_BASE_URL", "http://localhost:8000").rstrip("/")
    session_cookie = required("EF_DEMO_SESSION_COOKIE")
    csrf_token = required("EF_DEMO_CSRF_TOKEN")
    sample_number = required("EF_DEMO_SAMPLE_NUMBER")
    question = os.getenv(
        "EF_DEMO_QUESTION",
        "Which recorded measurement failed, and what approved quality-document evidence applies?",
    ).strip()
    require_document = os.getenv("EF_DEMO_REQUIRE_DOCUMENT_SOURCE", "1") == "1"

    with httpx.Client(
        base_url=base_url,
        timeout=60.0,
        cookies={"ef_session": session_cookie, "ef_csrf": csrf_token},
        headers={"Accept": "application/json", "X-CSRF-Token": csrf_token},
    ) as client:
        investigation_response = client.get(
            f"/api/v1/quality/samples/{quote(sample_number, safe='')}/investigation"
        )
        investigation_response.raise_for_status()
        investigation = investigation_response.json()

        if investigation.get("sample", {}).get("status") != "FAILED":
            raise SystemExit("Demo precondition failed: sample inspection is not FAILED.")
        if not investigation.get("nonconformance"):
            raise SystemExit("Demo precondition failed: no nonconformance is recorded.")
        hold = investigation.get("quality_hold")
        if not hold or hold.get("status") != "ACTIVE":
            raise SystemExit("Demo precondition failed: an ACTIVE quality hold is required.")

        assistant_response = client.post(
            "/api/v1/quality/assistant/investigations",
            json={"sample_number": sample_number, "question": question},
        )
        assistant_response.raise_for_status()
        assistant = assistant_response.json()

    citations = assistant.get("citations", [])
    source_ids = {item.get("source_id") for item in citations}
    if "I1" not in source_ids:
        raise SystemExit("Assistant response did not include the investigation citation [I1].")
    document_sources = [
        item for item in citations
        if item.get("source_type") == "APPROVED_MQT_QUALITY_DOCUMENT"
    ]
    if require_document and not document_sources:
        raise SystemExit(
            "No approved MQT document source was cited. Verify document version, "
            "embedding completion, and explicit retrieval approval."
        )
    answer = assistant.get("answer", "")
    if require_document and not any(
        f"[{item.get('source_id')}]" in answer for item in document_sources
    ):
        raise SystemExit(
            "The answer did not cite a retrieved approved MQT document source."
        )

    print(json.dumps({
        "result": "QUALITY_ASSISTANT_SMOKE_TEST_PASSED",
        "sample_number": sample_number,
        "inspection_status": investigation["sample"]["status"],
        "nonconformance_number": investigation["nonconformance"]["nonconformance_number"],
        "quality_hold_status": hold["status"],
        "assistant_provider": assistant.get("provider"),
        "assistant_model": assistant.get("model"),
        "trace_id": assistant.get("trace_id"),
        "citations": citations,
        "evidence_gaps": assistant.get("evidence_gaps", []),
        "answer": assistant.get("answer"),
        "human_disposition_step": "NOT_EXECUTED — complete using the authorized human workflow",
    }, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
