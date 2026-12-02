"""재무·회계 연결. 예산은 점수에 넣지 않고, 점수·등급이 나온 뒤 '현행 vs 예산 내'와 개편 필요 예산 산출서를 만든다.

원칙
- 재무 기록은 세션이 아니라 ID 단위로 남는다: 행사 비용은 '관련 일정 ID'(EVT-ID, 일부 EDU-ID), 정기 교육 API 비용은 월별 청구.
- 금액 합산·기간 구분·정산 상태 판정은 코드가 한다. LLM은 금액을 만들지 않는다.
- 과거 실적(거래 ID 있음) / 신규 추정(가정 표시) / 미확정(증빙·목적 누락, 분류 차이, 검토 중)을 구분한다.
- 열람 권한(POL-001~004)을 지킨다: 김헤슬은 교육·지식관리부 기록만 본다.
"""
from __future__ import annotations

from collections import defaultdict

from .snapshot import Snapshot

FULL_ACCESS = {"노헤슬", "이헤슬"}


def visible_depts(snap: Snapshot, user: str) -> set[str] | None:
    """None = 전체 열람."""
    if user in FULL_ACCESS:
        return None
    for p in snap.finance["access_policy"]:
        if p["type"] == "열람" and p["subject"] == user:
            return {p["dept_scope"]}
    return set()


def data_quality(snap: Snapshot) -> list[dict]:
    """회계 기록의 실제 결함: 분류 차이·목적 누락·증빙 누락·일정 ID 누락·검토 중."""
    budgets = {b["budget_id"]: b for b in snap.finance["budget"]}
    issues = []
    for t in snap.finance["transactions"]:
        b = budgets.get(t["budget_id"])
        if t["direction"] == "출금" and b and b["category"] != t["category"]:
            issues.append({"id": t["txn_id"], "dept": t["dept"], "kind": "분류 차이",
                           "detail": f"거래 분류 '{t['category']}' ≠ 예산 {t['budget_id']} 항목 '{b['category']}' ({t['description']})"})
        if not t["description"]:
            issues.append({"id": t["txn_id"], "dept": t["dept"], "kind": "목적 누락", "detail": "거래 내역(사용 목적) 빈칸"})
        if t["direction"] == "출금" and not t["evidence_ref"]:
            issues.append({"id": t["txn_id"], "dept": t["dept"], "kind": "증빙 누락",
                           "detail": "증빙 참조 빈칸" + (" (검증용 주입)" if t["txn_id"] in snap.finance["injected"] else "")})
    for c in snap.finance["claims_payments"]:
        b = budgets.get(c["budget_id"])
        if b and b["category"] != c["category"]:
            issues.append({"id": c["id"], "dept": c["dept"], "kind": "분류 차이",
                           "detail": f"{c['kind']} 항목 '{c['category']}' ≠ 예산 {c['budget_id']} 항목 '{b['category']}' ({c['purpose']})"})
        if not c["evidence_ref"]:
            issues.append({"id": c["id"], "dept": c["dept"], "kind": "증빙 누락", "detail": f"{c['kind']} 증빙 참조 빈칸 ({c['status']})"})
        if ("발표회" in c["purpose"] or "해커톤" in c["purpose"] or "행사" in c["purpose"]) and not c["schedule_id"]:
            issues.append({"id": c["id"], "dept": c["dept"], "kind": "일정 ID 누락", "detail": f"행사 비용인데 관련 일정 ID 빈칸 ({c['purpose']})"})
        if c["status"] in ("검토 중", "요청"):
            issues.append({"id": c["id"], "dept": c["dept"], "kind": "미확정", "detail": f"{c['kind']} 상태 '{c['status']}' ({c['purpose']})"})
    return issues


