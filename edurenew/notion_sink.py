"""노션에 쓰기 — 승인된 결과만, 팀 워크스페이스의 '복제한 사본'에만.

1) 2027 상반기 세션: 대상 DB(notion.target_db, 없으면 sessions_db)에 행을 만들거나(EDU-ID 같으면) 갱신 — 멱등
   본문 = 교육 자료 초안(마크다운 → 블록)
2) 기존 세션: 판정이 '이전 버전 표시'·'수정'인 회차에 판정과 근거를 댓글로 남긴다
3) 기존 세션: 판정·업데이트 필요·고칠 곳·새 버전 연결을 기록한다. 검토 완료는 사람이 관리한다.
안전장치: notion.allow_write: true 와 --publish-notion 둘 다 있어야 쓴다. 원본 DB ID가 sessions_db와 같으면 거부.
"""
from __future__ import annotations

import re

from .notion_api import NotionClient, NotionError, md_to_blocks, notion_id, plain, prop_value, rich
from .notion_source import DEFAULT_MAP, _find_prop
from .notion_targets import publication_config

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
            value = str(val)
            if key == "repo" and not value.startswith(("https://", "http://")):
                value = f"https://github.com/not-hateslop-inc/{value}"
            out[real] = {"url": value}
    if not any(v.get("title") for v in out.values()):  # title 속성은 필수
        tname = next(k for k, v in schema.items() if v["type"] == "title")
        out[tname] = {"title": rich(f"{rec['EDU-ID']} {rec['세션명']}")}
    return out


