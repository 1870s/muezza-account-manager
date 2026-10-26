# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""Bring the Steam accounts known to TcNo Account Switcher into this app.

TcNo stores no logins for Steam — the session it switches to is the one Steam
itself remembers in local.vdf (ConnectCache). So an account TcNo knows falls
into one of three groups:

* already here — in Steam's login list, which this app reads anyway; only
  TcNo's note / persona / avatar are added where this app has none yet;
* restorable — no longer in Steam's login list, but Steam on this PC still
  holds a valid session for it: the session is saved to the encrypted vault
  and the account is put back into loginusers.vdf (without becoming the next
  login), so it shows up and switches without signing in again;
* needs sign-in — no login name known here, or no / an expired session.

``plan`` only reads; ``execute`` changes nothing it wasn't told to. Existing
vault tokens are only ever replaced by a newer one, existing loginusers
entries are never edited, and metadata only fills empty fields. Session tokens
are verified (Steam issuer, not expired, ``sub`` = this SteamID), kept in
memory only, and never logged or shown.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field

from muezza.infrastructure.importers.tcno_reader import (
    TcNoNotFound,
    TcNoSteamData,
    read_tcno_steam,
)

logger = logging.getLogger(__name__)

STATUS_ALREADY = "already"
STATUS_RESTORE = "restore"
STATUS_RELOGIN = "relogin"

_AVATAR_HASH_RE = re.compile(r"^[0-9a-f]{40}$")

__all__ = [
    "ImportCandidate",
    "ImportPlan",
    "ImportReport",
    "STATUS_ALREADY",
    "STATUS_RELOGIN",
    "STATUS_RESTORE",
    "TcNoImportService",
    "TcNoNotFound",
]


def _norm_dir(path: str) -> str:
    return os.path.normcase(os.path.normpath(path.strip())) if path and path.strip() else ""


def avatar_hash_from_url(url: str) -> str:
    """Steam's avatar hash from an avatar URL (…/<hash>_full.jpg), or ""."""
    stem = (url or "").rsplit("/", 1)[-1].split("_", 1)[0].split(".", 1)[0].lower()
    return stem if _AVATAR_HASH_RE.match(stem) else ""


@dataclass
class ImportCandidate:
    steam_id: str
    display_name: str
    login_name: str
    status: str
    reason: str
    in_steam_list: bool
    note: str = ""
    persona: str = ""
    avatar_hash: str = ""
    avatar_file: str = ""
    # The verified session token — never part of repr/eq, never logged.
    session_token: str = field(default="", repr=False, compare=False)

    @property
    def selectable(self) -> bool:
        """Whether importing it changes anything the user can see."""
        return self.status == STATUS_RESTORE or self.in_steam_list

    @property
    def needs_login_entry(self) -> bool:
        return self.status == STATUS_RESTORE and not self.in_steam_list


@dataclass
class ImportPlan:
    tcno_dir: str
    tcno_steam_folder: str
    steam_folder: str
    candidates: list[ImportCandidate]
    vault_available: bool = True

    @property
    def folder_mismatch(self) -> bool:
        tcno, ours = _norm_dir(self.tcno_steam_folder), _norm_dir(self.steam_folder)
        return bool(tcno and ours and tcno != ours)

    def count(self, status: str) -> int:
        return sum(1 for c in self.candidates if c.status == status)

    def needs_steam_closed(self, steam_ids) -> bool:
        wanted = set(steam_ids)
        return any(c.needs_login_entry for c in self.candidates if c.steam_id in wanted)


@dataclass
class ImportReport:
    sessions_saved: int = 0
    login_entries_restored: int = 0
    metadata_updated: int = 0
    avatars_copied: int = 0
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = []
        if self.login_entries_restored or self.sessions_saved:
            restored = max(self.login_entries_restored, self.sessions_saved)
            parts.append(f"{restored} account(s) restored")
        if self.metadata_updated:
            parts.append(f"{self.metadata_updated} with notes/profile data")
        if self.errors:
            parts.append(f"{len(self.errors)} problem(s)")
        return "TcNo import: " + (", ".join(parts) if parts else "nothing to change") + "."


