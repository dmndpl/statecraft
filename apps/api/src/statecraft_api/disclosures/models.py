from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

TableName = Literal["political_filings", "political_trades", "political_trade_events"]


@dataclass(frozen=True)
class TradeEvent:
    event_id: str
    version: int
    chamber: str
    member_id: str | None
    display_name: str | None
    action: str
    owner: str | None
    transaction_date: date | None
    ticker: str | None
    asset_description: str | None
    amount_low: Decimal | None
    amount_high: Decimal | None
    available_at: datetime
    superseded_at: datetime | None
    source_doc_id: str
    source_url: str


@dataclass(frozen=True)
class TradeEventPageData:
    items: tuple[TradeEvent, ...]
    total: int
    limit: int
    offset: int
    as_of: datetime


@dataclass(frozen=True)
class MemberCount:
    member_id: str
    display_name: str
    count: int


@dataclass(frozen=True)
class TickerCount:
    ticker: str
    count: int


@dataclass(frozen=True)
class AmountCount:
    amount_low: Decimal | None
    amount_high: Decimal | None
    count: int


@dataclass(frozen=True)
class TradeEventSummaryData:
    total: int
    purchases: int
    sales: int
    distinct_members: int
    distinct_tickers: int
    members: tuple[MemberCount, ...]
    tickers: tuple[TickerCount, ...]
    amounts: tuple[AmountCount, ...]
    as_of: datetime


@dataclass(frozen=True)
class TradeEventTimeBucketData:
    period: str
    total: int
    purchases: int
    sales: int
    amount_low_total: Decimal | None
    amount_high_total: Decimal | None
    amount_events: int


@dataclass(frozen=True)
class TradeEventTimeseriesData:
    granularity: Literal["year", "month"]
    points: tuple[TradeEventTimeBucketData, ...]
    as_of: datetime
