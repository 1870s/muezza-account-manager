# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

"""Read-only access to TcNo Account Switcher's Steam data.

TcNo keeps no credentials of its own for Steam: it switches by editing Steam's
loginusers.vdf and lets Steam sign in with the session Steam itself remembers
(local.vdf → ConnectCache). What TcNo does keep, under
``%APPDATA%\\TcNo Account Switcher``, is metadata:

* ``SteamSettings.json`` — the Steam folder it manages (``FolderPath``) and
  per-account notes (``AccountNotes``). Its ``SteamWebApiKey`` is deliberately
  NOT read.
* ``LoginCache/Steam/VACCache/SteamVACCache.json`` — SteamIDs it has seen.
* ``LoginCache/Steam/VACCache/<SteamID>.xml`` — cached public profile
  (persona name, avatar URL).
* ``wwwroot/img/profiles/steam/<SteamID>.jpg`` — cached avatars.
* ``LoginCache/Steam/SteamForgotten.json`` (when present) — accounts the user
  "forgot" in TcNo, with their login names.

Nothing here writes to TcNo's folder.
"""

from __future__ import annotations

import json
import logging
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_MAX_XML_BYTES = 512 * 1024  # a cached profile is a few KB; refuse anything odd


class TcNoNotFound(Exception):
    """No TcNo Account Switcher Steam data on this PC."""


@dataclass(frozen=True)
class TcNoSteamAccount:
    steam_id: str
    persona: str = ""
    avatar_url: str = ""
    avatar_file: str = ""
    note: str = ""
    login_name: str = ""  # only known for accounts TcNo "forgot"


@dataclass(frozen=True)
class TcNoSteamData:
    data_dir: str
    steam_folder: str
    accounts: list[TcNoSteamAccount] = field(default_factory=list)


def default_tcno_dir() -> str:
    return os.path.join(os.environ.get("APPDATA", ""), "TcNo Account Switcher")


def _is_steam_id(value) -> bool:
    text = str(value or "")
    return len(text) == 17 and text.isdigit() and text.startswith("765")


def _load_json(path: str):
    # TcNo writes UTF-8 with a BOM.
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def _profile_xml(path: str) -> tuple[str, str]:
    """(persona name, full avatar URL) from a cached steamcommunity profile.

    Steam's profile XML never carries a DTD, so any file with one is refused
    before parsing — no entity expansion (billion laughs, external entities)
    can happen, without pulling in an extra XML library."""
    try:
        if os.path.getsize(path) > _MAX_XML_BYTES:
            return "", ""
        with open(path, "rb") as f:
            raw = f.read()
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            return "", ""
        root = ET.fromstring(raw)
    except (OSError, ET.ParseError):
        return "", ""
    persona = (root.findtext("steamID") or "").strip()
    avatar = (root.findtext("avatarFull") or "").strip()
    return persona, avatar


def _field(entry: dict, *names: str) -> str:
    lowered = {str(k).lower(): v for k, v in entry.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value not in (None, ""):
            return str(value)
    return ""


def _forgotten(path: str) -> dict[str, str]:
    """SteamID → login name for accounts forgotten in TcNo (list or dict form)."""
    try:
        raw = _load_json(path)
    except (OSError, ValueError):
        return {}
    if isinstance(raw, dict):
        pairs = list(raw.items())
    elif isinstance(raw, list):
        pairs = [("", entry) for entry in raw]
    else:
        return {}
    out: dict[str, str] = {}
    for key, entry in pairs:
        if not isinstance(entry, dict):
            continue
        sid = _field(entry, "SteamId", "SteamID", "steamid64") or str(key)
        name = _field(entry, "AccountName", "Username", "Name")
        if _is_steam_id(sid) and name:
            out[sid] = name
    return out


def read_tcno_steam(data_dir: str | None = None) -> TcNoSteamData:
    """Everything TcNo knows about Steam accounts on this PC. Raises
    `TcNoNotFound` when TcNo was never used for Steam here."""
    base = data_dir or default_tcno_dir()
    settings_path = os.path.join(base, "SteamSettings.json")
    if not os.path.isfile(settings_path):
        raise TcNoNotFound(base)
    try:
        settings = _load_json(settings_path)
    except (OSError, ValueError) as exc:
        raise TcNoNotFound(f"SteamSettings.json unreadable: {exc}") from exc
    if not isinstance(settings, dict):
        raise TcNoNotFound("SteamSettings.json has an unexpected format")

    notes_raw = settings.get("AccountNotes") or {}
    notes = {
        str(sid): str(text).strip()
        for sid, text in (notes_raw.items() if isinstance(notes_raw, dict) else [])
        if _is_steam_id(sid) and str(text).strip()
    }

    cache_dir = os.path.join(base, "LoginCache", "Steam")
    vac_dir = os.path.join(cache_dir, "VACCache")
    image_dir = os.path.join(base, "wwwroot", "img", "profiles", "steam")

    ids: set[str] = set(notes)
    try:
        for entry in _load_json(os.path.join(vac_dir, "SteamVACCache.json")):
            if isinstance(entry, dict) and _is_steam_id(entry.get("SteamID")):
                ids.add(str(entry["SteamID"]))
    except (OSError, ValueError, TypeError):
        pass
    for folder, suffix in ((vac_dir, ".xml"), (image_dir, ".jpg")):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        ids.update(n[: -len(suffix)] for n in names if n.endswith(suffix) and _is_steam_id(n[: -len(suffix)]))
    forgotten = _forgotten(os.path.join(cache_dir, "SteamForgotten.json"))
    ids.update(forgotten)

    accounts = []
    for sid in sorted(ids):
        persona, avatar = _profile_xml(os.path.join(vac_dir, f"{sid}.xml"))
        image = os.path.join(image_dir, f"{sid}.jpg")
        accounts.append(
            TcNoSteamAccount(
                steam_id=sid,
                persona=persona,
                avatar_url=avatar,
                avatar_file=image if os.path.isfile(image) else "",
                note=notes.get(sid, ""),
                login_name=forgotten.get(sid, ""),
            )
        )
    logger.info(f"TcNo: found {len(accounts)} Steam account(s).")
    return TcNoSteamData(
        data_dir=base,
        steam_folder=str(settings.get("FolderPath") or ""),
        accounts=accounts,
    )
