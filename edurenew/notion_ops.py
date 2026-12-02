"""운영·기획부를 노션 사본에서 — 행사(EVT)·운영 문서(OPS) DB를 만들고(bootstrap), 읽고(--source notion), 교육 세션과 잇는다(publish).

- 만들기: 스냅샷 events.json·ops_rules.json → 사본 페이지 아래 '운영 행사 (EVT)'·'운영 문서 (OPS)' DB
- 읽기: ID가 같으면 노션 값(날짜·이름·종류·관련 OPS·본문·기준)이 스냅샷보다 우선. 게이트 항목 정의(gate_items)는 코드 규칙이라 스냅샷 유지
- 잇기: 세션 행의 '관련 행사'·'근거 운영 문서' relation과 '비용 기록 ID'(금액 없이 ID만, plan §9)
"""
from __future__ import annotations

from .notion_api import NotionClient, md_to_blocks, plain, prop_value, rich

NEXT = "2027-H1 가정"
PAST = "지난 행사"


def _sel(v):
    return {"select": {"name": v} if v else None}


def _date(v):
    return {"date": {"start": v} if v else None}


def id_map(client: NotionClient, db: str, prop: str) -> dict[str, str]:
    """DB의 ID 속성 값 → page id."""
    out = {}
    for p in client.query_database(db):
        v = prop_value((p.get("properties") or {}).get(prop))
        if v:
            out[v] = p["id"]
    return out


def bootstrap_ops(client: NotionClient, parent_id: str, ev: dict, ops: dict, sessions_db: str, sessions: dict[str, str]) -> dict:
    """ev = events.json, ops = ops_rules.json, sessions = 사본 세션 DB의 EDU-ID → page id. 반환: DB id·건수."""
    ops_db = client.create_database(parent_id, "운영 문서 (OPS)", {
        "제목": {"title": {}}, "OPS-ID": {"rich_text": {}}, "작성일": {"date": {}}, "관련 행사 ID": {"rich_text": {}},
        "대체 문서": {"rich_text": {}},
        "관련 교육": {"relation": {"database_id": sessions_db, "type": "single_property", "single_property": {}}}})["id"]
    ops_page = {}
    for r in ops["rules"]:
        body = "## 본문\n" + (r.get("background") or r.get("text") or "")
        if r.get("criteria"):
            body += "\n## 기준\n" + "\n".join(f"- {c}" for c in r["criteria"])
        props = {"제목": {"title": rich(r["title"])}, "OPS-ID": {"rich_text": rich(r["ops_id"])}, "작성일": _date(r.get("written")),
                 "관련 행사 ID": {"rich_text": rich(r.get("event") or "")}, "대체 문서": {"rich_text": rich(r.get("replaces") or "")}}
        props["관련 교육"] = {"relation": [{"id": sessions[x]} for x in r.get("education_links", []) if x in sessions]}
        ops_page[r["ops_id"]] = client.create_page({"database_id": ops_db}, props, md_to_blocks(body))["id"]
    evt_db = client.create_database(parent_id, "운영 행사 (EVT)", {
        "행사명": {"title": {}}, "EVT-ID": {"rich_text": {}}, "날짜": {"date": {}}, "부서": {"select": {}}, "종류": {"select": {}},
        "구분": {"select": {}}, "근거": {"rich_text": {}}, "운영 문서 ID": {"rich_text": {}},
        "운영 문서": {"relation": {"database_id": ops_db, "type": "single_property", "single_property": {}}}})["id"]
    rows = [(e, PAST) for e in ev["events"]] + [(e, NEXT) for e in ev["next_half_events_assumed"]["events"]]
    for e, kind in rows:
        client.create_page({"database_id": evt_db}, {
            "행사명": {"title": rich(e.get("name") or e["evt_id"])}, "EVT-ID": {"rich_text": rich(e["evt_id"])},
            "날짜": _date(e.get("date")), "부서": _sel(e.get("dept")), "종류": _sel(e.get("kind")), "구분": _sel(kind),
            "근거": {"rich_text": rich(e.get("basis") or "")}, "운영 문서 ID": {"rich_text": rich(", ".join(e.get("ops_docs", [])))},
            "운영 문서": {"relation": [{"id": ops_page[x]} for x in e.get("ops_docs", []) if x in ops_page]}})
    return {"events_db": evt_db, "ops_db": ops_db, "events": len(rows), "ops": len(ops_page)}


def _take(pr: dict, name: str, old):
    """속성이 DB에 있으면 노션 값(비운 것도 사람이 비운 것으로 존중), 속성 자체가 없으면 스냅샷 값 유지."""
    return prop_value(pr[name]) if name in pr else old


