import json

from edurenew import scoring
from edurenew.notion_api import NotionClient
from edurenew.notion_sink import _write_reviewed_guidance
from edurenew.review_examples import guidance, prompt_examples, reviewed_examples
from edurenew.snapshot import load_config, load_snapshot
from fake_notion import SeparatedNotion


def test_only_user_approved_examples_enter_prompt_and_never_become_scores():
    examples = reviewed_examples()
    assert len(examples) == 12
    assert {e["edu_id"] for e in examples if e["prompt_scope"] == "d3"} == {"EDU-2026-H2-03", "EDU-2026-H2-10"}
    assert all(e["d3_score"] is None for e in examples)
    text = prompt_examples()
    assert "정답 강제 아님" in text
    assert text.count('"human_action": "유지"') == 2
    assert all(e["review_context"] in text for e in examples if e["prompt_scope"] == "d3")
    assert "Full fine-tuning" not in text and "RAG는 내용이 방대" not in text
    assert "labeler" not in text and "윤정인" not in text
    snap = load_snapshot(load_config())
    class Fake:
        def complete(self, system, prompt):
            assert text in system
            return json.dumps({"assessment": "current", "score": 0, "symbol": "", "quote": "정책 안내만 보고 기술이 맞다고 판단합니다", "reason": "사용자 예시와 같음"})
    accepted, logs = scoring.llm_d3_judgements(snap, Fake(), ["EDU-2026-H2-10"])
    assert not accepted and not logs[0]["accepted"]


def test_teaching_changes_enter_material_prompt_not_d3_or_completed_status():
    from edurenew.materials import _llm_body
    examples = reviewed_examples()
    metadata = next(e for e in examples if e["edu_id"] == "EDU-2026-H2-12")
    assert metadata["prompt_scope"] == "maintenance" and not metadata["guidance"]
    assert "실시 기록" in metadata["follow_up"][0]
    class Fake:
        online = True
        def complete(self, system, prompt, **kwargs):
            assert "Full fine-tuning" in system
            assert "GPU 메모리" in prompt and "실제 측정값" in prompt
            assert "11/26 교육 상태" not in system
            from test_teaching_materials import valid_body
            return json.dumps(valid_body())
    result, mode = _llm_body(Fake(), {"action": "유지"}, {"세션명": "LoRA", "난이도": "심화", "주제 계열": ["학습·튜닝"], "이전 버전": ["EDU-2026-H2-13"]}, "원문 근거", None)
    assert result and mode == "LLM 생성(인용·시간 검증 통과)"


def test_guidance_is_added_only_to_output_and_is_idempotent():
    fake = SeparatedNotion()
    client = NotionClient(transport=fake)
    state = {"scores": [{"edu_id": sid} for sid in ("EDU-2026-H2-03", "EDU-2026-H2-10")]}
    source = json.dumps(fake.source.blocks, sort_keys=True)
    before = len(fake.target.blocks[fake.target.pid["EDU-2026-H2-03"]])
    assert len(_write_reviewed_guidance(client, fake.target.pid, state)) == 2
    assert len(fake.target.blocks[fake.target.pid["EDU-2026-H2-03"]]) > before
    assert _write_reviewed_guidance(client, fake.target.pid, state) == []
    assert json.dumps(fake.source.blocks, sort_keys=True) == source
    assert "eval/" in " ".join(guidance(["EDU-2026-H2-10"]))
    assert guidance(["EDU-2026-H2-01"]) == []
