from typing import Protocol

from app.schemas import PatentDetail, ProductOut, ProductVerdict


class VerdictLLM(Protocol):
    """The one thing the pipeline needs from a model: judge a product against a patent."""

    name: str

    async def judge(self, *, patent: PatentDetail, product: ProductOut) -> ProductVerdict: ...
