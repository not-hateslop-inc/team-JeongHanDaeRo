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
    c["notion"].update({"sessions_db": "https://www.notion.so/ws/Sessions-11111111222233334444555555555555", "allow_write": False, **kw})  # 쓰기는 테스트가 직접 켬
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


class BootstrapNotion:
    """빈 워크스페이스 흉내: DB 여러 개와 페이지 생성/수정을 기억하고 조회에 돌려준다."""
    def __init__(self):
        self.schemas, self.pages, self.blocks, self.comments, self.first_db = {}, {}, {}, {}, None

    def rows(self, db):
        return [p for p in self.pages.values() if p["db"] == db]

    def __call__(self, method, path, body):
        import uuid
        parts = path.split("?")[0].split("/")
        if path == "/databases" and method == "POST":
            db = str(uuid.uuid4())
            self.schemas[db] = dict(body["properties"])
            self.first_db = self.first_db or db
            return {"id": db, "url": "https://www.notion.so/x"}
        if parts[1] == "databases" and len(parts) == 3:
            if method == "PATCH":
                self.schemas[parts[2]].update(body["properties"])
                return {}
            return {"properties": {k: {"type": next(iter(v)), **v} for k, v in self.schemas[parts[2]].items()}}
        if path.endswith("/query"):
            return {"results": self.rows(parts[2]), "has_more": False}
        if path == "/pages" and method == "POST":
            pid = str(uuid.uuid4())
            self.pages[pid] = {"id": pid, "db": body["parent"]["database_id"], "properties": {}}
            self.blocks[pid] = [{"id": str(uuid.uuid4()), "has_children": False, **b} for b in body["children"]]
            path, method, parts = f"/pages/{pid}", "PATCH", ["", "pages", pid]
        if parts[1] == "pages" and method == "PATCH":
            page = self.pages[parts[2]]
            for k, v in body["properties"].items():
                t = next(iter(self.schemas[page["db"]][k]))
                val = v[t]
                if t in ("title", "rich_text"):
                    val = [{**x, "plain_text": x["text"]["content"]} for x in val]
                page["properties"][k] = {"type": t, t: val}
            return {"id": parts[2]}
        if parts[1] == "comments":
            if method == "GET":
                return {"results": [{"rich_text": t} for t in self.comments.get(path.split("block_id=")[1], [])]}
            self.comments.setdefault(body["parent"]["page_id"], []).append(
                [{**x, "plain_text": x["text"]["content"]} for x in body["rich_text"]])
            return {}
        if parts[1] == "blocks" and method == "DELETE":
            return {}
        if parts[1] == "blocks" and method == "PATCH":
            self.blocks.setdefault(parts[2], []).extend(body["children"])
            return {}
        if parts[1] == "blocks" and method == "GET":
            return {"results": self.blocks.get(parts[2], []), "has_more": False}
        raise AssertionError(f"예상 밖 호출 {method} {path}")


def _bootstrap_module():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("notion_bootstrap", Path(__file__).resolve().parents[1] / "tools" / "notion_bootstrap.py")
    nb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nb)
    return nb


def test_bootstrap_copy_round_trips_to_snapshot():
    import json
    from pathlib import Path
    nb = _bootstrap_module()
    fake = BootstrapNotion()
    r = nb.bootstrap(CFG, "https://www.notion.so/ws/Mine-aaaaaaaabbbbccccddddeeeeeeeeeeee", NotionClient(transport=fake))
    assert r["pages"] == 49 and r["relations"] > 0
    c = ncfg(sessions_db=r["database_id"])
    sessions, ctx, _ = load_from_notion(c, NotionClient(transport=fake))
    snap = json.loads((Path(__file__).resolve().parents[1] / "data/snapshot/sessions.json").read_text(encoding="utf-8"))["sessions"]
    drop = ("notion_page_id", "notion_url")
    norm = lambda s: {k: (sorted(v) if isinstance(v, list) else (v or None)) for k, v in s.items() if k not in drop}
    assert [norm(s) for s in sessions] == [norm(s) for s in sorted(snap, key=lambda x: x["edu_id"])]  # relation 포함 동일
    assert ctx and all(k in ctx for k in ("EDU-2025-H2-01",))
    with pytest.raises(NotionError):   # 해커톤 원본 아래에는 만들지 않음
        nb.bootstrap(CFG, "42375c7c556281e5bed0e853c0abf636", NotionClient(transport=BootstrapNotion()))


