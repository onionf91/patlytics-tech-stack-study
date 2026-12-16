from tests.conftest import ids


async def test_lists_seeded_catalog(client):
    patents = (await client.get("/patents")).json()
    companies = (await client.get("/companies")).json()
    assert [p["publication_number"] for p in patents] == ["XX-0000001-A1", "XX-0000002-B2"]
    assert len(companies) == 3


async def test_patent_detail_has_claims_in_order(client):
    patent_id = (await ids(client))["XX-0000001-A1"]
    detail = (await client.get(f"/patents/{patent_id}")).json()
    assert [c["number"] for c in detail["claims"]] == [1, 2, 3, 4, 5]


async def test_unknown_ids_are_404(client):
    assert (await client.get("/patents/999")).status_code == 404
    assert (await client.get("/companies/999")).status_code == 404
    assert (await client.get("/analyses/999")).status_code == 404


async def test_seed_is_idempotent(sessionmaker):
    import json

    from app.seed import SAMPLE_PATH, seed

    async with sessionmaker() as session, session.begin():
        assert await seed(session, json.loads(SAMPLE_PATH.read_text())) == (0, 0)
