# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""Add an account by signing in to Steam itself (the grid's "+" tile).

Steam is closed and reopened at its own sign-in screen; the user signs in
there (password and Steam Guard are typed into Steam, never into this app).
With "Remember me" on, Steam stores the session in local.vdf, and the normal
token pick-up saves it to the vault. This only watches for that: a new or
freshly signed-in account in loginusers.vdf, and its session in the vault.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from PyQt5.QtCore import QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import QMessageBox, QWidget

from muezza.application.account_manager.controller import AccountManagerController

logger = logging.getLogger(__name__)


class SteamSignInWorker(QThread):
    """Close Steam (waits for it to exit) and reopen it at the sign-in screen."""

    ready = pyqtSignal(bool, str)  # ok, previous auto-login account (or the error)

    def __init__(self, ctrl: AccountManagerController) -> None:
        super().__init__()
        self._ctrl = ctrl

    def run(self) -> None:
        try:
            previous = self._ctrl.prepare_steam_sign_in()
            self._ctrl.launch_steam()
            self.ready.emit(True, previous)
        except Exception as exc:  # noqa: BLE001 - reported in the status bar
            logger.error(f"Opening Steam's sign-in failed: {type(exc).__name__}")
            self.ready.emit(False, type(exc).__name__)


class SteamSignInCoordinator:
    POLL_MS = 2500
    TIMEOUT_S = 15 * 60
    # Signed in, but no saved session this long after: "Remember me" was off
    # (or Steam only stores it on exit) — say so instead of waiting silently.
    NO_SESSION_HINT_S = 20

    def __init__(
        self,
        parent: QWidget,
        controller: AccountManagerController,
        settings: dict,
        *,
        set_waiting: Callable[[bool], None],
        set_status: Callable[[str], None],
        reload_accounts: Callable[[], None],
        check_accounts: Callable[[list[dict]], None],
        is_busy: Callable[[], bool],
    ) -> None:
        self._parent = parent
        self._ctrl = controller
        self._settings = settings
        self._set_waiting = set_waiting
        self._set_status = set_status
        self._reload = reload_accounts
        self._check = check_accounts
        self._is_busy = is_busy
        self._worker: SteamSignInWorker | None = None
        self._timer = QTimer(parent)
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._waiting = False
        self._previous_autologin = ""
        self._started = 0.0
        self._start_ts = 0
        self._vault_before: set[str] = set()
        self._shown: set[str] = set()
        self._first_seen: float | None = None
        self._hinted = False

    @property
    def waiting(self) -> bool:
        return self._waiting

    def toggle(self) -> None:
        if self._waiting:
            self.cancel()
        else:
            self.start()

    # --- start / cancel -----------------------------------------------------------

    def start(self) -> None:
        if self._is_busy() or (self._worker is not None and self._worker.isRunning()):
            self._set_status("Busy — try again in a moment.")
            return
        if self._ctrl.steam_running() and not self._confirm_close_steam():
            return
        self._waiting = True
        self._started = time.monotonic()
        self._start_ts = int(time.time())
        self._vault_before = set(self._ctrl.load_tokens())
        self._shown = set()
        self._first_seen = None
        self._hinted = False
        self._set_waiting(True)
        self._set_status("Opening Steam's sign-in…")
        self._worker = SteamSignInWorker(self._ctrl)
        self._worker.ready.connect(self._on_ready)
        self._worker.start()

    def _confirm_close_steam(self) -> bool:
        box = QMessageBox(self._parent)
        box.setWindowTitle("Add an account through Steam")
        box.setIcon(QMessageBox.Question)
        box.setText("Steam will close and open again at its sign-in screen.")
        box.setInformativeText(
            "Sign in there as usual and keep \"Remember me\" ticked — Muezza adds the "
            "account by itself. Games running through Steam will be closed."
        )
        open_btn = box.addButton("Open Steam sign-in", QMessageBox.AcceptRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.setDefaultButton(open_btn)
        box.exec_()
        return box.clickedButton() is open_btn

    def cancel(self, message: str = "Steam sign-in cancelled — nothing was added.") -> None:
        if not self._waiting:
            return
        self._timer.stop()
        self._waiting = False
        try:
            self._ctrl.restore_steam_autologin(self._previous_autologin)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Auto-login not restored: {type(exc).__name__}")
        self._set_waiting(False)
        self._set_status(message)

    def _on_ready(self, ok: bool, info: str) -> None:
        if not self._waiting:
            return
        if not ok:
            self._waiting = False
            self._set_waiting(False)
            self._set_status(f"Couldn't open Steam's sign-in ({info}). See the log for details.")
            return
        self._previous_autologin = info
        self._set_status("Sign in to Steam — keep \"Remember me\" ticked. Muezza adds the account by itself.")
        self._timer.start()

    # --- watching -----------------------------------------------------------------

    def _poll(self) -> None:
        if not self._waiting:
            self._timer.stop()
            return
        if time.monotonic() - self._started > self.TIMEOUT_S:
            self.cancel("No Steam sign-in within 15 minutes — stopped waiting.")
            return
        try:
            self._ctrl.extract_tokens_from_steam()
        except Exception as exc:  # noqa: BLE001 - try again on the next tick
            logger.debug(f"sign-in watch: extract failed: {type(exc).__name__}")
        tokens = self._ctrl.load_tokens()
        accounts = self._ctrl.list_steam_accounts()
        new_session = set(tokens) - self._vault_before
        signed_in = [
            acc for acc in accounts
            if acc.get("steamid") and (
                int(acc.get("timestamp") or 0) >= self._start_ts - 5 or acc["steamid"] in new_session
            )
        ]
        if not signed_in:
            return
        ready = [acc for acc in signed_in if (tokens.get(acc["steamid"]) or {}).get("token")]
        if ready:
            self._finish(ready)
            return
        # Signed in, no session saved yet: show the card already, then explain.
        fresh = {acc["steamid"] for acc in signed_in} - self._shown
        if fresh:
            self._shown |= fresh
            self._reload()
        if self._first_seen is None:
            self._first_seen = time.monotonic()
        elif not self._hinted and time.monotonic() - self._first_seen > self.NO_SESSION_HINT_S:
            self._hinted = True
            name = signed_in[0].get("account_name") or signed_in[0]["steamid"]
            self._set_status(
                f"Signed in as {name}, but Steam hasn't stored the login yet. If \"Remember me\" "
                "was off, sign in again with it ticked; otherwise it's saved when Steam closes."
            )

    def _finish(self, added: list[dict]) -> None:
        self._timer.stop()
        self._waiting = False
        self._set_waiting(False)
        self._reload()
        names = ", ".join(acc.get("account_name") or acc["steamid"] for acc in added)
        self._set_status(f"Added through Steam: {names}.")
        logger.info(f"Steam sign-in saved: {names}")
        if self._settings.get("account_check_on_add", True):
            self._check(added)
