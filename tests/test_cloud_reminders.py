"""클라우드 예약 발송. 승인·기록 복구·실제 날짜·장애·재실행을 가짜 서비스로 확인한다."""
import copy
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import zipfile

import pytest

from edurenew import cloud_reminders as C, messages as M
from edurenew.snapshot import load_config


@pytest.fixture(autouse=True)
def no_deployment_end_date(monkeypatch):
    monkeypatch.delenv("EDURENEW_REMINDERS_END_DATE", raising=False)


@pytest.fixture
def bundle():
    cfg = load_config()
    cfg = {"approvers": ["김헤슬", "노헤슬"], "messaging": copy.deepcopy(cfg["messaging"])}
    cfg["messaging"]["allow_send"] = True
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    msg = M._msg("김헤슬", "확인·초안", today, "[EduRenew] 확인 안내", ["교육 자료 확인"], "example")
    return {"schema": 1, "cfg": cfg, "user": "김헤슬", "approved": ["EDU-example"],
            "data": {"approver": "김헤슬", "messages": [msg]}, "seed_sent": ["already-sent"]}


@pytest.fixture
def github_env(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "example/repo")
    monkeypatch.setenv("GITHUB_REF_NAME", "main")
    monkeypatch.setenv("GITHUB_RUN_ID", "100")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")


class FakeGitHub:
    def __init__(self, *, runs=None, sent=None, artifacts=True):
        self.runs = [] if runs is None else runs
        self.sent = ["cloud-sent"] if sent is None else sent
        self.artifacts = artifacts
        self.paths = []

    def get(self, path, *, binary=False):
        self.paths.append(path)
        if binary:
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w") as archive:
                archive.writestr("sent.json", json.dumps(self.sent))
            return output.getvalue()
        if "/workflows/" in path:
            return {"workflow_runs": self.runs}
        run_id = path.split("/runs/")[1].split("/")[0]
        return {"artifacts": [{"id": 10, "name": C.ARTIFACT_PREFIX + run_id + "-1", "expired": False}] if self.artifacts else []}


def test_initialize_requires_explicit_mode_and_imports_existing_ledger(bundle, tmp_path, github_env):
    with pytest.raises(ValueError):
        C.restore_state(bundle, tmp_path, initialize=False, github=FakeGitHub())
    assert not (tmp_path / "ready").exists()
    C.restore_state(bundle, tmp_path, initialize=True, github=FakeGitHub())
    assert M.load_sent(tmp_path / "sent.json") == {"already-sent"}


def test_restore_uses_latest_record_and_never_resets_it_on_initialize(bundle, tmp_path, github_env):
    github = FakeGitHub(runs=[{"id": 99, "conclusion": "failure"}, {"id": 98, "conclusion": "success"}])
    C.restore_state(bundle, tmp_path, initialize=True, github=github)
    assert M.load_sent(tmp_path / "sent.json") == {"already-sent", "cloud-sent"}
    assert any("/runs/99/artifacts" in p for p in github.paths)


def test_missing_or_corrupt_latest_state_blocks_instead_of_replaying_old_state(bundle, tmp_path, github_env):
    for github in [FakeGitHub(runs=[{"id": 99, "conclusion": "success"}], artifacts=False),
                   FakeGitHub(runs=[{"id": 99, "conclusion": "success"}], sent={"broken": True})]:
        with pytest.raises(ValueError):
            C.restore_state(bundle, tmp_path, initialize=True, github=github)
        assert not (tmp_path / "ready").exists()


