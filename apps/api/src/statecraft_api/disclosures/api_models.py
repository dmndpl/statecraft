from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from statecraft_api.disclosures.models import TableName


class RefreshDisclosureSnapshotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: str = Field(
        pattern=r"^(latest|[0-9a-f]{40})$",
        description="latest, or a pinned 40-character dataset commit",
    )
    force: StrictBool


class ImportedSnapshotResponse(BaseModel):
    revision: str
    status: Literal["imported"]
    counts: dict[TableName, int]


class UnchangedSnapshotResponse(BaseModel):
    revision: str
    status: Literal["unchanged"]


DisclosureSnapshotResponse = Annotated[
    ImportedSnapshotResponse | UnchangedSnapshotResponse, Field(discriminator="status")
]


class RefreshErrorResponse(BaseModel):
    detail: str


class TradeEventResponse(BaseModel):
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
    source_doc_id: str
    source_url: str


class TradeEventPage(BaseModel):
    items: list[TradeEventResponse]
    total: int
    limit: int
    offset: int
    as_of: datetime


class MemberSummary(BaseModel):
    member_id: str
    display_name: str
    count: int


class TickerSummary(BaseModel):
    ticker: str
    count: int


class AmountSummary(BaseModel):
    amount_low: Decimal | None
    amount_high: Decimal | None
    count: int


class TradeEventSummary(BaseModel):
    total: int
    purchases: int
    sales: int
    distinct_members: int
    distinct_tickers: int
    members: list[MemberSummary]
    tickers: list[TickerSummary]
    amounts: list[AmountSummary]
    as_of: datetime


class TradeEventTimeBucket(BaseModel):
    period: str
    total: int
    purchases: int
    sales: int
    amount_low_total: Decimal | None
    amount_high_total: Decimal | None
    amount_events: int


class TradeEventTimeseries(BaseModel):
    granularity: Literal["year", "month"]
    points: list[TradeEventTimeBucket]
    as_of: datetime