def test_demo_flow_on_bootstrapped_copy():
    """시연 흐름: 사본 생성 → run --source notion(판정 = 스냅샷) → --publish-notion 두 번(멱등)."""
    fake = BootstrapNotion()
    r = _bootstrap_module().bootstrap(CFG, "aaaaaaaabbbbccccddddeeeeeeeeeeee", NotionClient(transport=fake))
    c = ncfg(sessions_db=r["database_id"], events_db=r["events_db"], ops_db=r["ops_db"], allow_write=True)
    snap_n = load_snapshot(c, source="notion", notion_client=NotionClient(transport=fake))
    snap_s = load_snapshot(CFG)
    assert snap_n.events == snap_s.events and snap_n.next_events == snap_s.next_events   # 운영 행사 왕복
    assert snap_n.ops_rules["rules"] == snap_s.ops_rules["rules"]                         # 운영 문서(기준 목록 포함) 왕복
    st = run(c, fake)
    base = {x["edu_id"]: x["action"] for x in G.scoring.score_all(CFG, load_snapshot(CFG))}
    assert {x["edu_id"]: x["action"] for x in st["scores"]} == base
    r1 = publish_to_notion(c, st, NotionClient(transport=fake))
    assert len(r1["created"]) == len(st["approval"]["approved"]) > 0 and r1["comments"]
    r2 = publish_to_notion(c, st, NotionClient(transport=fake))
    assert r2["created"] == [] and r2["comments"] == []
    rows = fake.rows(r["database_id"])
    eid = lambda p: p["properties"]["EDU-ID"]["rich_text"][0]["plain_text"]
    draft = next(p for p in rows if eid(p) == r1["created"][0])
    assert draft["properties"]["상태"]["select"]["name"]   # select 상태 속성에도 값이 들어감
    # 세 부서 연결: H2-03은 OPS-035가 지목한 회차 → 근거 운영 문서 relation, 행사 relation이 붙음
    h203 = next(p for p in rows if eid(p) == "EDU-2026-H2-03")["properties"]
    ops_ids = {fake.pages[x["id"]]["properties"]["OPS-ID"]["rich_text"][0]["plain_text"] for x in h203["근거 운영 문서"]["relation"]}
    assert "OPS-035" in ops_ids and h203["관련 행사"]["relation"]
    assert r1["linked"] and r2["linked"] == r1["linked"]   # 다시 써도 같은 값(멱등)


def test_load_ops_keeps_snapshot_values_when_notion_is_sparse():
    """노션 행에 속성·본문이 없으면 스냅샷 값을 지운다 → 리뷰 A1 회귀."""
    import json
    from pathlib import Path
    from edurenew.notion_ops import load_ops
    snap = Path(__file__).resolve().parents[1] / "data/snapshot"
    ev, ops = json.loads((snap / "events.json").read_text()), json.loads((snap / "ops_rules.json").read_text())
    t = lambda v: {"type": "rich_text", "rich_text": [{"plain_text": v, "text": {"content": v}}]}
    pages = {"o": [{"id": "p1", "properties": {"OPS-ID": t("OPS-035")}}], "e": [{"id": "p2", "properties": {"EVT-ID": t("EVT-003")}}]}
    def transport(method, path, body):
        if path.endswith("/query"):
            return {"results": pages[path.split("/")[2]], "has_more": False}
        return {"results": [], "has_more": False}   # 본문 없음
    c = copy.deepcopy(CFG)
    c["notion"].update({"ops_db": "o", "events_db": "e"})
    events, _, rules, _ = load_ops(c, NotionClient(transport=transport), ev, ops)
    before = next(e for e in ev["events"] if e["evt_id"] == "EVT-003")
    after = next(e for e in events if e["evt_id"] == "EVT-003")
    assert after["date"] == before["date"] and after["ops_docs"] == before["ops_docs"]
    r35 = next(r for r in rules["rules"] if r["ops_id"] == "OPS-035")
    assert r35["criteria"] == ops["rules"][0]["criteria"] and r35["written"] == ops["rules"][0]["written"]
