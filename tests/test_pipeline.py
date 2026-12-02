"""스냅샷 기준 회귀 테스트: 실제 데이터에서 확인한 사례가 계속 잡히는지 본다."""
from langgraph.types import Command

from edurenew import curriculum, finance, links, scoring
from edurenew.graph import build_graph
from edurenew.snapshot import load_config, load_snapshot
from edurenew.validate import validate_item

CFG = load_config()
SNAP = load_snapshot(CFG)
SCORES = {r["edu_id"]: r for r in scoring.score_all(CFG, SNAP)}


def test_snapshot_counts():
    assert len(SNAP.sessions) == 49
    assert len(SNAP.repos) == 24


def test_agentexecutor_is_superseded_with_gate_evidence():
    r = SCORES["EDU-2025-H2-13"]
    assert r["gates"]["migration"] is not None
    assert r["action"] == "이전 버전 표시"          # 다음 버전(EDU-2026-H1-08·09)이 있으므로 삭제가 아니라 표시


def test_ops035_gate_passes_agent_loop_and_flags_missing_timeout():
    assert SCORES["EDU-2026-H2-03"]["gates"]["ops035"]["hard_fail"] is False
    g = SCORES["EDU-2026-H2-08"]["gates"]["ops035"]
    assert g["hard_fail"] and "타임아웃" in g["missing"]


def test_metadata_feedback_is_maintenance_not_fix():
    # FB-10(실습 저장소가 속성에 안 보임)은 메타데이터 결함 → 점수 밖 정비 목록, '수정' 사유가 아님
    assert SCORES["EDU-2026-H2-06"]["action"] != "수정"
    assert any("역채움" in m for m in SCORES["EDU-2026-H2-06"]["maintenance"])
    assert SCORES["EDU-2026-H2-07"].get("promise_unmet")


def test_unheld_sessions_are_held_not_scored():
    r = SCORES["EDU-2026-H2-15"]
    assert r["action"] == "확인 필요" and r["why"]["D1"].startswith("미실시")


def test_body_supersession_detects_missing_relation():
    assert "EDU-2026-H1-01" in scoring.body_supersessions(SNAP)["EDU-2025-H2-02"]
    assert SCORES["EDU-2025-H2-02"]["action"] == "이전 버전 표시"


def test_link_extraction_recall_on_gold_set():
    acc = links.link_accuracy(links.extract_links(SNAP))
    assert acc["recall"] >= 0.9


def test_slots_2027_h1_excludes_buddha_birthday():
    slots, skipped = curriculum.thursday_slots(CFG, "2027-H1")
    assert len(slots) == 16 and [d.isoformat() for d in skipped] == ["2027-05-13"]


def test_finance_detects_real_defects():
    kinds = {(i["id"], i["kind"]) for i in finance.data_quality(SNAP)}
    assert ("TXN-2026-H1-001", "분류 차이") in kinds        # API 사용료가 개발 도구비로 분류
    assert ("TXN-2026-H1-019", "목적 누락") in kinds
    assert ("CLM-2025-H2-001", "증빙 누락") in kinds
    api = finance.edu_api_costs(SNAP, CFG)
    assert api["by_half_budget"]["2026-H1"] - api["by_half_category"]["2026-H1"] == 150000


def test_access_policy_hides_other_departments():
    assert finance.visible_depts(SNAP, "김헤슬") == {"교육·지식관리부"}
    assert finance.visible_depts(SNAP, "이헤슬") is None
    ec = finance.event_costs(SNAP, "김헤슬")
    assert ec["EVT-011"]["visible_total"] == 0 and ec["EVT-011"]["hidden_rows"] > 0


def test_budget_verdict_from_original_data_and_split_lines():
    plan = finance.budget_plan(SNAP, CFG, [{"llm_heavy": True, "action": "유지"}] * 16, "김헤슬")
    assert plan["basis_half"] == "2026-H1"                    # 가장 최근에 끝난 반기(하드코딩 아님)
    assert plan["fit"] is False and plan["gap"] > 0          # 분류 차이는 보류가 아니라 정정 권고
    assert [c["id"] for c in plan["corrections"]] == ["TXN-2026-H1-001"]
    assert sum(x["amount"] for x in plan["lines"]) == plan["proposed"]
    assert plan["compare"]["half"] == "2026-H2"
    # 예산 탭 이력은 산식을 바꾸지 않고 나란히: 반기별 편성·집행·회차
    assert [(h["half"], h["planned"], h["spent"], h["sessions"]) for h in plan["history"]] == [
        ("2025-H2", 600000, 500000, 15), ("2026-H1", 800000, 625000, 17), ("2026-H2", 500000, 300000, 17)]


