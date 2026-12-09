from datetime import datetime
from importlib import import_module
from pathlib import Path

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from returns.result import Failure, Success

from statecraft_api.disclosures.errors import (
    ImportOperationFailed,
    RevisionLookupFailed,
)
from statecraft_api.disclosures.ingestion import ImportSummary
from statecraft_api.disclosures.values.revision import DatasetRevision
from statecraft_api.main import app

disclosure_router_module = import_module("statecraft_api.disclosures.router")


def test_refresh_imports_current_revision(monkeypatch: MonkeyPatch) -> None:
    revision = DatasetRevision("a" * 40)
    calls: list[tuple[DatasetRevision, Path, Path, bool]] = []

    def import_stub(
        selected: DatasetRevision,
        database: Path,
        cache_dir: Path,
        imported_at: datetime,
        force: bool,
    ) -> Success[ImportSummary]:
        assert imported_at.tzinfo is not None
        calls.append((selected, database, cache_dir, force))
        return Success(ImportSummary(selected, {"political_trade_events": 2}, False))

    monkeypatch.setattr(
        disclosure_router_module, "resolve_revision", lambda: Success(revision)
    )
    monkeypatch.setattr(disclosure_router_module, "import_snapshot", import_stub)

    response = TestClient(app).post(
        "/api/disclosure-snapshots", json={"revision": "latest", "force": True}
    )

    assert response.status_code == 200
    assert response.json() == {
        "revision": revision,
        "status": "imported",
        "counts": {"political_trade_events": 2},
    }
    assert calls[0][0] == revision
    assert calls[0][1].name == "disclosures.sqlite"
    assert calls[0][2].name == "disclosure-sources"
    assert calls[0][3]


def test_refresh_reports_unchanged_revision(monkeypatch: MonkeyPatch) -> None:
    revision = DatasetRevision("a" * 40)

    def unexpected_lookup() -> None:
        raise AssertionError("Pinned revisions must not resolve latest")

    monkeypatch.setattr(disclosure_router_module, "resolve_revision", unexpected_lookup)
    monkeypatch.setattr(
        disclosure_router_module,
        "import_snapshot",
        lambda revision, database, cache_dir, imported_at, force: Success(
            ImportSummary(revision, {}, True)
        ),
    )

    response = TestClient(app).post(
        "/api/disclosure-snapshots", json={"revision": revision, "force": False}
    )

    assert response.status_code == 200
    assert response.json() == {
        "revision": revision,
        "status": "unchanged",
    }


def test_refresh_reports_source_failure(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(
        disclosure_router_module,
        "resolve_revision",
        lambda: Failure(RevisionLookupFailed("source unavailable")),
    )

    response = TestClient(app).post(
        "/api/disclosure-snapshots", json={"revision": "latest", "force": False}
    )

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Cannot resolve dataset revision: source unavailable"
    }


def test_refresh_hides_internal_failure(monkeypatch: MonkeyPatch) -> None:
    revision = DatasetRevision("a" * 40)
    monkeypatch.setattr(
        disclosure_router_module, "resolve_revision", lambda: Success(revision)
    )
    monkeypatch.setattr(
        disclosure_router_module,
        "import_snapshot",
        lambda revision, database, cache_dir, imported_at, force: Failure(
            ImportOperationFailed("write_database", "private path")
        ),
    )

    response = TestClient(app).post(
        "/api/disclosure-snapshots", json={"revision": "latest", "force": False}
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Disclosure refresh failed"}


def test_refresh_rejects_invalid_payload() -> None:
    response = TestClient(app).post(
        "/api/disclosure-snapshots", json={"revision": "invalid", "force": "yes"}
    )

    assert response.status_code == 422
    assert {issue["loc"][-1] for issue in response.json()["detail"]} == {
        "revision",
        "force",
    }
