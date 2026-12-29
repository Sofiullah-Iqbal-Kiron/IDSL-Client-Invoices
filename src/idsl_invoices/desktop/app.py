"""Native IDSL Invoices desktop entry point."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QWidget,
)

from .. import __version__
from ..billing import DOCUMENT_ERRORS, Record
from ..config import default_workspace, preferences
from ..library import Library
from .brand import BrandLogo
from .browser import Browser
from .clients import Clients
from .costs import CostReport
from .dashboard import Dashboard
from .editor import Editor
from .feedback import Notice, open_path, show_error
from .forms import SettingsDialog
from .theme import themes
from .ui import (
    apply_theme,
    button,
    column,
    label,
    panel,
    row,
)


class MainWindow(QMainWindow):
    def __init__(self, library: Library, preferences: QSettings | None = None):
        super().__init__()
        self.library = library
        self.preferences = preferences
        self.setWindowTitle("IDSL Invoices")
        self.setMinimumSize(865, 570)
        screen = self.screen().availableGeometry()
        self.resize(min(1340, screen.width() - 32), min(850, screen.height() - 60))
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.home = QWidget()
        self.stack.addWidget(self.home)
        layout = QHBoxLayout(self.home)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.rail = panel("rail")
        self.rail.setFixedWidth(207)
        layout.addWidget(self.rail)
        side = column(self.rail, 16, 7)
        self.logo = BrandLogo(137)
        side.addSpacing(9)
        side.addLayout(row(None, self.logo, None))
        side.addSpacing(10)
        side.addWidget(panel("divider"))
        side.addSpacing(9)
        side.addWidget(label("   WORKSPACE", "caption"))
        side.addSpacing(4)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.browser = Browser(library, preferences)
        self.browser.edit_requested.connect(self.edit)
        self.browser.contact_changed.connect(self.refresh)
        self.notice = Notice(self)
        self.browser.feedback.connect(self.notice.notify)
        self.clients = Clients(self, preferences)
        self.dashboard = Dashboard(library, preferences)
        self.dashboard.new_invoice.connect(self.edit)
        self.dashboard.issues.connect(self.browser.show_errors)
        self.dashboard.open_records.connect(self.browser.open_records)
        self.dashboard.review_costs.connect(self.review_costs)
        self.costs = CostReport(library)
        self.nav = QButtonGroup(self)
        for page, title, glyph in (
            (self.dashboard, "Dashboard", "chart-column"),
            (self.browser, "Invoices", "file-text"),
            (self.clients, "Clients", "users"),
            (self.costs, "Costs && profit", "banknote"),
        ):
            index = self.pages.addWidget(page)
            nav = button("  " + title, lambda target=page: self.navigate(target), glyph, "nav")
            nav.setCheckable(True)
            nav.setIconSize(QSize(20, 20))
            self.nav.addButton(nav, index)
            side.addWidget(nav)
        self.nav.button(self.pages.indexOf(self.dashboard)).setChecked(True)
        self.cost_report = self.nav.button(self.pages.indexOf(self.costs))
        self.cost_report.setToolTip("Private IDSL costs and profits")
        side.addStretch()
        side.addWidget(button("  Back up", self.backup, "database-backup", "nav"))
        side.addWidget(button("  Refresh", self.refresh, "refresh-cw", "nav"))
        side.addWidget(button("  Settings", self.settings, "settings", "nav"))
        side.addWidget(panel("divider"))
        self.location = button("  Open folder", self.open_folder, "folder-open", "nav")
        self.location.setToolTip(str(self.library.outs))
        side.addWidget(self.location)
        self.editor: Editor | None = None
        for key, callback in [
            (QKeySequence.StandardKey.New, self.edit),
            (QKeySequence.StandardKey.Find, self.find),
            (QKeySequence.StandardKey.Refresh, self.refresh),
        ]:
            shortcut = QShortcut(key, self.home)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)

    def find(self) -> None:
        search = self.pages.currentWidget().search
        search.setFocus()
        search.selectAll()

    def cost_scope(self) -> list[Record]:
        return self.dashboard.filtered if self.costs.from_dashboard else self.browser.visible_records()

    def navigate(self, page: QWidget) -> None:
        if page is self.costs:
            if self.pages.currentWidget() is self.browser:
                self.costs.from_dashboard = False
            self.costs.update_scope(self.cost_scope())
        elif page is self.dashboard:
            self.dashboard.refresh()
        self.pages.setCurrentWidget(page)
        self.nav.button(self.pages.indexOf(page)).setChecked(True)

    def review_costs(self) -> None:
        self.costs.from_dashboard = True
        self.costs.reset()
        self.costs.switch_view(0)
        self.navigate(self.costs)

    def open_folder(self) -> None:
        open_path(self, self.library.outs if self.library.outs.is_dir() else self.library.root)

    def backup(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self,
            "Private backup including IDSL costs and payment details",
            "IDSL-private-backup.zip",
            "ZIP (*.zip)",
        )
        if name:
            try:
                self.library.backup(Path(name))
                self.notice.notify("Saved private workspace backup")
            except DOCUMENT_ERRORS as exc:
                show_error(self, exc)

    def history(self, key: str) -> None:
        if self.browser.view.charts:
            self.browser.view.group.button(0).click()
        self.browser.reset()
        self.browser.client.setCurrentIndex(self.browser.client.findData(key))
        self.navigate(self.browser)

    def edit(self, record: Record | None = None, mode: str = "new", client: str = "") -> None:
        if self.editor:
            return
        try:
            page = self.pages.currentWidget()
            selected = client or (page.client.currentData() if page is not self.clients else "")
            self.editor = Editor(
                self.library,
                record,
                duplicate=mode in {"duplicate", "monthly"},
                client=selected,
                payment=mode == "payment",
                monthly=mode == "monthly",
            )
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc)
            return
        self.editor.closed.connect(self.finish_editor)
        self.editor.saved.connect(self.finish_editor)
        self.stack.addWidget(self.editor)
        self.stack.setCurrentWidget(self.editor)

    def finish_editor(self, record: Record | None = None) -> None:
        self.editor.stop_preview()
        self.stack.setCurrentWidget(self.home)
        self.stack.removeWidget(self.editor)
        self.editor.deleteLater()
        self.editor = None
        self.refresh()
        if record:
            self.navigate(self.browser)
            if record.path not in [r.path for r in self.browser.visible_records()]:
                self.browser.reset()
            for index, item in enumerate(self.browser.visible_records()):
                if item.path == record.path:
                    self.browser.select_record(index)
                    break
            self.notice.notify(f"Saved {record.spec.invoice_number} and its PDF")

    def refresh(self) -> None:
        try:
            self.library.reload()
            self.browser.library = self.library
            self.browser.reload()
            self.clients.reload()
            self.dashboard.reload(self.library)
            self.costs.reload(self.library, self.cost_scope())
            self.location.setToolTip(str(self.library.outs))
        except DOCUMENT_ERRORS as exc:
            show_error(self, exc)

    def settings(self) -> None:
        dialog = SettingsDialog(self, self.library)

        def apply_settings():
            if self.preferences is not None:
                themes().selection.save(self.preferences)
            if self.library is dialog.library:
                return
            self.library = dialog.library
            if self.preferences is not None:
                self.preferences.setValue("workspace", str(self.library.root))
            self.refresh()

        dialog.accepted.connect(apply_settings)
        dialog.open()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "notice"):
            self.notice.reposition()
        if hasattr(self, "rail"):
            self.rail.setFixedWidth(165 if self.width() < 1180 else 207)
            self.cost_report.setText("  IDSL costs" if self.width() < 1180 else "  Costs && profit")

    def closeEvent(self, event) -> None:
        if self.editor and not self.editor.can_leave():
            event.ignore()
        else:
            if self.editor:
                self.editor.stop_preview()
            event.accept()


def main() -> int:
    if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
    app = QApplication(sys.argv)
    app.setApplicationName("IDSL Invoices")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("IDSL")
    app.setOrganizationDomain("idsl.com.bd")
    settings = preferences()
    apply_theme(app, settings)
    root = default_workspace()
    try:
        window = MainWindow(Library(root), settings)
    except DOCUMENT_ERRORS as exc:
        show_error(None, exc, "Could not open IDSL Invoices")
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
