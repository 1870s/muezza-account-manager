# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 muezza (https://muezza.at/)

import logging

from PyQt5.QtCore import QThread, pyqtSignal

from muezza.application.account_manager.controller import AccountManagerController

logger = logging.getLogger(__name__)


class UpdateCheckWorker(QThread):
    """The update check off the Qt thread (it used to freeze the window for up
    to 15 s on a slow network). ``done`` carries the info dict, or None."""

    done = pyqtSignal(object)

    def __init__(self, *, ctrl: AccountManagerController):
        super().__init__()
        self._ctrl = ctrl

    def run(self):
        try:
            info = self._ctrl.check_updates()
        except Exception as exc:  # noqa: BLE001 - offline is normal
            logger.info(f"Update check failed: {type(exc).__name__}")
            info = None
        self.done.emit(info)
