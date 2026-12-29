"""Live appearance controls for the desktop settings dialog."""

from __future__ import annotations

import sys

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from .feedback import show_error
from .launcher import install_launcher
from .theme import MODES, THEMES, Appearance, colors, themes
from .ui import Button, button, column, icon, label, panel, row


class ThemeChoice(QPushButton):
    """Show a small invoice register in the candidate palette."""

    def __init__(self, name: str):
        super().__init__()
        self.name = name
        self.setProperty("kind", "theme")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(115)
        self.setMinimumWidth(86)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        active = colors()
        sample = THEMES[self.name][int(active.dark)]
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.save()
            painter.translate(9, 10)
            painter.scale((self.width() - 18) / 90, 1)

            def block(x, y, width, height, color, radius=2):
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(x, y, width, height), radius, radius)

            block(0, 0, 90, 67, sample.line, 6)
            block(1, 1, 88, 65, sample.background, 5)
            block(1, 1, 20, 65, sample.surface, 5)
            block(5, 7, 7, 7, sample.accent, 3.5)
            block(4, 21, 14, 6, sample.soft)
            for y in (32, 39, 46):
                block(5, y, 11, 2, sample.border, 1)
            block(27, 8, 23, 4, sample.text)
            block(63, 6, 20, 8, sample.accent)
            block(27, 20, 56, 40, sample.surface, 4)
            for y in (26, 37, 48):
                block(32, y, 6, 6, sample.soft, 3)
                block(41, y + 1, 19, 3, sample.muted)
                block(66, y, 12, 5, sample.accent if y == 26 else sample.border)
            painter.restore()
            checked = self.isChecked()
            painter.setPen(QColor(active.accent if checked else active.secondary))
            font = self.font()
            font.setBold(checked)
            painter.setFont(font)
            rect = QRect(0, 80, self.width(), 27)
            if checked:
                start = (self.width() - painter.fontMetrics().horizontalAdvance(self.name) - 18) // 2
                icon("check", active.accent).paint(painter, start, 86, 15, 15)
                rect.adjust(18, 0, 0, 0)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.name)


class AppearancePanel(QWidget):
    def __init__(self):
        super().__init__()
        self.initial = themes().selection
        body = column(self, 20, 12)
        body.addWidget(label("Mode", "bold"))
        modes = panel("switch")
        controls = QHBoxLayout(modes)
        controls.setContentsMargins(4, 4, 4, 4)
        controls.setSpacing(4)
        self.modes = QButtonGroup(self)
        for mode, glyph in zip(MODES, ("monitor", "sun", "moon"), strict=True):
            choice = Button(mode, glyph, "switch")
            choice.setCheckable(True)
            self.modes.addButton(choice)
            controls.addWidget(choice, 1)
            choice.setChecked(mode == self.initial.mode)
        body.addWidget(modes)
        body.addSpacing(6)
        body.addWidget(label("Color theme", "bold"))
        self.options = QButtonGroup(self)
        choices = row(spacing=9)
        for name in THEMES:
            tile = ThemeChoice(name)
            self.options.addButton(tile)
            choices.addWidget(tile)
            tile.setChecked(name == self.initial.theme)
        body.addLayout(choices)
        body.addSpacing(3)
        note = label("Appearance is saved on this device. Invoice PDFs keep their original colors.", "muted")
        note.setWordWrap(True)
        body.addWidget(note)
        if sys.platform.startswith("linux"):
            self.launcher = button("Add to app menu", self.add_launcher, role="soft")
            self.launcher.setIcon(self.windowIcon())
            self.launcher.setToolTip("Create or update the IDSL Invoices launcher for this user")
            body.addLayout(row(self.launcher, None))
        body.addStretch()
        self.options.buttonClicked.connect(self.preview)
        self.modes.buttonClicked.connect(self.preview)
        themes().changed.connect(self.update_previews)

    def add_launcher(self):
        try:
            install_launcher()
        except (OSError, ValueError) as exc:
            show_error(self, exc, "Could not add launcher")
            return
        self.launcher.setText("Added to app menu")

    def update_previews(self):
        for tile in self.options.buttons():
            tile.update()

    def preview(self):
        choice = Appearance(self.options.checkedButton().name, self.modes.checkedButton().text())
        if choice != themes().selection:
            themes().apply(choice)

    def restore(self):
        if self.initial != themes().selection:
            themes().apply(self.initial)
