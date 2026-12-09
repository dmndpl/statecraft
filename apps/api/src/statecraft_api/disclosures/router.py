from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, assert_never

from fastapi import APIRouter, Depends, HTTPException
from returns.result import Failure, Success
from sqlalchemy.engine import Engine

from statecraft_api.database import get_database_engine
from statecraft_api.disclosures.adapters.huggingface import resolve_revision
from statecraft_api.disclosures.api_models import (
    DisclosureSnapshotResponse,
    ImportedSnapshotResponse,
    RefreshDisclosureSnapshotRequest,
    RefreshErrorResponse,
    UnchangedSnapshotResponse,
)
from statecraft_api.disclosures.errors import ImportOperationFailed, describe_error
from statecraft_api.disclosures.ingestion import import_snapshot
from statecraft_api.disclosures.result import variants
from statecraft_api.disclosures.values.revision import parse_revision

router = APIRouter(prefix="/api/disclosure-snapshots", tags=["disclosures"])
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
