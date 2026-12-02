"""승인 화면에서 선택한 시연 요약. 운영 리마인더·발송 기록과 분리한다."""
from __future__ import annotations

import copy
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import messages as M
from .snapshot import ROOT


def demo_recipient(cfg: dict) -> tuple[str | None, str]:
    person = next((p for p, v in cfg["messaging"]["people"].items() if v["role"] == "교육"), None)
    env_name = cfg["messaging"]["people"][person]["mail_env"] if person else ""
    return person, os.getenv("MAIL_TO_DEMO") or os.getenv(env_name, "")


def send_demo(state: dict, run_dir: Path, session: str, *, demo_root: Path | None = None, sender=None) -> dict:
    """명시적인 화면 요청 1회에만 발송 허용. 같은 회차·승인 결과는 재발송하지 않는다."""
    cfg = copy.deepcopy(state["cfg"])
    approval = state.get("approval", {})
    approvers = cfg.get("approvers", ["김헤슬", "노헤슬"])
    if state["user"] not in approvers or approval.get("by") != state["user"] or not approval.get("approved"):
        raise PermissionError("승인자가 승인한 결과만 시연 메일로 보낼 수 있습니다")
    session = session.strip()
    if not session:
        raise ValueError("시연 회차 이름을 입력하세요")
    person, _ = demo_recipient(cfg)
    if not person:
        raise ValueError("교육 담당 수신 역할이 없습니다")
    # 체크박스와 승인·발행 버튼으로 요청한 이번 시연에만 허용한다.
    # 공유 설정과 오전 9시 예약 발송의 허용 여부는 바꾸지 않는다.
    cfg["messaging"]["allow_send"] = True
    if os.getenv("MAIL_TO_DEMO"):
        cfg["messaging"]["people"][person]["mail_env"] = "MAIL_TO_DEMO"
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    approved = set(approval["approved"])
    lines = [f"시연 회차: {session}", f"승인한 교육 세션: {len(approved)}건",
             "아래 교육일에 맞춰 실습 저장소와 교육 자료를 확인해 주세요."]
    for rec in state["records"]:
        if rec["EDU-ID"] in approved:
            lines.append(f"- {rec['EDU-ID']} {rec['세션명']} · 교육일 {rec.get('교육일') or '미정'}")
            if rec.get("실습 저장소"):
                lines.append(f"  실습 저장소: {rec['실습 저장소']}")
    msg = M._msg(person, "승인 결과 시연", today, "[시연] [EduRenew] 승인한 교육 과정과 준비 안내", lines, run_dir.name)
    msg["key"] = M._key("demo", session, run_dir.name, person)
    root = (demo_root or ROOT / ".cache" / "reminders" / "demo") / M._key(session)
    payload_dir = root / run_dir.name
    payload_dir.mkdir(parents=True, exist_ok=True)
    (payload_dir / "messages.json").write_text(json.dumps({"approver": approval["by"], "messages": [msg]}, ensure_ascii=False), encoding="utf-8")
    return M.remind(cfg, payload_dir, today, True, state["user"], root / "sent.json", sender=sender or M.smtp_send)
