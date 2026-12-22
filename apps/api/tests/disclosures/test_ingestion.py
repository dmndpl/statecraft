import hashlib
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import assert_never

import pyarrow as arrow
import pyarrow.parquet as parquet
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest import MonkeyPatch
from returns.result import Failure, Result, Success
from sqlalchemy.engine import Engine

from statecraft_api.database import create_database_engine
from statecraft_api.disclosures.adapters import huggingface
from statecraft_api.disclosures.adapters.repository import (
    DisclosureRepository,
    _provider_utc,
)
from statecraft_api.disclosures.errors import (
    InvalidRevision,
    QueryError,
    QueryTimeInvalid,
    RowCountMismatch,
    SourceChecksumMismatch,
)
from statecraft_api.disclosures.ingestion import import_snapshot
from statecraft_api.disclosures.models import TradeEvent
from statecraft_api.disclosures.provider_schemas import (
    ProviderEvent,
    SnapshotManifest,
    SourceFile,
)
from statecraft_api.disclosures.result import variants
from statecraft_api.disclosures.values.revision import DatasetRevision, parse_revision
from statecraft_api.main import create_app


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    database_engine = create_database_engine(tmp_path / "research.sqlite")
    yield database_engine
    database_engine.dispose()


def _revision(raw: str) -> DatasetRevision:
    match variants(parse_revision(raw)):
        case Success(revision):
            return revision
        case Failure(error):
            pytest.fail(f"Unexpected invalid revision: {error}")
        case _ as unreachable:
            assert_never(unreachable)


def _expect_events(result: Result[list[TradeEvent], QueryError]) -> list[TradeEvent]:
    match variants(result):
        case Success(events):
            return events
        case Failure(error):
            pytest.fail(f"Unexpected query failure: {error}")
        case _ as unreachable:
            assert_never(unreachable)


def _event(
    version: int, available: datetime, superseded: datetime | None
) -> dict[str, object]:
    return {
        "eventId": "same-economic-trade",
        "version": version,
        "chamber": "house",
        "memberId": "A000001",
        "displayName": "Example Member",
        "action": "purchase",
        "owner": "self",
        "transactionDate": "2024-01-01",
        "ticker": "TEST",
        "assetDescription": "Test Company",
        "amountLow": 1001.0,
        "amountHigh": 15000.0,
        "availableAt": available,
        "supersededAt": superseded,
        "sourceDocId": f"filing-{version}",
        "sourceUrl": f"https://example.org/filing-{version}",
    }


def _snapshot(tmp_path: Path) -> tuple[SnapshotManifest, bytes, dict[str, Path]]:
    source_files: dict[str, Path] = {}
    tables: dict[str, object] = {}
    for table_name, rows in {
        "political_filings": [{"sourceDocId": "filing-1"}],
        "political_trades": [{"sourceDocId": "filing-1", "sourceRowIndex": 0}],
        "political_trade_events": [
            _event(
                1, datetime(2024, 2, 1, tzinfo=UTC), datetime(2024, 3, 1, tzinfo=UTC)
            ),
            _event(2, datetime(2024, 3, 1, tzinfo=UTC), None),
        ],
    }.items():
        path = tmp_path / f"{table_name}.parquet"
        parquet.write_table(arrow.Table.from_pylist(rows), path)
        content = path.read_bytes()
        public_path = f"data/{table_name}/2024.parquet"
        source_files[public_path] = path
        tables[table_name] = {
            "rows": len(rows),
            "manifests": [
                {
                    "year": 2024,
                    "files": [
                        {
                            "publicPath": public_path,
                            "size": len(content),
                            "sha256": hashlib.sha256(content).hexdigest(),
                        }
                    ],
                }
            ],
        }
    raw = json.dumps(
        {
            "schemaVersion": 2,
            "dataset": huggingface.DATASET,
            "generatedAt": "2024-04-01T00:00:00Z",
            "audit": {"passed": True},
            "tables": tables,
        }
    ).encode()
    return SnapshotManifest.model_validate_json(raw), raw, source_files


def test_http_refresh_uses_lifespan_database(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    manifest, raw, source_files = _snapshot(tmp_path)
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_manifest",
        lambda revision: Success((manifest, raw)),
    )
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_file",
        lambda revision, source, cache_dir: Success(source_files[source.public_path]),
    )
    database = tmp_path / "http-research.sqlite"
    revision = _revision("a" * 40)
    with TestClient(create_app(database)) as client:
        response = client.post(
            "/api/disclosure-snapshots", json={"revision": revision, "force": False}
        )

    assert response.status_code == 200
    assert response.json()["status"] == "imported"
    assert response.json()["counts"]["political_trade_events"] == 2
    engine = create_database_engine(database)
    try:
        with engine.connect() as connection:
            assert DisclosureRepository(connection).active_revision() == revision
    finally:
        engine.dispose()


