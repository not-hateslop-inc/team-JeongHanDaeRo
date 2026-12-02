"""GitHub 호스팅 실행기의 예약 메일. 승인 입력·SMTP는 Secrets, 기록은 실행 산출물로 보관한다."""
from __future__ import annotations

import argparse
import copy
from datetime import date, datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import urllib.parse
import urllib.error
import urllib.request
import zipfile

from . import messages as M

WORKFLOW = "cloud-reminders.yml"
ARTIFACT_PREFIX = "edurenew-reminder-state-"
SMTP_NAMES = {"SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM",
              "MAIL_TO_KIM", "MAIL_TO_LEE", "MAIL_TO_PARK", "MAIL_TO_NOH"}


def today_kst() -> str:
    return datetime.now(timezone(timedelta(hours=9))).date().isoformat()


def final_day() -> str | None:
    value = os.getenv("EDURENEW_REMINDERS_END_DATE", "").strip()
    return date.fromisoformat(value).isoformat() if value else None


def window_closed() -> bool:
    end = final_day()
    return bool(end and today_kst() > end)


def final_notice(data: dict, cfg: dict, smtp: dict, end: str) -> dict:
    """사용자가 정한 마지막 날 안내. 같은 주소의 여러 역할은 한 통으로 합친다."""
    data = copy.deepcopy(data)
    addresses = set()
    for person, settings in cfg["messaging"]["people"].items():
        address = smtp.get(settings["mail_env"], "")
        if not address or address in addresses:
            continue
        addresses.add(address)
        notice = M._msg(person, "마지막 자동 발송 안내", end, "[EduRenew] 마지막 자동 발송 안내",
                        [f"정기 메일의 마지막 발송일은 {end}입니다.",
                         "오늘 알림 처리를 마친 뒤 예약 실행을 중지합니다.",
                         "다음 날부터는 날짜 제한에 따라 자동 메일을 보내지 않습니다.",
                         "Gmail 앱 비밀번호 폐기와 저장된 메일 설정 삭제는 별도로 진행해야 합니다."], end)
        notice["key"] = M._key("last-auto-mail", end, address)
        data["messages"].append(notice)
    return data


def validate_bundle(bundle: dict) -> None:
    if bundle.get("schema") != 1:
        raise ValueError("지원하지 않는 예약 입력 형식")
    cfg, data = bundle["cfg"], bundle["data"]
    approvers = cfg["approvers"]
    if not bundle.get("approved") or bundle["user"] not in approvers or data.get("approver") != bundle["user"]:
        raise PermissionError("승인된 결과가 아님")
    if cfg["messaging"].get("allow_send") is not True:
        raise PermissionError("클라우드 발송 허용 필요")
    if not isinstance(bundle["seed_sent"], list) or any(not isinstance(k, str) for k in bundle["seed_sent"]):
        raise ValueError("초기 발송 기록 형식 오류")
    for person in cfg["messaging"]["people"].values():
        if person["mail_env"] not in SMTP_NAMES - {"SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"}:
            raise ValueError("수신 주소 환경변수 형식 오류")
    keys = set()
    for msg in data["messages"]:
        if not isinstance(msg["key"], str) or msg["key"] in keys:
            raise ValueError("메시지 키 오류")
        keys.add(msg["key"])
        date.fromisoformat(msg["due"])
        if M.validate_message(msg, cfg, data.get("id_dept", {})):
            raise ValueError("메일 내용 검사 실패")


def make_bundle(cfg: dict, run_dir: Path, ledger: Path) -> dict:
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    data = json.loads((run_dir / "messages.json").read_text(encoding="utf-8"))
    cloud_cfg = {"approvers": cfg.get("approvers", ["김헤슬", "노헤슬"]), "messaging": copy.deepcopy(cfg["messaging"])}
    cloud_cfg["messaging"]["allow_send"] = True
    bundle = {"schema": 1, "cfg": cloud_cfg, "data": data, "user": run["approver"],
              "approved": run["approved"], "seed_sent": sorted(M.load_sent(ledger))}
    if run["approver"] != data["approver"]:
        raise ValueError("승인 결과 불일치")
    validate_bundle(bundle)
    return bundle


class GitHub:
    def get(self, path: str, *, binary: bool = False):
        # 토큰은 GitHub API에만 전송한다. 산출물 다운로드의 외부 리디렉션에는 urllib가
        # Authorization을 재전송할 수 있으므로 API 응답에서 받은 주소는 토큰 없이 연다.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        req = urllib.request.Request("https://api.github.com/" + path,
                                     headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                                              "Accept": "application/vnd.github+json"})
        opener = urllib.request.build_opener(NoRedirect())
        try:
            response = opener.open(req, timeout=30)
        except urllib.error.HTTPError as exc:
            if not binary or exc.code != 302:
                raise
            url = exc.headers["Location"]
            if urllib.parse.urlparse(url).scheme != "https":
                raise ValueError("산출물 다운로드 주소 오류")
            response = urllib.request.urlopen(url, timeout=30)
        with response:
            content = response.read()
        return content if binary else json.loads(content)


