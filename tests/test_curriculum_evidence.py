"""시간표·수요·서지정보가 교육적 타당성으로 둔갑하지 않도록 회귀 검사한다."""
import copy
import json
from types import SimpleNamespace

import pytest

from edurenew import curriculum, links, scoring, materials
from edurenew.snapshot import load_config, load_snapshot, merge_trends, snapshot_digest
from edurenew.teaching_plan import load_plans, validate_plan, reviewed_body
from edurenew.trends import apply_to_curriculum, validated_replacement


def test_all_regular_lessons_have_technical_sources_and_assess_every_goal():
    cfg = load_config()
    snap = load_snapshot(cfg)
    plan = curriculum.build_curriculum(cfg, snap, scoring.score_all(cfg, snap), links.extract_links(snap))
    catalog = load_plans(cfg)
    assert len(plan["sessions"]) == 16 and not plan["merges"]
    assert {x["source"] for x in plan["sessions"]} == {f"EDU-2026-H2-{n:02d}" for n in range(1, 17)}
    for item in plan["sessions"]:
        design = catalog["lessons"][item["source"]]
        assert not validate_plan(design, catalog["sources"])
        body, mode = reviewed_body(cfg, snap, item)
        assert "대조 재작성" in mode
        assert len(body["goals"]) == len(body["pass_criteria"]) == 3
        assert all(g["criterion"] for g in body["goals"])
        assert sum(part["minutes"] for part in body["parts"]) == 120
        assert any(catalog["sources"][sid]["kind"] in {"official", "primary_research"} for sid in design["source_ids"])


def test_demand_cannot_evict_regular_security_lesson():
    cfg = load_config()
    snap = load_snapshot(cfg)
    snap.context["EDU-2026-H2-07"] = "초안: 4회차에서 이어서 실습"
    snap.session("EDU-2026-H2-07")["pre"] = ["EDU-2026-H2-04"]
    plan = curriculum.build_curriculum(cfg, snap, scoring.score_all(cfg, snap), links.extract_links(snap))
    assert not plan["merges"]
    assert any(s["source"] == "EDU-2026-H2-07" for s in plan["sessions"])
    advanced = next(p["item"] for p in plan["feedback_proposals"] if "GraphRAG" in p["item"]["title"])
    assert advanced["slot"] is None and advanced["new_id"] not in {s["new_id"] for s in plan["sessions"]}
    body, mode = reviewed_body(cfg, snap, advanced)
    assert body and "대조 재작성" in mode
    assert "고객" not in json.dumps(body, ensure_ascii=False)
    assert "Global" in json.dumps(body, ensure_ascii=False)


def test_repository_repair_does_not_turn_keep_into_teaching_revision():
    cfg = load_config()
    snap = load_snapshot(cfg)
    scores = scoring.score_all(cfg, snap)
    row = next(r for r in scores if r["edu_id"] == "EDU-2026-H2-06")
    row["action"] = "유지"
    row["gates"]["ops035"] = None
    row["maintenance"] = ["저장소 링크 역채움"]
    plan = curriculum.build_curriculum(cfg, snap, scores, links.extract_links(snap))
    item = next(s for s in plan["sessions"] if s["source"] == row["edu_id"])
    assert item["action"] == "유지" and item["maintenance"] == ["저장소 링크 역채움"]
    assert not any("역채움" in x for x in item["changes"])


def test_news_mentions_do_not_prove_teaching_revision():
    snap = SimpleNamespace(session=lambda sid: None, context={}, signals={"entities": [], "emerging_topics": [{"topic": "GraphRAG", "urls": ["https://example.test/release"]}]})
    item = {"source": "old", "title": "GraphRAG", "families": [], "action": "유지", "changes": []}
    apply_to_curriculum({"sessions": [item]}, snap)
    assert item["action"] == "유지" and item["changes"] == []
    assert "입증하지 않음" in item["trend_topics"][0]["status"]


@pytest.mark.parametrize("quote,symbol", [
    ("Parameter renamed to @[`system_prompt`], dynamic prompts use middleware", "system_prompt"),
    ("Prefer `langchain.agents.AgentState` over the deprecated `langgraph.prebuilt` agent state helpers.", "langchain.agents.AgentState"),
])
def test_deprecation_subject_must_be_old_api_even_in_saved_collection(tmp_path, quote, symbol):
    entity = {"entity": f"live:{symbol}", "match": [symbol], "official_replacement": {"evidence": quote}}
    assert validated_replacement(entity) is None
    path = tmp_path / "trends.json"
    path.write_text(json.dumps({"entities": [entity]}), encoding="utf-8")
    assert not merge_trends({"entities": []}, str(path), [])["entities"]


def test_removed_tuple_form_does_not_deprecate_entire_parameter():
    entity = {"entity": "live:response_format", "match": ["response_format"], "official_replacement": {"evidence": 'Prompted output forms such as `response_format=("please generate ...", Schema)` are removed.'}}
    assert validated_replacement(entity)["match"] == ["response_format=("]
    assert entity["match"] == ["response_format"]


@pytest.mark.parametrize("fault", ["assessment", "lab", "technical_source"])
def test_unsubstantiated_design_is_rejected(fault):
    catalog = load_plans(load_config())
    plan = copy.deepcopy(catalog["lessons"]["EDU-2026-H2-09"])
    if fault == "assessment": plan["goals"][0]["criterion"] = ""
    if fault == "lab": plan["labs"][0]["goal_ids"] = ["not_a_goal"]
    if fault == "technical_source":
        catalog["sources"]["demand"] = {"kind": "feedback", "checked_on": "2026-12-02"}
        plan["concepts"][0]["sources"] = ["demand"]
    assert validate_plan(plan, catalog["sources"])


def test_synthetic_heading_cannot_be_used_as_evidence():
    class Fake:
        online = True
        def complete(self, *args, **kwargs):
            raise AssertionError("견출표·제목만으로 모델 호출 금지")
    result, reason = materials._llm_body(Fake(), {}, {}, "이전 수업 EDU-2026-H2-01 (과거 날짜):\n## 핵심 개념", None)
    assert result is None and "근거 없음" in reason


def test_unreviewed_topic_cannot_start_free_generation_or_invent_new_repository():
    cfg = load_config()
    snap = load_snapshot(cfg)
    item = {"source": None, "title": "알 수 없는 신규 주제", "changes": []}
    assert reviewed_body(cfg, snap, item)[0] is None
    plan = curriculum.build_curriculum(cfg, snap, scoring.score_all(cfg, snap), links.extract_links(snap))
    item = next(x for x in plan["sessions"] if x["repo"])
    rec = materials.session_record(cfg, snap, item, links.extract_links(snap), {})
    assert rec["실습 저장소"] == item["repo"] and "2027" not in rec["실습 저장소"]


def test_catalog_changes_invalidate_output_digest(monkeypatch):
    cfg = load_config()
    before = snapshot_digest(cfg)
    from edurenew import teaching_plan
    original = teaching_plan.load_plans
    monkeypatch.setattr(teaching_plan, "load_plans", lambda c: dict(original(c), checked_on="changed"))
    assert snapshot_digest(cfg) != before
