"""12/2 판정 감사(docs/VERDICT_AUDIT.md §5) 1~6번 회귀 테스트. 스냅샷 + 동향 수집본, 오프라인."""
from edurenew import scoring
from edurenew.snapshot import load_config, load_snapshot

CFG = load_config()
SNAP = load_snapshot(CFG, trends="data/live/trends.json")
S = {r["edu_id"]: r for r in scoring.score_all(CFG, SNAP)}
D = {d["title"]: d for d in scoring.score_docs(SNAP, list(S.values()))}


def test_low_coverage_health_is_not_a_number():
    r = S["EDU-2026-H2-14"]                                   # 근거 11%
    assert r["coverage"] < CFG["scoring"]["coverage_min"] and r["health"] is None and r["health_raw"] == 100.0


def test_reference_session_with_replaced_tech_is_marked_previous_version():
    # 전문(12/2)에서는 H2-07 변경 이력이 H1-12를 이어받아 '다음 버전 있음'으로 먼저 걸린다
    assert S["EDU-2026-H1-12"]["action"] == "이전 버전 표시"
    import copy
    snap = copy.deepcopy(SNAP)
    snap.context["EDU-2026-H2-07"] = ""                       # 후속 언급이 없을 때: 후속 없음 + 저장소 FastMCP 규칙
    r = {x["edu_id"]: x for x in scoring.score_all(CFG, snap)}["EDU-2026-H1-12"]
    assert r["action"] == "이전 버전 표시" and "FastMCP → MCPServer" in r["action_reasons"][0]
    assert S["EDU-2025-H2-09"]["action"] == "유지" and S["EDU-2025-H2-09"]["reference_only"]


def test_doc_follows_main_session_in_title():
    d = D["과제 안내문: 안전하게 종료되는 Agent Loop (H2-03)"]  # H2-08(수정)에도 연결돼 있음
    assert d["action"] == "유지" and "EDU-2026-H2-03" in d["reasons"][0]


def test_meeting_body_is_evidence_even_if_type_is_wrong():
    d = D["교육 자료실 정리 방향 논의 (11/21)"]
    assert d["type"] == "개념 정리·부록" and d["action"] == "근거 자료" and "회의록" in d["reasons"][0]


def test_past_date_with_planned_status_is_maintenance():
    assert any("상태 갱신 누락" in m for m in S["EDU-2026-H2-12"]["maintenance"])
    assert not any("상태 갱신 누락" in m for m in S["EDU-2026-H2-13"]["maintenance"])   # 12/3, 기준일 뒤
