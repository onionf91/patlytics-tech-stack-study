from app.schemas import PatentDetail, ProductOut

VERDICT_PROMPT = """\
You are assisting a patent analyst with a first-pass infringement screen.

Compare the product below with each numbered claim of the patent. A product may
infringe a claim only if it appears to practice every element of that claim.
Judge solely from the text provided; do not rely on outside knowledge of the
product or the patent.

Patent {publication_number}: {title}

<claims>
{claims}
</claims>

<product>
Name: {product_name}
Description: {product_description}
</product>

Rules:
- Refer to claims only by the numbers shown above, written inline as [n].
- List in relevant_claims every claim you cite as possibly infringed.
- If no claim appears to be practiced, answer likelihood "none" with no relevant claims.
- This is a screening aid, not a legal opinion. Say what is uncertain.
"""


def format_claims(patent: PatentDetail) -> str:
    return "\n".join(f"[{claim.number}] {claim.text}" for claim in patent.claims)


def build_verdict_prompt(patent: PatentDetail, product: ProductOut) -> str:
    return VERDICT_PROMPT.format(
        publication_number=patent.publication_number,
        title=patent.title,
        claims=format_claims(patent),
        product_name=product.name,
        product_description=product.description,
    )
