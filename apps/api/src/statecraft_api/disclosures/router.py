from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, assert_never

from fastapi import APIRouter, Depends, HTTPException, Query
from returns.result import Failure, Success
from sqlalchemy.engine import Engine

from statecraft_api.database import get_database_engine
from statecraft_api.disclosures.adapters.huggingface import resolve_revision
from statecraft_api.disclosures.api_models import (
    AmountSummary,
    DisclosureSnapshotResponse,
    ImportedSnapshotResponse,
    MemberSummary,
    RefreshDisclosureSnapshotRequest,
    RefreshErrorResponse,
    TickerSummary,
    TradeEventPage,
    TradeEventResponse,
    TradeEventSummary,
    TradeEventTimeBucket,
    TradeEventTimeseries,
    UnchangedSnapshotResponse,
)
from statecraft_api.disclosures.errors import ImportOperationFailed, describe_error
from statecraft_api.disclosures.ingestion import import_snapshot
from statecraft_api.disclosures.models import (
    TradeEventPageData,
    TradeEventSummaryData,
    TradeEventTimeseriesData,
)
from statecraft_api.disclosures.queries import (
    Granularity,
    SortBy,
    SortOrder,
    list_trade_events,
    summarize_trade_events,
    trade_event_timeseries,
)
from statecraft_api.disclosures.result import variants
from statecraft_api.disclosures.values.revision import parse_revision

router = APIRouter(prefix="/api/disclosure-snapshots", tags=["disclosures"])
trades_router = APIRouter(prefix="/api/trade-events", tags=["trade events"])
DATA_DIR = Path(__file__).resolve().parents[3] / "data"


@router.post(
    "",
    response_model=DisclosureSnapshotResponse,
    responses={
        502: {"model": RefreshErrorResponse},
        500: {"model": RefreshErrorResponse},
    },
)
def refresh_disclosure_snapshot(
    request: RefreshDisclosureSnapshotRequest,
    engine: Annotated[Engine, Depends(get_database_engine)],
) -> DisclosureSnapshotResponse:
    """Synchronously import the requested disclosure dataset revision."""
    revision_result = (
        resolve_revision()
        if request.revision == "latest"
        else parse_revision(request.revision)
    )
    match variants(revision_result):
        case Success(revision):
            pass
        case Failure(error):
            status_code = 422 if request.revision != "latest" else 502
            raise HTTPException(status_code=status_code, detail=describe_error(error))
        case _ as unreachable:
            assert_never(unreachable)

    result = import_snapshot(
        revision,
        engine,
        DATA_DIR / "disclosure-sources",
        datetime.now(UTC),
        force=request.force,
    )
    match variants(result):
        case Success(summary):
            if summary.skipped:
                return UnchangedSnapshotResponse(
                    revision=summary.revision, status="unchanged"
                )
            return ImportedSnapshotResponse(
                revision=summary.revision, status="imported", counts=summary.counts
            )
        case Failure(ImportOperationFailed()):
            raise HTTPException(status_code=500, detail="Disclosure refresh failed")
        case Failure(error):
            raise HTTPException(status_code=502, detail=describe_error(error))
        case _ as unreachable:
            assert_never(unreachable)


@trades_router.get("", response_model=TradeEventPage)
def get_trade_events(
    engine: Annotated[Engine, Depends(get_database_engine)],
    as_of: datetime | None = None,
    member_id: str | None = None,
    member_name: str | None = None,
    ticker: str | None = None,
    action: str | None = None,
    chamber: str | None = None,
    available_from: date | None = None,
    available_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort_by: SortBy = "available_at",
    sort_order: SortOrder = "desc",
) -> TradeEventPage:
    boundary = _validated_boundary(as_of, available_from, available_to)
    with engine.connect() as connection:
        result = list_trade_events(
            connection,
            boundary,
            member_id,
            member_name,
            ticker,
            action,
            chamber,
            available_from,
            available_to,
            limit,
            offset,
            sort_by,
            sort_order,
        )
    match variants(result):
        case Success(page):
            return _trade_event_page_response(page)
        case Failure():
            raise HTTPException(status_code=500, detail="Trade events query failed")
        case _ as unreachable:
            assert_never(unreachable)


