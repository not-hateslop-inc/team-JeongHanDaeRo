"""AI 동향 수집→점수→자료 반영 테스트. 네트워크 없이 가짜 응답(합성 픽스처)으로 검증한다.
픽스처 문장은 테스트용 합성 데이터이며 실제 릴리스 노트가 아니다."""
import copy
import json

from langgraph.types import Command

from edurenew import graph as G
from edurenew import scoring
from edurenew.snapshot import load_config, load_snapshot
from edurenew.trends import build_trends, collect, extract_llm

CFG = load_config()
REL_A = [{"name": "v9.0 (synthetic)", "html_url": "https://example.test/rel-a", "published_at": "2026-11-20T00:00:00Z",
          "body": "Breaking: the legacy `FastMCP` server class is deprecated in favor of `MCPServer`.\n"
                  "New: GraphRAG retriever example. Added A2A agent-to-agent handoff helper."}]
PYPI_B = {"info": {"version": "2.0", "summary": "synthetic",
                   "description": "This release adds a GraphRAG index builder and an A2A transport. "
                                  "The word support is deprecated nowhere."}, "releases": {"2.0": [{"upload_time": "2026-11-21T00:00:00"}]}}


def cfg_t():
    c = copy.deepcopy(CFG)
    c["trends"].update({"github_repos": ["org/a"], "pypi_packages": ["b"], "pages": [], "min_sources": 2})
    return c


def fake_fetch(url):
    if "api.github.com/repos/org/a" in url:
        return json.dumps(REL_A)
    if "pypi.org/pypi/b" in url:
        return json.dumps(PYPI_B)
    raise OSError("blocked")


def trends_file(tmp_path):
    t = build_trends(cfg_t(), collect(cfg_t(), fetch=fake_fetch))
    p = tmp_path / "trends.json"
    p.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    return t, p


def test_rule_extraction_keeps_quote_and_url(tmp_path):
    t, _ = trends_file(tmp_path)
    ents = {e["entity"]: e for e in t["entities"]}
    assert "live:FastMCP" in ents and "live:support" not in ents          # 일반 단어는 신호가 아님
    rep = ents["live:FastMCP"]["official_replacement"]
    assert rep["by"] == "MCPServer" and rep["url"] == "https://example.test/rel-a" and "deprecated" in rep["evidence"]
    topics = {x["topic"] for x in t["emerging_topics"]}
    assert {"GraphRAG", "A2A·멀티 에이전트"} <= topics and "MCP" not in topics   # 2곳 이상 출처만


def test_collect_survives_failed_source():
    c = cfg_t()
    c["trends"]["pages"] = ["https://blocked.test/page"]
    items = collect(c, fetch=fake_fetch)
    assert any(i["source"] == "_errors" and "blocked" in i["text"] for i in items)
    assert len([i for i in items if i["source"] != "_errors"]) == 2


def test_trends_change_second_score_curriculum_and_materials(tmp_path):
    _, p = trends_file(tmp_path)
    snap = load_snapshot(CFG, trends=str(p))
    base = {r["edu_id"]: r for r in scoring.score_all(CFG, load_snapshot(CFG))}
    new = {r["edu_id"]: r for r in scoring.score_all(CFG, snap)}
    hit = [k for k in new if any("live:FastMCP" in w for w in new[k]["align_why"])]
    assert hit, "FastMCP를 쓰는 회차의 2차 점수 근거에 새 신호가 들어가야 함"
    assert any(new[k]["align"] != base[k]["align"] for k in hit)
    g = G.build_graph()
    conf = {"configurable": {"thread_id": "trend"}, "recursion_limit": 30}
    g.invoke({"cfg": CFG, "user": "김헤슬", "trends": str(p)}, conf)
    g.invoke(Command(resume={"approve": "all"}), conf)
    st = g.get_state(conf).values
    ts = st["trend_summary"]
    assert any(a["topic"] == "GraphRAG" for a in ts["applied"])
    assert any(x["topic"] == "A2A·멀티 에이전트" for x in ts["proposals"])
    nid = next(a["new_id"] for a in ts["applied"] if a["topic"] == "GraphRAG")
    mat = st["materials"][nid]
    assert "## 최신 동향 반영" in mat and "https://example.test/rel-a" in mat and nid not in st["errors"]
    assert st["digest"] != load_snapshot(CFG).digest                     # 동향이 바뀌면 결과 폴더도 다름


def test_llm_extraction_rejects_fabricated_quotes():
    class Fake:
        online = True
        def complete(self, system, prompt):
            return json.dumps([{"kind": "replaced", "symbol": "FastMCP", "replacement": "MCPServer",
                                "quote": "the legacy `FastMCP` server class is deprecated"},
                               {"kind": "replaced", "symbol": "Ghost", "replacement": "X",
                                "quote": "Ghost was removed in this release entirely"}])
    items = collect(cfg_t(), fetch=fake_fetch)
    ents, _, logs = extract_llm(items[:1], cfg_t(), Fake())
    assert [e["entity"] for e in ents] == ["live:FastMCP"] and logs[0]["accepted"] == 1
