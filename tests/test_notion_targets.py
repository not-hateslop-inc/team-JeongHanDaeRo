import copy
import pytest

from edurenew.notion_api import NotionError
from edurenew.notion_targets import publication_config

SOURCE = "11111111-2222-3333-4444-555555555555"
TARGET = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def test_separate_targets_never_fall_back_to_read_databases():
    cfg = {"sessions_db": SOURCE, "knowledge_db": "22222222-2222-3333-4444-555555555555",
           "publish": {"sessions_db": TARGET}}
    with pytest.raises(NotionError, match="knowledge_db"):
        publication_config(cfg)


@pytest.mark.parametrize("key", ["sessions_db", "knowledge_db", "events_db", "ops_db"])
def test_any_input_database_is_forbidden_as_any_output(key):
    cfg = {"sessions_db": SOURCE, key: SOURCE, "publish": {"sessions_db": TARGET, key: SOURCE}}
    with pytest.raises(NotionError):
        publication_config(cfg)


def test_configuration_is_copied_and_ui_requires_explicit_separation():
    with pytest.raises(NotionError, match="발행용"):
        publication_config({"sessions_db": SOURCE}, require_separate=True)
    cfg = {"sessions_db": SOURCE, "publish": {"sessions_db": TARGET}}
    before = copy.deepcopy(cfg)
    assert publication_config(cfg)["sessions_db"] == TARGET
    assert cfg == before


def test_jeongin_requires_separation_but_hannah_legacy_settings_are_unchanged():
    from edurenew.ui_publish import notion_destination
    legacy = {"sessions_db": SOURCE}
    assert publication_config(legacy) == legacy
    assert SOURCE.replace("-", "") in notion_destination({"source": "notion", "cfg": {"notion": legacy}})["기존 세션 판정"]
    local = {**legacy, "require_separate_publish": True}
    with pytest.raises(NotionError, match="발행용"):
        publication_config(local)
    with pytest.raises(NotionError, match="발행용"):
        notion_destination({"source": "notion", "cfg": {"notion": local}})
    assert "require_separate_publish" not in legacy


def test_document_mapping_requires_unique_full_identity():
    from edurenew.notion_api import rich
    from edurenew.notion_sink import _document_targets
    class Client:
        rows = [{"id": TARGET, "properties": {
            "문서명": {"type": "title", "title": rich("실습 안내")},
            "문서 유형": {"type": "select", "select": {"name": "과제 안내문"}},
            "반기": {"type": "select", "select": {"name": "2026 하반기"}},
            "관련 세션": {"type": "relation", "relation": [{"id": "session-copy"}]},
        }}]
        def query_database(self, db):
            return self.rows
    state = {"doc_scores": [{"doc_id": SOURCE, "title": "실습 안내", "type": "과제 안내문", "half": "2026 하반기", "sessions": ["EDU-01"]}]}
    c = Client()
    assert _document_targets(c, {"knowledge_db": "docs"}, state, {"EDU-01": "session-copy"}) == {SOURCE: TARGET}
    c.rows = c.rows * 2
    with pytest.raises(NotionError, match="유일"):
        _document_targets(c, {"knowledge_db": "docs"}, state, {"EDU-01": "session-copy"})
