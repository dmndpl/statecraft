import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

from returns.result import Result
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from statecraft_api.disclosures.errors import (
    QueryError,
    QueryOperationFailed,
    QueryTimeInvalid,
)
from statecraft_api.disclosures.models import TradeEvent
from statecraft_api.disclosures.provider_schemas import ProviderEvent
from statecraft_api.disclosures.result import failure, success


def _json_value(value: object) -> str:
    match value:
        case datetime() | date():
            return value.isoformat()
        case Decimal():
            return str(value)
        case _:
            raise TypeError(f"Unsupported source value: {type(value).__name__}")


def _provider_utc(value: datetime) -> str:
    # The dataset's Parquet timestamps have no timezone marker but represent UTC.
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value
    return aware.astimezone(UTC).isoformat()


SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS snapshot (
                revision TEXT PRIMARY KEY,
                manifest_json BLOB NOT NULL,
                imported_at TEXT NOT NULL
            )""",
    """CREATE TABLE IF NOT EXISTS active_snapshot (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                revision TEXT NOT NULL REFERENCES snapshot(revision)
            )""",
    """CREATE TABLE IF NOT EXISTS source_row (
                table_name TEXT NOT NULL,
                source_path TEXT NOT NULL,
                row_index INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (table_name, source_path, row_index)
            )""",
    """CREATE TABLE IF NOT EXISTS event_version (
                event_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                chamber TEXT NOT NULL,
                member_id TEXT,
                display_name TEXT,
                action TEXT NOT NULL,
                owner TEXT,
                transaction_date TEXT,
                ticker TEXT,
                asset_description TEXT,
                amount_low TEXT,
                amount_high TEXT,
                available_at TEXT NOT NULL,
                superseded_at TEXT,
                source_doc_id TEXT NOT NULL,
                source_url TEXT NOT NULL,
                table_name TEXT NOT NULL DEFAULT 'political_trade_events',
                source_path TEXT NOT NULL,
                row_index INTEGER NOT NULL,
                PRIMARY KEY (event_id, version),
                FOREIGN KEY (table_name, source_path, row_index)
                    REFERENCES source_row(table_name, source_path, row_index)
            )""",
    """CREATE INDEX IF NOT EXISTS event_as_of
                ON event_version(available_at, superseded_at)""",
)


def initialize_schema(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys = ON")
        for statement in SCHEMA_STATEMENTS:
            connection.exec_driver_sql(statement)


class DisclosureRepository:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection
        self.connection.exec_driver_sql("PRAGMA foreign_keys = ON")

    def active_revision(self) -> str | None:
        row = self.connection.exec_driver_sql(
            "SELECT revision FROM active_snapshot WHERE singleton = 1"
        ).mappings().first()
        return None if row is None else str(row["revision"])

    def begin(self) -> None:
        self.connection.exec_driver_sql("BEGIN IMMEDIATE")
        self.connection.exec_driver_sql("DELETE FROM event_version")
        self.connection.exec_driver_sql("DELETE FROM source_row")

    def add_rows(
        self, table_name: str, source_path: str, rows: Iterator[dict[str, object]]
    ) -> int:
        count = 0
        for count, row in enumerate(rows, start=1):
            index = count - 1
            self.connection.exec_driver_sql(
                "INSERT INTO source_row VALUES (?, ?, ?, ?)",
                (
                    table_name,
                    source_path,
                    index,
                    json.dumps(row, default=_json_value, sort_keys=True),
                ),
            )
            if table_name == "political_trade_events":
                event = ProviderEvent.model_validate(row)
                self.connection.exec_driver_sql(
                    """INSERT INTO event_version VALUES
                    (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        event.event_id,
                        event.version,
                        event.chamber,
                        event.member_id,
                        event.display_name,
                        event.action,
                        event.owner,
                        None
                        if event.transaction_date is None
                        else event.transaction_date.isoformat(),
                        event.ticker,
                        event.asset_description,
                        None if event.amount_low is None else str(event.amount_low),
                        None if event.amount_high is None else str(event.amount_high),
                        _provider_utc(event.available_at),
                        None
                        if event.superseded_at is None
                        else _provider_utc(event.superseded_at),
                        event.source_doc_id,
                        str(event.source_url),
                        "political_trade_events",
                        source_path,
                        index,
                    ),
                )
        return count

    def publish(
        self, revision: str, manifest_json: bytes, imported_at: datetime
    ) -> None:
        self.connection.exec_driver_sql(
            "INSERT OR IGNORE INTO snapshot VALUES (?, ?, ?)",
            (revision, manifest_json, imported_at.isoformat()),
        )
        self.connection.exec_driver_sql(
            """INSERT INTO active_snapshot VALUES (1, ?)
               ON CONFLICT(singleton) DO UPDATE SET revision = excluded.revision""",
            (revision,),
        )
        self.connection.commit()

    def rollback(self) -> None:
        self.connection.rollback()

    def trades_as_of(
        self, as_of: datetime, limit: int = 100
    ) -> Result[list[TradeEvent], QueryError]:
        if as_of.tzinfo is None:
            return failure(QueryTimeInvalid(as_of.isoformat()))
        boundary = as_of.astimezone(UTC).isoformat()
        try:
            rows = self.connection.exec_driver_sql(
                """SELECT * FROM event_version
                WHERE available_at <= ? AND (superseded_at IS NULL OR superseded_at > ?)
                ORDER BY available_at DESC, event_id, version LIMIT ?""",
                (boundary, boundary, limit),
            ).mappings().all()
            events = [
                TradeEvent(
                    event_id=row["event_id"],
                    version=row["version"],
                    chamber=row["chamber"],
                    member_id=row["member_id"],
                    display_name=row["display_name"],
                    action=row["action"],
                    owner=row["owner"],
                    transaction_date=None
                    if row["transaction_date"] is None
                    else date.fromisoformat(row["transaction_date"]),
                    ticker=row["ticker"],
                    asset_description=row["asset_description"],
                    amount_low=None
                    if row["amount_low"] is None
                    else Decimal(row["amount_low"]),
                    amount_high=None
                    if row["amount_high"] is None
                    else Decimal(row["amount_high"]),
                    available_at=datetime.fromisoformat(row["available_at"]),
                    superseded_at=None
                    if row["superseded_at"] is None
                    else datetime.fromisoformat(row["superseded_at"]),
                    source_doc_id=row["source_doc_id"],
                    source_url=row["source_url"],
                )
                for row in rows
            ]
        except (SQLAlchemyError, ValueError) as exc:
            return failure(QueryOperationFailed(str(exc)))
        return success(events)
