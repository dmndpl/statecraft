import hashlib
import json
import re
from pathlib import Path
from urllib.request import urlopen

from pydantic import ValidationError
from returns.result import Result

from statecraft_api.disclosures.errors import (
    InvalidRevision,
    ManifestInvalid,
    ManifestUnavailable,
    RevisionLookupFailed,
    RevisionResponseInvalid,
    SourceChecksumMismatch,
    SourceError,
    SourcePathInvalid,
    SourceUnavailable,
)
from statecraft_api.disclosures.models import SnapshotManifest, SourceFile
from statecraft_api.disclosures.result import failure, success

DATASET = "austin-starks/congressional-stock-trades"
BASE_URL = f"https://huggingface.co/datasets/{DATASET}/resolve"


def _download(url: str) -> bytes:
    with urlopen(url, timeout=60) as response:
        content: bytes = response.read()
        return content


def fetch_manifest(
    revision: str,
) -> Result[tuple[SnapshotManifest, bytes], SourceError]:
    if re.fullmatch(r"[0-9a-f]{40}", revision) is None:
        return failure(InvalidRevision(revision))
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
    revision: str, source: SourceFile, cache_dir: Path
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


def resolve_revision() -> Result[str, SourceError]:
    url = f"https://huggingface.co/api/datasets/{DATASET}/revision/main"
    try:
        payload = json.loads(_download(url))
        revision = payload["sha"]
    except OSError as exc:
        return failure(RevisionLookupFailed(str(exc)))
    except (ValueError, KeyError, TypeError) as exc:
        return failure(RevisionResponseInvalid(str(exc)))
    match revision:
        case str() if len(revision) == 40:
            return success(revision)
        case _:
            return failure(RevisionResponseInvalid("Invalid commit hash"))
