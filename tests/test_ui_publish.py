"""화면 발행 연결. 외부 Notion에는 쓰지 않고 가짜 응답만 사용한다."""
import copy
from pathlib import Path

import pytest
from langgraph.types import Command

from edurenew import graph as G
from edurenew import ui_publish
from edurenew.notion_api import NotionClient, NotionError
from edurenew.snapshot import load_config
from fake_notion import SeparatedNotion


@pytest.fixture
def pending_graph():
    fake = SeparatedNotion()
    cfg = copy.deepcopy(load_config())
    cfg["notion"].update(sessions_db=fake.db_id, target_db="", events_db="", ops_db="", knowledge_db="", allow_write=False)
    cfg["notion"]["publish"] = {"sessions_db": fake.target.db_id}
    G._notion_clients["ui-test"] = NotionClient(transport=fake)
    graph = G.build_graph()
    conf = {"configurable": {"thread_id": f"ui-{id(fake)}"}, "recursion_limit": 30}
    result = graph.invoke({"cfg": cfg, "user": "김헤슬", "source": "notion", "notion_client_key": "ui-test"}, conf)
    return graph, conf, result, fake


def approve(pending_graph):
    graph, conf, _, fake = pending_graph
    graph.invoke(Command(resume={"approve": "all"}), conf)
    return graph.get_state(conf).values, fake


def test_publish_uses_frozen_copy_and_does_not_enable_writes_in_state(pending_graph, tmp_path):
    state, fake = approve(pending_graph)
    result = ui_publish.save_approved(state, to_notion=True, out_root=tmp_path, client=NotionClient(transport=fake))
    assert result["error"] is None and result["notion"]["created"]
    assert result["notion"]["verdict_count"] == 49
    assert not state["cfg"]["notion"]["allow_write"]
    assert (Path(result["local_dir"]) / "notion_publish.json").exists()


@pytest.mark.parametrize("problem", ["snapshot", "original", "unapproved", "unauthorized"])
def test_publish_rejects_invalid_requests_before_any_writes(pending_graph, tmp_path, problem):
    state, fake = approve(pending_graph)
    if problem == "snapshot":
        state["source"] = "snapshot"
    elif problem == "original":
        state["cfg"]["notion"]["original_ids"] = [fake.target.db_id]
    elif problem == "unapproved":
        state["approval"]["approved"] = []
    else:
        state["user"] = "이헤슬"
    with pytest.raises(NotionError):
        ui_publish.save_approved(state, to_notion=True, out_root=tmp_path, client=NotionClient(transport=fake))
    assert not fake.writes and not list(tmp_path.iterdir())


def test_failure_preserves_local_result_and_approval_for_retry(pending_graph, tmp_path, monkeypatch):
    state, fake = approve(pending_graph)
    original_approval = copy.deepcopy(state["approval"])
    real_publish = ui_publish.publish_to_notion

    def failed(*args, **kwargs):
        raise RuntimeError("sensitive-service-response")

    monkeypatch.setattr(ui_publish, "publish_to_notion", failed)
    first = ui_publish.save_approved(state, to_notion=True, out_root=tmp_path)
    assert first["error"] and first["notion"] is None
    assert state["approval"] == original_approval
    assert (Path(first["local_dir"]) / "scores.json").exists()
    assert "sensitive-service-response" not in (Path(first["local_dir"]) / "notion_publish.json").read_text(encoding="utf-8")
    monkeypatch.setattr(ui_publish, "publish_to_notion", real_publish)
    second = ui_publish.save_approved(state, to_notion=True, out_root=tmp_path, client=NotionClient(transport=fake))
    third = ui_publish.save_approved(state, to_notion=True, out_root=tmp_path, client=NotionClient(transport=fake))
    assert second["error"] is None and second["notion"]["created"]
    assert third["notion"]["created"] == [] and third["notion"]["comments"] == []


