"""Load the sample catalog. Safe to run more than once.

uv run python -m app.seed
"""

import asyncio
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.engine import get_sessionmaker
from app.db.models import Claim, Company, Patent, Product

SAMPLE_PATH = Path(__file__).parent / "data" / "sample_catalog.json"


async def seed(session: AsyncSession, catalog: dict) -> tuple[int, int]:
    """Insert patents and companies that are not present yet. Returns how many were added."""
    existing_patents = set((await session.execute(select(Patent.publication_number))).scalars())
    existing_companies = set((await session.execute(select(Company.name))).scalars())
    added_patents = added_companies = 0

    for item in catalog["patents"]:
        if item["publication_number"] in existing_patents:
            continue
        session.add(
            Patent(
                publication_number=item["publication_number"],
                title=item["title"],
                abstract=item["abstract"],
                assignee=item["assignee"],
                claims=[Claim(number=c["number"], text=c["text"]) for c in item["claims"]],
            )
        )
        added_patents += 1

    for item in catalog["companies"]:
        if item["name"] in existing_companies:
            continue
        session.add(
            Company(
                name=item["name"],
                products=[
                    Product(name=p["name"], description=p["description"]) for p in item["products"]
                ],
            )
        )
        added_companies += 1

    await session.flush()
    return added_patents, added_companies


async def main() -> None:
    catalog = json.loads(SAMPLE_PATH.read_text())
    async with get_sessionmaker()() as session, session.begin():
        patents, companies = await seed(session, catalog)
    print(f"added {patents} patents and {companies} companies")


if __name__ == "__main__":
    asyncio.run(main())
