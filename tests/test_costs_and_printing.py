"""Privacy boundaries and single-job printing on an isolated workspace."""

from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QPageRanges
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from idsl_invoices.billing import monthly_copy
from idsl_invoices.cli import main
from idsl_invoices.costs import COST_FILE, CostItem, Costs
from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.costs import CostDialog, CostReport
from idsl_invoices.desktop.menus import ActionMenu
from idsl_invoices.desktop.printing import PrintJob, PrintSelection, invoice_bytes
from idsl_invoices.library import Library
from idsl_invoices.profit_query import GROUPS, SORTS, ProfitQuery, summarize
from idsl_invoices.query import InvoiceQuery, Ranges


def bill(n=1, **data):
    return dict(
        {
            "invoiceNumber": f"INV-2027-{n:04d}",
            "issueDate": "01 Jan 2027",
            "dueDate": "07 Jan 2027",
            "billingPeriod": "January 2027",
            "items": [{"title": "Hosting", "unitPrice": 2882}],
        },
        **data,
    )


EXPENSES = Costs((CostItem("Private server rental", Decimal(1500)), CostItem("Private storage", Decimal(30))))


def test_costs_never_enter_client_files_or_exports(app, workspace, tmp_path, monkeypatch, capsys):
    record = workspace.save_invoice("example", bill(paid=True))
    source, pdf = record.path.read_bytes(), record.pdf_path.read_bytes()
    workspace.save_costs(record, EXPENSES)
    assert record.profit.amounts() == (1530, 1352, 1352)
    assert record.path.read_bytes() == source and invoice_bytes(record, workspace) == pdf
    assert {f.name for f in record.path.parent.iterdir()} == {"invoice.json", record.pdf_path.name}
    assert (workspace.outs / COST_FILE).is_file()
    job = PrintJob([("before", pdf), ("after", workspace.regenerate(record))])
    before, after = job.pages
    size = QSize(800, 1131)
    assert before[0].render(0, size) == after[0].render(0, size)
    assert main(["show", "example", record.spec.invoice_number]) == 0
    assert json.loads(capsys.readouterr().out) == record.raw
    assert main(["list", "--json"]) == 0
    listing = capsys.readouterr().out
    assert "profit" not in listing.lower() and "1530" not in listing
    window = MainWindow(workspace)
    csv_path, zip_path = tmp_path / "filtered.csv", tmp_path / "filtered.zip"
    outputs = iter([csv_path, zip_path])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(next(outputs)), ""))
    window.browser.export_csv()
    window.browser.export_pdfs()
    assert all(text not in csv_path.read_text() for text in ("1530", "1352", "Private", "profit"))
    with ZipFile(zip_path) as archive:
        assert archive.namelist() == [record.pdf_path.name]
        assert archive.read(record.pdf_path.name) == record.pdf_path.read_bytes()
    workspace.backup(tmp_path / "private.zip")
    with ZipFile(tmp_path / "private.zip") as backup:
        assert "outs/" + COST_FILE in backup.namelist()
    window.close()


def test_private_costs_survive_moves_not_copies(workspace):
    original = workspace.save_invoice("example", bill(paidAmount=500), costs=EXPENSES)
    assert original.profit.amounts() == (1530, 1352, -1030)
    repeated = workspace.save_invoice("example", monthly_copy(original, "INV-2027-0002"))
    assert repeated.profit is None
    workspace.save_costs(repeated, Costs((CostItem("No expense", Decimal(0)),)))
    assert repeated.profit.amounts() == (0, 2882, 0)
    workspace.save_costs(repeated, Costs())
    workspace.save_client("new", {"name": "Second Client"}, create=True)
    changed = workspace.save_invoice("new", bill(3, paid=True), original)
    assert changed.costs == EXPENSES and changed.profit.collected_profit == 1352
    assert workspace.lookup("example", "INV-2027-0002").profit is None
    assert workspace.save_invoice("example", bill()).profit is None
    with pytest.raises(ValueError):
        Costs.from_dict({"items": [{"description": "Negative", "amount": "-1"}]})


def test_private_cost_conflict_and_rollback(workspace, monkeypatch):
    record = workspace.save_invoice("example", bill())
    stale = Library(workspace.root).records[0]
    workspace.save_costs(record, EXPENSES)
    with pytest.raises(ValueError, match="Costs changed"):
        workspace.save_costs(stale, Costs((CostItem("Other", Decimal(1)),)))
    paths = (workspace.outs / COST_FILE, record.path, record.pdf_path)
    files = [p.read_bytes() for p in paths]
    replace = os.replace

    def fail_ledger(source, target):
        if target == paths[0]:
            raise OSError("Read only")
        replace(source, target)

    monkeypatch.setattr(os, "replace", fail_ledger)
    with pytest.raises(OSError):
        workspace.save_invoice("example", bill(2), record, costs=Costs())
    assert files == [p.read_bytes() for p in paths]


