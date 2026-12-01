"""다음 반기 세션 레코드와 교육 자료 초안 자동 생성.

- 세션 레코드: 교육부 작성 규칙(EDU-ID·반기·담당 부서·담당자, 실습 저장소, 이전 버전 연결, 변경 이력)에
  부서 간 연결 속성(관련 행사 EVT-ID, 비용 기록 참조)을 더한다. 금액은 쓰지 않고 ID만 남긴다.
- 교육 자료: '왜 이 세션', 학습 목표, 구성, 실습 안내(OPS-035 체크리스트), 과제, 비용 요소, 변경 이력.
  LLM 모드에서는 강의 본문 초안을 생성하고, 오프라인 모드에서는 근거 문장으로 채운 템플릿을 만든다.
"""
from __future__ import annotations

import json
import re

from .links import events_of, ops_of
from .llm import LLM, CallLimitExceeded
from .snapshot import Snapshot
from .review_examples import guidance, prompt_examples

OPS035_CHECKLIST = [
    "최대 실행 횟수(recursion_limit / max_steps)를 코드 상단 상수로 둔다",
    "외부 API 호출에 timeout을 넣는다",
    "재시도 횟수를 제한한다(max_retries)",
    "실행 기록(Trace)을 남긴다 — 어떤 Tool을 몇 번 불렀는지",
    "사용 키를 표기한다: 정기 교육용 / 행사용 (키 값은 .env에만, 저장소에는 .env.example)",
    "사용량 70% 알림은 자동 증액이 아니라 점검 신호다 — 알림이 오면 반복 호출부터 멈춘다",
]

SYSTEM = ("너는 사내 AI 정기 교육 자료를 개정하는 교육 설계자다. 주어진 근거만 사용하고, 근거에 없는 사실·수치·금액·날짜를 만들지 않는다. "
          "금액은 절대 쓰지 않는다(재무 기록 ID만). 한국어로, 짧고 구체적으로 쓴다.")


def session_record(cfg: dict, snap: Snapshot, item: dict, links: dict, event_costs: dict) -> dict:
    src = snap.session(item["source"]) if item["source"] else None
    evts = sorted(set(item.get("events", [])))
    prior = set(item.get("prior_events", []))
    for m in item.get("merged", []):
        prior |= set(events_of(links, m))
    cost_refs = []
    for sid in ([item["source"]] if item["source"] else []) + sorted(prior):
        ec = event_costs.get(sid)
        if ec:
            cost_refs += ec["budget_ids"] + ec["txn_ids"][:3]
    api_budget = next((b["budget_id"] for b in reversed(snap.finance["budget"])
                       if b["category"] == "API·클라우드비" and b["dept"] == cfg["finance"]["edu_dept"]), None)
    if item.get("llm_heavy") and api_budget:
        cost_refs.append(f"{api_budget}(정기 교육 API, 월별 청구)")
    repo_name = None
    if item.get("repo"):
        repo_name = re.sub(r"edu-\d{4}h[12]", f"edu-{cfg['target_half'][:4]}{cfg['target_half'][-2:].lower()}", item["repo"])
    return {
        "EDU-ID": item["new_id"], "세션명": item["title"], "반기": cfg["target_half"].replace("-H1", " 상반기").replace("-H2", " 하반기"),
        "교육일": item.get("slot"), "난이도": item.get("level"), "상태": "초안", "주제 계열": item["families"],
        "담당 부서": "교육·지식관리부", "담당자": (src or {}).get("owner") or "김헤슬",
        "실습 저장소": repo_name, "이전 버전": [item["source"]] + item.get("merged", []) if item["source"] else [],
        "선수 세션": item.get("pre", []), "관련 행사(EVT-ID)": evts, "이전 버전 관련 행사": sorted(prior), "근거 운영 문서(OPS-ID)": ops_of(links, item["source"]) if item["source"] else [],
        "이전 버전 비용 기록(참조)": sorted(set(cost_refs)), "조치": item["action"], "변경 이력": item.get("changes", []),
    }


DRAFT_WORDS = ("준비 중", "틀만", "작성 예정", "TBD", "추후 작성")
RELATIVE_WORDS = ("어제", "오늘", "내일", "지난주", "이번 주", "다음 주")  # 이전 반기 시점 표현은 새 반기 자료에 새면 틀린 말이 됨
SESSION_MINUTES = 120


def _why_section(text: str, limit: int = 600) -> str:
    """본문 전문(노션 모드)이면 '왜 이 세션' 절만 쓴다. 발췌(스냅샷)면 그대로."""
    m = re.search(r"##\s*왜[^\n]*\n(.*?)(?=\n##|\Z)", text or "", re.S)
    body = m.group(1) if m else (text or "")
    return body[:limit]


