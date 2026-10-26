# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd
# Copyright (C) 2026 muezza (https://muezza.at/)

"""Copies of Steam's own files, taken before the app changes them.

Every Steam file the app rewrites (loginusers.vdf, config.vdf, local.vdf, an
account's localconfig.vdf / sharedconfig.vdf) is copied into the app's data
folder the first time it is written in a session:

    <data>/backups/steam/<file name>-<path hash>/<YYYYmmdd-HHMMSS>.vdf

The newest ``KEEP`` copies per file are kept; ``source.txt`` in each folder
names the original path, so a copy can be put back by hand. A failed backup
is logged and never blocks the change itself (those writes are atomic).
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import threading
import time

from muezza.config.settings import ACCOUNT_MANAGER_DATA_DIR

logger = logging.getLogger(__name__)

BACKUP_DIR = os.path.join(ACCOUNT_MANAGER_DATA_DIR, "backups", "steam")
KEEP = 10

_lock = threading.Lock()
_done: set[str] = set()


def backup_before_write(path: str, *, backup_dir: str | None = None, keep: int = KEEP) -> str | None:
    """Copy ``path`` aside once per session (per file). Returns the copy's
    path, or None when nothing was copied (already done, missing, failed)."""
    key = os.path.normcase(os.path.abspath(path))
    with _lock:
        if key in _done:
            return None
        _done.add(key)
    if not os.path.isfile(path):
        return None
    try:
        tag = hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]
        folder = os.path.join(backup_dir or BACKUP_DIR, f"{os.path.basename(path)}-{tag}")
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(folder, f"{stamp}{os.path.splitext(path)[1] or '.bak'}")
        n = 1
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(folder, f"{stamp}-{n}{os.path.splitext(path)[1] or '.bak'}")
        shutil.copy2(path, dest)
        source_note = os.path.join(folder, "source.txt")
        if not os.path.exists(source_note):
            with open(source_note, "w", encoding="utf-8") as f:
                f.write(path + "\n")
        _prune(folder, keep)
        return dest
    except OSError as exc:
        logger.warning(f"Backup of {os.path.basename(path)} failed: {exc}")
        return None


def _prune(folder: str, keep: int) -> None:
    copies = sorted(
        name for name in os.listdir(folder) if name != "source.txt"
    )
    for name in copies[:-keep] if keep > 0 else []:
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass


def _reset_for_tests() -> None:
    with _lock:
        _done.clear()
