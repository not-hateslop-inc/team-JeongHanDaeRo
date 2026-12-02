"""전체 커리큘럼 문서와 회차별 관련 문서를 발행 사본 안에서 연결한다."""
from __future__ import annotations

from .course_guide import guide_identity, render_guide
from .notion_api import NotionError, md_to_blocks, notion_id, prop_value, rich

MARKER = "EduRenew 문서 ID"


def prepare_guide(client, ncfg, state):
    db = ncfg.get("knowledge_db")
    if not db:
        return None
    db = notion_id(db)
    schema = client.retrieve_database(db).get("properties", {})
    required = {"문서명": "title", "문서 유형": "select", "반기": "select", "관련 세션": "relation"}
    if any(schema.get(k, {}).get("type") != v for k, v in required.items()):
        raise NotionError("커리큘럼 문서를 발행할 교육 문서 DB 속성(문서명·문서 유형·반기·관련 세션)을 확인하세요")
    if notion_id(schema["관련 세션"]["relation"]["database_id"]) != notion_id(ncfg["sessions_db"]):
        raise NotionError("커리큘럼 문서의 관련 세션이 발행용 세션 DB를 가리키지 않습니다")
    session_schema = client.retrieve_database(ncfg["sessions_db"]).get("properties", {})
    # 초기 bootstrap 사본은 '관련 문서'가 건수(number)다. 사람의 기존 열은 보존한다.
    relation_name = "관련 교육 자료" if session_schema.get("관련 문서", {}).get("type") == "number" else "관련 문서"
    related = session_schema.get(relation_name, {})
    if related and (related.get("type") != "relation" or notion_id(related["relation"]["database_id"]) != db):
        raise NotionError("발행용 세션의 관련 문서가 발행용 교육 문서 DB를 가리키지 않습니다")
    if MARKER in schema and schema[MARKER].get("type") != "rich_text":
        raise NotionError("EduRenew 문서 ID는 텍스트 속성이어야 합니다")
    identity, title = guide_identity(state)
    half = state["records"][0]["반기"]
    candidates, existing_icon = [], None
    for page in client.query_database(db):
        p = page["properties"]
        marker = prop_value(p.get(MARKER))
        if marker == identity or (not marker and prop_value(p.get("문서명")) == title
                                 and prop_value(p.get("반기")) == half
                                 and prop_value(p.get("문서 유형")) == "커리큘럼 개요"):
            candidates.append(page["id"])
            existing_icon = page.get("icon")
    if len(candidates) > 1:
        raise NotionError("같은 반기 커리큘럼 문서가 중복돼 발행을 중단합니다")
    return {"db": db, "schema": schema, "identity": identity, "title": title,
            "page_id": candidates[0] if candidates else None, "relation_name": relation_name, "icon": existing_icon}


def publish_guide(client, ncfg, state, plan, session_pages, doc_targets):
    if plan is None:
        return {"skipped": "교육·지식 문서 DB 미설정"}
    approved = set(state["approval"]["approved"])
    if MARKER not in plan["schema"]:
        client.update_database(plan["db"], {MARKER: {"rich_text": {}}})
    urls = {eid: f"https://www.notion.so/{pid.replace('-', '')}" for eid, pid in session_pages.items() if eid in approved}
    props = {"문서명": {"title": rich(plan["title"])}, MARKER: {"rich_text": rich(plan["identity"])},
             "문서 유형": {"select": {"name": "커리큘럼 개요"}},
             "반기": {"select": {"name": state["records"][0]["반기"]}},
             "관련 세션": {"relation": [{"id": session_pages[eid]} for eid in sorted(approved)]}}
    blocks = md_to_blocks(render_guide(state, urls))
    from .presentation import page_icon
    icon = None if plan.get("icon") else page_icon(state["cfg"], guide=True)
    created = plan["page_id"] is None
    if created:
        pid = client.create_page({"database_id": plan["db"]}, props, blocks, icon=icon)["id"]
    else:
        pid = plan["page_id"]
        client.update_page(pid, props, icon=icon)
        client.replace_children(pid, blocks)
    target_props = client.retrieve_database(ncfg["sessions_db"]).get("properties", {})
    name = plan["relation_name"]
    related = target_props.get(name, {})
    if not related:
        client.update_database(ncfg["sessions_db"], {name: {"relation": {
            "database_id": plan["db"], "type": "single_property", "single_property": {}}}})
        related = {"type": "relation", "relation": {"database_id": plan["db"]}}
    if related.get("type") != "relation" or notion_id(related["relation"]["database_id"]) != plan["db"]:
        raise NotionError("발행용 세션의 관련 문서가 발행용 교육 문서 DB를 가리키지 않습니다")
    pages = {p["id"]: p for p in client.query_database(ncfg["sessions_db"])}
    doc_targets = doc_targets or {}
    if not doc_targets:
        for p in client.query_database(plan["db"]):
            original = prop_value(p["properties"].get("원본 ID"))
            if original:
                doc_targets[original] = p["id"]
            doc_targets[p["id"]] = p["id"]
    for record in state["records"]:
        eid = record["EDU-ID"]
        if eid not in approved:
            continue
        page_id = session_pages[eid]
        existing = set(prop_value(pages[page_id]["properties"].get(name)) or [])
        refs = {pid}
        previous = set(record.get("이전 버전", []))
        for doc in state.get("doc_scores", []):
            if previous.intersection(doc.get("sessions", [])) and doc["doc_id"] in doc_targets:
                refs.add(doc_targets[doc["doc_id"]])
        relation = lambda values: {"relation": [{"id": v} for v in sorted(set(values))]}
        updates = {name: relation(existing | refs)}
        for field in ("이전 버전", "선수 세션"):
            if target_props.get(field, {}).get("type") == "relation":
                updates[field] = relation(session_pages[s] for s in record.get(field, []) if s in session_pages)
        client.update_page(page_id, updates)
    return {"id": pid, "url": f"https://www.notion.so/{pid.replace('-', '')}",
            "created": created, "title": plan["title"], "linked_sessions": sorted(approved), "relation_property": name}
