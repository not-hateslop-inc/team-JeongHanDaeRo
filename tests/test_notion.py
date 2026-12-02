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
    c["notion"].update({"sessions_db": "https://www.notion.so/ws/Sessions-11111111222233334444555555555555", "allow_write": False,
                        "events_db": "", "ops_db": "", "knowledge_db": "", **kw})  # 가짜 DB만 지정한다.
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


@pytest.mark.parametrize("property_type", ["url", "rich_text"])
def test_github_urls_preserve_repo_evidence_and_ops_gate(property_type):
    """원본 속성이 URL이어도 정상 링크를 감점하거나 OPS-035 검사를 건너뛰지 않는다."""
    fake = FakeNotion()
    for page in fake.pages.values():
        prop = page["properties"]["실습 저장소"]
        name = "".join(t["plain_text"] for t in prop["rich_text"])
        value = f"https://github.com/not-hateslop-inc/{name}.git/?tab=readme#top" if name else None
        page["properties"]["실습 저장소"] = (
            {"type": "url", "url": value} if property_type == "url" else
            {"type": "rich_text", "rich_text": [{"type": "text", "text": {"content": value}, "plain_text": value}] if value else []}
        )
    state = run(ncfg(), fake)
    base = {r["edu_id"]: r for r in G.scoring.score_all(CFG, load_snapshot(CFG))}
    for result in state["scores"]:
        expected = base[result["edu_id"]]
        assert result["repo"] == expected["repo"]
        assert result["dims"] == expected["dims"]
        assert result["gates"] == expected["gates"]
        assert result["action"] == expected["action"]
    by_id = {r["edu_id"]: r for r in state["scores"]}
    assert by_id["EDU-2026-H2-03"]["action"] == "유지"
    assert "타임아웃" in by_id["EDU-2026-H2-11"]["gates"]["ops035"]["missing"]
    assert not fake.writes


@pytest.mark.parametrize("repo", [
    "https://github.com/another-org/edu-2026h2-agent-loop",
    "https://github.com.example.org/not-hateslop-inc/edu-2026h2-agent-loop",
    "https://gitlab.com/not-hateslop-inc/edu-2026h2-agent-loop",
    "https://github.com/not-hateslop-inc/edu-unknown",
])
def test_other_or_unknown_repositories_do_not_match_by_basename(repo):
    sessions, _, _ = load_from_notion(ncfg(), NotionClient(transport=FakeNotion(edits={"EDU-2026-H2-03": {"repo": repo}})))
    snap = load_snapshot(CFG)
    snap.sessions = sessions
    result = next(r for r in G.scoring.score_all(CFG, snap) if r["edu_id"] == "EDU-2026-H2-03")
    assert result["gates"]["ops035"] is None
    assert result["dims"]["D2"] == 1.0
    assert result["why"]["D4"]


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
    with pytest.raises(NotionError, match="원본"):
        publish_to_notion(ncfg(allow_write=True, sessions_db="42375c7c556281e5bed0e853c0abf636",
                              target_db="11111111222233334444555555555555"), st, NotionClient(transport=fake))
    none = run(ncfg(allow_write=True), FakeNotion(), approve=[])
    fresh = FakeNotion()
    assert "승인 0건" in publish_to_notion(ncfg(allow_write=True), none, NotionClient(transport=fresh))["skipped"]
    assert not fresh.writes and not fresh.extra_schema