def _clean(text: str) -> str:
    """원문 발췌에서 '준비 중'류 초안 문구가 들어간 문장을 뺀다(자료에 새어 나가지 않게)."""
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text or "")
    return " ".join(p for p in parts if p.strip() and not any(w in p for w in DRAFT_WORDS + RELATIVE_WORDS)).strip()


def _evidence(snap: Snapshot, item: dict, repo: dict | None, fb: list[dict]) -> str:
    why = _clean(_why_section(snap.context.get(item["source"] or "", "")))
    return "\n".join([why, (repo or {}).get("readme", "")[:1500], *[f["text"] for f in fb], *item.get("changes", [])])


def _llm_body(llm: LLM, item: dict, record: dict, evidence: str, reject_note: str | None) -> tuple[dict | None, str]:
    """LLM이 JSON으로 자료 본문을 만든다. quote는 근거 원문의 부분문자열이어야 하고, 시간 합계가 맞아야 채택."""
    if not llm.online:
        return None, "오프라인"
    prompt = (f"세션: {record['세션명']} ({record['난이도']}, {', '.join(record['주제 계열'])}), 조치: {item['action']}\n"
              f"근거(이 안의 문장만 인용 가능):\n{evidence}\n"
              + "이 회차의 사용자 보완 지침(실행·생성됐다고 가정하지 말 것):\n" + "\n".join(guidance(record.get("이전 버전", []))) + "\n"
              + (f"담당자 반려 사유(반영할 것): {reject_note}\n" if reject_note else "")
              + f"JSON만 출력: {{\"why\": str, \"why_quote\": 근거 원문 그대로의 짧은 구절, "
                f"\"goals\": [{{\"goal\": 측정 가능한 목표, \"from_change\": 변경 사항 번호(0부터) 또는 null}}] 3개, "
                f"\"parts\": [{{\"name\": str, \"minutes\": int, \"activity\": str}}] 합계 {SESSION_MINUTES}분, "
                f"\"assignment\": str}}")
    try:
        raw = llm.complete(SYSTEM + prompt_examples("materials"), prompt)
    except CallLimitExceeded as e:
        return None, f"LLM 호출 상한 도달({e}) → 템플릿"
    try:
        j = json.loads(re.search(r"\{.*\}", raw or "", re.S).group(0))
    except Exception:
        return None, "JSON 파싱 실패 → 템플릿"
    if not j.get("why_quote") or j["why_quote"] not in evidence:
        return None, "인용 검증 실패(근거에 없는 구절) → 템플릿"
    if sum(int(p.get("minutes", 0)) for p in j.get("parts", [])) != SESSION_MINUTES:
        return None, "시간 배분 합계 불일치 → 템플릿"
    return j, "LLM 생성(인용·시간 검증 통과)"


def _template_body(snap: Snapshot, item: dict, record: dict, repo: dict | None, fb: list[dict]) -> dict:
    src = snap.session(item["source"]) if item["source"] else None
    why = _clean(_why_section(snap.context.get(item["source"] or "", "")))
    new = not item["source"] or item["action"] == "신규"
    if new:
        why = why or "; ".join(item.get("changes", [])) or "신규 제안 회차 — 담당자 작성 필요"
    if why and not new:
        why = f"(이전 버전 본문 발췌 — 날짜·행사는 지난 반기 기준이므로 담당자가 새 반기 일정으로 고침) {why}"
    goals = _goals(item, repo)
    practice = (f"저장소 {record['실습 저장소']} 실습" if record["실습 저장소"] else "실습 저장소 없음 — submissions/{이름}/ 에 작성")
    parts = [{"name": "도입", "minutes": 10, "activity": "왜 이 세션 · 지난 회차 연결"},
             {"name": "Part 1 개념", "minutes": 40, "activity": ("신규 개념 설명(초안 작성 필요)" if new else "이전 버전 개념 설명 + 변경 사항 반영")},
             {"name": "Part 2 실습", "minutes": 60, "activity": practice},
             {"name": "마무리", "minutes": 10, "activity": "과제 안내 · 다음 회차 연결"}]
    if new:
        assignment = "신규 과제 설계 필요(담당자)"
    elif item["action"] == "수정" and item.get("changes"):
        assignment = f"실습 코드에 변경 사항을 적용해 제출 — 통과 기준: 학습 목표 1의 통과 기준 충족 (이전 버전 과제: {'있음' if (src or {}).get('has_assignment') else '없음'})"
    else:
        assignment = "이전 버전 과제 안내문 재사용, EDU-ID·제출 기한 갱신" if (src or {}).get("has_assignment") else "과제 없음(이전 버전 기준)"
    return {"why": why, "goals": goals, "parts": parts, "assignment": assignment}