@trades_router.get("/summary", response_model=TradeEventSummary)
def get_trade_event_summary(
    engine: Annotated[Engine, Depends(get_database_engine)],
    as_of: datetime | None = None,
    member_id: str | None = None,
    member_name: str | None = None,
    ticker: str | None = None,
    action: str | None = None,
    chamber: str | None = None,
    available_from: date | None = None,
    available_to: date | None = None,
) -> TradeEventSummary:
    boundary = _validated_boundary(as_of, available_from, available_to)
    with engine.connect() as connection:
        result = summarize_trade_events(
            connection,
            boundary,
            member_id,
            member_name,
            ticker,
            action,
            chamber,
            available_from,
            available_to,
        )
    match variants(result):
        case Success(summary):
            return _trade_event_summary_response(summary)
        case Failure():
            raise HTTPException(
                status_code=500, detail="Trade event summary query failed"
            )
        case _ as unreachable:
            assert_never(unreachable)


def _validated_boundary(
    as_of: datetime | None, available_from: date | None, available_to: date | None
) -> datetime:
    boundary = as_of or datetime.now(UTC)
    if boundary.tzinfo is None:
        raise HTTPException(status_code=422, detail="as_of must include a timezone")
    if available_from is not None and available_to is not None:
        if available_from > available_to:
            raise HTTPException(
                status_code=422,
                detail="available_from must be on or before available_to",
            )
    return boundary


@trades_router.get("/timeseries", response_model=TradeEventTimeseries)
def get_trade_event_timeseries(
    engine: Annotated[Engine, Depends(get_database_engine)],
    as_of: datetime | None = None,
    member_id: str | None = None,
    member_name: str | None = None,
    ticker: str | None = None,
    action: str | None = None,
    chamber: str | None = None,
    available_from: date | None = None,
    available_to: date | None = None,
    granularity: Granularity = "year",
) -> TradeEventTimeseries:
    boundary = _validated_boundary(as_of, available_from, available_to)
    with engine.connect() as connection:
        result = trade_event_timeseries(
            connection,
            boundary,
            member_id,
            member_name,
            ticker,
            action,
            chamber,
            available_from,
            available_to,
            granularity,
        )
    match variants(result):
        case Success(series):
            return _trade_event_timeseries_response(series)
        case Failure():
            raise HTTPException(
                status_code=500, detail="Trade event timeseries query failed"
            )
        case _ as unreachable:
            assert_never(unreachable)


def _trade_event_page_response(page: TradeEventPageData) -> TradeEventPage:
    return TradeEventPage(
        items=[
            TradeEventResponse(
                event_id=event.event_id,
                version=event.version,
                chamber=event.chamber,
                member_id=event.member_id,
                display_name=event.display_name,
                action=event.action,
                owner=event.owner,
                transaction_date=event.transaction_date,
                ticker=event.ticker,
                asset_description=event.asset_description,
                amount_low=event.amount_low,
                amount_high=event.amount_high,
                available_at=event.available_at,
                source_doc_id=event.source_doc_id,
                source_url=event.source_url,
            )
            for event in page.items
        ],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
        as_of=page.as_of,
    )


def _trade_event_summary_response(summary: TradeEventSummaryData) -> TradeEventSummary:
    return TradeEventSummary(
        total=summary.total,
        purchases=summary.purchases,
        sales=summary.sales,
        distinct_members=summary.distinct_members,
        distinct_tickers=summary.distinct_tickers,
        members=[
            MemberSummary(
                member_id=item.member_id,
                display_name=item.display_name,
                count=item.count,
            )
            for item in summary.members
        ],
        tickers=[
            TickerSummary(ticker=item.ticker, count=item.count)
            for item in summary.tickers
        ],
        amounts=[
            AmountSummary(
                amount_low=item.amount_low,
                amount_high=item.amount_high,
                count=item.count,
            )
            for item in summary.amounts
        ],
        as_of=summary.as_of,
    )


def _trade_event_timeseries_response(
    series: TradeEventTimeseriesData,
) -> TradeEventTimeseries:
    return TradeEventTimeseries(
        granularity=series.granularity,
        points=[
            TradeEventTimeBucket(
                period=point.period,
                total=point.total,
                purchases=point.purchases,
                sales=point.sales,
                amount_low_total=point.amount_low_total,
                amount_high_total=point.amount_high_total,
                amount_events=point.amount_events,
            )
            for point in series.points
        ],
        as_of=series.as_of,
    )
