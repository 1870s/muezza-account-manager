# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

"""Names and icons for CS2 profile medals (service medals, coins, pins).

The CS2 server only gives each medal's item id (def_index). Names, types and
image URLs come from the public ByMykel/CSGO-API dataset, whose images are on
Steam's own CDN. Both are cached under the app's data folder: the catalog is
refreshed weekly (or daily while a medal id is missing from it), and each icon
is downloaded once (64x64 for Steam economy images, as-is for plain files).

The catalog is also what decides which inventory items *are* medals: the GC's
SO cache lists the whole inventory (weapons, cases, passes …), and only def
indexes the catalog knows as a displayable collectible are kept — an id it
doesn't know is never guessed into a medal.

``ensure``/``medals_among`` do network I/O — call them off the Qt thread (the
account check does). ``display``/``name``/``icon_path`` only read the cache.
Failures are swallowed: a missing icon falls back to the medal's name.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
from urllib.parse import urlparse

from muezza.config.settings import ACCOUNT_MANAGER_DATA_DIR
from muezza.infrastructure.persistence.atomic_write import atomic_write_text

logger = logging.getLogger(__name__)

CATALOG_URL = (
    "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/en/collectibles.json"
)
CACHE_DIR = os.path.join(ACCOUNT_MANAGER_DATA_DIR, "cache", "cs2_medals")
ICON_SIZE = "64fx64f"  # Steam economy-image size suffix
CATALOG_VERSION = 2  # v2 stores each item's type (v1: name + image only)
_REFRESH_AGE = 7 * 86_400
_MISSING_RETRY_AGE = 86_400
_TIMEOUT = 20

# Collectibles that sit in the inventory but are never shown on a profile:
# unredeemed passes, souvenir tokens and operation stars.
NON_MEDAL_TYPES = frozenset({
    "Operation Pass",
    "Tournament Pass",
    "Souvenir Token",
    "Stars for Operation",
})


def _fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


_IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")
_MAX_ICON_BYTES = 2 * 1024 * 1024
# Medal images live on Steam's CDNs; the catalog (a third-party dataset) is
# never trusted to point the app anywhere else.
_ICON_HOSTS = ("steamstatic.com", "steamcdn-a.akamaihd.net", "steamusercontent.com")


def _looks_like_image(data: bytes) -> bool:
    return data.startswith(_IMAGE_MAGIC) or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")


def icon_urls(image: str) -> list[str]:
    """Where to fetch a medal's icon from, best first. Steam economy images
    take a size suffix (``…/64fx64f``); other entries are plain image files
    (Premier and map coins, newer service medals) that a suffix would break."""
    parsed = urlparse(image or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not any(host == h or host.endswith("." + h) for h in _ICON_HOSTS):
        return []
    if "/economy/image/" in parsed.path:
        return [f"{image.rstrip('/')}/{ICON_SIZE}", image]
    return [image]


def square_icon(path: str, size: int = 64) -> None:
    """Make a downloaded icon a ``size``² PNG: crop the transparent margin,
    fit, centre. Plain-file medal images are 512x384 with padding; economy
    ones are 64x64 — after this every medal has the same footprint. Leaves
    the file as it is if it can't be read."""
    try:
        from PIL import Image

        with Image.open(path) as src:
            img = src.convert("RGBA")
        bbox = img.getchannel("A").getbbox()
        if bbox:
            img = img.crop(bbox)
        if img.size == (size, size):
            return
        img.thumbnail((size, size), Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2), img)
        tmp = path + ".tmp"
        canvas.save(tmp, "PNG")
        os.replace(tmp, path)
    except Exception as exc:  # noqa: BLE001 - the original image still works
        logger.debug("medals: icon %s not normalised: %s", os.path.basename(path), exc)


def _download(url: str, path: str) -> bool:
    tmp = path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            data = resp.read(_MAX_ICON_BYTES + 1)
        if len(data) > _MAX_ICON_BYTES or not _looks_like_image(data):
            raise ValueError("not an image")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True


