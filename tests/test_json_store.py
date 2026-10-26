import json

from muezza.infrastructure.persistence.json_store import JsonStore
from muezza.infrastructure.persistence.settings_repository import SettingsRepository


def test_missing_file_returns_the_default(tmp_path):
    assert JsonStore(str(tmp_path / "x.json")).read({"a": 1}) == {"a": 1}


def test_each_write_keeps_the_previous_document(tmp_path):
    store = JsonStore(str(tmp_path / "x.json"))
    store.write({"v": 1})
    store.write({"v": 2})
    assert json.loads((tmp_path / "x.json.bak").read_text(encoding="utf-8")) == {"v": 1}
    assert store.read() == {"v": 2}


def test_a_corrupt_document_is_read_from_its_backup(tmp_path):
    store = JsonStore(str(tmp_path / "x.json"))
    store.write({"vault_mode": "password", "vault_pw_wrap": "abc"})
    store.write({"vault_mode": "password", "vault_pw_wrap": "abc", "x": 1})
    (tmp_path / "x.json").write_text("{ truncated", encoding="utf-8")
    assert store.read() == {"vault_mode": "password", "vault_pw_wrap": "abc"}


def test_a_corrupt_document_never_replaces_a_good_backup(tmp_path):
    store = JsonStore(str(tmp_path / "x.json"))
    store.write({"v": 1})
    store.write({"v": 2})
    (tmp_path / "x.json").write_text("garbage", encoding="utf-8")
    store.write({"v": 3})  # the garbage must not become the backup
    assert json.loads((tmp_path / "x.json.bak").read_text(encoding="utf-8")) == {"v": 1}


def test_a_non_object_document_falls_back_instead_of_crashing(tmp_path):
    (tmp_path / "settings.json").write_text("[1, 2, 3]", encoding="utf-8")
    settings = SettingsRepository(str(tmp_path / "settings.json")).load()
    assert settings["vault_mode"] == "dpapi"  # defaults, no TypeError
