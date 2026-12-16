from functools import lru_cache

from app.config import get_settings
from app.llm.base import VerdictLLM
from app.llm.fake import FakeVerdictLLM


@lru_cache
def get_llm() -> VerdictLLM:
    settings = get_settings()
    if settings.llm_provider == "fake":
        return FakeVerdictLLM(delay=settings.fake_llm_delay)
    # Imported here so that the fake provider works without loading LiteLLM.
    from app.llm.litellm_client import LiteLLMVerdictLLM

    return LiteLLMVerdictLLM(settings.llm_model, max_retries=settings.llm_max_retries)
