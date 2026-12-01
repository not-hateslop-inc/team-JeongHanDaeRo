"""노션에서 바로 읽기 — 팀 워크스페이스에 복제한 '정기 교육 세션 DB'를 조회해 스냅샷과 같은 형식으로 바꾼다.

- 세션 속성(config.yaml notion.property_map) → sessions.json 레코드
- relation(이전·다음·선수·후속)은 page id라서, 같은 DB 안에서 page id → EDU-ID로 바꾼다
- 페이지 본문 블록 전체 → session_context (스냅샷은 발췌, 노션 모드는 전문)
- 나머지(저장소·행사·운영 문서·회고·회계)는 스냅샷 그대로 쓴다. 노션 사본에 있는 것만 바꾼다.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from .notion_api import NotionClient, block_text, notion_id, prop_value

DEFAULT_MAP = {
    "edu_id": "EDU-ID", "title": "세션명", "half": "반기", "date": "교육일", "written": "작성일",
    "level": "난이도", "status": "상태", "families": "주제 계열", "repo": "실습 저장소", "has_assignment": "과제",
    "owner": "담당자", "dept": "담당 부서", "prev": "이전 버전", "next": "다음 버전", "pre": "선수 세션",
    "post": "후속 세션", "related_docs": "관련 문서",
}
RELATIONS = ("prev", "next", "pre", "post")


def _repository_key(value: str | None) -> str | None:
    """수집 대상 조직의 GitHub 저장소 주소를 스냅샷 조회 키로 바꾼다."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return value
    # 다른 조직·호스트의 동명 저장소를 사내 저장소와 연결하지 않는다.
    if url.scheme.lower() not in ("http", "https") or url.netloc.lower() != "github.com":
        return value
    parts = url.path.strip("/").split("/")
    if len(parts) != 2 or parts[0].lower() != "not-hateslop-inc":
        return value
    name = parts[1]
    if name.lower().endswith(".git"):
        name = name[:-4]
    return name.lower() if name else value


def _find_prop(props: dict, name: str):
    """속성 이름이 조금 달라도(공백·괄호) 찾는다."""
    if name in props:
        return props[name]
    key = name.replace(" ", "")
    for k, v in props.items():
        if k.replace(" ", "").startswith(key):
            return v
    return None


def page_to_session(page: dict, pmap: dict) -> dict:
    props = page.get("properties", {})
    rec = {k: prop_value(_find_prop(props, v)) for k, v in pmap.items()}
    if not rec.get("edu_id"):  # EDU-ID 속성이 없으면 제목에서 찾는다
        title = next((prop_value(p) for p in props.values() if p.get("type") == "title"), "") or ""
        rec["edu_id"] = title.split()[0] if title.startswith("EDU-") else None
    fam = rec.get("families")
    rec["families"] = fam if isinstance(fam, list) else [x.strip() for x in (fam or "").split(",") if x.strip()]
    ha = rec.get("has_assignment")
    rec["has_assignment"] = ha if isinstance(ha, bool) else str(ha or "").strip().upper() in ("Y", "YES", "있음", "O", "TRUE")
    rd = rec.get("related_docs")
    rec["related_docs"] = len(rd) if isinstance(rd, list) else int(rd or 0)
    for k in ("title", "half", "date", "written", "level", "status", "repo", "owner", "dept"):
        rec[k] = rec.get(k) or ("" if k != "repo" else None)
    rec["repo"] = _repository_key(rec["repo"])
    rec["notion_page_id"] = page["id"]
    rec["notion_url"] = page.get("url")
    return rec


def load_from_notion(cfg: dict, client: NotionClient | None = None) -> tuple[list[dict], dict[str, str], list[str]]:
    """반환: (sessions, context 전문, 메모). cfg['notion']['sessions_db']는 복제한 DB의 URL 또는 ID."""
    ncfg = cfg.get("notion", {})
    db = ncfg.get("sessions_db")
    if not db:
        raise ValueError("config.yaml notion.sessions_db 에 복제한 '정기 교육 세션' DB 주소를 넣으세요")
    client = client or NotionClient(version=ncfg.get("api_version", "2022-06-28"))
    pmap = {**DEFAULT_MAP, **(ncfg.get("property_map") or {})}
    pages = client.query_database(notion_id(db))
    sessions = [page_to_session(p, pmap) for p in pages if not p.get("archived") and not p.get("in_trash")]
    th = cfg.get("target_half", "")  # 예: 2027-H1 → 우리가 써 넣은 초안 행(EDU-2027-H1-*)은 입력에서 뺀다
    draft_prefix = f"EDU-{th}" if th else None
    sessions = [s for s in sessions if s.get("edu_id") and not (draft_prefix and s["edu_id"].startswith(draft_prefix))]
    by_page = {s["notion_page_id"]: s["edu_id"] for s in sessions}
    unresolved = 0
    for s in sessions:
        for k in RELATIONS:
            v = s.get(k) or []
            if isinstance(v, str):  # rich_text로 EDU-ID를 적어 둔 DB
                s[k] = [x.strip() for x in v.replace("·", ",").split(",") if x.strip()]
                continue
            ids = [by_page.get(pid) for pid in v]
            unresolved += sum(1 for i in ids if i is None)
            s[k] = [i for i in ids if i]
    context = {}
    if ncfg.get("read_bodies", True):
        for s in sessions:
            blocks = client.block_children(s["notion_page_id"], depth=ncfg.get("body_depth", 2))
            context[s["edu_id"]] = "\n".join(t for t in (block_text(b) for b in blocks) if t.strip())
    notes = [f"노션 사본에서 세션 {len(sessions)}건·본문 {len(context)}건을 읽음 (API 호출 {client.calls}회)"]
    if unresolved:
        notes.append(f"DB 밖 페이지를 가리키는 relation {unresolved}개는 무시")
    return sorted(sessions, key=lambda x: x["edu_id"]), context, notes
