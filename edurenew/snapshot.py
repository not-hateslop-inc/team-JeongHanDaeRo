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


def load_snapshot(cfg: dict, inject: dict | None = None, source: str = "snapshot", trends: str | None = None,
                  notion_client=None) -> Snapshot:
    """inject: 검증용 결함 주입 (예: {"drop_evidence": ["TXN-2026-H2-005"]}). 화면·리포트에 '검증용'으로 표시된다.
    source: "snapshot"(data/snapshot 고정본) | "notion"(복제한 노션 사본에서 세션·본문을 바로 읽음)
    trends: tools/trend_collector.py 가 만든 동향 파일 경로 — signals에 병합해 2차 점수에 반영"""
    sessions = _json("sessions.json")["sessions"]
    context = _json("session_context.json")["excerpts"]
    pre_notes = []
    if source == "notion":
        from .notion_source import load_from_notion
        sessions, context, pre_notes = load_from_notion(cfg, notion_client)
    repos = {r["repo"]: r for r in _json("repos.json")["repos"]}
    ev = _json("events.json")
    fin = {
        "budget": _csv("budget.csv"),
        "transactions": _csv("transactions.csv"),
        "claims_payments": _csv("claims_payments.csv"),
        "access_policy": _csv("access_policy.csv"),
        "injected": [],
    }
    notes = list(pre_notes)
    if inject and inject.get("drop_evidence"):
        for t in fin["transactions"]:
            if t["txn_id"] in inject["drop_evidence"]:
                t["evidence_ref"] = ""
                fin["injected"].append(t["txn_id"])
        notes.append(f"검증용 결함 주입: 증빙 제거 {fin['injected']} (제공 원본의 결함 아님)")
    snap = Snapshot(
        sessions=sessions,
        repos=repos,
        context=context,
        events=ev["events"],
        next_events=ev["next_half_events_assumed"]["events"],
        ops_rules=_json("ops_rules.json"),
        feedback=_json("feedback.json")["items"],
        signals=merge_trends(_json("signals.json"), trends, notes),
        finance=fin,
        reference_date=date.fromisoformat(cfg["reference_date"]),
        notes=notes,
    )
    extra = None
    if source != "snapshot" or trends:
        extra = json.dumps({"source": source, "sessions": sessions, "context": context, "signals": snap.signals},
                           sort_keys=True, ensure_ascii=False, default=str)
    snap.digest = snapshot_digest(cfg, inject, extra)
    return snap


def merge_trends(signals: dict, trends_path: str | None, notes: list[str]) -> dict:
    """동향 수집 결과를 signals에 합친다. 같은 entity는 수집본이 근거(URL·인용)를 덧붙인다."""
    if not trends_path:
        return signals
    t = json.loads(Path(trends_path).read_text(encoding="utf-8"))
    out = json.loads(json.dumps(signals))
    names = {e["entity"]: e for e in out["entities"]}
    added = 0
    by_match = {m.lower(): x for x in out["entities"] for m in x.get("match", [])}
    for e in t.get("entities", []):
        same = names.get(e["entity"]) or next((by_match[m.lower()] for m in e.get("match", []) if m.lower() in by_match), None)
        if same:  # 이미 아는 기술 신호면 근거(URL·인용)만 덧붙인다 — 같은 사실 이중 감점 방지
            same.setdefault("live_evidence", []).extend(e.get("live_evidence", []))
        else:
            out["entities"].append(e)
            added += 1
    topics = {x["topic"]: x for x in out.get("emerging_topics", [])}
    for x in t.get("emerging_topics", []):
        if x["topic"] in topics:
            topics[x["topic"]]["signals"] = topics[x["topic"]].get("signals", []) + x.get("signals", [])
            topics[x["topic"]].setdefault("urls", []).extend(x.get("urls", []))
            topics[x["topic"]].setdefault("keywords", x.get("keywords", []))
        else:
            topics[x["topic"]] = x
    out["emerging_topics"] = list(topics.values())
    out["live"] = {"collected_at": t.get("collected_at"), "sources": t.get("sources", []), "path": str(trends_path)}
    notes.append(f"AI 동향 수집본 병합: 기술 신호 +{added}건, 신규 주제 {len(t.get('emerging_topics', []))}건 ({t.get('collected_at')})")
    return out


def snapshot_digest(cfg: dict, inject: dict | None = None, extra: str | None = None) -> str:
    h = hashlib.sha256()
    for p in sorted(SNAP.rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(p.read_bytes())
    h.update(json.dumps({k: v for k, v in cfg.items() if k not in ("notion", "trends")}, sort_keys=True, ensure_ascii=False).encode())
    if extra:
        h.update(extra.encode())
    h.update(json.dumps(inject or {}, sort_keys=True).encode())
    return h.hexdigest()[:12]
