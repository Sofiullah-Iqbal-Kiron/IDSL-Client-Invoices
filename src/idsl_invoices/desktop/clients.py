"""Client directory with compact rows and responsive cards."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from PySide6.QtCore import QSettings, QSignalBlocker, Qt
from PySide6.QtWidgets import QGridLayout, QSizePolicy, QWidget

from ..analytics import billing_totals, client_labels
from ..billing import parse_date
from ..query import client_fields, matches, terms
from .billing_charts import BillingCards, BillingCharts
from .forms import ClientDialog
from .inputs import ChoiceField, TextField
from .menus import ActionMenu, menu_shortcut
from .theme import themes
from .ui import (
    ViewSwitch,
    button,
    column,
    initials,
    label,
    panel,
    row,
    scroll,
)


@dataclass
class Client:
    key: str
    name: str
    contact: str
    fields: dict[str, str]
    count: int
    last: date
    billed: Decimal
    balance: Decimal
    late: bool


class Clients(QWidget):
    def __init__(self, window, preferences: QSettings | None = None):
        super().__init__()
        self.main = window
        layout = column(self, 23, 14)
        self.view = ViewSwitch("clients", preferences)
        layout.addLayout(
            row(
                label("Clients", "h1"),
                None,
                self.view,
                button("New client", self.edit, "user-plus", "primary"),
            )
        )
        self.summary = BillingCards()
        layout.addWidget(self.summary)
        self.charts = BillingCharts(by_client=True)
        self.charts.inspect.connect(self.main.browser.inspect_group)
        self.chart_area = self.charts.area()
        self.client = ChoiceField([])
        self.client.setMinimumWidth(154)
        self.client.setAccessibleName("Chart one client")
        self.year = ChoiceField([])
        self.year.setMinimumWidth(106)
        self.year.setAccessibleName("Chart invoice issue year")
        self.search = TextField("", "Search names, phone, email or address", glyph="search")
        self.search.setAccessibleName("Search clients")
        self.search.setToolTip(
            'Search words, "exact phrases" or -exclusions. Try contact:accounts or address:Dhaka.'
        )
        self.status = ChoiceField(["Any status", "Outstanding", "Overdue", "Settled", "No invoices"])
        self.status.setAccessibleName("Filter by client status")
        self.status.setMinimumWidth(138)
        self.sort = ChoiceField(
            [
                "Name A to Z",
                "Name Z to A",
                "Highest balance",
                "Highest billed",
                "Most invoices",
                "Most recent invoice",
            ]
        )
        self.sort.setAccessibleName("Sort clients")
        self.sort.setMinimumWidth(181)
        layout.addLayout(
            row(
                self.search,
                self.client,
                self.year,
                self.status,
                self.sort,
                button("", self.reset, "funnel-x", "icon", "Clear filters"),
            )
        )
        self.count = label("", "muted")
        layout.addWidget(self.count)
        content = QWidget()
        self.cards = QGridLayout(content)
        self.cards.setContentsMargins(0, 0, 0, 0)
        self.cards.setSpacing(14)
        self.cards.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.area = scroll(content)
        layout.addWidget(self.area, 1)
        layout.addWidget(self.chart_area, 1)
        self.search.textChanged.connect(self.filter)
        self.status.currentIndexChanged.connect(self.filter)
        self.sort.currentIndexChanged.connect(self.filter)
        self.client.currentIndexChanged.connect(self.filter)
        self.year.currentIndexChanged.connect(self.build_profiles)
        self.view.changed.connect(self.build_profiles)
        themes().changed.connect(self.arrange)
        self.columns = 1
        self.reload()

    def reload(self) -> None:
        library = self.main.library
        self.directory = dict(library.clients)
        for record in library.records:
            self.directory.setdefault(record.client_id, {"name": record.spec.client.name})
        names = client_labels([], {key: profile["name"] for key, profile in self.directory.items()})
        years = sorted({parse_date(r.spec.issue_date).year for r in library.records}, reverse=True)
        with QSignalBlocker(self.client), QSignalBlocker(self.year):
            previous_client, previous_year = self.client.currentData(), self.year.currentData()
            self.client.clear()
            self.client.addItem("All clients", "")
            for key, name in sorted(names.items(), key=lambda item: item[1].casefold()):
                self.client.addItem(name, key)
            self.year.clear()
            self.year.addItem("All years", None)
            for year in years:
                self.year.addItem(str(year), year)
            for control, old in ((self.client, previous_client), (self.year, previous_year)):
                control.setCurrentIndex(max(0, control.findData(old)))
        self.build_profiles()

    def build_profiles(self):
        library = self.main.library
        self.profiles = []
        self.records = []
        history = {}
        year = self.year.currentData() if self.view.charts else None
        for record in library.records:
            if year and parse_date(record.spec.issue_date).year != year:
                continue
            self.records.append(record)
            history.setdefault(record.client_id, []).append(record)
        for key, data in sorted(self.directory.items(), key=lambda pair: pair[1]["name"].casefold()):
            records = history.get(key, [])
            totals = billing_totals(records)
            contact = "   ·   ".join(
                filter(None, (data.get("email"), data.get("phone"), data.get("website")))
            )
            self.profiles.append(
                Client(
                    key,
                    data["name"],
                    contact,
                    client_fields(key, data),
                    len(records),
                    parse_date(records[0].spec.issue_date) if records else date.min,
                    totals.billed,
                    totals.outstanding,
                    bool(totals.late_count),
                )
            )
        self.filter()

    def reset(self):
        self.client.setCurrentIndex(0)
        self.year.setCurrentIndex(0)
        self.status.setCurrentIndex(0)
        self.search.clear()

    def filter(self):
        query = terms(self.search.text())
        status = self.status.currentIndex()
        charting = self.view.charts
        selected = self.client.currentData() if charting else None
        self.results = [
            client
            for client in self.profiles
            if (not selected or selected == client.key)
            and matches(client.fields, query)
            and (
                True,
                client.balance > 0,
                client.late,
                client.count and not client.balance,
                not client.count,
            )[status]
        ]
        sort = self.sort.currentIndex()
        if sort == 1:
            self.results.reverse()
        elif sort >= 2:
            key = ["balance", "billed", "count", "last"][sort - 2]
            self.results.sort(key=lambda client: getattr(client, key), reverse=True)
        self.count.setText(f"{len(self.results)} of {len(self.profiles)} clients")
        for widget in (self.summary, self.client, self.year, self.chart_area):
            widget.setVisible(charting)
        self.area.setVisible(not charting)
        self.sort.setVisible(not charting)
        if charting:
            names = {c.key: c.name for c in self.results}
            records = [r for r in self.records if r.client_id in names]
            self.summary.display(records)
            self.charts.profiles = names
            self.charts.display(records)
            self.count.setText(f"{len(names)} of {len(self.profiles)} clients   ·   {len(records)} invoices")
            return
        self.area.verticalScrollBar().setValue(0)
        self.arrange()

    def column_count(self):
        return max(1, (self.width() - 60) // 302) if self.view.grid else 1

    def arrange(self):
        if self.view.charts:
            return
        while self.cards.count():
            widget = self.cards.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        for index in range(self.columns):
            self.cards.setColumnStretch(index, 0)
        self.columns = self.column_count()
        for index in range(self.columns):
            self.cards.setColumnStretch(index, 1)
        if not self.results:
            empty = label(
                "No matching clients" if self.profiles else "Create a client to start billing.", "muted"
            )
            self.cards.addWidget(empty, 0, 0, 1, self.columns)
        for index, client in enumerate(self.results):
            self.cards.addWidget(self.card(client), index // self.columns, index % self.columns)

    def card(self, client: Client):
        key = client.key
        card = panel()
        box = column(card, 16, 12)
        letters, foreground, fill = initials(key, client.name)
        avatar = label(letters, "bold")
        avatar.setFixedSize(40, 40)
        avatar.setStyleSheet(f"background: {fill}; color: {foreground}; border-radius: 20px;")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info = QWidget()
        info.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        identity = column(info, 0, 3)
        title = label(client.name, "h2")
        title.setWordWrap(True)
        identity.addWidget(title)
        details = label(client.contact or key, "small")
        details.setToolTip(client.contact or key)
        details.setWordWrap(True)
        identity.addWidget(details)
        pencil = button("", lambda: self.edit(key), "pencil", "icon", "Edit client")
        history = button(f"Invoices ({client.count})", lambda: self.main.history(key), "file-text", "link")
        new = button("New invoice", lambda: self.main.edit(client=key), "plus", "soft")
        has_profile = key in self.main.library.clients
        pencil.setVisible(has_profile)
        new.setVisible(has_profile)

        def show_actions(pos):
            menu = ActionMenu(self, f"Actions for {client.name}")
            menu.command("View invoices", "file-text", history.click)
            menu.command("Chart history", "chart-column", lambda: self.chart_history(key))
            if has_profile:
                menu.command("New invoice", "plus", new.click)
                menu.addSeparator()
                menu.command("Edit client", "pencil", pencil.click)
            menu.popup(card.mapToGlobal(pos))

        card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        card.customContextMenuRequested.connect(show_actions)
        menu_shortcut(card, lambda: show_actions(card.rect().center()))
        balance = label(f"BDT {client.balance:,.2f}", "accent")
        caption = label("Outstanding" if client.balance else "Balance due", "small")
        if self.view.grid:
            header = row(avatar, info, pencil)
            header.setStretch(1, 1)
            box.addLayout(header)
            box.addWidget(panel("divider"))
            box.addLayout(row(caption, None, balance))
            box.addLayout(row(history, None, new, spacing=3))
        else:
            totals = QWidget()
            summary = column(totals, 0, 3)
            summary.addWidget(balance)
            summary.addWidget(caption)
            header = row(avatar, info, totals, history, new, pencil, spacing=12)
            header.setStretch(1, 1)
            box.addLayout(header)
        return card

    def chart_history(self, key: str):
        self.reset()
        self.charts.period.group.button(1).setChecked(True)
        self.client.setCurrentIndex(self.client.findData(key))
        self.view.group.button(2).click()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.column_count() != self.columns:
            self.arrange()

    def edit(self, key: str = "") -> None:
        dialog = ClientDialog(self, self.main.library, key)
        dialog.accepted.connect(self.main.refresh)
        dialog.open()
