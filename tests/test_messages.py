"""4명 알림 메일 — 역할별 대상, 금액 없음, POL-003, 발송 조건, 중복 방지. 가짜 SMTP(네트워크 없음)."""
import copy
import json

import pytest
from langgraph.types import Command

from edurenew import graph as G
from edurenew.messages import build_messages, due, remind, save_sent, sending_lock, validate_message
from edurenew.publish import publish
from edurenew.snapshot import load_config
from edurenew.validate import AMOUNT_RE

CFG = load_config()
CFG["messaging"]["allow_send"] = False  # 로컬 실발송 설정과 무관하게 기본 차단을 검증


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


def lesson_messages():
    return [{"key": str(n), "to": "김헤슬", "trigger": f"수업 D-{n}", "ref": "EDU-test",
             "due": day, "subject": "수업 준비", "lines": ["교육일 2027-03-11"]}
            for n, day in [(14, "2027-02-25"), (3, "2027-03-08")]]


def test_lead_days_catchup_and_no_old_reminder_after_d3():
    m = lesson_messages()
    assert due(m, "2027-02-24", set()) == []
    assert [x["key"] for x in due(m, "2027-02-25", set())] == ["14"]
    assert [x["key"] for x in due(m, "2027-03-01", set())] == ["14"]
    assert due(m, "2027-03-01", {"14"}) == []
    assert [x["key"] for x in due(m, "2027-03-08", {"14"})] == ["3"]
    assert [x["key"] for x in due(m, "2027-03-09", set())] == ["3"]
    assert due(m, "2027-03-09", {"3"}) == []  # 놓친 D-14가 뒤늦게 발송되면 안 됨
    assert due(m, "2027-03-12", set()) == []


def test_sending_lock_prevents_overlapping_processes(tmp_path):
    import subprocess
    import sys
    ledger = tmp_path / "sent.json"
    code = "from pathlib import Path; from edurenew.messages import sending_lock; import sys\nwith sending_lock(Path(sys.argv[1])): pass"
    with sending_lock(ledger):
        child = subprocess.run([sys.executable, "-c", code, str(ledger)], capture_output=True)
        assert child.returncode != 0
        assert b"PermissionError" in child.stderr
    # OS 잠금이 정상 해제돼 다음 실행이 가능하다.
    with sending_lock(ledger):
        pass


def test_atomic_ledger_preserves_previous_on_write_failure(tmp_path, monkeypatch):
    import edurenew.messages as M
    ledger = tmp_path / "sent.json"
    save_sent(ledger, {"old"})
    def fail(*args):
        raise OSError("disk error")
    monkeypatch.setattr(M.os, "replace", fail)
    with pytest.raises(OSError):
        save_sent(ledger, {"old", "new"})
    assert json.loads(ledger.read_text()) == ["old"]
    assert not list(tmp_path.glob("*.tmp"))


def test_partial_smtp_failure_keeps_successful_recipients(run_dir, tmp_path, monkeypatch):
    c = copy.deepcopy(CFG)
    c["messaging"]["allow_send"] = True
    monkeypatch.setenv("MAIL_FROM", "sender@example.test")
    for p in c["messaging"]["people"].values():
        monkeypatch.setenv(p["mail_env"], p["mail_env"] + "@example.test")
    box = []
    def fail_second(em):
        if box:
            raise OSError("SMTP failure")
        box.append(em)
    ledger = tmp_path / "sent.json"
    with pytest.raises(OSError):
        remind(c, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=fail_second)
    first = box[0]["To"]
    remind(c, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=box.append)
    assert sum(em["To"] == first for em in box) == 1


def test_missing_address_is_not_marked_sent_and_corrupt_ledger_blocks(run_dir, tmp_path, monkeypatch):
    c = copy.deepcopy(CFG)
    c["messaging"]["allow_send"] = True
    monkeypatch.setenv("MAIL_FROM", "sender@example.test")
    for p in c["messaging"]["people"].values():
        monkeypatch.delenv(p["mail_env"], raising=False)
    ledger, box = tmp_path / "sent.json", []
    r = remind(c, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=box.append)
    assert len(r["skipped"]) == 4 and not box and not ledger.exists()
    ledger.write_text('{"broken": true}', encoding="utf-8")
    with pytest.raises(ValueError):
        remind(c, run_dir, "2027-02-25", True, "김헤슬", ledger, sender=box.append)
    assert box == []


def test_cli_uses_actual_kst_date_and_separate_ledger(tmp_path, monkeypatch, capsys):
    from datetime import datetime, timedelta, timezone
    import edurenew.messages as M
    from edurenew.__main__ import main
    captured = {}
    def fake_remind(cfg, run_dir, today, send, user, ledger):
        captured.update(today=today, ledger=ledger, send=send)
        return {"mode": "미리 보기", "today": today, "due": 0, "ok": [], "blocked": [], "sent": [], "skipped": []}
    monkeypatch.setattr(M, "remind", fake_remind)
    ledger = tmp_path / "demo.json"
    assert main(["remind", "--run", str(tmp_path), "--ledger", str(ledger)]) == 0
    assert captured == {"today": datetime.now(timezone(timedelta(hours=9))).date().isoformat(),
                        "ledger": ledger, "send": False}


def test_cli_smtp_error_does_not_print_server_response(tmp_path, monkeypatch, capsys):
    import edurenew.messages as M
    from edurenew.__main__ import main
    def fail(*args):
        raise OSError("sensitive-server-response")
    monkeypatch.setattr(M, "remind", fail)
    assert main(["remind", "--run", str(tmp_path), "--send"]) == 3
    captured = capsys.readouterr()
    assert "sensitive-server-response" not in captured.err + captured.out
    assert "OSError" in captured.err


def test_cli_validation_failure_sets_nonzero_exit(tmp_path, monkeypatch, capsys):
    import edurenew.messages as M
    from edurenew.__main__ import main
    def blocked(*args):
        return {"mode": "발송", "today": "2027-02-25", "due": 1, "ok": [], "sent": [], "skipped": [],
                "blocked": [{"to": "김헤슬", "subject": "권한 검사", "errors": ["POL-003"]}]}
    monkeypatch.setattr(M, "remind", blocked)
    assert main(["remind", "--run", str(tmp_path), "--send"]) == 3
