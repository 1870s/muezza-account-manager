import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5.QtWidgets import QApplication, QWidget

from muezza.domain.steam.services.vdf_patcher import VdfPatcher
from muezza.presentation.account_manager.features.login.steam_sign_in import SteamSignInCoordinator

LOGINUSERS = (
    '"users"\n{\n'
    '\t"76561198000000001"\n\t{\n\t\t"AccountName"\t\t"main"\n\t\t"MostRecent"\t\t"1"\n\t}\n'
    '\t"76561198000000002"\n\t{\n\t\t"AccountName"\t\t"alt"\n\t\t"MostRecent"\t\t"0"\n\t}\n'
    "}\n"
)


@pytest.fixture(scope="module")
def _app():
    return QApplication.instance() or QApplication([])


# --- Steam side -----------------------------------------------------------------


def test_clear_most_recent_leaves_no_next_login():
    out = VdfPatcher().clear_most_recent(LOGINUSERS)
    assert '"MostRecent"\t\t"1"' not in out and out.count('"MostRecent"\t\t"0"') == 2
    assert '"AccountName"\t\t"main"' in out  # nothing else touched


class _Registry:
    def __init__(self, user):
        self.user = user

    def autologin_user(self):
        return self.user

    def set_autologin_user(self, name):
        self.user = name

    def set_autologin_with_remember(self, name):
        self.user = name


class _Process:
    def __init__(self, steam_dir):
        self.steam_dir = steam_dir
        self.killed = 0

    def install_path(self):
        return self.steam_dir

    def local_vdf_path(self):
        return os.path.join(self.steam_dir, "local.vdf")

    def is_running(self):
        return False

    def kill(self):
        self.killed += 1

    def launch(self, *, open_cs2=False):
        pass

    def launch_with_spoofer(self, injector_path, *, open_cs2=False):
        pass


def _service(tmp_path, autologin="main"):
    from muezza.domain.auth.jwt_service import SteamJwtService
    from muezza.domain.accounts.services.token_parser import TokenParser
    from muezza.domain.steam.services.login_service import SteamLoginService
    from muezza.infrastructure.steam.vdf_file_gateway import VdfFileGateway

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "loginusers.vdf").write_text(LOGINUSERS, encoding="utf-8")
    registry, process = _Registry(autologin), _Process(str(tmp_path))
    service = SteamLoginService(
        process=process, files=VdfFileGateway(), crypto=None, registry=registry, persona=None,
        tokens=None, jwt=SteamJwtService(), parser=TokenParser(),
    )
    return service, registry, process


def test_prepare_new_sign_in_closes_steam_and_clears_the_next_login(tmp_path):
    service, registry, process = _service(tmp_path)
    assert service.prepare_new_sign_in() == "main"
    assert process.killed == 1 and registry.user == ""
    text = (tmp_path / "config" / "loginusers.vdf").read_text(encoding="utf-8")
    assert '"MostRecent"\t\t"1"' not in text
    assert '"76561198000000001"' in text and '"76561198000000002"' in text  # every account kept


def test_restore_autologin_only_when_steam_set_none(tmp_path):
    service, registry, _ = _service(tmp_path)
    service.prepare_new_sign_in()
    service.restore_autologin("main")
    assert registry.user == "main"
    registry.user = "new_account"  # Steam signed someone in meanwhile
    service.restore_autologin("main")
    assert registry.user == "new_account"


# --- grid -------------------------------------------------------------------------


def _grid(n):
    from PyQt5.QtGui import QPixmap  # noqa: F401
    from muezza.presentation.account_manager.ui.accounts.account_grid import AccountGrid

    grid = AccountGrid()
    grid.populate(
        [{"steamid": str(76561198000000000 + i), "account_name": f"a{i}"} for i in range(n)], None
    )
    return grid


def test_plus_tile_follows_the_last_card(_app):
    grid = _grid(6)
    index = grid._grid.indexOf(grid.add_tile)
    row, col, _rs, _cs = grid._grid.getItemPosition(index)
    assert (row, col) == (1, 2) and grid.slot_count() == 7
    assert not grid.add_tile.isHidden()


def test_plus_tile_alone_in_an_empty_grid(_app):
    grid = _grid(0)
    assert grid.slot_count() == 1 and not grid.add_tile.isHidden()