def teaching_material(cfg: dict, snap: Snapshot, item: dict, record: dict, llm: LLM, reject_note: str | None = None) -> str:
    repo = snap.repos.get(item["repo"]) if item.get("repo") else None
    src_id = item["source"]
    fb = [f for f in snap.feedback if (src_id and (src_id in f.get("sessions", []) or f.get("resolved_by") == src_id))
          or (not src_id and any(f["id"] in c for c in item.get("changes", [])))]
    is_agent = item.get("is_agent", "Agent" in item["families"] or bool(repo and repo["flags"].get("is_agent")))
    is_api = is_agent or bool(repo and repo["flags"].get("calls_llm"))
    evidence = _evidence(snap, item, repo, fb)
    j, mode = _llm_body(llm, item, record, evidence, reject_note)
    if j is None:
        j = _template_body(snap, item, record, repo, fb)
        label = "작업지시서(오프라인 템플릿 — 강의 본문은 담당자가 채움)" if mode == "오프라인" else f"작업지시서({mode})"
    else:
        label = mode
    head = [
        f"# {record['EDU-ID']} {record['세션명']}",
        "",
        f"> 자동 생성 초안 · EduRenew · {label} · 이전 버전 {', '.join(record['이전 버전']) or '없음(신규)'} · 담당 {record['담당자']}",
        "",
        "| 속성 | 값 |", "| --- | --- |",
        f"| 반기 / 교육일 | {record['반기']} / {record['교육일'] or '미배치'} |",
        f"| 난이도 / 주제 계열 | {record['난이도']} / {', '.join(record['주제 계열'])} |",
        f"| 실습 저장소(제안) | {record['실습 저장소'] or '없음'} |",
        f"| 관련 행사(EVT-ID) | {', '.join(record['관련 행사(EVT-ID)']) or '없음'} (2027 상반기 행사 일정은 가정값) |",
        f"| 이전 버전 관련 행사 | {', '.join(record['이전 버전 관련 행사']) or '없음'} |",
        f"| 근거 운영 문서 | {', '.join(record['근거 운영 문서(OPS-ID)']) or '없음'} |",
        f"| 이전 버전 비용 기록(참조) | {', '.join(record['이전 버전 비용 기록(참조)']) or '없음'} (지난 반기 ID — 2027 예산 ID는 편성 후 채움, 금액은 재무 기록에서 확인) |",
        "",
    ]
    changes = item.get("changes", [])
    goal_lines = []
    for i, g in enumerate(j["goals"], 1):
        if isinstance(g, dict):
            ref = g.get("from_change")
            goal_lines.append(f"{i}. {g['goal']}" + (f" ← 변경 사항: {changes[ref]}" if isinstance(ref, int) and 0 <= ref < len(changes) else ""))
        else:
            goal_lines.append(f"{i}. {g}")
        crit = _criterion(g if isinstance(g, str) else g.get("goal", ""))
        if crit:
            goal_lines.append(f"   - 통과 기준: {crit}")
    body = ["## 왜 이 세션을 하나요", "", j["why"], "",
            *(f"- 회고 근거: {f['source']} — '{f['text']}' → {f['status']}" for f in fb), "",
            "## 학습 목표", "", *goal_lines, "",
            f"## 구성 (총 {SESSION_MINUTES}분)", "", "| 순서 | 시간 | 활동 |", "| --- | --- | --- |",
            *(f"| {p['name']} | {p['minutes']}분 | {p['activity']} |" for p in j["parts"]), "",
            "## 과제", "", f"- {j['assignment']}", ""]
    approved_guidance = guidance(record.get("이전 버전", []))
    tail = ["## 사용자 검토로 보완한 실습 안내", "", *(f"- {line}" for line in approved_guidance), ""] if approved_guidance else []
    if is_agent:
        tail += ["## 실습 안전장치 (OPS-035)", "", *(f"- [ ] {c}" for c in OPS035_CHECKLIST), ""]
    elif is_api:
        tail += ["## 실습 안전장치 (OPS-035 중 API 호출 항목)", "", *(f"- [ ] {c}" for c in (OPS035_CHECKLIST[1], OPS035_CHECKLIST[2], OPS035_CHECKLIST[4])), ""]
    if item.get("trend_topics"):
        tail += ["## 최신 동향 반영 (공식 출처 자동 수집)", ""]
        for t in item["trend_topics"]:
            tail.append(f"- **{t['topic']}** — " + ", ".join(t["urls"]))
            tail += [f"  - 근거: \"{q[:160]}\"" for q in t.get("quotes", [])]
        tail.append("")
    tail += ["## 비용이 드는 요소", "",
             ("- LLM API 호출(정기 교육용 키) — 반복 호출 주의, 금액은 재무 기록 참조 ID로 확인" if item.get("llm_heavy") else "- 특별한 유료 호출 없음"),
             "- 교재 인쇄·실습 준비물 — 교육 운영비 예산 기록 참조", ""]
    default_change = "신규 회차" if (not item["source"] or item["action"] == "신규") else "이전 버전 재사용(날짜·EDU-ID 갱신)"
    tail += ["## 변경 이력", "", *(f"- {c}" for c in (changes or [default_change])), ""]
    if reject_note:
        tail += [f"- 담당자 반려 사유 반영: {reject_note}", ""]
    return "\n".join(head + body + tail)


