"""테스트용 가짜 노션 — 스냅샷 세션 49건을 노션 API 응답 모양으로 바꿔 돌려준다(네트워크·토큰 없음).
실제 노션 사본과 같은 속성 이름(EDU-ID, 세션명, …)을 쓰고, relation은 page id로 넣는다."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

SNAP = Path(__file__).resolve().parents[1] / "data" / "snapshot"


def _t(s):
    s = s or ""
    return [{"type": "text", "plain_text": s, "text": {"content": s}}]


class FakeNotion:
    def __init__(self, edits: dict | None = None):
        sessions = json.loads((SNAP / "sessions.json").read_text(encoding="utf-8"))["sessions"]
        ctx = json.loads((SNAP / "session_context.json").read_text(encoding="utf-8"))["excerpts"]
        from edurenew.snapshot import _full_text
        ctx = ctx | {k: v for k, v in _full_text()["sessions"].items() if v}  # 실제 사본처럼 원본 전문을 본문으로
        self.db_id = "11111111-2222-3333-4444-555555555555"
        self.pid = {s["edu_id"]: s["notion_page_id"] for s in sessions}
        self.pages, self.blocks, self.comments, self.writes = {}, {}, {}, []
        self.extra_schema = {}
        for s in sessions:
            s = {**s, **(edits or {}).get(s["edu_id"], {})}
            rel = lambda k: {"type": "relation", "relation": [{"id": self.pid[x]} for x in s[k] if x in self.pid]}
            self.pages[s["notion_page_id"]] = {
                "object": "page", "id": s["notion_page_id"], "url": f"https://www.notion.so/{s['notion_page_id'].replace('-', '')}",
                "archived": False, "properties": {
                    "EDU-ID": {"type": "rich_text", "rich_text": _t(s["edu_id"])},
                    "세션명": {"type": "title", "title": _t(s["title"])},
                    "반기": {"type": "select", "select": {"name": s["half"]}},
                    "교육일": {"type": "date", "date": {"start": s["date"]}},
                    "작성일": {"type": "date", "date": {"start": s["written"]}},
                    "난이도": {"type": "select", "select": {"name": s["level"]}},
                    "상태": {"type": "status", "status": {"name": s["status"]}},
                    "주제 계열": {"type": "multi_select", "multi_select": [{"name": f} for f in s["families"]]},
                    "실습 저장소": {"type": "rich_text", "rich_text": _t(s["repo"] or "")},
                    "과제": {"type": "checkbox", "checkbox": s["has_assignment"]},
                    "담당자": {"type": "rich_text", "rich_text": _t(s["owner"])},
                    "담당 부서": {"type": "select", "select": {"name": s["dept"]}},
                    "이전 버전": rel("prev"), "다음 버전": rel("next"), "선수 세션": rel("pre"), "후속 세션": rel("post"),
                    "관련 문서": {"type": "relation", "relation": [{"id": str(uuid.uuid4())} for _ in range(s["related_docs"])]},
                }}
            text = s.get("_body", ctx.get(s["edu_id"], ""))
            self.blocks[s["notion_page_id"]] = [
                {"id": str(uuid.uuid4()), "type": "heading_2", "has_children": False, "heading_2": {"rich_text": _t("왜 이 세션을 하나요")}},
                {"id": str(uuid.uuid4()), "type": "paragraph", "has_children": False, "paragraph": {"rich_text": _t(text)}},
            ]

    def __call__(self, method, path, body):
        if path.startswith("/databases/") and path.endswith("/query"):
            items = list(self.pages.values())
            return {"results": items, "has_more": False}
        if path.startswith("/databases/"):
            if method == "PATCH":
                self.extra_schema.update({k: {"type": next(iter(v)), **v} for k, v in body["properties"].items()})
            return {"properties": {**{k: {"type": v["type"]} for k, v in next(iter(self.pages.values()))["properties"].items()}, **self.extra_schema}}
        if path.startswith("/blocks/") and "/children" in path and method == "GET":
            return {"results": self.blocks.get(path.split("/")[2], []), "has_more": False}
        if path.startswith("/comments") and method == "GET":
            pid = path.split("block_id=")[1]
            return {"results": [{"rich_text": _t(c)} for c in self.comments.get(pid, [])]}
        self.writes.append((method, path, body))
        if path.startswith("/pages/") and method == "PATCH":
            self.pages[path.split("/")[2]]["properties"].update(
                {k: {"type": next(iter(v)), **v} for k, v in body["properties"].items()})
            return {}
        if path == "/pages" and method == "POST":
            new = str(uuid.uuid4())
            props = {k: {"type": list(v.keys())[0], **v} for k, v in body["properties"].items()}
            self.pages[new] = {"object": "page", "id": new, "properties": props, "archived": False}
            self.blocks[new] = [{"id": str(uuid.uuid4()), "has_children": False, **b} for b in body.get("children", [])]
            return {"id": new}
        if path.startswith("/blocks/") and path.endswith("/children") and method == "PATCH":
            pid = path.split("/")[2]
            self.blocks.setdefault(pid, []).extend({"id": str(uuid.uuid4()), "has_children": False, **b} for b in body["children"])
            return {}
        if path.startswith("/blocks/") and method == "DELETE":
            bid = path.split("/")[2]
            for k in self.blocks:
                self.blocks[k] = [b for b in self.blocks[k] if b["id"] != bid]
            return {}
        if path == "/comments" and method == "POST":
            self.comments.setdefault(body["parent"]["page_id"], []).append(body["rich_text"][0]["text"]["content"])
            return {"id": str(uuid.uuid4())}
        return {}


class SeparatedNotion:
    """입력과 출력의 행 ID가 다른 사본. 입력으로 쓰면 즉시 실패한다."""
    def __init__(self):
        import copy
        self.source, self.target = FakeNotion(), FakeNotion()
        self.db_id = self.source.db_id
        self.target.db_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        mapping = {pid: str(uuid.uuid4()) for pid in self.target.pages}
        self.target.pages = {mapping[pid]: {**copy.deepcopy(page), "id": mapping[pid]}
                             for pid, page in self.target.pages.items()}
        self.target.blocks = {mapping[pid]: blocks for pid, blocks in self.target.blocks.items()}
        self.target.pid = {eid: mapping[pid] for eid, pid in self.target.pid.items()}
        for page in self.target.pages.values():
            for prop in page["properties"].values():
                if prop["type"] == "relation":
                    prop["relation"] = [{"id": mapping[r["id"]]} for r in prop["relation"] if r["id"] in mapping]
        self.writes = self.target.writes

    def __call__(self, method, path, body):
        pid = path.split("?")[0].split("/")[-1]
        source = self.db_id in path or any(x in path for x in self.source.pages)
        if source:
            assert method == "GET" or (method == "POST" and path.endswith("/query")), "읽기용 사본 쓰기 금지"
            return self.source(method, path, body)
        if path == "/comments" and body:
            assert body["parent"]["page_id"] not in self.source.pages
        result = self.target(method, path, body)
        if method == "GET" and path.startswith("/databases/"):
            for prop in result.get("properties", {}).values():
                if prop.get("type") == "relation":
                    prop.setdefault("relation", {"database_id": self.target.db_id})
        return result
