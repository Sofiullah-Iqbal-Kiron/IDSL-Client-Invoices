"""Dialogs for client profiles, line items and local issuer preferences."""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QGridLayout,
    QWidget,
)

from ..billing import DOCUMENT_ERRORS
from ..config import deep_merge
from ..contacts import whatsapp_number
from ..currency import to_decimal
from ..library import Library
from ..query import AMOUNT_FIELDS, DATE_FIELDS, Ranges
from ..schema import InvoiceItem
from .appearance import AppearancePanel
from .brand import BrandLogo
from .checkbox import CheckBox
from .date_picker import DateField
from .inputs import ChoiceField, NumberField, TextArea, TextField, set_error
from .ui import Tabs, button, column, field, label, row, scroll


class Form(QDialog):
    def __init__(self, parent: QWidget, title: str):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.setMinimumWidth(530)
        self.layout_box = column(self, 22, 15)
        self.layout_box.addLayout(row(label(title, "h2"), None, BrandLogo(115, tagline=True)))
        self.error = label("", "error")
        self.error.setWordWrap(True)
        self.error.hide()

    def finish(self, action: str) -> None:
        self.layout_box.addWidget(self.error)
        self.layout_box.addLayout(
            row(None, button("Cancel", self.reject), button(action, self.accept, "check", "primary"))
        )

    def accept(self) -> None:
        try:
            self.submit()
        except DOCUMENT_ERRORS as exc:
            invalid = next((w for w in self.findChildren(QWidget) if w.property("invalid")), None)
            if invalid is not None:
                invalid.setFocus()
            self.error.setText(invalid.accessibleDescription() if invalid is not None else str(exc))
            self.error.show()
            return
        super().accept()


class RangeDialog(Form):
    def __init__(self, parent, current: Ranges, *, private_metrics: dict[str, str] | None = None):
        super().__init__(parent, "Filter costs and profit" if private_metrics else "Filter invoices")
        self.ranges = current
        self.when = ChoiceField(["Issue date", "Due date", "Payment date"])
        self.when.setAccessibleName("Date to filter")
        self.when.setCurrentIndex(list(DATE_FIELDS).index(current.date_field))
        self.layout_box.addWidget(self.when)
        self.start = DateField(current.start or date.today().replace(day=1))
        self.end = DateField(current.end or date.today())
        self.start.setAccessibleName("Start date")
        self.end.setAccessibleName("End date")
        self.from_date = CheckBox("From")
        self.to_date = CheckBox("Through")
        for check, editor, value in (
            (self.from_date, self.start, current.start),
            (self.to_date, self.end, current.end),
        ):
            check.setChecked(bool(value))
            editor.setEnabled(bool(value))
            check.toggled.connect(editor.setEnabled)
            check.toggled.connect(self.clear_date_error)
            editor.dateChanged.connect(self.clear_date_error)
        self.layout_box.addLayout(row(self.from_date, self.start, self.to_date, self.end))
        self.metrics = dict(
            zip(AMOUNT_FIELDS, ["Invoice total", "Outstanding balance", "Amount collected"], strict=True)
        )
        if private_metrics:
            self.metrics.update(private_metrics)
        self.amount = ChoiceField(list(self.metrics.values()))
        self.amount.setAccessibleName("Amount to filter")
        self.amount.setCurrentIndex(list(self.metrics).index(current.amount_field))
        self.layout_box.addWidget(self.amount)
        self.minimum = NumberField("" if current.minimum is None else str(current.minimum), "BDT", "Minimum")
        self.maximum = NumberField("" if current.maximum is None else str(current.maximum), "BDT", "Maximum")
        self.minimum.setAccessibleName("Minimum amount in BDT")
        self.maximum.setAccessibleName("Maximum amount in BDT")
        self.minimum.textChanged.connect(self.maximum.validate_number)
        self.amount.currentIndexChanged.connect(self.update_bounds)
        self.update_bounds()
        self.layout_box.addLayout(row(self.minimum, self.maximum))
        self.layout_box.addLayout(row(button("Clear ranges", self.clear, role="link"), None))
        self.finish("Apply filters")

    def update_bounds(self):
        metric = list(self.metrics)[self.amount.currentIndex()]
        for bound in (self.minimum, self.maximum):
            bound.allow_negative = metric in ("billed_profit", "collected_profit")
            bound.validate_number()

    def clear(self):
        self.from_date.setChecked(False)
        self.to_date.setChecked(False)
        self.minimum.clear()
        self.maximum.clear()
        self.error.hide()

    def clear_date_error(self):
        set_error(self.end)

    def submit(self):
        def amount(field):
            text = field.text().strip()
            if field.property("invalid"):
                raise ValueError(field.accessibleDescription())
            return to_decimal(text) if text else None

        start = self.start.date().toPython() if self.from_date.isChecked() else None
        end = self.end.date().toPython() if self.to_date.isChecked() else None
        minimum, maximum = amount(self.minimum), amount(self.maximum)
        try:
            self.ranges = Ranges(
                list(DATE_FIELDS)[self.when.currentIndex()],
                start,
                end,
                list(self.metrics)[self.amount.currentIndex()],
                minimum,
                maximum,
            )
        except ValueError as exc:
            set_error(self.end if start and end and start > end else self.maximum, str(exc))
            raise


