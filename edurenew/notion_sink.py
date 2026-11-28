"""노션에 쓰기 — 승인된 결과만, 팀 워크스페이스의 '복제한 사본'에만.

1) 2027 상반기 세션: 대상 DB(notion.target_db, 없으면 sessions_db)에 행을 만들거나(EDU-ID 같으면) 갱신 — 멱등
   본문 = 교육 자료 초안(마크다운 → 블록)
2) 기존 세션: 판정이 '이전 버전 표시'·'수정'인 회차에 판정과 근거를 댓글로 남긴다
   (속성은 바꾸지 않는다 — 사람이 댓글을 보고 고친다. notion.write_status_property 를 켜면 상태 속성도 갱신)
안전장치: notion.allow_write: true 와 --publish-notion 둘 다 있어야 쓴다. 원본 DB ID가 sessions_db와 같으면 거부.
"""
from __future__ import annotations

from .notion_api import NotionClient, NotionError, md_to_blocks, notion_id, plain, prop_value, rich
from .notion_source import DEFAULT_MAP, _find_prop

def _props_for(rec: dict, schema: dict, pmap: dict) -> dict:
    """세션 레코드 → 대상 DB 스키마에 맞는 속성. 스키마에 없는 속성·relation은 건너뛴다(relation은 텍스트로 본문에 남김)."""
    out = {}
    values = {
        "edu_id": rec["EDU-ID"], "title": rec["세션명"], "half": rec["반기"], "date": rec["교육일"],
        "level": rec["난이도"], "status": rec["상태"], "families": rec["주제 계열"], "repo": rec["실습 저장소"],
        "owner": rec["담당자"], "dept": rec["담당 부서"],
    }
    for key, val in values.items():
        name = pmap.get(key)
        p = _find_prop(schema, name) if name else None
        if not p or val in (None, "", []):
            continue
        real = next(k for k, v in schema.items() if v is p)
        t = p["type"]
        if t == "title":
            out[real] = {"title": rich(str(val))}
        elif t == "rich_text":
            out[real] = {"rich_text": rich(", ".join(val) if isinstance(val, list) else str(val))}
        elif t == "select":
            out[real] = {"select": {"name": str(val)}}
        elif t == "status":
            opts = [o["name"] for o in (p.get("status") or {}).get("options", [])]
            if str(val) in opts:  # status는 없는 옵션을 만들 수 없다 → 없으면 건너뜀(본문에 '초안' 표시가 있음)
                out[real] = {"status": {"name": str(val)}}
        elif t == "multi_select":
            out[real] = {"multi_select": [{"name": v} for v in (val if isinstance(val, list) else [val])]}
        elif t == "date":
            out[real] = {"date": {"start": str(val)}}
        elif t == "url":
            out[real] = {"url": str(val)}
    if not any(v.get("title") for v in out.values()):  # title 속성은 필수
        tname = next(k for k, v in schema.items() if v["type"] == "title")
        out[tname] = {"title": rich(f"{rec['EDU-ID']} {rec['세션명']}")}
    return out


def publish_to_notion(cfg: dict, state: dict, client: NotionClient | None = None) -> dict:
    ncfg = cfg.get("notion", {})
    if not ncfg.get("allow_write"):
        raise NotionError("config.yaml notion.allow_write 가 false — 노션 쓰기를 막아 두었습니다")
    target = notion_id(ncfg.get("target_db") or ncfg["sessions_db"])
    originals = {notion_id(x) for x in ncfg.get("original_ids", [])}
    if target in originals:
        raise NotionError("대상 DB가 해커톤 원본입니다 — 원본은 읽기 전용, 복제한 사본 주소를 넣으세요")
    client = client or NotionClient(version=ncfg.get("api_version", "2022-06-28"))
    pmap = {**DEFAULT_MAP, **(ncfg.get("property_map") or {})}
    schema = client.retrieve_database(target).get("properties", {})
    approved = set(state.get("approval", {}).get("approved", []))
    if not approved:
        return {"created": [], "updated": [], "comments": [], "skipped": "승인 0건 — 노션에 쓰지 않음"}

    # EDU-ID → 기존 page (멱등)
    existing = {}
    for p in client.query_database(target):
        v = _find_prop(p.get("properties", {}), pmap["edu_id"])
        eid = prop_value(v) if v else None
        if not eid:
            t = next((prop_value(x) for x in p.get("properties", {}).values() if x.get("type") == "title"), "") or ""
            eid = t.split()[0] if t.startswith("EDU-") else None
        if eid:
            existing[eid] = p["id"]

    created, updated = [], []
    for rec in state["records"]:
        if rec["EDU-ID"] not in approved:
            continue
        props = _props_for(rec, schema, pmap)
        blocks = md_to_blocks(state["materials"][rec["EDU-ID"]])
        if rec["EDU-ID"] in existing:
            pid = existing[rec["EDU-ID"]]
            client.update_page(pid, props)
            client.replace_children(pid, blocks)
            updated.append(rec["EDU-ID"])
        else:
            page = client.create_page({"database_id": target}, props, blocks)
            existing[rec["EDU-ID"]] = page["id"]
            created.append(rec["EDU-ID"])

    comments = []
    if ncfg.get("comment_judgements", True):
        for r in state["scores"]:
            pid = r.get("notion_page_id")
            if not pid or r["action"] not in ("이전 버전 표시", "수정"):
                continue
            mark = f"[EduRenew {state['digest']}]"
            old = client.request("GET", f"/comments?block_id={pid}").get("results", [])
            if any(mark in plain(c.get("rich_text")) for c in old):
                continue  # 같은 스냅샷 판정 댓글은 한 번만
            client.add_comment(pid, f"{mark} 판정: {r['action']} — " + " / ".join(r["action_reasons"][:3]))
            comments.append(r["edu_id"])
    return {"created": created, "updated": updated, "comments": comments, "api_calls": client.calls}