class TcNoImportService:
    def __init__(
        self,
        *,
        steam_login,
        tokens,
        metadata,
        jwt,
        avatar_dir: str,
        reader: Callable[[str | None], TcNoSteamData] = read_tcno_steam,
    ) -> None:
        self._steam = steam_login
        self._tokens = tokens
        self._metadata = metadata
        self._jwt = jwt
        self._avatar_dir = avatar_dir
        self._reader = reader

    # --- preview (read-only) -----------------------------------------------------

    def plan(self, data_dir: str | None = None) -> ImportPlan:
        """What an import would do. Reads TcNo, Steam and the vault; writes
        nothing. Raises `TcNoNotFound` when TcNo has no Steam data here."""
        data = self._reader(data_dir)
        steam_dir = self._steam.process.install_path() or ""
        try:
            listed = set(self._steam.login_steam_ids())
        except Exception:  # noqa: BLE001 - no login list yet: nothing is "already here"
            listed = set()
        names = self._steam.account_names_by_steam_id()
        cache = self._steam.connect_cache()
        try:
            saved: dict | None = self._tokens.load_all_strict()
        except Exception:  # noqa: BLE001 - locked/unreadable vault: restore is offered, refused on execute
            saved = None

        candidates = [
            self._candidate(acc, names, cache, listed, saved) for acc in data.accounts
        ]
        order = {STATUS_RESTORE: 0, STATUS_ALREADY: 1, STATUS_RELOGIN: 2}
        candidates.sort(key=lambda c: (order[c.status], c.display_name.lower()))
        return ImportPlan(
            tcno_dir=data.data_dir,
            tcno_steam_folder=data.steam_folder,
            steam_folder=steam_dir,
            candidates=candidates,
            vault_available=saved is not None,
        )

    def _candidate(self, acc, names: dict, cache: dict, listed: set, saved: dict | None) -> ImportCandidate:
        sid = acc.steam_id
        login = names.get(sid, "") or acc.login_name
        token = self._steam.cached_session_token(login, cache) if login else ""
        valid = (
            bool(token)
            and self._jwt.verify_expiry(token) >= 0
            and self._jwt.decode_steam_id(token) == sid
        )
        in_list = sid in listed
        has_saved = saved is not None and bool((saved.get(sid) or {}).get("token"))

        if in_list and (has_saved or valid):
            status, reason = STATUS_ALREADY, "Already in Muezza — only notes / profile data are added"
        elif valid:
            status, reason = STATUS_RESTORE, "Steam session found — restored without signing in"
        elif in_list:
            status, reason = STATUS_RELOGIN, "In Steam's list, but no saved session — sign in again"
        elif not login:
            status, reason = STATUS_RELOGIN, "Login name unknown on this PC — sign in again"
        elif token and self._jwt.decode_steam_id(token) not in (None, sid):
            status, reason = STATUS_RELOGIN, "Saved session belongs to another account — sign in again"
        elif token:
            status, reason = STATUS_RELOGIN, "Saved session expired — sign in again"
        else:
            status, reason = STATUS_RELOGIN, "No saved Steam session — sign in again"

        return ImportCandidate(
            steam_id=sid,
            display_name=acc.persona or login or sid,
            login_name=login,
            status=status,
            reason=reason,
            in_steam_list=in_list,
            note=acc.note,
            persona=acc.persona,
            avatar_hash=avatar_hash_from_url(acc.avatar_url),
            avatar_file=acc.avatar_file,
            session_token=token if status == STATUS_RESTORE else "",
        )

    # --- import -------------------------------------------------------------------

    def execute(self, plan: ImportPlan, steam_ids) -> ImportReport:
        """Import the chosen accounts. Closes Steam only when a login entry has
        to be written (and starts it again afterwards if it was running)."""
        wanted = set(steam_ids)
        chosen = [c for c in plan.candidates if c.steam_id in wanted and c.selectable]
        report = ImportReport()
        restore = [c for c in chosen if c.status == STATUS_RESTORE and c.session_token]

        if restore:
            if not self._save_sessions(restore, report):
                restore = []  # vault refused: don't list accounts that have no session saved
        entries = [c for c in restore if c.needs_login_entry]
        if entries:
            self._restore_entries(entries, report)

        records = {
            c.steam_id: {"persona": c.persona, "avatar_hash": c.avatar_hash, "note": c.note}
            for c in chosen
        }
        try:
            report.metadata_updated = self._metadata.merge_imported(records)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"TcNo import: metadata not saved ({type(exc).__name__}).")
            report.errors.append("Notes / profile data couldn't be saved.")
        report.avatars_copied = self._copy_avatars(chosen)
        logger.info(report.summary())
        return report

    def _save_sessions(self, restore: list[ImportCandidate], report: ImportReport) -> bool:
        counter = {"n": 0}

        def put(saved: dict) -> bool:
            for c in restore:
                if self._steam.merge_token(saved, c.steam_id, c.login_name, c.session_token):
                    counter["n"] += 1
            return counter["n"] > 0

        try:
            self._tokens.update(put)
        except Exception as exc:  # noqa: BLE001 - locked / unreadable vault is never overwritten
            logger.warning(f"TcNo import: token vault unavailable ({type(exc).__name__}).")
            report.errors.append("The token vault couldn't be read, so no sessions were saved.")
            return False
        report.sessions_saved = counter["n"]
        return True

    def _restore_entries(self, entries: list[ImportCandidate], report: ImportReport) -> None:
        process = self._steam.process
        was_running = process.is_running()
        if was_running:
            process.kill()
        try:
            for c in entries:
                try:
                    if self._steam.restore_login_entry(c.steam_id, c.login_name):
                        report.login_entries_restored += 1
                except Exception as exc:  # noqa: BLE001 - one account never stops the rest
                    logger.warning(f"TcNo import: login entry for {c.login_name} failed ({type(exc).__name__}).")
                    report.errors.append(f"{c.display_name}: couldn't add to Steam's login list.")
        finally:
            if was_running:
                try:
                    process.launch()
                except Exception as exc:  # noqa: BLE001
                    logger.warning(f"TcNo import: Steam not restarted ({type(exc).__name__}).")

    def _copy_avatars(self, chosen: list[ImportCandidate]) -> int:
        copied = 0
        for c in chosen:
            if not (c.avatar_hash and c.avatar_file and os.path.isfile(c.avatar_file)):
                continue
            dest = os.path.join(self._avatar_dir, f"{c.avatar_hash}.jpg")
            if os.path.exists(dest):
                continue
            try:
                os.makedirs(self._avatar_dir, exist_ok=True)
                shutil.copyfile(c.avatar_file, dest)
                copied += 1
            except OSError:
                pass
        return copied
