import instructor
from litellm import acompletion

from app.llm.prompts import build_verdict_prompt
from app.schemas import PatentDetail, ProductOut, ProductVerdict


class LiteLLMVerdictLLM:
    """Structured output from any provider LiteLLM supports, validated by Pydantic."""

    def __init__(self, model: str, max_retries: int = 2):
        self.name = model
        self._max_retries = max_retries
        self._client = instructor.from_litellm(acompletion)

    async def judge(self, *, patent: PatentDetail, product: ProductOut) -> ProductVerdict:
        return await self._client.create(
            model=self.name,
            response_model=ProductVerdict,
            messages=[{"role": "user", "content": build_verdict_prompt(patent, product)}],
            max_retries=self._max_retries,
            # Validation errors (such as a claim number that does not exist) are sent
            # back to the model, which gets max_retries attempts to correct itself.
            context={"valid_claims": [claim.number for claim in patent.claims]},
        )
