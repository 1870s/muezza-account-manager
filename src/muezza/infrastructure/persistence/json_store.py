# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

"""Shared JSON file persistence with consistent error handling."""

import json
import logging
import os
from typing import Any

from muezza.infrastructure.persistence.atomic_write import atomic_write_bytes, atomic_write_text

logger = logging.getLogger(__name__)


class JsonStore:
    """A JSON-backed document on disk.

    A missing file is normal (first run) and returns the default silently;
    a corrupt or unreadable file is logged and also falls back to the default,
    instead of being indistinguishable from "no data".

    Each write keeps the previous, still-valid document as ``<name>.bak``, and
    a corrupt main file is read from that backup. For settings.json this is
    what keeps the master-password wraps (and with them every saved token)
    alive when the file is damaged.
    """

    def __init__(self, path: str) -> None:
        self._path = path

    @property
    def path(self) -> str:
        return self._path

    def read(self, default: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            return self._read_document(self._path)
        except FileNotFoundError:
            return dict(default or {})
        except (OSError, ValueError) as exc:
            logger.warning(f"Could not read {self._path}: {exc}")
            try:
                data = self._read_document(self._path + ".bak")
            except (OSError, ValueError):
                return dict(default or {})
            logger.warning(f"Using the backup of {os.path.basename(self._path)}.")
            return data

    @staticmethod
    def _read_document(path: str) -> dict[str, Any]:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("document is not a JSON object")
        return data

    def write(self, data: dict[str, Any]) -> None:
        # Serialize first, then swap the file in atomically: a crash mid-write
        # must never leave a truncated document behind.
        text = json.dumps(data, indent=2)
        try:
            with open(self._path, "rb") as f:
                previous = f.read()
            if isinstance(json.loads(previous.decode("utf-8")), dict):
                atomic_write_bytes(self._path + ".bak", previous)
        except (OSError, ValueError):
            pass  # nothing valid to keep (first write, or the file was damaged)
        atomic_write_text(self._path, text)
