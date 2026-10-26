import os

from muezza.config.data_migration import MARKER, resolve_data_dir


def _legacy(tmp_path):
    legacy = tmp_path / "SteamLoginTool_CLI"
    (legacy / "logs").mkdir(parents=True)
    (legacy / "tokens.json").write_bytes(b"\x01\x00\x00\x00encrypted-vault")
    (legacy / "settings.json").write_text('{"vault_mode": "password", "vault_pw_wrap": "ab"}', encoding="utf-8")
    (legacy / "logs" / "warestore.log").write_text("old log", encoding="utf-8")
    (legacy / "stray.tmp").write_text("half-written", encoding="utf-8")
    return legacy


def test_first_start_copies_everything_and_keeps_the_original(tmp_path):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Muezza"
    assert resolve_data_dir(str(new), str(legacy)) == str(new)
    assert (new / "tokens.json").read_bytes() == b"\x01\x00\x00\x00encrypted-vault"
    assert "vault_pw_wrap" in (new / "settings.json").read_text(encoding="utf-8")
    assert (new / "logs" / "warestore.log").exists()
    assert (new / MARKER).exists()
    assert not (new / "stray.tmp").exists()  # temp leftovers aren't carried over
    # The WareStore folder is untouched — a complete backup.
    assert (legacy / "tokens.json").read_bytes() == b"\x01\x00\x00\x00encrypted-vault"
    assert not os.path.exists(str(new) + ".migrating")


def test_an_existing_muezza_folder_is_never_overwritten(tmp_path):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Muezza"
    new.mkdir()
    (new / "tokens.json").write_bytes(b"newer vault")
    assert resolve_data_dir(str(new), str(legacy)) == str(new)
    assert (new / "tokens.json").read_bytes() == b"newer vault"


def test_no_warestore_data_means_a_fresh_muezza_folder(tmp_path):
    new = tmp_path / "Muezza"
    assert resolve_data_dir(str(new), str(tmp_path / "missing")) == str(new)
    assert not new.exists()  # created later, by the first write


def test_a_failed_copy_falls_back_to_the_old_folder(tmp_path, monkeypatch):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Muezza"

    def broken_copy(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr("shutil.copytree", broken_copy)
    assert resolve_data_dir(str(new), str(legacy)) == str(legacy)
    assert not new.exists() and not os.path.exists(str(new) + ".migrating")
    assert (legacy / "tokens.json").exists()


def test_an_empty_muezza_folder_is_filled(tmp_path):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Muezza"
    new.mkdir()
    assert resolve_data_dir(str(new), str(legacy)) == str(new)
    assert (new / "tokens.json").exists()
