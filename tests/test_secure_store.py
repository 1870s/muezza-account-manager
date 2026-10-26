import json
import os

from muezza.infrastructure.persistence import vault_crypto
from muezza.infrastructure.persistence.secure_store import SecureJsonStore
from muezza.infrastructure.persistence.token_repository import TokenRepository

_KEY = vault_crypto.derive_key("test-pw", b"0" * 16, 1000)
_KEY2 = vault_crypto.derive_key("other-pw", b"0" * 16, 1000)


def test_roundtrip_encrypts_on_disk(tmp_path):
    path = str(tmp_path / "tokens.json")
    store = SecureJsonStore(path)
    store.write({"76561": {"username": "alice", "token": "eyHEADER.body.sig"}})

    raw = (tmp_path / "tokens.json").read_bytes()
    assert b"eyHEADER.body.sig" not in raw  # not stored in plaintext
    assert raw[:4] == b"\x01\x00\x00\x00"  # DPAPI blob header

    assert store.read()["76561"]["token"] == "eyHEADER.body.sig"


def test_missing_file_returns_default(tmp_path):
    store = SecureJsonStore(str(tmp_path / "nope.json"))
    assert store.read() == {}
    assert store.read({"a": 1}) == {"a": 1}


def test_legacy_plaintext_is_migrated(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps({"111": {"token": "plain.jwt.value"}}), encoding="utf-8")

    store = SecureJsonStore(str(path))
    assert store.read()["111"]["token"] == "plain.jwt.value"

    raw = path.read_bytes()
    assert b"plain.jwt.value" not in raw  # re-saved encrypted
    assert store.read()["111"]["token"] == "plain.jwt.value"  # still readable


def test_empty_file_returns_default(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_bytes(b"")
    assert SecureJsonStore(str(path)).read() == {}


# --- master-password (AES) mode ---


def test_password_mode_roundtrip_and_format(tmp_path):
    path = tmp_path / "tokens.json"
    store = SecureJsonStore(str(path), key=_KEY)
    store.write({"a": {"token": "eyX.y.z"}})
    raw = path.read_bytes()
    assert raw[:4] == b"WSV1"  # AES vault header
    assert b"eyX.y.z" not in raw
    assert store.read()["a"]["token"] == "eyX.y.z"


def test_locked_vault_without_key_returns_default(tmp_path):
    path = tmp_path / "tokens.json"
    SecureJsonStore(str(path), key=_KEY).write({"a": 1})
    assert SecureJsonStore(str(path)).read() == {}  # no key -> locked
    assert SecureJsonStore(str(path), key=_KEY2).read() == {}  # wrong key -> fails closed


def test_dpapi_upgrades_to_password_on_read(tmp_path):
    path = tmp_path / "tokens.json"
    SecureJsonStore(str(path)).write({"a": {"token": "t"}})  # DPAPI
    assert path.read_bytes()[:4] != b"WSV1"
    store = SecureJsonStore(str(path), key=_KEY)
    assert store.read()["a"]["token"] == "t"  # reads DPAPI, re-saves AES
    assert path.read_bytes()[:4] == b"WSV1"


def test_repo_rekey_both_directions(tmp_path):
    repo = TokenRepository(path=str(tmp_path / "tok.json"))
    repo.store("s", "u", "eyA.b.c")  # DPAPI
    repo.rekey(_KEY)  # -> AES
    assert (tmp_path / "tok.json").read_bytes()[:4] == b"WSV1"
    assert repo.load_all()["s"]["token"] == "eyA.b.c"
    repo.rekey(None)  # -> DPAPI
    assert (tmp_path / "tok.json").read_bytes()[:4] != b"WSV1"
    assert repo.load_all()["s"]["token"] == "eyA.b.c"


# --- crash / corruption safety ---


def test_a_write_keeps_the_previous_version_as_backup(tmp_path):
    path = tmp_path / "tokens.json"
    store = SecureJsonStore(str(path))
    store.write({"a": {"token": "one"}})
    store.write({"a": {"token": "two"}})
    backup = SecureJsonStore(str(path) + ".bak").read()
    assert backup["a"]["token"] == "one"


def test_a_corrupt_vault_is_read_from_its_backup(tmp_path):
    path = tmp_path / "tokens.json"
    store = SecureJsonStore(str(path))
    store.write({"a": {"token": "one"}})
    store.write({"a": {"token": "one"}, "b": {"token": "two"}})
    path.write_bytes(b"\x01\x00\x00\x00garbage")  # damaged on disk
    assert store.read() == {"a": {"token": "one"}}  # the last good version before it


def test_a_corrupt_vault_without_backup_is_unavailable_when_strict(tmp_path):
    import pytest

    from muezza.infrastructure.persistence.secure_store import SecureStoreUnavailable

    path = tmp_path / "tokens.json"
    path.write_bytes(b"\x01\x00\x00\x00garbage")
    with pytest.raises(SecureStoreUnavailable):
        SecureJsonStore(str(path)).read(strict=True)


def test_the_backup_is_never_weaker_than_the_active_mode(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps({"a": {"token": "plain.jwt.value"}}), encoding="utf-8")
    repo = TokenRepository(path=str(path))
    repo.rekey(_KEY)  # legacy plaintext -> AES
    bak = (tmp_path / "tokens.json.bak").read_bytes()
    assert bak[:4] == b"WSV1"  # not plaintext, not DPAPI
    assert b"plain.jwt.value" not in bak


def test_update_refuses_to_overwrite_a_vault_it_cannot_read(tmp_path):
    import pytest

    from muezza.infrastructure.persistence.secure_store import SecureStoreUnavailable

    path = tmp_path / "tokens.json"
    SecureJsonStore(str(path), key=_KEY).write({"a": {"token": "keep-me"}})
    before = path.read_bytes()
    locked = TokenRepository(path=str(path))  # no key: the vault is locked
    with pytest.raises(SecureStoreUnavailable):
        locked.store("b", "user", "eyNew.b.c")
    assert path.read_bytes() == before  # untouched, nothing lost
    assert TokenRepository(path=str(path), key=_KEY).load_all() == {"a": {"token": "keep-me"}}


def test_concurrent_stores_never_lose_an_account(tmp_path):
    import threading

    repo = TokenRepository(path=str(tmp_path / "tokens.json"))
    threads = [
        threading.Thread(target=repo.store, args=(f"sid{i}", f"user{i}", f"eyT{i}.b.c"))
        for i in range(12)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(repo.load_all()) == sorted(f"sid{i}" for i in range(12))


def test_update_only_writes_when_something_changed(tmp_path):
    path = tmp_path / "tokens.json"
    repo = TokenRepository(path=str(path))
    repo.store("s", "u", "eyA.b.c")
    stamp = path.stat().st_mtime_ns
    assert repo.update(lambda data: False) is False
    assert path.stat().st_mtime_ns == stamp
    assert repo.remove("missing") is False
