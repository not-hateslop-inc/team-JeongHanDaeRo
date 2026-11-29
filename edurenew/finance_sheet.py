"""재무·회계부 원본(구글 시트)을 바로 읽기 — 읽기 전용, gviz CSV. `run --finance sheet`.

재무 노션은 공유되지 않았고 원본은 회계 시트다(plan §7). 노션에 복제하지 않는다(POL-003 열람 권한을 지키기 위해).
시트는 제목·관리 정보 행 아래에 표가 있고 머리 칸 일부가 병합돼 비어 있어서, 열 위치로 스냅샷 CSV 열 이름에 맞춘다.
스냅샷(data/snapshot/finance)은 이 시트에서 교육·운영 관련 행을 손으로 고른 부분집합이라, 시트 모드는 행이 더 많다.
"""
from __future__ import annotations

import csv
import io
import re
import urllib.parse
import urllib.request

DEPTS = ("교육·지식관리부", "운영·기획부")  # 교육 개편과 연결되는 부서만(재무 내부 거래·다른 부서 수입은 제외)
ID_RE = re.compile(r"^[A-Z]{3}-\d")
# 시트 탭 → (스냅샷 열 이름, 시트 열 위치). 위치는 11/29 시트 머리 행 기준(맞춤 검증: tests/test_finance_sheet.py)
COLS = {
    "budget": ("예산", ["budget_id", "half", "dept", "owner", "category", "planned", "basis", "approver", "approved_at",
                       "spent", "approved_unpaid", "remaining_before_pay", "remaining_after_pay"], list(range(13))),
    "transactions": ("거래내역", ["txn_id", "date", "half", "direction", "amount", "category", "description", "dept", "owner",
                                 "counterparty", "budget_id", "schedule_id", "work_id", "source_type", "source_id", "evidence_ref"],
                     list(range(16))),
    "access_policy": ("권한기준", ["rule_id", "type", "subject", "data", "dept_scope", "allowed", "condition", "priority"],
                      [0, 1, 2, 3, 4, 5, 6, 8]),
}
CLAIM_KEYS = ["id", "kind", "date", "dept", "requester", "purpose", "category", "requested", "approved", "budget_id",
              "schedule_id", "evidence_type", "evidence_ref", "status", "approver", "memo", "txn_id"]
CLAIM_POS = {"정산요청": [0, None, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 18, 19],   # approver = 승인자 열(검토자 아님)
             "지급예정": [0, None, 1, 3, 4, 6, 7, 8, 9, 10, 11, 13, 14, 15, 17, 19, 20]}
# 11/29 시트의 머리 행(병합 칸은 ''). 위치 맞춤 전에 비어 있지 않은 칸이 이 이름과 같은지 확인 → 열이 밀리면 멈춤
HEADERS = {
    "예산": ["예산 ID", "반기", "사용 부서", "담당자명", "지출 항목", "", "산출 근거", "승인자"],
    "거래내역": ["거래 ID", "", "반기", "입출금 구분", "", "분류", "거래 내역", "업무 부서", "담당자명", "거래 상대", "예산 ID",
                "관련 일정 ID", "관련 업무 ID", "원천 유형", "원천 ID", "증빙 참조"],
    "권한기준": ["규칙 ID", "규칙 유형", "적용 대상자", "대상 데이터", "부서 범위", "허용 작업", "적용 조건"],
    "정산요청": ["정산 ID", "", "", "요청 부서", "요청자", "사용 목적", "지출 항목", "", "", "예산 ID", "관련 일정 ID", "증빙 유형",
               "증빙 참조", "상태", "검토자", "승인자", "", "", "처리 메모", "연결 거래 ID"],
    "지급예정": ["지급예정 ID", "", "", "요청 부서", "요청자", "거래처 ID", "지급 목적", "지출 항목", "", "", "예산 ID", "관련 일정 ID",
               "관련 업무 ID", "증빙 유형", "증빙 참조", "상태", "검토자", "승인자", "", "처리 메모", "연결 거래 ID"],
}
REQUIRED_MONEY = {"transactions": ("amount",), "claims_payments": ("requested",)}  # 합산에 쓰는 금액이 비면 행 제외(승인액 빈칸은 검토 중이라 유지)
MONEY = {"planned", "spent", "approved_unpaid", "remaining_before_pay", "remaining_after_pay", "amount", "requested", "approved"}


def _fetch(sheet_id: str, tab: str) -> str:
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&headers=1&sheet={urllib.parse.quote(tab)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "EduRenew/1.0"}), timeout=20) as r:
        return r.read().decode("utf-8")


def _rows(text: str, tab: str) -> list[list[str]]:
    rows = list(csv.reader(io.StringIO(text)))
    head = next((r for r in rows if r and r[0].strip().endswith("ID")), None)
    if head is None:
        raise ValueError(f"회계 시트 '{tab}' 머리 행을 찾지 못함")
    for i, want in enumerate(HEADERS.get(tab, [])):
        got = head[i].strip() if i < len(head) else ""
        if want and got and got != want:
            raise ValueError(f"회계 시트 '{tab}' 열 구조가 바뀜: {i + 1}번째 열 '{got}' ≠ '{want}' — finance_sheet.HEADERS·COLS 확인")
    return [r for r in rows if r and ID_RE.match(r[0])]


def _rec(row: list[str], keys: list[str], pos: list) -> dict:
    out = {}
    for k, p in zip(keys, pos):
        v = (row[p] if p is not None and p < len(row) else "").strip()
        if k in MONEY:  # 스냅샷 로더(_csv)와 같게 정수로. 시트는 0을 '-'로 표시
            v = "0" if v == "-" else v.replace(",", "")
            out[k] = int(v) if v else None
        else:
            out[k] = v
    return out


def load_finance_sheet(sheet_id: str, fetch=_fetch) -> tuple[dict, list[str]]:
    """반환: (스냅샷과 같은 모양의 finance dict, 메모). fetch는 테스트에서 가짜로 바꾼다."""
    fin, skipped = {}, []
    for key, (tab, keys, pos) in COLS.items():
        recs = [_rec(r, keys, pos) for r in _rows(fetch(sheet_id, tab), tab)]
        fin[key] = recs if key == "access_policy" else [x for x in recs if x["dept"] in DEPTS]
    claims = []
    for tab, pos in CLAIM_POS.items():
        for r in _rows(fetch(sheet_id, tab), tab):
            x = _rec(r, CLAIM_KEYS, pos)
            x["kind"] = tab
            if x["dept"] in DEPTS:
                claims.append(x)
    fin["claims_payments"] = claims
    for key, need in REQUIRED_MONEY.items():
        ok = [x for x in fin[key] if all(x[k] is not None for k in need)]
        skipped += [next(iter(x.values())) for x in fin[key] if x not in ok]
        fin[key] = ok
    fin["injected"] = []
    notes = [f"회계 시트에서 바로 읽음(읽기 전용): 예산 {len(fin['budget'])} · 거래 {len(fin['transactions'])} · "
             f"정산·지급예정 {len(fin['claims_payments'])} · 권한 기준 {len(fin['access_policy'])}건"]
    if skipped:
        notes.append(f"회계 시트 금액 빈칸으로 계산에서 뺀 행: {', '.join(skipped)}")
    return fin, notes
