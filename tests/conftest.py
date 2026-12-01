import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest


@pytest.fixture(autouse=True)
def _offline_llm(monkeypatch):
    """테스트는 네트워크 없이: .env에 키가 있어도 LLM 오프라인, 노션·GitHub 토큰 없음."""
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "NOTION_TOKEN", "GITHUB_TOKEN", "EDURENEW_LLM",
              "GCAL_CLIENT_ID", "GCAL_CLIENT_SECRET", "GCAL_REFRESH_TOKEN", "GCAL_COPY_ID"):
        monkeypatch.delenv(k, raising=False)
