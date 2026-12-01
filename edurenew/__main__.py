"""실행: python -m edurenew run [--approve all|none|ID,...] [--reject ID=사유] [--budget 원] [--user 김헤슬] [--inject-missing-evidence TXN-ID]"""
from __future__ import annotations

import argparse
import json
import sys

from langgraph.types import Command

from .graph import build_graph
from .publish import publish
from .snapshot import load_config


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="edurenew")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="점검 → 점수·등급 → 다음 반기 세션·교육 자료 생성 → 승인 → 발행")
    run.add_argument("--approve", default="none", help="none(기본, 발행 0건) | all | 쉼표로 구분한 새 EDU-ID | ask(대화형)")
    run.add_argument("--override", action="append", default=[], help="판정 뒤집기: 기존 EDU-ID=새 판정:사유 (changelog에 기록)")
    run.add_argument("--reject", action="append", default=[], help="새 EDU-ID=반려 사유 (해당 세션만 재생성)")
    run.add_argument("--budget", type=int, default=None, help="2027 상반기 정기 교육 API 예산(원). 없으면 최근 편성액")
    run.add_argument("--user", default=None, help="실행 사용자(회계 열람 권한 판정). 기본: config.yaml")
    run.add_argument("--inject-missing-evidence", action="append", default=[], help="검증용: 해당 거래의 증빙을 제거하고 실행")
    run.add_argument("--source", choices=["snapshot", "notion"], default="snapshot",
                     help="snapshot(고정본, 기본) | notion(복제한 노션 사본에서 세션·본문을 바로 읽음, NOTION_TOKEN 필요)")
    run.add_argument("--finance", choices=["snapshot", "sheet"], default="snapshot",
                     help="재무 데이터: snapshot(고정본, 기본) | sheet(회계 구글 시트를 바로 읽음, 읽기 전용)")
    run.add_argument("--trends", default=None, help="tools/trend_collector.py 결과 파일(예: data/live/trends.json) — 2차 점수·자료에 반영")
    run.add_argument("--publish-notion", action="store_true", help="승인된 결과를 노션 사본에 쓰기(config notion.allow_write 필요)")
    run.add_argument("--publish-calendar", action="store_true", help="승인된 2027 회차를 공통 캘린더 사본에 쓰기(config gcal.allow_write + .env GCAL_*)")
    run.add_argument("--json", action="store_true", help="요약을 JSON으로 출력")
    rm = sub.add_parser("remind", help="4명 알림 메일: 마지막 실행 결과에서 오늘 보낼 것을 미리 보기(기본) 또는 발송(--send)")
    rm.add_argument("--today", default=None, help="기준 날짜(기본: 오늘). 시연: 2027-02-25")
    rm.add_argument("--send", action="store_true", help="실제 발송(messaging.allow_send + 승인자 + .env SMTP·주소 필요)")
    rm.add_argument("--user", default=None, help="발송 실행자(승인자만 발송 가능). 기본: config.yaml")
    rm.add_argument("--run", default=None, help="outputs/run-… 폴더(기본: outputs/LATEST)")
    rm.add_argument("--ledger", default=None, help="발송 기록 경로(기본: outputs/sent_messages.json). 시연은 별도 경로 사용")
    args = ap.parse_args(argv)
    if args.cmd == "remind":
        return _remind(args)

    cfg = load_config()
    user = args.user or cfg["user"]
    inject = {"drop_evidence": args.inject_missing_evidence} if args.inject_missing_evidence else None
    graph = build_graph()
    cfg["finance_source"] = args.finance
    conf = {"configurable": {"thread_id": "edurenew"}, "recursion_limit": cfg["llm"]["recursion_limit"]}
    try:
        result = graph.invoke({"cfg": cfg, "user": user, "inject": inject, "budget_input": args.budget,
                               "source": args.source, "trends": args.trends}, conf)
    except Exception as e:  # 노션 토큰·주소 문제는 메시지만 보이고 끝낸다(시연 중 스택트레이스 방지)
        if args.source == "notion" or args.trends or args.finance == "sheet":
            print(f"오류: {e}\n→ 스냅샷 모드로 다시 실행: python -m edurenew run --approve {args.approve}", file=sys.stderr)
            return 3
        raise

    reject = {}
    for r in args.reject:
        if "=" not in r or not r.split("=", 1)[1].strip():
            print(f"오류: --reject 형식은 '새 EDU-ID=반려 사유' 입니다 (입력: {r!r})", file=sys.stderr)
            return 2
        k, v = r.split("=", 1)
        reject[k.strip()] = v.strip()
    overrides = {}
    for o in args.override:
        try:
            k, rest = o.split("=", 1)
            to, reason = rest.split(":", 1)
            overrides[k.strip()] = {"to": to.strip(), "reason": reason.strip()}
        except ValueError:
            print(f"오류: --override 형식은 'EDU-ID=새 판정:사유' 입니다 (입력: {o!r})", file=sys.stderr)
            return 2
    rounds = 0
    while "__interrupt__" in result and rounds < 3:
        rounds += 1
        summary = result["__interrupt__"][0].value
        ids = {d["id"] for d in summary["drafts"]}
        bad = [k for k in reject if k not in ids]
        if bad:
            print(f"오류: 없는 새 EDU-ID {bad} — 가능한 값: {sorted(ids)[:3]}…", file=sys.stderr)
            return 2
        print(f"\n[승인 대기] 등급 {summary['grade']} · 초안 {len(summary['drafts'])}건 · 확인 필요 {len(summary['needs_review'])}건")
        for a in summary["alerts"]:
            print(f"  경보 [{a['level']}] {a['kind']}: {a['detail']}")
        if reject:
            decision = {"reject": reject}
            reject = {}
        elif args.approve == "ask" and sys.stdin.isatty():
            ans = input("승인할 새 EDU-ID(쉼표, 전체=all, 없음=none): ").strip() or "none"
            decision = {"approve": "all" if ans == "all" else ([] if ans == "none" else [x.strip() for x in ans.split(",")])}
        else:
            a = "all" if args.approve == "all" else ([] if args.approve in ("none", "ask") else args.approve.split(","))
            decision = {"approve": a}
        if "approve" in decision and overrides:
            scores = {r["edu_id"]: r for r in graph.get_state(conf).values["scores"]}
            for k, o in overrides.items():
                o["from"] = scores.get(k, {}).get("action", "없음")
            decision["overrides"] = overrides
        result = graph.invoke(Command(resume=decision), conf)

    state = graph.get_state(conf).values
    out = publish(state)
    notion_result = None
    if args.publish_notion:
        from .notion_sink import publish_to_notion
        try:
            notion_result = publish_to_notion(cfg, state)
            (out / "notion_publish.json").write_text(json.dumps(notion_result, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            notion_result = {"error": str(e)}
            print(f"노션 쓰기 실패(결과는 {out}에 있음): {e}", file=sys.stderr)
    calendar_result = None
    if args.publish_calendar:
        from .gcal import sync_sessions
        try:
            if not cfg.get("gcal", {}).get("allow_write"):
                raise PermissionError("config.yaml gcal.allow_write 가 false — 캘린더 쓰기를 막아 두었습니다")
            calendar_result = sync_sessions(cfg, state)
            (out / "calendar_publish.json").write_text(json.dumps(calendar_result, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            calendar_result = {"error": str(e)}
            print(f"캘린더 쓰기 실패(결과는 {out}에 있음): {e}", file=sys.stderr)
    summ = {"run_dir": str(out), "grade": state["grade"]["grade"], "index": state["grade"]["index"],
            "actions": state["action_counts"], "alerts": state["alerts"], "budget": state["budget"]["fit_label"],
            "approved": len(state.get("approval", {}).get("approved", [])), "needs_review": state.get("needs_review", []),
            "link_recall": state["link_acc"]["recall"], "llm_mode": state["llm_mode"], "source": args.source,
            "trends": state.get("trend_summary"), "notion": notion_result, "calendar": calendar_result}
    print(json.dumps(summ, ensure_ascii=False, indent=1) if args.json else
          f"\n완료: {out}\n등급 {summ['grade']} ({summ['index']}) · 판정 {summ['actions']} · 예산 {summ['budget']} · 승인 {summ['approved']}건"
          + (f"\n노션: {notion_result}" if notion_result else "") + (f"\n캘린더: {calendar_result}" if calendar_result else ""))
    return 0


def _remind(args) -> int:
    from datetime import datetime, timedelta, timezone
    from pathlib import Path

    from . import llm  # noqa: F401 — .env 로드(SMTP·주소)
    from .messages import remind
    from .snapshot import ROOT
    cfg = load_config()
    out = ROOT / "outputs"
    try:
        run_dir = Path(args.run) if args.run else out / (out / "LATEST").read_text(encoding="utf-8").strip()
        today = args.today or datetime.now(timezone(timedelta(hours=9))).date().isoformat()
        r = remind(cfg, run_dir, today, args.send, args.user or cfg["user"],
                   Path(args.ledger) if args.ledger else out / "sent_messages.json")
    except PermissionError as e:
        print(f"발송 중단: {e}", file=sys.stderr)
        return 3
    except (OSError, ValueError, KeyError) as e:
        # 서버 응답 등에 계정 정보가 포함될 수 있어 예외 원문은 출력하지 않는다.
        print(f"발송 중단: {type(e).__name__} — 결과 파일·발송 기록·SMTP 설정을 확인하세요", file=sys.stderr)
        return 3
    print(f"[{r['mode']}] {r['today']} 기준 보낼 메시지 {r['due']}건 · 통과 {len(r['ok'])} · 검사 실패 {len(r['blocked'])}")
    for m in r["ok"]:
        print(f"  → {m['to']} | {m['trigger']} | {m['subject']}")
    for m in r["blocked"]:
        print(f"  ✗ {m['to']} | {m['subject']} | {'; '.join(m['errors'])}")
    for s in r["sent"]:
        print(f"  발송: {s['to']} {s['count']}건")
    for s in r["skipped"]:
        print(f"  건너뜀: {s}")
    return 3 if r["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
