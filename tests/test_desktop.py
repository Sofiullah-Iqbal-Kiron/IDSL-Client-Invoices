"""Desktop, CLI and storage regressions using fictional local workspaces."""

from __future__ import annotations

import json
import os
import sys
from io import StringIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest

from idsl_invoices.billing import monthly_copy
from idsl_invoices.cli import main
from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.forms import ClientDialog, ItemDialog
from idsl_invoices.library import Library
from idsl_invoices.storage import export_archive


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setenv("IDSL_OUTS_DIR", str(tmp_path / "outs"))
    monkeypatch.setenv("IDSL_ISSUER_PRIVATE_CONFIG", str(tmp_path / "config/issuer.private.json"))
    lib = Library(tmp_path)
    lib.save_client("example", {"name": "Example Studio", "id": "example"}, create=True)
    return lib


def invoice(number: str) -> dict:
    return {
        "invoiceNumber": number,
        "issueDate": "01 Jan 2027",
        "dueDate": "07 Jan 2027",
        "paymentTerms": "Net 6",
        "billingPeriod": "January 2027",
        "items": [
            {
                "title": "Storage",
                "description": "Backups (01 Jan - 31 Jan 2027).",
                "quantity": 2,
                "period": "Jan 2027",
                "unitPrice": 500,
            }
        ],
        "vatPercent": 15,
        "discountAfterVat": True,
        "discount": 150,
    }


def test_paid_history_repeat_and_conflict(library):
    data = invoice("INV-2027-0001")
    data.update(paid=True, paidDate="03 Jan 2027")
    record = library.save_invoice("example", data)
    assert record.spec.totals.balance_due == 0
    assert record.spec.totals.paid_amount == 1000
    assert library.next_number(2027) == "INV-2027-0002"
    assert library.next_number(2028) == "INV-2028-0001"
    copied = monthly_copy(record, "INV-2027-0002")
    assert copied["items"][0]["description"] == "Backups (01 Feb - 28 Feb 2027)."
    assert copied["paid"] is False and not copied["paidDate"]
    assert copied["dueDate"] == "07 Feb 2027"
    copied["items"][0]["unitPrice"] = 200
    feb = library.save_invoice("example", copied)
    assert feb.spec.totals.discount == 60
    assert feb.spec.totals.balance_due == 400
    assert record.raw["items"][0]["unitPrice"] == 500
    with pytest.raises(ValueError, match="already exists"):
        library.save_invoice("example", data)
    original_pdf = feb.pdf_path.read_bytes()
    feb.path.write_text(json.dumps(dict(copied, notes="Modified externally")), encoding="utf-8")
    with pytest.raises(ValueError, match="changed on disk"):
        library.save_invoice("example", copied, feb)
    assert feb.pdf_path.read_bytes() == original_pdf


