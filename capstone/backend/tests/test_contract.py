import os
import subprocess
import sys
from pathlib import Path

from app.export_openapi import render

BACKEND = Path(__file__).parent.parent
OPENAPI = BACKEND.parent / "openapi.json"


def test_committed_openapi_matches_the_code():
    """The frontend's types are generated from this file, so it must not go stale."""
    assert OPENAPI.read_text() == render(), (
        "openapi.json is out of date; run: uv run python -m app.export_openapi ../openapi.json"
    )


def test_stream_events_are_a_discriminated_union():
    import json

    schemas = json.loads(render())["components"]["schemas"]
    for name, tag in {
        "AnalysisStartedEvent": "analysis-started",
        "ProductResultEvent": "product-result",
        "StreamEndEvent": "stream-end",
        "ErrorEvent": "error",
    }.items():
        assert schemas[name]["properties"]["event"]["const"] == tag


def test_migrations_build_the_schema_the_models_describe(tmp_path):
    env = {**os.environ, "PC_DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'migrated.db'}"}
    for command in (["upgrade", "head"], ["check"]):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *command],
            cwd=BACKEND,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
