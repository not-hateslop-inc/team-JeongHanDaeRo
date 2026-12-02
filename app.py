"""담당자 화면: streamlit run app.py

1) 점검 시작 → 49회차 판정·개편 필요도·경보
2) 판정 표와 근거 → 필요하면 판정 뒤집기(사유 기록)
3) 2027 상반기 초안·교육 자료 확인 → 반려(사유) 또는 1회 승인 → 노션·캘린더 사본 반영
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from langgraph.types import Command

from edurenew.graph import build_graph
from edurenew.snapshot import load_config
from edurenew.ui_publish import notion_destination, save_approved, send_demo_result
from edurenew.demo_mail import demo_recipient

st.set_page_config(page_title="EduRenew", layout="wide", initial_sidebar_state="collapsed")
st.markdown(f"<style>{Path(__file__).with_name('ui.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
cfg = load_config()
TRENDS = Path(__file__).parent / "data" / "live" / "trends.json"
# 판정 배지: 흑백 기호로 구분(표 안에서는 HTML을 쓸 수 없음)
BADGE = {"수정": "● 수정", "유지": "○ 유지", "이전 버전 표시": "◐ 이전 버전", "확인 필요": "◌ 확인 필요", "통합": "◑ 통합", "신규": "＋ 신규", "보완": "○ 유지·보완"}
GRAY = {"수정": "#111111", "유지": "#a3a3a3", "유지(참고·미편성)": "#d4d4d4", "이전 버전 표시": "#737373", "확인 필요": "#e5e5e5"}


def badge(r: dict) -> str:
    if r.get("reference_only"):
        return "○ 유지·참고"
    if r["action"] == "유지" and any(str(x).startswith("보완") for x in r["action_reasons"]):
        return BADGE["보완"]
    return BADGE.get(r["action"], r["action"])


def save_from_ui(state: dict, to_notion: bool, demo_session: str | None = None) -> None:
    try:
        with st.spinner("노션에 반영 중… 화면을 닫지 마세요 (1~4분)" if to_notion else "로컬에 저장 중…"):
            status = save_approved(state, to_notion=to_notion, demo_session=demo_session)
    except Exception:
        status = {"error": "저장하지 못했어요. 승인 결과는 그대로 남아 있으니 같은 결과로 다시 반영할 수 있어요.",
                  "local_dir": None, "to_notion": to_notion}
    st.session_state["publish_status"] = status
    st.rerun()


def steps_html(now: int) -> str:
    names = ["자료 읽기", "판정 검토", "승인", "노션·캘린더 반영"]
    cells = "".join(f'<div class="eb-step {"done" if i < now else "now" if i == now else ""}">{i + 1} {n}{" ✓" if i < now else ""}</div>'
                    for i, n in enumerate(names))
    return f'<div class="eb-steps">{cells}</div>'


has_run = "graph" in st.session_state
status_line = "실행 조건을 고른 뒤 점검을 시작하세요"
if has_run:
    _S = st.session_state["graph"].get_state(st.session_state["conf"]).values
    status_line = " · ".join(x for x in [("노션 사본" if _S.get("source") == "notion" else "스냅샷"),
                                         ("LLM 모드" if _S.get("llm_mode") not in (None, "offline") else "오프라인"),
                                         st.session_state.get("run_at", "")] if x)
st.markdown(f'<div class="eb-top"><span class="eb-logo">EduRenew</span><span class="eb-status">{status_line}</span></div>', unsafe_allow_html=True)

if not has_run:
    st.markdown('<div class="eb-hero"><h1>정한대로</h1><p>김헤슬의 업무 도우미</p></div>', unsafe_allow_html=True)

with st.expander("실행 조건", expanded=not has_run):
    a, b = st.columns(2)
    source = a.radio("데이터", ["notion", "snapshot"], horizontal=True, format_func={"notion": "노션 사본", "snapshot": "스냅샷(고정본)"}.get,
                     help="노션 사본: 복제한 사본에서 바로 읽어요(NOTION_TOKEN 필요). 스냅샷: 인터넷 없이 같은 결과.")
    use_trends = b.checkbox("AI 동향 수집본 반영", value=TRENDS.exists(), disabled=not TRENDS.exists())
    users = list(dict.fromkeys([cfg.get("user", "김헤슬"), "김헤슬", "이헤슬", "박헤슬", "노헤슬"]))
    user = a.selectbox("실행 사용자(회계 열람 권한)", users, index=0)
    budget = b.number_input("2027 상반기 교육 API 예산(원, 0이면 최근 편성액)", min_value=0, step=10000, value=0)
    inject = st.text_input("검증용: 증빙을 뺄 거래 ID(쉼표로 구분)", "")
    rerun = st.button("다시 점검") if has_run else False

if not has_run:
    c1, c2, _ = st.columns([1, 1, 3])
    run = c1.button("점검 시작", type="primary")
    if c2.button("작동 방식 보기 →"):
        st.session_state["show_how"] = not st.session_state.get("show_how", False)
    if st.session_state.get("show_how"):
        st.markdown('<div class="eb-how"><div><b>1 자료 읽기</b>노션 교육·운영·문서, 회계, AI 동향</div>'
                    '<div><b>2 판정</b>원본 근거로 유지·수정·이전 버전·확인 필요</div>'
                    '<div><b>3 승인</b>담당자가 한 번 검토하고 승인</div>'
                    '<div><b>4 반영</b>노션 사본·캘린더 사본에 기록</div></div>', unsafe_allow_html=True)
else:
    run = rerun

if run:
    g = build_graph()
    conf = {"configurable": {"thread_id": f"ui-{user}-{budget}-{inject}-{source}-{use_trends}"}, "recursion_limit": cfg["llm"]["recursion_limit"]}
    inj = {"drop_evidence": [x.strip() for x in inject.split(",") if x.strip()]} if inject else None
    try:
        with st.spinner("자료를 읽고 판정하는 중… (약 1분)"):
            res = g.invoke({"cfg": cfg, "user": user, "inject": inj, "budget_input": budget or None, "source": source,
                            "trends": str(TRENDS) if use_trends else None}, conf)
    except Exception as e:
        st.error("점검을 끝내지 못했어요. 노션 사본이라면 토큰과 사본 주소를 확인하거나, 데이터를 스냅샷으로 바꿔 다시 시작하세요.")
        with st.expander("오류 내용"):
            st.code(str(e))
        st.stop()
    st.session_state.update(graph=g, conf=conf, pending=res.get("__interrupt__"), overrides={}, publish_status=None,
                            run_at=datetime.now().strftime("%m/%d %H:%M 점검"))
    st.rerun()

if not has_run:
    st.stop()

g, conf = st.session_state["graph"], st.session_state["conf"]
S = g.get_state(conf).values
status = st.session_state.get("publish_status")
pend = st.session_state.get("pending")
published = bool(status and not status.get("error"))
st.markdown(steps_html(4 if published else (1 if pend else 2)), unsafe_allow_html=True)

counts = S["action_counts"]
st.title(f"{S['curriculum']['target'].replace('-H1', ' 상반기').replace('-H2', ' 하반기')} 교육 개편")
st.markdown(f'<div class="eb-summary">{len(S["scores"])}회차 판정 · 고칠 회차 {counts.get("수정", 0)} · 판정 보류 {counts.get("확인 필요", 0)} · 이전 버전 {counts.get("이전 버전 표시", 0)}</div>', unsafe_allow_html=True)
if S.get("notes"):
    st.markdown('<div class="eb-notes">' + "<br>".join(S["notes"]) + "</div>", unsafe_allow_html=True)

m1, m2, m3, m4 = st.columns(4)
m1.metric("개편 필요도", S["grade"]["grade"], f"지수 {S['grade']['index']}", delta_color="off")
m2.metric("고칠 회차", counts.get("수정", 0))
m3.metric("판정 보류", counts.get("확인 필요", 0))
m4.metric("예산", S["budget"]["fit_label"])
for al in S["alerts"]:
    (st.error if al["level"] == "빨강" else st.warning if al["level"] == "노랑" else st.info)(f"{al['kind']} · {al['detail']}")

left, right = st.columns([2, 1], gap="large")
with left:
    st.subheader("판정 목록")
    order = {"수정": 0, "확인 필요": 1, "통합": 2, "유지": 3, "이전 버전 표시": 4}  # 담당자가 먼저 볼 것부터
    ranked = sorted(S["scores"], key=lambda r: (order.get(r["action"], 9), bool(r.get("reference_only")), r["edu_id"]))
    df = pd.DataFrame([{"회차": r["edu_id"], "세션": r["title"], "판정": badge(r),
                        "고칠 곳·사유": "; ".join(r["action_reasons"])} for r in ranked])
    st.dataframe(df, width="stretch", hide_index=True, height=360,
                 column_config={"회차": st.column_config.TextColumn(width=130), "판정": st.column_config.TextColumn(width=110),
                                "세션": st.column_config.TextColumn(width="medium")})
    pick = st.selectbox("근거를 볼 회차", [r["edu_id"] for r in ranked])
    r = next(x for x in S["scores"] if x["edu_id"] == pick)
    st.markdown(f"**{r['title']}** — {badge(r)}  \n" + "  \n".join(f"· {x}" for x in r["action_reasons"]) if r["action_reasons"] else f"**{r['title']}** — {badge(r)}")
    with st.expander("판정 근거 전체(게이트·D1~D5·동향·정비)"):
        st.json({"게이트": r["gates"], "근거": r["why"], "동향": r["align_why"], "정비": r["maintenance"], "조치 사유": r["action_reasons"]})
    with st.expander("이 판정 뒤집기"):
        reason = st.text_input("뒤집는 이유(변경 이력에 남아요)")
        if st.button("판정 뒤집기", disabled=not reason):
            st.session_state.setdefault("overrides", {})[pick] = {"from": r["action"], "to": "유지" if r["action"] != "유지" else "수정", "reason": reason}
        if st.session_state.get("overrides"):
            st.write("뒤집은 판정(승인할 때 기록돼요)", st.session_state["overrides"])

with right:
    can_approve = S["user"] in S["cfg"].get("approvers", ["김헤슬", "노헤슬"])
    to_notion = S.get("source") == "notion"
    destination_error = None
    if to_notion:
        try:
            destinations = notion_destination(S)
        except Exception as exc:
            destination_error = str(exc)
    # '전체 승인'은 확인 필요 회차를 빼고 승인한다(graph.review_node) → 실제로 생기는 초안 수만 보여 준다.
    drafts = (len([d for d in pend[0].value["drafts"] if d["id"] not in pend[0].value["needs_review"]]) if pend
              else len(S.get("approval", {}).get("approved", [])))
    rows = ([("노션 판정·고칠 곳 열", f"{len(S['scores'])}행"), ("교육 문서 판정 열", f"{len(S.get('doc_scores', []))}행"),
             ("2027 초안 행", f"{drafts}건")] if to_notion else [("로컬 결과 폴더", "1개"), ("2027 초안", f"{drafts}건")])
    if to_notion and os.getenv("GCAL_COPY_ID"):
        rows.append(("캘린더 2027 회차", f"{drafts}개"))
    rows.append(("담당자 알림 목록", f"{len(S['cfg'].get('messaging', {}).get('people', {}))}명"))
    st.markdown('<div class="eb-panel"><h3>승인하면 바뀌는 것</h3>' + "".join(f'<div class="eb-change"><span>{k}</span><span>{v}</span></div>' for k, v in rows)
                + '<div class="eb-hint">원본은 바꾸지 않아요. 메일은 아래 “시연 메일 보내기”를 켰을 때만 보내요.</div></div>', unsafe_allow_html=True)

    if status:
        if status.get("error"):
            st.error(status["error"])
            if status.get("local_dir"):
                st.caption(f"로컬 결과는 보관했어요: {status['local_dir']}")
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
            st.success(f"로컬 저장 완료: {status['local_dir']}")

        mail = status.get("mail")
        if mail:
            if mail.get("error"):
                st.error(mail["error"])
            else:
                for sent in mail.get("sent", []):
                    st.success(f"시연 메일 발송 완료 · {sent['to']} · {sent['count']}건")
                for skipped in mail.get("skipped", []):
                    st.warning(skipped)
                for blocked in mail.get("blocked", []):
                    st.error("시연 메일 검사 실패: " + "; ".join(blocked["errors"]))
                if not mail.get("due"):
                    st.info("이 시연 회차에서 같은 승인 결과를 이미 발송했습니다.")

    demo_mail = st.checkbox("승인·발행 후 시연 메일 보내기", value=False)
    demo_session = st.text_input("시연 회차", value="리허설", disabled=not demo_mail,
                                 help="같은 회차·승인 결과는 한 번만 보냅니다. 본 시연에서는 회차 이름을 바꾸세요.")
    if demo_mail:
        recipient, address = demo_recipient(S["cfg"])
        st.caption(f"수신: {recipient or '교육 담당 미설정'} · {address or '주소 미설정'}. [시연] 제목으로 승인 결과 요약을 즉시 보냅니다. 오전 9시 예약 설정은 유지됩니다.")
        if status and status.get("local_dir") and not status.get("error"):
            if st.button("시연 메일만 발송·재시도", disabled=not demo_session.strip()):
                status["mail"] = send_demo_result(S, Path(status["local_dir"]), demo_session)
                st.session_state["publish_status"] = status
                st.rerun()

    if destination_error:
        st.error(f"반영할 노션 사본을 확인하세요. {destination_error}")
    if not can_approve:
        st.info(f"{S['user']}은 승인 권한이 없어요. 실행 조건에서 승인자(김헤슬·노헤슬)로 바꾸세요.")
    if pend:
        if st.button("승인하고 반영", type="primary", disabled=not can_approve or bool(destination_error) or (demo_mail and not demo_session.strip()), width="stretch"):
            g.invoke(Command(resume={"approve": "all", "overrides": st.session_state.get("overrides", {})}), conf)
            st.session_state["pending"] = None
            save_from_ui(g.get_state(conf).values, to_notion, demo_session if demo_mail else None)
        with st.expander("반려하고 다시 만들기"):
            rej_id = st.selectbox("반려할 2027 회차", ["없음"] + [x["EDU-ID"] for x in S["records"]])
            rej_reason = st.text_input("반려 사유")
            if st.button("반려하고 재생성", disabled=rej_id == "없음" or not rej_reason):
                res = g.invoke(Command(resume={"reject": {rej_id: rej_reason}}), conf)
                st.session_state["pending"] = res.get("__interrupt__")
                st.session_state["publish_status"] = None
                st.rerun()
    elif S.get("approval", {}).get("approved"):
        st.caption(f"승인 {len(S['approval']['approved'])}건 · 승인자 {S['approval'].get('by', '')}")
        if st.button("같은 결과로 다시 반영", disabled=not can_approve or bool(destination_error) or (demo_mail and not demo_session.strip()), width="stretch"):
            save_from_ui(S, to_notion, demo_session if demo_mail else None)
    else:
        st.caption("승인할 초안이 없어요. 실행 조건을 바꿔 다시 점검하세요.")
    if to_notion and not destination_error:
        st.markdown("  \n".join(f"[{label} 열기 ↗]({url})" for label, url in destinations.items()))

tab2, tab3, tab4, tab1 = st.tabs(["2027 초안", "예산", "판정 검증", "점수 분포"])
with tab2:
    cur = S["curriculum"]
    st.dataframe(pd.DataFrame([{"새 회차": p["new_id"], "교육일": p.get("slot"), "세션": p["title"], "이전 버전": p["source"] or "신규",
                                "조치": BADGE.get(p["action"], p["action"]), "관련 행사": ", ".join(p.get("events", []))} for p in cur["sessions"]]),
                 hide_index=True, width="stretch")
    st.caption(f"목요일 {len(cur['slots'])}회 · 공휴일 제외 {', '.join(cur['skipped_holidays']) or '없음'}")
    nid = st.selectbox("교육 자료 미리보기", list(S["materials"]))
    # 절 제목 이모지(materials.presentation)는 노션 페이지용. 화면은 디자인 규칙대로 이모지 없이 보여 준다.
    marks = tuple(f" {v}" for v in cfg.get("materials", {}).get("presentation", {}).get("section_icons", {}).values())
    st.markdown("\n".join(ln[: -len(m)] if ln.startswith("## ") and (m := next((x for x in marks if ln.endswith(x)), "")) else ln
                           for ln in S["materials"][nid].splitlines()))
with tab3:
    bd = S["budget"]
    st.subheader(bd["fit_label"])
    if bd.get("lines"):
        st.table(pd.DataFrame(bd["lines"] + [{"item": "합계(개편안)", "calc": "", "amount": bd["proposed"]}, {"item": "예산", "calc": bd["budget_source"], "amount": bd["budget"]}]))
    if bd.get("compare"):
        st.caption(f"비교 기준 {bd['compare']['half']}: 회차당 {bd['compare']['per_session']:,}원 → 개편안 {bd['compare']['proposed']:,}원 ({bd['compare']['note']})")
    if bd.get("history"):
        st.markdown("**지난 반기 교육 API 예산 이력** (회계 시트 예산 탭)")
        st.dataframe(pd.DataFrame([{"반기": h["half"], "상태": h["state"], "편성": h["planned"], "집행": h["spent"],
                                    "집행률": f"{h['rate']:.0%}" if h["rate"] is not None else "", "회차": h["sessions"],
                                    "회차당 집행": h["per_session"]} for h in bd["history"]]), hide_index=True, width="stretch")
    st.dataframe(pd.DataFrame(bd.get("basis_rows", [])), hide_index=True, width="stretch")
    with st.expander("판정 보류 사유·정정 권고·회계 결함"):
        st.write("판정 보류 사유", bd["unresolved"], "정정 권고", bd.get("corrections", []))
        st.write(f"회계 결함 (열람 범위: {S['visible_scope']})", S["fin_issues"])
with tab4:
    # plan.md §10·§11: κ와 놓친 사례를 화면에도 공개한다. 표본이 작아 참고치로만 표시.
    kp = Path(__file__).with_name("data") / "eval" / "kappa_yoon_20261201.json"
    if kp.exists():
        k = json.loads(kp.read_text(encoding="utf-8"))
        st.subheader("사람 판단과의 일치도 (Cohen's κ)")
        a, b, c = st.columns(3)
        a.metric("κ", f"{k['kappa']:.2f}")
        b.metric("일치율", f"{k['agreement']:.0%}", help=f"우연 일치 기대값 {k['expected_agreement']:.0%}")
        c.metric("표본", f"{k['n']}건", help=f"{k['reviewer']} · {k['review_date']} · 시스템 기준일 {k['system_reference_date']}")
        rows_k = [{"회차": x["edu_id"], "사람": x["human"], "시스템": x["system"], "일치": "✓" if x["human"] == x["system"] else "놓침",
                   "사람 의견": x["user_note"]} for x in k["comparisons"]]
        st.dataframe(pd.DataFrame(rows_k), hide_index=True, width="stretch")
        st.caption("한계: " + " · ".join(k["limitations"]))
    la = S["link_acc"]
    st.subheader("부서 간 연결 추출 정확도")
    st.write(f"정답 연결 {la['tp'] + la['fn']}건 중 {la['tp']}건 찾음 — 재현율 {la['recall']:.0%}, 정밀도 {la['precision']:.0%}")
    if la.get("misses"):
        st.write("놓친 연결", la["misses"])
    if S.get("doc_scores"):
        st.subheader("교육·지식 문서 판정")
        st.dataframe(pd.DataFrame([{"문서": d["title"], "유형": d["type"], "관련 세션": ", ".join(d["sessions"]), "판정": BADGE.get(d["action"], d["action"]),
                                    "이유": "; ".join(d["reasons"])} for d in S["doc_scores"]]), hide_index=True, width="stretch")
with tab1:
    # 판정 보류·측정 부족 회차는 건강도를 숫자로 보이지 않는다(리포트와 같은 기준).
    sc = pd.DataFrame([{"회차": r["edu_id"], "건강도": None if r["action"] == "확인 필요" else r["health"], "동향": r["align"],
                        "조치": "유지(참고·미편성)" if r.get("reference_only") else r["action"]} for r in S["scores"]]).dropna(subset=["건강도"])
    sc = sc.assign(동향=sc["동향"].fillna(100), 색=sc["조치"].map(GRAY).fillna("#a3a3a3"))
    st.scatter_chart(sc, x="건강도", y="동향", color="색")
    st.caption("점은 진할수록 고칠 필요가 커요: ● 수정 · 회색 이전 버전 · 연회색 유지. 점수는 정렬·설명용이고 판정은 규칙이 정해요.")
