"""List and grid delegates for the invoice register."""

from __future__ import annotations

from PySide6.QtCore import (
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QHeaderView,
    QListView,
    QStyle,
    QStyledItemDelegate,
)

from ..query import overdue
from .brand import NUMBER_FONT
from .theme import colors
from .ui import icon, initials


class InvoiceHeader(QHeaderView):
    def __init__(self, parent):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setMouseTracking(True)
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)

    def paintSection(self, painter, rect, index):
        theme = colors()
        text = self.model().headerData(index, self.orientation()) or ""
        sorted_here = self.isSortIndicatorShown() and index == self.sortIndicatorSection()
        hover = (
            self.viewport().underMouse()
            and self.logicalIndexAt(self.viewport().mapFromGlobal(self.cursor().pos())) == index
        )
        painter.save()
        painter.fillRect(rect, QColor(theme.hover if hover and text else theme.background))
        painter.setPen(QColor(theme.line))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        highlighted = sorted_here or (hover and bool(text))
        tint = theme.accent if highlighted else theme.secondary
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(tint))
        area = rect.adjusted(9, 0, -26 if sorted_here else -6, 0)
        painter.drawText(
            area,
            Qt.AlignmentFlag.AlignVCenter,
            painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(0, area.width())),
        )
        if sorted_here and text:
            glyph = "arrow-down" if self.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder else "arrow-up"
            icon(glyph, tint).paint(painter, rect.right() - 23, rect.center().y() - 8, 16, 16)
        painter.restore()

    def mousePressEvent(self, event):
        index = self.logicalIndexAt(event.position().toPoint())
        if index >= 0 and self.model().headerData(index, self.orientation()):
            super().mousePressEvent(event)


def draw_actions(painter, bounds: QRect, hover: bool) -> None:
    theme = colors()
    if hover:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.active))
        painter.drawRoundedRect(bounds, 9, 9)
    icon("ellipsis", theme.accent if hover else theme.muted).paint(painter, bounds.adjusted(7, 7, -7, -7))


class InvoiceCell(QStyledItemDelegate):
    def paint(self, painter, option, index):
        self.initStyleOption(option, index)
        theme = colors()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cell = option.rect
        record = index.data(Qt.ItemDataRole.UserRole)
        value = index.data()
        selected = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        background = theme.soft if selected else theme.hover if hover else theme.surface
        painter.fillRect(cell, QColor(background))
        painter.setPen(QColor(theme.line))
        painter.drawLine(cell.bottomLeft(), cell.bottomRight())
        rect = cell.adjusted(9, 0, -8, 0)
        align = Qt.AlignmentFlag
        middle = align.AlignVCenter | align.AlignLeft

        def font(size: int, weight=QFont.Weight.Medium):
            face = QFont(option.font)
            if index.column() == 1:
                face.setFamily(NUMBER_FONT)
            face.setPixelSize(size)
            face.setWeight(weight)
            painter.setFont(face)

        def words(bounds, text, color, alignment=middle):
            painter.setPen(QColor(color))
            painter.drawText(
                bounds,
                alignment,
                painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(0, bounds.width())),
            )

        font(13)
        col = index.column()
        if col == 0:
            letters, foreground, fill = initials(record.client_id, value)
            avatar = QRect(rect.left() + 7, cell.center().y() - 17, 34, 34)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(fill))
            painter.drawEllipse(avatar)
            font(12, QFont.Weight.Bold)
            words(avatar, letters, foreground, align.AlignCenter)
            area = rect.adjusted(51, 0, 0, 0)
            font(13, QFont.Weight.Bold)
            words(area.adjusted(0, -10, 0, -10), value, theme.text)
            font(11)
            words(area.adjusted(0, 10, 0, 10), record.spec.project or record.spec.billing_period, theme.muted)
        elif col == 1:
            font(12, QFont.Weight.DemiBold)
            words(rect, value, theme.accent)
        elif col == 4:
            font(13, QFont.Weight.Bold)
            partial = record.status == "Partial"
            offset = -10 if partial else 0
            words(
                rect.adjusted(0, offset, -10, offset),
                value,
                theme.text,
                align.AlignVCenter | align.AlignRight,
            )
            if partial:
                font(11)
                words(
                    rect.adjusted(0, 10, -10, 10),
                    f"{record.spec.totals.balance_due:,.2f} due",
                    theme.status["Partial"][0],
                    align.AlignVCenter | align.AlignRight,
                )
        elif col == 5:
            font(12, QFont.Weight.DemiBold)
            badge(painter, rect, value)
        elif col == 6:
            bounds = QRect(0, 0, 34, 34)
            bounds.moveCenter(cell.center())
            draw_actions(painter, bounds, hover)
        else:
            font(12)
            words(rect, value, theme.danger if col == 3 and overdue(record) else theme.secondary)
        painter.restore()


