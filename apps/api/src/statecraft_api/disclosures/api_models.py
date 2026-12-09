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
