# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""One-time move from WareStore's data folder to Muezza's — by copying.

WareStore kept everything (encrypted token vault, settings with the master-
password key wraps, account metadata, caches, backups, the optional spoofer)
in ``%APPDATA%\\SteamLoginTool_CLI``. Muezza uses
``%APPDATA%\\Muezza Account Manager``.

On the first start without a Muezza folder, the old folder is copied — never
moved or changed — into a staging folder, every file is checked against its
source, and only then is the staging folder renamed into place. The vault
copies byte for byte: DPAPI binds it to the Windows user (not the path) and
the master-password wraps travel inside settings.json, so it opens as before.
If anything fails, the staging folder is removed and the app keeps using the
old folder for that session; nothing is lost either way, and the WareStore
folder stays as a full backup.
"""

from __future__ import annotations

import logging
import os
import shutil
import time

logger = logging.getLogger(__name__)

MARKER = "migrated_from_warestore.txt"
_SKIP = ("*.tmp", "*.part", "*.migrating")


def _has_content(path: str) -> bool:
    try:
        return any(os.scandir(path))
    except OSError:
        return False


def _same_tree(src: str, dst: str) -> bool:
    for folder, _dirs, files in os.walk(src):
        rel = os.path.relpath(folder, src)
        for name in files:
            if name.endswith((".tmp", ".part")):
                continue
            a = os.path.join(folder, name)
            b = os.path.join(dst, rel, name)
            try:
                if os.path.getsize(a) != os.path.getsize(b):
                    return False
            except OSError:
                return False
    return True


def resolve_data_dir(new_dir: str, legacy_dir: str) -> str:
    """The folder to use this session; copies ``legacy_dir`` over first when
    ``new_dir`` doesn't exist yet. Never raises."""
    try:
        if _has_content(new_dir) or not os.path.isdir(legacy_dir) or not _has_content(legacy_dir):
            return new_dir
        staging = new_dir + ".migrating"
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(legacy_dir, staging, ignore=shutil.ignore_patterns(*_SKIP))
        if not _same_tree(legacy_dir, staging):
            raise OSError("copied files don't match their source")
        with open(os.path.join(staging, MARKER), "w", encoding="utf-8") as f:
            f.write(
                f"Copied from {legacy_dir} on {time.strftime('%Y-%m-%d %H:%M:%S')}.\n"
                "The original folder was left unchanged.\n"
            )
        if os.path.isdir(new_dir):
            os.rmdir(new_dir)  # exists but empty (checked above)
        os.replace(staging, new_dir)
        logger.info(f"Copied WareStore data from {legacy_dir} to {new_dir}.")
        return new_dir
    except Exception as exc:  # noqa: BLE001 - must never block startup or lose data
        shutil.rmtree(new_dir + ".migrating", ignore_errors=True)
        logger.warning(f"Data folder migration failed ({exc}); using {legacy_dir} this session.")
        return legacy_dir
