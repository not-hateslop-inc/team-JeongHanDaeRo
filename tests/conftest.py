import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest


@pytest.fixture(autouse=True)
def _offline_llm(monkeypatch):
    """테스트는 네트워크 없이: .env에 LLM 키가 있어도 오프라인 모드로 돈다."""
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