def test_snapshot_import_is_idempotent_and_as_of_is_versioned(
    tmp_path: Path, monkeypatch: MonkeyPatch, engine: Engine
) -> None:
    manifest, raw, source_files = _snapshot(tmp_path)
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_manifest",
        lambda revision: Success((manifest, raw)),
    )
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_file",
        lambda revision, source, cache_dir: Success(source_files[source.public_path]),
    )
    revision = _revision("a" * 40)
    first = import_snapshot(revision, engine, tmp_path, datetime.now(UTC))
    match variants(first):
        case Success(summary):
            assert summary.counts["political_trade_events"] == 2
        case Failure(error):
            pytest.fail(f"Unexpected import failure: {error}")
        case _ as unreachable:
            assert_never(unreachable)
    second = import_snapshot(revision, engine, tmp_path, datetime.now(UTC))
    match variants(second):
        case Success(summary):
            assert summary.skipped
        case Failure(error):
            pytest.fail(f"Unexpected import failure: {error}")
        case _ as unreachable:
            assert_never(unreachable)
    rebuilt = import_snapshot(
        revision, engine, tmp_path, datetime.now(UTC), force=True
    )
    match variants(rebuilt):
        case Success(summary):
            assert not summary.skipped
        case Failure(error):
            pytest.fail(f"Unexpected import failure: {error}")
        case _ as unreachable:
            assert_never(unreachable)
    with engine.connect() as connection:
        repository = DisclosureRepository(connection)
        assert (
            _expect_events(repository.trades_as_of(datetime(2024, 1, 31, tzinfo=UTC)))
            == []
        )
        before = _expect_events(
            repository.trades_as_of(datetime(2024, 2, 15, tzinfo=UTC))
        )
        after = _expect_events(
            repository.trades_as_of(datetime(2024, 3, 1, tzinfo=UTC))
        )
        assert [event.version for event in before] == [1]
        assert [event.version for event in after] == [2]
        assert before[0].source_url == "https://example.org/filing-1"

    bad_payload = json.loads(raw)
    bad_payload["tables"]["political_trade_events"]["rows"] = 3
    bad_manifest = SnapshotManifest.model_validate(bad_payload)
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_manifest",
        lambda revision: Success((bad_manifest, raw)),
    )
    rejected = import_snapshot(
        _revision("b" * 40), engine, tmp_path, datetime.now(UTC)
    )
    match variants(rejected):
        case Failure(RowCountMismatch(table, expected, actual)):
            assert (table, expected, actual) == ("political_trade_events", 3, 2)
        case Failure(error):
            pytest.fail(f"Unexpected import failure: {error}")
        case Success(summary):
            pytest.fail(f"Expected failure, got: {summary}")
        case _ as unreachable:
            assert_never(unreachable)
    with engine.connect() as connection:
        repository = DisclosureRepository(connection)
        assert repository.active_revision() == revision
        assert [
            event.version
            for event in _expect_events(
                repository.trades_as_of(datetime(2024, 3, 1, tzinfo=UTC))
            )
        ] == [2]


def test_unchanged_snapshot_skips_source_fetches(
    tmp_path: Path, monkeypatch: MonkeyPatch, engine: Engine
) -> None:
    revision = _revision("a" * 40)
    with engine.connect() as connection:
        DisclosureRepository(connection).publish(revision, b"{}", datetime.now(UTC))
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_manifest",
        lambda revision: pytest.fail("Unchanged import fetched the manifest"),
    )
    monkeypatch.setattr(
        "statecraft_api.disclosures.ingestion.fetch_file",
        lambda revision, source, cache_dir: pytest.fail(
            "Unchanged import fetched a file"
        ),
    )

    match variants(import_snapshot(revision, engine, tmp_path, datetime.now(UTC))):
        case Success(summary):
            assert summary.skipped
            assert summary.counts == {}
        case Failure(error):
            pytest.fail(f"Unexpected import failure: {error}")
        case _ as unreachable:
            assert_never(unreachable)


def test_checksum_mismatch_is_rejected(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    source = SourceFile(
        publicPath="data/political_trades/example.parquet", size=3, sha256="0" * 64
    )
    monkeypatch.setattr(huggingface, "_download", lambda url: b"bad")
    result = huggingface.fetch_file(_revision("a" * 40), source, tmp_path)
    match variants(result):
        case Failure(SourceChecksumMismatch(path)):
            assert path == source.public_path
        case Failure(error):
            pytest.fail(f"Unexpected fetch failure: {error}")
        case Success(path):
            pytest.fail(f"Expected failure, got: {path}")
        case _ as unreachable:
            assert_never(unreachable)


def test_provider_timestamp_without_timezone_is_utc() -> None:
    assert _provider_utc(datetime(2024, 7, 1, 12)) == "2024-07-01T12:00:00+00:00"


def test_as_of_requires_timezone_as_typed_failure(engine: Engine) -> None:
    with engine.connect() as connection:
        repository = DisclosureRepository(connection)
        match variants(repository.trades_as_of(datetime(2024, 7, 1, 12))):
            case Failure(QueryTimeInvalid(timestamp)):
                assert timestamp == "2024-07-01T12:00:00"
            case Failure(error):
                pytest.fail(f"Unexpected query failure: {error}")
            case Success(events):
                pytest.fail(f"Expected failure, got: {events}")
            case _ as unreachable:
                assert_never(unreachable)


def test_revision_parser_rejects_non_commit_values() -> None:
    match variants(parse_revision("main")):
        case Failure(InvalidRevision(raw)):
            assert raw == "main"
        case Failure(error):
            pytest.fail(f"Unexpected revision error: {error}")
        case Success(revision):
            pytest.fail(f"Expected rejection, got: {revision}")
        case _ as unreachable:
            assert_never(unreachable)


def test_event_boundary_rejects_invalid_ranges_and_missing_evidence() -> None:
    row = _event(1, datetime(2024, 2, 1, tzinfo=UTC), None)
    row["amountLow"] = 20000.0
    with pytest.raises(ValidationError):
        ProviderEvent.model_validate(row)

    row["amountLow"] = 1001.0
    row.pop("sourceUrl")
    with pytest.raises(ValidationError):
        ProviderEvent.model_validate(row)


def test_event_boundary_keeps_genuinely_missing_values() -> None:
    row = _event(1, datetime(2024, 2, 1, tzinfo=UTC), None)
    row["transactionDate"] = None
    row["ticker"] = None
    row["amountLow"] = None
    row["amountHigh"] = None
    event = ProviderEvent.model_validate(row)
    assert event.transaction_date is None
    assert event.ticker is None
    assert event.amount_low is None
    assert event.amount_high is None
