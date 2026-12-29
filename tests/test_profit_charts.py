"""Private analytics from fictional invoices, including negative results and missing expenses."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from idsl_invoices.billing import Record, display_date
from idsl_invoices.costs import CostItem, Costs
from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.chart_plot import axis_ticks
from idsl_invoices.profit_query import ProfitQuery, profit_buckets
from idsl_invoices.schema import InvoiceSpec


def sample(day, cost, *, billed=100, received=0, client="demo"):
    raw = {
        "invoiceNumber": f"INV-{day.year}-{day.month:02d}{day.day:02d}",
        "issueDate": display_date(day),
        "dueDate": display_date(day),
        "items": [{"title": "Hosting", "unitPrice": billed}],
        "paidAmount": received,
    }
    path = Path(client, raw["invoiceNumber"], "invoice.json")
    spec = InvoiceSpec.from_dict(raw, {"name": "Studio"})
    costs = Costs() if cost is None else Costs((CostItem("Server", Decimal(cost)),))
    return Record(path, raw, spec, costs)


def test_calendar_boundaries_and_tracked_amounts():
    records = [
        sample(date(2027, 4, 1), 150),
        sample(date(2027, 3, 31), 0, billed=900, received=100),
        sample(date(2027, 1, 1), 60, received=50),
        sample(date(2027, 1, 2), None, billed=5000, received=4000),
        sample(date(2026, 12, 31), None),
    ]
    months = profit_buckets(records, "month")
    assert [p.label for p in months] == ["December 2026", "January 2027", "March 2027", "April 2027"]
    assert months[1].key + 2 == months[2].key
    assert months[0].totals is None and months[0].series("Coverage") == (0, 1)
    assert months[2].series("Amounts") == (0, 900, 100)
    quarters = profit_buckets(records, "quarter")
    assert [p.label for p in quarters] == ["Q4 2026", "Q1 2027", "Q2 2027"]
    first = quarters[1]
    assert first.series("Coverage") == (2, 1)
    assert first.series("Amounts") == (60, 940, 90)
    assert first.margins == (94, 60)
    assert quarters[2].margins == (-50, None)
    assert quarters[2].changes(first) is None
    assert months[2].changes(months[1]) is None
    assert months[3].changes(months[2]) == (150, -950, -250)
    assert months[1].margins == (40, -20)
    assert list(ProfitQuery(year=2027, group="quarter").groups(records)) == ["Q2 2027", "Q1 2027"]
    years = profit_buckets(records, "year")
    assert [p.label for p in years] == ["2026", "2027"]
    assert years[1].totals.amounts() == (210, 890, -60)


def test_clients_with_same_name_remain_distinct_and_sorted():
    records = [
        sample(date(2026, 1, 1), 80, client="west"),
        sample(date(2026, 1, 2), 130, client="east"),
        sample(date(2026, 1, 3), None, client="north"),
    ]
    clients = profit_buckets(records, "client", "billed_profit")
    assert [p.label for p in clients] == ["Studio (west)", "Studio (east)", "Studio (north)"]
    assert profit_buckets(records, "client", "cost")[0].key == "east"
    assert profit_buckets(records, "client", "pending")[0].key == "north"


def test_scales_include_zero_and_use_integer_counts():
    for values in (["-3.50", "0.02"], ["-1"], ["0"], ["0.01"], ["132512.68"]):
        series = list(map(Decimal, values))
        ticks = axis_ticks(series, 5)
        assert ticks[0] <= min(series) and ticks[-1] >= max(series)
        assert 0 in ticks and ticks[0] != ticks[-1]
    assert axis_ticks([Decimal(2)], 5, counts=True) == [0, 1, 2]


def test_chart_filters_drill_down_and_edit(app, workspace):
    for day, cost in ((date(2026, 12, 31), 20), (date(2027, 1, 1), 30), (date(2027, 4, 1), 40)):
        record = sample(day, cost)
        workspace.save_invoice("example", record.raw, costs=record.costs)
    window = MainWindow(workspace)
    window.show()
    window.cost_report.click()
    app.processEvents()
    report = window.pages.currentWidget()
    assert report is window.costs and app.activeModalWidget() is None
    report.view.group.button(1).click()
    charts = report.charts
    plot = charts.plot
    assert plot.mode == "Amounts" and len(plot.points) == 3
    report.year.setCurrentText("2027")
    charts.period.group.button(2).click()
    charts.kind.group.button(1).click()
    app.processEvents()
    assert plot.lines and len(plot.points) == 2
    assert charts.compare_title.text() == "Change vs Q1 2027"
    assert [widget.text() for widget in charts.changes] == ["+10.00", "-10.00", "-10.00"]
    assert report.cards.values[0].text() == "70.00"
    charts.legend[1].click()
    charts.legend[2].click()
    charts.legend[0].click()
    assert plot.series == [0]
    charts.units.group.button(1).click()
    assert plot.mode == "Margins" and plot.series == [0, 1]
    assert charts.figures[4].text() == "N/A"
    QTest.mouseClick(plot, Qt.MouseButton.LeftButton, pos=QPoint(plot.left + 10, 20))
    assert charts.heading.text() == "Q1 2027"
    QTest.keyClick(plot, Qt.Key.Key_Right)
    QTest.keyClick(plot, Qt.Key.Key_Return)
    app.processEvents()
    assert report.drill_name.text() == "Q2 2027" and report.table.rowCount() == 1
    assert report.cards.values[0].text() == "40.00"
    report.edit(0)
    app.processEvents()
    editor = app.activeModalWidget()
    editor.rows[0][2].setText("150")
    editor.accept()
    app.processEvents()
    report.view.group.button(1).click()
    assert charts.figures[1].text() == "-50.00" and charts.figures[3].text() == "-50.00%"
    assert report.cards.values[0].text() == "180.00"
    charts.period.group.button(0).click()
    assert not plot.lines and len(plot.points) == 1
    report.search.setText("expense:absent")
    assert not plot.points and report.empty.isVisible()
    report.reset()
    assert len(plot.points) == 3 and plot.mode == "Amounts"
    assert report.year.currentIndex() == 0
    window.navigate(window.browser)
    window.close()


def test_pending_costs_and_navigation(app, workspace):
    workspace.records = [
        sample(date(year, month, 1), None) for year in range(2024, 2027) for month in range(1, 13)
    ]
    window = MainWindow(workspace)
    window.show()
    window.cost_report.click()
    app.processEvents()
    report = window.pages.currentWidget()
    assert report is window.costs and app.activeModalWidget() is None
    report.view.group.button(1).click()
    app.processEvents()
    charts = report.charts
    plot = charts.plot
    assert plot.mode == "Coverage" and plot.current == 35 and plot.start > 0
    assert plot.points[plot.current].series(plot.mode) == (0, 1)
    assert report.cards.values[0].text() == "Pending"
    charts.earlier.click()
    assert plot.current < 35
    QTest.keyClick(plot, Qt.Key.Key_Home)
    assert plot.start == 0
    charts.period.group.button(3).click()
    assert len(plot.points) == 3 and plot.points[0].series("Coverage") == (0, 12)
    assert not plot.grab().isNull()
    window.navigate(window.browser)
    window.close()
