"""4명 알림 메일 — 역할별 대상, 금액 없음, POL-003, 발송 조건, 중복 방지. 가짜 SMTP(네트워크 없음)."""
import copy
import json

import pytest
from langgraph.types import Command

from edurenew import graph as G
from edurenew.messages import build_messages, remind, validate_message
from edurenew.publish import publish
from edurenew.snapshot import load_config
from edurenew.validate import AMOUNT_RE

CFG = load_config()


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    g = G.build_graph()
    conf = {"configurable": {"thread_id": "msg"}, "recursion_limit": 30}
    g.invoke({"cfg": CFG, "user": "김헤슬"}, conf)
    g.invoke(Command(resume={"approve": "all"}), conf)
    return publish(g.get_state(conf).values, tmp_path_factory.mktemp("out"))


def msgs(run_dir):
    return json.loads((run_dir / "messages.json").read_text(encoding="utf-8"))


def test_routes_by_role_ids_only(run_dir):
    d = msgs(run_dir)
    by = {}
    for m in d["messages"]:
        by.setdefault(m["to"], set()).add(m["trigger"])
    assert {"수업 D-14", "수업 D-3", "확인·초안"} <= by["김헤슬"]
    assert "행사×OPS-035" in by["박헤슬"] and {"예산 초과", "개편 안건"} <= by["노헤슬"] and "회계 결함" in by["이헤슬"]
    text = json.dumps(d["messages"], ensure_ascii=False)
    assert not AMOUNT_RE.search(text)                                           # 금액은 어디에도 없음
    assert all(not validate_message(m, CFG, d["id_dept"]) for m in d["messages"])


def test_validate_blocks_scope_and_approval_requests():
    m = {"to": "김헤슬", "subject": "s", "lines": ["TXN-2026-H1-007 확인"], "trigger": "x"}
    assert any("POL-003" in e for e in validate_message(m, CFG, {"TXN-2026-H1-007": "운영·기획부"}))
    m = {"to": "이헤슬", "subject": "s", "lines": ["EDU-2027-H1-01 승인 요청"], "trigger": "x"}
    assert "열람 전용에게 승인 요청" in validate_message(m, CFG, {})
    m = {"to": "노헤슬", "subject": "s", "lines": ["예산 288,602원 초과"], "trigger": "x"}
    assert "금액 표기" in validate_message(m, CFG, {})


def test_send_gates_then_sends_once(run_dir, tmp_path, monkeypatch):
    ledger, box = tmp_path / "sent.json", []
    preview = remind(CFG, run_dir, "2027-02-25", False, "김헤슬", ledger, sender=box.append)
    assert preview["ok"] and box == []                                          # 기본은 미리 보기
    with pytest.raises(PermissionError):                                        # allow_send 꺼짐
        remind(CFG, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=box.append)
    c = copy.deepcopy(CFG)
    c["messaging"]["allow_send"] = True
    with pytest.raises(PermissionError):                                        # 승인자 아님
        remind(c, run_dir, "2027-02-25", True, "이헤슬", ledger, sender=box.append)
    for k, v in {"MAIL_FROM": "edurenew@example.test", "MAIL_TO_KIM": "kim@example.test", "MAIL_TO_LEE": "lee@example.test",
                 "MAIL_TO_PARK": "park@example.test", "MAIL_TO_NOH": "noh@example.test"}.items():
        monkeypatch.setenv(k, v)
    r1 = remind(c, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=box.append)
    assert {s["to"] for s in r1["sent"]} == {"김헤슬", "이헤슬", "박헤슬", "노헤슬"} and len(box) == 4   # 사람당 한 통
    assert box[0]["From"] == "edurenew@example.test" and not AMOUNT_RE.search(box[0].get_content())
    r2 = remind(c, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=box.append)
    assert r2["sent"] == [] and len(box) == 4                                   # 같은 메시지는 다시 안 보냄
    r3 = remind(c, run_dir, "2027-05-17", True, "김헤슬", ledger, sender=box.append)
    assert [s["to"] for s in r3["sent"]] == ["김헤슬"]                           # 날짜가 되면 새 리마인더만