def load_ops(cfg: dict, client: NotionClient, ev: dict, ops: dict) -> tuple[list, list, dict, list[str]]:
    """노션 EVT·OPS DB를 읽어 스냅샷 값 위에 덮는다. 반환: (events, next_events, ops_rules, 메모)."""
    n = cfg.get("notion", {})
    events = {e["evt_id"]: dict(e) for e in ev["events"]}
    nxt = {e["evt_id"]: dict(e) for e in ev["next_half_events_assumed"]["events"]}
    rules = {r["ops_id"]: dict(r) for r in ops["rules"]}
    ops_pages = client.query_database(n["ops_db"])
    ops_id_of = {}
    for p in ops_pages:
        pr = p["properties"]
        oid = prop_value(pr.get("OPS-ID"))
        if not oid:
            continue
        ops_id_of[p["id"]] = oid
        r = rules.setdefault(oid, {"ops_id": oid})
        r.update({"title": _take(pr, "제목", r.get("title")) or r.get("title", ""), "written": _take(pr, "작성일", r.get("written")),
                  "event": _take(pr, "관련 행사 ID", r.get("event")) or r.get("event")})
        paras, crit, sec = [], [], None
        for b in client.block_children(p["id"], depth=1):
            t = b.get("type", "")
            txt = plain((b.get(t) or {}).get("rich_text"))
            if t.startswith("heading"):
                sec = txt.strip()
            elif t == "bulleted_list_item" and sec == "기준":
                crit.append(txt)
            elif txt.strip():
                paras.append(txt)
        if paras or crit:  # 본문이 비어 있으면(읽기 실패·새 행) 스냅샷 본문·기준 유지
            r["background" if "background" in r else "text"] = "\n".join(paras)
            if crit or "criteria" in r:
                r["criteria"] = crit
    n_evt = 0
    for p in client.query_database(n["events_db"]):
        pr = p["properties"]
        eid = prop_value(pr.get("EVT-ID"))
        if not eid:
            continue
        n_evt += 1
        target = nxt if prop_value(pr.get("구분")) == NEXT else events
        e = target.setdefault(eid, {"evt_id": eid})
        e.update({"date": _take(pr, "날짜", e.get("date")), "kind": _take(pr, "종류", e.get("kind")) or e.get("kind")})
        if target is events:
            e.update({"name": _take(pr, "행사명", e.get("name")) or e.get("name"), "dept": _take(pr, "부서", e.get("dept")) or e.get("dept")})
            if "운영 문서 ID" in pr or "운영 문서" in pr:
                # 운영 문서 36건 중 사본에 옮긴 5건만 relation이라, 전체 목록은 'ID' 텍스트에서 읽는다
                e["ops_docs"] = sorted({x.strip() for x in (_take(pr, "운영 문서 ID", "") or "").split(",") if x.strip()}
                                       | {ops_id_of[x] for x in _take(pr, "운영 문서", []) or [] if x in ops_id_of})
        else:
            e["basis"] = _take(pr, "근거", e.get("basis")) or e.get("basis")
    order = lambda d: sorted(d.values(), key=lambda x: x["evt_id"])
    out_rules = {**ops, "rules": [rules[k] for k in [r["ops_id"] for r in ops["rules"]] + sorted(set(rules) - {r["ops_id"] for r in ops["rules"]})]}
    note = f"노션 사본에서 운영 행사 {n_evt}건·운영 문서 {len(ops_id_of)}건을 읽음"
    return order(events), sorted(nxt.values(), key=lambda x: x.get("date") or ""), out_rules, [note]


def ensure_link_props(client: NotionClient, sessions_db: str, events_db: str, ops_db: str) -> None:
    """세션 DB에 '관련 행사'·'근거 운영 문서' relation, '비용 기록 ID' 텍스트가 없으면 만든다."""
    have = client.retrieve_database(sessions_db).get("properties", {})
    add = {}
    if "관련 행사" not in have:
        add["관련 행사"] = {"relation": {"database_id": events_db, "type": "single_property", "single_property": {}}}
    if "근거 운영 문서" not in have:
        add["근거 운영 문서"] = {"relation": {"database_id": ops_db, "type": "single_property", "single_property": {}}}
    if "비용 기록 ID" not in have:
        add["비용 기록 ID"] = {"rich_text": {}}
    if add:
        client.update_database(sessions_db, add)


