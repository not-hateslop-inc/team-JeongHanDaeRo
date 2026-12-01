from types import SimpleNamespace

from edurenew.llm import LLM
from edurenew.d3_evidence import SELECTION_SCHEMA
from edurenew.snapshot import load_config


def test_structured_cache_separates_schema_and_preserves_legacy_calls(tmp_path, monkeypatch):
    cfg = load_config()
    cfg["llm"]["cache_dir"] = "cache"
    llm = LLM(cfg, tmp_path, provider="openai")
    calls = []
    def fake(system, prompt, max_tokens, **kwargs):
        calls.append(kwargs)
        return '{}'
    monkeypatch.setattr(llm, "_call", fake)
    llm.complete("s", "p")
    llm.complete_structured("s", "p", SELECTION_SCHEMA)
    llm.complete_structured("s", "p", SELECTION_SCHEMA)
    assert calls == [{}, {"response_schema": SELECTION_SCHEMA}]
    assert llm.calls == 2 and llm.log[-1]["cached"]


def test_openai_receives_strict_schema_without_network(tmp_path, monkeypatch):
    import openai
    captured = {}
    def create(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{}'))])
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    llm = LLM(load_config(), tmp_path, provider="openai")
    llm.complete_structured("s", "p", SELECTION_SCHEMA)
    assert captured["response_format"]["json_schema"]["strict"] is True
    assert captured["response_format"]["json_schema"]["schema"] == SELECTION_SCHEMA