class ClientDialog(Form):
    def __init__(self, parent: QWidget, library: Library, key: str = ""):
        super().__init__(parent, "Edit client" if key else "New client")
        self.library = library
        self.key = key
        self.raw = library.clients.get(key, {})
        grid = QGridLayout()
        self.layout_box.addLayout(grid)
        self.name = TextField(self.raw.get("name", ""), "Business or individual", glyph="building-2")
        self.slug = TextField(key, "Folder name", glyph="hash")
        self.slug.setEnabled(not key)
        self.manual_id = bool(key)
        self.name.textChanged.connect(self.suggest_id)
        self.slug.textEdited.connect(self.edit_id)
        field(grid, 0, 0, "Client name", self.name)
        field(grid, 0, 1, "Client ID", self.slug)
        self.address = TextArea(
            "\n".join(self.raw.get("addressLines", [])), placeholder="Street, city and country"
        )
        field(grid, 1, 0, "Billing address", self.address, 2)
        self.entries = {}
        for i, (name, caption) in enumerate(
            [
                ("attention", "Attention"),
                ("phone", "Phone"),
                ("email", "Email"),
                ("website", "Website"),
                ("taxId", "Tax ID"),
                ("phoneWhatsApp", "WhatsApp (optional)"),
            ]
        ):
            glyph = {
                "attention": "user-round",
                "phone": "phone",
                "email": "mail",
                "website": "globe",
                "taxId": "contact",
                "phoneWhatsApp": "message-circle",
            }[name]
            self.entries[name] = TextField(self.raw.get(name, ""), glyph=glyph)
            field(grid, 2 + i // 2, i % 2, caption, self.entries[name])
        self.entries["phoneWhatsApp"].setPlaceholderText("Defaults to Phone")
        self.entries["phoneWhatsApp"].setToolTip("Used only for sharing. The invoice still shows Phone.")
        self.finish("Save client")

    def edit_id(self) -> None:
        self.manual_id = True

    def suggest_id(self, text: str) -> None:
        if not self.manual_id:
            self.slug.setText(re.sub("[^a-z0-9]+", "", text.lower()))

    def submit(self) -> None:
        key = self.slug.text().strip()
        set_error(self.name, "" if self.name.text().strip() else "Enter a client name.")
        set_error(self.slug, "" if key else "Enter a client ID.")
        data = dict(self.raw, id=self.raw.get("id", key), name=self.name.text().strip())
        data["addressLines"] = self.address.toPlainText().strip().splitlines()
        data.update({name: field.text().strip() for name, field in self.entries.items()})
        if data["phoneWhatsApp"]:
            try:
                data["phoneWhatsApp"] = "+" + whatsapp_number(data["phoneWhatsApp"])
            except ValueError as exc:
                set_error(self.entries["phoneWhatsApp"], str(exc))
                raise
        else:
            data.pop("phoneWhatsApp")
        self.library.save_client(key, data, create=not self.key)
        self.key = key


class ItemDialog(Form):
    def __init__(self, parent: QWidget, raw: dict | None = None):
        super().__init__(parent, "Edit line item" if raw else "Add line item")
        self.raw = raw or {}
        self.entries = {}
        grid = QGridLayout()
        self.layout_box.addLayout(grid)
        for key, caption, y, x, width, default in [
            ("title", "Service or item", 0, 0, 3, ""),
            ("quantity", "Quantity", 1, 0, 1, "1"),
            ("unitPrice", "Rate", 1, 1, 1, ""),
            ("period", "Period or unit", 1, 2, 1, self.raw.get("unit", "Unit")),
            ("category", "Category", 2, 0, 1, ""),
            ("section", "Section heading", 2, 1, 2, ""),
        ]:
            value = str(self.raw.get(key, default))
            if key == "quantity":
                self.entries[key] = NumberField(value, positive=True)
            elif key == "unitPrice":
                self.entries[key] = NumberField(value, "BDT", "0.00")
            else:
                self.entries[key] = TextField(value, glyph="tag" if key == "title" else "")
            field(grid, y, x, caption, self.entries[key], width)
        self.description = TextArea(
            self.raw.get("description", ""), 82, "Describe the service or deliverable"
        )
        self.details = TextArea(
            "\n".join(self.raw.get("details", [])), 78, "Add each detail on a separate line"
        )
        field(grid, 3, 0, "Description", self.description, 3)
        field(grid, 4, 0, "Bullet points", self.details, 3)
        self.total = label("", "accent")
        self.layout_box.addWidget(self.total)
        self.entries["quantity"].textChanged.connect(self.calculate)
        self.entries["unitPrice"].textChanged.connect(self.calculate)
        self.calculate()
        self.finish("Save item" if raw else "Add item")

    def calculate(self) -> None:
        try:
            item = InvoiceItem.from_dict(
                {
                    "title": "Item",
                    "unitPrice": self.entries["unitPrice"].text().strip(),
                    "quantity": self.entries["quantity"].text().strip(),
                }
            )
            self.total.setText(f"Line total    BDT {item.line_total:,.2f}")
        except (ValueError, ArithmeticError):
            self.total.setText("Enter a quantity and rate.")

    def submit(self) -> None:
        data = {name: widget.text().strip() for name, widget in self.entries.items()}
        set_error(self.entries["title"], "" if data["title"] else "Enter a service or item.")
        for key in ("quantity", "unitPrice"):
            if not data[key]:
                set_error(self.entries[key], "Enter a number.")
        data["description"] = self.description.toPlainText().strip()
        data["details"] = self.details.toPlainText().strip().splitlines()
        item = InvoiceItem.from_dict(data)
        data["unitPrice"] = str(item.unit_price)
        data["quantity"] = item.quantity_display
        self.raw = dict(self.raw, **data)


class SettingsDialog(Form):
    def __init__(self, parent: QWidget, library: Library):
        super().__init__(parent, "Settings")
        self.library = library
        self.resize(690, 680)
        self.workspace = library.root
        cfg = deep_merge(library.public, library.private)
        self.entries = {}
        self.tabs = Tabs(["monitor", "building-2", "contact", "banknote"])
        self.layout_box.addWidget(self.tabs)
        self.appearance = AppearancePanel()
        self.tabs.addTab(self.appearance, "Appearance")
        self.rejected.connect(self.appearance.restore)
        for tab, fields in {
            "Company": [
                ("brand.fullName", "Business name"),
                ("brand.shortName", "Short name"),
                ("brand.location", "Letterhead address"),
                ("brand.cityCountry", "City and country"),
                ("brand.tagline", "Footer tagline"),
                ("brand.tin", "TIN (internal)"),
                ("signatory.name", "Signatory"),
                ("signatory.role", "Role"),
            ],
            "Contact": [
                ("contact.phone", "Phone"),
                ("contact.phoneWhatsApp", "Letterhead phone"),
                ("contact.email", "Email"),
                ("contact.website", "Website URL"),
                ("contact.websiteDisplay", "Website display name"),
            ],
            "Payment": [
                ("payment.bank.bankName", "Bank"),
                ("payment.bank.accountName", "Account name"),
                ("payment.bank.accountNumber", "Account number"),
                ("payment.bank.routingNumber", "Routing number"),
                ("payment.bank.branchName", "Branch"),
                ("payment.bank.branchDistrict", "District"),
                ("payment.mfsProviders", "Mobile payment providers"),
                ("payment.mfsNumber", "Mobile payment number"),
            ],
        }.items():
            page = QWidget()
            self.tabs.addTab(scroll(page), tab)
            box = column(page, 16)
            grid = QGridLayout()
            box.addLayout(grid)
            for i, (key, caption) in enumerate(fields):
                value = cfg
                for component in key.split("."):
                    value = value.get(component, "")
                if key.startswith("payment.") and value == "Provided on official invoice":
                    value = ""
                glyph = {
                    "brand.fullName": "building-2",
                    "brand.location": "map-pin",
                    "contact.email": "mail",
                    "contact.phone": "phone",
                    "contact.website": "globe",
                    "signatory.name": "user-round",
                }.get(key, "")
                widget = TextField(str(value), glyph=glyph)
                self.entries[key] = widget
                field(grid, i // 2, i % 2, caption, widget)
            if tab == "Payment":
                self.include_payment = CheckBox("Include payment details on official PDFs")
                self.include_payment.setChecked(not cfg["payment"].get("redacted", True))
                box.insertWidget(0, self.include_payment)
                self.include_payment.toggled.connect(self.payment_state)
                self.payment_state(self.include_payment.isChecked())
            box.addStretch()
        self.layout_box.addWidget(label("Workspace folder", "field"))
        self.path = TextField(str(self.workspace), glyph="folder")
        self.path.setAccessibleName("Workspace folder")
        self.path.setReadOnly(True)
        self.layout_box.addLayout(row(self.path, button("Browse", self.choose, "folder")))
        self.explanation = label("Company and payment settings are saved locally in this workspace.", "small")
        self.layout_box.addWidget(self.explanation)
        self.initial_payment = self.include_payment.isChecked()
        self.initial_fields = {key: widget.text() for key, widget in self.entries.items()}
        self.finish("Save settings")

    def payment_state(self, active: bool) -> None:
        for key, widget in self.entries.items():
            if key.startswith("payment."):
                widget.setEnabled(active)

    def issuer_changed(self) -> bool:
        return self.initial_payment != self.include_payment.isChecked() or any(
            widget.text() != self.initial_fields[key] for key, widget in self.entries.items()
        )

    def choose(self) -> None:
        if self.issuer_changed():
            self.error.setText("Save or cancel your edits before switching workspaces.")
            self.error.show()
            return
        directory = QFileDialog.getExistingDirectory(
            self, "Choose a folder containing outs and config", str(self.workspace)
        )
        if directory:
            self.workspace = Path(directory)
            if self.workspace.name == "outs":
                self.workspace = self.workspace.parent
            self.path.setText(str(self.workspace))
            switching = self.workspace != self.library.root
            self.tabs.setEnabled(not switching)
            self.explanation.setText(
                "Save settings to open this workspace. Your current files will stay in place."
                if switching
                else "Company and payment settings are saved locally in this workspace."
            )

    def submit(self) -> None:
        if self.workspace != self.library.root:
            self.library = Library(self.workspace)
            return
        if not self.issuer_changed():
            return
        private = deepcopy(self.library.private)
        for key, widget in self.entries.items():
            parts = key.split(".")
            block = private
            for component in parts[:-1]:
                block = block.setdefault(component, {})
            block[parts[-1]] = widget.text().strip()
        if not private["brand"]["fullName"]:
            raise ValueError("Enter a business name.")
        payment = private["payment"]
        payment["redacted"] = not self.include_payment.isChecked()
        if not payment["redacted"] and not all(
            [payment["bank"]["bankName"], payment["bank"]["accountNumber"], payment["bank"]["accountName"]]
        ):
            raise ValueError("Enter a bank, account name and account number in Payment.")
        self.library.save_settings(private)