def test_ids_and_blocks():
    assert notion_id("https://www.notion.so/ws/Title-28fee27fd9128039b3f8f47cb7ade7cb?v=abc") == "28fee27f-d912-8039-b3f8-f47cb7ade7cb"
    b = md_to_blocks("# 제목\n| a | b |\n| --- | --- |\n- [ ] 체크\n- 항목\n" + "가" * 4000)
    assert [x["type"] for x in b] == ["heading_1", "table", "to_do", "bulleted_list_item", "paragraph"]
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
            for pid, blocks in self.blocks.items():
                self.blocks[pid] = [b for b in blocks if b["id"] != parts[2]]
            return {}
        if parts[1] == "blocks" and method == "PATCH":
            self.blocks.setdefault(parts[2], []).extend(
                {"id": str(uuid.uuid4()), "has_children": False, **b} for b in body["children"])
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
    c = ncfg(sessions_db=r["database_id"], events_db=r["events_db"], ops_db=r["ops_db"], knowledge_db=r["knowledge_db"],
             allow_write=True)
    snap_n = load_snapshot(c, source="notion", notion_client=NotionClient(transport=fake))
    snap_s = load_snapshot(CFG)
    key = lambda d: (d["notion_page_id"], d["문서명"], d["문서 유형"], tuple(d["sessions"]))
    assert len(snap_n.docs) == 54 and sorted(map(key, snap_n.docs)) == sorted(map(key, snap_s.docs))   # 교육·지식 문서 왕복
    assert snap_n.events == snap_s.events and snap_n.next_events == snap_s.next_events   # 운영 행사 왕복
    assert snap_n.ops_rules["rules"] == snap_s.ops_rules["rules"]                         # 운영 문서(기준 목록 포함) 왕복
    st = run(c, fake)
    base = {x["edu_id"]: x["action"] for x in G.scoring.score_all(CFG, load_snapshot(CFG))}
    assert {x["edu_id"]: x["action"] for x in st["scores"]} == base
    r1 = publish_to_notion(c, st, NotionClient(transport=fake))
    assert len(r1["created"]) == len(st["approval"]["approved"]) > 0 and r1["comments"]
    r2 = publish_to_notion(c, st, NotionClient(transport=fake))
    assert r2["created"] == [] and r2["comments"] == []
    assert r1["course_guide"]["created"] and not r2["course_guide"]["created"]
    assert r1["course_guide"]["id"] == r2["course_guide"]["id"]
    assert len(fake.rows(r["knowledge_db"])) == 55
    guide = fake.pages[r1["course_guide"]["id"]]
    assert len(guide["properties"]["관련 세션"]["relation"]) == len(st["approval"]["approved"])
    assert any(b["type"] == "table" for b in fake.blocks[guide["id"]])
    rows = fake.rows(r["database_id"])
    eid = lambda p: p["properties"]["EDU-ID"]["rich_text"][0]["plain_text"]
    draft = next(p for p in rows if eid(p) == r1["created"][0])
    assert draft["properties"]["상태"]["select"]["name"]   # select 상태 속성에도 값이 들어감
    # 세 부서 연결: H2-03은 OPS-035가 지목한 회차 → 근거 운영 문서 relation, 행사 relation이 붙음
    h203 = next(p for p in rows if eid(p) == "EDU-2026-H2-03")["properties"]
    ops_ids = {fake.pages[x["id"]]["properties"]["OPS-ID"]["rich_text"][0]["plain_text"] for x in h203["근거 운영 문서"]["relation"]}
    assert "OPS-035" in ops_ids and h203["관련 행사"]["relation"]
    assert r1["linked"] and r2["linked"] == r1["linked"]   # 다시 써도 같은 값(멱등)
    # 교육·지식 문서 판정 열: 스냅샷 모드 문서 판정과 같은 값이 사본 문서 행에 들어감
    want = {d["doc_id"]: d["action"] for d in G.scoring.score_docs(snap_s, G.scoring.score_all(CFG, snap_s))}
    got = {p["properties"]["원본 ID"]["rich_text"][0]["plain_text"]: p["properties"]["판정"]["select"]["name"]
           for p in fake.rows(r["knowledge_db"]) if "EduRenew 문서 ID" not in p["properties"]}
    assert r1["doc_verdicts"] == 54 and got == want
    from edurenew.notion_ops import load_docs
    original_doc = next(p for p in fake.rows(r["knowledge_db"]) if "원본 ID" in p["properties"])
    original_doc["properties"]["관련 세션"]["relation"].append({"id": draft["id"]})
    docs_again, _ = load_docs(NotionClient(transport=fake), r["knowledge_db"], r["database_id"], CFG["target_half"])
    assert len(docs_again) == 54
    assert not any(eid.startswith("EDU-2027") for d in docs_again for eid in d["sessions"])
    assert any(x["id"] == guide["id"] for x in draft["properties"][r1["course_guide"]["relation_property"]]["relation"])


