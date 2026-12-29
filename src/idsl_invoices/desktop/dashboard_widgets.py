"""Payment distribution and interactive client rankings for the home page."""

from __future__ import annotations

import math
from collections import Counter
from datetime import date
from decimal import Decimal

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QProgressBar, QSizePolicy, QWidget

from ..analytics import BILLING_METRICS, billing_buckets
from ..billing import Record, parse_date
from ..profit_query import METRICS, profit_buckets
from ..query import overdue
from .chart_panel import dot
from .inputs import ChoiceField
from .theme import colors
from .ui import button, column, label, row

STATUSES = ("Paid", "Partial", "Unpaid")


class StatusRing(QWidget):
    """Show disjoint payment states. An overdue invoice remains unpaid or partial."""

    chosen = Signal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(134, 134)
        self.setMouseTracking(True)
        self.setAccessibleName("Invoice payment status")
        self.counts = Counter()
        self.hover = ""

    def display(self, counts: Counter):
        self.counts = counts
        self.hover = ""
        self.setAccessibleDescription(", ".join(f"{k} {counts[k]}" for k in STATUSES))
        self.update()

    def geometry_values(self):
        center = QRectF(self.rect()).center()
        radius = min(89, self.width() / 2 - 14, self.height() / 2 - 14)
        return center, radius, min(21, radius * 0.23)

    def paintEvent(self, event):
        theme = colors()
        center, radius, thickness = self.geometry_values()
        ring = QRectF(0, 0, 2 * radius, 2 * radius)
        ring.moveCenter(center)
        total = self.counts.total()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(theme.line), thickness))
            painter.drawEllipse(ring)
            position = 90 * 16
            for state in STATUSES:
                if not self.counts[state]:
                    continue
                span = round(5760 * self.counts[state] / total)
                gap = min(44, span // 4) if self.counts[state] < total else 0
                pen = QPen(QColor(theme.status[state][0]), thickness + (4 if self.hover == state else 0))
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                painter.setPen(pen)
                painter.drawArc(ring, position - gap // 2, -span + gap)
                position -= span
            font = QFont(self.font())
            font.setWeight(QFont.Weight.ExtraBold)
            font.setPixelSize(27)
            painter.setFont(font)
            painter.setPen(QColor(theme.text))
            count = self.counts[self.hover] if self.hover else total
            painter.drawText(ring.translated(0, -9), Qt.AlignmentFlag.AlignCenter, str(count))
            font.setPixelSize(12)
            font.setWeight(QFont.Weight.Medium)
            painter.setFont(font)
            painter.setPen(QColor(theme.muted))
            title = self.hover or ("Invoice" if total == 1 else "Invoices")
            painter.drawText(ring.translated(0, 15), Qt.AlignmentFlag.AlignCenter, title)

    def hit(self, point: QPointF) -> str:
        center, radius, thickness = self.geometry_values()
        delta = point - center
        if abs(math.hypot(delta.x(), delta.y()) - radius) > thickness / 2 + 3:
            return ""
        fraction = (math.atan2(delta.x(), -delta.y()) % math.tau) / math.tau
        remaining = fraction * self.counts.total()
        for state in STATUSES:
            remaining -= self.counts[state]
            if remaining < 0:
                return state
        return ""

    def mouseMoveEvent(self, event):
        self.hover = self.hit(event.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.hover else Qt.CursorShape.ArrowCursor)
        self.update()

    def leaveEvent(self, event):
        self.hover = ""
        self.update()

    def mousePressEvent(self, event):
        state = self.hit(event.position())
        if state and event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(state)
        else:
            super().mousePressEvent(event)


class PaymentMix(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.setMinimumWidth(234)
        layout = column(self, 16, 7)
        layout.addWidget(label("Payment status", "h2"))
        self.ring = StatusRing()
        layout.addWidget(self.ring, 1)
        self.choices = {}
        for state in STATUSES:
            choice = button(state, lambda name=state: self.ring.chosen.emit(name), role="link")
            count = label("", "bold")
            share = label("", "muted")
            share.setFixedWidth(52)
            share.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            layout.addLayout(row(choice, None, count, share))
            self.choices[state] = (choice, count, share)

    def display(self, records: list[Record]):
        counts = Counter(r.status for r in records)
        self.ring.display(counts)
        for state, (choice, number, share) in self.choices.items():
            choice.setIcon(dot(colors().status[state][0]))
            number.setText(str(counts[state]))
            share.setText(f"{counts[state] / len(records):.1%}" if records else "")
            choice.setToolTip(f"Filter by {state.lower()} invoices")


class ClientRanking(QFrame):
    selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.records = []
        self.ranking_metric = ChoiceField(list(BILLING_METRICS.values()))
        self.ranking_metric.setMinimumWidth(175)
        self.ranking_metric.setAccessibleName("Rank clients by")
        self.ranking_metric.currentIndexChanged.connect(self.rebuild)
        body = column(self, 16, 10)
        body.addLayout(row(label("Top clients", "h2"), None, self.ranking_metric))
        self.rows = []
        for i in range(5):
            group = QWidget()
            layout = column(group, 0, 2)
            client = button("", lambda index=i: self.selected.emit(self.points[index].key), role="link")
            client.setObjectName("rankedClient")
            client.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            value = label("", "bold")
            header = row(client, value)
            header.setStretch(0, 1)
            layout.addLayout(header)
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setFixedHeight(5)
            bar.setTextVisible(False)
            layout.addWidget(bar)
            self.rows.append((group, client, value, bar))
            body.addWidget(group)
        self.empty = label("No recorded costs for these invoices.", "muted")
        body.addWidget(self.empty)
        body.addStretch()

    def display(self, records: list[Record], private: bool):
        self.records = records
        if private and self.ranking_metric.count() == len(BILLING_METRICS):
            self.ranking_metric.addItems(list(METRICS.values()))
        elif not private:
            if self.ranking_metric.currentIndex() >= len(BILLING_METRICS):
                self.ranking_metric.setCurrentIndex(0)
            while self.ranking_metric.count() > len(BILLING_METRICS):
                self.ranking_metric.removeItem(self.ranking_metric.count() - 1)
        self.rebuild()

    def rebuild(self):
        key = [*BILLING_METRICS, *METRICS][self.ranking_metric.currentIndex()]
        if key in METRICS:
            self.points = [p for p in profit_buckets(self.records, "client", key) if p.totals][:5]
        else:
            self.points = billing_buckets(self.records, "client", key)[:5]
        amounts = [getattr(p.totals, key) for p in self.points]
        peak = max(map(abs, amounts), default=Decimal(0))
        self.empty.setVisible(not self.points)
        for i, (group, client, value, bar) in enumerate(self.rows):
            group.setVisible(i < len(self.points))
            if i >= len(self.points):
                continue
            point = self.points[i]
            amount = amounts[i]
            client.setToolTip(point.label)
            client.setAccessibleName(f"Filter by {point.label}")
            value.setText(f"{amount:,.2f}")
            color = colors().danger if amount < 0 else colors().accent
            bar.setStyleSheet(
                f"QProgressBar {{border: 0; background:{colors().line}; border-radius:2px;}} "
                f"QProgressBar::chunk {{background:{color}; border-radius:2px;}}"
            )
            bar.setAccessibleName(f"{point.label} · {self.ranking_metric.currentText()} · {value.text()} BDT")
            bar.setValue(round(abs(amount) * 1000 / peak) if peak else 0)
        self.fit_labels()

    def fit_labels(self):
        for _, client, value, _ in self.rows:
            width = max(70, self.width() - 70 - value.sizeHint().width())
            text = client.fontMetrics().elidedText(client.toolTip(), Qt.TextElideMode.ElideRight, width)
            client.setText(text.replace("&", "&&"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_labels()


class InvoiceQueue(QFrame):
    """Direct access to invoices needing attention without changing register filters."""

    opened = Signal(object, int)

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.records = []
        self.order = ChoiceField(["Due first", "Overdue", "Due in 7 days", "Most recent", "Highest balance"])
        self.order.setMinimumWidth(160)
        self.order.setAccessibleName("Invoices to review")
        self.order.currentIndexChanged.connect(self.rebuild)
        body = column(self, 16, 10)
        self.browse = button(
            "", lambda: self.opened.emit(self.matches, 0), "arrow-right", "icon", "Open all matching invoices"
        )
        body.addLayout(row(label("Invoices", "h2"), None, self.order, self.browse, spacing=4))
        self.empty = label("", "muted")
        body.addWidget(self.empty)
        self.rows = []
        for i in range(5):
            group = QWidget()
            number = button("", lambda index=i: self.opened.emit(self.matches, index), role="link")
            detail = label("", "small")
            detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            amount = label("", "bold")
            header = row(number, detail, amount, spacing=4)
            header.setStretch(1, 1)
            group.setLayout(header)
            body.addWidget(group)
            self.rows.append((group, number, detail, amount))
        body.addStretch()

    def display(self, records: list[Record]):
        self.records = records
        self.rebuild()

    def rebuild(self):
        today = date.today()
        mode = self.order.currentIndex()
        matches = [r for r in self.records if r.spec.totals.balance_due > 0]
        matches.sort(key=lambda r: parse_date(r.spec.due_date))
        if mode == 1:
            matches = [r for r in matches if overdue(r, today)]
        elif mode == 2:
            matches = [r for r in matches if 0 <= (parse_date(r.spec.due_date) - today).days <= 7]
        elif mode == 3:
            matches = sorted(self.records, key=lambda r: parse_date(r.spec.issue_date), reverse=True)
        elif mode == 4:
            matches.sort(key=lambda r: r.spec.totals.balance_due, reverse=True)
        self.matches = matches
        self.browse.setEnabled(bool(matches))
        self.browse.setToolTip(f"Browse {len(matches)} matching invoices")
        self.empty.setText("No invoices due in the next 7 days." if mode == 2 else "No matching balances.")
        self.empty.setVisible(not matches)
        for i, (group, number, detail, amount) in enumerate(self.rows):
            group.setVisible(i < len(matches))
            if i >= len(matches):
                continue
            record = matches[i]
            spec = record.spec
            number.setText(spec.invoice_number.replace("&", "&&"))
            detail.setToolTip(spec.client.name)
            days = (today - parse_date(spec.due_date)).days
            due = f"{days}d late" if overdue(record, today) else f"Due {spec.due_date}"
            info = record.status if mode == 3 else due
            balance = spec.totals.grand_total if mode == 3 else spec.totals.balance_due
            amount.setText(f"{balance:,.2f}")
            amount.setToolTip("Total billed in BDT" if mode == 3 else "Outstanding in BDT")
            amount.setStyleSheet(f"color: {colors().danger}" if overdue(record, today) else "")
            number.setToolTip(f"{spec.client.name} · {info}")
            detail.setAccessibleName(info)
        self.fit_labels()

    def fit_labels(self):
        for _, number, detail, amount in self.rows:
            info = detail.accessibleName()
            width = self.width() - 50 - number.sizeHint().width() - amount.sizeHint().width()
            remaining = width - detail.fontMetrics().horizontalAdvance(info + " · ")
            if remaining >= 42:
                name = detail.fontMetrics().elidedText(
                    detail.toolTip(), Qt.TextElideMode.ElideRight, remaining
                )
                info = f"{name} · {info}"
            detail.setText(info)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_labels()
