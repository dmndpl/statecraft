from datetime import date, datetime

from pydantic import BaseModel


class MemberSearchItem(BaseModel):
    member_id: str
    display_name: str
    chamber: str
    event_count: int


class MemberSearchResponse(BaseModel):
    items: list[MemberSearchItem]


class MemberErrorResponse(BaseModel):
    detail: str


class OwnerCount(BaseModel):
    owner: str
    count: int


class FilingReference(BaseModel):
    doc_id: str
    filing_date: date
    available_at: datetime
    source_url: str


class MemberProfile(BaseModel):
    member_id: str
    display_name: str
    chamber: str
    event_count: int
    purchase_count: int
    sale_count: int
    distinct_tickers: int
    filing_count: int
    first_transaction_date: date | None
    last_transaction_date: date | None
    first_available_at: datetime
    last_available_at: datetime
    owner_counts: list[OwnerCount]
    recent_filings: list[FilingReference]
