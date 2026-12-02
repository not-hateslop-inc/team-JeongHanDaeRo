"""생성물 검증 — 코드로 검사한다. 통과 못 한 항목은 1회 재생성 후에도 실패하면 '확인 필요'로 남긴다."""
from __future__ import annotations

import re

AMOUNT_RE = re.compile(r"\d{1,3}(,\d{3})+\s*원|\d+\s*만\s*원|\d{4,}\s*원")
REQUIRED = ("EDU-ID", "반기", "담당 부서", "담당자")


def validate_item(record: dict, material: str, item: dict, valid_ids: set[str], slots: list[str]) -> list[str]:
    errs = []
    if "설계 보류: 기술·학습 설계 근거 미확보" in material:
        errs.append("기술·학습 설계 근거 미확보: 정규 교재로 채택 불가")
    for k in REQUIRED:
        if not record.get(k):
            errs.append(f"필수 속성 누락: {k} (교육부 작성 규칙)")
    if AMOUNT_RE.search(material):
        errs.append("교육 자료에 금액이 들어감 — 재무 기록 ID만 남겨야 함")
    for ref in record.get("이전 버전", []) + record.get("선수 세션", []):
        if ref not in valid_ids:
            errs.append(f"존재하지 않는 세션 참조: {ref}")
    agent = item.get("is_agent", "Agent" in item["families"])
    if agent and "OPS-035" not in material:
        errs.append("Agent 실습 자료에 OPS-035 안전장치 체크리스트 없음")
    if not agent and "## 실습 안전장치 (OPS-035)\n" in material:
        errs.append("Agent가 아닌 회차에 Agent용 OPS-035 전체 체크리스트가 붙음")
    for w in ("준비 중", "틀만", "작성 예정"):
        if w in material.split("## 변경 이력")[0]:
            errs.append(f"원문 초안 문구 누출: '{w}'")
    if (not item.get("source") or item.get("action") == "신규") and "이전 버전 재사용" in material:
        errs.append("신규 회차인데 '이전 버전 재사용' 문구")
    m = re.search(r"## 구성 \(총 (\d+)분\)(.*?)\n## ", material, re.S)
    if not m:
        errs.append("구성·시간 배분 표 없음")
    elif sum(int(x) for x in re.findall(r"\| (\d+)분 \|", m.group(2))) != int(m.group(1)):
        errs.append("시간 배분 합계가 총 시간과 다름")
    if record.get("교육일") and record["교육일"] not in slots:
        errs.append(f"교육일 {record['교육일']}이 정기 교육 슬롯이 아님")
    if not record.get("교육일"):
        errs.append("슬롯 미배치")
    if re.search(r"(sk-[A-Za-z0-9]{10,}|api[_-]?key\s*=\s*['\"][^'\"]+)", material, re.I):
        errs.append("자료에 키 값처럼 보이는 문자열")
    return errs


def validate_order(items: list[dict]) -> list[str]:
    """선수 회차가 뒤에 배치되면 오류(이전 버전 ID 기준)."""
    pos = {}
    for i, it in enumerate(items):
        for sid in [it["source"]] + it.get("merged", []):
            if sid:
                pos[sid] = i
    errs = []
    for i, it in enumerate(items):
        for p in it.get("pre", []):
            if p in pos and pos[p] > i:
                errs.append(f"{it['new_id']}: 선수 회차 {p}가 뒤에 배치됨")
    return errs
