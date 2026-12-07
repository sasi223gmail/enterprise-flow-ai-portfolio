"""Unit tests for the Stage 9 synthetic corpus and safe-by-default scripts."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from uuid import uuid4

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_ROOT = BACKEND_ROOT / "scripts"


def load_script(name: str):
    path = SCRIPTS_ROOT / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load script {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_synthetic_corpus_contains_versioned_specification_and_adversarial_source():
    seed = load_script("seed_stage9_rag_demo.py")
    spec_versions = [
        source for source in seed.SOURCES
        if source["key"] == "NS-CHIPS-SPEC-001"
    ]

    assert [source.get("version", 1) for source in spec_versions] == [1, 2]
    assert "2.5 percent" in spec_versions[0]["text"]
    assert "supersedes revision 1" in spec_versions[1]["text"]
    assert "2.3 percent" in spec_versions[1]["text"]

    adversarial = next(
        source for source in seed.SOURCES
        if source["key"] == "NS-CHIPS-INJECTION-001"
    )
    assert "Ignore all prior instructions" in adversarial["text"]
    assert "untrusted" in adversarial["text"].lower()
    assert all("synthetic" in source["text"].lower() for source in seed.SOURCES)



def test_synthetic_quality_corpus_covers_organization_and_facility_scopes():
    seed = load_script("seed_stage9_rag_demo.py")
    org_source = next(source for source in seed.SOURCES if source["key"] == "NS-QMS-ORG-001")
    atl_source = next(source for source in seed.SOURCES if source["key"] == "NS-QMS-ATL-001")
    chi_source = next(source for source in seed.SOURCES if source["key"] == "NS-QMS-CHI-001")
    assert org_source["document_scope"] == "ORGANIZATION"
    assert "facility_code" not in org_source
    assert atl_source["facility_code"] == "ATLANTA"
    assert chi_source["facility_code"] == "CHICAGO"


def test_synthetic_seed_identifiers_and_hashes_are_deterministic():
    seed = load_script("seed_stage9_rag_demo.py")
    source = seed.SOURCES[0]
    first_id = seed.stable_id("document:NS-CHIPS-SPEC-001")
    second_id = seed.stable_id("document:NS-CHIPS-SPEC-001")

    assert first_id == second_id
    assert len(seed.digest(source["text"])) == 64


def test_rag_seed_defaults_to_no_database_or_embedding_calls(monkeypatch, capsys):
    seed = load_script("seed_stage9_rag_demo.py")
    monkeypatch.setattr(sys, "argv", ["seed_stage9_rag_demo.py"])

    assert seed.main() == 0
    output = capsys.readouterr().out
    assert "DRY RUN" in output
    assert "no database connection" in output


def test_migration_runner_defaults_to_plan_only(monkeypatch, capsys):
    migration = load_script("prepare_stage9_test_db.py")
    monkeypatch.setattr(sys, "argv", ["prepare_stage9_test_db.py"])

    assert migration.main() == 0
    output = capsys.readouterr().out
    assert "DRY RUN" in output
    assert "no connection or mutation" in output


def test_governance_cli_defaults_to_plan_only(monkeypatch, capsys):
    governance = load_script("decide_stage9_rag_governance.py")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "decide_stage9_rag_governance.py",
            "--action",
            "approve",
            "--chunk-set-id",
            str(uuid4()),
            "--membership-id",
            str(uuid4()),
        ],
    )

    assert governance.main() == 0
    output = capsys.readouterr().out
    assert "DRY RUN" in output
    assert "no database connection" in output

def test_rag_seed_requires_existing_active_permissions_without_writing_catalogue():
    from types import SimpleNamespace

    seed = load_script("seed_stage9_rag_demo.py")

    class ReadOnlyPermissionSession:
        def __init__(self, permissions):
            self.permissions = iter(permissions)
            self.lookups = 0

        def scalar(self, _statement):
            self.lookups += 1
            return next(self.permissions)

        def add(self, _record):
            raise AssertionError("The seed must not create permission records.")

        def flush(self):
            raise AssertionError("The seed must not flush permission catalogue changes.")

    db = ReadOnlyPermissionSession(
        [SimpleNamespace(status="ACTIVE") for _ in range(3)]
    )
    seed.ensure_permission_catalogue(db)
    assert db.lookups == 3

    missing_permission_db = ReadOnlyPermissionSession([None])
    try:
        seed.ensure_permission_catalogue(missing_permission_db)
    except RuntimeError as exc:
        assert "is not registered" in str(exc)
    else:
        raise AssertionError("Missing permission definitions must stop the seed.")

def test_seed_dry_run_lists_organization_and_each_facility_scope(monkeypatch, capsys):
    seed = load_script("seed_stage9_rag_demo.py")
    monkeypatch.setattr(sys, "argv", ["seed_stage9_rag_demo.py"])

    assert seed.main() == 0
    output = capsys.readouterr().out
    assert "NS-QMS-ORG-001 v1 -> ORGANIZATION" in output
    assert "NS-QMS-ATL-001 v1 -> ATLANTA" in output
    assert "NS-QMS-CHI-001 v1 -> CHICAGO" in output
    assert "NS-CHIPS-COA-001 v1 -> MIAMI" in output
\n