"""회계 시트 바로 읽기 — 시트 머리 모양(제목·관리 정보 행, 병합으로 빈 머리 칸)을 흉내 낸 합성 CSV로 열 맞춤을 검증(네트워크 없음)."""
from edurenew.finance_sheet import load_finance_sheet

HEAD = '"{t}","",""\n"관리 부서","재무·회계부","관리 담당자"\n'
SHEETS = {
    "예산": HEAD.format(t="예산") + '"예산 ID","반기","사용 부서"\n'
            '"BUD-1","2026-H1","교육·지식관리부","김헤슬","API·클라우드비","600,000","근거","노헤슬","2026-01-01","500,000","-","100,000","100,000"\n'
            '"BUD-2","2026-H1","재무·회계부","이헤슬","기타","1","","","","1","0","0","0"\n',
    "거래내역": HEAD.format(t="거래내역") + '"거래 ID","","반기"\n'
              '"TXN-1","2026-03-31","2026-H1","출금","150,000","개발 도구비","3월 교육 실습 API 사용료","교육·지식관리부","김헤슬","공급사","BUD-1","","","직접 지급","PAY-1",""\n',
    "권한기준": HEAD.format(t="권한기준") + '"규칙 ID"\n"POL-003","열람","김헤슬","교육 기록","교육·지식관리부","조회","항상","처리","1"\n',
    "정산요청": HEAD.format(t="정산요청") + '"정산 ID"\n'
              '"CLM-1","2026-05-20","2026-05-21","운영·기획부","박헤슬","워크숍","행사 운영비","90,000","90,000","BUD-1","EVT-011","영수증","","지급 완료","이헤슬","노헤슬","","","","TXN-9",""\n',
    "지급예정": HEAD.format(t="지급예정") + '"지급예정 ID"\n'
              '"PAY-1","2026-03-30","2026-03-31","교육·지식관리부","김헤슬","공급사-001","API 사용료","API·클라우드비","150,000","150,000","BUD-1","","","청구서","DOC-1","지급 완료","이헤슬","노헤슬","","","TXN-1",""\n',
}


def test_sheet_columns_map_to_snapshot_shape():
    fin, notes = load_finance_sheet("x", fetch=lambda sid, tab: SHEETS[tab])
    b = fin["budget"]
    assert [x["budget_id"] for x in b] == ["BUD-1"]                          # 재무 내부 행은 제외
    assert b[0]["planned"] == 600000 and b[0]["approved_unpaid"] == 0          # 쉼표·'-' → 정수
    t = fin["transactions"][0]
    assert t["amount"] == 150000 and t["category"] == "개발 도구비" and t["source_id"] == "PAY-1"
    c = {x["id"]: x for x in fin["claims_payments"]}
    assert c["CLM-1"]["kind"] == "정산요청" and c["CLM-1"]["approver"] == "노헤슬" and c["CLM-1"]["txn_id"] == "TXN-9"
    assert c["PAY-1"]["kind"] == "지급예정" and c["PAY-1"]["evidence_ref"] == "DOC-1" and c["PAY-1"]["txn_id"] == "TXN-1"
    assert fin["access_policy"][0]["priority"] == "1" and "회계 시트" in notes[0]


def test_sheet_column_change_stops_and_blank_amount_is_skipped():
    import pytest
    moved = dict(SHEETS, 거래내역=SHEETS["거래내역"].replace('"거래 ID","","반기"', '"거래 ID","","분류"'))
    with pytest.raises(ValueError, match="열 구조"):                      # 열이 밀리면 조용히 틀리지 않고 멈춤
        load_finance_sheet("x", fetch=lambda sid, tab: moved[tab])
    blank = dict(SHEETS, 거래내역=SHEETS["거래내역"].replace('"150,000"', '""'))
    fin, notes = load_finance_sheet("x", fetch=lambda sid, tab: blank[tab])
    assert fin["transactions"] == [] and "TXN-1" in notes[-1]              # 금액 빈칸은 계산에서 빼고 메모