def test_injected_missing_evidence_on_basis_row_flips_to_hold_only_there():
    snap = load_snapshot(CFG, {"drop_evidence": ["TXN-2026-H1-002"]})
    plan = finance.budget_plan(snap, CFG, [{"llm_heavy": True}] * 16, "김헤슬")
    assert plan["fit"] is None and [u["id"] for u in plan["unresolved"]] == ["TXN-2026-H1-002"]
    assert {r["edu_id"]: r["action"] for r in scoring.score_all(CFG, snap)} == {k: v["action"] for k, v in SCORES.items()}
    # 산식에 쓰이지 않는 행(진행 중 반기)의 증빙 누락은 판정을 막지 않음
    snap2 = load_snapshot(CFG, {"drop_evidence": ["TXN-2026-H2-005"]})
    assert finance.budget_plan(snap2, CFG, [{"llm_heavy": True}] * 16, "김헤슬")["fit"] is False


REC = {"EDU-ID": "X", "반기": "2027 상반기", "담당 부서": "교육·지식관리부", "담당자": "김헤슬", "이전 버전": [], "선수 세션": [], "교육일": "2027-03-04"}


def test_validate_catches_draft_leak_wrong_checklist_new_session_text_and_minutes():
    bad = "## 왜\n준비 중입니다\n## 구성 (총 120분)\n| a | 10분 | x |\n## 실습 안전장치 (OPS-035)\n- x\n## 변경 이력\n- 이전 버전 재사용"
    errs = validate_item(REC, bad, {"families": ["RAG"], "is_agent": False, "source": None, "action": "신규"}, set(), ["2027-03-04"])
    joined = " ".join(errs)
    assert "초안 문구" in joined and "Agent가 아닌" in joined and "신규 회차" in joined and "시간 배분" in joined


def test_llm_d3_quote_validation_rejects_hallucinated_quote():
    import json as _j

    class Fake:
        online = True
        def __init__(self, **ans):
            self.ans = {"assessment": "obsolete" if ans.get("score") else "current", "signal_entity": "langchain-agentexecutor", **ans}
        def complete(self, system, prompt):
            candidates = _j.loads(prompt.split("\n", 1)[1])
            evidence = next((c for c in candidates if self.ans["quote"] in c["quote"]), None)
            return _j.dumps({"assessment": self.ans["assessment"], "evidence_id": evidence["evidence_id"] if evidence else "missing",
                             "symbol": self.ans["symbol"], "signal_entity": self.ans["signal_entity"] if self.ans["score"] else None,
                             "severity": ("partial" if self.ans["score"] == 0.5 else "full") if self.ans["score"] else None,
                             "reason": self.ans["reason"]}, ensure_ascii=False)
    tech, policy = "EDU-2025-H2-13", "EDU-2026-H2-10"
    q_tech = "executor = AgentExecutor(agent=agent, tools=tools"   # 원본 전문(12/2)의 실습 코드 한 줄
    ok, _ = scoring.llm_d3_judgements(SNAP, Fake(score=1, symbol="AgentExecutor", reason="r", quote=q_tech), [tech])
    bad, logs = scoring.llm_d3_judgements(SNAP, Fake(score=1, symbol="X", reason="r", quote="본문에 없는 지어낸 인용 문장입니다만"), [tech])
    assert tech in ok and tech not in bad and logs[0]["accepted"] is False
    alias, _ = scoring.llm_d3_judgements(SNAP, Fake(score=0.5, symbol="langchain-agentexecutor", reason="r", quote=q_tech), [tech])
    assert tech not in alias                               # symbol은 본문에 나온 실제 API 이름이어야 한다
    # 11/30 κ 검토: 사내 정책 문장('API Key 사용량 70% 알림')을 근거로 낡음 판정 → 기술 이름이 없으니 버림
    q_pol = "교육용 API Key 사용량 70% 알림(1회차 정책)도 이 숫자를 봅니다."
    pol, logs = scoring.llm_d3_judgements(SNAP, Fake(score=1, symbol="", reason="r", quote=q_pol), [policy])
    assert policy not in pol and not logs[0]["accepted"]
    fresh, _ = scoring.llm_d3_judgements(SNAP, Fake(score=0, symbol="", reason="r", quote=q_pol), [policy])
    assert policy not in fresh                             # 키 정책만으로 기술이 현재도 맞다고 확정하지 않는다


