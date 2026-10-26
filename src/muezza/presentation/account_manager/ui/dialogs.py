# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

from PyQt5.QtCore import QRectF, Qt, QUrl
from PyQt5.QtGui import QBrush, QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
)

from muezza.infrastructure.external.update_gateway import is_safe_download_url
from muezza.presentation.account_manager.ui.theme import (
    enable_dark_title_bar,
    schedule_capture_exclusion_for_widget,
)
from muezza.presentation.account_manager.ui.theme import palette


def _fmt_size(num_bytes: int) -> str:
    mb = num_bytes / (1024 * 1024)
    return f"{mb / 1024:.2f} GB" if mb >= 1024 else f"{mb:.0f} MB"


class UserdataCleanupDialog(QDialog):
    """Pick which leftover userdata folders to delete.

    Two scopes, because "not in Steam's login list" is not the same as unused:
    token-managed accounts are absent from that list by design.
    """

    def __init__(self, parent, folders: list, *, exclude_from_capture: bool = True):
        super().__init__(parent)
        self._exclude_from_capture = exclude_from_capture
        self._dead = [f for f in folders if not f.token_managed]
        self._managed = [f for f in folders if f.token_managed]

        self.setObjectName("muezza_dialog")
        self.setWindowTitle("Clean unused Steam data")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setFixedWidth(480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Clean unused Steam data")
        title.setObjectName("dialog_title")
        layout.addWidget(title)

        dead_size = sum(f.size_bytes for f in self._dead)
        managed_size = sum(f.size_bytes for f in self._managed)

        intro = QLabel(
            "Leftover <b>userdata</b> folders Steam never removed. "
            "Close Steam before cleaning."
        )
        intro.setObjectName("info")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.RichText)
        layout.addWidget(intro)

        self._group = QButtonGroup(self)

        self.rb_dead = QRadioButton(
            f"Dead only — {len(self._dead)} folders, {_fmt_size(dead_size)}"
        )
        self.rb_dead.setChecked(True)
        self.rb_dead.setToolTip(
            "Folders with no Steam login entry and no saved token.\n"
            "Nothing you can still log into is touched."
        )
        self._group.addButton(self.rb_dead)
        layout.addWidget(self.rb_dead)

        dead_note = QLabel("Nothing you can still log into is affected.")
        dead_note.setObjectName("info")
        dead_note.setWordWrap(True)
        layout.addWidget(dead_note)

        self.rb_all = QRadioButton(
            f"Everything not in Steam — {len(self._dead) + len(self._managed)} folders, "
            f"{_fmt_size(dead_size + managed_size)}"
        )
        self._group.addButton(self.rb_all)
        layout.addWidget(self.rb_all)

        cs2_managed = sum(1 for f in self._managed if f.has_cs2_config)
        warn = QLabel(
            f"Also deletes {len(self._managed)} folders ({_fmt_size(managed_size)}) for "
            f"accounts Muezza still has tokens for, including {cs2_managed} CS2 "
            f"configs. They would be re-seeded from the source account on next login."
        )
        warn.setObjectName("warning")
        warn.setWordWrap(True)
        layout.addWidget(warn)

        # Show exactly which accounts each choice would remove, so the user can
        # eyeball the list before an irreversible delete.
        list_label = QLabel("Accounts that will be removed:")
        list_label.setObjectName("info")
        layout.addWidget(list_label)

        self._list = QListWidget()
        self._list.setObjectName("userdata_list")
        self._list.setFixedHeight(150)
        self._list.setSelectionMode(QListWidget.NoSelection)
        self._list.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self._list)

        self.rb_dead.toggled.connect(self._refresh_list)
        self.rb_all.toggled.connect(self._refresh_list)
        self._refresh_list()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        btn_row.addWidget(self._make_button("Cancel", self.reject, primary=False))
        self._btn_clean = self._make_button("Clean", self.accept, primary=True)
        self._btn_clean.setEnabled(bool(folders))
        btn_row.addWidget(self._btn_clean)
        layout.addLayout(btn_row)

        self.adjustSize()
        self.setFixedSize(self.size())
        self.setWindowModality(Qt.WindowModal)

    def _make_button(self, text: str, on_click, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        if not primary:
            btn.setObjectName("secondary")
        btn.setMinimumSize(108, 36)
        btn.setStyleSheet("min-height: 0; padding: 6px 16px; font-size: 12px;")
        btn.clicked.connect(on_click)
        return btn

    def selected_folders(self) -> list:
        return self._dead + self._managed if self.rb_all.isChecked() else self._dead

    def _refresh_list(self) -> None:
        """List the accounts the current choice would delete, largest first."""
        self._list.clear()
        for f in self.selected_folders():
            name = f.account_name or f"account {f.account_id32}"
            tags = ""
            if f.has_cs2_config:
                tags += " · CS2"
            if f.token_managed:
                tags += " · has saved token"
            self._list.addItem(f"{name} — {_fmt_size(f.size_bytes)}{tags}")

    def showEvent(self, event):
        enable_dark_title_bar(int(self.winId()))
        schedule_capture_exclusion_for_widget(self, enabled=self._exclude_from_capture)
        super().showEvent(event)


class UpdateDialog(QDialog):
    def __init__(
        self,
        parent,
        download_url: str,
        latest_version: str,
        force_update: bool,
        *,
        change_log: str = "",
        exclude_from_capture: bool = True,
    ):
        super().__init__(parent)
        self.download_url = download_url
        self.force_update = force_update
        self._exclude_from_capture = exclude_from_capture

        self.setObjectName("muezza_dialog")
        self.setWindowTitle("Update Available")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setFixedWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(16)

        title = QLabel("Update required" if force_update else "Update available")
        title.setObjectName("dialog_title")
        layout.addWidget(title)

        version = QLabel(
            f"Version {latest_version} is available."
            if not force_update
            else f"Version {latest_version} is required to continue."
        )
        version.setObjectName("info")
        version.setWordWrap(True)
        layout.addWidget(version)

        notes = (change_log or "").strip()
        if notes:
            changelog = QLabel(notes)
            changelog.setObjectName("changelog")
            changelog.setWordWrap(True)
            changelog.setTextFormat(Qt.MarkdownText)
            changelog.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            changelog.setStyleSheet(
                f"color: {palette.TEXT_SECONDARY}; font-size: 12px; background: transparent;"
                " border: none; padding: 10px 12px;"
            )
            # Scroll the notes inside a fixed-height frame so a long changelog can't
            # stretch the window; short ones still size snugly (AdjustToContents).
            changelog_scroll = QScrollArea()
            changelog_scroll.setWidget(changelog)
            changelog_scroll.setWidgetResizable(True)
            changelog_scroll.setFrameShape(QFrame.NoFrame)
            changelog_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            changelog_scroll.setSizeAdjustPolicy(QAbstractScrollArea.AdjustToContents)
            changelog_scroll.setMaximumHeight(180)
            changelog_scroll.setStyleSheet(
                f"QScrollArea {{ background: {palette.SURFACE_ALT}; border: 1px solid {palette.BORDER};"
                " border-radius: 6px; }"
            )
            changelog_scroll.viewport().setStyleSheet("background: transparent;")
            layout.addWidget(changelog_scroll)

        if not force_update:
            prompt = QLabel("Download and install now?")
            prompt.setObjectName("info")
            layout.addWidget(prompt)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        if force_update:
            btn_row.addWidget(self._make_button("Update now", self._update_now, primary=True))
        else:
            btn_row.addWidget(self._make_button("Not now", self.reject, primary=False))
            btn_row.addWidget(self._make_button("Update now", self._update_now, primary=True))

        layout.addLayout(btn_row)

        self.adjustSize()
        self.setFixedSize(self.size())

        self.setWindowModality(
            Qt.ApplicationModal if force_update else Qt.WindowModal
        )

    def _make_button(self, text: str, on_click, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        if not primary:
            btn.setObjectName("secondary")
        # Minimum (not fixed) size + padding so the label never clips when the
        # display scaling enlarges the font; both buttons share the same floor
        # so they stay visually balanced.
        btn.setMinimumSize(108, 36)
        btn.setStyleSheet("min-height: 0; padding: 6px 16px; font-size: 12px;")
        btn.clicked.connect(on_click)
        return btn

    def showEvent(self, event):
        enable_dark_title_bar(int(self.winId()))
        schedule_capture_exclusion_for_widget(self, enabled=self._exclude_from_capture)
        super().showEvent(event)

    def _update_now(self):
        # Opened as a URL by the shell's URL handler, never through a command
        # line: the old `os.system(f"start {url}")` ran whatever the update feed
        # put after an `&`.
        if is_safe_download_url(self.download_url):
            QDesktopServices.openUrl(QUrl(self.download_url))
        if self.force_update:
            QApplication.quit()
        self.accept()

    def closeEvent(self, event):
        if self.force_update:
            QApplication.quit()
        super().closeEvent(event)


class DeadAccountsDialog(QDialog):
    """Offer to remove accounts whose saved token looks dead (expired, or rejected
    by Steam). A checkable list — the checked accounts are returned on accept."""

    def __init__(self, parent, dead_accounts, *, exclude_from_capture: bool = True):
        super().__init__(parent)
        self._exclude_from_capture = exclude_from_capture

        self.setObjectName("muezza_dialog")
        self.setWindowTitle("Accounts not working")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setFixedWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        n = len(dead_accounts)
        title = QLabel(f"{n} account{'s' if n != 1 else ''} not working")
        title.setObjectName("dialog_title")
        layout.addWidget(title)

        msg = QLabel(
            "Their saved token looks dead (expired, or rejected by Steam). Remove "
            "them from your PC? This deletes each one from Steam's login list and "
            "erases its saved token."
        )
        msg.setObjectName("info")
        msg.setWordWrap(True)
        layout.addWidget(msg)

        self._list = QListWidget()
        self._list.setSelectionMode(QListWidget.NoSelection)
        self._list.setMaximumHeight(200)
        for acc in dead_accounts:
            item = QListWidgetItem(f"{acc.get('name', '')}   —   {acc.get('reason', '')}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, acc)
            self._list.addItem(item)
        layout.addWidget(self._list)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        btn_row.addWidget(self._make_button("Keep them", self.reject, primary=False))
        btn_row.addWidget(self._make_button("Remove selected", self.accept, primary=True))
        layout.addLayout(btn_row)

        self.adjustSize()
        self.setFixedSize(self.size())
        self.setWindowModality(Qt.WindowModal)

    def selected_accounts(self) -> list:
        out = []
        for i in range(self._list.count()):
            item = self._list.item(i)
            if item.checkState() == Qt.Checked:
                out.append(item.data(Qt.UserRole))
        return out

    def _make_button(self, text: str, on_click, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        if not primary:
            btn.setObjectName("secondary")
        btn.setMinimumSize(108, 36)
        btn.setStyleSheet("min-height: 0; padding: 6px 16px; font-size: 12px;")
        btn.clicked.connect(on_click)
        return btn

    def showEvent(self, event):
        enable_dark_title_bar(int(self.winId()))
        schedule_capture_exclusion_for_widget(self, enabled=self._exclude_from_capture)
        super().showEvent(event)


class TcNoImportDialog(QDialog):
    """Preview of a TcNo Account Switcher import: every account TcNo knows, what
    importing it would do, and a checkbox for the ones where it changes
    something. Nothing is written until the user confirms."""

    def __init__(self, parent, plan, *, steam_running: bool, exclude_from_capture: bool = True):
        from muezza.application.account_manager.tcno_import import (
            STATUS_ALREADY,
            STATUS_RESTORE,
        )

        super().__init__(parent)
        self._plan = plan
        self._steam_running = steam_running
        self._exclude_from_capture = exclude_from_capture

        self.setObjectName("muezza_dialog")
        self.setWindowTitle("Import from TcNo Account Switcher")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setFixedWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Import from TcNo Account Switcher")
        title.setObjectName("dialog_title")
        layout.addWidget(title)

        restore = plan.count(STATUS_RESTORE)
        already = plan.count(STATUS_ALREADY)
        relogin = len(plan.candidates) - restore - already
        summary = QLabel(
            f"TcNo knows <b>{len(plan.candidates)}</b> Steam account(s): "
            f"<b>{restore}</b> can be restored without signing in, "
            f"<b>{already}</b> are already here, "
            f"<b>{relogin}</b> need a new sign-in."
        )
        summary.setObjectName("info")
        summary.setTextFormat(Qt.RichText)
        summary.setWordWrap(True)
        layout.addWidget(summary)

        if plan.folder_mismatch:
            mismatch = QLabel(
                f"TcNo manages Steam in {plan.tcno_steam_folder}, Muezza uses "
                f"{plan.steam_folder}. Sessions are taken from the Steam Muezza uses."
            )
            mismatch.setObjectName("warning")
            mismatch.setWordWrap(True)
            layout.addWidget(mismatch)
        if not plan.vault_available:
            locked = QLabel(
                "Your token vault can't be read right now, so no sessions can be saved. "
                "Notes and profile data can still be imported."
            )
            locked.setObjectName("warning")
            locked.setWordWrap(True)
            layout.addWidget(locked)

        self._list = QListWidget()
        self._list.setObjectName("import_list")
        self._list.setSelectionMode(QListWidget.NoSelection)
        self._list.setFocusPolicy(Qt.NoFocus)
        self._list.setFixedHeight(260)
        for cand in plan.candidates:
            label = cand.display_name
            if cand.login_name and cand.login_name != cand.display_name:
                label += f"  ({cand.login_name})"
            item = QListWidgetItem(f"{label}\n    {cand.reason}")
            item.setData(Qt.UserRole, cand.steam_id)
            item.setToolTip(f"SteamID {cand.steam_id}" + (f"\nNote: {cand.note}" if cand.note else ""))
            if cand.selectable:
                item.setFlags((item.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsSelectable)
                item.setCheckState(Qt.Checked)
            else:
                item.setFlags(Qt.NoItemFlags)
            self._list.addItem(item)
        self._list.itemChanged.connect(lambda _item: self._refresh())
        layout.addWidget(self._list)

        self._steam_note = QLabel(
            "Steam will be closed briefly to add the restored accounts to its login "
            "list, then started again."
        )
        self._steam_note.setObjectName("warning")
        self._steam_note.setWordWrap(True)
        layout.addWidget(self._steam_note)

        privacy = QLabel(
            "TcNo stores no passwords. Restored sessions are read from Steam's own "
            "encrypted cache on this PC and go straight into Muezza's encrypted "
            "vault — they're never shown or logged. TcNo's Steam Web API key is not "
            "copied, and nothing in TcNo's folder is changed."
        )
        privacy.setObjectName("info")
        privacy.setWordWrap(True)
        layout.addWidget(privacy)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        btn_row.addWidget(self._make_button("Cancel", self.reject, primary=False))
        self._btn_import = self._make_button("Import", self.accept, primary=True)
        btn_row.addWidget(self._btn_import)
        layout.addLayout(btn_row)

        self._refresh()
        self.adjustSize()
        self.setFixedSize(self.size())
        self.setWindowModality(Qt.WindowModal)

    def selected_ids(self) -> list[str]:
        out = []
        for i in range(self._list.count()):
            item = self._list.item(i)
            if item.flags() & Qt.ItemIsUserCheckable and item.checkState() == Qt.Checked:
                out.append(item.data(Qt.UserRole))
        return out

    def _refresh(self) -> None:
        ids = self.selected_ids()
        self._btn_import.setEnabled(bool(ids))
        self._btn_import.setText(f"Import  {len(ids)}" if ids else "Import")
        self._steam_note.setVisible(self._steam_running and self._plan.needs_steam_closed(ids))

    def _make_button(self, text: str, on_click, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        if not primary:
            btn.setObjectName("secondary")
        btn.setMinimumSize(108, 36)
        btn.setStyleSheet("min-height: 0; padding: 6px 16px; font-size: 12px;")
        btn.clicked.connect(on_click)
        return btn

    def showEvent(self, event):
        enable_dark_title_bar(int(self.winId()))
        schedule_capture_exclusion_for_widget(self, enabled=self._exclude_from_capture)
        super().showEvent(event)


class RejectedTokenDialog(QDialog):
    """Steam rejected a pasted token: keep the account anyway, or don't add it.

    Frameless, drawn like the main window's rounded panel. "Don't add" is the
    filled default (Enter/Esc); "Keep account" is outline-only. ``exec_()``
    returns Accepted for keep."""

    RADIUS = 12.0
    BG = QColor(palette.BG)
    BORDER = QColor(palette.BORDER_STRONG)

    def __init__(self, parent, *, exclude_from_capture: bool = True):
        super().__init__(parent)
        self._exclude_from_capture = exclude_from_capture
        self.setObjectName("muezza_dialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(360)

        layout = QVBoxLayout(self)
        # Top is 4px less than the bottom: the title font's own space above
        # the capitals makes up the difference, so the margins read as even.
        layout.setContentsMargins(24, 16, 24, 20)
        layout.setSpacing(6)

        title = QLabel("Steam rejected this token")
        title.setObjectName("dialog_title")
        msg = QLabel("Keep the account anyway? It probably can't log in.")
        msg.setObjectName("info")
        msg.setWordWrap(True)
        for label in (title, msg):
            # No inherited padding/min-height: both lines start on the same
            # left edge and sit tight, so the panel's margins read as even.
            label.setStyleSheet("padding: 0; margin: 0; min-height: 0;")
            label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            layout.addWidget(label)
        layout.addSpacing(10)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        self.btn_keep = QPushButton("Keep account")
        self.btn_keep.setAutoDefault(False)
        self.btn_keep.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {palette.TEXT_SECONDARY}; font-weight: normal;"
            f" border: 1px solid {palette.BORDER_STRONG}; border-radius: 8px; min-height: 0;"
            " padding: 6px 16px; font-size: 12px; }"
            f"QPushButton:hover {{ border-color: {palette.TEXT_MUTED}; color: {palette.TEXT}; }}"
            f"QPushButton:pressed {{ background: {palette.SURFACE_PRESSED}; }}"
        )
        self.btn_skip = QPushButton("Don't add")
        self.btn_skip.setDefault(True)
        self.btn_skip.setStyleSheet("min-height: 0; padding: 6px 16px; font-size: 12px;")
        for btn in (self.btn_keep, self.btn_skip):
            btn.setMinimumSize(108, 34)
            btn_row.addWidget(btn)
        self.btn_keep.clicked.connect(self.accept)
        self.btn_skip.clicked.connect(self.reject)
        layout.addLayout(btn_row)

        self.adjustSize()
        self.setFixedSize(self.size())
        self.setWindowModality(Qt.WindowModal)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.fillPath(path, QBrush(self.BG))
        painter.setPen(QPen(self.BORDER, 1.0))
        painter.drawPath(path)
        painter.end()

    def showEvent(self, event):
        schedule_capture_exclusion_for_widget(self, enabled=self._exclude_from_capture)
        super().showEvent(event)