def edu_api_costs(snap: Snapshot, cfg: dict) -> dict:
    """정기 교육 API 비용(월별 청구) — 분류 기준과 예산 연결 기준을 둘 다 계산해 분류 차이를 드러낸다."""
    cat = cfg["finance"]["api_budget_category"]
    api_budgets = {b["budget_id"] for b in snap.finance["budget"] if b["category"] == cat and b["dept"] == cfg["finance"]["edu_dept"]}
    by_half_category, by_half_budget, rows = defaultdict(int), defaultdict(int), []
    issues = {i["id"]: i for i in data_quality(snap)}
    for t in snap.finance["transactions"]:
        if t["direction"] != "출금":
            continue
        is_api_text = "API" in t["description"]
        if t["category"] == cat:
            by_half_category[t["half"]] += t["amount"]
        if t["budget_id"] in api_budgets or (is_api_text and t["dept"] == cfg["finance"]["edu_dept"]):
            by_half_budget[t["half"]] += t["amount"]
            state = "미확정" if t["txn_id"] in issues else "과거 실적"
            rows.append({"id": t["txn_id"], "half": t["half"], "date": t["date"], "amount": t["amount"],
                         "desc": t["description"], "state": state, "issue": issues.get(t["txn_id"], {}).get("detail")})
    pending = [c for c in snap.finance["claims_payments"]
               if c["budget_id"] in api_budgets and c["status"] in ("검토 중", "요청")]
    return {"by_half_category": dict(by_half_category), "by_half_budget": dict(by_half_budget), "rows": rows,
            "pending": [{"id": c["id"], "amount": c["requested"], "purpose": c["purpose"], "status": c["status"]} for c in pending]}


def event_costs(snap: Snapshot, user: str) -> dict:
    """관련 일정 ID(EVT/EDU)별 지출 합계. 권한 밖 부서 기록은 금액 대신 '권한 없음'으로 둔다."""
    vis = visible_depts(snap, user)
    out: dict[str, dict] = {}
    for t in snap.finance["transactions"]:
        sid = t["schedule_id"]
        if not sid or t["direction"] != "출금":
            continue
        o = out.setdefault(sid, {"visible_total": 0, "hidden_rows": 0, "txn_ids": [], "budget_ids": set()})
        if vis is None or t["dept"] in vis:
            o["visible_total"] += t["amount"]
            o["txn_ids"].append(t["txn_id"])
            o["budget_ids"].add(t["budget_id"])
        else:
            o["hidden_rows"] += 1
    for o in out.values():
        o["budget_ids"] = sorted(o["budget_ids"])
    return out


def _half_complete(snap: Snapshot, code: str) -> bool:
    ss = [x for x in snap.sessions if half_code(x["half"]) == code]
    return bool(ss) and all(x["status"] == "완료" for x in ss)


