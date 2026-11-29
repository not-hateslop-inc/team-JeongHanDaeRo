"""EduRenew MCP 서버 — Claude Desktop·Claude Code 등 MCP 클라이언트가 EduRenew와 노션 사본을 도구로 쓰게 한다.

    pip install "mcp>=2"          # mcp 1.x면 FastMCP로 자동 대체
    python -m edurenew.mcp_server  # stdio

도구(읽기 전용 기본, 쓰기는 config notion.allow_write 일 때만 노션 사본에):
- edurenew_run(source, trends, approve, user): 파이프라인 실행 → 요약(등급·판정·예산·경보·결과 폴더)
- session_verdict(edu_id): 한 세션의 판정·점수·근거
- notion_sessions(): 노션 사본에서 세션 목록 읽기(EDU-ID·제목·상태)
- publish_notion(): 마지막 실행 결과(승인분)를 노션 사본에 쓰기
"""
from __future__ import annotations

import json

try:
    from mcp.server.mcpserver import MCPServer as _Server  # mcp 2.x
except ImportError:  # pragma: no cover
    from mcp.server.fastmcp import FastMCP as _Server  # mcp 1.x

from langgraph.types import Command

from .graph import build_graph
from .publish import publish
from .snapshot import load_config

server = _Server("edurenew")
_last: dict = {}


def _run(source: str = "snapshot", trends: str | None = None, approve: str = "none", user: str | None = None) -> dict:
    cfg = load_config()
    g = build_graph()
    conf = {"configurable": {"thread_id": f"mcp-{source}-{approve}-{user}"}, "recursion_limit": cfg["llm"]["recursion_limit"]}
    g.invoke({"cfg": cfg, "user": user or cfg["user"], "source": source, "trends": trends}, conf)
    a = "all" if approve == "all" else ([] if approve in ("none", "") else [x.strip() for x in approve.split(",")])
    g.invoke(Command(resume={"approve": a}), conf)
    st = g.get_state(conf).values
    out = publish(st)
    _last.update(state=st, cfg=cfg)
    return {"run_dir": str(out), "grade": st["grade"]["grade"], "index": st["grade"]["index"], "actions": st["action_counts"],
            "budget": st["budget"]["fit_label"], "alerts": st["alerts"], "approved": st["approval"]["approved"],
            "trends": st.get("trend_summary"), "notes": st.get("notes")}


@server.tool()
def edurenew_run(source: str = "snapshot", trends: str = "", approve: str = "none", user: str = "") -> str:
    """EduRenew 실행. source: snapshot|notion, trends: 동향 파일 경로(선택), approve: none|all|EDU-ID 목록, user: 김헤슬 등."""
    return json.dumps(_run(source, trends or None, approve, user or None), ensure_ascii=False, default=str)


@server.tool()
def session_verdict(edu_id: str) -> str:
    """마지막 실행에서 한 세션의 판정·점수·근거를 돌려준다(먼저 edurenew_run 필요)."""
    if not _last.get("state"):
        _run()
    r = next((x for x in _last["state"]["scores"] if x["edu_id"] == edu_id), None)
    return json.dumps(r or {"error": f"{edu_id} 없음"}, ensure_ascii=False, default=str)


@server.tool()
def notion_sessions() -> str:
    """노션 사본(config notion.sessions_db)에서 세션 목록을 읽는다. NOTION_TOKEN 필요."""
    from .notion_source import load_from_notion
    sessions, _, notes = load_from_notion(load_config())
    return json.dumps({"notes": notes, "sessions": [{k: s[k] for k in ("edu_id", "title", "status", "half")} for s in sessions]},
                      ensure_ascii=False)


@server.tool()
def publish_notion() -> str:
    """마지막 실행의 승인분을 노션 사본에 쓴다(config notion.allow_write: true 필요, 원본 DB는 거부)."""
    from .notion_sink import publish_to_notion
    if not _last.get("state"):
        return json.dumps({"error": "먼저 edurenew_run(approve='all')을 실행하세요"}, ensure_ascii=False)
    return json.dumps(publish_to_notion(_last["cfg"], _last["state"]), ensure_ascii=False)


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
