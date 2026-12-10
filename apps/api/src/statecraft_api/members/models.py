from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class MemberMatch:
    member_id: str
    display_name: str
    chamber: str
    event_count: int


@dataclass(frozen=True)
class OwnerTotal:
    owner: str
    count: int


@dataclass(frozen=True)
class FilingEvidence:
    doc_id: str
    filing_date: date
    available_at: datetime
    source_url: str


@dataclass(frozen=True)
class MemberProfileData:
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
    owner_counts: tuple[OwnerTotal, ...]
    recent_filings: tuple[FilingEvidence, ...]
