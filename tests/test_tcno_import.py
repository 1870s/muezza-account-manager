import base64
import json
import os
import time

import pytest

from muezza.application.account_manager.tcno_import import (
    STATUS_ALREADY,
    STATUS_RELOGIN,
    STATUS_RESTORE,
    TcNoImportService,
    avatar_hash_from_url,
)
from muezza.domain.auth.jwt_service import SteamJwtService
from muezza.infrastructure.importers.tcno_reader import TcNoNotFound, read_tcno_steam
from muezza.infrastructure.persistence.metadata_repository import AccountMetadataRepository
from muezza.infrastructure.persistence.secure_store import SecureStoreUnavailable

LISTED = "76561198000000001"      # in Steam's list, session saved in the vault
FORGOTTEN = "76561198000000002"   # not listed, Steam still has a valid session
EXPIRED = "76561198000000003"     # not listed, session expired
NAMELESS = "76561198000000004"    # not listed, login name unknown here
HASH = "a" * 40


def _jwt(sub: str, *, exp_in: int = 3600, iat: int = 1_700_000_000) -> str:
    def enc(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    payload = {"iss": "steam", "aud": ["client", "web"], "sub": sub, "iat": iat,
               "exp": int(time.time()) + exp_in}
    return f"{enc({'alg': 'EdDSA'})}.{enc(payload)}.sig"


def _make_tcno(base, *, forgotten=None):
    os.makedirs(base / "LoginCache" / "Steam" / "VACCache")
    os.makedirs(base / "wwwroot" / "img" / "profiles" / "steam")
    settings = {"FolderPath": "X:\\STEAM", "AccountNotes": {FORGOTTEN: "main smurf"},
                "SteamWebApiKey": "SECRETKEY"}
    (base / "SteamSettings.json").write_text("\ufeff" + json.dumps(settings), encoding="utf-8")
    vac = [{"SteamID": LISTED, "Vac": False, "Ltd": False}, {"SteamID": EXPIRED, "Vac": False, "Ltd": True}]
    (base / "LoginCache" / "Steam" / "VACCache" / "SteamVACCache.json").write_text(json.dumps(vac), encoding="utf-8")
    xml = (
        "<?xml version='1.0' encoding='UTF-8'?><profile><steamID64>{sid}</steamID64>"
        "<steamID><![CDATA[Forgotten Persona]]></steamID>"
        f"<avatarFull><![CDATA[https://avatars.steamstatic.com/{HASH}_full.jpg]]></avatarFull></profile>"
    )
    (base / "LoginCache" / "Steam" / "VACCache" / f"{FORGOTTEN}.xml").write_text(xml.format(sid=FORGOTTEN), encoding="utf-8")
    (base / "wwwroot" / "img" / "profiles" / "steam" / f"{FORGOTTEN}.jpg").write_bytes(b"jpg")
    (base / "wwwroot" / "img" / "profiles" / "steam" / f"{NAMELESS}.jpg").write_bytes(b"jpg")
    if forgotten is not None:
        (base / "LoginCache" / "Steam" / "SteamForgotten.json").write_text(json.dumps(forgotten), encoding="utf-8")


# --- reader --------------------------------------------------------------------


def test_reader_collects_every_known_account_and_its_metadata(tmp_path):
    _make_tcno(tmp_path)
    data = read_tcno_steam(str(tmp_path))
    assert data.steam_folder == "X:\\STEAM"
    by_id = {a.steam_id: a for a in data.accounts}
    assert set(by_id) == {LISTED, FORGOTTEN, EXPIRED, NAMELESS}
    assert by_id[FORGOTTEN].persona == "Forgotten Persona"
    assert by_id[FORGOTTEN].note == "main smurf"
    assert by_id[FORGOTTEN].avatar_file.endswith(f"{FORGOTTEN}.jpg")


def test_reader_never_exposes_the_api_key(tmp_path):
    _make_tcno(tmp_path)
    assert "SECRETKEY" not in repr(read_tcno_steam(str(tmp_path)))


def test_reader_takes_login_names_from_forgotten_accounts(tmp_path):
    _make_tcno(tmp_path, forgotten=[{"SteamId": NAMELESS, "AccountName": "nameless_login"}])
    by_id = {a.steam_id: a for a in read_tcno_steam(str(tmp_path)).accounts}
    assert by_id[NAMELESS].login_name == "nameless_login"


def test_reader_refuses_xml_with_a_doctype(tmp_path):
    _make_tcno(tmp_path)
    bomb = (
        "<?xml version='1.0'?><!DOCTYPE p [<!ENTITY a 'aaaaaaaaaa'>]>"
        "<profile><steamID>&a;</steamID></profile>"
    )
    (tmp_path / "LoginCache" / "Steam" / "VACCache" / f"{FORGOTTEN}.xml").write_text(bomb, encoding="utf-8")
    by_id = {a.steam_id: a for a in read_tcno_steam(str(tmp_path)).accounts}
    assert by_id[FORGOTTEN].persona == ""


def test_reader_reports_a_missing_install(tmp_path):
    with pytest.raises(TcNoNotFound):
        read_tcno_steam(str(tmp_path / "nothing"))


def test_avatar_hash_is_taken_from_the_url_only_when_valid():
    assert avatar_hash_from_url(f"https://avatars.steamstatic.com/{HASH}_full.jpg") == HASH
    assert avatar_hash_from_url("https://example.com/../../evil_full.jpg") == ""


# --- service -------------------------------------------------------------------


class FakeProcess:
    def __init__(self, running=True):
        self.running = running
        self.events = []

    def install_path(self):
        return "X:\\STEAM"

    def is_running(self):
        return self.running

    def kill(self):
        self.events.append("kill")
        self.running = False

    def launch(self, *, open_cs2=False):
        self.events.append("launch")
        self.running = True


class FakeSteam:
    def __init__(self, tokens_by_name):
        self.process = FakeProcess()
        self._tokens = tokens_by_name
        self.restored = []
        self.listed = {LISTED}

    def login_steam_ids(self):
        return set(self.listed)

    def account_names_by_steam_id(self):
        return {LISTED: "listed_login", FORGOTTEN: "forgotten_login", EXPIRED: "expired_login"}

    def connect_cache(self):
        return {"marker": "cache"}

    def cached_session_token(self, name, cache=None):
        assert cache == {"marker": "cache"}  # read once, reused per account
        return self._tokens.get(name, "")

    def merge_token(self, saved, steam_id, name, token):
        if saved.get(steam_id, {}).get("token") == token:
            return False
        saved[steam_id] = {"username": name, "token": token}
        return True

    def restore_login_entry(self, steam_id, name):
        if steam_id in self.listed:
            return False
        self.process.events.append(f"entry:{steam_id}")
        self.listed.add(steam_id)
        self.restored.append(steam_id)
        return True


class FakeVault:
    def __init__(self, data=None, locked=False):
        self.data = dict(data or {})
        self.locked = locked

    def load_all_strict(self):
        if self.locked:
            raise SecureStoreUnavailable("locked")
        return dict(self.data)

    def update(self, mutate):
        if self.locked:
            raise SecureStoreUnavailable("locked")
        data = dict(self.data)
        changed = mutate(data)
        if changed:
            self.data = data
        return changed


@pytest.fixture
def env(tmp_path):
    tcno = tmp_path / "tcno"
    _make_tcno(tcno)
    steam = FakeSteam({
        "listed_login": _jwt(LISTED),
        "forgotten_login": _jwt(FORGOTTEN),
        "expired_login": _jwt(EXPIRED, exp_in=-60),
    })
    vault = FakeVault({LISTED: {"username": "listed_login", "token": _jwt(LISTED)}})
    meta = AccountMetadataRepository(str(tmp_path / "meta.json"))
    service = TcNoImportService(
        steam_login=steam, tokens=vault, metadata=meta, jwt=SteamJwtService(),
        avatar_dir=str(tmp_path / "avatars"),
        reader=lambda _dir: read_tcno_steam(str(tcno)),
    )
    return service, steam, vault, meta, tmp_path


def test_plan_sorts_accounts_into_restore_already_and_relogin(env):
    service, *_ = env
    plan = service.plan()
    status = {c.steam_id: c.status for c in plan.candidates}
    assert status == {
        FORGOTTEN: STATUS_RESTORE,
        LISTED: STATUS_ALREADY,
        EXPIRED: STATUS_RELOGIN,
        NAMELESS: STATUS_RELOGIN,
    }
    assert plan.candidates[0].steam_id == FORGOTTEN  # restorable first
    reasons = {c.steam_id: c.reason for c in plan.candidates}
    assert "expired" in reasons[EXPIRED]
    assert "unknown" in reasons[NAMELESS]


def test_plan_never_puts_tokens_in_its_repr(env):
    service, steam, *_ = env
    plan = service.plan()
    restorable = next(c for c in plan.candidates if c.status == STATUS_RESTORE)
    assert restorable.session_token  # it is held …
    text = repr(plan) + repr(plan.candidates)
    for token in steam._tokens.values():
        assert token not in text  # … but never shown
        assert token.split(".")[1] not in text


def test_plan_writes_nothing(env):
    service, steam, vault, meta, tmp_path = env
    before = dict(vault.data)
    service.plan()
    assert vault.data == before and steam.restored == [] and not os.path.exists(tmp_path / "meta.json")


def test_a_session_for_another_steamid_is_never_imported(env):
    service, steam, *_ = env
    steam._tokens["forgotten_login"] = _jwt(EXPIRED)  # valid, but someone else's
    cand = {c.steam_id: c for c in service.plan().candidates}[FORGOTTEN]
    assert cand.status == STATUS_RELOGIN and "another account" in cand.reason


def test_execute_restores_the_forgotten_account_and_its_metadata(env):
    service, steam, vault, meta, tmp_path = env
    plan = service.plan()
    report = service.execute(plan, [c.steam_id for c in plan.candidates])
    assert vault.data[FORGOTTEN]["username"] == "forgotten_login"
    assert steam.restored == [FORGOTTEN]
    assert steam.process.events == ["kill", f"entry:{FORGOTTEN}", "launch"]
    record = meta.get(FORGOTTEN)
    assert (record.persona, record.avatar_hash, record.note) == ("Forgotten Persona", HASH, "main smurf")
    assert os.path.exists(tmp_path / "avatars" / f"{HASH}.jpg")
    assert report.login_entries_restored == 1 and report.sessions_saved == 1 and not report.errors
    # Relogin-only accounts can't be selected, so nothing was done for them.
    assert EXPIRED not in vault.data and NAMELESS not in vault.data


def test_execute_never_overwrites_existing_data(env):
    service, steam, vault, meta, _ = env
    meta.merge_imported({LISTED: {"persona": "Current Name", "note": "my note"}})
    original_token = vault.data[LISTED]["token"]
    plan = service.plan()
    service.execute(plan, [LISTED])
    assert vault.data[LISTED]["token"] == original_token
    assert meta.get(LISTED).persona == "Current Name" and meta.get(LISTED).note == "my note"
    assert steam.process.events == []  # nothing needed Steam closed


def test_running_twice_creates_no_duplicates(env):
    service, steam, vault, *_ = env
    plan = service.plan()
    service.execute(plan, [FORGOTTEN])
    second = service.plan()
    assert {c.steam_id: c.status for c in second.candidates}[FORGOTTEN] == STATUS_ALREADY
    report = service.execute(second, [FORGOTTEN])
    assert steam.restored == [FORGOTTEN] and report.login_entries_restored == 0
    assert list(vault.data).count(FORGOTTEN) == 1


def test_a_locked_vault_restores_nothing_and_says_so(env):
    service, steam, vault, *_ = env
    vault.locked = True
    plan = service.plan()
    assert plan.vault_available is False
    report = service.execute(plan, [FORGOTTEN])
    assert steam.restored == [] and steam.process.events == []
    assert report.errors and "vault" in report.errors[0]


def test_steam_is_left_alone_when_it_was_not_running(env):
    service, steam, *_ = env
    steam.process.running = False
    plan = service.plan()
    service.execute(plan, [FORGOTTEN])
    assert steam.process.events == [f"entry:{FORGOTTEN}"]


def test_steam_needs_closing_only_for_restored_login_entries(env):
    service, *_ = env
    plan = service.plan()
    assert plan.needs_steam_closed([FORGOTTEN]) is True
    assert plan.needs_steam_closed([LISTED]) is False