def ensure_verdict_props(client: NotionClient, sessions_db: str, target_db: str) -> None:
    """판정 표시용 열만 추가한다. 사람이 편집하는 검토 완료 값은 쓰지 않는다."""
    from .notion_api import NotionError, notion_id
    wanted = {
        "판정": {"select": {}}, "업데이트 필요": {"checkbox": {}},
        "고칠 곳": {"rich_text": {}}, "검토 완료": {"checkbox": {}},
        "새 버전(2027 초안)": {"relation": {"database_id": target_db,
            "type": "single_property", "single_property": {}}},
    }
    have = client.retrieve_database(sessions_db).get("properties", {})
    for name, spec in wanted.items():
        if name not in have:
            continue
        prop = have[name]
        if prop.get("type") != next(iter(spec)):
            raise NotionError(f"판정 속성 형식 불일치: {name}")
        if name == "새 버전(2027 초안)" and notion_id(prop["relation"]["database_id"]) != notion_id(target_db):
            raise NotionError("새 버전(2027 초안) relation의 대상 DB가 다릅니다")
    add = {k: v for k, v in wanted.items() if k not in have}
    if add:
        client.update_database(sessions_db, add)


def link_values(evts: list[str], opss: list[str], costs: list[str], evt_page: dict, ops_page: dict) -> dict:
    return {"관련 행사": {"relation": [{"id": evt_page[x]} for x in sorted(set(evts)) if x in evt_page]},
            "근거 운영 문서": {"relation": [{"id": ops_page[x]} for x in sorted(set(opss)) if x in ops_page]},
            "비용 기록 ID": {"rich_text": rich(", ".join(sorted(set(costs))))}}


# ---------------- 교육·지식 문서(54건)와 운영 문서 전체(36건) ----------------
DOC_TITLE = "교육·지식 문서 (EduRenew 사본)"


def add_docs(client: NotionClient, parent_id: str, sessions_db: str, sessions: dict[str, str], docs: list[dict]) -> dict:
    """knowledge_docs.json → 사본 페이지 아래 '교육·지식 문서' DB. 관련 세션은 사본 세션 행과 relation."""
    db = client.create_database(parent_id, DOC_TITLE, {
        "문서명": {"title": {}}, "원본 ID": {"rich_text": {}}, "문서 유형": {"select": {}}, "반기": {"select": {}},
        "주제 계열": {"multi_select": {}}, "작성일": {"date": {}}, "담당자": {"rich_text": {}}, "담당 부서": {"select": {}},
        "관련 세션": {"relation": {"database_id": sessions_db, "type": "single_property", "single_property": {}}}})["id"]
    for d in docs:
        client.create_page({"database_id": db}, {
            "문서명": {"title": rich(d.get("문서명", ""))}, "원본 ID": {"rich_text": rich(d["notion_page_id"])},
            "문서 유형": _sel(d.get("문서 유형")), "반기": _sel(d.get("반기")),
            "주제 계열": {"multi_select": [{"name": x} for x in d.get("주제 계열", [])]}, "작성일": _date(d.get("작성일")),
            "담당자": {"rich_text": rich(d.get("담당자", ""))}, "담당 부서": _sel(d.get("담당 부서")),
            "관련 세션": {"relation": [{"id": sessions[x]} for x in d.get("sessions", []) if x in sessions]}},
            md_to_blocks(d.get("body", "")))
    return {"knowledge_db": db, "docs": len(docs), **link_session_docs(client, sessions_db, db, docs)}


def link_session_docs(client: NotionClient, sessions_db: str, docs_db: str, docs: list[dict]) -> dict:
    """세션 DB의 '관련 문서'를 원본처럼 교육·지식 문서 DB relation으로 만들고 채운다(멱등).
    11/29 첫 사본은 문서 DB가 없어 개수만 숫자로 넣었다 → 숫자 열이면 relation 열로 바꾼다."""
    from .notion_api import NotionError, notion_id
    cur = client.retrieve_database(sessions_db).get("properties", {}).get("관련 문서")
    if cur and cur.get("type") == "relation":
        if notion_id(cur["relation"]["database_id"]) != notion_id(docs_db):
            raise NotionError("세션 '관련 문서'가 다른 DB를 가리킵니다 — 교육·지식 문서 사본 DB인지 확인하세요")
    else:
        if cur:
            client.update_database(sessions_db, {"관련 문서": None})  # 숫자(개수) 열은 relation으로 바꿀 수 없어 지우고 다시 만든다
        client.update_database(sessions_db, {"관련 문서": {"relation": {"database_id": docs_db, "type": "single_property", "single_property": {}}}})
    doc_page = {notion_id(o): r["id"] for r in client.query_database(docs_db) if (o := prop_value(r["properties"].get("원본 ID")))}
    wanted: dict[str, list[str]] = {}
    for d in docs:  # knowledge_docs.json의 sessions = 원본 '관련 세션'(원본 '관련 문서'와 같은 연결)
        pid = doc_page.get(notion_id(d["notion_page_id"]))
        for eid in d.get("sessions", []) if pid else []:
            wanted.setdefault(eid, []).append(pid)
    n = 0
    for r in client.query_database(sessions_db):
        eid = prop_value(r["properties"].get("EDU-ID"))
        if eid in wanted:
            client.update_page(r["id"], {"관련 문서": {"relation": [{"id": x} for x in wanted[eid]]}})
            n += 1
    return {"related_sessions": n, "related_links": sum(len(v) for v in wanted.values())}


