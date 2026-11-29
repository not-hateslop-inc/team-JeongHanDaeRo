"""MCP 서버 도구 목록·실행 스모크 테스트(mcp 패키지가 없으면 건너뜀)."""
import asyncio
import json

import pytest

pytest.importorskip("mcp")


def test_mcp_tools_and_run():
    from edurenew.mcp_server import server

    async def go():
        names = [t.name for t in await server.list_tools()]
        r = await server.call_tool("edurenew_run", {"approve": "all"})
        v = await server.call_tool("session_verdict", {"edu_id": "EDU-2026-H2-08"})
        return names, r, v
    names, r, v = asyncio.run(go())
    assert {"edurenew_run", "session_verdict", "notion_sessions", "publish_notion"} <= set(names)
    out = json.loads(r.content[0].text)
    assert out["grade"] == "B" and out["approved"]
    assert json.loads(v.content[0].text)["action"] == "수정"
