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
