import re
from typing import NewType

from returns.result import Result

from statecraft_api.disclosures.errors import InvalidRevision
from statecraft_api.disclosures.result import failure, success

DatasetRevision = NewType("DatasetRevision", str)


def parse_revision(raw: str) -> Result[DatasetRevision, InvalidRevision]:
    if re.fullmatch(r"[0-9a-f]{40}", raw) is None:
        return failure(InvalidRevision(raw))
    return success(DatasetRevision(raw))