def publish_to_notion(cfg: dict, state: dict, client: NotionClient | None = None) -> dict:
    ncfg = cfg.get("notion", {})
    if not ncfg.get("allow_write"):
        raise NotionError("config.yaml notion.allow_write 가 false — 노션 쓰기를 막아 두었습니다")
    ncfg = publication_config(ncfg)
    target = notion_id(ncfg.get("target_db") or ncfg["sessions_db"])
    source = notion_id(ncfg["sessions_db"])
    originals = {notion_id(x) for x in ncfg.get("original_ids", [])}
    if target in originals or source in originals:
        raise NotionError("대상 DB가 해커톤 원본입니다 — 원본은 읽기 전용, 복제한 사본 주소를 넣으세요")
    client = client or NotionClient(version=ncfg.get("api_version", "2022-06-28"))
    pmap = {**DEFAULT_MAP, **(ncfg.get("property_map") or {})}
    schema = client.retrieve_database(target).get("properties", {})
    approved = set(state.get("approval", {}).get("approved", []))
    if not approved:
        return {"created": [], "updated": [], "comments": [], "skipped": "승인 0건 — 노션에 쓰지 않음"}
    from .notion_course import prepare_guide, publish_guide
    guide_plan = prepare_guide(client, ncfg, state)

    # 분리 발행은 대상 행이 모두 존재하는지 쓰기 전에 확인한다. 조용히 누락하지 않는다.
    doc_targets = None
    if ncfg.get("publish"):
        from .notion_ops import id_map
        output_dbs = {ncfg[k] for k in ("sessions_db", "knowledge_db", "events_db", "ops_db") if ncfg.get(k)}
        # relation의 역방향 갱신으로 입력 사본에 쓰는 간접 경로도 차단한다.
        for db in output_dbs:
            for prop in client.retrieve_database(db).get("properties", {}).values():
                if prop.get("type") == "relation":
                    related_db = (prop.get("relation") or {}).get("database_id")
                    if not related_db or notion_id(related_db) not in output_dbs:
                        raise NotionError("발행 사본 relation이 발행용 DB 밖을 가리킵니다. 사본 내부 연결을 확인하세요.")
        target_pages = id_map(client, source, pmap["edu_id"])
        missing = {r["edu_id"] for r in state["scores"]} - target_pages.keys()
        input_pages = {r.get("notion_page_id") for r in state["scores"]}
        if missing or input_pages & set(target_pages.values()):
            raise NotionError("발행 사본의 세션이 누락됐거나 읽기용 페이지와 겹칩니다")
        if ncfg.get("knowledge_db") and state.get("doc_scores"):
            doc_targets = _document_targets(client, ncfg, state, target_pages)

    from .notion_ops import ensure_verdict_props
    ensure_verdict_props(client, source, target)

    # EDU-ID → 기존 page (멱등)
    existing, icons = {}, {}
    for p in client.query_database(target):
        v = _find_prop(p.get("properties", {}), pmap["edu_id"])
        eid = prop_value(v) if v else None
        if not eid:
            t = next((prop_value(x) for x in p.get("properties", {}).values() if x.get("type") == "title"), "") or ""
            eid = t.split()[0] if t.startswith("EDU-") else None
        if eid:
            existing[eid] = p["id"]
            icons[eid] = p.get("icon")

    created, updated = [], []
    for rec in state["records"]:
        if rec["EDU-ID"] not in approved:
            continue
        props = _props_for(rec, schema, pmap)
        blocks = md_to_blocks(state["materials"][rec["EDU-ID"]])
        from .presentation import page_icon
        icon = None if icons.get(rec["EDU-ID"]) else page_icon(cfg, rec.get("주제 계열", []))
        if rec["EDU-ID"] in existing:
            pid = existing[rec["EDU-ID"]]
            client.update_page(pid, props, icon=icon)
            client.replace_children(pid, blocks)
            updated.append(rec["EDU-ID"])
        else:
            page = client.create_page({"database_id": target}, props, blocks, icon=icon)
            existing[rec["EDU-ID"]] = page["id"]
            created.append(rec["EDU-ID"])

    linked = _write_links(client, ncfg, target, state, existing, approved)
    verdicts = _write_verdicts(client, source, state, existing, approved, pmap)
    doc_verdicts = _write_doc_verdicts(client, ncfg, state, doc_targets)
    guidance = _write_reviewed_guidance(client, existing, state)
    course_guide = publish_guide(client, ncfg, state, guide_plan, existing, doc_targets)

    comments = []
    if ncfg.get("comment_judgements", True):
        for r in state["scores"]:
            # 입력 page ID를 쓰면 읽기용 사본에 댓글이 달린다. 발행 DB에서 찾은 행만 사용한다.
            pid = existing.get(r["edu_id"])
            if not pid or r["action"] not in ("이전 버전 표시", "수정"):
                continue
            mark = f"[EduRenew {state['digest']}]"
            body = f"판정: {r['action']} — " + " / ".join(r["action_reasons"][:3])
            old = client.request("GET", f"/comments?block_id={pid}").get("results", [])
            same = f"판정: {r['action']} —"
            if any("[EduRenew" in (t := plain(c.get("rich_text"))) and same in t for c in old):
                continue  # 회차·판정이 같으면 한 번만(LLM·오프라인 이유 문구 차이나 입력 해시 변경으로 중복 댓글이 생기지 않게)
            client.add_comment(pid, f"{mark} {body}")
            comments.append(r["edu_id"])
    return {"created": created, "updated": updated, "linked": linked, "verdicts": verdicts,
            "verdict_count": len(verdicts), "doc_verdicts": len(doc_verdicts), "guidance": guidance,
            "comments": comments, "api_calls": client.calls, "course_guide": course_guide}


def _write_reviewed_guidance(client, pages, state):
    """승인된 안내만 발행 사본에 덧붙인다. 기존 본문·입력 사본은 보존한다."""
    from .review_examples import guidance
    done = []
    for score in state["scores"]:
        eid = score["edu_id"]
        lines = guidance([eid])
        if not lines or eid not in pages:
            continue
        pid = pages[eid]
        blocks = client.block_children(pid, depth=1)
        present = {plain((b.get(b["type"]) or {}).get("rich_text")) for b in blocks}
        missing = [line for line in lines if line not in present]
        if not missing:
            continue
        heading = "실습 안내 보완 (사용자 검토)"
        new = ([] if heading in present else [{"type": "heading_2", "heading_2": {"rich_text": rich(heading)}}])
        new += [{"type": "bulleted_list_item", "bulleted_list_item": {"rich_text": rich(line)}} for line in missing]
        client.request("PATCH", f"/blocks/{pid}/children", {"children": new})
        done.append(eid)
    return done


