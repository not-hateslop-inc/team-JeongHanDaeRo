"""다음 반기(2027 상반기) 커리큘럼 초안: 직전 반기 최신 버전을 바탕으로 판정 결과를 적용하고,
회사 캘린더(목요일 슬롯·법정공휴일)와 운영 행사 일정에 맞춰 배치한다.

- 행사 직전 회차는 그 행사의 리허설(발표회 → 발표 리허설, 워크숍·해커톤 → Agent 실습 + 행사용 키 점검)
- 슬롯이 모자라면 통합 후보를 제안한다(초안·저장소 없는 회차를 선수 회차에 합침)
- 등급(A/B/C)은 다음 반기 운영 세션 기준 가중 영향 지수, 예산·슬롯 초과는 실행 경보로 따로 둔다
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .finance import half_code
from .links import events_of
from .snapshot import Snapshot

# 문서가 스스로 초안이라고 밝힌 문장만 본다. 전문에는 예시 표의 "보고서 초안" 같은 말도 있어 단어만 찾으면 오판한다.
DRAFT_RE = re.compile(r"초안입니다|초안\([^)]*\)입니다|준비 중인 문서|틀만 (?:있|잡|만들)")

LLM_HEAVY_FAMILIES = {"Agent", "RAG", "오케스트레이션", "평가·LLMOps", "MCP", "프롬프트·컨텍스트"}


def _backfill_repo(snap: Snapshot, sid: str) -> str | None:
    for r in snap.repos.values():
        if sid in r["edu_ids"]:
            return r["repo"]
    return None


def thursday_slots(cfg: dict, target_half: str) -> tuple[list[date], list[date]]:
    year, h = target_half.split("-")
    months = cfg["calendar"]["months"][h]
    hol = {date.fromisoformat(d) for d in cfg["calendar"]["holidays_2027"]}
    d = date(int(year), months[0], 1)
    end = date(int(year), months[-1] + 1, 1) if months[-1] < 12 else date(int(year) + 1, 1, 1)
    slots, skipped = [], []
    while d < end:
        if d.weekday() == cfg["calendar"]["weekday"]:
            (skipped if d in hol else slots).append(d)
        d += timedelta(days=1)
    return slots, skipped


def build_curriculum(cfg: dict, snap: Snapshot, scores: list[dict], links: dict) -> dict:
    target = cfg["target_half"]
    by_id = {r["edu_id"]: r for r in scores}
    # 직전 같은 반기 유형이 아니라 가장 최근 반기(2026 하반기)를 기준으로 삼는다: 하반기에 상반기 회고가 이미 반영돼 있음
    latest_half = max(half_code(s["half"]) for s in snap.sessions)
    base = sorted((s for s in snap.sessions if half_code(s["half"]) == latest_half), key=lambda s: s["edu_id"])
    dropped = [s for s in base if s["title"] in cfg["calendar"]["drop_for_h1"] and target.endswith("H1")]
    base = [s for s in base if s not in dropped]

    plan = []
    for s in base:
        r = by_id[s["edu_id"]]
        changes = list(r["action_reasons"]) if r["action"] in ("수정", "확인 필요") else []
        soft = []
        if r["gates"]["ops035"]:
            soft += [f"실습 자료 보완: {m} (OPS-035)" for m in r["gates"]["ops035"]["missing_soft"]]
        for m in r["maintenance"]:
            if "역채움" in m:
                soft.append(m)
        title = s["title"]
        if target.endswith("H1"):
            title = title.replace("하반기", "상반기")
        plan.append({
            "source": s["edu_id"], "title": title, "families": s["families"], "level": s["level"],
            "repo": s.get("repo") or _backfill_repo(snap, s["edu_id"]),
            "action": r["action"] if r["action"] != "유지" else ("보완" if soft else "유지"),
            "changes": changes + soft, "prior_events": events_of(links, s["edu_id"]),
            "events": [], "pre": s.get("pre", []),
            "llm_heavy": bool(set(s["families"]) & LLM_HEAVY_FAMILIES),
            "draft_flag": bool(DRAFT_RE.search(snap.context.get(s["edu_id"], ""))),
            "ops035_hard_missing": (r["gates"]["ops035"] or {}).get("missing", []),
            "is_agent": "Agent" in s["families"] or bool((r.get("repo_flags") or {}).get("is_agent")),
            "is_api_practice": bool((r.get("repo_flags") or {}).get("calls_llm")) or bool(set(s["families"]) & LLM_HEAVY_FAMILIES),
        })

    # 추가 제안: 회고 수요가 크고 '확인 필요'인 의견(예: GraphRAG 심화 8건)
    additions = []
    for f in snap.feedback:
        if f["status"] == "확인 필요" and (f.get("count") or 0) >= 5:
            m = re.search(r"[A-Za-z][A-Za-z0-9\-]+", f["text"])
            topic = m.group(0) if m else f["text"][:12]
            additions.append({"source": None, "title": f"{topic} 심화 실습 (신규 제안)", "families": ["RAG"],
                              "level": "심화", "repo": None, "action": "신규", "changes": [f"{f['id']} {f['source']} {f['count']}건: '{f['text']}'"],
                              "events": [], "pre": f.get("sessions", []), "llm_heavy": True, "draft_flag": True, "optional": True})

    slots, skipped = thursday_slots(cfg, target)
    merges = []
    need = len(plan) + len(additions) - len(slots)
    if need > 0:
        for p in plan:
            if need <= 0:
                break
            if p["draft_flag"] and not p["repo"] and p["pre"]:
                host = next((q for q in plan if q["source"] in p["pre"]), None)
                if host:
                    host["title"] = f"{host['title']} + {p['title']}"
                    host["action"] = "통합"
                    host["changes"].append(f"{p['source']}({p['title']})을 통합 — 초안·별도 저장소 없음, 선수 관계 {host['source']}→{p['source']}")
                    host["merged"] = host.get("merged", []) + [p["source"]]
                    p["action"] = "통합됨"
                    merges.append({"into": host["source"], "merged": p["source"]})
                    need -= 1
    active = [p for p in plan if p["action"] != "통합됨"]
    if need > 0:
        for a in additions:
            a["action"] = "보류(슬롯 부족)"
    sessions = active + [a for a in additions if a["action"] == "신규"]

    # 배치
    for i, p in enumerate(sessions):
        p["slot"] = slots[i].isoformat() if i < len(slots) else None
    alignment = _align_events(cfg, snap, sessions, slots)
    for i, p in enumerate(sessions, start=1):
        p["new_id"] = f"EDU-{target.split('-')[0]}-{target.split('-')[1]}-{i:02d}"
    return {"target": target, "basis_half": latest_half, "slots": [d.isoformat() for d in slots],
            "skipped_holidays": [d.isoformat() for d in skipped], "sessions": sessions,
            "dropped": [{"source": s["edu_id"], "title": s["title"], "reason": "상반기 회고는 7월 문서로 작성(2026 상반기 회고 7/3 작성)"} for s in dropped],
            "merges": merges, "additions": additions, "alignment": alignment,
            "overflow": max(0, len(sessions) - len(slots))}


def _align_events(cfg: dict, snap: Snapshot, sessions: list[dict], slots: list[date]) -> list[dict]:
    notes = []
    fixed = set()  # 앞선 행사의 직전 회차를 다른 행사 정렬 때문에 다시 빼지 않는다.
    for ev in snap.next_events:
        ev_date = date.fromisoformat(ev["date"])
        before = [i for i, s in enumerate(sessions) if s.get("slot") and date.fromisoformat(s["slot"]) < ev_date]
        if not before:
            continue
        idx = before[-1]
        cur = sessions[idx]
        want = None
        if ev["kind"] in cfg["calendar"]["rehearsal_before"]:
            want = lambda s: "리허설" in s["title"]
        elif ev["kind"] in cfg["calendar"]["agent_before"]:
            want = lambda s: "Agent" in s["families"]
        if want is None:
            notes.append({"event": ev["evt_id"], "date": ev["date"], "session": cur["title"], "status": "확인", "note": "직전 회차 조건 없음"})
            continue
        swapped = None
        if not want(cur):
            candidates = sorted((k for k, p in enumerate(sessions) if k != idx and k not in fixed and want(p)),
                                key=lambda k: (abs(k - idx), k))
            for j in (candidates if idx not in fixed else []):
                proposal = list(sessions)
                proposal[idx], proposal[j] = proposal[j], proposal[idx]
                if _prerequisites_in_order(proposal):
                    swapped = j
                    break
            if swapped is None:
                notes.append({"event": ev["evt_id"], "date": ev["date"], "session": cur["title"], "status": "경고",
                              "note": "선수 순서와 앞선 행사 배치를 지키며 옮길 수 있는 회차 없음"})
                continue
            j = swapped
            sessions[idx], sessions[j] = sessions[j], sessions[idx]
            sessions[idx]["slot"], sessions[j]["slot"] = sessions[j]["slot"], sessions[idx]["slot"]
            cur = sessions[idx]
            cur.setdefault("changes", []).append(f"{ev['evt_id']} {ev['date']} 직전으로 순서 조정(행사 리허설)")
        fixed.add(idx)
        cur.setdefault("changes", []).append(f"{ev['evt_id']} {ev['date']} 직전 회차 — 행사 실습 환경·행사용 키 사전 점검 포함")
        cur.setdefault("events", []).append(ev["evt_id"])
        note = {"event": ev["evt_id"], "date": ev["date"], "session": cur["title"],
                "status": "조정" if swapped is not None else "통과"}
        if swapped is not None:
            note["note"] = f"'{sessions[swapped]['title']}'과 순서 교환(선수 순서 유지)"
        # 원래 직전 회차였는지와 무관하게 같은 안전장치 검사를 적용한다.
        if cur.get("ops035_hard_missing"):
            note["status"] = "위험"
            note["note"] = (f"행사 직전 회차인데 OPS-035 필수 항목 없음({', '.join(cur['ops035_hard_missing'])})"
                            " — 5/23 한도 소진 재발 지점, 수정 승인 전 행사 진행 금지")
        notes.append(note)
    return notes


def _prerequisites_in_order(sessions: list[dict]) -> bool:
    pos = {sid: i for i, p in enumerate(sessions) for sid in [p.get("source")] + p.get("merged", []) if sid}
    return all(pos.get(pre, -1) <= i for i, p in enumerate(sessions) for pre in p.get("pre", []))


def grade(cfg: dict, curriculum: dict) -> dict:
    g = cfg["grade"]
    # 등급 = 기존 회차의 '개편 필요' 강도. 신규·통합은 제안(노헤슬 안건), 확인 필요는 판정 보류 → 지수에서 빼고 따로 센다.
    weights = {"수정": 1, "보완": 0.25}
    total = 0.0
    items = []
    for p in curriculum["sessions"]:
        w = weights.get(p["action"], 0)
        if w:
            cascade = len([q for q in curriculum["sessions"] if p["source"] and p["source"] in q.get("pre", [])])
            v = w * (1 + g["cascade_weight"] * cascade)
            total += v
            items.append({"session": p["title"], "action": p["action"], "value": v})
    n = len(curriculum["sessions"]) or 1
    idx = round(total / n, 3)
    letter = "A" if idx < g["thresholds"]["A"] else ("B" if idx < g["thresholds"]["B"] else "C")
    meaning = {"A": "괜찮음 — 일괄 승인 가능", "B": "부분 개편 — 항목별 확인", "C": "구조 개편 — 재무·운영과 협의할 안건(노헤슬 결정)"}[letter]
    agenda = [{"session": p["title"], "action": p["action"]} for p in curriculum["sessions"] if p["action"] in ("신규", "통합")]
    held = [{"session": p["title"], "action": p["action"]} for p in curriculum["sessions"] if p["action"] == "확인 필요"]
    return {"grade": letter, "index": idx, "meaning": meaning, "items": items, "agenda": agenda, "held": held,
            "thresholds": g["thresholds"], "note": "임계값은 근거 없는 초기값이며 config.yaml에서 보정한다"}


def execution_alerts(curriculum: dict, budget: dict) -> list[dict]:
    alerts = []
    if curriculum["overflow"] > 0:
        alerts.append({"level": "빨강", "kind": "슬롯 초과", "detail": f"{curriculum['overflow']}회 초과"})
    if any(a["action"] == "보류(슬롯 부족)" for a in curriculum["additions"]):
        alerts.append({"level": "노랑", "kind": "슬롯 부족", "detail": "추가 제안 회차를 넣을 슬롯이 없음 — 통합 후보 검토"})
    if budget["fit"] is None:
        alerts.append({"level": "노랑", "kind": "예산 판정 보류", "detail": budget["fit_label"]})
    elif budget["fit"] is False:
        alerts.append({"level": "빨강", "kind": "예산 초과", "detail": f"{budget['gap']:,}원 초과 — 노헤슬 승인 안건"})
    for c in budget.get("corrections", []):
        alerts.append({"level": "노랑", "kind": "분류 정정 권고", "detail": f"{c['id']}: {c['issue']}"})
    for a in curriculum["alignment"]:
        if a["status"] == "위험":
            alerts.append({"level": "빨강", "kind": "행사×OPS-035", "detail": f"{a['event']}({a['date']}) 직전 '{a['session']}': {a['note']}"})
        if a["status"] == "경고":
            alerts.append({"level": "노랑", "kind": "행사 정렬", "detail": f"{a['event']} 직전 회차 조건 불충족"})
    return alerts or [{"level": "초록", "kind": "제약 안", "detail": "예산·슬롯·행사 정렬 통과"}]
