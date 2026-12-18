import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_service.graph import SupportAgent  # noqa: E402

TODAY = date(2026, 12, 18)


@pytest.fixture(params=["faiss", "chroma", "llamaindex"])
def agent(request):
    return SupportAgent(store=request.param, today=TODAY, use_env_llm=False)


@pytest.fixture
def faiss_agent():
    return SupportAgent(store="faiss", today=TODAY, use_env_llm=False)
