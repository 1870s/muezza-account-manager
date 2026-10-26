from muezza.infrastructure.persistence import vault_crypto
from muezza.infrastructure.persistence.secure_store import SecureJsonStore
from muezza.infrastructure.persistence.token_repository import vault_file_is_password_protected
from muezza.presentation.account_manager.support.vault_unlock import resolve_vault_mode


def test_first_launch_sets_up():
    assert resolve_vault_mode({"vault_setup_done": False}, password_blob=False) == "setup"


def test_dpapi_mode_needs_no_prompt():
    assert resolve_vault_mode({"vault_setup_done": True, "vault_mode": "dpapi"}, False) == "dpapi"


def test_password_mode_unlocks():
    settings = {"vault_setup_done": True, "vault_mode": "password", "vault_pw_wrap": "ab"}
    assert resolve_vault_mode(settings, password_blob=True) == "unlock"


def test_crash_after_reencrypting_but_before_saving_the_mode_is_repaired():
    # Wraps are saved first, so they exist; the mode still says DPAPI.
    settings = {"vault_setup_done": True, "vault_mode": "dpapi", "vault_pw_wrap": "ab"}
    assert resolve_vault_mode(settings, password_blob=True) == "unlock"


def test_a_password_vault_without_its_key_is_never_set_up_over():
    assert resolve_vault_mode({"vault_setup_done": False}, password_blob=True) == "orphaned"
    assert resolve_vault_mode({"vault_setup_done": True, "vault_mode": "dpapi"}, True) == "orphaned"


def test_stale_wraps_on_a_dpapi_vault_change_nothing():
    # Crash after saving the wraps but before re-encrypting: still a DPAPI vault.
    settings = {"vault_setup_done": True, "vault_mode": "dpapi", "vault_pw_wrap": "ab"}
    assert resolve_vault_mode(settings, password_blob=False) == "dpapi"


def test_vault_file_format_is_detected_from_disk(tmp_path):
    path = tmp_path / "tokens.json"
    assert vault_file_is_password_protected(str(path)) is False  # missing
    SecureJsonStore(str(path)).write({"a": 1})
    assert vault_file_is_password_protected(str(path)) is False  # DPAPI
    key = vault_crypto.derive_key("pw", b"0" * 16, 1000)
    SecureJsonStore(str(path), key=key).write({"a": 1})
    assert vault_file_is_password_protected(str(path)) is True
