"""Interactive Qt plot for grouped invoice statistics. Only screen coordinates use floats."""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ..analytics import BillingBucket
from ..profit_query import ProfitBucket
from .theme import colors

CENTER = Qt.AlignmentFlag.AlignCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def axis_ticks(values: list[Decimal], intervals: int, counts: bool = False) -> list[Decimal]:
    """Round the scale outwards to whole steps and always include a zero baseline."""
    low, high = min([Decimal(0), *values]), max([Decimal(0), *values])
    if low == high:
        return [Decimal(0), Decimal(1)]
    target = (high - low) / intervals
    if counts:
        target = max(Decimal(1), target)
    unit = Decimal(10) ** target.adjusted()
    step = next(unit * n for n in (1, 2, 5, 10) if unit * n >= target)
    first = int((low / step).to_integral_value(ROUND_FLOOR))
    last = int((high / step).to_integral_value(ROUND_CEILING))
    return [step * n for n in range(first, last + 1)]


def tick_label(value: Decimal, margins: bool) -> str:
    suffix = "%" if margins else ""
    for divisor, symbol in ((10**12, "T"), (10**9, "B"), (10**6, "M"), (1000, "k")):
        if abs(value) >= divisor:
            return f"{value / divisor:f}{symbol}{suffix}"
    return f"{value:f}{suffix}"


