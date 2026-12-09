import hashlib
import json
from pathlib import Path
from typing import assert_never
from urllib.request import urlopen

from pydantic import ValidationError
from returns.result import Failure, Result, Success

from statecraft_api.disclosures.errors import (
    ManifestInvalid,
    ManifestUnavailable,
    RevisionLookupFailed,
    RevisionResponseInvalid,
    SourceChecksumMismatch,
    SourceError,
    SourcePathInvalid,
    SourceUnavailable,
)
from statecraft_api.disclosures.provider_schemas import SnapshotManifest, SourceFile
from statecraft_api.disclosures.result import failure, success, variants
from statecraft_api.disclosures.values.revision import DatasetRevision, parse_revision

DATASET = "austin-starks/congressional-stock-trades"
BASE_URL = f"https://huggingface.co/datasets/{DATASET}/resolve"


def _download(url: str) -> bytes:
    with urlopen(url, timeout=60) as response:
        content: bytes = response.read()
        return content


def fetch_manifest(
    revision: DatasetRevision,
) -> Result[tuple[SnapshotManifest, bytes], SourceError]:
    try:
        raw = _download(f"{BASE_URL}/{revision}/snapshot.json")
    except OSError as exc:
        return failure(ManifestUnavailable(str(exc)))
    try:
        manifest = SnapshotManifest.model_validate_json(raw)
    except ValidationError as exc:
        return failure(ManifestInvalid(str(exc)))
    return success((manifest, raw))


def fetch_file(
    revision: DatasetRevision, source: SourceFile, cache_dir: Path
) -> Result[Path, SourceError]:
    if (
        not source.public_path.startswith("data/")
        or ".." in Path(source.public_path).parts
    ):
        return failure(SourcePathInvalid(source.public_path))
    target = cache_dir / f"{source.sha256}.parquet"
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        if target.exists() and _verified(target.read_bytes(), source):
            return success(target)
        raw = _download(f"{BASE_URL}/{revision}/{source.public_path}")
        if not _verified(raw, source):
            return failure(SourceChecksumMismatch(source.public_path))
        temporary = target.with_suffix(".partial")
        temporary.write_bytes(raw)
        temporary.replace(target)
    except OSError as exc:
        return failure(SourceUnavailable(source.public_path, str(exc)))
    return success(target)


def _verified(raw: bytes, source: SourceFile) -> bool:
    return len(raw) == source.size and hashlib.sha256(raw).hexdigest() == source.sha256


def resolve_revision() -> Result[DatasetRevision, SourceError]:
    url = f"https://huggingface.co/api/datasets/{DATASET}/revision/main"
    try:
        payload = json.loads(_download(url))
        revision = payload["sha"]
    except OSError as exc:
        return failure(RevisionLookupFailed(str(exc)))
    except (ValueError, KeyError, TypeError) as exc:
        return failure(RevisionResponseInvalid(str(exc)))
    match revision:
        case str():
            match variants(parse_revision(revision)):
                case Success(valid):
                    return success(valid)
                case Failure(_):
                    return failure(RevisionResponseInvalid("Invalid commit hash"))
                case _ as unreachable:
                    assert_never(unreachable)
        case _:
            return failure(RevisionResponseInvalid("Invalid commit hash"))
