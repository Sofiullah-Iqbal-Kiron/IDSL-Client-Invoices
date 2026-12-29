"""Chart controls, legend and selected group details shared by billing and private reports."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..analytics import PERIODS, BillingBucket
from ..billing import Record
from ..profit_query import ProfitBucket
from .chart_plot import ChartPlot
from .inputs import ChoiceField
from .theme import colors
from .ui import Segments, button, column, label, panel, row, scroll


def dot(color: str) -> QIcon:
    image = QPixmap(18, 18)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(3, 3, 12, 12)
    return QIcon(image)


class ChartPanel(QWidget):
    title: str
    series_names: dict[str, tuple[str, ...]]
    fields: tuple[str, ...]
    ranks: dict[str, str]

    inspect = Signal(object)

    def __init__(self, *, compact: bool = False):
        super().__init__()
        self.compact = compact
        self.records: list[Record] = []
        self.plot = ChartPlot(self.title)
        self.period = Segments([(title, "") for title in PERIODS.values()], "Compare by")
        self.period.group.button(1).setChecked(True)
        self.period.group.idClicked.connect(self.rebuild)
        self.rank = ChoiceField(list(self.ranks.values()))
        self.rank.setAccessibleName("Order clients by")
        self.rank.setMinimumWidth(192)
        self.rank.currentIndexChanged.connect(self.rebuild)
        self.units = Segments([(name, "") for name in self.series_names], "Chart metric")
        self.units.group.idClicked.connect(self.set_units)
        self.kind = Segments([("Columns", ""), ("Lines", "")], "Chart type")
        self.kind.group.idClicked.connect(self.set_series)
        self.main = panel()
        body = column(self.main, 13, 7)
        body.addLayout(row(self.units, None, self.rank, self.kind, spacing=4))
        self.legend = []
        for i, title in enumerate(self.series_names["Amounts"]):
            control = button(title, lambda index=i: self.toggle_series(index), role="series")
            control.setIconSize(QSize(13, 13))
            control.setCheckable(True)
            control.setChecked(True)
            self.legend.append(control)
        body.addLayout(row(*self.legend, None, spacing=3))
        body.addWidget(self.plot, 1)
        self.window = label("", "small")
        self.earlier = button("", lambda: self.plot.page(-1), "chevron-left", "icon", "Previous page")
        self.later = button("", lambda: self.plot.page(1), "chevron-right", "icon", "Next page")
        self.paging = QWidget()
        self.paging.setLayout(row(None, self.earlier, self.window, self.later, None, spacing=6))
        body.addWidget(self.paging)
        layout = row(self.main, spacing=12)
        if compact:
            self.build_footer()
        else:
            self.details = scroll(self.build_details())
            self.details.setMinimumWidth(226)
            self.details.setMaximumWidth(274)
            self.details.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
            layout.addWidget(self.details, 1)
            layout.setStretch(0, 3)
        self.setLayout(layout)
        self.plot.selected.connect(self.update_details)
        self.plot.activated.connect(self.drill_down)

    def build_footer(self):
        """Keep the dashboard plot wide and place its selection below the axis."""
        self.selection = label("", "bold")
        self.selection.setWordWrap(True)
        self.selection.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.inspect_button = button("View invoices", self.drill_down, "arrow-right", "soft")
        footer = row(self.selection, self.inspect_button)
        footer.setStretch(0, 1)
        self.main.layout().addWidget(panel("divider"))
        self.main.layout().addLayout(footer)

    def compact_details(self):
        if not self.plot.points:
            self.selection.clear()
            self.inspect_button.setEnabled(False)
            return
        point = self.plot.points[self.plot.current]
        self.selection.setText(f"{point.label}    ·    {point.summary}")
        self.selection.setToolTip(self.plot.point_text(point))
        self.inspect_button.setEnabled(bool(point.records))

    def build_details(self):
        card = panel()
        body = column(card, 12, 6)
        self.previous = button("", lambda: self.move(-1), "chevron-left", "icon", "Previous group")
        self.next = button("", lambda: self.move(1), "chevron-right", "icon", "Next group")
        self.position = label("", "caption")
        body.addLayout(row(self.position, None, self.previous, self.next, spacing=3))
        self.heading = label("", "h2")
        self.coverage = label("", "small")
        body.addWidget(self.heading)
        body.addWidget(self.coverage)
        body.addWidget(panel("divider"))
        self.figures = []
        for index, title in enumerate(self.fields):
            if index == len(self.series_names["Amounts"]):
                body.addWidget(panel("divider"))
            value = label("", "bold")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.figures.append(value)
            body.addLayout(row(label(title, "muted"), None, value, spacing=3))
        self.comparison = QWidget()
        comparison = column(self.comparison, 0, 4)
        comparison.addWidget(panel("divider"))
        self.compare_title = label("", "bold")
        comparison.addWidget(self.compare_title)
        self.changes = []
        for name in self.series_names["Amounts"]:
            change = label("", "bold")
            self.changes.append(change)
            comparison.addLayout(row(label(name, "small"), None, change, spacing=3))
        self.open_invoices = button("View invoices", self.drill_down, "list", "soft")
        body.addWidget(self.open_invoices)
        body.addWidget(self.comparison)
        body.addStretch()
        return card

    @property
    def grouping(self) -> str:
        return list(PERIODS)[self.period.group.checkedId()]

    def reset(self):
        self.period.group.button(1).setChecked(True)
        self.kind.group.button(0).setChecked(True)
        self.units.group.button(0).setChecked(True)
        self.rank.setCurrentIndex(0)
        self.plot.points = []
        self.set_units()

    def display(self, records: list[Record]):
        self.records = records
        self.rebuild()

    def buckets(self, rank: str) -> list[BillingBucket] | list[ProfitBucket]:
        raise NotImplementedError

    def palette_for(self, mode: str) -> tuple[str, ...]:
        raise NotImplementedError

    def rebuild(self):
        clients = self.grouping == "client"
        self.rank.setVisible(clients)
        self.kind.setVisible(not clients)
        points = self.buckets(list(self.ranks)[self.rank.currentIndex()])
        self.configure_series()
        self.plot.replace(points, self.grouping)

    def set_units(self):
        for control in self.legend:
            control.setChecked(True)
        self.set_series()

    def toggle_series(self, index: int):
        if not any(c.isChecked() for c in self.legend if not c.isHidden()):
            self.legend[index].setChecked(True)
        self.set_series()

    def set_series(self):
        self.configure_series()
        self.plot.select(self.plot.current)

    def configure_series(self):
        self.plot.mode = list(self.series_names)[self.units.group.checkedId()]
        self.plot.lines = self.grouping != "client" and bool(self.kind.group.checkedId())
        titles = self.series_names[self.plot.mode]
        self.plot.titles = titles
        self.plot.tints = self.palette_for(self.plot.mode)
        for i, control in enumerate(self.legend):
            control.setVisible(i < len(titles))
        active = self.legend[: len(titles)]
        for control, name, tint in zip(active, titles, self.plot.tints, strict=True):
            control.setText(name)
            control.setToolTip(f"Show or hide {name.lower()}")
            control.setIcon(dot(tint if control.isChecked() else colors().handle))
        self.plot.series = [i for i, control in enumerate(active) if control.isChecked()]

    def move(self, delta: int):
        self.plot.select(self.plot.current + delta)

    def drill_down(self):
        if self.plot.points and self.plot.points[self.plot.current].records:
            self.inspect.emit(self.plot.points[self.plot.current])

    def update_details(self):
        size = len(self.plot.points)
        self.paging.setVisible(size > self.plot.capacity)
        if self.compact:
            self.compact_details()
        if not size:
            return
        start = self.plot.start
        stop = start + self.plot.visible_count
        self.window.setText(f"{start + 1} - {stop} of {size}")
        self.earlier.setEnabled(start > 0)
        self.later.setEnabled(stop < size)
        if self.compact:
            return
        index = self.plot.current
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index < size - 1)
        self.position.setText(f"{'CLIENT' if self.grouping == 'client' else 'PERIOD'}   {index + 1} / {size}")
        self.show_point(self.plot.points[index])
        earlier = self.plot.points[index - 1] if index else None
        changes = self.plot.points[index].changes(earlier) if earlier else None
        self.comparison.setVisible(changes is not None)
        if changes:
            self.compare_title.setText(f"Change vs {earlier.label}")
            for widget, value in zip(self.changes, changes, strict=True):
                widget.setText(f"{value:+,.2f}" if value else "0.00")

    def show_point(self, point: BillingBucket | ProfitBucket):
        width = max(150, self.details.width() - 43)
        title = self.heading.fontMetrics().elidedText(point.label, Qt.TextElideMode.ElideRight, width)
        self.heading.setText(title)
        self.heading.setToolTip(point.label)
        self.coverage.setText(point.summary)
        self.open_invoices.setEnabled(bool(point.records))
        self.open_invoices.setText(f"View invoices ({len(point.records)})")
        for index, (widget, value) in enumerate(
            zip(
                self.figures,
                (*point.series("Amounts"), *point.series(list(self.series_names)[1])),
                strict=True,
            )
        ):
            if value is None:
                text = "N/A" if point.totals else "Pending"
            else:
                text = f"{value:,.2f}" + ("%" if index >= len(self.series_names["Amounts"]) else "")
            widget.setText(text)
            widget.setStyleSheet(f"color: {colors().danger}" if value is not None and value < 0 else "")