def _goals(item: dict, repo: dict | None) -> list[str]:
    """변경 사항이 있으면 변경 사항에서 목표를 먼저 만든다(측정 가능한 동사로)."""
    g = []
    for ch in item.get("changes", []):
        if "타임아웃" in ch or "timeout" in ch:
            g.append("외부 API 호출에 timeout을 넣고, 응답 지연 시 실행이 멈추는 것을 확인한다 ← " + ch[:40])
        elif "키 표기" in ch:
            g.append("실습 코드에 사용 키(정기 교육용/행사용)를 표기하고 .env.example로만 공유한다 ← " + ch[:40])
        elif ch.startswith("최신 동향 반영"):
            topic = ch.split(":", 1)[1].split("—")[0].strip()
            g.append(f"최신 동향 '{topic}'를 반영한 예제 1개를 실행하고 기존 방식과 차이를 설명한다 ← 공식 출처")
        elif "GraphRAG" in ch:
            g.append("GraphRAG로 관계 질의 1개를 풀고 일반 RAG와 답을 비교한다 ← " + ch[:40])
        elif "직전 회차" in ch or "리허설" in ch:
            g.append("행사 실습 환경·행사용 키를 사전 점검 목록으로 확인한다 ← " + ch[:40])
    fams = set(item["families"])
    if "Agent" in fams:
        g += ["Agent 실행 흐름을 설명하고 종료 조건(최대 실행 횟수)을 넣는다"]
    if "RAG" in fams:
        g += ["고정 질문 5개로 검색 품질을 측정한다"]
    if "MCP" in fams:
        g += ["MCP 서버를 연결하고 권한 범위를 점검한다"]
    if "학습·튜닝" in fams or "서빙·배포" in fams:
        g += ["학습 설정 2가지를 비교하고 결과를 기록한다"]
    if "평가·LLMOps" in fams:
        g += ["평가 스크립트로 변경 전후를 비교한다"]
    if repo:
        g.append(f"{repo['repo']} 실습을 끝까지 실행한다")
    if not g:
        g = ["이번 회차의 핵심 개념을 업무 예시 1개로 설명한다"]
    out = []
    for x in g:
        if x not in out:
            out.append(x)
    return out[:3]


def _criterion(goal: str) -> str:
    """목표 문장에서 확인 가능한 통과 기준 한 줄을 만든다(규칙)."""
    if goal.startswith("최신 동향"):
        return "예제 실행 결과와 '기존 방식 대비 달라진 점' 3줄을 제출했다"
    if "사전 점검" in goal:
        return "행사 전날까지 점검 목록 항목이 모두 체크돼 있다"
    if "timeout" in goal:
        return "timeout 값을 1초로 낮춰 실행했을 때 예외가 나고 Agent가 멈춘다"
    if "사용 키" in goal:
        return "저장소에 .env.example만 있고 README에 사용 키 종류가 적혀 있다"
    if "종료 조건" in goal:
        return "최대 실행 횟수를 넘기면 실행이 멈추고 Trace에 중단 사유가 남는다"
    if "GraphRAG" in goal:
        return "같은 질의에 대한 두 방식의 답과 근거 문서를 표로 비교했다"
    if "검색 품질" in goal:
        return "고정 질문 5개의 정답 문서 포함 여부를 표로 남겼다"
    if "끝까지 실행" in goal:
        return "저장소 README의 실행 명령이 오류 없이 끝난다"
    return ""
