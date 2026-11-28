"""노션 연동 테스트 — 가짜 노션(tests/fake_notion.py)으로 토큰·네트워크 없이 읽기·쓰기를 검증."""
import copy

import pytest
from langgraph.types import Command

from edurenew import graph as G
from edurenew.notion_api import NotionClient, NotionError, md_to_blocks, notion_id
from edurenew.notion_sink import publish_to_notion
from edurenew.notion_source import load_from_notion
from edurenew.snapshot import load_config, load_snapshot
from fake_notion import FakeNotion

CFG = load_config()


def ncfg(**kw):
    c = copy.deepcopy(CFG)
    c["notion"].update({"sessions_db": "https://www.notion.so/ws/Sessions-11111111222233334444555555555555", **kw})
    return c


def run(cfg, fake, approve="all"):
    G._notion_clients["fake"] = NotionClient(transport=fake)
    g = G.build_graph()
    conf = {"configurable": {"thread_id": f"n-{id(fake)}"}, "recursion_limit": 30}
    g.invoke({"cfg": cfg, "user": "김헤슬", "source": "notion", "notion_client_key": "fake"}, conf)
    g.invoke(Command(resume={"approve": approve}), conf)
    return g.get_state(conf).values


def test_notion_read_matches_snapshot_records():
    sessions, ctx, notes = load_from_notion(ncfg(), NotionClient(transport=FakeNotion()))
    snap = {s["edu_id"]: s for s in load_snapshot(CFG).sessions}
    assert len(sessions) == 49 and "본문 49건" in notes[0]
    for s in sessions:
        o = snap[s["edu_id"]]
        for k in ("title", "half", "date", "status", "families", "repo", "prev", "next", "pre", "post", "has_assignment", "related_docs"):
            assert s[k] == o[k] or (not s[k] and not o[k]), (s["edu_id"], k)


def test_notion_mode_gives_same_verdicts_as_snapshot():
    st = run(ncfg(), FakeNotion())
    base = {r["edu_id"]: r["action"] for r in G.scoring.score_all(CFG, load_snapshot(CFG))}
    assert {r["edu_id"]: r["action"] for r in st["scores"]} == base
    assert st["grade"]["grade"] == "B"


def test_edit_in_notion_changes_verdict():
    # 노션 사본에서 H2-08 본문의 실습 저장소를 OPS-035를 지키는 저장소로 바꾸면 '수정' 판정이 풀린다
    st = run(ncfg(), FakeNotion(edits={"EDU-2026-H2-08": {"repo": "edu-2026h2-agent-loop"}}))
    assert {r["edu_id"]: r["action"] for r in st["scores"]}["EDU-2026-H2-08"] != "수정"


def test_publish_writes_only_approved_and_is_idempotent():
    fake = FakeNotion()
    st = run(ncfg(allow_write=True), fake)
    c = ncfg(allow_write=True)
    r1 = publish_to_notion(c, st, NotionClient(transport=fake))
    assert len(r1["created"]) == len(st["approval"]["approved"]) > 0 and r1["comments"]
    r2 = publish_to_notion(c, st, NotionClient(transport=fake))
    assert r2["created"] == [] and len(r2["updated"]) == len(r1["created"]) and r2["comments"] == []
    # 다시 읽어도 우리가 쓴 2027 초안 행은 입력 세션에 섞이지 않는다
    sessions, _, _ = load_from_notion(c, NotionClient(transport=fake))
    assert len(sessions) == 49


def test_publish_guards():
    fake = FakeNotion()
    st = run(ncfg(), fake)
    with pytest.raises(NotionError, match="allow_write"):
        publish_to_notion(ncfg(), st, NotionClient(transport=fake))
    with pytest.raises(NotionError, match="원본"):
        publish_to_notion(ncfg(allow_write=True, target_db="42375c7c556281e5bed0e853c0abf636"), st, NotionClient(transport=fake))
    none = run(ncfg(allow_write=True), FakeNotion(), approve=[])
    assert "승인 0건" in publish_to_notion(ncfg(allow_write=True), none, NotionClient(transport=fake))["skipped"]


def test_ids_and_blocks():
    assert notion_id("https://www.notion.so/ws/Title-28fee27fd9128039b3f8f47cb7ade7cb?v=abc") == "28fee27f-d912-8039-b3f8-f47cb7ade7cb"
    b = md_to_blocks("# 제목\n| a | b |\n| --- | --- |\n- [ ] 체크\n- 항목\n" + "가" * 4000)
    assert [x["type"] for x in b] == ["heading_1", "paragraph", "to_do", "bulleted_list_item", "paragraph"]
    assert all(len(t["text"]["content"]) <= 1900 for t in b[-1]["paragraph"]["rich_text"])
