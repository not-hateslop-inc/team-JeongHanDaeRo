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
                  "New: GraphRAG retriever example. Added A2A agent-to-agent handoff helper. Computer use tool sample."}]
PYPI_B = {"info": {"version": "2.0", "summary": "synthetic",
                   "description": "This release adds a GraphRAG index builder, an A2A transport and computer use support. "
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
    assert any(a["topic"] == "A2A·멀티 에이전트" for a in ts["applied"])   # 전문 기준: Agent Orchestration이 multi-agent를 다룸
    topic = "Computer Use·브라우저 에이전트"                                # 2027 회차 어디에도 없는 주제
    assert any(x["topic"] == topic for x in ts["proposals"])
    prop = next(x for x in ts["proposals"] if x["topic"] == topic)["item"]["new_id"]
    pm = st["proposal_materials"][prop]                                   # 다루는 회차가 없으면 제안 자료 초안
    assert f"{topic} 실습 (동향 신규 제안)" in pm and "https://example.test/rel-a" in pm and "미배치" in pm
    assert prop not in st["materials"] and prop not in st.get("approval", {}).get("approved", [])   # 승인·발행 대상 아님
    nid = next(a["new_id"] for a in ts["applied"] if a["topic"] == "GraphRAG")
    mat = st["materials"][nid]
    assert "## 동향 출처와 적용 범위" in mat and "https://example.test/rel-a" in mat and nid not in st["errors"]
    cond = [a for a in ts["applied"] if a.get("conditional") == "EDU-2026-H1-11"]   # 이전 버전 저장소에만 있는 신호
    assert cond and cond[0]["topic"] == "FastMCP"
    item = next(it for it in st["curriculum"]["sessions"] if it["new_id"] == cond[0]["new_id"])
    assert item["action"] == "수정"            # 전문 기준: 후속 H2-07 본문도 FastMCP를 직접 다뤄 마이그레이션 게이트에 걸림
    assert "이 저장소를 다시 쓰면 교체" in st["materials"][item["new_id"]]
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


def test_rule_extraction_drops_known_false_positives():
    """11/29 실수집본에서 나온 오탐 패턴(합성 문장으로 재현)."""
    from edurenew.trends import extract_rule
    text = ("* Remove the GitHub API cache-bust from the docker images (#49351) by @someone\n"
            "* Remove no_grad decorator on all _init_weights (#50831) by @someone\n"
            "**Two new `DeprecationWarning`s** (#3431, #3451)\n"
            "`modeling_attn_mask_utils.py` has been removed.\n"
            "The old `mcp.shared.version` module was removed.\n"
            "### Cache renaming: `past_key_values` → `cache` (#50585)\n"
            "* Remove old_helper because the code moved (#123)\n"          # 'because'의 use, 'use the'는 대체 표현이 아님
            "* Removed unused_param and use the default (#45)\n")
    ents = {e["entity"]: e for e in extract_rule([{"source": "github:x/y", "url": "https://example.test/r", "text": text}], CFG)}
    assert not {"live:GitHub", "live:no_grad", "live:DeprecationWarning", "live:old_helper", "live:unused_param"} & set(ents)
    assert ents["live:modeling_attn_mask_utils.py"]["match"] == ["modeling_attn_mask_utils.py"]  # 'py'로 잘리지 않음
    assert ents["live:mcp.shared.version"]["match"] == ["mcp.shared.version"]
    assert ents["live:past_key_values"]["official_replacement"]["by"] == "cache"         # 대체가 있는 PR 줄은 유지


RSS = """<rss><channel>
<item><title>Agents get structured outputs</title><link>https://news.test/a1</link><pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>
<description>short</description></item>
<item><title>Second</title><link>https://news.test/a2</link><description>Feed summary only</description></item>
</channel></rss>"""


def test_news_feed_counts_for_topics_but_not_deprecations():
    c = cfg_t()
    c["trends"].update({"news_feeds": ["https://www.news.test/feed"], "news_articles": 2,
                        "watch_topics": {"구조화 출력": ["structured output"], "GraphRAG": ["GraphRAG"]}})

    def fetch(url):
        if url.endswith("/feed"):
            return RSS
        if url.endswith("/a1"):
            return "<p>The old `FastJSON` helper is deprecated in favor of `StructOut`. Structured output for agents. GraphRAG too.</p>"
        if url.endswith("/a2"):
            raise OSError("article blocked")
        return fake_fetch(url)

    items = collect(c, fetch=fetch)
    news = [i for i in items if i["source"] == "news:news.test"]
    assert [i["published"] for i in news] == ["2026-12-01", ""] and news[1]["text"].endswith("Feed summary only")
    t = build_trends(c, items)
    assert "live:FastJSON" not in {e["entity"] for e in t["entities"]}      # 뉴스는 지원 중단 근거 아님
    g = next(x for x in t["emerging_topics"] if x["topic"] == "GraphRAG")    # 공식 2곳 + 뉴스 1곳
    assert "뉴스 1" in g["signals"][0]
    assert "구조화 출력" not in {x["topic"] for x in t["emerging_topics"]}   # 뉴스 1호만으로는 신규 주제 아님


def test_llm_takes_only_new_concepts_from_news():
    item = {"source": "news:news.test", "url": "https://news.test/a1", "text": "Agents now use the Skills format widely. "
            "The legacy FastJSON helper was replaced by StructOut in the SDK."}

    class FakeLLM:
        online = True

        def complete(self, system, prompt):
            return json.dumps([{"kind": "replaced", "symbol": "FastJSON", "replacement": "StructOut",
                                "quote": "The legacy FastJSON helper was replaced by StructOut"},
                               {"kind": "new_concept", "symbol": "Agent Skills", "replacement": None,
                                "quote": "Agents now use the Skills format widely"}])

    ents, concepts, _ = extract_llm([item], cfg_t(), FakeLLM())
    assert ents == [] and concepts == ["Agent Skills"]
