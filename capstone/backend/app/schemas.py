"""API contract: everything the frontend sees is defined here."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    model_validator,
)

from app.db.models import AnalysisStatus, Likelihood

CITATION_PATTERN = re.compile(r"\[(\d+)\]")


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes; they were written in UTC.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ClaimOut(ApiModel):
    number: int
    text: str


class PatentSummary(ApiModel):
    id: int
    publication_number: str
    title: str
    assignee: str


class PatentDetail(PatentSummary):
    abstract: str
    claims: list[ClaimOut]


class ProductOut(ApiModel):
    id: int
    name: str
    description: str


class CompanyOut(ApiModel):
    id: int
    name: str


class CompanyDetail(CompanyOut):
    products: list[ProductOut]


class AnalysisCreate(BaseModel):
    patent_id: int
    company_id: int


class ProductVerdict(BaseModel):
    """The structured answer the LLM must give for one product.

    When validated with ``context={"valid_claims": [...]}``, claim numbers that do
    not exist in the patent are rejected, which makes instructor ask the model again.
    """

    likelihood: Likelihood = Field(
        description="How likely the product is to infringe at least one claim."
    )
    relevant_claims: list[int] = Field(
        default_factory=list,
        description=(
            "Numbers of the claims the product may infringe. Empty when likelihood is 'none'."
        ),
    )
    explanation: str = Field(
        min_length=1,
        description=(
            "Two to four sentences comparing the product's features with the claim "
            "elements. Cite claims inline as [n], where n is the claim number."
        ),
    )

    @model_validator(mode="after")
    def check_claim_numbers(self, info: ValidationInfo) -> "ProductVerdict":
        self.relevant_claims = sorted(set(self.relevant_claims))
        if self.likelihood is Likelihood.NONE:
            if self.relevant_claims:
                raise ValueError("relevant_claims must be empty when likelihood is 'none'")
        elif not self.relevant_claims:
            raise ValueError(
                "relevant_claims must list at least one claim unless likelihood is 'none'"
            )

        valid = (info.context or {}).get("valid_claims")
        if valid is None:
            return self
        valid_set = set(valid)
        unknown = [n for n in self.relevant_claims if n not in valid_set]
        if unknown:
            raise ValueError(f"relevant_claims contains claims that do not exist: {unknown}")
        cited = {int(n) for n in CITATION_PATTERN.findall(self.explanation)}
        unknown_cited = sorted(cited - valid_set)
        if unknown_cited:
            raise ValueError(f"explanation cites claims that do not exist: {unknown_cited}")
        return self


class ProductResultOut(ApiModel):
    product: ProductOut
    likelihood: Likelihood | None
    relevant_claims: list[int]
    explanation: str
    error: str | None


class AnalysisSummary(ApiModel):
    id: int
    status: AnalysisStatus
    model_name: str
    created_at: UtcDatetime
    completed_at: UtcDatetime | None
    patent: PatentSummary
    company: CompanyOut
    top_likelihood: Likelihood | None


class AnalysisDetail(ApiModel):
    id: int
    status: AnalysisStatus
    model_name: str
    created_at: UtcDatetime
    completed_at: UtcDatetime | None
    patent: PatentDetail
    company: CompanyOut
    results: list[ProductResultOut]


class AnalysisPage(BaseModel):
    items: list[AnalysisSummary]
    next_before: int | None = Field(
        description="Pass as 'before' to fetch the next page; null when there are no more."
    )


# --- Stream events -----------------------------------------------------------
# Each event carries a literal `event` tag, so the union is discriminated and a
# TypeScript `switch (e.event)` narrows the payload without casts.


class AnalysisStartedEvent(BaseModel):
    event: Literal["analysis-started"] = "analysis-started"
    analysis_id: int
    model_name: str
    patent: PatentDetail
    company: CompanyOut
    products: list[ProductOut]


class ProductResultEvent(BaseModel):
    event: Literal["product-result"] = "product-result"
    analysis_id: int
    result: ProductResultOut


class StreamEndEvent(BaseModel):
    event: Literal["stream-end"] = "stream-end"
    analysis_id: int
    status: AnalysisStatus


class ErrorEvent(BaseModel):
    event: Literal["error"] = "error"
    analysis_id: int | None
    detail: str


AnalysisEvent = Annotated[
    AnalysisStartedEvent | ProductResultEvent | StreamEndEvent | ErrorEvent,
    Field(discriminator="event"),
]
