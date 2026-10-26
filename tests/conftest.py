import pytest

from muezza.infrastructure.steam import steam_backup


@pytest.fixture(autouse=True)
def _steam_backups_in_tmp(tmp_path, monkeypatch):
    """Steam-file backups go to the test's tmp dir, never the real data folder."""
    monkeypatch.setattr(steam_backup, "BACKUP_DIR", str(tmp_path / "_steam_backups"))
    steam_backup._reset_for_tests()
    yield
    steam_backup._reset_for_tests()
