from __future__ import annotations

import json

from mlc_backend.settings import ensure_config_files


def test_packaged_defaults_initialize_user_config_directory(tmp_path) -> None:
    ensure_config_files(tmp_path)
    settings = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    rules = json.loads((tmp_path / "rules.json").read_text(encoding="utf-8"))
    assert settings["http_host"] == "127.0.0.1"
    assert settings["youtube_enabled"] is False
    assert settings["twitch_enabled"] is False
    assert any(rule["platform"] == "twitch" for rule in rules["rules"])
