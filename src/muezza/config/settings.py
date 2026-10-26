# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd
# Copyright (C) 2026 muezza (https://muezza.at/)

import os

from muezza import __version__

APP_NAME = "Muezza"
APP_WEBSITE = "https://muezza.at/"
UPSTREAM_NAME = "WareStore"
UPSTREAM_URL = "https://github.com/bet3rd/warestore"

CURRENT_VERSION = __version__
# Update feed (a version.json like the one in the repo root). Empty = off: this
# build is Muezza, and WareStore's own feed would offer — or force — replacing
# it with the upstream installer. Point it at Muezza's own feed once there is one.
VERSION_CHECK_URL = ""

_APPDATA = os.environ.get("APPDATA", "")
# WareStore's data folder: copied (never moved) into Muezza's on first start.
LEGACY_DATA_DIR = os.path.join(_APPDATA, "SteamLoginTool_CLI")
# Not plain "Muezza": that name is taken by other muezza tools on this kind of
# setup, and the uninstaller deletes this whole folder on request.
MUEZZA_DATA_DIR = os.path.join(_APPDATA, "Muezza Account Manager")


def _data_dir() -> str:
    # Must be decided before any module builds a path from it (log file,
    # caches, vault), hence here, once, at import.
    override = os.environ.get("MUEZZA_DATA_DIR")
    if override:
        return override
    from muezza.config.data_migration import resolve_data_dir

    return resolve_data_dir(MUEZZA_DATA_DIR, LEGACY_DATA_DIR)


ACCOUNT_MANAGER_DATA_DIR = _data_dir()
# Avatars fetched from Steam, keyed by avatar hash (shared by the UI and imports).
AVATAR_CACHE_DIR = os.path.join(ACCOUNT_MANAGER_DATA_DIR, "avatars")
STEAMID64_BASE = 76561197960265728
CS2_APP_ID = "730"
