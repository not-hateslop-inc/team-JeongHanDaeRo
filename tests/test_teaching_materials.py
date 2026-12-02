import copy
import json

import pytest

from edurenew.materials import _llm_body, _evidence
from edurenew.notion_api import md_to_blocks, plain
from edurenew.snapshot import load_config, load_snapshot


def valid_body():
    return {"why": "기존 흐름을 직접 옮기며 상태와 종료 조건을 이해합니다.", "why_quote_id": "quote-1",
            "goals": [{"goal": g, "from_change": None} for g in ["상태를 설명한다", "중단 조건을 붙인다", "Trace를 확인한다"]],
            "preparation": ["이전 Agent Loop와 실행 기록을 준비한다"],
            "concepts": [{"title": t, "explanation": "상태와 노드를 연결해 실행 흐름을 표현합니다. " * 8,
                          "example": "메시지가 노드를 지나며 바뀌는 과정을 비교합니다. " * 4, "source_quote_id": "quote-1"} for t in ["상태", "종료", "승인"]],
            "labs": [{"title": "흐름 옮기기", "steps": [step * 5 for step in ["기존 루프를 읽는다", "노드를 연결한다", "동일 입력의 기록을 비교한다"]],
                      "expected": "Tool 호출과 종료 순서가 드러난다. " * 5, "check": "Trace 순서를 확인한다. " * 5, "troubleshooting": "종료 엣지와 단계 제한을 점검한다. " * 5,
                      "source_quote_id": "quote-1", "code_id": "none"} for _ in range(2)],
            "parts": {f"part_{i}": "코드 흐름을 비교하고 종료 기록을 확인한다. " * 3 for i in range(len(load_config()["materials"]["schedule"]))},
            "assignment": "기존 루프와 그래프의 종료 기록을 비교합니다.", "submission": ["비교표와 실행 기록"], "pass_criteria": ["종료 사유와 Tool 호출 순서가 나타난다"]}


@pytest.mark.parametrize("mutation", ["missing_lab", "bad_quote", "invented_code", "time", "shape", "change_index", "invented_threshold"])
def test_incomplete_or_unverified_material_is_rejected(mutation):
    body = valid_body()
    if mutation == "missing_lab": body["labs"] = []
    if mutation == "bad_quote": body["concepts"][0]["source_quote_id"] = "존재하지 않는 ID"
    if mutation == "invented_code": body["labs"][0]["code"] = "unverified()"
    if mutation == "time": del body["parts"]["part_0"]
    if mutation == "shape": body["labs"] = {"wrong": True}
    if mutation == "change_index": body["goals"][0]["from_change"] = 999
    if mutation == "invented_threshold": body["pass_criteria"] = ["검색 성공률 80% 이상"]
    class Fake:
        online = True
        def complete(self, *args, **kwargs): return json.dumps(body)
    record = {"세션명": "Agent", "난이도": "기본", "주제 계열": ["Agent"], "이전 버전": []}
    result, _ = _llm_body(Fake(), {"action": "유지", "changes": []}, record, "원문 근거", None)
    assert result is None


def test_original_lesson_and_related_teaching_documents_enter_evidence():
    cfg = load_config()
    snap = load_snapshot(cfg)
    snap.context["EDU-2026-H2-08"] = "## 왜 이 세션\n배경\n## 핵심 개념\n상태를 노드에 전달한다\n## 실습\n원문 코드의 확인 지점"
    evidence = _evidence(snap, {"source": "EDU-2026-H2-08"}, None, [], cfg)
    assert "원문 코드의 확인 지점" in evidence
    assert "과제 안내문: Agent Loop를 LangGraph로" in evidence


def test_selected_code_is_copied_from_source_and_time_is_assigned_by_code():
    body = valid_body()
    body["labs"][0]["code_id"] = "code-1"
    class Fake:
        online = True
        def complete(self, *args, **kwargs):
            assert kwargs["response_schema"]["properties"]["labs"]["items"]["properties"]["code_id"]["enum"] == ["none", "code-1"]
            return json.dumps(body)
    record = {"세션명": "Agent", "난이도": "기본", "주제 계열": ["Agent"], "이전 버전": []}
    result, _ = _llm_body(Fake(), {"action": "유지", "changes": []}, record, "원문 근거\n```python\nprint('source')\n```", None)
    assert result["labs"][0]["code"] == "print('source')"
    assert sum(p["minutes"] for p in result["parts"]) == 120


def test_native_blocks_preserve_table_code_links_and_checklist():
    blocks = md_to_blocks("| 회차 | 자료 |\n| --- | --- |\n| 1 | [본문](https://example.com/lesson) |\n\n```python\n# 코드 주석\nprint('a|b')\n```\n- [x] 준비\n1. 실행\n<details>\n<summary>변경 이력</summary>\n- **교체** 사항\n</details>")
    assert [b["type"] for b in blocks] == ["table", "code", "to_do", "numbered_list_item", "toggle"]
    table = blocks[0]["table"]
    assert table["table_width"] == 2 and table["has_column_header"]
    assert table["children"][1]["table_row"]["cells"][1][0]["text"]["link"]["url"] == "https://example.com/lesson"
    assert plain(blocks[1]["code"]["rich_text"]) == "# 코드 주석\nprint('a|b')"
    assert blocks[2]["to_do"]["checked"]
    assert blocks[-1]["toggle"]["children"][0]["bulleted_list_item"]["rich_text"][0]["annotations"]["bold"]


def test_section_icons_are_repeatable_without_changing_code_or_time_headings():
    from edurenew.presentation import decorate_headings
    cfg = load_config()
    source = "## 학습 목표\n1. 실행 흐름을 확인한다\n## 구성 (총 120분)\n```python\n## 학습 목표\nprint('source')\n```\n"
    actual = decorate_headings(source, cfg)
    assert "## 학습 목표 🎯" in actual
    assert "```python\n## 학습 목표\nprint('source')\n```" in actual
    assert "## 구성 (총 120분)" in actual
    assert decorate_headings(actual, cfg) == actual