def restore_state(bundle: dict, state_dir: Path, *, initialize: bool, github=None) -> None:
    """가장 최근 완료 실행의 기록만 이어받는다. 기록 유실은 발송을 차단한다."""
    validate_bundle(bundle)
    github = github or GitHub()
    repo, branch = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REF_NAME"]
    current = int(os.environ["GITHUB_RUN_ID"])
    runs = github.get(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch={urllib.parse.quote(branch, safe='')}&status=completed&per_page=100")["workflow_runs"]
    previous = next((r for r in runs if r["id"] != current and r["conclusion"] != "skipped"), None)
    # 같은 실행을 재시도할 때는 앞선 시도에서 보존한 기록을 먼저 사용한다.
    attempt = int(os.getenv("GITHUB_RUN_ATTEMPT", "1"))
    run_id = current if attempt > 1 else previous["id"] if previous else None
    sent = None
    if run_id:
        expected_attempt = attempt - 1 if attempt > 1 else previous.get("run_attempt", 1)
        expected_name = f"{ARTIFACT_PREFIX}{run_id}-{expected_attempt}"
        artifacts = github.get(f"repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100")["artifacts"]
        artifacts = [a for a in artifacts if a["name"] == expected_name and not a["expired"]]
        if not artifacts:
            raise ValueError("직전 실행의 발송 기록이 없습니다. 확인 전까지 발송을 중단합니다")
        latest = max(artifacts, key=lambda a: a["id"])
        content = github.get(f"repos/{repo}/actions/artifacts/{latest['id']}/zip", binary=True)
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            sent = json.loads(archive.read("sent.json"))
        if not isinstance(sent, list) or any(not isinstance(k, str) for k in sent):
            raise ValueError("발송 기록 형식 오류")
    elif initialize:
        sent = bundle["seed_sent"]
    else:
        raise ValueError("초기 기록 등록을 먼저 실행하세요")
    state_dir.mkdir(parents=True, exist_ok=True)
    M.save_sent(state_dir / "sent.json", set(sent) | set(bundle["seed_sent"]))
    (state_dir / "ready").write_text("ready", encoding="utf-8")


def run_reminders(bundle: dict, smtp: dict, state_dir: Path, *, send: bool, sender=None) -> dict:
    today = today_kst()
    if window_closed():
        return {"date_kst": today, "mode": "expired", "due": 0, "sent_mails": 0, "skipped_roles": 0, "blocked": 0}
    validate_bundle(bundle)
    if not (state_dir / "ready").exists():
        raise PermissionError("복구한 발송 기록이 없음")
    if set(smtp) - SMTP_NAMES or not smtp.get("SMTP_HOST") or not smtp.get("MAIL_FROM"):
        raise ValueError("SMTP 설정 오류")
    # 격리된 Actions 프로세스에서만 주입한다. 로컬 .env 또는 공유 config.yaml은 쓰지 않는다.
    os.environ.update({name: str(smtp.get(name, "")) for name in SMTP_NAMES})
    run_dir = state_dir / "input"
    run_dir.mkdir(exist_ok=True)
    data = final_notice(bundle["data"], bundle["cfg"], smtp, today) if final_day() == today else bundle["data"]
    (run_dir / "messages.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result = M.remind(bundle["cfg"], run_dir, today, send, bundle["user"], state_dir / "sent.json", sender=sender or M.smtp_send)
    # 산출물·로그에는 주소, 제목, 본문, 비밀번호를 남기지 않는다.
    return {"date_kst": today, "mode": "send" if send else "preview", "due": result["due"],
            "sent_mails": len(result["sent"]), "skipped_roles": len(result["skipped"]), "blocked": len(result["blocked"])}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "initialize", "preview", "send"])
    parser.add_argument("--state-dir", type=Path, default=Path("outputs/cloud-state"))
    parser.add_argument("--run", type=Path)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--out", type=Path, default=Path(".cache/reminders/cloud"))
    args = parser.parse_args(argv)
    try:
        if args.mode == "prepare":
            from .llm import _load_dotenv
            from .snapshot import load_config
            if args.env_file:
                _load_dotenv(args.env_file.parent)
            if not args.run or not args.ledger or not args.ledger.is_file():
                raise ValueError("승인 결과와 기존 운영 발송 기록을 명시하세요")
            bundle = make_bundle(load_config(args.config), args.run, args.ledger)
            smtp = {key: os.getenv(key, "") for key in SMTP_NAMES}
            args.out.mkdir(parents=True, exist_ok=True)
            for name, data in [("input", bundle), ("smtp", smtp)]:
                text = json.dumps(data, ensure_ascii=False)
                if len(text.encode("utf-8")) >= 48 * 1024:
                    raise ValueError("GitHub Secret 크기 제한 초과")
                (args.out / f"{name}.json").write_text(text, encoding="utf-8")
            print("클라우드 입력 준비 완료. 로컬 비밀 파일은 커밋하지 마세요.")
            return 0
        if window_closed():
            print(json.dumps({"date_kst": today_kst(), "mode": "expired", "sent_mails": 0}))
            return 0
        bundle = json.loads(os.environ["EDURENEW_REMINDER_INPUT"])
        restore_state(bundle, args.state_dir, initialize=args.mode == "initialize")
        if args.mode == "initialize":
            print("기존 운영 발송 기록 등록 완료. 메일은 보내지 않았습니다.")
            return 0
        summary = run_reminders(bundle, json.loads(os.environ["EDURENEW_SMTP"]), args.state_dir, send=args.mode == "send")
        print(json.dumps(summary, ensure_ascii=False))
        return 3 if summary["blocked"] else 0
    except Exception as exc:
        print(f"클라우드 메일 중단: {type(exc).__name__}. 입력·권한·SMTP·직전 실행 기록을 확인하세요.")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