def budget_plan(snap: Snapshot, cfg: dict, curriculum: list[dict], user: str, budget_input: int | None = None) -> dict:
    """2027 상반기 정기 교육 API 예산 산출서.

    - 기준 실적 = 가장 최근에 끝난 반기(하드코딩 없음, 전 회차 '완료'인 반기)의 예산 연결 합계 ÷ 회차 수.
    - 비교 기준 = 진행 중 반기(실적 + 검토 중 청구)를 같은 식으로 계산해 나란히 보인다.
    - 산출 = 기준분(회차 × 단가) + 개편 증분(신규·통합 LLM 회차 × 0.5) + 버퍼(가정). 세 줄을 따로 보인다.
    - 판정 보류는 '기준 반기 산식에 실제로 쓰인 행'에 증빙·목적 누락이 있을 때만. 분류 차이는 금액 확정 → 정정 권고.
    """
    api = edu_api_costs(snap, cfg)
    halves = sorted(api["by_half_budget"])
    complete = [h for h in halves if _half_complete(snap, h)]
    basis = complete[-1] if complete else (halves[-1] if halves else None)
    if basis is None:
        return {"fit": None, "fit_label": "예산 판정 보류(교육 API 실적 없음)", "unresolved": [], "api": api, "lines": [],
                "assumptions": [], "compare": None, "corrections": [], "budget": budget_input}
    n_basis = sum(1 for x in snap.sessions if half_code(x["half"]) == basis) or 1
    per_session = api["by_half_budget"][basis] / n_basis
    basis_rows = [r for r in api["rows"] if r["half"] == basis]
    blocking = [r for r in basis_rows if r["issue"] and ("증빙" in r["issue"] or "빈칸" in r["issue"])]
    corrections = [r for r in basis_rows if r["issue"] and "분류" in r["issue"]]
    for r in basis_rows:
        r["state"] = "미확정(판정 보류)" if r in blocking else ("확정·분류 정정 권고" if r in corrections else "과거 실적")

    n = len(curriculum)
    new_heavy = [c for c in curriculum if c.get("action") in ("신규", "통합") and c.get("llm_heavy")]
    buf = cfg["finance"]["new_estimate_buffer"]
    base_amt = round(per_session * n)
    incr_amt = round(per_session * 0.5 * len(new_heavy))
    buf_amt = round((base_amt + incr_amt) * buf)
    proposed = base_amt + incr_amt + buf_amt

    api_budgets = [b for b in snap.finance["budget"] if b["category"] == cfg["finance"]["api_budget_category"]
                   and b["dept"] == cfg["finance"]["edu_dept"]]
    budget = budget_input if budget_input is not None else (api_budgets[-1]["planned"] if api_budgets else None)
    # 과거 반기 편성·집행 이력(회계 시트 예산 탭) — 산식은 그대로, 판단 참고용으로 나란히 보인다
    history = []
    for b in api_budgets:
        n_h = sum(1 for x in snap.sessions if half_code(x["half"]) == b["half"])
        history.append({"half": b["half"], "budget_id": b["budget_id"], "planned": b["planned"], "spent": b["spent"],
                        "rate": round(b["spent"] / b["planned"], 2) if b["planned"] else None, "sessions": n_h,
                        "per_session": round(b["spent"] / n_h) if n_h else None,
                        "state": "완료" if _half_complete(snap, b["half"]) else "진행 중"})
    source = "입력값" if budget_input is not None else (f"최근 편성액({api_budgets[-1]['budget_id']})" if api_budgets else "없음")

    compare = None
    later = [h for h in halves if h > basis]
    if later:
        h = later[-1]
        pend = sum(p["amount"] for p in api["pending"])
        n_h = sum(1 for x in snap.sessions if half_code(x["half"]) == h) or 1
        ps = (api["by_half_budget"][h] + pend) / n_h
        compare = {"half": h, "actual": api["by_half_budget"][h], "pending": pend, "sessions": n_h, "per_session": round(ps),
                   "proposed": round(ps * n * (1 + buf) + ps * 0.5 * len(new_heavy) * (1 + buf)),
                   "note": "행사용 키 분리 이후 반기 — 진행 중이라 검토 중 청구 포함 추정"}

    fit = None if blocking or budget is None else proposed <= budget
    label = ("예산 판정 보류 — 기준 반기 산식 행에 증빙·목적 누락: " + ", ".join(r["id"] for r in blocking)) if blocking else \
        ("예산 미입력" if budget is None else ("예산 내" if fit else f"예산 초과 {proposed - budget:,}원"))
    return {
        "basis_half": basis, "basis_amount": api["by_half_budget"][basis], "basis_sessions": n_basis,
        "basis_rows": basis_rows, "per_session": round(per_session), "sessions": n,
        "lines": [{"item": "기준분", "calc": f"{round(per_session):,}원 × {n}회", "amount": base_amt},
                  {"item": "개편 증분", "calc": f"신규·통합 LLM 회차 {len(new_heavy)}건 × 0.5회분", "amount": incr_amt},
                  {"item": "버퍼(가정)", "calc": f"(기준분+증분) × {int(buf * 100)}%", "amount": buf_amt}],
        "current": round(per_session * n), "proposed": proposed, "budget": budget, "budget_source": source,
        "gap": (proposed - budget) if budget is not None else None,
        "fit": fit, "fit_label": label, "unresolved": blocking, "corrections": corrections, "compare": compare, "api": api,
        "history": history,
        "assumptions": [f"회차당 API 비용 = {basis}(가장 최근에 끝난 반기) 예산 연결 실적 ÷ {n_basis}회 (추정)",
                        "신규·통합 LLM 실습 회차는 0.5회분 추가 (가정)",
                        f"버퍼 {int(buf * 100)}% — 5/23 한도 소진 교훈 (가정, config.yaml에서 조정)",
                        "분류 차이 행은 금액이 예산에 연결돼 확정 → 산식에 포함하고 정정만 권고"],
        "approval_rule": "건별 30만원 초과·예산 초과는 노헤슬 최종 승인(POL-007)",
    }


def half_code(label: str) -> str:
    """'2026 상반기' → '2026-H1'."""
    y, h = label.split()
    return f"{y}-{'H1' if h == '상반기' else 'H2'}"
