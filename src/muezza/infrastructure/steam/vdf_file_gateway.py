# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

import vdf

from muezza.infrastructure.persistence.atomic_write import atomic_write_text
from muezza.infrastructure.steam.steam_backup import backup_before_write


class VdfFileGateway:
    def detect_encoding(self, file_path: str) -> str:
        try:
            import chardet

            with open(file_path, "rb") as f:
                raw = f.read(8192)
            return chardet.detect(raw).get("encoding") or "utf-8"
        except Exception:
            return "utf-8"

    def read_text(self, file_path: str) -> str:
        with open(file_path, encoding=self.detect_encoding(file_path), errors="replace") as f:
            return f.read()

    def write_text(self, file_path: str, text: str) -> None:
        # A copy of Steam's file goes aside first (once per session), then an
        # atomic swap: a truncated loginusers.vdf/config.vdf breaks Steam login.
        backup_before_write(file_path)
        atomic_write_text(file_path, text)

    def read_vdf(self, file_path: str) -> dict:
        with open(file_path, encoding=self.detect_encoding(file_path), errors="replace") as f:
            return vdf.loads(f.read())

    def write_vdf(self, file_path: str, data: dict) -> None:
        backup_before_write(file_path)
        atomic_write_text(file_path, vdf.dumps(data, pretty=True))
