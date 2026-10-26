# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

import re
from urllib.parse import urlparse

import requests

from muezza.config.settings import CURRENT_VERSION, VERSION_CHECK_URL


def version_tuple(version: str) -> tuple[int, ...]:
    """'3.5' -> (3, 5), 'v3.10.1' -> (3, 10, 1). Compared numerically, so 3.10
    is newer than 3.9 (a plain string compare gets that wrong)."""
    parts = tuple(int(p) for p in re.findall(r"\d+", str(version or "")))
    return parts or (0,)


def _newer(a: str, b: str) -> bool:
    ta, tb = version_tuple(a), version_tuple(b)
    width = max(len(ta), len(tb))
    return ta + (0,) * (width - len(ta)) > tb + (0,) * (width - len(tb))


def is_safe_download_url(url: str) -> bool:
    """Only plain https links are ever opened from an update feed."""
    try:
        parsed = urlparse(str(url or "").strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc) and not any(
        ch in url for ch in ('"', "'", "<", ">", "\n", "\r", " ")
    )


class UpdateGateway:
    def __init__(self, url: str = VERSION_CHECK_URL, current: str = CURRENT_VERSION) -> None:
        self._url = url
        self._current = current

    @property
    def enabled(self) -> bool:
        return bool(self._url)

    def check(self) -> dict:
        if not self._url:
            return {"enabled": False, "update_available": False, "force_update": False}
        response = requests.get(self._url, timeout=15)
        response.raise_for_status()
        info = response.json()
        latest = str(info["latest_version"])
        force_below = str(info.get("force_update_below_version") or "0")
        download_url = str(info.get("download_url") or "")
        if not is_safe_download_url(download_url):
            download_url = ""
        return {
            "enabled": True,
            "latest_version": latest,
            "change_log": str(info.get("change_log") or ""),
            "download_url": download_url,
            # As before: the threshold version itself is forced too (current <= it).
            "force_update": bool(download_url) and not _newer(self._current, force_below),
            "update_available": _newer(latest, self._current),
        }
