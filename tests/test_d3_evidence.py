import pytest

from edurenew.d3_evidence import validate
from edurenew.scoring import d3_content
from edurenew.snapshot import load_config, load_snapshot

OLD = "이번에는 LangChain AgentExecutor로 옮긴다."
NEW = "LangGraph 그래프를 구현하고 실행마다 Trace에 종료 이유를 기록합니다."
SIGNALS = [{"entity": "old-agent", "match": ["AgentExecutor"], "official_replacement": {"url": "https://example.org/migration"}}]


def judgement(quote=OLD, **updates):
    return {"assessment": "obsolete", "score": 1, "quote": quote, "symbol": "AgentExecutor",
            "signal_entity": "old-agent", "reason": "공식 대체 신호에 있는 API를 현재 실습에서 사용함", **updates}


def test_old_api_requires_matching_official_signal_and_present_teaching():
    assert validate(judgement(), OLD, SIGNALS)[0]
    assert not validate(judgement(), OLD, [])[0]
    past = "과거에는 AgentExecutor를 사용했지만 지금은 이 API를 떠난다."
    assert not validate(judgement(past), past, SIGNALS)[0]
    assert not validate(judgement(), "## 참고 자료\n" + OLD, SIGNALS)[0]


def test_current_needs_technical_body_not_title_or_key_policy():
    assert validate(judgement(NEW, assessment="current", score=0, symbol="LangGraph"), NEW, [])[0]
    title = "LangGraph 실습 구현과 Trace 기록 안내"
    assert not validate(judgement(title, assessment="current", score=0, symbol="LangGraph"), title, [], title=title)[0]
    policy = "교육용 API Key 사용량 70% 알림도 이 숫자를 봅니다."
    assert not validate(judgement(policy, assessment="current", score=0, symbol="API Key"), policy, [])[0]


def test_potential_change_is_not_obsolescence_and_unknown_is_not_zero():
    q = "create_agent로 Agent를 만들고 Tool을 호출하는 실습입니다."
    assert not validate(judgement(q, symbol="create_agent", reason="사용법이 바뀌었을 가능성"), q, SIGNALS)[0]
    assert not validate(judgement(q, symbol="create_agent"), q, SIGNALS)[0]
    assert not validate(judgement(score=None, assessment="uncertain"), OLD, SIGNALS)[0]


@pytest.mark.parametrize("score", [True, 0.2, float("nan"), float("inf"), "1"])
def test_invalid_scores_cannot_affect_scoring(score):
    assert not validate(judgement(score=score), OLD, SIGNALS)[0]


def test_offline_does_not_penalize_leaving_agentexecutor():
    snap = load_snapshot(load_config())
    session = snap.session("EDU-2026-H1-08")
    snap.context[session["edu_id"]] = "이번에는 AgentExecutor를 떠난다. LangGraph로 그래프를 구현합니다."
    assert d3_content(snap, session, None)[0] is None


def test_indexed_evidence_excludes_past_and_never_accepts_invented_quote_or_score():
    from edurenew.d3_evidence import evidence_candidates, resolve_selection
    text = "## 현재 실습\n" + OLD + "\n## 변경 이력\nexecutor = AgentExecutor(agent=agent, tools=tools)"
    candidates = evidence_candidates(text, SIGNALS)
    assert len(candidates) == 1 and candidates[0]["quote"] == OLD
    selection = {"assessment": "obsolete", "evidence_id": candidates[0]["evidence_id"], "symbol": "AgentExecutor", "signal_entity": "old-agent", "severity": "full", "reason": "현재 실습이 공식 대체 API를 사용"}
    resolved, why = resolve_selection(selection, candidates, text)
    assert resolved["score"] == 1 and resolved["quote"] == OLD and not why
    assert resolve_selection({**selection, "score": 0}, candidates, text)[0] is None
    assert resolve_selection({**selection, "evidence_id": "L99999"}, candidates, text)[0] is None
    current = {**selection, "assessment": "current", "signal_entity": None, "severity": None}
    assert resolve_selection(current, candidates, text)[0] is None
    fresh = evidence_candidates(NEW, SIGNALS)
    current.update(evidence_id=fresh[0]["evidence_id"], symbol="LangGraph")
    assert resolve_selection(current, fresh, NEW)[0]["score"] == 0


def test_current_candidate_cannot_use_unrelated_obsolescence_signal():
    from edurenew.d3_evidence import evidence_candidates, resolve_selection
    text = "agent = create_agent(model=model, tools=tools)"
    candidates = evidence_candidates(text, SIGNALS)
    selection = {"assessment": "obsolete", "evidence_id": candidates[0]["evidence_id"], "symbol": "create_agent", "signal_entity": "old-agent", "severity": "full", "reason": "옛 기술"}
    assert resolve_selection(selection, candidates, text)[0] is None
