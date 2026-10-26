# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

import logging

from PyQt5.QtCore import QThread, pyqtSignal

from muezza.application.account_manager.controller import AccountManagerController

logger = logging.getLogger(__name__)


class TcNoImportWorker(QThread):
    """Runs a confirmed TcNo import off the Qt thread (it may close and
    restart Steam). ``done`` carries the ImportReport, or None on a crash."""

    done = pyqtSignal(object)

    def __init__(self, plan, steam_ids: list[str], *, ctrl: AccountManagerController):
        super().__init__()
        self._ctrl = ctrl
        self._plan = plan
        self._ids = list(steam_ids)

    def run(self):
        try:
            report = self._ctrl.tcno_import().execute(self._plan, self._ids)
        except Exception as exc:  # noqa: BLE001 - reported to the UI, never a crash
            logger.error(f"TcNo import failed: {type(exc).__name__}")
            report = None
        self.done.emit(report)
