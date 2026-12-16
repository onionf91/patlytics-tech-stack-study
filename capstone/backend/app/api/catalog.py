from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import repo
from app.db.engine import get_session
from app.schemas import CompanyDetail, CompanyOut, PatentDetail, PatentSummary

router = APIRouter(tags=["catalog"])


@router.get("/patents")
async def list_patents(session: AsyncSession = Depends(get_session)) -> list[PatentSummary]:
    return await repo.list_patents(session)


@router.get("/patents/{patent_id}")
async def get_patent(patent_id: int, session: AsyncSession = Depends(get_session)) -> PatentDetail:
    patent = await repo.get_patent(session, patent_id)
    if patent is None:
        raise HTTPException(status_code=404, detail=f"Patent {patent_id} not found")
    return patent


@router.get("/companies")
async def list_companies(session: AsyncSession = Depends(get_session)) -> list[CompanyOut]:
    return await repo.list_companies(session)


@router.get("/companies/{company_id}")
async def get_company(
    company_id: int, session: AsyncSession = Depends(get_session)
) -> CompanyDetail:
    company = await repo.get_company(session, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail=f"Company {company_id} not found")
    return company
