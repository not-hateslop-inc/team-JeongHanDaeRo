"""승인된 사본만 발행. 원본(Notion·GitHub·회계 시트)은 건드리지 않고 outputs/ 의 팀 사본에만 쓴다.
폴더 키 = 스냅샷 해시 + 실행 사용자 + 예산 입력 + 승인 결과 해시.
같은 입력·같은 승인이면 같은 폴더·같은 내용(멱등), 하나라도 다르면 다른 폴더(이전 결과 보존)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .report import render_report
from .snapshot import ROOT


def publish(state: dict, out_root: Path | None = None) -> Path:
    out_root = out_root or ROOT / "outputs"
    approved = set(state.get("approval", {}).get("approved", []))
    ap = state.get("approval", {})
    key = json.dumps({"user": state["user"], "budget": state.get("budget_input"), "approved": sorted(approved),
                      "overrides": ap.get("overrides", {}), "rejects": state.get("reject_notes", {})}, ensure_ascii=False, sort_keys=True)
    run_dir = out_root / f"run-{state['digest']}-{hashlib.sha256(key.encode()).hexdigest()[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "materials").mkdir(exist_ok=True)
    records = []
    for rec in state["records"]:
        rec = dict(rec)
        rec["상태"] = "발행(승인)" if rec["EDU-ID"] in approved else ("확인 필요" if rec["EDU-ID"] in state["needs_review"] else "초안(미승인)")
        rec["검증 오류"] = state.get("errors", {}).get(rec["EDU-ID"], [])
        records.append(rec)
        (run_dir / "materials" / f"{rec['EDU-ID']}.md").write_text(state["materials"][rec["EDU-ID"]], encoding="utf-8")
    if state.get("proposal_materials"):
        (run_dir / "materials" / "proposals").mkdir(exist_ok=True)
        for pid, md in state["proposal_materials"].items():
            (run_dir / "materials" / "proposals" / f"{pid}.md").write_text(md, encoding="utf-8")
    target = state["curriculum"]["target"]
    from .course_guide import render_guide
    (run_dir / f"curriculum_{target}.md").write_text(render_guide(state), encoding="utf-8")
    (run_dir / f"sessions_{target}.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    scores = [{k: v for k, v in r.items()} for r in state["scores"]]
    (run_dir / "scores.json").write_text(json.dumps(scores, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (run_dir / "docs_scores.json").write_text(json.dumps(state.get("doc_scores", []), ensure_ascii=False, indent=1), encoding="utf-8")
    archive = [{"EDU-ID": r["edu_id"], "표시": "이전 버전 기준", "사유": r["action_reasons"]} for r in state["scores"] if r["action"] == "이전 버전 표시"]
    (run_dir / "archive_marks.json").write_text(json.dumps(archive, ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "trace.jsonl").write_text("\n".join(json.dumps(t, ensure_ascii=False, default=str) for t in state.get("trace", [])) + "\n", encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps(json.loads(key) | {"digest": state["digest"], "approver": ap.get("by")}, ensure_ascii=False, indent=1), encoding="utf-8")
    cl = ["# 변경 이력", "", f"스냅샷 `{state['digest']}` · 실행 {state['user']} · 승인 {ap.get('summary', '-')}", ""]
    for sid, o in (ap.get("overrides") or {}).items():
        cl.append(f"- 판정 뒤집기 {sid}: {o.get('from')} → {o.get('to')} (사유: {o.get('reason')}, {ap.get('by')})")
    if ap.get("overrides"):
        cl.append("")
    for rec in records:
        cl.append(f"## {rec['EDU-ID']} {rec['세션명']} ({rec['상태']})")
        cl += [f"- {c}" for c in rec["변경 이력"]] or ["- 이전 버전 재사용"]
        cl.append("")
    (run_dir / "changelog.md").write_text("\n".join(cl), encoding="utf-8")
    (run_dir / "report.md").write_text(render_report(state), encoding="utf-8")
    (run_dir / "issues_for_github.md").write_text(_issues(state, records), encoding="utf-8")
    if state.get("cfg", {}).get("messaging"):  # 4명 알림 메일 초안(보내기는 python -m edurenew remind)
        from .messages import build_messages
        msgs = {"run": run_dir.name, "approver": ap.get("by"),
                "id_dept": {i["id"]: i["dept"] for i in state.get("fin_issues", [])},
                "messages": build_messages(state, state["cfg"])}
        (run_dir / "messages.json").write_text(json.dumps(msgs, ensure_ascii=False, indent=1), encoding="utf-8")
    latest = out_root / "LATEST"
    latest.write_text(run_dir.name, encoding="utf-8")
    return run_dir


def _issues(state: dict, records: list[dict]) -> str:
    L = ["# GitHub Issue 초안 (승인된 '수정' 항목)", ""]
    for rec in records:
        if rec["상태"].startswith("발행") and rec["조치"] in ("수정", "통합", "신규"):
            L += [f"## [{rec['EDU-ID']}] {rec['세션명']} — {rec['조치']}", "", *(f"- {c}" for c in rec["변경 이력"]),
                  f"- 이전 버전: {', '.join(rec['이전 버전']) or '없음'}", ""]
    return "\n".join(L)
