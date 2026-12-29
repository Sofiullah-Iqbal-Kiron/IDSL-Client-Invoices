"""Accessible Qt checkboxes styled with the current appearance."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QStyle, QStyleOptionButton

from .theme import colors, mix
from .ui import icon


class CheckBox(QCheckBox):
    def __init__(self, text: str):
        super().__init__(text)
        self.setProperty("customCheck", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(32)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.progress = 0.0
        self.transition = QVariantAnimation(self)
        self.transition.setDuration(125)
        self.transition.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.transition.valueChanged.connect(self.set_progress)
        self.toggled.connect(self.animate)

    def hitButton(self, position):
        return self.rect().contains(position)

    def animate(self, checked: bool) -> None:
        self.transition.stop()
        target = float(checked)
        if not self.isVisible() or not self.style().styleHint(QStyle.StyleHint.SH_Widget_Animate, None, self):
            self.set_progress(target)
            return
        self.transition.setStartValue(self.progress)
        self.transition.setEndValue(target)
        self.transition.start()

    def set_progress(self, value: float) -> None:
        self.progress = value
        self.update()

    def paintEvent(self, event):
        # Qt handles the label, mnemonic, focus order and accessibility state.
        super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        indicator = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        theme = colors()
        active = self.isEnabled()
        hover = active and self.underMouse()
        focus = active and self.hasFocus()
        accent = theme.accent if active else theme.disabled
        edge = accent if hover or focus else theme.muted if active else theme.border
        base = theme.surface if active else theme.background
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if hover or focus:
                painter.setPen(QPen(QColor(accent), 1.2) if focus else Qt.PenStyle.NoPen)
                painter.setBrush(QColor(theme.soft))
                painter.drawRoundedRect(indicator.adjusted(1, 1, -1, -1), 8, 8)
            inset = 6 if self.isDown() else 5
            box = QRectF(indicator).adjusted(inset, inset, -inset, -inset)
            painter.setBrush(QColor(mix(base, accent, self.progress)))
            painter.setPen(QPen(QColor(mix(edge, accent, self.progress)), 1.4))
            painter.drawRoundedRect(box, 5, 5)
            if self.progress:
                painter.setOpacity(self.progress)
                check = icon("check", theme.on_accent if active else theme.surface)
                check.paint(painter, box.toRect().adjusted(1, 1, -1, -1))
