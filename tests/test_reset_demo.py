"""시연 되돌리기 도구: 안내 블록만 고르고, 원본 DB면 거부한다(가짜 응답만 사용)."""
import copy
import importlib.util
from pathlib import Path

import pytest

from edurenew.notion_api import NotionClient
from edurenew.snapshot import load_config

spec = importlib.util.spec_from_file_location("reset_demo", Path(__file__).resolve().parents[1] / "tools/reset_demo.py")
reset_demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reset_demo)


def blk(t, text):
    return {"id": text, "type": t, t: {"rich_text": [{"plain_text": text}]}}


def test_guide_blocks_only_heading_and_following_bullets():
    bl = [blk("paragraph", "본문"), blk("bulleted_list_item", "기존 목록"), blk("heading_2", reset_demo.GUIDE),
          blk("bulleted_list_item", "안내1"), blk("bulleted_list_item", "안내2"), blk("paragraph", "뒤 문단")]
    assert [b["id"] for b in reset_demo.guide_blocks(bl)] == [reset_demo.GUIDE, "안내1", "안내2"]


def test_reset_refuses_original_db():
    cfg = copy.deepcopy(load_config())
    cfg["notion"]["original_ids"] = [cfg["notion"]["sessions_db"]]
    calls = []
    with pytest.raises(SystemExit):
        reset_demo.reset_notion(cfg, apply=True, client=NotionClient(transport=lambda *a: calls.append(a) or {}))
    assert not calls


def test_reset_archives_course_guide_row_and_its_columns():
    cfg = copy.deepcopy(load_config())
    s, d = cfg["notion"]["sessions_db"], cfg["notion"]["knowledge_db"]
    sid, did = s.replace("-", ""), d.replace("-", "")
    txt = lambda v: {"type": "rich_text", "rich_text": [{"plain_text": v}]}
    writes = []

    def transport(method, path, body):
        if method == "POST" and path.endswith("/query"):
            if did in path.replace("-", ""):
                return {"results": [{"id": "guide", "properties": {"EduRenew 문서 ID": txt("guide:2027-H1")}},
                                    {"id": "doc", "properties": {"EduRenew 문서 ID": txt("")}}]}
            return {"results": [{"id": "s1", "properties": {"EDU-ID": txt("EDU-2026-H2-01")}}]}
        if method == "GET" and "/children" in path:
            return {"results": []}
        if method == "GET":
            props = {"관련 교육 자료": {}} if sid in path.replace("-", "") else {"EduRenew 문서 ID": {}}
            return {"properties": props}
        writes.append((method, path, body))
        return {}

    plan = reset_demo.reset_notion(cfg, apply=True, client=NotionClient(transport=transport))
    assert plan["커리큘럼 안내 휴지통"] == 1
    assert ("PATCH", "/pages/guide", {"archived": True}) in writes and not any("/pages/doc" in w[1] for w in writes)
    removed = {k for m, p, b in writes if p.startswith("/databases/") for k in (b.get("properties") or {})}
    assert {"관련 교육 자료", "EduRenew 문서 ID"} <= removed
