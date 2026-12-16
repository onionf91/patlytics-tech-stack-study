import asyncio
import re

from app.db.models import Likelihood
from app.schemas import PatentDetail, ProductOut, ProductVerdict

_WORD = re.compile(r"[a-z]{4,}")
_STOPWORDS = frozenset(
    """
    that this with from wherein said which each such their being have having into
    than then when where over under more least comprising comprises configured
    based further method system claim claims device according plurality first second
    """.split()
)


def _terms(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS}


class FakeVerdictLLM:
    """A deterministic stand-in that needs no API key.

    It scores each claim by how many distinctive words it shares with the product
    description. It exists so the app and its tests run offline; it is not analysis.
    """

    name = "fake-keyword-overlap"

    def __init__(self, delay: float = 0.0):
        self.delay = delay

    async def judge(self, *, patent: PatentDetail, product: ProductOut) -> ProductVerdict:
        if self.delay:
            await asyncio.sleep(self.delay)
        product_terms = _terms(f"{product.name} {product.description}")
        overlaps = {
            claim.number: sorted(_terms(claim.text) & product_terms) for claim in patent.claims
        }
        relevant = {number: shared for number, shared in overlaps.items() if len(shared) >= 3}
        best = max((len(shared) for shared in relevant.values()), default=0)

        if best >= 6:
            likelihood = Likelihood.HIGH
        elif best >= 4:
            likelihood = Likelihood.MEDIUM
        elif best >= 3:
            likelihood = Likelihood.LOW
        else:
            likelihood = Likelihood.NONE

        if relevant:
            parts = [
                f"The description of {product.name} shares the terms "
                f"{', '.join(shared[:6])} with claim [{number}]."
                for number, shared in relevant.items()
            ]
            explanation = " ".join(parts) + " Keyword overlap only; not a legal comparison."
        else:
            explanation = (
                f"The description of {product.name} shares too few terms with any claim. "
                "Keyword overlap only; not a legal comparison."
            )

        return ProductVerdict.model_validate(
            {
                "likelihood": likelihood,
                "relevant_claims": list(relevant),
                "explanation": explanation,
            },
            context={"valid_claims": [claim.number for claim in patent.claims]},
        )
