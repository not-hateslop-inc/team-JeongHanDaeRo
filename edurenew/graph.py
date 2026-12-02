"""LangGraph 파이프라인.

load_snapshot → extract_and_tag → gate_and_score → budget_and_events → renew_copy → validate
   → (실패 시 renew_copy 1회 재시도) → human_review(interrupt, 담당자 1회 승인) → publish

- 49건은 점수·등급까지(넓고 얕게), 다음 반기 커리큘럼 세션만 레코드·교육 자료 생성까지(좁고 깊게)
- 사본 초안은 자동 생성, 발행은 담당자 승인 후. 반려 사유가 있으면 해당 세션만 재생성
"""
from __future__ import annotations

from collections import Counter
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import curriculum as cur_mod
from . import finance, links as links_mod, materials, scoring, validate
from .llm import LLM, CallLimitExceeded
from . import trends as trends_mod
from .snapshot import ROOT, load_snapshot


class State(TypedDict, total=False):
    cfg: dict
    user: str
    inject: dict
    budget_input: int | None
    digest: str
    notes: list
    llm_mode: str
    links: dict
    link_acc: dict
    scores: list
    action_counts: dict
    sensitivity: dict
    fin_issues: list
    visible_scope: str
    event_costs: dict
    curriculum: dict
    budget: dict
    grade: dict
    alerts: list
    records: list
    materials: dict
    proposal_materials: dict
    errors: dict
    attempts: int
    needs_review: list
    reject_notes: dict
    approval: dict
    trace: list
    trend_summary: dict
    source: str
    trends: str
    notion_client_key: str
    llm_judgement: dict
    doc_scores: list


_llm: dict[str, LLM] = {}
_snaps: dict[str, object] = {}


def _snap(state: State):
    return _snaps[state["digest"]]


def _get_llm(state: State) -> LLM:
    key = state["digest"]
    if key not in _llm:
        _llm[key] = LLM(state["cfg"], ROOT)
    return _llm[key]


_notion_clients: dict = {}  # 테스트용 가짜 노션 클라이언트 주입


def load_node(state: State) -> State:
    snap = load_snapshot(state["cfg"], state.get("inject"), state.get("source") or "snapshot", state.get("trends"),
                         _notion_clients.get(state.get("notion_client_key")))
    _snaps[snap.digest] = snap
    return {"digest": snap.digest, "notes": list(snap.notes), "attempts": 0, "reject_notes": {},
            "llm_mode": LLM._detect()}


def extract_node(state: State) -> State:
    lk = links_mod.extract_links(_snap(state))
    return {"links": lk, "link_acc": links_mod.link_accuracy(lk)}


def score_node(state: State) -> State:
    cfg, snap = state["cfg"], _snap(state)
    llm = _get_llm(state)
    judg, logs = {}, []
    if llm.online:
        try:
            judg, logs = scoring.llm_d3_judgements(snap, llm, [s["edu_id"] for s in snap.sessions if s["status"] == "완료"])
        except CallLimitExceeded as e:
            logs = [{"node": "D3", "error": str(e)}]
    scores = scoring.score_all(cfg, snap, judg or None)
    return {"scores": scores, "doc_scores": scoring.score_docs(snap, scores), "action_counts": dict(Counter(r["action"] for r in scores)),
            "sensitivity": scoring.sensitivity(cfg, snap, llm_judgement=judg or None), "llm_judgement": judg, "trace": state.get("trace", []) + logs
            + [{"node": "gate_and_score", "llm_mode": state.get("llm_mode"), "sessions": len(scores), "llm_d3_accepted": len(judg), "llm_d3_tried": len(logs)}]}


def budget_events_node(state: State) -> State:
    cfg, snap, user = state["cfg"], _snap(state), state["user"]
    curr = cur_mod.build_curriculum(cfg, snap, state["scores"], state["links"])
    curr = trends_mod.apply_to_curriculum(curr, snap, state["scores"])
    bud = finance.budget_plan(snap, cfg, curr["sessions"], user, state.get("budget_input"))
    vis = finance.visible_depts(snap, user)
    issues = [i for i in finance.data_quality(snap) if vis is None or i["dept"] in vis]
    return {"curriculum": curr, "budget": bud, "grade": cur_mod.grade(cfg, curr),
            "alerts": cur_mod.execution_alerts(curr, bud), "fin_issues": issues,
            "visible_scope": "전체" if vis is None else ", ".join(sorted(vis)) + " (POL-003·004)",
            "event_costs": finance.event_costs(snap, user),
            "trend_summary": {"live": snap.signals.get("live"), "applied": curr.get("trend_applied", []),
                              "proposals": curr.get("trend_proposals", []),
                              "entities": [e["entity"] for e in snap.signals["entities"] if e["entity"].startswith("live:")]}}


