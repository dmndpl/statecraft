from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import assert_never

import pyarrow.parquet as parquet
from pyarrow import ArrowException
from pydantic import ValidationError
from returns.result import Failure, Result, Success
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from statecraft_api.disclosures.adapters.huggingface import fetch_file, fetch_manifest
from statecraft_api.disclosures.adapters.repository import DisclosureRepository
from statecraft_api.disclosures.errors import (
    ImportError,
    ImportOperationFailed,
    ImportTimeInvalid,
    PublisherAuditFailed,
    RowCountMismatch,
    SnapshotTablesInvalid,
    SourcePathInvalid,
)
from statecraft_api.disclosures.models import TableName
from statecraft_api.disclosures.result import failure, success, variants
from statecraft_api.disclosures.values.revision import DatasetRevision

TABLES: tuple[TableName, ...] = (
    "political_filings",
    "political_trades",
    "political_trade_events",
)


@dataclass(frozen=True)
class ImportSummary:
    revision: DatasetRevision
    counts: dict[TableName, int]
    skipped: bool


def import_snapshot(
    revision: DatasetRevision,
    engine: Engine,
    cache_dir: Path,
    imported_at: datetime,
    force: bool = False,
) -> Result[ImportSummary, ImportError]:
    if imported_at.tzinfo is None:
        return failure(ImportTimeInvalid(imported_at.isoformat()))
    if not force:
        try:
            with engine.connect() as connection:
                if DisclosureRepository(connection).active_revision() == revision:
                    return success(ImportSummary(revision, {}, skipped=True))
        except SQLAlchemyError as exc:
            return failure(ImportOperationFailed("open_database", str(exc)))
    manifest_result = fetch_manifest(revision)
    match variants(manifest_result):
        case Success((manifest, manifest_raw)):
            pass
        case Failure(error):
            return failure(error)
        case _ as unreachable:
            assert_never(unreachable)
    if set(manifest.tables) != set(TABLES):
        return failure(SnapshotTablesInvalid(tuple(sorted(manifest.tables))))
    if not manifest.audit.passed:
        return failure(PublisherAuditFailed())
    files: dict[TableName, list[tuple[str, Path]]] = {table: [] for table in TABLES}
    for table in TABLES:
        for year in manifest.tables[table].manifests:
            for source in year.files:
                if not source.public_path.startswith(f"data/{table}/"):
                    return failure(SourcePathInvalid(source.public_path))
                file_result = fetch_file(revision, source, cache_dir)
                match variants(file_result):
                    case Success(path):
                        files[table].append((source.public_path, path))
                    case Failure(error):
                        return failure(error)
                    case _ as unreachable:
                        assert_never(unreachable)
    try:
        connection = engine.connect()
    except SQLAlchemyError as exc:
        return failure(ImportOperationFailed("open_database", str(exc)))
    with connection:
        published = False
        try:
            repository = DisclosureRepository(connection)
            if repository.active_revision() == revision and not force:
                return success(ImportSummary(revision, {}, skipped=True))
            repository.begin()
            counts: dict[TableName, int] = {table: 0 for table in TABLES}
            for table in TABLES:
                for source_path, path in files[table]:
                    try:
                        source_rows = parquet.read_table(path).to_pylist()
                    except (OSError, ArrowException) as exc:
                        return failure(
                            ImportOperationFailed(
                                "read_parquet", f"{source_path}: {exc}"
                            )
                        )
                    counts[table] += repository.add_rows(
                        table, source_path, iter(source_rows)
                    )
                if counts[table] != manifest.tables[table].rows:
                    expected = manifest.tables[table].rows
                    return failure(RowCountMismatch(table, expected, counts[table]))
            repository.publish(revision, manifest_raw, imported_at.astimezone(UTC))
            published = True
            return success(ImportSummary(revision, counts, skipped=False))
        except (
            OSError,
            ValueError,
            TypeError,
            ValidationError,
            SQLAlchemyError,
        ) as exc:
            return failure(ImportOperationFailed("write_database", str(exc)))
        finally:
            if not published:
                connection.rollback()
