from dataclasses import dataclass
from typing import Literal, TypeAlias, assert_never

from statecraft_api.disclosures.models import TableName


@dataclass(frozen=True)
class InvalidRevision:
    revision: str


@dataclass(frozen=True)
class RevisionLookupFailed:
    detail: str


@dataclass(frozen=True)
class RevisionResponseInvalid:
    detail: str


@dataclass(frozen=True)
class ManifestUnavailable:
    detail: str


@dataclass(frozen=True)
class ManifestInvalid:
    detail: str


@dataclass(frozen=True)
class SourcePathInvalid:
    path: str


@dataclass(frozen=True)
class SourceUnavailable:
    path: str
    detail: str


@dataclass(frozen=True)
class SourceChecksumMismatch:
    path: str


SourceError: TypeAlias = (
    InvalidRevision
    | RevisionLookupFailed
    | RevisionResponseInvalid
    | ManifestUnavailable
    | ManifestInvalid
    | SourcePathInvalid
    | SourceUnavailable
    | SourceChecksumMismatch
)


@dataclass(frozen=True)
class ImportTimeInvalid:
    timestamp: str


@dataclass(frozen=True)
class SnapshotTablesInvalid:
    found: tuple[str, ...]


@dataclass(frozen=True)
class PublisherAuditFailed:
    pass


@dataclass(frozen=True)
class RowCountMismatch:
    table: TableName
    expected: int
    actual: int


@dataclass(frozen=True)
class ImportOperationFailed:
    operation: Literal["open_database", "read_parquet", "write_database"]
    detail: str


ImportError: TypeAlias = (
    SourceError
    | ImportTimeInvalid
    | SnapshotTablesInvalid
    | PublisherAuditFailed
    | RowCountMismatch
    | ImportOperationFailed
)


@dataclass(frozen=True)
class QueryTimeInvalid:
    timestamp: str


@dataclass(frozen=True)
class QueryOperationFailed:
    detail: str


QueryError: TypeAlias = QueryTimeInvalid | QueryOperationFailed


def describe_error(error: ImportError | QueryError) -> str:
    match error:
        case InvalidRevision(revision):
            return f"Invalid dataset revision: {revision}"
        case RevisionLookupFailed(detail):
            return f"Cannot resolve dataset revision: {detail}"
        case RevisionResponseInvalid(detail):
            return f"Invalid revision lookup response: {detail}"
        case ManifestUnavailable(detail):
            return f"Cannot fetch snapshot manifest: {detail}"
        case ManifestInvalid(detail):
            return f"Invalid snapshot manifest: {detail}"
        case SourcePathInvalid(path):
            return f"Invalid source path: {path}"
        case SourceUnavailable(path, detail):
            return f"Cannot read source file {path}: {detail}"
        case SourceChecksumMismatch(path):
            return f"Source checksum or size mismatch: {path}"
        case ImportTimeInvalid(timestamp):
            return f"Import time requires a timezone: {timestamp}"
        case SnapshotTablesInvalid(found):
            return f"Snapshot tables differ from expected tables: {found}"
        case PublisherAuditFailed():
            return "Dataset publisher audit did not pass"
        case RowCountMismatch(table, expected, actual):
            return f"{table}: expected {expected} rows, got {actual}"
        case ImportOperationFailed(operation, detail):
            return f"{operation} failed: {detail}"
        case QueryTimeInvalid(timestamp):
            return f"As-of time requires a timezone: {timestamp}"
        case QueryOperationFailed(detail):
            return f"As-of query failed: {detail}"
        case _ as unreachable:
            assert_never(unreachable)
