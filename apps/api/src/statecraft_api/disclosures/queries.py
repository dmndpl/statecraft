from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal, assert_never

from returns.result import Result
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from statecraft_api.disclosures.errors import QueryOperationFailed
from statecraft_api.disclosures.models import (
    AmountCount,
    MemberCount,
    TickerCount,
    TradeEvent,
    TradeEventPageData,
    TradeEventSummaryData,
    TradeEventTimeBucketData,
    TradeEventTimeseriesData,
)
from statecraft_api.disclosures.result import failure, success

SortBy = Literal["available_at", "transaction_date", "amount_low"]
SortOrder = Literal["asc", "desc"]
Granularity = Literal["year", "month"]


def _order_by(sort_by: SortBy, sort_order: SortOrder) -> str:
    direction = "ASC" if sort_order == "asc" else "DESC"
    match sort_by:
        case "available_at":
            columns = f"available_at {direction}"
        case "transaction_date":
            columns = f"(transaction_date IS NULL) ASC, transaction_date {direction}"
        case "amount_low":
            columns = (
                "((amount_low IS NULL) OR (amount_high IS NULL)) ASC, "
                f"CAST(amount_low AS NUMERIC) {direction}, "
                f"CAST(amount_high AS NUMERIC) {direction}"
            )
        case _ as unreachable:
            assert_never(unreachable)
    return f"{columns}, event_id ASC, version ASC"


def _where(
    as_of: datetime,
    member_id: str | None,
    member_name: str | None,
    ticker: str | None,
    action: str | None,
    chamber: str | None,
    available_from: date | None,
    available_to: date | None,
) -> tuple[str, tuple[str, ...]]:
    boundary = as_of.astimezone(UTC).isoformat()
    clauses = ["available_at <= ?", "(superseded_at IS NULL OR superseded_at > ?)"]
    values = [boundary, boundary]
    if available_from is not None:
        clauses.append("available_at >= ?")
        values.append(f"{available_from.isoformat()}T00:00:00+00:00")
    if available_to is not None and available_to < date.max:
        clauses.append("available_at < ?")
        values.append(
            f"{(available_to + timedelta(days=1)).isoformat()}T00:00:00+00:00"
        )
    if member_name is not None:
        clauses.append("instr(lower(display_name), lower(?)) > 0")
        values.append(member_name)
    for column, value in (
        ("member_id", member_id),
        ("ticker", ticker),
        ("action", action),
        ("chamber", chamber),
    ):
        if value is not None:
            clauses.append(f"{column} = ?")
            values.append(value)
    return " AND ".join(clauses), tuple(values)


