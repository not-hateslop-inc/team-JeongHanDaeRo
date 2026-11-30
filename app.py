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
from edurenew.publish import publish
from edurenew.snapshot import load_config

st.set_page_config(page_title="EduRenew", layout="wide")
st.markdown(f"<style>{Path(__file__).with_name('ui.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
cfg = load_config()

with st.sidebar:
    st.markdown('<div class="ui-brand">EduRenew</div><div class="ui-context">교육·지식관리부</div>', unsafe_allow_html=True)
    st.header("실행 조건")
    user = st.selectbox("실행 사용자(회계 열람 권한)", ["김헤슬", "이헤슬", "박헤슬", "노헤슬"], index=0)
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
    st.session_state.update(graph=g, conf=conf, pending=res.get("__interrupt__"))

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

tab1, tab2, tab3, tab4 = st.tabs(["세션 판정", "2027 상반기 초안", "재무 연결", "승인·발행"])
with tab1:
    df = pd.DataFrame([{"EDU-ID": r["edu_id"], "세션": r["title"], "건강도": r["health"], "동향": r["align"], "정렬값": r["sort"],
                        "커버리지": r["coverage"], "조치": r["action"]} for r in S["scores"]])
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
    pend = st.session_state.get("pending")
    if pend:
        rej_id = st.selectbox("반려할 세션(선택)", ["없음"] + [r["EDU-ID"] for r in S["records"]])
        rej_reason = st.text_input("반려 사유")
        colA, colB = st.columns(2)
        if colA.button("반려하고 재생성") and rej_id != "없음" and rej_reason:
            res = g.invoke(Command(resume={"reject": {rej_id: rej_reason}}), conf)
            st.session_state["pending"] = res.get("__interrupt__")
            st.rerun()
        if colB.button("전체 승인하고 발행", type="primary"):
            g.invoke(Command(resume={"approve": "all", "overrides": st.session_state.get("overrides", {})}), conf)
            out = publish(g.get_state(conf).values)
            st.session_state["pending"] = None
            st.success(f"발행 완료: {out}")
    else:
        st.info("승인 대기 중인 항목이 없습니다.")
        if S.get("approval"):
            st.write(S["approval"])
