import copy
import uuid

import pytest

from edurenew.course_guide import render_guide
from edurenew.notion_api import NotionClient, NotionError
from edurenew.notion_sink import publish_to_notion
from edurenew.snapshot import load_config
from test_notion import BootstrapNotion, _bootstrap_module, run


@pytest.fixture
def copy_run():
    cfg = load_config()
    fake = BootstrapNotion()
    dbs = _bootstrap_module().bootstrap(cfg, "aaaaaaaabbbbccccddddeeeeeeeeeeee", NotionClient(transport=fake))
    cfg["notion"].update(sessions_db=dbs["database_id"], knowledge_db=dbs["knowledge_db"],
                         events_db=dbs["events_db"], ops_db=dbs["ops_db"], allow_write=True)
    state = run(cfg, fake)
    return cfg, fake, state


def test_guide_keeps_held_lessons_visible_without_publishing_them(copy_run):
    _, _, state = copy_run
    held = set(state["needs_review"])
    assert held
    urls = {r["EDU-ID"]: f"https://example.com/{r['EDU-ID']}" for r in state["records"]}
    guide = render_guide(state, urls)
    assert "2027 상반기 사내 AI 정기 교육 커리큘럼" in guide
    assert guide.count("확인 필요·발행 보류") == len(held)
    assert all(urls[eid] not in guide for eid in held)
    assert len(state["records"]) == 16


def test_duplicate_guide_fails_before_any_writes(copy_run):
    cfg, fake, state = copy_run
    result = publish_to_notion(cfg, state, NotionClient(transport=fake))
    guide_id = result["course_guide"]["id"]
    duplicate = copy.deepcopy(fake.pages[guide_id])
    duplicate["id"] = str(uuid.uuid4())
    fake.pages[duplicate["id"]] = duplicate
    writes = []
    def transport(method, path, body):
        if method != "GET" and not path.endswith("/query"):
            writes.append((method, path))
        return fake(method, path, body)
    with pytest.raises(NotionError, match="중복"):
        publish_to_notion(cfg, state, NotionClient(transport=transport))
    assert writes == []


def test_human_document_links_survive_republication(copy_run):
    cfg, fake, state = copy_run
    first = publish_to_notion(cfg, state, NotionClient(transport=fake))
    field = first["course_guide"]["relation_property"]
    approved = set(state["approval"]["approved"])
    pages = {p["properties"]["EDU-ID"]["rich_text"][0]["plain_text"]:p for p in fake.rows(cfg["notion"]["sessions_db"])}
    target = pages[sorted(approved)[0]]
    manual = fake.rows(cfg["notion"]["knowledge_db"])[0]["id"]
    target["properties"][field]["relation"].append({"id": manual})
    target["properties"]["검토 완료"] = {"type": "checkbox", "checkbox": True}
    second = publish_to_notion(cfg, state, NotionClient(transport=fake))
    assert not second["course_guide"]["created"]
    assert {"id": manual} in target["properties"][field]["relation"]
    assert target["properties"]["검토 완료"]["checkbox"]
    assert len([p for p in fake.rows(cfg["notion"]["knowledge_db"]) if "EduRenew 문서 ID" in p["properties"]]) == 1
