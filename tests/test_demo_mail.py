"""시연 메일: 승인 후 즉시 발송, 운영 기록 분리, 실패 재시도. 실제 SMTP 없음."""
import copy
import json
from pathlib import Path

import pytest
from langgraph.types import Command

from edurenew.demo_mail import send_demo
from edurenew import graph as G, messages as M, ui_publish
from edurenew.snapshot import load_config


@pytest.fixture
def approved(tmp_path, monkeypatch):
    cfg = copy.deepcopy(load_config())
    cfg["messaging"]["allow_send"] = False
    graph = G.build_graph()
    conf = {"configurable": {"thread_id": "demo-mail"}, "recursion_limit": 30}
    graph.invoke({"cfg": cfg, "user": "김헤슬"}, conf)
    graph.invoke(Command(resume={"approve": "all"}), conf)
    state = graph.get_state(conf).values
    monkeypatch.setenv("MAIL_FROM", "sender@example.test")
    monkeypatch.setenv("MAIL_TO_KIM", "kim@example.test")
    monkeypatch.delenv("MAIL_TO_DEMO", raising=False)
    return state


def test_immediate_summary_once_per_session_and_result(approved, tmp_path, monkeypatch):
    box = []
    run_dir = Path("run-example")
    call = lambda session: send_demo(approved, run_dir, session, demo_root=tmp_path, sender=box.append)
    first = call("리허설")
    assert first["sent"] == [{"to": "김헤슬", "count": 1}]
    assert not call("리허설")["sent"] and len(box) == 1
    assert call("본 시연")["sent"] and len(box) == 2
    assert box[0]["To"] == "kim@example.test" and box[0]["Subject"].startswith("[시연]")
    assert "EDU-2027" in box[0].get_content()
    assert not approved["cfg"]["messaging"]["allow_send"]
    assert not (tmp_path / "sent_messages.json").exists()
    monkeypatch.setenv("MAIL_TO_DEMO", "demo@example.test")
    call("다른 수신 주소")
    assert box[-1]["To"] == "demo@example.test"


@pytest.mark.parametrize("problem", ["pending", "viewer", "different_approver", "blank_session"])
def test_requires_approved_result_before_writes(approved, tmp_path, problem):
    if problem == "pending":
        approved["approval"]["approved"] = []
    elif problem == "viewer":
        approved["user"] = "이헤슬"
    elif problem == "different_approver":
        approved["approval"]["by"] = "노헤슬"
    with pytest.raises((PermissionError, ValueError)):
        send_demo(approved, Path("run-example"), " " if problem == "blank_session" else "리허설",
                  demo_root=tmp_path, sender=lambda m: pytest.fail("발송 금지"))
    assert not list(tmp_path.iterdir())


def test_smtp_failure_retry_and_missing_address(approved, tmp_path, monkeypatch):
    box = []
    def fail(m):
        raise OSError("private-server-response")
    kwargs = dict(demo_root=tmp_path)
    with pytest.raises(OSError):
        send_demo(approved, Path("run-example"), "리허설", sender=fail, **kwargs)
    monkeypatch.delenv("MAIL_TO_KIM")
    missing = send_demo(approved, Path("run-example"), "리허설", sender=box.append, **kwargs)
    assert missing["skipped"] and not box
    monkeypatch.setenv("MAIL_TO_KIM", "kim@example.test")
    assert send_demo(approved, Path("run-example"), "리허설", sender=box.append, **kwargs)["sent"]
    assert len(box) == 1


def test_validation_blocks_secrets(approved, tmp_path):
    approved["records"][0]["세션명"] = "sk-sensitivekey12345"
    # 첫 회차가 승인됐는지와 무관하게 승인 레코드에 주입한다.
    for rec in approved["records"]:
        if rec["EDU-ID"] in approved["approval"]["approved"]:
            rec["세션명"] = "sk-sensitivekey12345"
    result = send_demo(approved, Path("run-example"), "리허설", demo_root=tmp_path,
                       sender=lambda m: pytest.fail("검사 실패 시 발송 금지"))
    assert result["blocked"] and not result["sent"]


def test_save_then_mail_failure_preserves_result_and_retry_sends_mail_only(approved, tmp_path, monkeypatch):
    calls = []
    def failed(*args):
        calls.append("mail")
        raise OSError("private-server-response")
    monkeypatch.setattr(ui_publish, "send_demo", failed)
    result = ui_publish.save_approved(approved, to_notion=False, out_root=tmp_path, demo_session="리허설")
    assert result["error"] is None and result["mail"]["error"]
    assert "private-server-response" not in json.dumps(result)
    assert (Path(result["local_dir"]) / "messages.json").exists()
    monkeypatch.setattr(ui_publish, "publish", lambda *a: pytest.fail("메일 재시도에서 저장 재실행 금지"))
    monkeypatch.setattr(ui_publish, "send_demo", lambda *a: {"sent": [{"to": "김헤슬", "count": 1}]})
    assert ui_publish.send_demo_result(approved, Path(result["local_dir"]), "리허설")["sent"]


def test_notion_failure_does_not_send_summary(approved, tmp_path, monkeypatch):
    approved["source"] = "notion"
    monkeypatch.setattr(ui_publish, "notion_destination", lambda s: {})
    def fail(*args):
        raise OSError("notion unavailable")
    monkeypatch.setattr(ui_publish, "publish_to_notion", fail)
    monkeypatch.setattr(ui_publish, "send_demo", lambda *a: pytest.fail("노션 실패 시 발송 금지"))
    result = ui_publish.save_approved(approved, to_notion=True, out_root=tmp_path, demo_session="리허설")
    assert result["error"] and "mail" not in result


def test_streamlit_approval_sends_once_and_mail_only_retry(approved, tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    cfg = approved["cfg"]
    g = G.build_graph()
    conf = {"configurable": {"thread_id": "ui-demo"}, "recursion_limit": 30}
    pending = g.invoke({"cfg": cfg, "user": "김헤슬"}, conf)
    native_publish = ui_publish.publish
    monkeypatch.setattr(ui_publish, "publish", lambda state, out_root=None: native_publish(state, tmp_path / "outputs"))
    native_send = ui_publish.send_demo
    box = []
    monkeypatch.setattr(ui_publish, "send_demo", lambda state, run_dir, session: native_send(
        state, run_dir, session, demo_root=tmp_path / "demo", sender=box.append))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
    app.session_state["graph"] = g
    app.session_state["conf"] = conf
    app.session_state["pending"] = pending["__interrupt__"]
    app.run()
    next(c for c in app.checkbox if c.label == "승인·발행 후 시연 메일 보내기").check().run()
    next(b for b in app.button if b.label == "승인하고 반영").click().run()
    assert not app.exception and len(box) == 1
    assert any("시연 메일 발송 완료" in s.value for s in app.success)
    next(b for b in app.button if b.label == "시연 메일만 발송·재시도").click().run()
    assert not app.exception and len(box) == 1
    assert any("이미 발송" in s.value for s in app.info)