def test_verdict_properties_preserve_review_and_refresh_changed_verdict():
    """표시·새 초안 연결, 반복 발행, 사람 검토 보존, 판정 변경 시 오래된 체크 제거."""
    from edurenew.notion_api import prop_value
    fake = BootstrapNotion()
    r = _bootstrap_module().bootstrap(CFG, "aaaaaaaabbbbccccddddeeeeeeeeeeee", NotionClient(transport=fake))
    c = ncfg(sessions_db=r["database_id"], events_db=r["events_db"], ops_db=r["ops_db"], allow_write=True)
    st = run(c, fake)
    client = NotionClient(transport=fake)
    first = publish_to_notion(c, st, client)
    rows = {prop_value(p["properties"]["EDU-ID"]): p for p in fake.rows(r["database_id"])}
    p = rows["EDU-2026-H2-08"]
    props = p["properties"]
    assert first["verdict_count"] == 49
    assert prop_value(props["판정"]) == "수정" and props["업데이트 필요"]["checkbox"]
    assert "타임아웃" in prop_value(props["고칠 곳"])
    assert props["새 버전(2027 초안)"]["relation"] == [{"id": rows["EDU-2027-H1-08"]["id"]}]
    client.update_page(p["id"], {"검토 완료": {"checkbox": True}})
    before = copy.deepcopy(p["properties"])
    second = publish_to_notion(c, st, client)
    assert second["created"] == [] and second["comments"] == []
    assert p["properties"] == before
    score = next(x for x in st["scores"] if x["edu_id"] == "EDU-2026-H2-08")
    score["action"] = "유지"
    publish_to_notion(c, st, client)
    assert not props["업데이트 필요"]["checkbox"]
    assert prop_value(props["고칠 곳"]) == ""
    assert props["검토 완료"]["checkbox"]
    # 이번 실행에서 승인하지 않은 초안에는 연결하지 않고 오래된 연결도 지운다.
    from edurenew.notion_sink import _write_verdicts
    from edurenew.notion_source import DEFAULT_MAP
    score["action"] = "수정"
    score["action_reasons"] = ["1,000원 비용 확인 / 500원 추가", "타임아웃 추가", "타임아웃 추가"]
    _write_verdicts(client, r["database_id"], st, {}, set(), DEFAULT_MAP)
    assert props["새 버전(2027 초안)"]["relation"] == []
    text = prop_value(props["고칠 곳"])
    assert "1,000원" not in text and "500원" not in text and text.count("☐ 타임아웃 추가") == 1


def test_verdict_schema_rejects_conflicts():
    from edurenew.notion_ops import ensure_verdict_props
    fake = BootstrapNotion()
    r = _bootstrap_module().bootstrap(CFG, "aaaaaaaabbbbccccddddeeeeeeeeeeee", NotionClient(transport=fake))
    fake.schemas[r["database_id"]]["판정"] = {"checkbox": {}}
    with pytest.raises(NotionError, match="형식 불일치"):
        ensure_verdict_props(NotionClient(transport=fake), r["database_id"], r["database_id"])
    del fake.schemas[r["database_id"]]["판정"]
    fake.schemas[r["database_id"]]["새 버전(2027 초안)"] = {"relation": {"database_id": r["events_db"]}}
    with pytest.raises(NotionError, match="대상 DB가 다릅니다"):
        ensure_verdict_props(NotionClient(transport=fake), r["database_id"], r["database_id"])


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


def test_verdict_lines_separate_fix_from_info():
    """11/30 사본 확인: 이전 버전은 고칠 대상이 아님(후속 안내), 확인 필요는 이유 표시, 유지는 보완만."""
    from edurenew.notion_sink import verdict_lines
    old = verdict_lines("이전 버전 표시", ["다음 버전 있음: EDU-2026-H1-08 (11/21 결정)"])
    assert old == ["· 이전 버전 기준 — 후속: EDU-2026-H1-08 (11/21 결정)"]
    assert verdict_lines("확인 필요", ["미실시 회차(교육일 2026-12-03)"]) == ["· 미실시 회차(교육일 2026-12-03)"]
    keep = verdict_lines("유지", ["최근 반기 미편성 — 참고 자료로 유지", "보완: 사용 키 표기", "약속하고 미반영된 의견(메타데이터)"])
    # 12/2 판정 감사 #3: 참고·미편성 회차는 '계속 운영'으로 오해하지 않게 안내를 남긴다.
    assert keep == ["· 최근 반기 미편성 — 참고 자료로 유지", "☐ 보완: 사용 키 표기", "· 약속하고 미반영된 의견(메타데이터)"]
    assert verdict_lines("수정", ["OPS-035 게이트: 타임아웃 없음"], ["재시도 제한 명시"]) == ["☐ OPS-035 게이트: 타임아웃 없음", "☐ 재시도 제한 명시"]
