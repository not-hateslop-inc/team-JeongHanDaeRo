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
