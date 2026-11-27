"""스냅샷 적재. 원본(Notion·GitHub·회계 시트·운영 문서)은 읽기 전용이며, 시연은 data/snapshot 에 고정된 사본으로 재현한다."""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "data" / "snapshot"


def load_config(path: Path | None = None) -> dict:
    with open(path or ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _json(name: str) -> dict:
    return json.loads((SNAP / name).read_text(encoding="utf-8"))


def _csv(name: str) -> list[dict]:
    with open(SNAP / "finance" / name, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("amount", "planned", "spent", "approved_unpaid", "remaining_before_pay",
                  "remaining_after_pay", "requested", "approved"):
            if k in r:
                r[k] = int(r[k]) if r[k] not in ("", None) else None
    return rows


@dataclass
class Snapshot:
    sessions: list[dict]
    repos: dict[str, dict]
    context: dict[str, str]
    events: list[dict]
    next_events: list[dict]
    ops_rules: dict
    feedback: list[dict]
    signals: dict
    finance: dict
    reference_date: date
    digest: str = ""
    notes: list[str] = field(default_factory=list)

    def session(self, edu_id: str) -> dict | None:
        return next((s for s in self.sessions if s["edu_id"] == edu_id), None)


def load_snapshot(cfg: dict, inject: dict | None = None) -> Snapshot:
    """inject: 검증용 결함 주입 (예: {"drop_evidence": ["TXN-2026-H2-005"]}). 화면·리포트에 '검증용'으로 표시된다."""
    sessions = _json("sessions.json")["sessions"]
    repos = {r["repo"]: r for r in _json("repos.json")["repos"]}
    ev = _json("events.json")
    fin = {
        "budget": _csv("budget.csv"),
        "transactions": _csv("transactions.csv"),
        "claims_payments": _csv("claims_payments.csv"),
        "access_policy": _csv("access_policy.csv"),
        "injected": [],
    }
    notes = []
    if inject and inject.get("drop_evidence"):
        for t in fin["transactions"]:
            if t["txn_id"] in inject["drop_evidence"]:
                t["evidence_ref"] = ""
                fin["injected"].append(t["txn_id"])
        notes.append(f"검증용 결함 주입: 증빙 제거 {fin['injected']} (제공 원본의 결함 아님)")
    snap = Snapshot(
        sessions=sessions,
        repos=repos,
        context=_json("session_context.json")["excerpts"],
        events=ev["events"],
        next_events=ev["next_half_events_assumed"]["events"],
        ops_rules=_json("ops_rules.json"),
        feedback=_json("feedback.json")["items"],
        signals=_json("signals.json"),
        finance=fin,
        reference_date=date.fromisoformat(cfg["reference_date"]),
        notes=notes,
    )
    snap.digest = snapshot_digest(cfg, inject)
    return snap


def snapshot_digest(cfg: dict, inject: dict | None = None) -> str:
    h = hashlib.sha256()
    for p in sorted(SNAP.rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(p.read_bytes())
    h.update(json.dumps(cfg, sort_keys=True, ensure_ascii=False).encode())
    h.update(json.dumps(inject or {}, sort_keys=True).encode())
    return h.hexdigest()[:12]