def test_same_run_retry_restores_previous_attempt(bundle, tmp_path, github_env, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    github = FakeGitHub(runs=[{"id": 99, "conclusion": "success"}])
    C.restore_state(bundle, tmp_path, initialize=False, github=github)
    assert any("/runs/100/artifacts" in p for p in github.paths)


def test_retry_with_missing_immediately_previous_attempt_blocks(bundle, tmp_path, github_env, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "3")
    with pytest.raises(ValueError):
        C.restore_state(bundle, tmp_path, initialize=False, github=FakeGitHub())
    assert not (tmp_path / "ready").exists()


@pytest.mark.parametrize("problem", ["unapproved", "wrong_approver", "disabled", "secret", "out_of_scope", "bad_env"])
def test_rejects_invalid_bundle_before_state_write(bundle, tmp_path, github_env, problem):
    if problem == "unapproved":
        bundle["approved"] = []
    elif problem == "wrong_approver":
        bundle["user"] = "이헤슬"
    elif problem == "disabled":
        bundle["cfg"]["messaging"]["allow_send"] = False
    elif problem == "secret":
        bundle["data"]["messages"][0]["lines"] = ["sk-privatekey123456"]
    elif problem == "out_of_scope":
        bundle["data"]["messages"][0]["lines"] = ["TXN-2026-H1-007 확인"]
    else:
        bundle["cfg"]["messaging"]["people"]["김헤슬"]["mail_env"] = "SMTP_PASSWORD"
    with pytest.raises((ValueError, PermissionError)):
        C.restore_state(bundle, tmp_path, initialize=True, github=FakeGitHub())
    assert not list(tmp_path.iterdir())


def test_send_once_and_preview_does_not_send(bundle, tmp_path, github_env, monkeypatch):
    C.restore_state(bundle, tmp_path, initialize=True, github=FakeGitHub())
    smtp = {"SMTP_HOST": "smtp.example.test", "MAIL_FROM": "sender@example.test", "MAIL_TO_KIM": "kim@example.test"}
    box = []
    result = C.run_reminders(bundle, smtp, tmp_path, send=False, sender=box.append)
    assert result["due"] == 1 and not box
    first = C.run_reminders(bundle, smtp, tmp_path, send=True, sender=box.append)
    second = C.run_reminders(bundle, smtp, tmp_path, send=True, sender=box.append)
    assert first["sent_mails"] == 1 and second["sent_mails"] == 0 and len(box) == 1
    assert first["date_kst"] == datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    assert "kim@example.test" not in json.dumps(first)


def test_partial_failure_keeps_first_recipient_for_next_cloud_run(bundle, tmp_path, github_env):
    bundle["data"]["messages"].append(M._msg("노헤슬", "개편 안건", bundle["data"]["messages"][0]["due"], "개편 안내", ["확인"], "other"))
    C.restore_state(bundle, tmp_path, initialize=True, github=FakeGitHub())
    smtp = {"SMTP_HOST": "smtp.example.test", "MAIL_FROM": "sender@example.test", "MAIL_TO_KIM": "kim@example.test", "MAIL_TO_NOH": "noh@example.test"}
    box = []
    def fail_second(em):
        if box:
            raise OSError("private-server-response")
        box.append(em)
    with pytest.raises(OSError):
        C.run_reminders(bundle, smtp, tmp_path, send=True, sender=fail_second)
    assert (tmp_path / "ready").exists()
    persisted = sorted(M.load_sent(tmp_path / "sent.json"))
    next_dir = tmp_path / "next"
    C.restore_state(bundle, next_dir, initialize=False, github=FakeGitHub(runs=[{"id": 99, "conclusion": "failure"}], sent=persisted))
    C.run_reminders(bundle, smtp, next_dir, send=True, sender=box.append)
    assert len(box) == 2 and box[0]["To"] != box[1]["To"]


def test_cli_failure_does_not_leak_secret(monkeypatch, capsys):
    monkeypatch.setenv("EDURENEW_REMINDER_INPUT", "private-invalid-input")
    assert C.main(["preview"]) == 3
    assert "private-invalid-input" not in capsys.readouterr().out


def test_pack_approved_result_keeps_local_send_disabled(bundle, tmp_path):
    (tmp_path / "run.json").write_text(json.dumps({"approver": "김헤슬", "approved": ["EDU-example"]}), encoding="utf-8")
    (tmp_path / "messages.json").write_text(json.dumps(bundle["data"]), encoding="utf-8")
    ledger = tmp_path / "sent.json"
    M.save_sent(ledger, {"previous"})
    cfg = copy.deepcopy(bundle["cfg"])
    cfg["messaging"]["allow_send"] = False
    packed = C.make_bundle(cfg, tmp_path, ledger)
    assert packed["seed_sent"] == ["previous"] and packed["cfg"]["messaging"]["allow_send"]
    assert not cfg["messaging"]["allow_send"]


def test_workflow_limits_secret_execution_and_always_preserves_ready_state():
    import yaml
    path = Path(__file__).resolve().parents[1] / ".github/workflows/cloud-reminders.yml"
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"schedule", "workflow_dispatch"}
    assert workflow["on"]["schedule"] == [{"cron": "0 0 * * *"}]
    assert workflow["permissions"] == {"contents": "read", "actions": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    job = workflow["jobs"]["reminders"]
    assert "EDURENEW_REMINDERS_ENABLED" in job["if"] and "default_branch" in job["if"]
    upload = job["steps"][-1]
    assert "always()" in upload["if"] and "ready" in upload["if"]
    assert upload["with"]["path"] == "outputs/cloud-state/sent.json"
    for step in job["steps"]:
        if "uses" in step:
            assert len(step["uses"].split("@")[1]) == 40


def test_final_day_sends_one_notice_per_address_once(bundle, tmp_path, github_env, monkeypatch):
    monkeypatch.setenv("EDURENEW_REMINDERS_END_DATE", "2026-12-03")
    monkeypatch.setattr(C, "today_kst", lambda: "2026-12-03")
    # 이미 처리한 안건만 있어도 마지막 날 안내는 한 통 발송한다.
    bundle["seed_sent"].append(bundle["data"]["messages"][0]["key"])
    C.restore_state(bundle, tmp_path, initialize=True, github=FakeGitHub())
    smtp = {"SMTP_HOST": "smtp.example.test", "MAIL_FROM": "sender@example.test",
            "MAIL_TO_KIM": "demo@example.test", "MAIL_TO_LEE": "demo@example.test",
            "MAIL_TO_PARK": "demo@example.test", "MAIL_TO_NOH": "demo@example.test"}
    box = []
    first = C.run_reminders(bundle, smtp, tmp_path, send=True, sender=box.append)
    again = C.run_reminders(bundle, smtp, tmp_path, send=True, sender=box.append)
    assert first["sent_mails"] == 1 and again["sent_mails"] == 0
    assert len(box) == 1 and "마지막 자동 발송 안내" in box[0]["Subject"]
    assert len(bundle["data"]["messages"]) == 1


def test_after_end_date_blocks_before_credentials_or_state_access(bundle, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EDURENEW_REMINDERS_END_DATE", "2026-12-03")
    monkeypatch.setattr(C, "today_kst", lambda: "2026-12-04")
    monkeypatch.setattr(C, "restore_state", lambda *a, **k: pytest.fail("종료 후 기록 복구 불필요"))
    monkeypatch.delenv("EDURENEW_REMINDER_INPUT", raising=False)
    monkeypatch.delenv("EDURENEW_SMTP", raising=False)
    assert C.main(["send"]) == 0
    assert '"mode": "expired"' in capsys.readouterr().out
    assert C.run_reminders(bundle, {}, tmp_path, send=True, sender=lambda m: pytest.fail("종료 후 발송 금지"))["mode"] == "expired"
    assert not list(tmp_path.iterdir())


def test_invalid_end_date_blocks_send(monkeypatch, capsys):
    monkeypatch.setenv("EDURENEW_REMINDERS_END_DATE", "invalid")
    assert C.main(["send"]) == 3
    assert "ValueError" in capsys.readouterr().out


def test_shutdown_job_has_only_actions_write_and_no_mail_secrets():
    import yaml
    path = Path(__file__).resolve().parents[1] / ".github/workflows/cloud-reminders.yml"
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    shutdown = workflow["jobs"]["stop-after-last-day"]
    assert shutdown["permissions"] == {"actions": "write"}
    assert "always()" in shutdown["if"] and "close_after_run" in shutdown["if"]
    assert "/disable" in shutdown["steps"][0]["run"]
    assert "secrets." not in json.dumps(shutdown)