class ChartPlot(QWidget):
    selected = Signal()
    activated = Signal()
    left = 64

    def __init__(self, title: str):
        super().__init__()
        self.setMinimumSize(305, 152)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName(title)
        self.titles: tuple[str, ...] = ()
        self.tints: tuple[str, ...] = ()
        self.points: list[BillingBucket | ProfitBucket] = []
        self.period = "month"
        self.mode = "Amounts"
        self.lines = False
        self.series = [0, 1, 2]
        self.current = self.start = 0
        self.hover = -1

    @property
    def capacity(self) -> int:
        return max(1, (self.width() - self.left) // (104 if self.period == "client" else 57))

    @property
    def visible_count(self) -> int:
        return min(self.capacity, len(self.points))

    @property
    def stride(self) -> float:
        return (self.width() - self.left) / max(1, self.visible_count)

    def point_text(self, point: BillingBucket | ProfitBucket) -> str:
        lines = [point.label, point.summary]
        values = point.series(self.mode)
        for name, value in zip(self.titles, values, strict=True):
            if value is None:
                text = "N/A"
            elif self.mode == "Coverage":
                text = str(value)
            else:
                suffix = "%" if self.mode in ("Rates", "Margins") else " BDT"
                text = f"{value:,.2f}{suffix}"
            lines.append(f"{name}  {text}")
        return "\n".join(lines)

    def replace(self, points: list[BillingBucket | ProfitBucket], period: str):
        key = self.points[self.current].key if self.points and self.period == period else None
        self.points = points
        self.period = period
        self.hover = -1
        initial = 0 if period == "client" else len(points) - 1
        index = next((i for i, p in enumerate(points) if p.key == key), initial)
        self.start = 0
        self.select(index)

    def select(self, index: int):
        self.current = min(max(0, index), max(0, len(self.points) - 1))
        self.start = min(self.start, self.current, len(self.points) - self.visible_count)
        self.start = max(0, self.start, self.current + 1 - self.capacity)
        if self.points:
            self.setAccessibleDescription(self.point_text(self.points[self.current]))
        else:
            self.setAccessibleDescription("")
        self.update()
        self.selected.emit()

    def page(self, delta: int):
        self.start = max(0, min(self.start + delta * self.capacity, len(self.points) - self.visible_count))
        self.select(self.current + delta * self.capacity)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.select(self.current)

    def index_at(self, x: float) -> int:
        if self.points and self.left <= x < self.width():
            return self.start + int((x - self.left) / self.stride)
        return -1

    def mouseMoveEvent(self, event):
        index = self.index_at(event.position().x())
        if self.hover != index:
            self.hover = index
            self.setCursor(Qt.CursorShape.PointingHandCursor if index >= 0 else Qt.CursorShape.ArrowCursor)
            QToolTip.hideText()
            if index >= 0:
                text = escape(self.point_text(self.points[index])).replace("\n", "<br>")
                QToolTip.showText(event.globalPosition().toPoint(), f"<div>{text}</div>", self)
            self.update()

    def leaveEvent(self, event):
        self.hover = -1
        QToolTip.hideText()
        self.update()

    def mousePressEvent(self, event):
        index = self.index_at(event.position().x())
        if index >= 0 and event.button() == Qt.MouseButton.LeftButton:
            self.select(index)
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        positions = {
            Qt.Key.Key_Left: self.current - 1,
            Qt.Key.Key_Right: self.current + 1,
            Qt.Key.Key_Home: 0,
            Qt.Key.Key_End: len(self.points) - 1,
        }
        if key in positions:
            self.select(positions[key])
        elif key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            self.page(-1 if key == Qt.Key.Key_PageUp else 1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.points:
            self.activated.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        if not self.points:
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            font = QFont(self.font())
            font.setPixelSize(11)
            font.setWeight(QFont.Weight.Medium)
            painter.setFont(font)
            self.draw_plot(painter)

    def draw_plot(self, painter: QPainter):
        theme = colors()
        top, bottom = 12, self.height() - 44
        values = [p.series(self.mode) for p in self.points]
        shown = [row[i] for row in values for i in self.series if row[i] is not None]
        ticks = axis_ticks(shown, min(6, max(2, (bottom - top) // 42)), self.mode == "Coverage")

        def y(value: Decimal) -> float:
            ratio = (value - ticks[0]) / (ticks[-1] - ticks[0])
            return bottom - float(ratio) * (bottom - top)

        def x(index: int) -> float:
            return self.left + (index - self.start + 0.5) * self.stride

        for index in (self.hover, self.current):
            if self.start <= index < self.start + self.visible_count:
                width = min(self.stride - 3, 150)
                rect = QRectF(x(index) - width / 2, 1, width, self.height() - 2)
                painter.setPen(
                    QColor(theme.accent) if self.hasFocus() and index == self.current else Qt.PenStyle.NoPen
                )
                painter.setBrush(QColor(theme.soft if index == self.current else theme.hover))
                painter.drawRoundedRect(rect, 9, 9)

        for tick in ticks if shown else ():
            cy = y(tick)
            painter.setPen(QPen(QColor(theme.line if tick else theme.handle), 1))
            painter.drawLine(QPointF(self.left, cy), QPointF(self.width(), cy))
            painter.setPen(QColor(theme.muted))
            painter.drawText(
                QRectF(0, cy - 9, self.left - 8, 18),
                RIGHT,
                tick_label(tick, self.mode in ("Margins", "Rates")),
            )

        if not shown:
            painter.setPen(QColor(theme.muted))
            message = "No costs recorded" if self.mode == "Amounts" else "No rate available"
            painter.drawText(QRectF(self.left, top, self.width() - self.left, bottom - top), CENTER, message)

        tints = self.tints
        previous: dict[int, QPointF] = {}
        width = min(28, self.stride * 0.7 / len(self.series))
        for index in range(self.start, self.start + self.visible_count):
            point = self.points[index]
            cx = x(index)
            self.draw_label(painter, point, cx, bottom, index == self.current)
            if self.lines and index and not point.follows(self.points[index - 1]):
                previous.clear()
            for slot, metric in enumerate(self.series):
                value = values[index][metric]
                if value is None:
                    previous.pop(metric, None)
                    continue
                tint = QColor(tints[metric])
                cy = y(value)
                if self.lines:
                    current = QPointF(cx, cy)
                    pen = QPen(tint, 2.5)
                    if self.titles[metric] == "Overdue":
                        pen.setStyle(Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    if metric in previous:
                        painter.drawLine(previous[metric], current)
                    painter.setBrush(tint)
                    painter.setPen(QPen(QColor(theme.surface), 1.5))
                    radius = 5.5 if index == self.current else 4
                    if self.titles[metric] == "Overdue":
                        painter.drawRect(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))
                    else:
                        painter.drawEllipse(current, radius, radius)
                    previous[metric] = current
                else:
                    start = cx + (slot - len(self.series) / 2) * width + 1
                    height = abs(cy - y(Decimal(0)))
                    bar = QRectF(start, min(cy, y(Decimal(0))), width - 2, max(2, height))
                    painter.setBrush(tint)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawRoundedRect(bar, min(3, height / 3), min(3, height / 3))
            if shown and all(values[index][i] is None for i in self.series):
                painter.setPen(QColor(theme.muted))
                text = "Pending" if isinstance(point, ProfitBucket) and not point.tracked else "N/A"
                painter.drawText(QRectF(cx - self.stride / 2, bottom - 27, self.stride, 20), CENTER, text)

    def draw_label(
        self, painter: QPainter, point: BillingBucket | ProfitBucket, x: float, bottom: int, selected: bool
    ):
        theme = colors()
        text = point.label
        if self.period in ("month", "quarter"):
            unit, year = text.split()
            text = unit[:3] + "\n" + year
        else:
            text = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(self.stride - 8))
        painter.setPen(QColor(theme.accent if selected else theme.secondary))
        painter.drawText(QRectF(x - self.stride / 2, bottom + 4, self.stride, 36), CENTER, text)
