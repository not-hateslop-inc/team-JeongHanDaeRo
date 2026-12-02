"""반기 전체 안내. 날짜·상태·관계는 실행 결과로 만들고 LLM에 계산시키지 않는다."""
from __future__ import annotations

import re


def guide_identity(state: dict) -> tuple[str, str]:
    half = state["curriculum"]["target"]
    label = half.replace("-H1", " 상반기").replace("-H2", " 하반기")
    return f"curriculum:{half}", f"{label} 사내 AI 정기 교육 커리큘럼"


def render_guide(state: dict, session_urls: dict | None = None) -> str:
    _, title = guide_identity(state)
    approved = set(state.get("approval", {}).get("approved", []))
    held = set(state.get("needs_review", []))
    records = state["records"]
    urls = session_urls or {}
    by_source = {sid: r for r in records for sid in r.get("이전 버전", [])}
    lines = [f"# {title}", "", "> 교육 개편 검토본 — 승인한 회차만 발행합니다. 확인 필요 회차는 확정 일정이 아닙니다.", "",
             "## 교육 개요", "", "- 대상: 사내 AI 정기 교육 참여자. 회차별 선수 지식과 준비물은 각 교육 자료에서 확인합니다.",
             f"- 계획: {len(records)}회차 · 승인·발행 대상 {len(approved)}회차 · 확인 필요 {len(held)}회차",
             "- 시간·장소: 담당자가 사내 일정과 운영 준비 상태를 확인한 뒤 안내합니다.",
              "- 다음 반기 운영 행사 일정은 가정값입니다. 실제 행사 확정 시 교육일과 실습 준비를 다시 확인합니다.", "",
             "## 반기 학습 목표", ""]
    for r in records:
        material = state.get("materials", {}).get(r["EDU-ID"], "")
        section = re.search(r"## 학습 목표[^\n]*\n(.*?)(?=\n## |\Z)", material, re.S)
        goals = re.findall(r"^\d+\. (.+)", section[1], re.M) if section else []
        if goals:
            lines.append(f"- {r['세션명']}: {goals[0]}")
    lines += ["", "## 개편 배경과 반영 사항", ""]
    changes = list(dict.fromkeys(c for r in records for c in r.get("변경 이력", [])))
    lines += ["- 기존 교육 자료와 회고를 바탕으로 다음 반기 교육을 검토합니다. 실제 실습 문제·공식 기술 변화의 근거를 회차별 변경 사항에 연결합니다.",
              "", "<details>", "<summary>회차별 변경 근거</summary>", ""]
    lines += [f"- {c}" for c in changes] or ["- 별도 변경 없음"]
    lines += ["", "</details>"]
    lines += ["", "## 전체 일정표", "", "| 회차 | 교육일 | 세션 | 난이도 | 담당자 | 상태 |", "| --- | --- | --- | --- | --- | --- |"]
    for i, r in enumerate(records, 1):
        eid = r["EDU-ID"]
        name = f"[{r['세션명']}]({urls[eid]})" if eid in approved and eid in urls else r["세션명"]
        status = "확인 필요·발행 보류" if eid in held else "승인·발행 대상" if eid in approved else "미승인"
        values = (str(i), r.get("교육일") or "미배치", name, r.get("난이도") or "확인 필요", r["담당자"], status)
        lines.append("| " + " | ".join(v.replace("|", "\\|") for v in values) + " |")
    proposals = state["curriculum"].get("feedback_proposals", [])
    if proposals:
        lines += ["", "## 미배치 심화 제안", "", "정규 수업은 보존했다. 아래 수요는 정규 시간표와 분리한 제안이다."]
        for proposal in proposals:
            item = proposal["item"]
            lines.append(f"- {item['title']}: {proposal['reason']} · 근거: {'; '.join(item['changes'])}")
    lines += ["", "## 학습 순서와 선수 지식", ""]
    for r in records:
        previous = [by_source.get(sid) for sid in r.get("선수 세션", [])]
        names = list(dict.fromkeys(p["세션명"] for p in previous if p and p["EDU-ID"] != r["EDU-ID"]))
        lines.append(f"- {r['세션명']}: " + ("먼저 " + ", ".join(names) + " 내용을 확인합니다." if names else "회차 본문의 사전 준비를 확인합니다."))
    lines += ["", "## 실습 운영과 제출", "", "- 기존 실습 저장소를 참고한다는 표시와 실제 실행 완료 여부를 구분합니다. 새 저장소를 생성했다고 가정하지 않습니다.",
              "- 교육용 키와 행사용 키를 구분하고 실제 키 값은 자료나 저장소에 넣지 않습니다.",
              "- Agent 실습은 OPS-035의 종료 조건·타임아웃·재시도 제한·Trace·키 종류를 점검합니다.",
              "- 과제의 제출물·통과 기준은 각 회차 본문에서 확인합니다. 제출 기한은 임의로 만들지 않습니다.",
              "", "## 확인할 사항", ""]
    for r in records:
        if r["EDU-ID"] in held:
            lines.append(f"- [ ] {r['EDU-ID']} {r['세션명']}: 판정·준비 상태 또는 검증 오류를 확인한 뒤 승인합니다.")
    lines += [f"- [ ] {r['세션명']}: {r['조치']} 안건의 범위와 운영 준비를 확인합니다." for r in records if r["조치"] in ("신규", "통합")]
    lines += ["", "## 참고 자료", "", "- 각 세션의 ‘관련 문서’에서 이전 교육 자료·과제·사전 준비 문서와 이 안내 문서를 확인할 수 있습니다.",
              "- 이전 반기 자료의 날짜·환경·저장소 상태는 현재 정보와 구분합니다.", ""]
    from .presentation import decorate_headings
    return decorate_headings("\n".join(lines), state.get("cfg", {}))
