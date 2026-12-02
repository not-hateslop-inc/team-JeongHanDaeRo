"""시연 전 상태로 되돌리기: 발행이 노션 사본·캘린더 사본에 더한 것만 지운다.

- 노션 사본: 2027 초안 행·전체 커리큘럼 안내 행 → 휴지통(30일 복구 가능), 발행이 만든 열(판정·업데이트 필요·고칠 곳·검토 완료·새 버전·
  관련 행사·근거 운영 문서·비용 기록 ID) 삭제, 회차 본문의 '실습 안내 보완 (사용자 검토)' 블록 삭제.
  세션 49·문서 54·운영 DB 등 입력 자료는 건드리지 않는다. 댓글은 노션 API로 지울 수 없어 남는다.
- 캘린더 사본: 에이전트가 넣은 일정(iCalUID edurenew-*)만 삭제. 원본에서 복사한 일정은 보존.
- 기본은 미리 보기. 실제로 지우려면 --yes. 원본 ID면 거부.

실행: python tools/reset_demo.py [--yes] [--skip-notion] [--skip-calendar]
"""
from __future__ import annotations

import os
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edurenew import llm  # noqa: E402,F401 — .env 로드
from edurenew.notion_api import NotionClient, notion_id, plain, prop_value  # noqa: E402
from edurenew.snapshot import load_config  # noqa: E402

SESSION_COLS = ["판정", "업데이트 필요", "고칠 곳", "검토 완료", "새 버전(2027 초안)", "관련 행사", "근거 운영 문서", "비용 기록 ID",
                "관련 교육 자료"]  # 마지막은 전체 커리큘럼 안내 연결(notion_course, 기존 '관련 문서'가 숫자형일 때 생김)
DOC_COLS = ["판정", "업데이트 필요", "고칠 곳", "검토 완료", "EduRenew 문서 ID"]
GUIDE_MARKER = "EduRenew 문서 ID"  # notion_course.MARKER — 발행이 만든 전체 커리큘럼 안내 행 표시
GUIDE = "실습 안내 보완 (사용자 검토)"


def guide_blocks(blocks: list[dict]) -> list[dict]:
    """안내 제목과 바로 뒤 글머리 목록만 고른다."""
    out, on = [], False
    for b in blocks:
        text = plain((b.get(b["type"]) or {}).get("rich_text"))
        if text == GUIDE:
            out.append(b)
            on = True
        elif on and b["type"] == "bulleted_list_item":
            out.append(b)
        else:
            on = False
    return out


def reset_notion(cfg: dict, apply: bool, client: NotionClient | None = None) -> dict:
    n = cfg["notion"]
    originals = {notion_id(x) for x in n.get("original_ids", [])}
    sessions = notion_id(n["sessions_db"])
    target = notion_id(n.get("target_db") or n["sessions_db"])
    docs = notion_id(n["knowledge_db"]) if n.get("knowledge_db") else None
    if {sessions, target, docs} & originals:
        raise SystemExit("원본 DB입니다 — 사본에만 실행합니다")
    c = client or NotionClient(version=n.get("api_version", "2022-06-28"))
    drafts, guides = [], []
    for db in {sessions, target}:
        for r in c.query_database(db):
            eid = prop_value(r["properties"].get("EDU-ID")) or ""
            if eid.startswith(f"EDU-{cfg['target_half'][:4]}"):  # 이번 대상 반기 초안(예: EDU-2027-…)
                drafts.append(r["id"])
            else:
                guides += [b["id"] for b in guide_blocks(c.block_children(r["id"], depth=1))]
    # 발행이 교육 문서 DB에 만든 전체 커리큘럼 안내 행(식별자 열이 채워진 행)만 휴지통으로
    guide_rows = [r["id"] for r in c.query_database(docs) if prop_value(r["properties"].get(GUIDE_MARKER))] if docs else []
    cols = {db: [k for k in want if k in c.retrieve_database(db).get("properties", {})]
            for db, want in [(sessions, SESSION_COLS)] + ([(docs, DOC_COLS)] if docs else [])}
    plan = {"초안 휴지통": len(drafts), "커리큘럼 안내 휴지통": len(guide_rows), "안내 블록 삭제": len(guides), "열 삭제": {k[:8]: v for k, v in cols.items()}}
    if apply:
        for pid in drafts + guide_rows:
            c.request("PATCH", f"/pages/{pid}", {"archived": True})
        for bid in guides:
            c.request("DELETE", f"/blocks/{bid}")
        for db, names in cols.items():
            if names:
                c.update_database(db, {k: None for k in names})
    return plan


def reset_calendar(cfg: dict, apply: bool, client=None) -> dict:
    from edurenew.gcal import UID_PREFIX, GCalClient
    cal = os.getenv("GCAL_COPY_ID", "")
    if not cal:
        return {"건너뜀": "GCAL_COPY_ID 없음"}
    if cal == cfg.get("gcal", {}).get("original_id"):
        raise SystemExit("원본 캘린더입니다 — 사본에만 실행합니다")
    c = client or GCalClient()
    mine = [e for e in c.list_events(cal) if e.get("iCalUID", "").startswith(UID_PREFIX)]
    if apply:
        for e in mine:
            c.request("DELETE", f"/calendars/{urllib.parse.quote(cal)}/events/{e['id']}")
    return {"에이전트 일정 삭제": len(mine)}


def main() -> int:
    cfg, apply = load_config(), "--yes" in sys.argv
    print("[실행]" if apply else "[미리 보기] 실제로 지우려면 --yes")
    if "--skip-notion" not in sys.argv:
        print("노션 사본:", reset_notion(cfg, apply))
        print("  ※ 판정 댓글은 노션 API로 지울 수 없습니다. 필요하면 화면에서 지우세요.")
    if "--skip-calendar" not in sys.argv:
        print("캘린더 사본:", reset_calendar(cfg, apply))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