def list_trade_events(
    connection: Connection,
    as_of: datetime,
    member_id: str | None,
    member_name: str | None,
    ticker: str | None,
    action: str | None,
    chamber: str | None,
    available_from: date | None,
    available_to: date | None,
    limit: int,
    offset: int,
    sort_by: SortBy,
    sort_order: SortOrder,
) -> Result[TradeEventPageData, QueryOperationFailed]:
    where, values = _where(
        as_of,
        member_id,
        member_name,
        ticker,
        action,
        chamber,
        available_from,
        available_to,
    )
    order_by = _order_by(sort_by, sort_order)
    try:
        total = connection.exec_driver_sql(
            f"SELECT count(*) FROM event_version WHERE {where}", values
        ).scalar_one()
        rows = connection.exec_driver_sql(
            f"""SELECT event_id, version, chamber, member_id, display_name,
                    action, owner, transaction_date, ticker, asset_description,
                    amount_low, amount_high, available_at, superseded_at,
                    source_doc_id, source_url
                FROM event_version WHERE {where}
                ORDER BY {order_by} LIMIT ? OFFSET ?""",
            (*values, limit, offset),
        ).mappings()
        items = [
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
    return success(
        TradeEventPageData(
            items=tuple(items), total=total, limit=limit, offset=offset, as_of=as_of
        )
    )


def summarize_trade_events(
    connection: Connection,
    as_of: datetime,
    member_id: str | None,
    member_name: str | None,
    ticker: str | None,
    action: str | None,
    chamber: str | None,
    available_from: date | None,
    available_to: date | None,
) -> Result[TradeEventSummaryData, QueryOperationFailed]:
    where, values = _where(
        as_of,
        member_id,
        member_name,
        ticker,
        action,
        chamber,
        available_from,
        available_to,
    )
    try:
        totals = (
            connection.exec_driver_sql(
                f"""SELECT count(*) AS total,
                    coalesce(sum(action = 'purchase'), 0) AS purchases,
                    coalesce(sum(action = 'sale'), 0) AS sales,
                    count(DISTINCT member_id) AS distinct_members,
                    count(DISTINCT ticker) AS distinct_tickers
                FROM event_version WHERE {where}""",
                values,
            )
            .mappings()
            .one()
        )
        members = [
            MemberCount(
                member_id=row["member_id"],
                display_name=row["display_name"],
                count=row["count"],
            )
            for row in connection.exec_driver_sql(
                f"""SELECT member_id, max(display_name) AS display_name,
                        count(*) AS count FROM event_version WHERE {where}
                    GROUP BY member_id ORDER BY count DESC, member_id LIMIT 10""",
                values,
            ).mappings()
            if row["member_id"] is not None
        ]
        tickers = [
            TickerCount(ticker=row["ticker"], count=row["count"])
            for row in connection.exec_driver_sql(
                f"""SELECT ticker, count(*) AS count FROM event_version
                    WHERE {where} AND ticker IS NOT NULL
                    GROUP BY ticker ORDER BY count DESC, ticker LIMIT 10""",
                values,
            ).mappings()
        ]
        amounts = [
            AmountCount(
                amount_low=None
                if row["amount_low"] is None
                else Decimal(row["amount_low"]),
                amount_high=None
                if row["amount_high"] is None
                else Decimal(row["amount_high"]),
                count=row["count"],
            )
            for row in connection.exec_driver_sql(
                f"""SELECT amount_low, amount_high, count(*) AS count
                    FROM event_version WHERE {where}
                    GROUP BY amount_low, amount_high
                    ORDER BY count DESC, amount_low, amount_high LIMIT 10""",
                values,
            ).mappings()
        ]
    except (SQLAlchemyError, ValueError) as exc:
        return failure(QueryOperationFailed(str(exc)))
    return success(
        TradeEventSummaryData(
            total=totals["total"],
            purchases=totals["purchases"],
            sales=totals["sales"],
            distinct_members=totals["distinct_members"],
            distinct_tickers=totals["distinct_tickers"],
            members=tuple(members),
            tickers=tuple(tickers),
            amounts=tuple(amounts),
            as_of=as_of,
        )
    )


def _fill_periods(
    points: list[TradeEventTimeBucketData], granularity: Granularity
) -> list[TradeEventTimeBucketData]:
    if not points:
        return []
    by_period = {point.period: point for point in points}
    first = points[0].period
    last = points[-1].period
    cursor = date.fromisoformat(
        f"{first}-01" if granularity == "month" else f"{first}-01-01"
    )
    end = date.fromisoformat(
        f"{last}-01" if granularity == "month" else f"{last}-01-01"
    )
    filled: list[TradeEventTimeBucketData] = []
    while cursor <= end:
        period = cursor.strftime("%Y-%m" if granularity == "month" else "%Y")
        filled.append(
            by_period.get(
                period,
                TradeEventTimeBucketData(
                    period=period,
                    total=0,
                    purchases=0,
                    sales=0,
                    amount_low_total=None,
                    amount_high_total=None,
                    amount_events=0,
                ),
            )
        )
        if granularity == "year":
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(
                cursor.year + (1 if cursor.month == 12 else 0),
                1 if cursor.month == 12 else cursor.month + 1,
                1,
            )
    return filled


def trade_event_timeseries(
    connection: Connection,
    as_of: datetime,
    member_id: str | None,
    member_name: str | None,
    ticker: str | None,
    action: str | None,
    chamber: str | None,
    available_from: date | None,
    available_to: date | None,
    granularity: Granularity,
) -> Result[TradeEventTimeseriesData, QueryOperationFailed]:
    where, values = _where(
        as_of,
        member_id,
        member_name,
        ticker,
        action,
        chamber,
        available_from,
        available_to,
    )
    length = 4 if granularity == "year" else 7
    try:
        amounts: dict[str, tuple[Decimal, Decimal, int]] = {}
        for row in connection.exec_driver_sql(
            f"""SELECT substr(available_at, 1, {length}) AS period,
                    amount_low, amount_high
                FROM event_version WHERE {where}
                    AND amount_low IS NOT NULL AND amount_high IS NOT NULL""",
            values,
        ).mappings():
            period = row["period"]
            low, high, count = amounts.get(period, (Decimal(0), Decimal(0), 0))
            amounts[period] = (
                low + Decimal(row["amount_low"]),
                high + Decimal(row["amount_high"]),
                count + 1,
            )
        points = [
            TradeEventTimeBucketData(
                period=row["period"],
                total=row["total"],
                purchases=row["purchases"],
                sales=row["sales"],
                amount_low_total=amounts[row["period"]][0]
                if row["period"] in amounts
                else None,
                amount_high_total=amounts[row["period"]][1]
                if row["period"] in amounts
                else None,
                amount_events=amounts[row["period"]][2]
                if row["period"] in amounts
                else 0,
            )
            for row in connection.exec_driver_sql(
                f"""SELECT substr(available_at, 1, {length}) AS period,
                        count(*) AS total,
                        coalesce(sum(action = 'purchase'), 0) AS purchases,
                        coalesce(sum(action = 'sale'), 0) AS sales
                    FROM event_version WHERE {where}
                    GROUP BY period ORDER BY period""",
                values,
            ).mappings()
        ]
        filled = _fill_periods(points, granularity)
    except (SQLAlchemyError, ValueError) as exc:
        return failure(QueryOperationFailed(str(exc)))
    return success(
        TradeEventTimeseriesData(
            granularity=granularity, points=tuple(filled), as_of=as_of
        )
    )
