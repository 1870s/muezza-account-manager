import threading

from muezza.application.account_manager.controller import AccountManagerController
from muezza.domain.accounts.models import AccountRecord


class CountingFacade:
    def __init__(self):
        self.reads = {"tokens": 0, "metadata": 0, "settings": 0}
        outer = self

        class Tokens:
            def load_all(self):
                outer.reads["tokens"] += 1
                return {"1": {"token": "t", "username": "u"}}

        class Metadata:
            def all(self):
                outer.reads["metadata"] += 1
                return {"1": AccountRecord(note="n")}

            def get(self, sid):
                outer.reads["metadata"] += 1
                return AccountRecord(note="n") if sid == "1" else AccountRecord()

        class Settings:
            def load(self):
                outer.reads["settings"] += 1
                return {"cs2_config_source_sid": ""}

        self.tokens, self.metadata, self.settings = Tokens(), Metadata(), Settings()


def test_reads_happen_once_inside_a_snapshot():
    facade = CountingFacade()
    ctrl = AccountManagerController(facade)
    with ctrl.read_snapshot():
        for _ in range(20):
            ctrl.saved_token_entry("1")
            ctrl.get_metadata("1")
            ctrl.get_metadata("missing")
            ctrl.cs2_config_source()
    assert facade.reads == {"tokens": 1, "metadata": 1, "settings": 1}


def test_outside_a_snapshot_every_read_is_fresh():
    facade = CountingFacade()
    ctrl = AccountManagerController(facade)
    ctrl.saved_token_entry("1")
    ctrl.saved_token_entry("1")
    assert facade.reads["tokens"] == 2


def test_settings_from_a_snapshot_are_copies():
    ctrl = AccountManagerController(CountingFacade())
    with ctrl.read_snapshot():
        ctrl.load_settings()["cs2_config_source_sid"] = "changed"
        assert ctrl.load_settings()["cs2_config_source_sid"] == ""


def test_other_threads_never_see_the_snapshot():
    facade = CountingFacade()
    ctrl = AccountManagerController(facade)
    with ctrl.read_snapshot():
        ctrl.load_tokens()
        t = threading.Thread(target=lambda: (ctrl.load_tokens(), ctrl.load_tokens()))
        t.start()
        t.join()
    assert facade.reads["tokens"] == 3  # 1 snapshot read + 2 fresh reads on the worker
