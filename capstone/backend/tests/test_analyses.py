import asyncio
import time

import pytest

from app.db import repo
from app.db.models import Analysis, AnalysisStatus, Likelihood
from app.llm.fake import FakeVerdictLLM
from app.schemas import ProductVerdict
from tests.conftest import ids, parse_sse


async def run(client, patent: str, company: str) -> list[dict]:
    lookup = await ids(client)
    response = await client.post(
        "/analyses", json={"patent_id": lookup[patent], "company_id": lookup[company]}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return parse_sse(response.text)


async def test_stream_event_order_and_content(client):
    events = await run(client, "XX-0000001-A1", "Brightcart Example Co")

    assert [e["event"] for e in events] == [
        "analysis-started",
        *["product-result"] * 4,
        "stream-end",
    ]
    started, end = events[0], events[-1]
    assert [c["number"] for c in started["patent"]["claims"]] == [1, 2, 3, 4, 5]
    assert len(started["products"]) == 4
    assert end["status"] == "completed"

    by_name = {e["result"]["product"]["name"]: e["result"] for e in events[1:-1]}
    assert by_name["Brightcart Mobile"]["likelihood"] == "high"
    assert {1, 2} <= set(by_name["Brightcart Mobile"]["relevant_claims"])
    assert by_name["Brightcart Analytics"]["likelihood"] == "none"
    assert by_name["Brightcart Analytics"]["relevant_claims"] == []


async def test_saved_analysis_matches_what_was_streamed(client):
    events = await run(client, "XX-0000002-B2", "Voltway Example Motors")
    analysis_id = events[-1]["analysis_id"]

    detail = (await client.get(f"/analyses/{analysis_id}")).json()

    assert detail["status"] == "completed"
    assert detail["completed_at"] is not None
    assert detail["patent"] == events[0]["patent"]
    streamed = sorted((e["result"] for e in events[1:-1]), key=lambda r: r["product"]["id"])
    saved = sorted(detail["results"], key=lambda r: r["product"]["id"])
    assert saved == streamed


async def test_every_cited_claim_exists(client):
    events = await run(client, "XX-0000002-B2", "Voltway Example Motors")
    valid = {c["number"] for c in events[0]["patent"]["claims"]}
    for event in events[1:-1]:
        assert set(event["result"]["relevant_claims"]) <= valid


async def test_unknown_inputs_fail_before_the_stream_starts(client):
    lookup = await ids(client)
    response = await client.post(
        "/analyses", json={"patent_id": 999, "company_id": lookup["Brightcart Example Co"]}
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Patent 999 not found"
    assert (await client.get("/analyses")).json()["items"] == []


async def test_one_failing_product_does_not_end_the_run(client, llm, monkeypatch):
    original = llm.judge

    async def flaky(*, patent, product):
        if product.name == "Brightcart Scan":
            raise RuntimeError("provider unavailable")
        return await original(patent=patent, product=product)

    monkeypatch.setattr(llm, "judge", flaky)
    events = await run(client, "XX-0000001-A1", "Brightcart Example Co")

    assert events[-1] == {
        "event": "stream-end",
        "analysis_id": events[0]["analysis_id"],
        "status": "completed",
    }
    failed = [e["result"] for e in events[1:-1] if e["result"]["error"]]
    assert [r["product"]["name"] for r in failed] == ["Brightcart Scan"]
    assert failed[0]["likelihood"] is None
    assert failed[0]["error"] == "RuntimeError: provider unavailable"


async def test_run_is_failed_when_every_product_fails(client, llm, monkeypatch):
    async def broken(*, patent, product):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(llm, "judge", broken)
    events = await run(client, "XX-0000001-A1", "Tidepool Example Software")
    assert events[-1]["status"] == "failed"
    summary = (await client.get("/analyses")).json()["items"][0]
    assert summary["status"] == "failed"
    assert summary["top_likelihood"] is None


class SlowLLM(FakeVerdictLLM):
    """Records how many judgments overlap, and takes a fixed time for each."""

    def __init__(self, delay: float):
        super().__init__(delay=delay)
        self.active = 0
        self.peak = 0

    async def judge(self, *, patent, product):
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            return await super().judge(patent=patent, product=product)
        finally:
            self.active -= 1


@pytest.fixture
def slow_llm() -> SlowLLM:
    return SlowLLM(delay=0.2)


async def test_products_run_concurrently_up_to_the_cap(client, slow_llm, monkeypatch):
    from app.llm.factory import get_llm
    from app.main import app

    app.dependency_overrides[get_llm] = lambda: slow_llm
    started = time.perf_counter()
    events = await run(client, "XX-0000001-A1", "Brightcart Example Co")  # 4 products
    elapsed = time.perf_counter() - started

    assert events[-1]["status"] == "completed"
    assert slow_llm.peak == 3  # the default PC_LLM_MAX_CONCURRENCY
    assert elapsed < 0.2 * 4  # faster than judging the four one after another


async def test_two_analyses_do_not_stall_each_other(client, slow_llm):
    from app.llm.factory import get_llm
    from app.main import app

    app.dependency_overrides[get_llm] = lambda: slow_llm
    started = time.perf_counter()
    first, second = await asyncio.gather(
        run(client, "XX-0000002-B2", "Tidepool Example Software"),  # 2 products
        run(client, "XX-0000001-A1", "Tidepool Example Software"),
    )
    elapsed = time.perf_counter() - started

    assert first[-1]["status"] == second[-1]["status"] == "completed"
    assert first[-1]["analysis_id"] != second[-1]["analysis_id"]
    # Each run alone takes about one delay. Run one after the other they would take two.
    assert elapsed < 0.2 * 2


async def test_history_is_paginated_newest_first(client):
    for _ in range(3):
        await run(client, "XX-0000001-A1", "Tidepool Example Software")

    page1 = (await client.get("/analyses", params={"limit": 2})).json()
    page2 = (
        await client.get("/analyses", params={"limit": 2, "before": page1["next_before"]})
    ).json()

    assert [a["id"] for a in page1["items"]] == [3, 2]
    assert page1["next_before"] == 2
    assert [a["id"] for a in page2["items"]] == [1]
    assert page2["next_before"] is None
    assert page1["items"][0]["top_likelihood"] == "high"  # Tidepool Lists against claim 5
    assert (await client.get("/analyses", params={"limit": 51})).status_code == 422


async def test_interrupted_analyses_are_marked_failed(sessionmaker):
    async with sessionmaker() as session:
        session.add(
            Analysis(patent_id=1, company_id=1, status=AnalysisStatus.RUNNING, model_name="x")
        )
        await session.commit()
        assert await repo.fail_running_analyses(session) == 1
        await session.commit()
        assert (await repo.get_analysis(session, 1)).status is AnalysisStatus.FAILED


def verdict(context=None, **overrides):
    data = {"likelihood": "high", "relevant_claims": [1, 2], "explanation": "Reads on [1] and [2]."}
    return ProductVerdict.model_validate({**data, **overrides}, context=context)


def test_verdict_accepts_existing_claims():
    result = verdict(context={"valid_claims": [1, 2, 3]}, relevant_claims=[2, 1, 2])
    assert result.relevant_claims == [1, 2]
    assert result.likelihood is Likelihood.HIGH


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"relevant_claims": [1, 9]}, "relevant_claims contains claims that do not exist: [9]"),
        (
            {"explanation": "Reads on [1] and [7]."},
            "explanation cites claims that do not exist: [7]",
        ),
        ({"likelihood": "none"}, "relevant_claims must be empty when likelihood is 'none'"),
        ({"relevant_claims": []}, "relevant_claims must list at least one claim"),
    ],
)
def test_verdict_rejects_inconsistent_answers(overrides, message):
    with pytest.raises(ValueError, match=message.replace("[", r"\[").replace("]", r"\]")):
        verdict(context={"valid_claims": [1, 2, 3]}, **overrides)


async def test_timestamps_carry_a_utc_offset(client):
    events = await run(client, "XX-0000001-A1", "Tidepool Example Software")
    detail = (await client.get(f"/analyses/{events[-1]['analysis_id']}")).json()
    assert detail["created_at"].endswith(("Z", "+00:00"))
    assert detail["completed_at"].endswith(("Z", "+00:00"))


async def test_abandoned_stream_marks_the_analysis_failed(sessionmaker, slow_llm):
    from app.pipeline import run_analysis
    from app.schemas import CompanyDetail, PatentDetail

    async with sessionmaker() as session:
        patent = PatentDetail.model_validate(await repo.get_patent(session, 1))
        company = CompanyDetail.model_validate(await repo.get_company(session, 1))

    stream = run_analysis(
        sessionmaker=sessionmaker, llm=slow_llm, patent=patent, company=company, max_concurrency=3
    )
    started = await anext(stream)
    await stream.aclose()  # what the server does when the client disconnects

    async with sessionmaker() as session:
        saved = await repo.get_analysis(session, started.analysis_id)
    assert saved.status is AnalysisStatus.FAILED
    assert saved.results == []
    await asyncio.sleep(0)
    assert slow_llm.active == 0  # the pending judgments were cancelled
