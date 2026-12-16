import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import anyio

from app.db.engine import SessionMaker
from app.db.models import Analysis, AnalysisResult, AnalysisStatus
from app.llm.base import VerdictLLM
from app.schemas import (
    AnalysisStartedEvent,
    CompanyDetail,
    CompanyOut,
    ErrorEvent,
    PatentDetail,
    ProductOut,
    ProductResultEvent,
    ProductResultOut,
    ProductVerdict,
    StreamEndEvent,
)

logger = logging.getLogger(__name__)

PipelineEvent = AnalysisStartedEvent | ProductResultEvent | StreamEndEvent | ErrorEvent


async def run_analysis(
    *,
    sessionmaker: SessionMaker,
    llm: VerdictLLM,
    patent: PatentDetail,
    company: CompanyDetail,
    max_concurrency: int,
) -> AsyncIterator[PipelineEvent]:
    """Judge every product of a company against a patent, yielding progress.

    The generator owns its database session, because it outlives the request
    handler that created it. Each product result is committed as it arrives, so
    an interrupted run keeps what it finished.
    """
    analysis_id: int | None = None
    tasks: list[asyncio.Task[tuple[ProductOut, ProductVerdict | None, str | None]]] = []

    async with sessionmaker() as session:
        try:
            analysis = Analysis(
                patent_id=patent.id,
                company_id=company.id,
                status=AnalysisStatus.RUNNING,
                model_name=llm.name,
            )
            session.add(analysis)
            await session.commit()
            analysis_id = analysis.id

            yield AnalysisStartedEvent(
                analysis_id=analysis_id,
                model_name=llm.name,
                patent=patent,
                company=CompanyOut.model_validate(company),
                products=company.products,
            )

            semaphore = asyncio.Semaphore(max_concurrency)

            async def judge(product: ProductOut):
                async with semaphore:
                    try:
                        verdict = await llm.judge(patent=patent, product=product)
                        return product, verdict, None
                    except Exception as exc:  # one product failing must not end the run
                        logger.exception("judging product %s failed", product.id)
                        return product, None, f"{type(exc).__name__}: {exc}"

            tasks = [asyncio.create_task(judge(product)) for product in company.products]
            failures = 0

            for next_done in asyncio.as_completed(tasks):
                product, verdict, error = await next_done
                failures += error is not None
                session.add(
                    AnalysisResult(
                        analysis_id=analysis_id,
                        product_id=product.id,
                        likelihood=verdict.likelihood if verdict else None,
                        relevant_claims=verdict.relevant_claims if verdict else [],
                        explanation=verdict.explanation if verdict else "",
                        error=error,
                    )
                )
                await session.commit()
                yield ProductResultEvent(
                    analysis_id=analysis_id,
                    result=ProductResultOut(
                        product=product,
                        likelihood=verdict.likelihood if verdict else None,
                        relevant_claims=verdict.relevant_claims if verdict else [],
                        explanation=verdict.explanation if verdict else "",
                        error=error,
                    ),
                )

            all_failed = bool(tasks) and failures == len(tasks)
            analysis.status = AnalysisStatus.FAILED if all_failed else AnalysisStatus.COMPLETED
            analysis.completed_at = datetime.now(UTC)
            await session.commit()
            yield StreamEndEvent(analysis_id=analysis_id, status=analysis.status)

        except Exception as exc:
            # The response status is already 200, so the failure travels in-band.
            logger.exception("analysis %s failed", analysis_id)
            await session.rollback()
            if analysis_id is not None:
                failed = await session.get(Analysis, analysis_id)
                if failed is not None:
                    failed.status = AnalysisStatus.FAILED
                    failed.completed_at = datetime.now(UTC)
                    await session.commit()
            yield ErrorEvent(analysis_id=analysis_id, detail=f"{type(exc).__name__}: {exc}")
        except (asyncio.CancelledError, GeneratorExit):
            # The client went away, so the server stopped the stream. Record that,
            # shielded from the cancellation that is still in force, then let it go on.
            if analysis_id is not None:
                with anyio.CancelScope(shield=True):
                    await session.rollback()
                    cancelled = await session.get(Analysis, analysis_id)
                    if cancelled is not None and cancelled.status is AnalysisStatus.RUNNING:
                        cancelled.status = AnalysisStatus.FAILED
                        cancelled.completed_at = datetime.now(UTC)
                        await session.commit()
            raise
        finally:
            for task in tasks:
                task.cancel()
