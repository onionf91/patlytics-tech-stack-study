"""Query functions. Helpers add and flush; callers own the transaction."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Analysis, AnalysisResult, AnalysisStatus, Company, Patent


async def list_patents(session: AsyncSession) -> list[Patent]:
    result = await session.execute(select(Patent).order_by(Patent.publication_number))
    return list(result.scalars())


async def get_patent(session: AsyncSession, patent_id: int) -> Patent | None:
    result = await session.execute(
        select(Patent).where(Patent.id == patent_id).options(selectinload(Patent.claims))
    )
    return result.scalar_one_or_none()


async def list_companies(session: AsyncSession) -> list[Company]:
    result = await session.execute(select(Company).order_by(Company.name))
    return list(result.scalars())


async def get_company(session: AsyncSession, company_id: int) -> Company | None:
    result = await session.execute(
        select(Company).where(Company.id == company_id).options(selectinload(Company.products))
    )
    return result.scalar_one_or_none()


async def list_analyses(
    session: AsyncSession, *, before: int | None, limit: int
) -> tuple[list[Analysis], int | None]:
    """Keyset pagination on the primary key, newest first."""
    stmt = (
        select(Analysis)
        .options(
            selectinload(Analysis.patent),
            selectinload(Analysis.company),
            selectinload(Analysis.results),
        )
        .order_by(Analysis.id.desc())
        .limit(limit + 1)
    )
    if before is not None:
        stmt = stmt.where(Analysis.id < before)
    rows = list((await session.execute(stmt)).scalars())
    has_more = len(rows) > limit
    rows = rows[:limit]
    return rows, (rows[-1].id if has_more else None)


async def get_analysis(session: AsyncSession, analysis_id: int) -> Analysis | None:
    result = await session.execute(
        select(Analysis)
        .where(Analysis.id == analysis_id)
        .options(
            selectinload(Analysis.patent).selectinload(Patent.claims),
            selectinload(Analysis.company),
            selectinload(Analysis.results).selectinload(AnalysisResult.product),
        )
    )
    return result.scalar_one_or_none()


async def fail_running_analyses(session: AsyncSession) -> int:
    """Mark analyses left 'running' by a stopped process or dropped stream as failed."""
    result = await session.execute(
        update(Analysis)
        .where(Analysis.status == AnalysisStatus.RUNNING)
        .values(status=AnalysisStatus.FAILED)
    )
    return result.rowcount
