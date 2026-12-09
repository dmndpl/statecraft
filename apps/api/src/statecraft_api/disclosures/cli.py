import argparse
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import assert_never

from returns.result import Failure, Success

from statecraft_api.disclosures.adapters.huggingface import resolve_revision
from statecraft_api.disclosures.adapters.repository import DisclosureRepository
from statecraft_api.disclosures.errors import describe_error
from statecraft_api.disclosures.ingestion import import_snapshot
from statecraft_api.disclosures.result import variants
from statecraft_api.disclosures.values.revision import parse_revision


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Local congressional disclosure research data"
    )
    parser.add_argument(
        "--database", type=Path, default=Path("data/disclosures.sqlite")
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=Path("data/disclosure-sources")
    )
    commands = parser.add_subparsers(dest="command", required=True)
    import_command = commands.add_parser(
        "import", help="Import a verified Hugging Face snapshot"
    )
    import_command.add_argument(
        "--revision", help="40-character Hugging Face commit; defaults to current main"
    )
    import_command.add_argument(
        "--force", action="store_true", help="Rebuild the active revision"
    )
    query_command = commands.add_parser(
        "as-of", help="List event versions public by an ISO timestamp"
    )
    query_command.add_argument("timestamp", type=datetime.fromisoformat)
    query_command.add_argument("--limit", type=int, default=100)
    arguments = parser.parse_args()

    if arguments.command == "import":
        if arguments.revision is None:
            revision_result = resolve_revision()
            match variants(revision_result):
                case Success(revision):
                    pass
                case Failure(error):
                    parser.error(describe_error(error))
                case _ as unreachable:
                    assert_never(unreachable)
        else:
            match variants(parse_revision(arguments.revision)):
                case Success(revision):
                    pass
                case Failure(error):
                    parser.error(describe_error(error))
                case _ as unreachable:
                    assert_never(unreachable)
        result = import_snapshot(
            revision,
            arguments.database,
            arguments.cache_dir,
            datetime.now(UTC),
            force=arguments.force,
        )
        match variants(result):
            case Success(summary):
                print(json.dumps(asdict(summary)))
                return 0
            case Failure(error):
                parser.error(describe_error(error))
            case _ as unreachable:
                assert_never(unreachable)

    if arguments.timestamp.tzinfo is None or arguments.limit < 1:
        parser.error("as-of requires a timezone-aware timestamp and a positive limit")
    repository = DisclosureRepository(arguments.database)
    try:
        query_result = repository.trades_as_of(arguments.timestamp, arguments.limit)
        match variants(query_result):
            case Success(events):
                for event in events:
                    print(json.dumps(asdict(event), default=str))
            case Failure(error):
                parser.error(describe_error(error))
            case _ as unreachable:
                assert_never(unreachable)
    finally:
        repository.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
