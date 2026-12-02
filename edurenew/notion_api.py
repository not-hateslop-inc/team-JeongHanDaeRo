"""노션 공식 API 최소 클라이언트 (추가 패키지 없음, urllib).

- 토큰: 환경변수 NOTION_TOKEN (팀 워크스페이스 내부 integration). 저장소에 올리지 않는다.
- 대상: 팀 워크스페이스에 '복제한' 사본만. 해커톤 원본은 읽기 전용이라 쓰지 않는다.
- API 버전: config.yaml notion.api_version (기본 2022-06-28 — databases/{id}/query 사용).
- 속도 제한(평균 초당 3회): 호출 간격 0.35초, 429·5xx는 Retry-After 만큼 기다려 재시도.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

BASE = "https://api.notion.com/v1"


class NotionError(RuntimeError):
    pass


def notion_id(url_or_id: str) -> str:
    """노션 URL·ID → 하이픈 있는 UUID. 경로 마지막 조각의 끝 32자리 16진수를 쓰고, '?v=' 뒤 view id는 무시."""
    seg = (url_or_id or "").split("?")[0].rstrip("/").split("/")[-1]
    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$", seg, re.I) or \
        re.search(r"([0-9a-f]{32})$", seg, re.I)
    if not m:
        raise NotionError(f"노션 ID를 찾지 못함: {url_or_id!r}")
    h = m.group(1).replace("-", "").lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


class NotionClient:
    def __init__(self, token: str | None = None, version: str = "2022-06-28", min_interval: float = 0.35,
                 timeout: int = 30, max_retries: int = 3, transport=None):
        self.token = token or os.getenv("NOTION_TOKEN")
        if not self.token and transport is None:
            raise NotionError("NOTION_TOKEN이 없습니다 (.env에 노션 내부 integration 토큰을 넣으세요)")
        self.version, self.min_interval, self.timeout, self.max_retries = version, min_interval, timeout, max_retries
        self.transport = transport  # 테스트용: (method, path, body) -> dict
        self._last = 0.0
        self.calls = 0
        self.log: list[dict] = []

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        self.calls += 1
        self.log.append({"method": method, "path": path})
        if self.transport:
            return self.transport(method, path, body)
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(
                BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                headers={"Authorization": f"Bearer {self.token}", "Notion-Version": self.version,
                         "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503) and attempt < self.max_retries:
                    time.sleep(float(e.headers.get("Retry-After", 1 + attempt)))
                    continue
                raise NotionError(f"{method} {path} → HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from None
            except urllib.error.URLError as e:
                if attempt < self.max_retries:
                    time.sleep(1 + attempt)
                    continue
                raise NotionError(f"{method} {path} → 연결 실패: {e.reason}") from None
        raise NotionError(f"{method} {path} 재시도 초과")

    # ---- 읽기 ----
    def query_database(self, database_id: str, filter_: dict | None = None) -> list[dict]:
        out, cursor = [], None
        while True:
            body = {"page_size": 100}
            if cursor:
                body["start_cursor"] = cursor
            if filter_:
                body["filter"] = filter_
            r = self.request("POST", f"/databases/{database_id}/query", body)
            out += r.get("results", [])
            if not r.get("has_more"):
                return out
            cursor = r.get("next_cursor")

    def retrieve_database(self, database_id: str) -> dict:
        return self.request("GET", f"/databases/{database_id}")

    def block_children(self, block_id: str, depth: int = 2) -> list[dict]:
        out, cursor = [], None
        while True:
            q = "?page_size=100" + (f"&start_cursor={cursor}" if cursor else "")
            r = self.request("GET", f"/blocks/{block_id}/children{q}")
            for b in r.get("results", []):
                out.append(b)
                if b.get("has_children") and depth > 1 and b.get("type") not in ("child_page", "child_database"):
                    out += self.block_children(b["id"], depth - 1)
            if not r.get("has_more"):
                return out
            cursor = r.get("next_cursor")

    # ---- 쓰기 (팀 사본 전용) ----
    def create_page(self, parent: dict, properties: dict, children: list[dict] | None = None, *, icon: dict | None = None) -> dict:
        children = children or []
        body = {"parent": parent, "properties": properties, "children": children[:100]}
        if icon:
            body["icon"] = icon
        page = self.request("POST", "/pages", body)
        for i in range(100, len(children), 100):
            self.request("PATCH", f"/blocks/{page['id']}/children", {"children": children[i:i + 100]})
        return page

    def create_database(self, parent_page_id: str, title: str, properties: dict) -> dict:
        return self.request("POST", "/databases", {"parent": {"type": "page_id", "page_id": parent_page_id},
                                                    "title": rich(title), "properties": properties})

    def update_database(self, database_id: str, properties: dict) -> dict:
        return self.request("PATCH", f"/databases/{database_id}", {"properties": properties})

    def update_page(self, page_id: str, properties: dict, *, icon: dict | None = None) -> dict:
        body = {"properties": properties}
        if icon:
            body["icon"] = icon
        return self.request("PATCH", f"/pages/{page_id}", body)

    def replace_children(self, page_id: str, children: list[dict]) -> None:
        for b in self.block_children(page_id, depth=1):
            self.request("DELETE", f"/blocks/{b['id']}")
        for i in range(0, len(children), 100):
            self.request("PATCH", f"/blocks/{page_id}/children", {"children": children[i:i + 100]})

    def add_comment(self, page_id: str, text: str) -> dict:
        return self.request("POST", "/comments", {"parent": {"page_id": page_id}, "rich_text": rich(text)})


# ---- 변환 ----
def rich(s: str) -> list[dict]:
    s = s or ""
    return [{"type": "text", "text": {"content": s[i:i + 1900]}} for i in range(0, max(len(s), 1), 1900)]


def plain(r: list[dict] | None) -> str:
    return "".join((t.get("plain_text") or (t.get("text") or {}).get("content") or "") for t in (r or []))


def prop_value(p: dict | None):
    """노션 속성 → 파이썬 값. relation은 page id 목록."""
    if not p:
        return None
    t = p.get("type")
    v = p.get(t)
    if t in ("title", "rich_text"):
        return plain(v)
    if t in ("select", "status"):
        return (v or {}).get("name")
    if t == "multi_select":
        return [x["name"] for x in v or []]
    if t == "date":
        return (v or {}).get("start")
    if t in ("checkbox", "number", "url", "email", "created_time", "last_edited_time"):
        return v
    if t == "relation":
        return [x["id"] for x in v or []]
    if t == "people":
        return ", ".join(x.get("name", "") for x in v or [])
    if t == "formula":
        return (v or {}).get((v or {}).get("type"))
    if t == "rollup":
        return (v or {}).get("number") if (v or {}).get("type") == "number" else len((v or {}).get("array", []))
    return None


def block_text(b: dict) -> str:
    t = b.get("type", "")
    body = b.get(t) or {}
    txt = plain(body.get("rich_text"))
    if t.startswith("heading"):
        return f"\n## {txt}"
    if t in ("bulleted_list_item", "numbered_list_item", "to_do"):
        return f"- {txt}"
    if t == "table_row":
        return " | ".join(plain(c) for c in body.get("cells", []))
    if t == "code":
        return f"```\n{txt}\n```"
    return txt


def md_to_blocks(md: str) -> list[dict]:
    """표·코드·접기·링크를 Notion의 해당 블록으로 변환한다."""
    def inline(text):
        out, last = [], 0
        pattern = r"\[([^\]]+)\]\((https?://[^\s)]+)\)|\*\*([^*]+)\*\*|`([^`]+)`"
        for match in re.finditer(pattern, text):
            out += rich(text[last:match.start()]) if match.start() > last else []
            if match[1]:
                out += [{"type": "text", "text": {"content": match[1], "link": {"url": match[2]}}}]
            else:
                fragment = rich(match[3] or match[4])
                for part in fragment:
                    part["annotations"] = {"bold": bool(match[3]), "code": bool(match[4])}
                out += fragment
            last = match.end()
        out += rich(text[last:]) if last < len(text) else []
        return out or rich("")

    def cells(line):
        return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]

    blocks, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        s = lines[i].rstrip()
        if not s.strip():
            i += 1
            continue
        if s.startswith("<details>"):
            summary = "참고 정보"
            content = []
            i += 1
            while i < len(lines) and lines[i].strip() != "</details>":
                m = re.fullmatch(r"<summary>(.*?)</summary>", lines[i].strip())
                if m:
                    summary = m[1]
                else:
                    content.append(lines[i])
                i += 1
            blocks.append({"type": "toggle", "toggle": {"rich_text": inline(summary), "children": md_to_blocks("\n".join(content))}})
        elif s.startswith("```"):
            language = s[3:].strip()
            language = language if language in ("python", "bash", "json", "javascript", "typescript", "sql", "yaml", "markdown") else "plain text"
            code = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            blocks.append({"type": "code", "code": {"rich_text": rich("\n".join(code)), "language": language}})
        elif "|" in s and i + 1 < len(lines) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells(lines[i + 1])):
            width = len(cells(s))
            rows = [cells(s)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(cells(lines[i]))
                i += 1
            blocks.append({"type": "table", "table": {"table_width": width, "has_column_header": True,
                           "has_row_header": False, "children": [
                               {"type": "table_row", "table_row": {"cells": [inline(c) for c in (row + [""] * width)[:width]]}}
                               for row in rows]}})
            continue
        else:
            heading = re.match(r"^(#{1,3})\s+(.*)", s)
            todo = re.match(r"^\s*- \[([ xX])\] (.*)", s)
            numbered = re.match(r"^\s*\d+\.\s+(.*)", s)
            if heading:
                kind, text = f"heading_{len(heading[1])}", heading[2]
            elif todo:
                kind, text = "to_do", todo[2]
            elif numbered:
                kind, text = "numbered_list_item", numbered[1]
            elif s.lstrip().startswith("- "):
                kind, text = "bulleted_list_item", s.lstrip()[2:]
            elif s.startswith("> "):
                kind, text = "quote", s[2:]
            else:
                kind, text = "paragraph", s
            body = {"rich_text": inline(text)}
            if todo:
                body["checked"] = todo[1].lower() == "x"
            blocks.append({"type": kind, kind: body})
        i += 1
    return blocks
