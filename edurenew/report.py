"""담당자용 리포트(markdown). 학습자 안내에는 회계 정보를 넣지 않는다."""
from __future__ import annotations

import re


def _won(v):
    return f"{v:,}원" if isinstance(v, (int, float)) else "-"


def render_report(state: dict) -> str:
    s = state
    g, cur, bud = s["grade"], s["curriculum"], s["budget"]
    L = [f"# EduRenew 실행 리포트 — {cur['target']} 개편 점검", "",
         f"- 스냅샷 기준일 {s['cfg']['reference_date']} · 스냅샷 해시 `{s['digest']}` · 실행 사용자 {s['user']} · LLM 모드 `{s['llm_mode']}`",
         *(f"- ⚠ {n}" for n in s["notes"]), "",
         "## 한눈에 보기", "",
         f"- **상황 등급 {g['grade']}** (개편 필요 지수 {g['index']}: 기존 회차 수정·보완만 계산) — {g['meaning']}",
         f"- 노헤슬 결정 안건(등급 밖): " + (", ".join(f"{a['action']} '{a['session']}'" for a in g.get("agenda", [])) or "없음"),
         f"- 판정 보류(등급 밖, 실시·피드백 후 재판정): {len(g.get('held', []))}건",
         "- 실행 경보: " + " / ".join(f"[{a['level']}] {a['kind']}: {a['detail']}" for a in s["alerts"]),
         f"- 판정: " + ", ".join(f"{k} {v}건" for k, v in s["action_counts"].items()),
         f"- 부서 간 연결 추출: 정답 세트 재현율 {s['link_acc']['recall']:.0%} (TP {s['link_acc']['tp']}, 누락 {s['link_acc']['fn']})", ""]
    L += ["## 1. 세션 판정 (49건)", "", "| EDU-ID | 세션명 | 건강도 | 동향 | 정렬값 | 커버리지 | 게이트 | 조치 | 사유 |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(s["scores"], key=lambda r: (r["action"] != "수정", r["edu_id"])):
        gates = []
        if r["gates"]["migration"]:
            gates.append("마이그레이션")
        if r["gates"]["ops035"]:
            gates.append("OPS-035 " + ("✗" if r["gates"]["ops035"]["hard_fail"] else "✓"))
        held = r["action"] == "확인 필요"
        hv = "측정 부족" if r["health"] is None and r.get("health_raw") is not None else (r["health"] if r["health"] is not None and not held else "-")
        act = "유지(참고·미편성)" if r.get("reference_only") else r["action"]
        L.append(f"| {r['edu_id']} | {r['title']} | {hv} | {r['align'] if r['align'] is not None else '-'} | "
                 f"{r['sort'] if r['sort'] is not None else '-'} | {r['coverage']:.0%} | {' '.join(gates) or '-'} | **{act}** | {'; '.join(r['action_reasons'])[:140]} |")
    L += ["", "### 판정 근거 (수정·확인 필요)", ""]
    for r in s["scores"]:
        if r["action"] in ("수정", "확인 필요"):
            L.append(f"- **{r['edu_id']} {r['title']}**")
            for k, v in r["why"].items():
                if v:
                    L.append(f"  - {k}: {v if isinstance(v, str) else '; '.join(v)}")
            if r["align_why"]:
                L.append(f"  - 동향: {'; '.join(r['align_why'])}")
    L += ["", "### 메타데이터 정비 목록 (점수 밖)", ""]
    for r in s["scores"]:
        for m in r["maintenance"]:
            L.append(f"- {r['edu_id']}: {m}")
    L += ["", "### 민감도 (가중치·반감기 ±50%, 수정 기준 45/75에서 판정이 바뀌는 세션)", ""]
    for k, v in s["sensitivity"].items():
        L.append(f"- {k}: {', '.join(v) or '변화 없음'}")
    if not any(s["sensitivity"].values()):
        L.append("- 해석: 현재 스냅샷에서 '수정'은 점수 임계값이 아니라 게이트(OPS-035·마이그레이션)와 다음 버전 관계로 정해진다. 점수는 우선순위 정렬·설명용이며, 가중치를 바꿔도 결론이 바뀌지 않는다.")
    L += ["", f"## 2. {cur['target']} 커리큘럼 초안", "",
          f"- 기준: {cur['basis_half']} 최신 버전 · 목요일 슬롯 {len(cur['slots'])}개 (공휴일 제외 {', '.join(cur['skipped_holidays']) or '없음'})",
          *(f"- 제외: {d['source']} {d['title']} — {d['reason']}" for d in cur["dropped"]),
          *(f"- 통합: {m['merged']} → {m['into']}" for m in cur["merges"]),
          *(f"- 추가 제안: {a['title']} — {a['action']}" for a in cur["additions"]), "",
          "| 새 EDU-ID | 교육일 | 세션 | 이전 버전 | 조치 | 관련 행사 |", "| --- | --- | --- | --- | --- | --- |"]
    for p in cur["sessions"]:
        L.append(f"| {p['new_id']} | {p.get('slot') or '-'} | {p['title']} | {p['source'] or '신규'} | {p['action']} | {', '.join(p.get('events', [])) or '-'} |")
    L += ["", "### 행사 정렬 검사 (2027 상반기 행사 일정은 가정값 — 운영·기획부 확인 필요)", ""]
    for a in cur["alignment"]:
        L.append(f"- {a['event']} ({a['date']}): 직전 회차 '{a['session']}' → {a['status']} {a.get('note', '')}")
    ts = s.get("trend_summary") or {}
    L += ["", "### AI 동향 반영 (공식 출처 + 뉴스레터 자동 수집)", ""]
    if not ts.get("live"):
        L.append("- 이번 실행은 동향 수집본 없이 실행(스냅샷 신호만). 수집: `python tools/trend_collector.py` → `run --trends data/live/trends.json`")
    else:
        lv = ts["live"]
        urls = lv.get("sources", [])
        n_src = len({re.sub(r"^(https://[^/]+/[^/]+/[^/?#]+).*", r"\1", u) for u in urls})  # 저장소·패키지·문서 단위(릴리스 URL은 저장소로 묶음)
        L.append(f"- 수집일 {lv.get('collected_at')} · 출처 {n_src}곳(URL {len(urls)}개) · 새 기술 신호 {len(ts.get('entities', []))}건")
        if ts.get("entities"):
            L.append("- 새 기술 신호(2차 점수 근거): " + ", ".join(e.replace("live:", "") for e in ts["entities"][:12]))
        L += ["", "| 신규 주제·기술 신호 | 반영한 2027 회차 |", "| --- | --- |"]
        for a in ts.get("applied", []):
            how = f"이전 버전 {a['conditional']} 저장소 재사용 시 교체 참고 — 판정 유지" if a.get("conditional") else "최신 동향 반영 절 추가"
            L.append(f"| {a['topic']} | {a['new_id']} {a['session']} ({how}) |")
        for p in ts.get("proposals", []):
            mat = f" · 교육자료 초안 `materials/proposals/{p['item']['new_id']}.md`" if p.get("item") else ""
            L.append(f"| {p['topic']} | 없음 → **신규 제안 후보**(노헤슬 안건){mat}: {', '.join(p['urls'][:2])} |")
    docs = s.get("doc_scores") or []
    if docs:
        from collections import Counter
        L += ["", "### 교육·지식 문서 판정 (과제·부록·사전 준비 — 관련 세션 판정 + 대체 기술 언급)", "",
              "- " + " · ".join(f"{k} {v}" for k, v in Counter(d["action"] for d in docs).most_common()) + f" (전체 {len(docs)}건)", ""]
        act = [d for d in docs if d["action"] in ("수정", "확인 필요")]
        if act:
            L += ["| 문서 | 유형 | 관련 세션 | 판정 | 이유 |", "| --- | --- | --- | --- | --- |"]
            L += [f"| {d['title']} | {d['type']} | {', '.join(d['sessions'])} | **{d['action']}** | {'; '.join(d['reasons'])} |" for d in act]
    L += ["", "## 3. 재무 연결 — 개편 필요 예산 산출서 (이헤슬 전달용)", ""]
    if bud.get("lines"):
        L += [f"- 기준 실적: {bud['basis_half']}(가장 최근에 끝난 반기) {_won(bud['basis_amount'])} ÷ {bud['basis_sessions']}회 = 회차당 {_won(bud['per_session'])}", "",
              "| 항목 | 계산 | 금액 |", "| --- | --- | --- |",
              *(f"| {x['item']} | {x['calc']} | {_won(x['amount'])} |" for x in bud["lines"]),
              f"| **합계(개편안)** | | **{_won(bud['proposed'])}** |",
              f"| 예산({bud['budget_source']}) | | {_won(bud['budget'])} |",
              f"| **판정** | | **{bud['fit_label']}** |", ""]
        c = bud.get("compare")
        if c:
            L.append(f"- 비교 기준 {c['half']}: 실적 {_won(c['actual'])} + 검토 중 {_won(c['pending'])} ÷ {c['sessions']}회 = 회차당 {_won(c['per_session'])} → 개편안 {_won(c['proposed'])} ({c['note']}). "
                     "기준 반기 선택이 결론을 바꿀 수 있으므로 둘 다 이헤슬에게 전달")
        if bud.get("history"):
            L += ["", "| 반기(예산 탭) | 상태 | 편성 | 집행 | 집행률 | 회차 | 회차당 집행 |", "| --- | --- | --- | --- | --- | --- | --- |",
                  *(f"| {h['half']} ({h['budget_id']}) | {h['state']} | {_won(h['planned'])} | {_won(h['spent'])} | "
                    f"{'' if h['rate'] is None else format(h['rate'], '.0%')} | {h['sessions']} | {_won(h['per_session'])} |" for h in bud["history"])]
        L += ["", "| 기준 반기 산식 행 | 월 | 금액 | 상태 |", "| --- | --- | --- | --- |",
              *(f"| {r['id']} | {r['date']} | {_won(r['amount'])} | {r['state']} |" for r in bud.get("basis_rows", [])), ""]
    L += [*(f"- 가정: {a}" for a in bud["assumptions"]), f"- 승인 규칙: {bud['approval_rule']}", "",
          "### 정기 교육 API 비용: 분류 기준 vs 예산 연결 기준", "", "| 반기 | 분류='API·클라우드비' 합계 | 예산 연결 기준 합계 |", "| --- | --- | --- |"]
    api = bud["api"]
    for h in sorted(set(api["by_half_category"]) | set(api["by_half_budget"])):
        L.append(f"| {h} | {_won(api['by_half_category'].get(h, 0))} | {_won(api['by_half_budget'].get(h, 0))} |")
    ec = s.get("event_costs", {})
    if ec:
        L += ["", f"### 행사·일정 ID별 비용 (열람 범위: {s['visible_scope']})", "", "| 일정 ID | 열람 가능 합계 | 권한 밖 행 | 거래 ID |", "| --- | --- | --- | --- |"]
        for k in sorted(ec):
            v = ec[k]
            L.append(f"| {k} | {_won(v['visible_total']) if v['txn_ids'] else '-'} | {v['hidden_rows']} | {', '.join(v['txn_ids'][:4]) or '-'} |")
    L += ["", "### 판정 보류 사유 / 정정 권고", ""]
    for u in bud["unresolved"]:
        L.append(f"- 보류: {u['id']}: {u.get('issue')} ({u.get('desc')}, {_won(u.get('amount'))})")
    for u in bud.get("corrections", []):
        L.append(f"- 정정 권고(금액 확정, 산식 포함): {u['id']}: {u.get('issue')}")
    if not bud["unresolved"] and not bud.get("corrections"):
        L.append("- 없음")
    L += ["", f"### 회계 데이터 결함 (열람 범위: {s['visible_scope']})", ""]
    for i in s["fin_issues"]:
        L.append(f"- [{i['kind']}] {i['id']} — {i['detail']}")
    L += ["", "## 4. 생성물", "", f"- 세션 레코드: `sessions_{cur['target']}.json` · 교육 자료: `materials/*.md` · 변경 이력: `changelog.md`",
          f"- 검증 실패 → 확인 필요: {', '.join(s['needs_review']) or '없음'}",
          f"- 담당자 승인: {s.get('approval', {}).get('summary', '대기')}",
          f"- 실행 기록: `trace.jsonl` (노드별 실행·재생성·LLM 호출 수·검증 실패) · 실행 입력: `run.json`", ""]
    return "\n".join(L)
