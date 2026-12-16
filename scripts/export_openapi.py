"""Export FastAPI's generated OpenAPI document as the versioned API contract."""

import json
from pathlib import Path

from src.main import app


def main() -> None:
    output = Path(__file__).resolve().parents[1] / "docs" / "openapi.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
