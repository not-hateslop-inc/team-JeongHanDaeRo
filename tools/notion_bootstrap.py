"""노션 사본 만들기 — 스냅샷(data/snapshot/)의 세션 49건으로 팀 워크스페이스에 '정기 교육 세션' DB를 새로 만든다.

해커톤 원본을 손으로 복제하면 relation이 원본 페이지를 가리킬 수 있다. 이 도구는 DB를 직접 만들고
relation(이전·다음·선수·후속)을 새 DB 안의 페이지끼리 연결한다.

    python tools/notion_bootstrap.py --parent <빈 노션 페이지 URL>   # integration을 연결한 내 페이지
    → 출력된 DB 주소를 config.yaml notion.sessions_db 에 넣고 run --source notion

준비: .env 의 NOTION_TOKEN(내부 integration, 읽기·삽입·수정), 부모 페이지에 integration 연결.
안전장치: 부모가 config notion.original_ids(해커톤 원본)이면 거부. 실행할 때마다 새 DB를 만든다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import edurenew.llm  # noqa: E402,F401 — import 시 저장소 .env 를 읽는다(NOTION_TOKEN)
from edurenew.notion_api import NotionClient, NotionError, md_to_blocks, notion_id, rich  # noqa: E402
from edurenew.notion_ops import add_docs, bootstrap_ops, id_map, link_session_docs, refresh_bodies, sync_ops  # noqa: E402
from edurenew.notion_source import DEFAULT_MAP  # noqa: E402
from edurenew.snapshot import load_config  # noqa: E402

SNAP = ROOT / "data" / "snapshot"
REL = {"prev": DEFAULT_MAP["prev"], "next": DEFAULT_MAP["next"], "pre": DEFAULT_MAP["pre"], "post": DEFAULT_MAP["post"]}


def schema() -> dict:
    """relation 외 속성. 상태는 select — 노션 API는 status 속성을 새로 만들 수 없다."""
    m = DEFAULT_MAP
    return {m["title"]: {"title": {}}, m["edu_id"]: {"rich_text": {}}, m["half"]: {"select": {}},
            m["date"]: {"date": {}}, m["written"]: {"date": {}}, m["level"]: {"select": {}}, m["status"]: {"select": {}},
            m["families"]: {"multi_select": {}}, m["repo"]: {"rich_text": {}}, m["has_assignment"]: {"checkbox": {}},
            m["owner"]: {"rich_text": {}}, m["dept"]: {"select": {}}, m["related_docs"]: {"number": {}}}


def props(s: dict) -> dict:
    m, txt = DEFAULT_MAP, (lambda v: {"rich_text": rich(v or "")})
    sel = lambda v: {"select": {"name": v} if v else None}
    date = lambda v: {"date": {"start": v} if v else None}
    return {m["title"]: {"title": rich(s["title"])}, m["edu_id"]: txt(s["edu_id"]), m["half"]: sel(s["half"]),
            m["date"]: date(s["date"]), m["written"]: date(s["written"]), m["level"]: sel(s["level"]),
            m["status"]: sel(s["status"]), m["families"]: {"multi_select": [{"name": f} for f in s["families"]]},
            m["repo"]: txt(s["repo"]), m["has_assignment"]: {"checkbox": bool(s["has_assignment"])},
            m["owner"]: txt(s["owner"]), m["dept"]: sel(s["dept"]), m["related_docs"]: {"number": s["related_docs"]}}


def bootstrap(cfg: dict, parent: str, client: NotionClient, title: str = "정기 교육 세션 (EduRenew 사본)") -> dict:
    pid = notion_id(parent)
    originals = {notion_id(x) for x in cfg.get("notion", {}).get("original_ids", [])}
    if pid in originals:
        raise NotionError("부모 페이지가 해커톤 원본입니다 — 내 워크스페이스의 빈 페이지를 쓰세요")
    sessions = json.loads((SNAP / "sessions.json").read_text(encoding="utf-8"))["sessions"]
    ctx = json.loads((SNAP / "session_context.json").read_text(encoding="utf-8"))["excerpts"]
    ft = SNAP / "full_text.json"
    full = json.loads(ft.read_text(encoding="utf-8"))["sessions"] if ft.exists() else {}
    db = client.create_database(pid, title, schema())
    dbid = db["id"]
    # 자기 참조 relation은 DB가 생긴 뒤에만 만들 수 있다
    client.update_database(dbid, {name: {"relation": {"database_id": dbid, "type": "single_property", "single_property": {}}} for name in REL.values()})
    page = {}
    for s in sessions:
        body = (md_to_blocks(full[s["edu_id"]]) if full.get(s["edu_id"]) else  # 원본 전문(표·코드 유지)이 있으면 그대로
                md_to_blocks("## 왜 이 세션을 하나요\n" + ctx.get(s["edu_id"], "")) if ctx.get(s["edu_id"]) else [])
        page[s["edu_id"]] = client.create_page({"database_id": dbid}, props(s), body)["id"]
    links = 0
    for s in sessions:
        rel = {name: {"relation": [{"id": page[x]} for x in s.get(k) or [] if x in page]} for k, name in REL.items()}
        if any(v["relation"] for v in rel.values()):
            client.update_page(page[s["edu_id"]], rel)
            links += sum(len(v["relation"]) for v in rel.values())
    ops = add_ops(client, pid, dbid, page)
    ops |= add_docs(client, pid, dbid, page, json.loads((SNAP / "knowledge_docs.json").read_text(encoding="utf-8"))["docs"])
    return {"database_id": dbid, "url": db.get("url"), "pages": len(page), "relations": links, **ops, "calls": client.calls}


def add_ops(client: NotionClient, parent_id: str, sessions_db: str, sessions: dict[str, str] | None = None) -> dict:
    """운영·기획부(EVT·OPS) DB를 같은 부모 페이지에 만든다. OPS의 '관련 교육'은 세션 DB 행을 가리킨다."""
    sessions = sessions or id_map(client, sessions_db, DEFAULT_MAP["edu_id"])
    ev = json.loads((SNAP / "events.json").read_text(encoding="utf-8"))
    ops = json.loads((SNAP / "ops_rules.json").read_text(encoding="utf-8"))
    return bootstrap_ops(client, parent_id, ev, ops, sessions_db, sessions)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parent", help="integration을 연결한 내 노션 페이지 URL 또는 ID(--link-docs에는 필요 없음)")
    ap.add_argument("--refresh-bodies", action="store_true", help="기존 사본 세션·문서 본문을 원본 전문(data/snapshot/full_text.json)으로 교체")
    ap.add_argument("--link-docs", action="store_true", help="기존 사본 세션의 '관련 문서'를 교육·지식 문서 DB 연결로 바꾸고 채우기(멱등)")
    ap.add_argument("--title", default="정기 교육 세션 (EduRenew 사본)")
    ap.add_argument("--ops-only", action="store_true", help="세션 사본(config notion.sessions_db)은 두고 운영 행사·문서 DB만 추가")
    ap.add_argument("--docs-only", action="store_true", help="기존 사본에 교육·지식 문서 DB(54건)만 추가")
    ap.add_argument("--sync-ops", action="store_true", help="기존 운영 사본에 빠진 운영 문서 행 추가·빈 행사 날짜 채우기(멱등)")
    a = ap.parse_args(argv)
    cfg = load_config()
    client = NotionClient(version=cfg.get("notion", {}).get("api_version", "2022-06-28"))
    n = cfg.get("notion", {})
    if a.refresh_bodies:
        sdb, kdb = notion_id(n["sessions_db"]), notion_id(n["knowledge_db"])
        if {sdb, kdb} & {notion_id(x) for x in n.get("original_ids", [])}:
            raise NotionError("원본 DB에는 쓰지 않습니다")
        full = json.loads((SNAP / "full_text.json").read_text(encoding="utf-8"))
        r = refresh_bodies(client, sdb, kdb, full)
        print(f"본문 전문 교체: 세션 {r['sessions']}건 · 문서 {r['docs']}건 · API 호출 {client.calls}회")
        return 0
    if a.link_docs:
        sdb, kdb = notion_id(n["sessions_db"]), notion_id(n["knowledge_db"])
        if {sdb, kdb} & {notion_id(x) for x in n.get("original_ids", [])}:
            raise NotionError("원본 DB에는 쓰지 않습니다")
        docs = json.loads((SNAP / "knowledge_docs.json").read_text(encoding="utf-8"))["docs"]
        r = link_session_docs(client, sdb, kdb, docs)
        print(f"관련 문서 연결: 세션 {r['related_sessions']}건 · 연결 {r['related_links']}개 · API 호출 {client.calls}회")
        return 0
    if not a.parent:
        ap.error("--parent가 필요합니다")
    pid = notion_id(a.parent)
    if pid in {notion_id(x) for x in cfg.get("notion", {}).get("original_ids", [])}:
        raise NotionError("부모 페이지가 해커톤 원본입니다")
    if a.docs_only or a.sync_ops:
        if a.docs_only:
            docs = json.loads((SNAP / "knowledge_docs.json").read_text(encoding="utf-8"))["docs"]
            sdb = notion_id(n["sessions_db"])
            r = add_docs(client, pid, sdb, id_map(client, sdb, DEFAULT_MAP["edu_id"]), docs)
            print(f"교육·지식 문서 {r['docs']}건 · config.yaml notion.knowledge_db: {r['knowledge_db']}")
        if a.sync_ops:
            from edurenew.snapshot import load_snapshot
            snap = load_snapshot(cfg)
            r = sync_ops(client, notion_id(n["ops_db"]), notion_id(n["events_db"]), snap.ops_rules["rules"], snap.events)
            print(f"운영 문서 추가 {len(r['ops_added'])}건 · 행사 날짜 채움 {r['events_dated']}")
        print(f"API 호출 {client.calls}회")
        return 0
    if a.ops_only:
        r = add_ops(client, pid, notion_id(cfg["notion"]["sessions_db"]))
    else:
        r = bootstrap(cfg, a.parent, client, a.title)
        print(f"사본 DB 생성: 세션 {r['pages']}건 · relation {r['relations']}개")
        print(f"config.yaml notion.sessions_db: {r['database_id']}")
    print(f"운영 행사 {r['events']}건 · 운영 문서 {r['ops']}건 · API 호출 {client.calls}회")
    print(f"config.yaml notion.events_db: {r['events_db']}")
    print(f"config.yaml notion.ops_db: {r['ops_db']}")
    if r.get("knowledge_db"):
        print(f"config.yaml notion.knowledge_db: {r['knowledge_db']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
