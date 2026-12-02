"""담당자 화면: streamlit run app.py

1) 점검 실행 → 49건 2축(건강도 × 동향)·등급·실행 경보
2) 셀 근거 드릴다운 → 판정 뒤집기(사유 기록)
3) 2027 상반기 커리큘럼 초안·교육 자료 미리보기 → 반려(사유) 또는 1회 승인 → 발행
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
from langgraph.types import Command

from edurenew.graph import build_graph
from edurenew.snapshot import load_config
from edurenew.ui_publish import notion_destination, save_approved

st.set_page_config(page_title="EduRenew", layout="wide")
st.markdown(f"<style>{Path(__file__).with_name('ui.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
cfg = load_config()


def save_from_ui(state: dict, to_notion: bool) -> None:
    try:
        with st.spinner("노션 사본에 발행 중입니다…" if to_notion else "로컬 결과를 저장 중입니다…"):
            status = save_approved(state, to_notion=to_notion)
    except Exception:
        status = {"error": "저장하지 못했습니다. 승인 결과는 유지되므로 같은 결과로 재시도할 수 있습니다.",
                  "local_dir": None, "to_notion": to_notion}
    st.session_state["publish_status"] = status
    st.rerun()

with st.sidebar:
    st.markdown('<div class="ui-brand">EduRenew</div><div class="ui-context">교육·지식관리부</div>', unsafe_allow_html=True)
    st.header("실행 조건")
    users = list(dict.fromkeys([cfg.get("user", "김헤슬"), "김헤슬", "이헤슬", "박헤슬", "노헤슬"]))
    user = st.selectbox("실행 사용자(회계 열람 권한)", users, index=0)
    budget = st.number_input("2027 상반기 정기 교육 API 예산(원, 0이면 최근 편성액)", min_value=0, step=10000, value=0)
    inject = st.text_input("검증용: 증빙 제거할 거래 ID(쉼표)", "")
    source = st.radio("세션 데이터", ["snapshot", "notion"], horizontal=True,
                      help="notion: 복제한 노션 사본에서 바로 읽기(NOTION_TOKEN, config notion.sessions_db 필요)")
    from pathlib import Path as _P
    _tf = _P(__file__).parent / "data" / "live" / "trends.json"
    use_trends = st.checkbox("AI 동향 수집본 반영 (data/live/trends.json)", value=False, disabled=not _tf.exists())
    run = st.button("점검 실행", type="primary")

if run:
    g = build_graph()
    conf = {"configurable": {"thread_id": f"ui-{user}-{budget}-{inject}-{source}-{use_trends}"}, "recursion_limit": cfg["llm"]["recursion_limit"]}
    inj = {"drop_evidence": [x.strip() for x in inject.split(",") if x.strip()]} if inject else None
    try:
        res = g.invoke({"cfg": cfg, "user": user, "inject": inj, "budget_input": budget or None, "source": source,
                        "trends": str(_tf) if use_trends else None}, conf)
    except Exception as e:
        st.error(f"실행 실패: {e} — 노션 모드라면 토큰·사본 주소를 확인하거나 snapshot으로 실행하세요")
        st.stop()
    st.session_state.update(graph=g, conf=conf, pending=res.get("__interrupt__"), overrides={}, publish_status=None)

if "graph" not in st.session_state:
    st.caption("교육 개편 검토")
    st.title("다음 반기 교육 개편 검토")
    st.markdown('<div class="ui-intro"><p><strong>실행 조건을 선택하고 점검을 시작하세요</strong><br>세션 판정과 근거, 다음 반기 교육 자료, 재무 연결을 검토한 뒤 승인·발행할 수 있습니다</p></div>', unsafe_allow_html=True)
    st.caption("왼쪽의 ‘점검 실행’으로 시작 · 기본 데이터: 스냅샷(data/snapshot)")
    st.stop()

g, conf = st.session_state["graph"], st.session_state["conf"]
S = g.get_state(conf).values
st.caption("EduRenew · 교육 개편 검토")
st.title(f"{S['curriculum']['target']} 개편 점검")
for n in S.get("notes", []):
    st.info(n)

c1, c2, c3, c4 = st.columns(4)
c1.metric("상황 등급", S["grade"]["grade"], f"지수 {S['grade']['index']}", delta_color="off", delta_arrow="off")
c2.metric("수정 / 이전 버전 표시", f"{S['action_counts'].get('수정', 0)} / {S['action_counts'].get('이전 버전 표시', 0)}")
c3.metric("연결 추출 재현율", f"{S['link_acc']['recall']:.0%}")
c4.metric("예산 판정", S["budget"]["fit_label"])
for a in S["alerts"]:
    (st.error if a["level"] == "빨강" else st.warning if a["level"] == "노랑" else st.success)(f"[{a['level']}] {a['kind']}: {a['detail']}")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["세션 판정", "2027 상반기 초안", "재무 연결", "승인·발행", "판정 검증"])
with tab1:
    # 판정 보류·측정 부족 회차는 건강도를 숫자로 보이지 않는다(리포트와 같은 기준).
    df = pd.DataFrame([{"EDU-ID": r["edu_id"], "세션": r["title"],
                        "건강도": None if r["action"] == "확인 필요" else r["health"], "동향": r["align"], "정렬값": r["sort"],
                        "커버리지": r["coverage"], "조치": "유지(참고·미편성)" if r.get("reference_only") else r["action"]} for r in S["scores"]])
    st.scatter_chart(df.dropna(subset=["건강도"]).assign(동향=lambda d: d["동향"].fillna(100)), x="건강도", y="동향", color="조치")
    st.dataframe(df, width="stretch", hide_index=True)
    pick = st.selectbox("근거 보기", [r["edu_id"] for r in S["scores"]])
    r = next(x for x in S["scores"] if x["edu_id"] == pick)
    st.json({"게이트": r["gates"], "근거": r["why"], "동향": r["align_why"], "정비": r["maintenance"], "조치 사유": r["action_reasons"]})
    reason = st.text_input("판정 뒤집기 사유(기록용)")
    if st.button("이 판정 뒤집기") and reason:
        st.session_state.setdefault("overrides", {})[pick] = {"from": r["action"], "to": "유지" if r["action"] != "유지" else "수정", "reason": reason}
    if st.session_state.get("overrides"):
        st.write("뒤집은 판정(승인·발행 시 changelog에 기록)", st.session_state["overrides"])
with tab2:
    cur = S["curriculum"]
    st.dataframe(pd.DataFrame([{"새 EDU-ID": p["new_id"], "교육일": p.get("slot"), "세션": p["title"], "이전 버전": p["source"] or "신규",
                                "조치": p["action"], "관련 행사": ", ".join(p.get("events", []))} for p in cur["sessions"]]), hide_index=True)
    st.caption(f"목요일 슬롯 {len(cur['slots'])}개 · 공휴일 제외 {cur['skipped_holidays']} · 통합 {cur['merges']}")
    nid = st.selectbox("교육 자료 미리보기", list(S["materials"]))
    st.markdown(S["materials"][nid])
with tab3:
    b = S["budget"]
    st.subheader(b["fit_label"])
    if b.get("lines"):
        st.table(pd.DataFrame(b["lines"] + [{"item": "합계(개편안)", "calc": "", "amount": b["proposed"]}, {"item": "예산", "calc": b["budget_source"], "amount": b["budget"]}]))
    if b.get("compare"):
        st.caption(f"비교 기준 {b['compare']['half']}: 회차당 {b['compare']['per_session']:,}원 → 개편안 {b['compare']['proposed']:,}원 ({b['compare']['note']})")
    st.dataframe(pd.DataFrame(b.get("basis_rows", [])), hide_index=True)
    st.write("판정 보류 사유", b["unresolved"], "정정 권고", b.get("corrections", []))
    st.write(f"회계 결함 (열람 범위: {S['visible_scope']})", S["fin_issues"])
with tab4:
    status = st.session_state.get("publish_status")
    if status:
        if status.get("error"):
            st.error(status["error"])
            if status.get("local_dir"):
                st.info(f"로컬 결과는 보관했습니다: {status['local_dir']}")
        elif status["to_notion"]:
            result = status["notion"]
            st.success(f"노션 사본 발행 완료 · 새 초안 {len(result.get('created', []))}건 · 기존 초안 갱신 {len(result.get('updated', []))}건 · 세션 판정 {result.get('verdict_count', 0)}건 · 문서 판정 {result.get('doc_verdicts', 0)}건")
            guide = result.get("course_guide", {})
            if guide.get("url"):
                st.markdown(f"전체 교육 과정: [{guide['title']}]({guide['url']})")
            cal = status.get("calendar")
            if cal and cal.get("error"):
                st.warning(cal["error"])
            elif cal:
                st.success(f"캘린더 사본 반영 · 2027 회차 {len(cal.get('upserted', []))}건 · 빠진 회차 정리 {len(cal.get('removed', []))}건")
        else:
            st.success(f"로컬 저장 완료: {status['local_dir']} (노션 미반영)")

    to_notion = st.radio("발행 위치", ["노션 사본", "로컬 파일"],
                         index=0 if S.get("source") == "notion" else 1, horizontal=True) == "노션 사본"
    destination_error = None
    if to_notion:
        try:
            for label, url in notion_destination(S).items():
                st.markdown(f"{label}: [발행 대상 사본 열기]({url})")
            st.caption("읽기용 사본은 보존합니다. 별도 발행용 사본에 판정·초안을 기록하고, 사용자가 승인한 실습 안내를 덧붙입니다." if S["cfg"]["notion"].get("publish") else "설정된 사본에 판정·초안을 기록합니다. 정인 전용 입출력 분리 설정은 이 실행에 적용하지 않습니다.")
            read_db = S["cfg"]["notion"]["sessions_db"]
            st.markdown(f"입력 자료: [읽기용 사본 열기](https://www.notion.so/{read_db.replace('-', '')})")
        except Exception as exc:
            destination_error = str(exc)
            st.warning(destination_error)

    can_approve = S["user"] in S["cfg"].get("approvers", ["김헤슬", "노헤슬"])
    if not can_approve:
        st.info(f"{S['user']}은 승인·발행 권한이 없습니다.")
    pend = st.session_state.get("pending")
    if pend:
        rej_id = st.selectbox("반려할 세션(선택)", ["없음"] + [r["EDU-ID"] for r in S["records"]])
        rej_reason = st.text_input("반려 사유")
        colA, colB = st.columns(2)
        if colA.button("반려하고 재생성") and rej_id != "없음" and rej_reason:
            res = g.invoke(Command(resume={"reject": {rej_id: rej_reason}}), conf)
            st.session_state["pending"] = res.get("__interrupt__")
            st.session_state["publish_status"] = None
            st.rerun()
        label = "전체 승인하고 노션에 발행" if to_notion else "전체 승인하고 로컬 저장"
        if colB.button(label, type="primary", disabled=not can_approve or bool(destination_error)):
            g.invoke(Command(resume={"approve": "all", "overrides": st.session_state.get("overrides", {})}), conf)
            st.session_state["pending"] = None
            save_from_ui(g.get_state(conf).values, to_notion)
    else:
        st.info("승인 대기 중인 항목이 없습니다.")
        if S.get("approval"):
            st.write(S["approval"])
            label = "승인된 결과를 노션에 발행·재시도" if to_notion else "승인된 결과를 로컬에 다시 저장"
            if st.button(label, disabled=not can_approve or bool(destination_error) or not S["approval"].get("approved")):
                save_from_ui(S, to_notion)

with tab5:
    # plan.md §10·§11: κ와 놓친 사례를 화면에도 공개한다. 표본이 작아 참고치로만 표시.
    kp = Path(__file__).with_name("data") / "eval" / "kappa_yoon_20261201.json"
    if kp.exists():
        k = json.loads(kp.read_text(encoding="utf-8"))
        st.subheader("사람 판단과의 일치도 (Cohen's κ)")
        a, b, c = st.columns(3)
        a.metric("κ", f"{k['kappa']:.2f}")
        b.metric("일치율", f"{k['agreement']:.0%}", help=f"우연 일치 기대값 {k['expected_agreement']:.0%}")
        c.metric("표본", f"{k['n']}건", help=f"{k['reviewer']} · {k['review_date']} · 시스템 기준일 {k['system_reference_date']}")
        rows = [{"EDU-ID": x["edu_id"], "사람": x["human"], "시스템": x["system"], "일치": "✓" if x["human"] == x["system"] else "놓침",
                 "사람 의견": x["user_note"]} for x in k["comparisons"]]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption("한계: " + " · ".join(k["limitations"]))
    la = S["link_acc"]
    st.subheader("부서 간 연결 추출 정확도")
    st.write(f"정답 연결 {la['tp'] + la['fn']}건 중 {la['tp']}건 찾음 — 재현율 {la['recall']:.0%}, 정밀도 {la['precision']:.0%}")
    if la.get("misses"):
        st.write("놓친 연결", la["misses"])
    if S.get("doc_scores"):
        st.subheader("교육·지식 문서 판정")
        st.dataframe(pd.DataFrame([{"문서": d["title"], "유형": d["type"], "관련 세션": ", ".join(d["sessions"]), "판정": d["action"],
                                    "이유": "; ".join(d["reasons"])} for d in S["doc_scores"]]), hide_index=True, width="stretch")