def renew_node(state: State) -> State:
    cfg, snap = state["cfg"], _snap(state)
    llm = _get_llm(state)
    redo = set(state.get("errors", {})) | set(state.get("reject_notes", {}))
    records = list(state.get("records") or [])
    mats = dict(state.get("materials") or {})
    for i, item in enumerate(state["curriculum"]["sessions"]):
        nid = item["new_id"]
        if records and nid in mats and nid not in redo:
            continue
        rec = materials.session_record(cfg, snap, item, state["links"], state["event_costs"])
        mat = materials.teaching_material(cfg, snap, item, rec, llm, state.get("reject_notes", {}).get(nid))
        if i < len(records):
            records[i] = rec
        else:
            records.append(rec)
        mats[nid] = mat
    props = dict(state.get("proposal_materials") or {})
    for p in state["curriculum"].get("trend_proposals", []) + state["curriculum"].get("feedback_proposals", []):
        it = p.get("item")
        if it and it["new_id"] not in props:  # 슬롯 밖 동향 신규 제안 — 승인·발행 대상이 아닌 제안 자료
            props[it["new_id"]] = materials.teaching_material(cfg, snap, it, materials.session_record(cfg, snap, it, state["links"], state["event_costs"]), llm)
    return {"records": records, "materials": mats, "proposal_materials": props, "attempts": state.get("attempts", 0) + 1,
            "trace": state.get("trace", []) + [{"node": "llm", **x} for x in llm.log[len([t for t in state.get("trace", []) if t.get("node") == "llm"]):]] + [{"node": "renew_copy", "attempt": state.get("attempts", 0) + 1,
                                                 "regenerated": sorted(redo) if records else "all", "llm_calls": llm.calls}]}


def validate_node(state: State) -> State:
    snap = _snap(state)
    valid = {s["edu_id"] for s in snap.sessions}
    slots = state["curriculum"]["slots"]
    errors = {}
    for item, rec in zip(state["curriculum"]["sessions"], state["records"]):
        e = validate.validate_item(rec, state["materials"][rec["EDU-ID"]], item, valid, slots)
        if e:
            errors[rec["EDU-ID"]] = e
    for e in validate.validate_order(state["curriculum"]["sessions"]):
        errors.setdefault(e.split(":")[0], []).append(e)
    return {"errors": errors, "trace": state.get("trace", []) + [{"node": "validate", "failed": sorted(errors)}]}


def route_after_validate(state: State) -> str:
    if state["errors"] and state["attempts"] < 2:
        return "renew_copy"
    return "human_review"


def review_node(state: State) -> State:
    # 검증 실패 + 판정 보류('확인 필요') 회차는 승인 대상에서 뺀다
    needs = sorted(set(state.get("errors", {})) | {r["EDU-ID"] for r in state["records"] if r["조치"] == "확인 필요"})
    summary = {
        "grade": state["grade"]["grade"], "alerts": state["alerts"],
        "drafts": [{"id": r["EDU-ID"], "title": r["세션명"], "action": r["조치"]} for r in state["records"]],
        "needs_review": needs,
    }
    decision = interrupt(summary)  # {"approve": "all"|[ids], "reject": {id: reason}}
    decision = decision or {}
    reject = decision.get("reject") or {}
    if reject and state.get("attempts", 0) < 3:
        return Command(goto="renew_copy", update={"reject_notes": reject, "needs_review": needs})
    appr = decision.get("approve") or []          # 기본값 = 승인 0건(사람이 고른 것만 발행)
    approvers = state["cfg"].get("approvers", ["김헤슬", "노헤슬"])
    if state["user"] not in approvers:
        return {"needs_review": needs,
                "approval": {"approved": [], "by": None, "summary": f"{state['user']}은 교육 세션 승인 권한 없음(승인자: {', '.join(approvers)}) — 검토본만 발행"}}
    overrides = decision.get("overrides") or {}
    approved = [r["EDU-ID"] for r in state["records"] if (appr == "all" or r["EDU-ID"] in appr) and r["EDU-ID"] not in needs]
    return {"needs_review": needs,
            "approval": {"approved": approved, "by": state["user"], "overrides": overrides,
                         "summary": f"{state['user']} 승인 {len(approved)}건, 확인 필요 {len(needs)}건" + (f", 판정 뒤집기 {len(overrides)}건" if overrides else "")}}


def build_graph():
    g = StateGraph(State)
    g.add_node("load_snapshot", load_node)
    g.add_node("extract_and_tag", extract_node)
    g.add_node("gate_and_score", score_node)
    g.add_node("budget_and_events", budget_events_node)
    g.add_node("renew_copy", renew_node)
    g.add_node("validate", validate_node)
    g.add_node("human_review", review_node)
    g.add_edge(START, "load_snapshot")
    g.add_edge("load_snapshot", "extract_and_tag")
    g.add_edge("extract_and_tag", "gate_and_score")
    g.add_edge("gate_and_score", "budget_and_events")
    g.add_edge("budget_and_events", "renew_copy")
    g.add_edge("renew_copy", "validate")
    g.add_conditional_edges("validate", route_after_validate, {"renew_copy": "renew_copy", "human_review": "human_review"})
    g.add_edge("human_review", END)
    return g.compile(checkpointer=MemorySaver())