def verdict_lines(action: str, reasons: list, changes: list | None = None) -> list[str]:
    """'고칠 곳' 열: 고칠 것은 ☐, 참고 정보는 ·.
    수정 = 이유 + 새 초안 변경 이력 / 이전 버전 표시 = 후속 회차 안내(고칠 대상 아님, 11/21 결정)
    확인 필요 = 보류 이유 / 유지 = 보완·메타데이터 정비 항목만."""
    if action == "수정":
        items = [("☐", x) for x in list(reasons) + list(changes or [])]
    elif action == "이전 버전 표시":
        items = [("·", str(x).replace("다음 버전 있음:", "이전 버전 기준 — 후속:", 1)) for x in reasons]
    elif action == "확인 필요":
        items = [("·", x) for x in reasons]
    else:
        items = [("☐" if str(x).startswith("보완") else "·", x) for x in reasons
                 if str(x).startswith(("보완", "최근 반기 미편성")) or "메타데이터" in str(x)]
    from .validate import AMOUNT_RE
    clean = lambda x: re.sub(r"\d[\d,]*(?:\.\d+)?\s*(?:만\s*)?원", "(금액은 재무 기록 참고)", AMOUNT_RE.sub("(금액은 재무 기록 참고)", str(x)))
    return list(dict.fromkeys(f"{mark} {clean(x)}" for mark, x in items if str(x).strip()))


def _write_verdicts(client, source, state, drafts, approved, pmap):
    """EDU-ID로 조회한 사본 행에만 쓴다. 입력에 담긴 page ID를 신뢰하지 않는다."""
    from .validate import AMOUNT_RE
    pages = {}
    for page in client.query_database(source):
        prop = _find_prop(page.get("properties", {}), pmap["edu_id"])
        if prop:
            pages[prop_value(prop)] = page["id"]
    changes, successors = {}, {}
    for rec in state["records"]:
        eid = rec["EDU-ID"]
        for previous in rec.get("이전 버전", []):
            changes.setdefault(previous, []).extend(rec.get("변경 이력", []))
            if eid in approved and eid in drafts:
                successors.setdefault(previous, set()).add(drafts[eid])
    done = []
    for score in state["scores"]:
        eid = score["edu_id"]
        if eid not in pages:
            continue
        lines = verdict_lines(score["action"], score.get("action_reasons", []), changes.get(eid, []))
        client.update_page(pages[eid], {
            "판정": {"select": {"name": score["action"]}},
            "업데이트 필요": {"checkbox": score["action"] == "수정"},
            "고칠 곳": {"rich_text": rich("\n".join(lines))},
            "새 버전(2027 초안)": {"relation": [{"id": x} for x in sorted(successors.get(eid, set()))]},
        })
        done.append(eid)
    return done


def _document_targets(client, ncfg, state, sessions):
    """복제 시 원본 ID 열이 없는 문서도 복합 식별자로 엄격히 대응한다."""
    input_ids = {s["edu_id"] for s in state.get("scores", [])} or {sid for doc in state["doc_scores"] for sid in doc["sessions"]}
    edu_of = {pid: eid for eid, pid in sessions.items() if eid in input_ids}
    rows = client.query_database(ncfg["knowledge_db"])
    candidates, originals = {}, {}
    for page in rows:
        props = page.get("properties", {})
        key = (prop_value(props.get("문서명")), prop_value(props.get("문서 유형")),
               prop_value(props.get("반기")), tuple(sorted(edu_of[x] for x in prop_value(props.get("관련 세션")) or [] if x in edu_of)))
        candidates.setdefault(key, []).append(page["id"])
        original = prop_value(props.get("원본 ID"))
        if original:
            originals.setdefault(original, []).append(page["id"])
    out = {}
    for doc in state["doc_scores"]:
        key = (doc["title"], doc["type"], doc["half"], tuple(sorted(doc["sessions"])))
        matches = originals.get(doc["doc_id"]) or candidates.get(key, [])
        if len(matches) != 1 or matches[0] == doc["doc_id"]:
            raise NotionError("발행 사본의 교육 문서를 유일하게 연결할 수 없거나 입력 페이지와 겹칩니다")
        out[doc["doc_id"]] = matches[0]
    if len(set(out.values())) != len(out):
        raise NotionError("발행 사본 문서 연결이 중복됩니다")
    return out


