"""Write the OpenAPI document without starting a server.

uv run python -m app.export_openapi ../openapi.json
"""

import json
import sys
from pathlib import Path

from app.main import app


def render() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(render())
