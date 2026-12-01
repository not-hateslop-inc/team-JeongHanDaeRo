"""행사 정렬이 선수 수업과 필수 안전장치 경보를 깨지 않는지 확인한다."""
from types import SimpleNamespace

from edurenew import curriculum, links, scoring
from edurenew.snapshot import load_config, load_snapshot
from edurenew.validate import validate_order

CFG = load_config()


def item(source, families=(), pre=(), merged=(), missing=()):
    return {"source": source, "title": source, "families": list(families), "pre": list(pre),
            "merged": list(merged), "ops035_hard_missing": list(missing), "changes": [], "events": []}


def align(items, events):
    for i, p in enumerate(items, 1):
        p["slot"] = f"2027-03-{i:02d}"
        p["new_id"] = f"NEW-{i}"
    return curriculum._align_events(CFG, SimpleNamespace(next_events=events), items, [])


def test_event_uses_later_agent_without_moving_its_prerequisite_behind_it():
    items = [item("A", ["Agent"]), item("B", ["Agent"], pre=["A"]),
             item("C", ["Agent"], pre=["B"], missing=["타임아웃"]), item("D")]
    notes = align(items, [{"evt_id": "workshop", "kind": "워크숍", "date": "2027-03-05"}])
    assert [p["source"] for p in items] == ["A", "B", "D", "C"]
    assert [p["slot"] for p in items] == [f"2027-03-{i:02d}" for i in range(1, 5)]
    assert not validate_order(items)
    assert notes[0]["status"] == "위험" and "타임아웃" in notes[0]["note"]


def test_no_safe_swap_preserves_order_and_reports_unmet_event():
    items = [item("A", ["Agent"], merged=["old-A"]), item("B", pre=["old-A"]), item("C")]
    notes = align(items, [{"evt_id": "workshop", "kind": "워크숍", "date": "2027-03-04"}])
    assert [p["source"] for p in items] == ["A", "B", "C"]
    assert not validate_order(items)
    assert notes[0]["status"] == "경고" and "선수 순서" in notes[0]["note"]


def test_later_event_does_not_steal_earlier_event_session():
    items = [item("A"), item("agent", ["Agent"]), item("C"), item("D")]
    notes = align(items, [{"evt_id": "first", "kind": "워크숍", "date": "2027-03-03"},
                         {"evt_id": "second", "kind": "워크숍", "date": "2027-03-05"}])
    assert items[1]["source"] == "agent" and items[1]["events"] == ["first"]
    assert notes[1]["status"] == "경고"


def test_restored_copy_merge_keeps_agent_foundation_before_advanced_course():
    # 원본 전문을 읽으면 MCP가 초안 회차로 인식되어 먼저 통합되는 실제 입력 조건.
    snap = load_snapshot(CFG)
    snap.context["EDU-2026-H2-07"] = "초안: 4회차에서 만든 MCP 서버를 이어서 작성한다."
    snap.session("EDU-2026-H2-07")["pre"] = ["EDU-2026-H2-04"]
    snap.session("EDU-2026-H2-08")["pre"] = ["EDU-2026-H2-03", "EDU-2026-H2-07"]
    plan = curriculum.build_curriculum(CFG, snap, scoring.score_all(CFG, snap), links.extract_links(snap))
    assert not validate_order(plan["sessions"])
    pos = {p["source"]: i for i, p in enumerate(plan["sessions"])}
    assert pos["EDU-2026-H2-03"] < pos["EDU-2026-H2-08"]
    workshop = next(p for p in plan["sessions"] if "EVT-2027H1-워크숍(가정)" in p["events"])
    assert workshop["source"] == "EDU-2026-H2-11"
    assert workshop["slot"] == "2027-05-20"
    assert any(n["status"] == "위험" and "타임아웃" in n.get("note", "") for n in plan["alignment"])
