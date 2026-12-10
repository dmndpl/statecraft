from datetime import UTC, date, datetime

from returns.result import Result
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from statecraft_api.disclosures.errors import QueryOperationFailed
from statecraft_api.disclosures.result import failure, success
from statecraft_api.members.models import (
    FilingEvidence,
    MemberMatch,
    MemberProfileData,
    OwnerTotal,
)


def search_members(
    connection: Connection, query: str, limit: int, as_of: datetime
) -> Result[list[MemberMatch], QueryOperationFailed]:
    boundary = as_of.astimezone(UTC).isoformat()
    try:
        items = [
            MemberMatch(
                member_id=row["member_id"],
                display_name=row["display_name"],
                chamber=row["chamber"],
                event_count=row["event_count"],
            )
            for row in connection.exec_driver_sql(
                """SELECT member_id, max(display_name) AS display_name,
                    max(chamber) AS chamber, count(*) AS event_count
                   FROM event_version
                   WHERE available_at <= ?
                     AND (superseded_at IS NULL OR superseded_at > ?)
                     AND member_id IS NOT NULL
                     AND (
                       instr(lower(display_name), lower(?)) > 0
                       OR instr(lower(member_id), lower(?)) > 0
                     )
                   GROUP BY member_id
                   ORDER BY event_count DESC, display_name, member_id LIMIT ?""",
                (boundary, boundary, query, query, limit),
            ).mappings()
        ]
    except (SQLAlchemyError, ValueError) as exc:
        return failure(QueryOperationFailed(str(exc)))
    return success(items)


def get_member_profile(
    connection: Connection, member_id: str, as_of: datetime
) -> Result[MemberProfileData | None, QueryOperationFailed]:
    boundary = as_of.astimezone(UTC).isoformat()
    filing_boundary = as_of.astimezone(UTC).replace(tzinfo=None).isoformat()
    try:
        totals = (
            connection.exec_driver_sql(
                """SELECT member_id, max(display_name) AS display_name,
                       max(chamber) AS chamber, count(*) AS event_count,
                       coalesce(sum(action = 'purchase'), 0) AS purchase_count,
                       coalesce(sum(action = 'sale'), 0) AS sale_count,
                       count(DISTINCT ticker) AS distinct_tickers,
                       min(transaction_date) AS first_transaction_date,
                       max(transaction_date) AS last_transaction_date,
                       min(available_at) AS first_available_at,
                       max(available_at) AS last_available_at
                   FROM event_version
                   WHERE member_id = ? AND available_at <= ?
                     AND (superseded_at IS NULL OR superseded_at > ?)
                   GROUP BY member_id""",
                (member_id, boundary, boundary),
            )
            .mappings()
            .first()
        )
        if totals is None:
            return success(None)
        owners = [
            OwnerTotal(owner=row["owner"], count=row["count"])
            for row in connection.exec_driver_sql(
                """SELECT owner, count(*) AS count FROM event_version
                   WHERE member_id = ? AND available_at <= ?
                     AND (superseded_at IS NULL OR superseded_at > ?)
                   GROUP BY owner ORDER BY count DESC, owner""",
                (member_id, boundary, boundary),
            ).mappings()
            if row["owner"] is not None
        ]
        filings = connection.exec_driver_sql(
            """SELECT count(*) FROM source_row
               WHERE table_name = 'political_filings'
                 AND json_extract(payload_json, '$.memberId') = ?
                 AND json_extract(payload_json, '$.availableAt') <= ?""",
            (member_id, filing_boundary),
        ).scalar_one()
        recent_filings = [
            FilingEvidence(
                doc_id=row["doc_id"],
                filing_date=date.fromisoformat(row["filing_date"]),
                available_at=datetime.fromisoformat(row["available_at"]).replace(
                    tzinfo=UTC
                ),
                source_url=row["source_url"],
            )
            for row in connection.exec_driver_sql(
                """SELECT json_extract(payload_json, '$.docId') AS doc_id,
                          json_extract(payload_json, '$.filingDate') AS filing_date,
                          json_extract(payload_json, '$.availableAt') AS available_at,
                          json_extract(payload_json, '$.sourceUrl') AS source_url
                   FROM source_row WHERE table_name = 'political_filings'
                     AND json_extract(payload_json, '$.memberId') = ?
                     AND json_extract(payload_json, '$.availableAt') <= ?
                   ORDER BY available_at DESC, doc_id LIMIT 5""",
                (member_id, filing_boundary),
            ).mappings()
        ]
        profile = MemberProfileData(
            member_id=totals["member_id"],
            display_name=totals["display_name"],
            chamber=totals["chamber"],
            event_count=totals["event_count"],
            purchase_count=totals["purchase_count"],
            sale_count=totals["sale_count"],
            distinct_tickers=totals["distinct_tickers"],
            filing_count=filings,
            first_transaction_date=None
            if totals["first_transaction_date"] is None
            else date.fromisoformat(totals["first_transaction_date"]),
            last_transaction_date=None
            if totals["last_transaction_date"] is None
            else date.fromisoformat(totals["last_transaction_date"]),
            first_available_at=datetime.fromisoformat(totals["first_available_at"]),
            last_available_at=datetime.fromisoformat(totals["last_available_at"]),
            owner_counts=tuple(owners),
            recent_filings=tuple(recent_filings),
        )
    except (SQLAlchemyError, ValueError) as exc:
        return failure(QueryOperationFailed(str(exc)))
    return success(profile)
