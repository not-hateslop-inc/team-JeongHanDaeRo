"""세션 '관련 문서'를 숫자(개수)에서 교육·지식 문서 DB 연결로 바꾸고 채운다(가짜 노션)."""
from edurenew.notion_api import NotionClient
from edurenew.notion_ops import link_session_docs

S, D = "11111111111111111111111111111111", "22222222222222222222222222222222"
ORIG = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
txt = lambda v: {"type": "rich_text", "rich_text": [{"plain_text": v}]}


class Fake:
    def __init__(self):
        self.schema = {"관련 문서": {"type": "number", "number": {}}}
        self.writes = []

    def __call__(self, method, path, body):
        if method == "GET" and path == f"/databases/{S}":
            return {"properties": self.schema}
        if method == "PATCH" and path == f"/databases/{S}":
            for k, v in body["properties"].items():
                self.schema.pop(k, None) if v is None else self.schema.__setitem__(k, {"type": "relation", **v})
            self.writes.append(("schema", body["properties"]))
            return {}
        if path == f"/databases/{D}/query":
            return {"results": [{"id": "doc1", "properties": {"원본 ID": txt(ORIG)}}]}
        if path == f"/databases/{S}/query":
            return {"results": [{"id": "s1", "properties": {"EDU-ID": txt("EDU-2026-H2-08")}},
                                {"id": "s2", "properties": {"EDU-ID": txt("EDU-2026-H2-01")}}]}
        if method == "PATCH" and path.startswith("/pages/"):
            self.writes.append((path, body["properties"]))
            return {}
        raise AssertionError(path)


def test_number_column_becomes_relation_and_is_filled_idempotently():
    fake = Fake()
    docs = [{"notion_page_id": ORIG, "sessions": ["EDU-2026-H2-08"]}]
    r = link_session_docs(NotionClient(transport=fake), S, D, docs)
    assert r == {"related_sessions": 1, "related_links": 1}
    assert fake.schema["관련 문서"]["type"] == "relation"
    assert ("/pages/s1", {"관련 문서": {"relation": [{"id": "doc1"}]}}) in fake.writes
    assert not any(w[0] == "/pages/s2" for w in fake.writes)       # 원본에 연결 문서가 없는 회차는 건드리지 않음
    schema_writes = len([w for w in fake.writes if w[0] == "schema"])
    link_session_docs(NotionClient(transport=fake), S, D, docs)       # 두 번째 실행: 열을 다시 지우지 않음
    assert len([w for w in fake.writes if w[0] == "schema"]) == schema_writes
