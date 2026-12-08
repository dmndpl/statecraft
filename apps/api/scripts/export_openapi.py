import json
from pathlib import Path

from statecraft_api.main import app


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    output = root / "apps" / "web" / "src" / "api" / "openapi.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
