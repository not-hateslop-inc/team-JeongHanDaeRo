"""부서 간 연결 그래프: 교육 세션 → 행사(EVT-ID) → 운영 문서(OPS-ID) → 재무 기록.

교육 세션 DB에는 EVT-ID 속성이 없어서 연결이 본문에만 남아 있다(부서 간 데이터 연결 보고서 주장 5).
1) 본문의 명시 ID(EVT-/OPS-/EDU-)를 추출하고
2) 'M/D' 날짜 언급을 행사 기준일과 대조해 EVT-ID를 찾고
3) 운영 문서가 교육 회차를 지목하는 역방향 연결(OPS-035 → EDU-2026-H2-03 등)을 더한다.
LLM 모드에서는 애매한 날짜 언급(같은 날 행사 여러 건 등)의 판정을 LLM에 맡길 수 있다.
"""
from __future__ import annotations

import re
from datetime import date

from .snapshot import Snapshot

ID_RE = re.compile(r"(EVT|OPS|EDU)-[0-9A-Z\-]+?(?=[^0-9A-Z\-]|$)")
DATE_RE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])")
BROAD_DOC_TYPES = {"커리큘럼 개요", "회고·피드백", "회의록"}  # 근거로만 쓰는 문서(plan §7)
EVENT_WORDS = ("해커톤", "워크숍", "발표회", "세미나", "산학협력", "킥오프")


def _half_year(edu_id: str) -> int:
    return int(edu_id.split("-")[1])


def extract_links(snap: Snapshot) -> dict:
    by_date: dict[date, list[dict]] = {}
    for e in snap.events:
        if e["date"]:
            by_date.setdefault(date.fromisoformat(e["date"]), []).append(e)

    links: dict[str, list[dict]] = {}
    for s in snap.sessions:
        sid = s["edu_id"]
        text = snap.context.get(sid, "")
        found: list[dict] = []
        for m in ID_RE.finditer(text):
            ref = m.group(0)
            if ref != sid:
                found.append({"ref": ref, "how": "본문 ID", "quote": _around(text, m.start())})
        year = _half_year(sid)
        session_date = date.fromisoformat(s["date"]) if s.get("date") else None
        for m in DATE_RE.finditer(text):
            mo, dy = int(m.group(1)), int(m.group(2))
            window = text[max(0, m.start() - 40): m.end() + 40]
            if not any(w in window for w in EVENT_WORDS):
                continue
            for y in (year, year + 1):
                try:
                    d = date(y, mo, dy)
                except ValueError:
                    continue
                for e in by_date.get(d, []):
                    if session_date and abs((d - session_date).days) > 200:
                        continue
                    found.append({"ref": e["evt_id"], "how": f"날짜 대조 {mo}/{dy}", "quote": _around(text, m.start())})
        links[sid] = _dedupe(found)

    # 역방향: 운영 문서가 교육 회차를 지목
    for rule in snap.ops_rules["rules"]:
        for sid in rule.get("education_links", []):
            links.setdefault(sid, []).append({"ref": rule["ops_id"], "how": "운영 문서가 지목", "quote": rule["title"]})
            if rule.get("event"):
                links[sid].append({"ref": rule["event"], "how": f"{rule['ops_id']} 관련 행사", "quote": rule["title"]})
        for key in ("text", "background"):
            for m in re.finditer(r"EDU-\d{4}-H[12]-\d{2}", rule.get(key, "")):
                links.setdefault(m.group(0), []).append({"ref": rule["ops_id"], "how": "운영 문서 본문 언급", "quote": rule["title"]})
    # 교육·지식 문서(과제·부록·사전 준비 등)가 관련 세션 속성으로 붙어 있고, 본문에 행사·운영 문서 ID를 적은 경우
    for d in snap.docs:
        if d.get("문서 유형") in BROAD_DOC_TYPES:
            continue  # 반기 전체를 다루는 문서는 언급한 행사를 모든 회차에 붙여 잡음이 됨
        for m in ID_RE.finditer(d.get("body", "")):
            if m.group(0).startswith(("EVT-", "OPS-")):
                for sid in d.get("sessions", []):
                    links.setdefault(sid, []).append({"ref": m.group(0), "how": "교육 문서 언급",
                                                      "quote": f"{d.get('문서명', '')}: {_around(d['body'], m.start())}"})
    for sid in links:
        links[sid] = _dedupe(links[sid])
    return links


def events_of(links: dict, sid: str) -> list[str]:
    return sorted({l["ref"] for l in links.get(sid, []) if l["ref"].startswith("EVT-")})


def ops_of(links: dict, sid: str) -> list[str]:
    return sorted({l["ref"] for l in links.get(sid, []) if l["ref"].startswith("OPS-")})


def _around(text: str, i: int, w: int = 45) -> str:
    return text[max(0, i - w): i + w].replace("\n", " ").strip()


def _dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        if it["ref"] in seen:
            continue
        seen.add(it["ref"])
        out.append(it)
    return out


# 부서 간 데이터 연결 보고서(2026-11-26)가 직접 확인한 연결 — 추출 정확도 평가용 정답 세트
GOLD_LINKS = {
    "EDU-2026-H2-03": {"OPS-035", "EVT-011"},
    "EDU-2026-H1-12": {"EVT-011"},
    "EDU-2025-H2-07": {"EVT-003"},
    "EDU-2026-H2-04": {"EVT-017"},
    "EDU-2026-H2-07": {"EVT-015"},
    "EDU-2026-H2-01": {"EVT-014"},
    "EDU-2025-H2-15": {"EVT-004"},
    "EDU-2026-H1-17": {"EVT-010"},
    "EDU-2026-H2-15": {"EVT-016"},
    "EDU-2026-H1-04": {"EVT-009"},
}


def link_accuracy(links: dict) -> dict:
    tp = fp = fn = 0
    misses = []
    for sid, gold in GOLD_LINKS.items():
        got = {l["ref"] for l in links.get(sid, []) if l["ref"].startswith(("EVT-", "OPS-"))}
        tp += len(gold & got)
        fn += len(gold - got)
        fp += len(got - gold) if sid in GOLD_LINKS else 0
        if gold - got:
            misses.append({"session": sid, "missing": sorted(gold - got)})
    recall = tp / (tp + fn) if tp + fn else 0.0
    precision = tp / (tp + fp) if tp + fp else 0.0
    return {"recall": round(recall, 3), "precision": round(precision, 3), "tp": tp, "fn": fn, "fp": fp, "misses": misses,
            "note": "정답 세트 10개 세션(보고서 확인분). 정답에 없는 추가 연결은 FP로 세지만 실제로는 맞는 연결일 수 있다."}