def test_private_dialog_and_coverage(app, workspace):
    workspace.save_invoice("example", bill())
    workspace.save_invoice("example", bill(2, paid=True))
    window = MainWindow(workspace)
    window.show()
    window.cost_report.click()
    app.processEvents()
    report = window.pages.currentWidget()
    assert report is window.costs and app.activeModalWidget() is None
    assert isinstance(report, CostReport)
    report.edit(0)
    app.processEvents()
    dialog = app.activeModalWidget()
    assert isinstance(dialog, CostDialog)
    dialog.rows[0][1].setText("Server")
    dialog.rows[0][2].setText("1500")
    dialog.add_cost()
    dialog.rows[1][1].setText("Backup")
    dialog.rows[1][2].setText("30")
    assert [v.text() for v in dialog.cards.values] == ["1,530.00", "1,352.00", "1,352.00"]
    dialog.accept()
    app.processEvents()
    assert "1 of 2" in report.coverage.text()
    report.missing.click()
    assert report.table.rowCount() == 1
    window.navigate(window.browser)
    app.processEvents()
    window.edit(workspace.records[0])
    editor = window.editor
    before = editor.original.pdf_path.read_bytes()
    editor.cost_button.click()
    app.processEvents()
    draft = app.activeModalWidget()
    draft.rows[0][2].setText("1000")
    draft.accept()
    editor.save()
    app.processEvents()
    assert workspace.records[0].pdf_path.read_bytes() == before
    assert workspace.records[0].profit.cost == 1030
    window.close()


def test_print_pages_and_ranges(app, tmp_path):
    examples = Path(__file__).parents[1] / "examples"
    docs = [
        (name, (examples / name / (name + ".pdf")).read_bytes())
        for name in ("INV-2026-DEMO", "INV-2026-DEMO-PAID")
    ]
    with pytest.raises(ValueError, match="broken.pdf"):
        PrintJob([*docs, ("broken.pdf", b"bad")])
    job = PrintJob(docs)
    assert [page for _, page in job.pages] == [0, 1, 0]
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setResolution(96)
    path = tmp_path / "combined.pdf"
    printer.setOutputFileName(str(path))
    job.send(printer)
    result = QPdfDocument()
    result.load(str(path))
    assert result.pageCount() == 3
    assert result.render(0, QSize(150, 210)) != result.render(1, QSize(150, 210))
    ranges = QPageRanges()
    ranges.addPage(1)
    ranges.addPage(3)
    printer.setPageRanges(ranges)
    printer.setPrintRange(QPrinter.PrintRange.PageRange)
    assert job.page_order(printer) == [0, 2]
    printer.setPageOrder(QPrinter.PageOrder.LastPageFirst)
    assert job.page_order(printer) == [2, 0]


