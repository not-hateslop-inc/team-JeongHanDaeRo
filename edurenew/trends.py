"""AI 동향 수집 → 기술 신호·신규 주제 추출 → 2차 점수·커리큘럼·교육 자료에 반영.

수집 원칙
- 공식 출처만: GitHub releases(공식 저장소), PyPI JSON(공식 패키지 메타데이터), config에 적은 공식 문서·블로그 URL
- 모든 항목에 수집일·URL을 남긴다. 추출 결과는 원문 인용(quote)이 그 원문의 부분문자열일 때만 채택한다.
- LLM이 있으면 LLM으로 추출하고(인용 검증), 없으면 규칙(deprecated / removed / replaced by / in favor of)으로 추출한다.

반영
- 기술 신호(entities): '공식 대체' 근거가 있는 심볼 → signals.json 과 같은 스키마 → 2차 정합 점수 감점 근거
- 신규 주제(emerging_topics): 감시 목록(config trends.watch_topics) 중 여러 출처에 반복 등장한 주제
  → 기존 회차에는 수집 후보로만 표시한다. 교육 필요성과 근거를 검토하기 전 조치·목표·과제를 바꾸지 않는다.
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import date

UA = {"User-Agent": "EduRenew-trend-collector/1.0 (+https://github.com/not-hateslop-inc/team-JeongHanDaeRo)"}

DEPREC_RE = re.compile(r"(\bdeprecat\w*|\bremoved?\b|\breplaced by\b|\bno longer supported\b|\bsunset\b|\brenamed\b|→)", re.I)
BY_RE = re.compile(r"(?:\b(?:in favou?r of|use|replaced by|migrate to|switch to|renamed to)\b|→)\s+`?([A-Za-z_][\w.()]{2,})`?", re.I)
SYM_RE = re.compile(r"`([A-Za-z_][\w.]{2,})(?:\(\))?`|\b([A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+|[a-z]+_[a-z_]+)\b")
STOP = {"await", "async", "import", "return", "self", "None", "True", "False", "print", "the", "this", "that", "support", "version", "python", "package", "feature", "features", "and", "for", "argument",
        "parameter", "parameters", "method", "methods", "function", "functions", "class", "classes", "module", "api",
        "github", "deprecationwarning", "futurewarning", "userwarning"}  # 서비스 이름·파이썬 경고 클래스는 대체된 API가 아님
PR_LINE_RE = re.compile(r"\(#\d+(?:,\s*#\d+)*\)")  # 릴리스 노트의 PR 목록 줄 "* Remove ... (#123) by @x"


def _is_symbol(s: str) -> bool:
    """여러 단어로 된 코드 심볼(대문자 전환·밑줄·점)인지. 한 단어는 다른 글에도 흔해 감점 근거로 쓰지 않는다."""
    return bool(re.search(r"[a-z][A-Z]|_|\.", s))


def validated_replacement(entity: dict) -> dict | None:
    """폐기된 대상과 새 대상을 구별하고, 제거된 호출 형식의 범위를 보존한다.

    인용이 존재한다는 이유로 새 API나 파라미터 전체를 폐기 대상으로 삼지 않는다.
    이 검사는 알려진 오탐을 차단하며 모든 문장의 의미를 검증한다고 주장하지 않는다.
    """
    rep = entity.get("official_replacement") or {}
    quote = rep.get("evidence", "")
    symbol = entity.get("entity", "").removeprefix("live:")
    if not quote or not symbol:
        return None
    preferred = re.search(r"Prefer\s+`([^`]+)`\s+over", quote, re.I)
    if preferred and symbol == preferred[1]:
        return None
    renamed = re.search(r"renamed to\s+(?:@\[)?`([^`]+)`", quote, re.I)
    if renamed and symbol == renamed[1]:
        return None
    by = BY_RE.search(quote)
    if by and symbol == by[1].strip("`."):
        return None
    if symbol == "response_format" and "response_format=(" in quote and "forms" in quote.lower():
        import copy
        entity = copy.deepcopy(entity)
        entity["entity"] = "live:response_format tuple form"
        entity["match"] = ["response_format=("]
        entity["official_replacement"]["by"] = "지원되는 스키마 기반 response_format 형식"
    return entity


# ---------------- 수집 ----------------
def _get(url: str, timeout: int = 20) -> str:
    import os
    h = dict(UA)
    if url.startswith("https://api.github.com") and os.getenv("GITHUB_TOKEN"):
        h["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"  # 비인증은 시간당 60회 제한
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _rss_date(s: str | None) -> str:
    try:
        return parsedate_to_datetime(s).date().isoformat()
    except Exception:
        return ""


def html_to_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(s)).strip()


def collect(cfg: dict, fetch=_get) -> list[dict]:
    """반환: [{source, url, title, published, text}] — fetch는 테스트에서 가짜로 바꾼다."""
    tc = cfg.get("trends", {})
    items, errors = [], []
    for repo in tc.get("github_repos", []):
        url = f"https://api.github.com/repos/{repo}/releases?per_page={tc.get('releases_per_repo', 5)}"
        try:
            for r in json.loads(fetch(url)):
                items.append({"source": f"github:{repo}", "url": r.get("html_url") or url, "title": r.get("name") or r.get("tag_name"),
                              "published": (r.get("published_at") or "")[:10], "text": r.get("body") or ""})
        except Exception as e:  # 한 출처 실패가 전체를 멈추지 않게
            errors.append(f"{url}: {e}")
    for pkg in tc.get("pypi_packages", []):
        url = f"https://pypi.org/pypi/{pkg}/json"
        try:
            j = json.loads(fetch(url))
            info = j.get("info", {})
            rel = j.get("releases", {}).get(info.get("version"), [{}])
            items.append({"source": f"pypi:{pkg}", "url": f"https://pypi.org/project/{pkg}/", "title": f"{pkg} {info.get('version')}",
                          "published": ((rel[0] if rel else {}).get("upload_time") or "")[:10],
                          "text": (info.get("summary") or "") + "\n" + (info.get("description") or "")[:20000],
                          "version": info.get("version")})
        except Exception as e:
            errors.append(f"{url}: {e}")
    for page in tc.get("pages", []):
        try:
            items.append({"source": "page", "url": page, "title": page, "published": "", "text": html_to_text(fetch(page))[:30000]})
        except Exception as e:
            errors.append(f"{page}: {e}")
    for feed in tc.get("news_feeds", []):
        # 뉴스레터는 '요즘 뜨는 주제'만 찾는 보조 출처. 지원 중단 근거(extract_*)에는 쓰지 않는다.
        try:
            root = ET.fromstring(fetch(feed))
            host = urllib.parse.urlsplit(feed).netloc.removeprefix("www.")
            for it in root.findall(".//item")[: tc.get("news_articles", 10)]:
                link, title = it.findtext("link") or feed, it.findtext("title") or ""
                try:
                    body = html_to_text(fetch(link))[:20000]
                except Exception:
                    body = it.findtext("description") or ""  # 본문을 못 읽으면 피드 요약만
                items.append({"source": f"news:{host}", "url": link, "title": title,
                              "published": _rss_date(it.findtext("pubDate")), "text": f"{title}\n{body}"})
        except Exception as e:
            errors.append(f"{feed}: {e}")
    if errors:
        items.append({"source": "_errors", "url": "", "title": "수집 실패", "published": "", "text": "\n".join(errors)})
    return items


# ---------------- 추출 ----------------
def _sentence(text: str, start: int, end: int) -> str:
    a = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    b_dot, b_nl = text.find(".", end), text.find("\n", end)
    cands = [x for x in (b_dot, b_nl) if x != -1]
    b = min(cands) + 1 if cands else len(text)
    return text[a:b].strip()[:300]


def extract_rule(items: list[dict], cfg: dict) -> list[dict]:
    """'지원 중단·제거·대체' 문장에서 코드 심볼(백틱, CamelCase, snake_case)을 뽑는다. 문장 전체가 인용 근거."""
    fam_by_pkg = cfg.get("trends", {}).get("family_by_source", {})
    out, seen = [], set()
    today = cfg.get("reference_date") or date.today().isoformat()
    for it in items:
        if it["source"] == "_errors" or it["source"].startswith("news:"):
            continue
        for sent in re.split(r"(?<=[.!?])\s+|\n+", it["text"]):
            if sent.lstrip().startswith(("#", "//", ">>>", "$ ")) and "`" not in sent.lstrip()[:3] and not sent.lstrip().startswith("##"):
                continue  # 코드 주석·셸 예시는 근거로 쓰지 않음
            if not DEPREC_RE.search(sent):
                continue
            bym = BY_RE.search(sent)
            by = bym.group(1).strip("`.") if bym else None
            if by and (by.lower() in STOP or by.lower() in ("the", "a", "an", "it", "this", "that", "them")):
                bym, by = None, None  # "use the default"처럼 대체 대상이 아닌 일반 단어
            if PR_LINE_RE.search(sent) and not by:
                continue  # 대체 대상이 없는 PR 줄의 remove는 내부 정리(리팩터링·문서 수정)라 API 중단 근거가 아님
            for m in SYM_RE.finditer(sent):
                sym = (m.group(1) or m.group(2) or "").strip("`.")
                if not sym or sym == by or sym.lower() in STOP or len(sym) < 4:
                    continue
                if not _is_symbol(sym):
                    continue  # 한 단어(Context, prompt, httpx)는 다른 글에도 흔해 2차 감점 근거로 쓰지 않음
                if bym and m.start() > bym.start():
                    continue  # 대체 대상 뒤쪽 심볼은 '새 것'
                key = sym.lower()
                if key in seen:
                    break
                seen.add(key)
                quote = sent.strip()[:300]
                last = sym.split(".")[-1]  # mcp.types → types, utils.py → py 처럼 끝 조각이 한 단어면 전체로 매칭
                out.append({
                    "entity": f"live:{sym}", "family": fam_by_pkg.get(it["source"], "Agent"), "match": [last if _is_symbol(last) else sym],
                    "core": False,
                    "official_replacement": {"status": "deprecated", "by": by or "공식 문서 참조", "evidence": quote,
                                             "url": it["url"], "checked": today},
                    "live_evidence": [{"url": it["url"], "quote": quote, "published": it.get("published", "")}],
                })
                break  # 한 문장에서 대상 심볼 1개
    return [valid for entity in out if (valid := validated_replacement(entity)) is not None]


LLM_SYSTEM = ("너는 AI 라이브러리 릴리스 노트에서 교육 자료에 영향을 줄 변화만 뽑는다. 주어진 원문만 근거로 쓴다. "
              "JSON 배열만 출력: [{\"kind\": \"replaced\"|\"new_concept\", \"symbol\": 코드 심볼 또는 개념명, "
              "\"replacement\": 대체 심볼(없으면 null), \"quote\": 원문에서 그대로 복사한 구절(20자 이상)}]")


def extract_llm(items: list[dict], cfg: dict, llm) -> tuple[list[dict], list[str], list[dict]]:
    """LLM 추출 + 인용 검증. 반환: (entities, 새 개념 이름들, 검증 로그)."""
    ents, concepts, logs = [], [], []
    today = cfg.get("reference_date") or date.today().isoformat()
    for it in items:
        if it["source"] == "_errors" or not it["text"].strip():
            continue
        news = it["source"].startswith("news:")  # 뉴스레터는 새 개념만 받고 '대체됨' 신호는 버린다
        text = it["text"][:12000]
        raw = llm.complete(LLM_SYSTEM, f"출처: {it['url']}\n원문:\n{text}")
        try:
            arr = json.loads(re.search(r"\[.*\]", raw or "", re.S).group(0))
        except Exception:
            logs.append({"url": it["url"], "accepted": 0, "rejected": "JSON 파싱 실패"})
            continue
        ok = 0
        for x in arr:
            q = x.get("quote") or ""
            if len(q) < 20 or q not in text:
                continue  # 원문에 없는 인용 → 버림
            ok += 1
            if x.get("kind") == "replaced" and x.get("symbol") and not news:
                ents.append({"entity": f"live:{x['symbol']}", "family": "Agent", "match": [x["symbol"].split(".")[-1]], "core": False,
                             "official_replacement": {"status": "replaced", "by": x.get("replacement") or "공식 문서 참조",
                                                      "evidence": q, "url": it["url"], "checked": today},
                             "live_evidence": [{"url": it["url"], "quote": q, "published": it.get("published", "")}]})
            elif x.get("kind") == "new_concept" and x.get("symbol"):
                concepts.append(x["symbol"])
        logs.append({"url": it["url"], "accepted": ok, "proposed": len(arr)})
    return [valid for entity in ents if (valid := validated_replacement(entity)) is not None], concepts, logs


def emerging(items: list[dict], cfg: dict, extra_concepts: list[str] | None = None) -> list[dict]:
    """감시 주제가 서로 다른 출처 min_sources 곳 이상에 등장하면 신규 주제로 본다."""
    tc = cfg.get("trends", {})
    watch = dict(tc.get("watch_topics", {}))
    for c in extra_concepts or []:
        watch.setdefault(c, [c])
    out = []
    for topic, kws in watch.items():
        hits = []
        for it in items:
            if it["source"] == "_errors":
                continue
            for kw in kws:
                m = re.search(re.escape(kw), it["text"], re.I)
                if m:
                    hits.append({"url": it["url"], "quote": _sentence(it["text"], m.start(), m.end()), "source": it["source"]})
                    break
        # 공식 출처는 저장소·패키지 단위, 뉴스레터는 호(글) 단위로 센다 — 여러 호에 반복되면 '뜨는 주제'.
        if len({h["url"] if h["source"].startswith("news:") else h["source"] for h in hits}) >= tc.get("min_sources", 2):
            news = sum(h["source"].startswith("news:") for h in hits)
            out.append({"topic": topic, "keywords": kws, "signals": [f"출처 {len(hits)}곳에서 언급(공식 {len(hits) - news} · 뉴스 {news})"],
                        "urls": [h["url"] for h in hits][:5], "quotes": [h["quote"] for h in hits][:3]})
    return out


def build_trends(cfg: dict, items: list[dict], llm=None) -> dict:
    ents = extract_rule(items, cfg)
    concepts, logs = [], []
    if llm is not None and getattr(llm, "online", False):
        le, concepts, logs = extract_llm(items, cfg, llm)
        names = {e["entity"].lower() for e in ents}
        ents += [e for e in le if e["entity"].lower() not in names]
    errors = next((i["text"] for i in items if i["source"] == "_errors"), "")
    return {"collected_at": cfg.get("reference_date") or date.today().isoformat(),
            "sources": sorted({i["url"] for i in items if i["source"] != "_errors"}),
            "items": len([i for i in items if i["source"] != "_errors"]), "errors": errors.splitlines() if errors else [],
            "entities": ents, "emerging_topics": emerging(items, cfg, concepts), "llm_validation": logs}


# ---------------- 커리큘럼·자료 반영 ----------------
def _covers(item: dict, snap, kws: list[str]) -> bool:
    text = " ".join([item.get("title", ""), " ".join(item.get("families", [])), snap.context.get(item.get("source") or "", "")])
    return any(re.search(re.escape(k), text, re.I) for k in kws)


def apply_to_curriculum(curriculum: dict, snap, scores: list[dict] | None = None) -> dict:
    """수집 근거(urls)가 있는 신규 주제·기술 신호만 반영한다(스냅샷의 회고 기반 주제는 기존 로직이 처리)."""
    topics = [t for t in snap.signals.get("emerging_topics", []) if t.get("urls")]
    applied, proposals = [], []
    # 1) 이전 버전 실습에 '공식 대체' 신호가 걸린 회차 → 2027 자료에 교체 지시
    live = {e["entity"]: e for e in snap.signals["entities"] if e["entity"].startswith("live:") or e.get("live_evidence")}
    by_id = {r["edu_id"]: r for r in (scores or [])}
    for it in curriculum["sessions"]:
        r = by_id.get(it.get("source") or "")
        if not r:
            continue
        for ent in live.values():
            if not any(ent["entity"] in w for w in r.get("align_why", [])):
                continue
            rep = ent.get("official_replacement") or {}
            url = rep.get("url") or (ent.get("live_evidence") or [{}])[0].get("url", "")
            ch = f"최신 동향 반영: {ent['entity'].replace('live:', '')} → {rep.get('by', '공식 문서 참조')} — 근거 {url}"
            if ch not in it.setdefault("changes", []):
                it["changes"].append(ch)
                it.setdefault("trend_topics", []).append({"topic": f"{ent['entity'].replace('live:', '')} 교체",
                                                          "urls": [url], "quotes": [rep.get("evidence", "")][:1]})
                if it.get("action") == "유지":
                    it["action"] = "보완"
                applied.append({"topic": ent["entity"].replace("live:", ""), "session": it["title"], "new_id": it.get("new_id")})
    # 2) 신호가 이전 버전(앞선 반기)의 실습 저장소에만 있으면: 판정은 바꾸지 않고 '재사용 시 교체' 참고만 붙인다.
    #    후속 회차 본문·저장소에 그 심볼이 없으므로 현재 자료가 낡았다고 단정하지 않는다.
    for it in curriculum["sessions"]:
        seen, stack = set(), list((snap.session(it.get("source") or "") or {}).get("prev", []))
        while stack:
            pid = stack.pop()
            if pid in seen:
                continue
            seen.add(pid)
            stack += (snap.session(pid) or {}).get("prev", [])
            r, prev = by_id.get(pid), snap.session(pid) or {}
            if not r or not prev.get("repo") or prev.get("repo") == it.get("repo"):
                continue
            for ent in live.values():
                if not any(ent["entity"] in w for w in r.get("align_why", [])):
                    continue
                rep = ent.get("official_replacement") or {}
                url = rep.get("url") or (ent.get("live_evidence") or [{}])[0].get("url", "")
                name = ent["entity"].replace("live:", "")
                ch = (f"참고(이전 버전 {pid} 실습 저장소 {prev['repo']}): {name} → {rep.get('by', '공식 문서 참조')} "
                      f"— 이 저장소를 다시 쓰면 교체, 근거 {url}")
                if ch not in it.setdefault("changes", []):
                    it["changes"].append(ch)
                    it.setdefault("trend_topics", []).append({"topic": f"{name} 교체(이전 버전 저장소 재사용 시)",
                                                              "urls": [url], "quotes": [rep.get("evidence", "")][:1]})
                    applied.append({"topic": name, "session": it["title"], "new_id": it.get("new_id"), "conditional": pid})
    for t in topics:
        cov = [it for it in curriculum["sessions"] if _covers(it, snap, t.get("keywords") or [t["topic"]])]
        if not cov:
            # 다루는 회차가 없으면 슬롯 밖 '신규 제안' 회차로 교육자료 초안을 만든다(배치·승인은 노헤슬 안건).
            n = len(proposals) + 1
            item = {"source": None, "title": f"{t['topic']} 실습 (동향 신규 제안)", "families": [], "level": "심화",
                    "repo": None, "action": "신규", "events": [], "pre": [], "slot": None, "llm_heavy": True, "optional": True,
                    "new_id": f"{curriculum.get('target', 'NEXT')}-PROP-{n:02d}",
                    "changes": [f"최신 동향 반영: {t['topic']} — 근거 {t['urls'][0]}"],
                    "trend_topics": [{"topic": t["topic"], "urls": t["urls"][:3], "quotes": t.get("quotes", [])[:2]}]}
            proposals.append({"topic": t["topic"], "urls": t["urls"][:3], "reason": "2027 상반기 초안에 이 주제를 다루는 회차 없음",
                              "item": item})
            continue
        for it in cov[-2:]:  # 가장 뒤(심화) 회차 최대 2개
            it.setdefault("trend_topics", []).append({"topic": t["topic"], "urls": t["urls"][:3], "quotes": t.get("quotes", [])[:2],
                                                       "status": "수집 후보: 교육 필요성·교재 반영을 입증하지 않음"})
            applied.append({"topic": t["topic"], "session": it["title"], "new_id": it.get("new_id")})
    curriculum["trend_applied"] = applied
    curriculum["trend_proposals"] = proposals
    return curriculum
