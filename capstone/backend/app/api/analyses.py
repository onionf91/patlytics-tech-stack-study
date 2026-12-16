from collections.abc import AsyncIterable
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import repo
from app.db.engine import SessionMaker, get_session, get_sessionmaker
from app.db.models import Analysis, Likelihood
from app.llm.base import VerdictLLM
from app.llm.factory import get_llm
from app.pipeline import run_analysis
from app.schemas import (
    AnalysisCreate,
    AnalysisDetail,
    AnalysisEvent,
    AnalysisPage,
    AnalysisSummary,
    CompanyDetail,
    CompanyOut,
    PatentDetail,
    PatentSummary,
)

router = APIRouter(prefix="/analyses", tags=["analyses"])

_LIKELIHOOD_RANK = {Likelihood.HIGH: 3, Likelihood.MEDIUM: 2, Likelihood.LOW: 1, Likelihood.NONE: 0}


@dataclass
class AnalysisInputs:
    patent: PatentDetail
    company: CompanyDetail


async def load_inputs(
    body: AnalysisCreate, session: AsyncSession = Depends(get_session)
) -> AnalysisInputs:
    """Resolve and validate the request before the stream starts.

    Dependencies run before the first byte is sent, so a bad id is still an
    ordinary 404 here. Inside the stream it could only be an in-band error event.
    The result is plain data, detached from this short-lived session.
    """
    patent = await repo.get_patent(session, body.patent_id)
    if patent is None:
        raise HTTPException(status_code=404, detail=f"Patent {body.patent_id} not found")
    company = await repo.get_company(session, body.company_id)
    if company is None:
        raise HTTPException(status_code=404, detail=f"Company {body.company_id} not found")
    if not company.products:
        raise HTTPException(status_code=422, detail=f"{company.name} has no products to analyze")
    return AnalysisInputs(
        patent=PatentDetail.model_validate(patent),
        company=CompanyDetail.model_validate(company),
    )


@router.post("", response_class=EventSourceResponse)
async def create_analysis(
    inputs: AnalysisInputs = Depends(load_inputs),
    sessionmaker: SessionMaker = Depends(get_sessionmaker),
    llm: VerdictLLM = Depends(get_llm),
    settings: Settings = Depends(get_settings),
) -> AsyncIterable[AnalysisEvent]:
    """Run an analysis and stream its progress as server-sent events."""
    async for event in run_analysis(
        sessionmaker=sessionmaker,
        llm=llm,
        patent=inputs.patent,
        company=inputs.company,
        max_concurrency=settings.llm_max_concurrency,
    ):
        yield ServerSentEvent(data=event, event=event.event)


def _summary(analysis: Analysis) -> AnalysisSummary:
    likelihoods = [r.likelihood for r in analysis.results if r.likelihood is not None]
    return AnalysisSummary(
        id=analysis.id,
        status=analysis.status,
        model_name=analysis.model_name,
        created_at=analysis.created_at,
        completed_at=analysis.completed_at,
        patent=PatentSummary.model_validate(analysis.patent),
        company=CompanyOut.model_validate(analysis.company),
        top_likelihood=max(likelihoods, key=_LIKELIHOOD_RANK.__getitem__, default=None),
    )


@router.get("")
async def list_analyses(
    before: int | None = Query(default=None, description="Return analyses with an id below this."),
    limit: int = Query(default=20, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
) -> AnalysisPage:
    rows, next_before = await repo.list_analyses(session, before=before, limit=limit)
    return AnalysisPage(items=[_summary(row) for row in rows], next_before=next_before)


@router.get("/{analysis_id}")
async def get_analysis(
    analysis_id: int, session: AsyncSession = Depends(get_session)
) -> AnalysisDetail:
    analysis = await repo.get_analysis(session, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Analysis {analysis_id} not found")
    return analysis