def load_docs(client: NotionClient, db: str, sessions_db: str, target_half: str | None = None) -> tuple[list[dict], list[str]]:
    """사본 '교육·지식 문서' DB → knowledge_docs.json과 같은 모양(본문 전문 포함)."""
    from .notion_api import block_text
    edu_of = {v: k for k, v in id_map(client, sessions_db, "EDU-ID").items()
              if not target_half or not k.startswith(f"EDU-{target_half}")}
    docs = []
    for p in client.query_database(db):
        pr = p["properties"]
        # 발행한 다음 반기 개요를 기존 입력 문서에 다시 섞지 않는다.
        if str(prop_value(pr.get("EduRenew 문서 ID")) or "").startswith("curriculum:"):
            continue
        docs.append({"notion_page_id": prop_value(pr.get("원본 ID")) or p["id"], "copy_page_id": p["id"],
                     "문서명": prop_value(pr.get("문서명")) or "", "문서 유형": prop_value(pr.get("문서 유형")) or "",
                     "반기": prop_value(pr.get("반기")) or "", "주제 계열": prop_value(pr.get("주제 계열")) or [],
                     "작성일": prop_value(pr.get("작성일")), "담당자": prop_value(pr.get("담당자")) or "",
                     "담당 부서": prop_value(pr.get("담당 부서")) or "",
                     "sessions": [edu_of[x] for x in prop_value(pr.get("관련 세션")) or [] if x in edu_of],
                     "body": "\n".join(t for t in (block_text(b) for b in client.block_children(p["id"], depth=2)) if t.strip())})
    return docs, [f"노션 사본에서 교육·지식 문서 {len(docs)}건을 읽음"]


def sync_ops(client: NotionClient, ops_db: str, events_db: str, rules: list[dict], events: list[dict]) -> dict:
    """사본 운영 문서 DB에 없는 OPS 행을 더하고(멱등), 사본 행사 날짜가 비어 있으면 스냅샷 날짜로 채운다."""
    have = id_map(client, ops_db, "OPS-ID")
    added = []
    for r in rules:
        if r["ops_id"] in have:
            continue
        body = "## 본문\n" + (r.get("background") or r.get("text") or "")
        client.create_page({"database_id": ops_db}, {
            "제목": {"title": rich(r.get("title", r["ops_id"]))}, "OPS-ID": {"rich_text": rich(r["ops_id"])},
            "작성일": _date(r.get("written")), "관련 행사 ID": {"rich_text": rich(r.get("event") or "")},
            "대체 문서": {"rich_text": rich(r.get("replaces") or "")}}, md_to_blocks(body))
        added.append(r["ops_id"])
    dated = []
    want = {e["evt_id"]: e.get("date") for e in events}
    for p in client.query_database(events_db):
        pr = p["properties"]
        eid = prop_value(pr.get("EVT-ID"))
        if eid in want and want[eid] and not prop_value(pr.get("날짜")):
            client.update_page(p["id"], {"날짜": _date(want[eid])})
            dated.append(eid)
    return {"ops_added": added, "events_dated": dated}


def ensure_doc_verdict_props(client: NotionClient, db: str) -> None:
    have = client.retrieve_database(db).get("properties", {})
    add = {k: v for k, v in {"판정": {"select": {}}, "업데이트 필요": {"checkbox": {}}, "고칠 곳": {"rich_text": {}},
                             "검토 완료": {"checkbox": {}}}.items() if k not in have}
    if add:
        client.update_database(db, add)


def refresh_bodies(client: NotionClient, sessions_db: str, docs_db: str, full: dict) -> dict:
    """사본 세션·문서 페이지 본문을 원본 전문(full_text.json)으로 바꾼다. 행 속성·연결은 그대로 둔다."""
    from .notion_api import notion_id
    n_s = n_d = 0
    for r in client.query_database(sessions_db):
        md = full.get("sessions", {}).get(prop_value(r["properties"].get("EDU-ID")))
        if md:
            client.replace_children(r["id"], md_to_blocks(md))
            n_s += 1
    docs = {notion_id(k): v for k, v in full.get("docs", {}).items() if v}
    for r in client.query_database(docs_db):
        orig = prop_value(r["properties"].get("원본 ID"))
        if orig and docs.get(notion_id(orig)):
            client.replace_children(r["id"], md_to_blocks(docs[notion_id(orig)]))
            n_d += 1
    return {"sessions": n_s, "docs": n_d}
