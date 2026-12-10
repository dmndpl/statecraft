from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, assert_never

from fastapi import APIRouter, Depends, HTTPException, Query
from returns.result import Failure, Success
from sqlalchemy.engine import Engine

from statecraft_api.database import get_database_engine
from statecraft_api.disclosures.adapters.huggingface import resolve_revision
from statecraft_api.disclosures.api_models import (
    DisclosureSnapshotResponse,
    ImportedSnapshotResponse,
    RefreshDisclosureSnapshotRequest,
    RefreshErrorResponse,
    TradeEventPage,
    TradeEventSummary,
    TradeEventTimeseries,
    UnchangedSnapshotResponse,
)
from statecraft_api.disclosures.errors import ImportOperationFailed, describe_error
from statecraft_api.disclosures.ingestion import import_snapshot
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
            return page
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
            return summary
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
            return series
        case Failure():
            raise HTTPException(
                status_code=500, detail="Trade event timeseries query failed"
            )
        case _ as unreachable:
            assert_never(unreachable)
