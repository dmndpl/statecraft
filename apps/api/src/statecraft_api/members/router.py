from datetime import UTC, datetime
from typing import Annotated, assert_never

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from returns.result import Failure, Success
from sqlalchemy.engine import Engine

from statecraft_api.database import get_database_engine
from statecraft_api.disclosures.result import variants
from statecraft_api.members.api_models import (
    FilingReference,
    MemberErrorResponse,
    MemberProfile,
    MemberSearchItem,
    MemberSearchResponse,
    OwnerCount,
)
from statecraft_api.members.queries import get_member_profile, search_members

router = APIRouter(prefix="/api/members", tags=["members"])


@router.get(
    "",
    response_model=MemberSearchResponse,
    responses={500: {"model": MemberErrorResponse}},
)
def find_members(
    engine: Annotated[Engine, Depends(get_database_engine)],
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> MemberSearchResponse:
    term = q.strip()
    if not term:
        raise HTTPException(status_code=422, detail="q must contain a name or ID")
    with engine.connect() as connection:
        result = search_members(connection, term, limit, datetime.now(UTC))
    match variants(result):
        case Success(items):
            return MemberSearchResponse(
                items=[
                    MemberSearchItem(
                        member_id=item.member_id,
                        display_name=item.display_name,
                        chamber=item.chamber,
                        event_count=item.event_count,
                    )
                    for item in items
                ]
            )
        case Failure():
            raise HTTPException(status_code=500, detail="Member search failed")
        case _ as unreachable:
            assert_never(unreachable)


@router.get(
    "/{member_id}",
    response_model=MemberProfile,
    responses={
        404: {"model": MemberErrorResponse},
        500: {"model": MemberErrorResponse},
    },
)
def get_member(
    engine: Annotated[Engine, Depends(get_database_engine)],
    member_id: Annotated[str, Path(pattern=r"^[A-Z][0-9]{6}$")],
) -> MemberProfile:
    with engine.connect() as connection:
        result = get_member_profile(connection, member_id, datetime.now(UTC))
    match variants(result):
        case Success(profile):
            if profile is None:
                raise HTTPException(status_code=404, detail="Member not found")
            return MemberProfile(
                member_id=profile.member_id,
                display_name=profile.display_name,
                chamber=profile.chamber,
                event_count=profile.event_count,
                purchase_count=profile.purchase_count,
                sale_count=profile.sale_count,
                distinct_tickers=profile.distinct_tickers,
                filing_count=profile.filing_count,
                first_transaction_date=profile.first_transaction_date,
                last_transaction_date=profile.last_transaction_date,
                first_available_at=profile.first_available_at,
                last_available_at=profile.last_available_at,
                owner_counts=[
                    OwnerCount(owner=item.owner, count=item.count)
                    for item in profile.owner_counts
                ],
                recent_filings=[
                    FilingReference(
                        doc_id=item.doc_id,
                        filing_date=item.filing_date,
                        available_at=item.available_at,
                        source_url=item.source_url,
                    )
                    for item in profile.recent_filings
                ],
            )
        case Failure():
            raise HTTPException(status_code=500, detail="Member profile query failed")
        case _ as unreachable:
            assert_never(unreachable)