def test_keyboard_actions_and_print_selection(app, workspace, monkeypatch):
    for i in range(1, 4):
        workspace.save_invoice("example", bill(i))
    window = MainWindow(workspace)
    window.show()
    window.activateWindow()
    window.navigate(window.browser)
    browser = window.browser
    jobs = []
    monkeypatch.setattr(PrintJob, "request", lambda self, parent: jobs.append(self))
    QTest.qWait(80)
    view = browser.table
    for i in (0, 2):
        QTest.mouseClick(
            view.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ControlModifier,
            pos=view.visualRect(browser.proxy.index(i, 0)).center(),
        )
    assert browser.selected_rows() == {0, 2}
    browser.view.group.button(1).click()
    QTest.qWait(70)
    assert browser.selected_rows() == {0, 2}
    QTest.keyClick(browser.grid, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    app.processEvents()
    menu = app.activePopupWidget()
    assert isinstance(menu, ActionMenu)
    assert any(a.text() == "Print selected (2)" for a in menu.actions())
    QTest.keyClick(menu, Qt.Key.Key_Escape)
    browser.print_button.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    assert isinstance(dialog, PrintSelection)
    assert len(dialog.selected()) == 2
    dialog.select(False)
    assert not dialog.proceed.isEnabled()
    dialog.select(True)
    dialog.proceed.click()
    app.processEvents()
    assert len(jobs) == 1 and len(jobs[0].pages) == 3
    browser.search.setText("INV-2027-0002")
    browser.print_button.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    assert len(dialog.choices) == 1
    dialog.reject()
    assert len(jobs) == 1
    window.close()


def test_private_report_query_and_totals(workspace):
    workspace.save_invoice("example", bill(1, paidAmount=500), costs=EXPENSES)
    workspace.save_invoice("example", bill(2, paid=True), costs=Costs((CostItem("Free", Decimal(0)),)))
    workspace.save_invoice("example", bill(3))
    workspace.save_client("second", {"name": "Second"}, create=True)
    workspace.save_invoice(
        "second", bill(4, issueDate="02 Jan 2027"), costs=Costs((CostItem("Tax", Decimal(3100)),))
    )
    loss, pending, zero, partial = workspace.records

    query = ProfitQuery(
        search='expense:"server rental" -expense:tax cost:1530 billed:1352 collected:-1030',
        status="partial",
        client="example",
    )
    assert query.groups(workspace.records) == {"": [partial]}
    assert not InvoiceQuery(search="expense:storage").accepts(partial)
    assert not InvoiceQuery(search="rental").accepts(partial)
    assert ProfitQuery(search="coverage:pending").groups(workspace.records) == {"": [pending]}
    assert ProfitQuery(result="zero").groups(workspace.records) == {"": [zero]}
    assert ProfitQuery(result="billed_loss").groups(workspace.records) == {"": [loss]}
    assert ProfitQuery(result="collected_loss", group="client").groups(workspace.records) == {
        "Second": [loss],
        "Demo Client": [partial],
    }
    ranges = Ranges(
        end=date(2027, 1, 1), amount_field="collected_profit", minimum=Decimal(-1030), maximum=Decimal(0)
    )
    assert ProfitQuery(ranges=ranges).groups(workspace.records) == {"": [partial]}
    assert ProfitQuery(sort="cost", descending=False).groups(workspace.records)[""] == [
        zero,
        partial,
        loss,
        pending,
    ]
    assert ProfitQuery(sort="cost").groups(workspace.records)[""] == [loss, partial, zero, pending]
    assert ProfitQuery(group="month").groups(workspace.records) == {"January 2027": workspace.records}
    for key in SORTS:
        assert len(ProfitQuery(sort=key).groups(workspace.records)[""]) == 4
    for key in GROUPS:
        assert sum(map(len, ProfitQuery(group=key).groups(workspace.records).values())) == 4
    assert summarize([pending]) == (0, None)
    count, totals = summarize(workspace.records)
    assert count == 3 and totals.amounts() == (4630, 4016, -1248)
    workspace.save_client("second", {"name": "Demo Client"}, create=False)
    workspace.reload()
    groups = ProfitQuery(group="client").groups(workspace.records)
    assert {name: len(rows) for name, rows in groups.items()} == {
        "Demo Client (second)": 1,
        "Demo Client (example)": 3,
    }


def test_grouped_cost_report_interactions(app, workspace):
    workspace.save_invoice("example", bill(1, paidAmount=500), costs=EXPENSES)
    workspace.save_invoice("example", bill(2, paid=True), costs=EXPENSES)
    workspace.save_invoice("example", bill(3))
    window = MainWindow(workspace)
    window.show()
    window.navigate(window.browser)
    window.browser.search.setText("status:paid")
    window.cost_report.click()
    app.processEvents()
    report = window.pages.currentWidget()
    assert report is window.costs and app.activeModalWidget() is None
    assert report.scope.isVisible() and len(report.filtered) == 1
    report.scope.setCurrentIndex(1)
    report.group.setCurrentText("Payment status")
    report.sort.setCurrentText("Collected profit")
    assert report.table.rowCount() == 6
    assert report.rows[0] == "Paid" and report.table.item(0, 6).text() == "1,352.00"
    report.table.cellWidget(0, 0).click()
    assert report.table.rowCount() == 5
    assert report.cards.values[2].text() == "322.00"
    report.outcome.setCurrentText("Collected loss")
    assert report.filtered == [workspace.records[-1]]
    report.outcome.setCurrentIndex(0)
    report.advanced.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    dialog.amount.setCurrentText("Collected profit")
    dialog.maximum.setText("-1")
    assert not dialog.maximum.property("invalid")
    dialog.amount.setCurrentText("IDSL cost")
    assert dialog.maximum.property("invalid")
    dialog.amount.setCurrentText("Collected profit")
    dialog.accept()
    app.processEvents()
    assert report.rows[0] == "Partial" and report.rows[1] is workspace.records[-1]
    report.table.cellWidget(1, 7).click()
    app.processEvents()
    editor = app.activeModalWidget()
    editor.rows[0][2].setText("400")
    editor.accept()
    app.processEvents()
    assert workspace.records[-1].profit.cost == 430
    assert report.empty.isVisible() and not report.filtered
    report.reset()
    assert len(report.filtered) == 1 and report.filtered[0].status == "Paid"
    report.scope.setCurrentIndex(1)
    report.search.setText("expense:rental")
    app.processEvents()
    header = report.table.horizontalHeader()
    position = QPoint(header.sectionViewportPosition(4) + 15, header.height() // 2)
    QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=position)
    assert [r.profit.cost for r in report.filtered] == [1530, 430]
    report.direction.click()
    assert [r.profit.cost for r in report.filtered] == [430, 1530]
    window.navigate(window.browser)
    assert window.browser.search.text() == "status:paid"
    window.close()