def _write_doc_verdicts(client: NotionClient, ncfg: dict, state: dict, targets=None) -> list[str]:
    """교육·지식 문서 사본(notion.knowledge_db)에 판정·업데이트 필요·고칠 곳을 쓴다. 검토 완료는 사람이 관리.
    원본 ID 또는 사본 page id로 행을 찾는다(입력 page id를 그대로 믿지 않음)."""
    if not ncfg.get("knowledge_db") or not state.get("doc_scores"):
        return []
    from .notion_ops import ensure_doc_verdict_props
    from .validate import AMOUNT_RE
    db = notion_id(ncfg["knowledge_db"])
    if db in {notion_id(x) for x in ncfg.get("original_ids", [])}:
        raise NotionError("교육·지식 문서 대상이 해커톤 원본입니다")
    ensure_doc_verdict_props(client, db)
    rows = targets
    if rows is None:
        rows = {}
        for p in client.query_database(db):
            rows[p["id"]] = p["id"]
            orig = prop_value(p.get("properties", {}).get("원본 ID"))
            if orig:
                rows[orig] = p["id"]
    done = []
    for d in state["doc_scores"]:
        pid = rows.get(d["doc_id"])
        if not pid:
            continue
        lines = verdict_lines(d["action"], d["reasons"]) if d["action"] != "근거 자료" else []
        client.update_page(pid, {"판정": {"select": {"name": d["action"]}}, "업데이트 필요": {"checkbox": d["action"] == "수정"},
                                 "고칠 곳": {"rich_text": rich("\n".join(lines))}})
        done.append(d["doc_id"])
    return done


def _write_links(client: NotionClient, ncfg: dict, target: str, state: dict, existing: dict, approved: set) -> list[str]:
    """세 부서 연결을 사본 세션 행에 쓴다(plan §9): 관련 행사·근거 운영 문서 relation, 비용 기록 ID(금액 없음).
    기존 회차는 본문에서 추출한 연결, 2027 초안은 승인된 레코드의 연결. 운영 사본 DB가 없으면 건너뛴다."""
    if not (ncfg.get("events_db") and ncfg.get("ops_db")):
        return []
    from .links import events_of, ops_of
    from .notion_ops import ensure_link_props, id_map, link_values
    evt_db, ops_db = notion_id(ncfg["events_db"]), notion_id(ncfg["ops_db"])
    ensure_link_props(client, target, evt_db, ops_db)
    evt_page, ops_page = id_map(client, evt_db, "EVT-ID"), id_map(client, ops_db, "OPS-ID")
    costs = state.get("event_costs") or {}
    todo = {}
    for sid in state.get("links", {}):
        evts = events_of(state["links"], sid)
        refs = [x for k in evts + [sid] for x in (costs.get(k) or {}).get("budget_ids", []) + (costs.get(k) or {}).get("txn_ids", [])]  # 행사 + 회차 자체 비용(event_costs는 열람 권한으로 이미 걸러짐)
        todo[sid] = (evts, ops_of(state["links"], sid), refs)
    for rec in state["records"]:
        if rec["EDU-ID"] in approved:
            todo[rec["EDU-ID"]] = (rec.get("관련 행사(EVT-ID)", []), rec.get("근거 운영 문서(OPS-ID)", []),
                                   [c.split("(")[0] for c in rec.get("이전 버전 비용 기록(참조)", [])])
    done = []
    for sid, (evts, opss, refs) in sorted(todo.items()):
        if sid in existing and (evts or opss or refs):
            client.update_page(existing[sid], link_values(evts, opss, refs, evt_page, ops_page))
            done.append(sid)
    return done
