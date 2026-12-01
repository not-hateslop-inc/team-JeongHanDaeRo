import json

from edurenew.snapshot import load_config


def test_local_notion_settings_do_not_change_tracked_configuration(tmp_path, monkeypatch):
    path = tmp_path / "local.json"
    path.write_text(json.dumps({"notion": {"sessions_db": "local-read", "publish": {"sessions_db": "local-write"}}}), encoding="utf-8")
    monkeypatch.delenv("EDURENEW_NOTION_CONFIG", raising=False)
    original = load_config()
    monkeypatch.setenv("EDURENEW_NOTION_CONFIG", str(path))
    actual = load_config()
    assert actual["notion"]["sessions_db"] == "local-read"
    assert actual["notion"]["publish"]["sessions_db"] == "local-write"
    assert actual["notion"]["allow_write"] is False
    monkeypatch.delenv("EDURENEW_NOTION_CONFIG")
    assert load_config() == original