def badge(painter, rect: QRect, status: str) -> None:
    foreground, fill = colors().status[status]
    bounds = QRect(rect.x(), rect.center().y() - 12, painter.fontMetrics().horizontalAdvance(status) + 31, 25)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(fill))
    painter.drawRoundedRect(bounds, 12, 12)
    painter.setBrush(QColor(foreground))
    painter.drawEllipse(bounds.left() + 10, bounds.center().y() - 3, 6, 6)
    painter.setPen(QColor(foreground))
    painter.drawText(bounds.adjusted(21, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, status)


def actions_rect(rect: QRect) -> QRect:
    return QRect(rect.right() - 48, rect.top() + 13, 34, 34)


class InvoiceTile(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter: QPainter, option, index):
        theme = colors()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = option.rect.adjusted(6, 6, -6, -6)
        record = index.data(Qt.ItemDataRole.UserRole)
        spec = record.spec
        selected = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        painter.setBrush(QColor(theme.soft if selected else theme.hover if hover else theme.surface))
        painter.setPen(QColor(theme.accent if selected or hover else theme.line))
        painter.drawRoundedRect(bounds, 11, 11)

        def text(y, value, size, color, bold=False, left=0, right=0, align_right=False, mono=False):
            font = QFont(option.font)
            if mono:
                font.setFamily(NUMBER_FONT)
            font.setPixelSize(size)
            font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Medium)
            painter.setFont(font)
            painter.setPen(QColor(color))
            rect = QRect(bounds.x() + 16 + left, bounds.y() + y, bounds.width() - 32 - left - right, 23)
            align = Qt.AlignmentFlag.AlignRight if align_right else Qt.AlignmentFlag.AlignLeft
            short = painter.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, rect.width())
            painter.drawText(rect, align | Qt.AlignmentFlag.AlignVCenter, short)

        icon("file-text", theme.accent).paint(painter, bounds.x() + 15, bounds.y() + 15, 18, 18)
        text(12, spec.invoice_number, 12, theme.accent, True, left=25, right=33, mono=True)
        draw_actions(painter, actions_rect(option.rect), hover)
        text(45, spec.client.name, 16, theme.text, True)
        text(67, spec.project or spec.billing_period, 12, theme.muted)
        text(103, f"BDT {spec.totals.grand_total:,.2f}", 17, theme.text, True, right=90)
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(record.status) + 31
        badge(painter, QRect(bounds.right() - width - 15, bounds.top() + 103, width, 25), record.status)
        painter.setPen(QColor(theme.line))
        painter.drawLine(bounds.x() + 16, bounds.top() + 140, bounds.right() - 16, bounds.top() + 140)
        if record.status == "Partial":
            text(149, f"{spec.totals.balance_due:,.2f} due", 12, theme.status["Partial"][0], right=128)
        else:
            text(149, spec.issue_date, 12, theme.muted, right=128)
        caption = "Paid " + spec.paid_date if spec.is_paid else "Due " + spec.due_date
        if spec.is_paid and not spec.paid_date:
            caption = "Settled"
        text(149, caption, 12, theme.danger if overdue(record) else theme.muted, left=100, align_right=True)
        painter.restore()


class InvoiceGrid(QListView):
    actions = Signal(object)

    def __init__(self, model):
        super().__init__()
        self.setModel(model)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QListView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(290, 196))
        self.setItemDelegate(InvoiceTile(self))
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("invoiceGrid")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.actions.emit)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Qt wraps the final tile when its right edge exactly meets the viewport.
        width = self.viewport().width() - 1
        cell = QSize(max(1, width // max(1, width // 280)), 196)
        if self.gridSize() != cell:
            self.setGridSize(cell)

    def mouseReleaseEvent(self, event):
        pos = event.position().toPoint()
        index = self.indexAt(pos)
        if (
            event.button() == Qt.MouseButton.LeftButton
            and index.isValid()
            and actions_rect(self.visualRect(index)).contains(pos)
        ):
            self.actions.emit(pos)
            return
        super().mouseReleaseEvent(event)