def test_local_save_does_not_call_notion(pending_graph, tmp_path, monkeypatch):
    state, _ = approve(pending_graph)
    monkeypatch.setattr(ui_publish, "publish_to_notion", lambda *a, **k: pytest.fail("노션 호출 금지"))
    result = ui_publish.save_approved(state, to_notion=False, out_root=tmp_path)
    assert result["notion"] is None and result["error"] is None


def test_separate_publish_blocks_relations_back_to_input_before_writing(pending_graph, tmp_path):
    from edurenew.notion_sink import publish_to_notion
    state, fake = approve(pending_graph)
    fake.target.extra_schema["읽기용에 잘못 연결"] = {"type": "relation", "relation": {"database_id": fake.db_id}}
    cfg = copy.deepcopy(state["cfg"])
    cfg["notion"]["allow_write"] = True
    with pytest.raises(NotionError, match="relation"):
        publish_to_notion(cfg, state, NotionClient(transport=fake))
    assert not fake.writes


@pytest.mark.parametrize("value,expected", [
    ("edu-2027h1-agent", "https://github.com/not-hateslop-inc/edu-2027h1-agent"),
    ("https://github.com/another-org/agent", "https://github.com/another-org/agent"),
])
def test_publish_converts_repo_name_for_notion_url_property(value, expected):
    from edurenew.notion_sink import _props_for
    from edurenew.notion_source import DEFAULT_MAP

    rec = {"EDU-ID": "EDU-2027-H1-01", "세션명": "테스트", "반기": "2027 상반기", "교육일": "2027-03-04",
           "난이도": "입문", "상태": "초안", "주제 계열": [], "실습 저장소": value,
           "담당자": "김헤슬", "담당 부서": "교육·지식관리부"}
    props = _props_for(rec, {"세션명": {"type": "title"}, "실습 저장소": {"type": "url"}}, DEFAULT_MAP)
    assert props["실습 저장소"]["url"] == expected


def test_streamlit_button_publishes_to_fake_notion_and_offers_retry(pending_graph, tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    graph, conf, result, fake = pending_graph
    native_local = ui_publish.publish
    native_notion = ui_publish.publish_to_notion
    monkeypatch.setattr(ui_publish, "publish", lambda state, out_root=None: native_local(state, tmp_path))
    calls = []

    def fake_notion(cfg, state, client=None):
        calls.append(cfg["notion"]["sessions_db"])
        if len(calls) == 1:
            raise RuntimeError("temporary failure")
        return native_notion(cfg, state, NotionClient(transport=fake))

    monkeypatch.setattr(ui_publish, "publish_to_notion", fake_notion)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
    app.session_state["graph"] = graph
    app.session_state["conf"] = conf
    app.session_state["pending"] = result["__interrupt__"]
    app.run()
    assert not app.exception
    assert any(fake.target.db_id.replace("-", "") in entry.value for entry in app.markdown)
    next(b for b in app.button if b.label == "전체 승인하고 노션에 발행").click().run()
    assert not app.exception
    assert any("일부 항목" in e.value for e in app.error)
    assert not any("노션 사본 발행 완료" in e.value for e in app.success)
    next(b for b in app.button if b.label == "승인된 결과를 노션에 발행·재시도").click().run()
    assert not app.exception
    assert any("노션 사본 발행 완료" in e.value for e in app.success)
    assert calls == [fake.db_id, fake.db_id]
    assert fake.writes


def test_publish_also_syncs_calendar_copy_when_configured(pending_graph, tmp_path, monkeypatch):
    from edurenew.gcal import GCalClient
    from test_gcal import FakeCal
    state, fake = approve(pending_graph)
    monkeypatch.setenv("GCAL_COPY_ID", "copy@group.calendar.google.com")
    cal = FakeCal()
    result = ui_publish.save_approved(state, to_notion=True, out_root=tmp_path, client=NotionClient(transport=fake),
                                      calendar_client=GCalClient(transport=cal))
    assert result["error"] is None
    assert sorted(result["calendar"]["upserted"]) == sorted(state["approval"]["approved"])
    assert all(k.startswith("edurenew-EDU-2027") for k in cal.events)
