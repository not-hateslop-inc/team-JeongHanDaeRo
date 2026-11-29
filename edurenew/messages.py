"""4명 커뮤니케이션 — 실행 결과로 역할별 알림 메일을 만들고(발행 때 messages.json), `remind`로 보낸다.

- 누구에게·언제·무엇을: 코드가 정한다(LLM 없음). 역할 분담은 plan §3 원칙(박헤슬 공지·진행, 김헤슬 교육 내용,
  이헤슬 지출 검토, 노헤슬 총괄)과 config messaging.people.
- 내용: 금액 없이 ID만(교육·운영 쪽 문서와 같은 원칙). 재무 ID는 받는 사람이 볼 수 있는 부서 것만(POL-003).
- 보내기: 기본은 미리 보기. --send + messaging.allow_send + 승인자 실행 + 승인된 실행 결과일 때만 SMTP로 보낸다.
- 중복: 메시지 키(받는 사람·종류·대상·시점) 단위로 outputs/sent_messages.json 에 기록, 같은 키는 다시 안 보냄.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import date, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from .validate import AMOUNT_RE

FIN_ID = re.compile(r"\b(?:TXN|BUD|CLM|PAY)-\d{4}-H[12]-\d{3}\b")
KEY_LIKE = re.compile(r"(sk-[A-Za-z0-9_-]{8,}|ntn_[A-Za-z0-9]{8,}|github_pat_\w{8,}|ghp_\w{8,})")
APPROVAL_WORDS = ("승인해", "승인 요청", "승인 필요", "승인할")


def _key(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def _msg(to: str, trigger: str, due: str, subject: str, lines: list[str], ref: str) -> dict:
    return {"key": _key(to, trigger, ref, due), "to": to, "trigger": trigger, "due": due, "ref": ref,
            "subject": subject, "lines": [AMOUNT_RE.sub("(금액은 산출서 참고)", ln) for ln in lines]}


def build_messages(state: dict, cfg: dict) -> list[dict]:
    """실행 상태 → 메시지 목록. 순수 함수(보내지 않음)."""
    mc = cfg.get("messaging", {})
    roles = {v["role"]: k for k, v in mc.get("people", {}).items()}
    edu, fin, ops, ceo = roles.get("교육"), roles.get("재무"), roles.get("운영"), roles.get("총괄")
    run_day = cfg.get("reference_date") or date.today().isoformat()
    approved = set(state.get("approval", {}).get("approved", []))
    out = []
    # 1) 회차 담당자: 승인된 2027 회차 수업 N일 전
    for rec in state.get("records", []):
        if rec["EDU-ID"] not in approved or not rec.get("교육일"):
            continue
        day = date.fromisoformat(rec["교육일"])
        for n in mc.get("lead_days", [14, 3]):
            lines = [f"{rec['EDU-ID']} {rec['세션명']} — 교육일 {rec['교육일']} (D-{n})", f"조치: {rec['조치']}",
                     f"실습 저장소: {rec.get('실습 저장소') or '없음'}"]
            if rec.get("관련 행사(EVT-ID)"):
                lines.append("관련 행사: " + ", ".join(rec["관련 행사(EVT-ID)"]))
            if rec.get("근거 운영 문서(OPS-ID)"):
                lines.append("근거 운영 문서: " + ", ".join(rec["근거 운영 문서(OPS-ID)"]))
            lines += [f"- {c}" for c in rec.get("변경 이력", [])[:3]]
            out.append(_msg(rec.get("담당자") or edu, f"수업 D-{n}", (day - timedelta(days=n)).isoformat(),
                            f"[EduRenew] {rec['세션명']} D-{n} 준비", lines, rec["EDU-ID"]))
    # 2) 교육 담당: 확인 필요·미승인 초안
    pending = [r["EDU-ID"] for r in state.get("records", []) if r["EDU-ID"] not in approved]
    if edu and (state.get("needs_review") or pending):
        lines = []
        if state.get("needs_review"):
            lines.append("확인 필요(실시·피드백 후 판정): " + ", ".join(state["needs_review"]))
        if pending:
            lines.append("아직 발행 안 된 2027 초안: " + ", ".join(pending))
        out.append(_msg(edu, "확인·초안", run_day, "[EduRenew] 확인 필요 회차와 미발행 초안", lines, state.get("digest", "")))
    # 3) 경보 → 역할별
    for a in state.get("alerts", []):
        detail = a["detail"]
        if a["kind"] in ("행사×OPS-035", "행사 정렬", "슬롯 초과", "슬롯 부족"):
            out.append(_msg(ops, a["kind"], run_day, f"[EduRenew] {a['kind']} ({a['level']})",
                            [detail, f"교육 내용 확인: {edu}"], detail[:40]))
            m = re.search(r"\((\d{4}-\d{2}-\d{2})\)", detail)
            if a["kind"] == "행사×OPS-035" and m and ceo:  # 행사 3일 전까지 안 풀리면 총괄에게(remind 시점에 아직 경보면 보냄)
                esc = (date.fromisoformat(m.group(1)) - timedelta(days=3)).isoformat()
                out.append(_msg(ceo, "행사 D-3 미해결", esc, "[EduRenew] 행사 D-3: OPS-035 미해결", [detail], detail[:40]))
        elif a["kind"] in ("예산 초과", "예산 판정 보류"):
            out.append(_msg(ceo, a["kind"], run_day, f"[EduRenew] {a['kind']} — 결정 필요",
                            [f"{a['kind']}: 담당자 리포트 §3 예산 산출서 참고", f"지출 검토: {fin} · 진행: {ops}"], a["kind"]))
        elif a["kind"] == "분류 정정 권고":
            out.append(_msg(fin, a["kind"], run_day, "[EduRenew] 회계 분류 정정 권고", [detail], detail[:20]))
    # 4) 재무: 회계 결함은 ID만
    issues = state.get("fin_issues", [])
    if fin and issues:
        out.append(_msg(fin, "회계 결함", run_day, "[EduRenew] 회계 기록 확인 요청(ID만)",
                        [f"{i['id']} ({i['dept']}): {i['kind']}" for i in issues], state.get("digest", "")))
    # 5) 총괄: 신규·통합 안건
    cur = state.get("curriculum", {})
    agenda = [f"통합: {m['merged']} → {m['into']}" for m in cur.get("merges", [])] + \
             [f"추가 제안: {a['title']} ({a['action']})" for a in cur.get("additions", [])]
    if ceo and agenda:
        out.append(_msg(ceo, "개편 안건", run_day, "[EduRenew] 개편 안건(등급 밖)", agenda, state.get("digest", "")))
    return [m for m in out if m["to"]]


def validate_message(m: dict, cfg: dict, id_dept: dict[str, str]) -> list[str]:
    """보내기 전 검사: 금액·키 문자열, 받는 사람이 볼 수 없는 재무 ID(POL-003), 열람 전용에게 승인 요청."""
    p = cfg.get("messaging", {}).get("people", {}).get(m["to"])
    if not p:
        return [f"받는 사람 '{m['to']}'이 messaging.people에 없음"]
    text = m["subject"] + "\n" + "\n".join(m["lines"])
    errs = []
    if AMOUNT_RE.search(text):
        errs.append("금액 표기")
    if KEY_LIKE.search(text):
        errs.append("키 문자열")
    scope = p.get("finance_scope", "")
    for fid in set(FIN_ID.findall(text)):
        dept = id_dept.get(fid)
        if scope != "전체" and dept != scope:
            errs.append(f"{fid}: {m['to']} 열람 범위 밖(POL-003)")
    if p.get("view_only") and any(w in text for w in APPROVAL_WORDS):
        errs.append("열람 전용에게 승인 요청")
    return errs


def due(msgs: list[dict], today: str, sent: set[str]) -> list[dict]:
    """오늘까지 보낼 시점이 된, 아직 안 보낸 메시지. 수업 리마인더는 수업일이 지났으면 버린다."""
    out = []
    for m in msgs:
        if m["due"] > today:
            continue
        if m["trigger"].startswith("수업 D-"):
            n = int(m["trigger"].split("-")[1])
            if date.fromisoformat(m["due"]) + timedelta(days=n) < date.fromisoformat(today):
                continue
        out.append(m)
    # 같은 회차의 수업 리마인더가 여러 개 밀려 있으면(D-14·D-3) 가장 최근 것만
    latest = {}
    for m in out:
        target = (m["to"], m["ref"])
        if m["trigger"].startswith("수업 D-") and (target not in latest or m["due"] > latest[target]["due"]):
            latest[target] = m
    # 최신 알림을 이미 보냈어도 오래된 D-14를 다시 선택하지 않는다.
    return [m for m in out if m["key"] not in sent and
            (not m["trigger"].startswith("수업 D-") or latest[(m["to"], m["ref"])] is m)]


def digest_by_person(msgs: list[dict]) -> dict[str, list[dict]]:
    by = {}
    for m in msgs:
        by.setdefault(m["to"], []).append(m)
    return by


def render_mail(to: str, items: list[dict], sender: str, address: str) -> EmailMessage:
    em = EmailMessage()
    em["From"], em["To"] = sender, address
    em["Date"] = formatdate(localtime=True)
    em["Message-ID"] = make_msgid()
    em["Subject"] = items[0]["subject"] if len(items) == 1 else f"[EduRenew] {to}님 알림 {len(items)}건"
    body = [f"{to}님, 안녕하세요. EduRenew에서 확인할 내용을 안내드립니다.",
            "수업 준비 사항과 확인이 필요한 항목을 아래에서 확인해 주세요.",
            "비용 관련 상세 내용은 열람 권한이 있는 담당자 리포트를 참고해 주세요.", ""]
    for m in items:
        body += [f"■ {m['subject']}", *m["lines"], ""]
    body.append(f"메시지 키: {', '.join(m['key'] for m in items)}")
    em.set_content("\n".join(body))
    return em


def smtp_send(em: EmailMessage) -> None:
    import smtplib
    host, port = os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587"))
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with cls(host, port, timeout=20) as s:
        if port != 465:
            s.starttls()
        if os.getenv("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        if s.send_message(em):
            raise OSError("SMTP 서버가 수신 주소를 거부했습니다")


def load_sent(path: Path) -> set[str]:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if not isinstance(data, list) or any(not isinstance(k, str) for k in data):
        raise ValueError("발송 기록 형식 오류 — 기록을 확인하기 전에는 발송하지 않습니다")
    return set(data)


def save_sent(path: Path, sent: set[str]) -> None:
    """기존 기록을 훼손하지 않도록 같은 디렉터리에서 원자적으로 교체한다."""
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(sorted(sent), f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def sending_lock(ledger: Path):
    """같은 기록을 쓰는 수동·예약 발송을 막는다. 프로세스 종료 시 OS가 잠금을 해제한다."""
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.with_suffix(ledger.suffix + ".lock").open("a+b") as f:
        f.seek(0, os.SEEK_END)
        if not f.tell():
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise PermissionError("같은 발송 기록을 사용하는 다른 작업이 실행 중입니다") from None
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def remind(cfg: dict, run_dir: Path, today: str, send: bool, user: str, ledger: Path, sender=smtp_send) -> dict:
    """run_dir/messages.json 에서 오늘 보낼 메시지를 골라 미리 보기 또는 발송. 반환: 요약."""
    date.fromisoformat(today)  # 잘못된 날짜는 발송 전에 거부
    if send:
        with sending_lock(ledger):
            return _remind(cfg, run_dir, today, send, user, ledger, sender)
    return _remind(cfg, run_dir, today, send, user, ledger, sender)


def _remind(cfg, run_dir, today, send, user, ledger, sender):
    data = json.loads((run_dir / "messages.json").read_text(encoding="utf-8"))
    sent = load_sent(ledger)
    todo = due(data["messages"], today, sent)
    ok, blocked = [], []
    for m in todo:
        errs = validate_message(m, cfg, data.get("id_dept", {}))
        (blocked if errs else ok).append({**m, "errors": errs})
    res = {"today": today, "due": len(todo), "ok": ok, "blocked": blocked, "sent": [], "skipped": [], "mode": "미리 보기"}
    if not send:
        return res
    mc, approvers = cfg.get("messaging", {}), cfg.get("approvers", ["김헤슬", "노헤슬"])
    if not mc.get("allow_send"):
        raise PermissionError("config messaging.allow_send 가 false — 메일 발송을 막아 두었습니다")
    if user not in approvers:
        raise PermissionError(f"{user}은 발송 권한 없음(승인자: {', '.join(approvers)})")
    if data.get("approver") not in approvers:
        raise PermissionError("승인된 실행 결과가 아님(run --approve 로 승인한 결과에서만 발송)")
    sender_addr = os.getenv("MAIL_FROM")
    if not sender_addr:
        raise PermissionError(".env 에 MAIL_FROM(보내는 주소)이 없습니다")
    res["mode"] = "발송"
    for person, items in digest_by_person(ok).items():
        addr = os.getenv(mc["people"][person].get("mail_env", ""))
        if not addr:
            res["skipped"] += [f"{person}: .env {mc['people'][person].get('mail_env')} 주소 없음"]
            continue
        sender(render_mail(person, items, sender_addr, addr))
        sent |= {m["key"] for m in items}
        res["sent"].append({"to": person, "count": len(items)})
        save_sent(ledger, sent)  # 한 사람 보낼 때마다 기록(중간 실패에도 성공한 사람은 재발송 안 함)
    return res
