from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StrictBool,
    StrictInt,
    model_validator,
)

TableName = Literal["political_filings", "political_trades", "political_trade_events"]


class SourceFile(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    public_path: str = Field(
        alias="publicPath",
        pattern=r"^data/(political_filings|political_trades|political_trade_events)/[^/]+\.parquet$",
    )
    size: StrictInt = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SourceYear(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    year: StrictInt = Field(ge=2012)
    files: list[SourceFile] = Field(min_length=1)


class SourceTable(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    rows: StrictInt = Field(ge=0)
    manifests: list[SourceYear] = Field(min_length=1)


class SnapshotAudit(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: StrictBool


class SnapshotManifest(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    schema_version: Literal[2] = Field(alias="schemaVersion")
    dataset: Literal["austin-starks/congressional-stock-trades"]
    generated_at: AwareDatetime = Field(alias="generatedAt")
    audit: SnapshotAudit
    tables: dict[TableName, SourceTable]


class ProviderEvent(BaseModel):
    """Fields needed for research queries; the entire row is retained separately."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    event_id: str = Field(alias="eventId", min_length=1)
    version: StrictInt = Field(gt=0)
    chamber: Literal["house", "senate"]
    member_id: str = Field(alias="memberId", pattern=r"^[A-Z][0-9]{6}$")
    display_name: str = Field(alias="displayName", min_length=1)
    action: Literal["purchase", "sale", "exchange", "unmarked"]
    owner: Literal["self", "spouse", "joint", "dependent_child", "not_indicated"]
    transaction_date: date | None = Field(alias="transactionDate")
    ticker: str | None
    asset_description: str = Field(alias="assetDescription", min_length=1)
    amount_low: Decimal | None = Field(alias="amountLow", ge=0)
    amount_high: Decimal | None = Field(alias="amountHigh", ge=0)
    available_at: datetime = Field(alias="availableAt")
    superseded_at: datetime | None = Field(alias="supersededAt")
    source_doc_id: str = Field(alias="sourceDocId", min_length=1)
    source_url: HttpUrl = Field(alias="sourceUrl")

    @model_validator(mode="after")
    def validate_ranges(self) -> Self:
        if (
            self.amount_low is not None
            and self.amount_high is not None
            and self.amount_low > self.amount_high
        ):
            raise ValueError("amountLow exceeds amountHigh")
        available = (
            self.available_at.replace(tzinfo=UTC)
            if self.available_at.tzinfo is None
            else self.available_at
        )
        if self.superseded_at is not None:
            superseded = (
                self.superseded_at.replace(tzinfo=UTC)
                if self.superseded_at.tzinfo is None
                else self.superseded_at
            )
            if superseded <= available:
                raise ValueError("supersededAt must follow availableAt")
        return self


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