def test_plus_tile_hides_while_searching(_app):
    grid = _grid(3)
    grid.filter_accounts("a1")
    assert grid.add_tile.isHidden() and grid.slot_count() == 1
    grid.filter_accounts("")
    assert not grid.add_tile.isHidden() and grid.slot_count() == 4


def test_tile_click_asks_to_add(_app):
    grid = _grid(1)
    fired = []
    grid.add_requested.connect(lambda: fired.append(True))
    grid.add_tile.clicked.emit()
    assert fired == [True]


# --- watching for the sign-in --------------------------------------------------------


class FakeCtrl:
    def __init__(self):
        self.tokens = {"76561198000000001": {"token": "t1", "username": "main"}}
        self.accounts = [{"steamid": "76561198000000001", "account_name": "main", "timestamp": 100}]
        self.restored = []

    def extract_tokens_from_steam(self):
        return 0

    def load_tokens(self):
        return dict(self.tokens)

    def list_steam_accounts(self):
        return [dict(a) for a in self.accounts]

    def restore_steam_autologin(self, name):
        self.restored.append(name)

    def steam_running(self):
        return False


def _watching(_app, settings=None):
    ctrl = FakeCtrl()
    log = {"waiting": [], "status": [], "reloads": 0, "checked": []}
    coord = SteamSignInCoordinator(
        QWidget(), ctrl, settings if settings is not None else {"account_check_on_add": True},
        set_waiting=log["waiting"].append,
        set_status=log["status"].append,
        reload_accounts=lambda: log.__setitem__("reloads", log["reloads"] + 1),
        check_accounts=log["checked"].append,
        is_busy=lambda: False,
    )
    # What start() + the worker leave behind, without closing a real Steam.
    import time

    coord._waiting = True
    coord._started = time.monotonic()
    coord._start_ts = 1_000
    coord._vault_before = set(ctrl.tokens)
    coord._previous_autologin = "main"
    return coord, ctrl, log


def test_a_new_account_with_a_saved_session_is_added_and_checked(_app):
    coord, ctrl, log = _watching(_app)
    coord._poll()
    assert coord.waiting  # nothing yet
    ctrl.accounts.append({"steamid": "76561198000000009", "account_name": "fresh", "timestamp": 1_010})
    ctrl.tokens["76561198000000009"] = {"token": "t9", "username": "fresh"}
    coord._poll()
    assert not coord.waiting and log["waiting"][-1] is False
    assert log["reloads"] == 1 and "fresh" in log["status"][-1]
    assert [a["steamid"] for a in log["checked"][0]] == ["76561198000000009"]
    assert ctrl.restored == []  # Steam now auto-logs the new account itself


def test_no_check_when_check_on_add_is_off(_app):
    coord, ctrl, log = _watching(_app, settings={"account_check_on_add": False})
    ctrl.accounts.append({"steamid": "76561198000000009", "account_name": "fresh", "timestamp": 1_010})
    ctrl.tokens["76561198000000009"] = {"token": "t9"}
    coord._poll()
    assert not coord.waiting and log["checked"] == []


def test_signed_in_without_a_session_shows_the_card_then_explains(_app):
    import time

    coord, ctrl, log = _watching(_app)
    ctrl.accounts.append({"steamid": "76561198000000009", "account_name": "fresh", "timestamp": 1_010})
    coord._poll()
    assert coord.waiting and log["reloads"] == 1  # card shown already
    coord._first_seen = time.monotonic() - coord.NO_SESSION_HINT_S - 1
    coord._poll()
    assert "Remember me" in log["status"][-1] and coord.waiting
    coord._poll()
    assert log["reloads"] == 1  # shown once, not reloaded on every tick


def test_signing_into_a_known_account_again_counts(_app):
    coord, ctrl, log = _watching(_app)
    ctrl.accounts[0]["timestamp"] = 1_020  # freshly signed in, session already in the vault
    coord._poll()
    assert not coord.waiting and "main" in log["status"][-1]


def test_cancel_restores_the_auto_login(_app):
    coord, ctrl, log = _watching(_app)
    coord.cancel()
    assert not coord.waiting and ctrl.restored == ["main"] and log["waiting"][-1] is False


def test_waiting_stops_after_the_time_limit(_app):
    import time

    coord, ctrl, log = _watching(_app)
    coord._started = time.monotonic() - coord.TIMEOUT_S - 1
    coord._poll()
    assert not coord.waiting and ctrl.restored == ["main"] and "15 minutes" in log["status"][-1]