def test_cli_service_workflow(library, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(invoice("INV-2027-0001"))))
    assert main(["save", "example"]) == 0
    assert Path(json.loads(capsys.readouterr().out)["pdf"]).is_file()
    assert main(["pay", "example", "INV-2027-0001", "--amount", "250"]) == 0
    assert json.loads(capsys.readouterr().out)["balanceDue"] == "750.00"
    assert main(["pay", "example", "INV-2027-0001", "--amount", "1000", "--date", "2027-01-05"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "paid"
    assert main(["repeat", "example", "INV-2027-0001", "INV-2027-0002"]) == 0
    assert json.loads(capsys.readouterr().out)["balanceDue"] == "1000.00"
    assert main(["list", "--client", "example", "--status", "paid", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 1 and rows[0]["paidDate"] == "05 Jan 2027"


def test_browser_editor_and_pdf_navigation(app, library):
    library.save_invoice("example", invoice("INV-2027-0001"))
    library.save_invoice("example", dict(invoice("INV-2027-0002"), paidAmount=200))
    window = MainWindow(library)
    window.show()
    app.processEvents()
    window.navigate(window.browser)
    browser = window.browser
    browser.search.setText("example backups")
    assert browser.proxy.rowCount() == 2
    browser.activate(browser.proxy.index(0, 0))
    app.processEvents()
    reader = app.activeModalWidget()
    assert reader.preview.doc.pageCount() == 1
    reader.next.click()
    assert reader.position == 1
    reader.reject()
    app.processEvents()
    next(tab for tab in browser.tabs.buttons() if tab.text() == "Partial").click()
    assert browser.proxy.rowCount() == 1
    assert browser.numbers[2].text() == "800.00"
    partial = browser.visible_records()[0]
    window.edit(partial, "payment")
    editor = window.editor
    assert editor.pool.waitForDone(10000)
    app.processEvents()
    assert editor.preview.doc.pageCount() == 1
    assert editor.state.currentText() == "Paid"
    editor.save()
    app.processEvents()
    assert window.editor is None
    settled = library.lookup(partial.client_id, partial.spec.invoice_number)
    assert settled.status == "Paid"
    assert settled.spec.totals.balance_due == 0
    saved = settled.path.read_bytes()
    assert library.regenerate(settled).startswith(b"%PDF")
    assert settled.path.read_bytes() == saved
    window.close()


def test_client_and_item_entry(app, library):
    window = MainWindow(library)
    window.show()
    window.edit()
    editor = window.editor
    editor.add_client()
    app.processEvents()
    dialog = app.activeModalWidget()
    assert isinstance(dialog, ClientDialog)
    dialog.name.setText("Fictional Systems")
    dialog.accept()
    assert editor.client.currentData() == "fictionalsystems"
    editor.edit_item()
    app.processEvents()
    item = app.activeModalWidget()
    assert isinstance(item, ItemDialog)
    item.entries["title"].setText("Consulting")
    item.entries["unitPrice"].setText("100.50")
    item.entries["quantity"].setText("1.5")
    item.accept()
    editor.vat.setText("15")
    editor.discount_type.setCurrentText("Match VAT")
    editor.save()
    app.processEvents()
    assert str(library.records[0].spec.totals.grand_total) == "150.75"
    window.close()


def test_workspace_backup_and_pdf_export(library, tmp_path):
    saved = library.save_invoice("example", invoice("INV-2027-0001"))
    library.save_settings({"payment": {"redacted": True}})
    backup = tmp_path / "workspace.zip"
    library.backup(backup)
    with ZipFile(backup) as archive:
        assert "config/issuer.private.json" in archive.namelist()
        assert "outs/example/INV-2027-0001/invoice.json" in archive.namelist()
    export = tmp_path / "filtered.zip"
    export_archive(export, [(saved.pdf_path, saved.pdf_path.name)])
    with ZipFile(export) as archive:
        assert archive.namelist() == [saved.pdf_path.name]


def test_views_search_sort_and_filters(app, library, tmp_path, capsys):
    library.save_invoice("example", invoice("INV-2027-0001"))
    library.save_invoice("example", dict(invoice("INV-2027-0002"), paidAmount="250", poNumber="Project-42"))
    library.save_invoice("example", dict(invoice("INV-2027-0003"), paid=True, paidDate="05 Jan 2027"))
    library.save_client("other", {"name": "Fictional Agency", "addressLines": ["London"]}, create=True)
    settings = QSettings(str(tmp_path / "views.ini"), QSettings.Format.IniFormat)
    window = MainWindow(library, settings)
    window.resize(1210, 760)
    window.show()
    app.processEvents()
    window.navigate(window.browser)
    browser = window.browser
    browser.search.setText('client:"Example Studio" item:storage -ref:42')
    assert [r.status for r in browser.visible_records()] == ["Paid", "Unpaid"]
    browser.search.setText('client:example item:"Storage" -status:paid')
    browser.table.sortByColumn(7, Qt.SortOrder.DescendingOrder)
    assert [r.status for r in browser.visible_records()] == ["Unpaid", "Partial"]
    browser.select_record(1)
    browser.view.group.button(1).click()
    QTest.qWait(60)
    assert browser.grid.isVisible() and not browser.table.isVisible()
    assert browser.grid.currentIndex().row() == 1
    assert browser.grid.visualRect(browser.proxy.index(1, 0)).x() > 0
    QTest.keyClick(browser.grid, Qt.Key.Key_Return)
    app.processEvents()
    reader = app.activeModalWidget()
    assert reader.position == 1
    reader.reject()
    app.processEvents()
    browser.advanced.click()
    dialog = app.activeModalWidget()
    dialog.amount.setCurrentIndex(1)
    dialog.minimum.setText("750")
    dialog.maximum.setText("750")
    dialog.accept()
    app.processEvents()
    assert [r.status for r in browser.visible_records()] == ["Partial"]
    assert (
        main(
            [
                "list",
                "--json",
                "--search",
                browser.search.text(),
                "--amount-field",
                "balance",
                "--min",
                "750",
                "--max",
                "750",
                "--from",
                "2027-01-01",
                "--to",
                "2027-01-01",
            ]
        )
        == 0
    )
    assert [row["invoiceNumber"] for row in json.loads(capsys.readouterr().out)] == [
        r.spec.invoice_number for r in browser.visible_records()
    ]
    browser.reset()
    assert browser.proxy.rowCount() == 3
    window.navigate(window.clients)
    clients = window.clients
    clients.sort.setCurrentText("Highest balance")
    assert clients.results[0].key == "example"
    clients.status.setCurrentText("No invoices")
    clients.search.setText("address:london")
    clients.view.group.button(1).click()
    assert [client.key for client in clients.results] == ["other"]
    clients.reset()
    assert clients.cards.count() == 2
    clients.view.group.button(0).click()
    assert clients.columns == 1
    window.close()
    reopened = MainWindow(library, settings)
    assert reopened.browser.view.grid and not reopened.clients.view.grid
    reopened.close()


def test_automation_dry_run_and_readback(library, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps({"name": "Other Studio"})))
    assert main(["client", "other"]) == 0
    data = invoice("INV-2027-0123")
    for flags in (["--dry-run"], []):
        monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(data)))
        assert main(["save", "other", *flags]) == 0
        assert (library.outs / "other" / data["invoiceNumber"]).exists() == (not flags)
    capsys.readouterr()
    assert main(["show", "other", data["invoiceNumber"]]) == 0
    assert json.loads(capsys.readouterr().out) == data
    assert main(["list", "--from", "2027-03-01", "--to", "2027-02-01"]) == 1
    assert main(["pay", "other", data["invoiceNumber"], "--amount", "1001"]) == 1


def test_failed_save_rolls_back(library, monkeypatch):
    record = library.save_invoice("example", invoice("INV-2027-0001"))
    before = record.pdf_path.read_bytes()
    replace = os.replace

    def fail_json(source, target):
        if target == record.path:
            raise OSError("read-only")
        replace(source, target)

    monkeypatch.setattr(os, "replace", fail_json)
    with pytest.raises(OSError, match="read-only"):
        library.save_invoice("example", dict(record.raw, notes="Changed"), record)
    assert record.pdf_path.read_bytes() == before
    assert json.loads(record.path.read_text()) == record.raw
