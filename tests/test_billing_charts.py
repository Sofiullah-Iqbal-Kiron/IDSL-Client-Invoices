"""Client-facing charts use current invoice balances independently of IDSL expenses."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest

from idsl_invoices.analytics import billing_buckets, billing_totals
from idsl_invoices.billing import Record
from idsl_invoices.costs import CostItem, Costs
from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.browser import Reader
from idsl_invoices.query import InvoiceQuery
from idsl_invoices.schema import InvoiceSpec


def bill(number, issue, due, amount, **payment):
    return {
        "invoiceNumber": f"INV-{issue[:4]}-{number:04d}",
        "issueDate": issue,
        "dueDate": due,
        "items": [{"title": "Hosting", "unitPrice": amount}],
        **payment,
    }


def record(client, raw):
    path = Path(client, raw["invoiceNumber"], "invoice.json")
    return Record(path, raw, InvoiceSpec.from_dict(raw, {"name": "Studio"}))


def test_outstanding_and_overdue_use_current_remainders():
    today = date(2027, 4, 3)
    invoices = [
        record("west", bill(1, "2026-12-01", "2026-12-07", 100, paid=True)),
        record("east", bill(2, "2027-03-31", "2027-04-02", "100.75", paidAmount="30.25")),
        record("west", bill(3, "2027-04-01", "2027-04-03", "40.50")),
        record("east", bill(4, "2027-04-01", "2027-04-07", 50, paidAmount=10)),
    ]
    totals = billing_totals(invoices, today=today)
    assert totals.amounts() == (Decimal("291.25"), Decimal("140.25"), 151, Decimal("70.50"))
    assert totals.late_count == 1
    assert totals.rates() == (Decimal(14025) / Decimal("291.25"), Decimal(7050) / 151)
    assert billing_totals([], today=today).rates() == (None, None)
    assert billing_totals(invoices, today=date(2027, 4, 4)).overdue == 111
    assert InvoiceQuery(month="2027").accepts(invoices[1])
    assert not InvoiceQuery(month="2027-04").accepts(invoices[1])
    assert not InvoiceQuery(month="2027").accepts(invoices[0])
    groups = billing_buckets(invoices, "client", "overdue", profiles={"empty": "Unbilled"}, today=today)
    assert [point.label for point in groups] == ["Studio (east)", "Studio (west)", "Unbilled"]
    assert groups[0].series("Amounts") == (
        Decimal("150.75"),
        Decimal("40.25"),
        Decimal("110.5"),
        Decimal("70.5"),
    )
    assert groups[-1].series("Amounts") == (0, 0, 0, 0)
    assert groups[-1].series("Rates") == (None, None)
    for period in ("month", "quarter", "year", "client"):
        points = billing_buckets(invoices[::-1], period, today=today)
        assert tuple(sum(p.totals.amounts()[i] for p in points) for i in range(4)) == totals.amounts()
    quarters = billing_buckets(invoices, "quarter", today=today)
    assert [p.label for p in quarters] == ["Q4 2026", "Q1 2027", "Q2 2027"]
    assert quarters[-1].changes(quarters[-2]) == (Decimal("-10.25"), Decimal("-20.25"), 10, Decimal("-70.5"))


def seed(workspace):
    workspace.save_client("second", {"name": "Atlas", "email": "team@example.org"}, create=True)
    workspace.save_client("empty", {"name": "Unbilled"}, create=True)
    workspace.save_invoice("example", bill(1, "2020-12-01", "2020-12-07", 100, paid=True))
    private = Costs((CostItem("Internal-only rental", Decimal(379)),))
    workspace.save_invoice("example", bill(2, "2021-04-01", "2021-04-07", 300, paidAmount=50), costs=private)
    workspace.save_invoice("second", bill(3, "2021-04-02", "2099-04-07", 200))


def test_invoice_charts_filters_navigation_and_privacy(app, workspace):
    seed(workspace)
    window = MainWindow(workspace)
    window.show()
    window.navigate(window.browser)
    browser = window.browser
    browser.select_record(1)
    browser.view.group.button(2).click()
    app.processEvents()
    chart = browser.charts
    assert chart.plot.isVisible() and not browser.table.isVisible()
    assert [label.text() for label in browser.numbers] == ["600.00", "150.00", "450.00", "250.00"]
    assert chart.grouping == "month"
    assert [p.label for p in chart.plot.points] == ["December 2020", "April 2021"]
    assert not browser.selected_rows()
    chart.kind.group.button(1).click()
    assert chart.plot.lines
    chart.period.group.button(3).click()
    assert chart.compare_title.text() == "Change vs 2020"
    browser.month.setCurrentText("Year 2021")
    chart.period.group.button(0).click()
    chart.rank.setCurrentText("Highest overdue")
    assert not chart.plot.lines and chart.plot.points[0].key == "example"
    assert not chart.plot.grab().isNull()
    for p in chart.plot.points:
        text = chart.plot.point_text(p)
        assert all(term not in text for term in ("379", "profit", "Internal-only rental", "IDSL cost"))
    chart.units.group.button(1).click()
    assert chart.plot.mode == "Rates" and chart.plot.series == [0, 1]
    chart.units.group.button(0).click()
    chart.legend[3].click()
    assert chart.plot.series == [0, 1, 2]
    next(tab for tab in browser.tabs.buttons() if tab.text() == "Overdue").click()
    assert [label.text() for label in browser.numbers] == ["300.00", "50.00", "250.00", "250.00"]
    assert len(chart.plot.points) == 1
    browser.search.setText("no-results")
    assert not chart.plot.points and browser.empty.isVisible()
    browser.reset()
    chart.period.group.button(2).click()
    browser.view.group.button(1).click()
    app.processEvents()
    assert browser.grid.isVisible() and not browser.chart_area.isVisible()
    window.close()


def test_clients_follow_matching_profiles_and_remember_chart_view(app, workspace, tmp_path):
    seed(workspace)
    settings = QSettings(str(tmp_path / "views.ini"), QSettings.Format.IniFormat)
    window = MainWindow(workspace, settings)
    window.show()
    window.navigate(window.clients)
    clients = window.clients
    clients.view.group.button(2).click()
    app.processEvents()
    chart = clients.charts
    assert chart.grouping == "client" and len(chart.plot.points) == 3
    clients.status.setCurrentText("No invoices")
    assert chart.plot.points[0].key == "empty" and not chart.open_invoices.isEnabled()
    chart.period.group.button(1).click()
    assert chart.empty.isVisible()
    clients.reset()
    clients.search.setText("contact:team")
    assert len(chart.plot.points) == 1
    assert chart.plot.points[0].totals.amounts() == (200, 0, 200, 0)
    clients.chart_history("example")
    clients.year.setCurrentText("2021")
    assert len(chart.plot.points) == 1 and chart.plot.points[0].label == "April 2021"
    assert [label.text() for label in clients.summary.numbers] == ["300.00", "50.00", "250.00", "250.00"]
    QTest.keyClick(chart.plot, Qt.Key.Key_Return)
    app.processEvents()
    reader = app.activeModalWidget()
    assert (
        isinstance(reader, Reader) and len(reader.records) == 1 and reader.records[0].client_id == "example"
    )
    reader.reject()
    app.processEvents()
    assert window.pages.currentWidget() == clients and chart.isVisible()
    clients.status.setCurrentText("Settled")
    assert not chart.plot.points
    clients.year.setCurrentText("2020")
    assert chart.plot.points[0].series("Amounts") == (100, 100, 0, 0)
    window.close()
    reopened = MainWindow(workspace, settings)
    assert reopened.clients.view.charts and not reopened.browser.view.charts
    assert len(reopened.clients.charts.plot.points) == 3
    reopened.close()
