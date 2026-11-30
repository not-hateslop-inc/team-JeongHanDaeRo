"""회사 노션 문서 DB 전체(공개 노션, 읽기 전용) → data/snapshot/knowledge_docs.json · ops_docs.json

    python tools/build_docs_snapshot.py

- 교육·지식관리부 「교육·지식 문서」 54건
- 운영·기획부 「운영 행사·업무」 9건, 「운영 문서」 36건

해커톤 원본 노션은 공개 페이지라 integration 토큰으로 읽을 수 없다. 공개 페이지가 쓰는 읽기 요청
(/api/v3/queryCollection, loadCachedPageChunkV2)으로 54건의 속성과 본문 전문을 한 번 받아 스냅샷으로 고정한다.
비공식 방식이라 실행 중 파이프라인은 이 파일만 읽고, 원본에는 쓰지 않는다(HANDOFF §4 수집 요령과 같음).
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDU_SITE = "https://royal-voice-d1c.notion.site"
OPS_SITE = "https://familiar-candle-806.notion.site"
EDU_DOCS_PAGE = "97775c7c-5562-8370-a5d1-01a867072369"   # 교육·지식 문서
OPS_HOME = "bf7e2be5-abd1-8381-afcf-8125f0ab5547"        # 운영·기획부 홈(운영 행사·업무, 운영 문서 DB가 있음)
SITE = EDU_SITE


def post(path: str, body: dict, site: str | None = None) -> dict:
    req = urllib.request.Request((site or SITE) + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "User-Agent": "EduRenew-snapshot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        time.sleep(0.3)  # 공개 사이트에 부담 주지 않게
        return json.loads(r.read().decode())


def val(v):
    return v and (v.get("value", {}).get("value") or v.get("value"))


def text_of(prop) -> str:
    """노션 텍스트 조각 → 문자열. 날짜 멘션(‣)은 실제 날짜로 바꾼다(본문 속 행사일이 사라지지 않게)."""
    out = []
    for a in prop or []:
        marks = a[1] if len(a) > 1 else []
        d = next((m[1] for m in marks if m[0] == "d"), None)
        out.append(d.get("start_date", "") if d else a[0])
    return "".join(out)


def page_blocks(page_id: str, site: str | None = None) -> dict:
    blocks, cursor, n = {}, {"stack": []}, 0
    while True:
        j = post("/api/v3/loadCachedPageChunkV2", {"page": {"id": page_id}, "limit": 100, "cursor": cursor,
                                                   "chunkNumber": n, "verticalColumns": False}, site)
        blocks.update(j.get("recordMap", {}).get("block", {}))
        cursor = j.get("cursor") or {}
        if not cursor.get("stack"):
            return blocks
        n += 1


def body_text(page_id: str, site: str | None = None) -> str:
    """페이지 본문을 마크다운 비슷한 줄로(제목·목록·표 행·토글 안쪽까지)."""
    b = page_blocks(page_id, site)
    out = []

    def walk(k, depth):
        x = val(b.get(k))
        if not x:
            return
        t, props = x.get("type"), x.get("properties", {})
        s = text_of(props.get("title"))
        if t == "table_row":
            s = " | ".join(text_of(v) for v in props.values())
        if s.strip():
            prefix = {"header": "# ", "sub_header": "## ", "sub_sub_header": "### ", "bulleted_list": "- ",
                      "numbered_list": "- ", "to_do": "- [ ] ", "quote": "> "}.get(t, "")
            out.append(prefix + s)
        if k == page_id or t != "page":
            for c in x.get("content", []):
                walk(c, depth + 1)
    walk(page_id, 0)
    return "\n".join(out[1:])  # 첫 줄은 문서 제목


def collect_db(site: str, page_id: str, block_id: str | None = None, edu_of: dict | None = None) -> list[dict]:
    """page_id 페이지 안의 DB(block_id 블록, 없으면 페이지 자체) 행 전체 → 속성 + 본문 전문."""
    blocks = page_blocks(page_id, site)
    cv = val(blocks[block_id or page_id])
    cid, vid, space = cv["collection_id"], cv["view_ids"][0], cv["space_id"]
    j = post("/api/v3/queryCollection?src=initial_load", {
        "collection": {"id": cid, "spaceId": space}, "collectionView": {"id": vid, "spaceId": space},
        "loader": {"type": "reducer", "reducers": {"collection_group_results": {"type": "results", "limit": 500}},
                   "searchQuery": "", "userTimeZone": "Asia/Seoul"}}, site)
    rm = j["recordMap"]
    schema = val(rm["collection"][cid])["schema"]
    rows = []
    for i in j["result"]["reducerResults"]["collection_group_results"]["blockIds"]:
        props = val(rm["block"][i]).get("properties", {})
        rec = {"notion_page_id": i}
        for k, sc in schema.items():
            p = props.get(k)
            if sc["type"] == "relation":
                pages = [m[1] for a in p or [] for m in (a[1] if len(a) > 1 else []) if m[0] == "p"]
                rec[sc["name"]] = [edu_of.get(x, x) for x in pages] if edu_of else pages
            elif sc["type"] == "date":
                rec[sc["name"]] = next((m[1].get("start_date") for a in p or [] for m in (a[1] if len(a) > 1 else []) if m[0] == "d"), None)
            elif sc["type"] == "multi_select":
                rec[sc["name"]] = [x.strip() for x in text_of(p).split(",") if x.strip()]
            else:
                rec[sc["name"]] = text_of(p)
        rec["body"] = body_text(i, site)
        rows.append(rec)
        print(f"  {len(rows):2d} {next((v for k, v in rec.items() if isinstance(v, str) and k != 'notion_page_id'), '')[:40]}", file=sys.stderr)
    return rows


def main() -> int:
    sessions = json.loads((ROOT / "data/snapshot/sessions.json").read_text(encoding="utf-8"))["sessions"]
    edu_of = {s["notion_page_id"]: s["edu_id"] for s in sessions}
    today = date.today().isoformat()
    docs = collect_db(EDU_SITE, EDU_DOCS_PAGE, edu_of=edu_of)
    for d in docs:
        d["sessions"] = [x for x in d.pop("관련 세션", []) if x.startswith("EDU-")]
    (ROOT / "data/snapshot/knowledge_docs.json").write_text(json.dumps(
        {"collected_at": today, "source": f"{EDU_SITE}/{EDU_DOCS_PAGE.replace('-', '')} (교육·지식 문서 DB, 공개 노션 읽기 전용)",
         "count": len(docs), "docs": docs}, ensure_ascii=False, indent=1), encoding="utf-8")
    home = page_blocks(OPS_HOME, OPS_SITE)
    dbs = {}
    for k in val(home[OPS_HOME])["content"]:
        x = val(home.get(k))
        if x and x.get("type") == "collection_view_page":
            name = "".join(a[0] for a in val(home[k]).get("properties", {}).get("title", []))
            dbs[k] = name
    ops = {}
    for k in dbs:
        rows = collect_db(OPS_SITE, k)
        ops[k] = rows
        print(f"운영 DB {dbs[k]}: {len(rows)}건", file=sys.stderr)
    (ROOT / "data/snapshot/ops_docs.json").write_text(json.dumps(
        {"collected_at": today, "source": f"{OPS_SITE}/{OPS_HOME.replace('-', '')} (운영·기획부 DB 전체, 공개 노션 읽기 전용)",
         "databases": [{"name": dbs[k], "notion_page_id": k, "count": len(v), "rows": v} for k, v in ops.items()]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"교육·지식 문서 {len(docs)}건, 운영 DB {[len(v) for v in ops.values()]}건 → data/snapshot/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
