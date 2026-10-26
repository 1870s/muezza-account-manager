from muezza.infrastructure.external import update_gateway as ug
from muezza.presentation.account_manager.support.logging_setup import redact


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _check(monkeypatch, payload, current="3.5"):
    monkeypatch.setattr(ug.requests, "get", lambda url, timeout: _Resp(payload))
    return ug.UpdateGateway(url="https://example.com/version.json", current=current).check()


def test_versions_compare_numerically():
    assert ug.version_tuple("3.10") > ug.version_tuple("3.9")
    assert ug._newer("3.10", "3.9") and not ug._newer("3.5", "3.5.0")


def test_no_feed_means_no_check_at_all(monkeypatch):
    monkeypatch.setattr(ug.requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network")))
    assert ug.UpdateGateway(url="").check() == {"enabled": False, "update_available": False, "force_update": False}


def test_an_older_feed_version_is_not_an_update(monkeypatch):
    info = _check(monkeypatch, {"latest_version": "3.4", "download_url": "https://x/y.exe",
                                "force_update_below_version": "3", "change_log": ""})
    assert info["update_available"] is False and info["force_update"] is False


def test_a_newer_two_digit_minor_is_an_update(monkeypatch):
    info = _check(monkeypatch, {"latest_version": "3.10", "download_url": "https://x/y.exe",
                                "force_update_below_version": "3"}, current="3.9")
    assert info["update_available"] is True


def test_a_download_url_with_shell_tricks_is_dropped_and_never_forces(monkeypatch):
    info = _check(monkeypatch, {"latest_version": "9.0", "force_update_below_version": "9.0",
                                "download_url": "https://x/y.exe & calc.exe"})
    assert info["download_url"] == "" and info["force_update"] is False


def test_only_https_links_are_considered_safe():
    assert ug.is_safe_download_url("https://github.com/a/b/releases/latest/download/Setup.exe")
    assert not ug.is_safe_download_url("http://example.com/setup.exe")
    assert not ug.is_safe_download_url("file:///C:/Windows/System32/calc.exe")
    assert not ug.is_safe_download_url("https://x/y.exe\" && calc")


def test_log_redaction_hides_tokens_keys_and_cookies():
    jwt = "eyAbCdEfGhIj.eyKlMnOpQrSt.UvWxYz012345"
    line = f"login {jwt} key=0123456789ABCDEF0123456789ABCDEF steamLoginSecure=7656%7C%7Csecret"
    out = redact(line)
    assert jwt not in out and "0123456789ABCDEF0123456789ABCDEF" not in out and "secret" not in out
    assert "<token redacted>" in out