class MedalCatalog:
    def __init__(self, cache_dir: str = CACHE_DIR, *, fetch=_fetch_json, download=_download,
                 now=time.time) -> None:
        self._dir = cache_dir
        self._fetch = fetch
        self._download = download
        self._now = now
        self._cache: dict | None = None

    # --- cache-only reads (safe on the Qt thread) ------------------------------

    def name(self, def_index: int) -> str:
        item = self._items().get(str(def_index))
        return item["name"] if item and item.get("name") else f"Medal {def_index}"

    def icon_path(self, def_index: int) -> str | None:
        path = self._icon_file(def_index)
        return path if os.path.exists(path) else None

    def display(self, def_indexes) -> list[tuple[str, str | None]]:
        """(name, cached icon path or None) per medal, in the given order."""
        return [(self.name(i), self.icon_path(i)) for i in def_indexes]

    # --- network (off the Qt thread) --------------------------------------------

    def ensure(self, def_indexes) -> int:
        """Make sure the catalog knows these medals and their icons are cached.
        Returns how many icons were downloaded. One icon failing never stops
        the others."""
        ids = list(dict.fromkeys(int(i) for i in def_indexes))
        if not ids:
            return 0
        self._refresh_quietly(ids)
        items = self._items()
        try:
            os.makedirs(self._dir, exist_ok=True)
        except OSError as exc:
            logger.debug("medals: no icon cache: %s", exc)
            return 0
        downloaded = 0
        for i in ids:
            item = items.get(str(i))
            if not item or self.icon_path(i):
                continue
            for url in icon_urls(item.get("image", "")):
                try:
                    self._download(url, self._icon_file(i))
                    square_icon(self._icon_file(i))
                    downloaded += 1
                    break
                except Exception as exc:  # noqa: BLE001 - icons are cosmetic; never fail a check
                    logger.debug("medals: icon %s from %s failed: %s", i, url, exc)
        return downloaded

    def medals_among(self, def_indexes) -> list[int] | None:
        """The def indexes the catalog confirms as profile medals, in the given
        order. ``None`` when no typed catalog is available (offline on first
        use): then nothing can be confirmed, and nothing is guessed."""
        ids = [int(i) for i in def_indexes]
        self._refresh_quietly(ids, missing_matters=False)
        data = self._load()
        if data.get("v") != CATALOG_VERSION or not data.get("items"):
            return None
        items = data["items"]
        return [
            i for i in ids
            if str(i) in items and items[str(i)].get("type") not in NON_MEDAL_TYPES
        ]

    # --- internals ----------------------------------------------------------------

    def _catalog_file(self) -> str:
        return os.path.join(self._dir, "catalog.json")

    def _icon_file(self, def_index: int) -> str:
        return os.path.join(self._dir, f"{int(def_index)}.png")

    def _load(self) -> dict:
        if self._cache is None:
            try:
                with open(self._catalog_file(), encoding="utf-8") as f:
                    loaded = json.load(f)
                self._cache = loaded if isinstance(loaded, dict) else {"fetched": 0, "items": {}}
            except (OSError, ValueError):
                self._cache = {"fetched": 0, "items": {}}
        return self._cache

    def _items(self) -> dict:
        return self._load().get("items", {})

    def _refresh_quietly(self, ids: list[int], *, missing_matters: bool = True) -> None:
        try:
            self._refresh_if_needed(ids, missing_matters=missing_matters)
        except Exception as exc:  # noqa: BLE001 - a stale catalog still names most medals
            logger.debug("medals: catalog refresh failed: %s", exc)

    def _refresh_if_needed(self, ids: list[int], *, missing_matters: bool = True) -> None:
        data = self._load()
        # An older-format cache has no item types, so it can't filter the
        # inventory: refresh it as soon as possible (it still names medals).
        fetched = data.get("fetched", 0) if data.get("v") == CATALOG_VERSION else 0
        age = self._now() - fetched
        missing = missing_matters and any(str(i) not in data.get("items", {}) for i in ids)
        if age < _REFRESH_AGE and not (missing and age >= _MISSING_RETRY_AGE):
            return
        raw = self._fetch(CATALOG_URL)
        items = {}
        for entry in raw:
            try:
                key = str(int(entry["def_index"]))
            except (KeyError, TypeError, ValueError):
                continue
            items[key] = {
                "name": entry.get("name", ""),
                "image": entry.get("image", ""),
                "type": entry.get("type") or "",
            }
        if not items:
            raise ValueError("medal catalog came back empty")
        self._cache = {"v": CATALOG_VERSION, "fetched": self._now(), "items": items}
        atomic_write_text(self._catalog_file(), json.dumps(self._cache))
