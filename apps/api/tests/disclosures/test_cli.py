import sys
from pathlib import Path

from pytest import CaptureFixture, MonkeyPatch

from statecraft_api.disclosures.cli import main


def test_as_of_command_uses_database_engine(
    tmp_path: Path, monkeypatch: MonkeyPatch, capsys: CaptureFixture[str]
) -> None:
    database = tmp_path / "research.sqlite"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "disclosures",
            "--database",
            str(database),
            "as-of",
            "2024-02-15T00:00:00+00:00",
        ],
    )

    assert main() == 0
    assert capsys.readouterr().out == ""
    assert database.exists()