def test_validate_blocks_amounts_in_material():
    rec = {"EDU-ID": "X", "반기": "2027 상반기", "담당 부서": "교육·지식관리부", "담당자": "김헤슬", "이전 버전": [], "선수 세션": [], "교육일": "2027-03-04"}
    errs = validate_item(rec, "API 비용은 150,000원", {"llm_heavy": False, "families": []}, set(), ["2027-03-04"])
    assert any("금액" in e for e in errs)


def test_graph_end_to_end_with_interrupt_and_reject():
    g = build_graph()
    conf = {"configurable": {"thread_id": "t1"}, "recursion_limit": 30}
    res = g.invoke({"cfg": CFG, "user": "김헤슬", "inject": None, "budget_input": None}, conf)
    assert "__interrupt__" in res
    res = g.invoke(Command(resume={"reject": {"EDU-2027-H1-06": "실습 저장소 링크를 본문 맨 위에 넣을 것"}}), conf)
    assert "__interrupt__" in res
    g.invoke(Command(resume={"approve": "all"}), conf)
    st = g.get_state(conf).values
    assert len(st["records"]) == 16
    assert "반려 사유 반영" in st["materials"]["EDU-2027-H1-06"]
    assert st["approval"]["approved"] and st["grade"]["grade"] == "B"
    assert any(a["kind"] == "행사×OPS-035" for a in st["alerts"])   # 워크숍 직전 회차의 OPS-035 실패 → 빨강 경보


def test_default_approval_is_none_and_non_approver_cannot_publish():
    for user, decision in (("김헤슬", {"comment": "승인 항목 미지정"}), ("이헤슬", {"approve": "all"})):
        g = build_graph()
        conf = {"configurable": {"thread_id": f"t-{user}"}, "recursion_limit": 30}
        g.invoke({"cfg": CFG, "user": user}, conf)
        g.invoke(Command(resume=decision), conf)
        assert g.get_state(conf).values["approval"]["approved"] == []


def test_publish_folders_differ_by_user_and_are_idempotent(tmp_path):
    from edurenew.publish import publish
    dirs = []
    for user in ("김헤슬", "이헤슬", "김헤슬"):
        g = build_graph()
        conf = {"configurable": {"thread_id": f"p-{user}-{len(dirs)}"}, "recursion_limit": 30}
        g.invoke({"cfg": CFG, "user": user}, conf)
        g.invoke(Command(resume={"approve": "all"}), conf)
        dirs.append(publish(g.get_state(conf).values, tmp_path))
    assert dirs[0] != dirs[1] and dirs[0] == dirs[2]
    assert (dirs[0] / "trace.jsonl").exists()


def test_doc_verdicts_follow_session_and_trends():
    """교육·지식 문서: 근거 문서는 판정 밖, 관련 세션 이전 버전·수정을 따르고, 대체 기술 언급은 수정."""
    import copy
    docs = scoring.score_docs(SNAP, scoring.score_all(CFG, SNAP))
    assert len(docs) == 54
    by = {d["title"]: d for d in docs}
    assert all(d["action"] == "근거 자료" for d in docs if d["type"] in ("회의록", "회고·피드백", "커리큘럼 개요"))
    assert by["과제 안내문: Agent Loop를 LangGraph로 (H2-08)"]["action"] == "수정"           # H2-08 OPS-035 게이트
    assert by["MCP 용어 정리"]["action"] == "유지"                                       # 개념 정리는 실습 코드 사유를 물려받지 않음
    snap = copy.deepcopy(SNAP)
    d = next(x for x in snap.docs if x["문서명"] == "과제 안내문: Agent Loop를 LangGraph로 (H2-08)")
    keep = next(x for x in snap.docs if x["문서 유형"] == "과제 안내문"
                and {r["action"] for r in scoring.score_all(CFG, SNAP) if r["edu_id"] in x["sessions"]} == {"유지"})
    keep["body"] += "\n실습은 create_react_agent로 만든다."
    got = {x["doc_id"]: x for x in scoring.score_docs(snap, scoring.score_all(CFG, snap))}[keep["notion_page_id"]]
    assert got["action"] == "수정" and "create_react_agent" in got["reasons"][0]          # 유지 회차 문서도 대체 기술이면 수정
