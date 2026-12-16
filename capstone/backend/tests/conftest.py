import json
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.engine import SessionMaker, get_sessionmaker
from app.db.models import Base
from app.llm.factory import get_llm
from app.llm.fake import FakeVerdictLLM
from app.main import app
from app.seed import SAMPLE_PATH, seed


@pytest.fixture
async def sessionmaker(tmp_path) -> AsyncIterator[SessionMaker]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session, session.begin():
        await seed(session, json.loads(SAMPLE_PATH.read_text()))
    yield maker
    await engine.dispose()


@pytest.fixture
def llm() -> FakeVerdictLLM:
    return FakeVerdictLLM()


@pytest.fixture
async def client(sessionmaker, llm) -> AsyncIterator[httpx.AsyncClient]:
    """The real app with its database and LLM swapped out through dependency overrides."""
    app.dependency_overrides[get_sessionmaker] = lambda: sessionmaker
    app.dependency_overrides[get_llm] = lambda: llm
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    app.dependency_overrides.clear()


def parse_sse(body: str) -> list[dict]:
    """Decode an SSE body into the JSON payload of each event, keeping the event name."""
    events = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.split("\n") if ": " in line and line[0] != ":"
        )
        if "data" in fields:
            payload = json.loads(fields["data"])
            assert fields.get("event") == payload["event"]
            events.append(payload)
    return events


async def ids(client: httpx.AsyncClient) -> dict[str, int]:
    patents = {p["publication_number"]: p["id"] for p in (await client.get("/patents")).json()}
    companies = {c["name"]: c["id"] for c in (await client.get("/companies")).json()}
    return {**patents, **companies}
