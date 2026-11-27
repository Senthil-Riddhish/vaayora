"""Write the API's OpenAPI schema to a file (used by the frontend's `npm run gen:api`).

Usage (from backend/): python -m app.export_openapi ../frontend/openapi.json
Uses blank settings, so no secret ever ends up in the schema.
"""

import json
import sys
from pathlib import Path

from app.config import Settings
from app.main import create_app


def export(path: Path) -> None:
    app = create_app(Settings(_env_file=None, app_env="development"))
    path.write_text(
        json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    export(Path(sys.argv[1]))
