"""Home page, private report navigation and branded launcher checks."""

from decimal import Decimal

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest

from idsl_invoices.costs import CostItem, Costs
from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.browser import Reader
from idsl_invoices.desktop.launcher import APPLICATION_ID, SYMBOL, install_launcher


@pytest.fixture
def home(app, workspace, tmp_path):
    workspace.save_client("second", {"name": "Second Company"}, create=True)
    for i, (key, month, price, paid, cost) in enumerate(
        [
            ("example", "Jan", 300, 300, 90),
            ("example", "Feb", 200, 50, 80),
            ("second", "Apr", 400, 0, None),
        ],
        1,
    ):
        data = {
            "invoiceNumber": f"INV-2020-{i:04d}",
            "issueDate": f"01 {month} 2020",
            "dueDate": f"07 {month} 2020" if paid else "07 Apr 2099",
            "items": [{"title": "Hosting", "unitPrice": price}],
            "paidAmount": paid,
            "paid": paid == price,
        }
        costs = Costs((CostItem("Private rental", Decimal(cost)),)) if cost else None
        workspace.save_invoice(key, data, costs=costs)
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    window = MainWindow(workspace, settings)
    window.show()
    app.processEvents()
    yield window
    window.close()
    window.deleteLater()
    QTest.qWait(10)


def test_dashboard_filters_share_the_same_invoices(home, app):
    page = home.dashboard
    assert home.pages.currentWidget() is page and page.isVisible()
    assert "3 invoices" in page.count.text() and "2 clients" in page.count.text()
    assert [v.text() for v in page.summary.numbers] == ["900.00", "350.00", "550.00", "150.00"]
    assert [v.text() for v in page.profits.values] == ["170.00", "330.00", "180.00"]
    assert "2 / 3" in page.coverage.text()
    assert page.mix.ring.counts == {"Paid": 1, "Partial": 1, "Unpaid": 1}
    assert len(page.queue.matches) == 2
    page.dates.setCurrentText("Q1 2020")
    assert len(page.filtered) == len(page.billing.plot.points) == 2
    page.status.setCurrentText("Outstanding")
    assert [v.text() for v in page.summary.numbers] == ["200.00", "50.00", "150.00", "150.00"]
    assert [v.text() for v in page.profits.values] == ["80.00", "120.00", "-30.00"]
    assert page.queue.matches == page.filtered
    page.clear.click()
    page.status.setCurrentText("Overdue")
    assert len(page.filtered) == 1 and page.filtered[0].status == "Partial"
    page.search.setText("item:hosting -status:partial")
    assert page.empty.isVisible() and not page.content.isVisible()
    page.empty_action.click()
    page.advanced.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    dialog.minimum.setText("350")
    dialog.accept()
    assert len(page.filtered) == 1 and page.filtered[0].client_id == "second"
    assert page.profits.values[0].text() == "Pending"
    page.clear.click()
    assert len(page.filtered) == 3 and not page.ranges.active_count()


def test_dashboard_chart_reader_and_privacy(home, app):
    page = home.dashboard
    center, radius, _ = page.mix.ring.geometry_values()
    point = QPoint(round(center.x() + radius), round(center.y()))
    QTest.mouseClick(page.mix.ring, Qt.MouseButton.LeftButton, pos=point)
    assert page.status.currentText() == "Paid" and len(page.filtered) == 1
    page.mix.choices["Paid"][0].click()
    assert len(page.filtered) == 3
    page.leaders.ranking_metric.setCurrentText("Outstanding")
    page.leaders.rows[0][1].click()
    assert page.client.currentData() == "second"
    page.queue.rows[0][1].click()
    app.processEvents()
    reader = app.activeModalWidget()
    assert isinstance(reader, Reader) and reader.records == page.filtered
    reader.reject()
    page.clear.click()
    page.billing.period.group.button(2).click()
    page.mode.group.button(1).click()
    assert page.profit.grouping == "quarter" and len(page.profit.plot.points) == 2
    page.profit.plot.select(0)
    page.profit.inspect_button.click()
    app.processEvents()
    reader = app.activeModalWidget()
    assert len(reader.records) == 2 and home.pages.currentWidget() is page
    reader.reject()
    page.leaders.ranking_metric.setCurrentText("Billed profit")
    assert len(page.leaders.points) == 1
    page.privacy.click()
    assert page.billing.isVisible() and not page.profit.isVisible()
    assert page.mode.group.button(1).isHidden() and page.internal.isHidden()
    assert page.leaders.ranking_metric.findText("Billed profit") == -1
    reopened = MainWindow(home.library, home.preferences)
    assert not reopened.dashboard.private and reopened.dashboard.internal.isHidden()
    reopened.close()
    reopened.deleteLater()


def test_costs_are_embedded_and_refresh_the_dashboard(home, app):
    page = home.dashboard
    page.status.setCurrentText("Unpaid")
    page.coverage.click()
    report = home.costs
    assert report.window() is home and home.pages.currentWidget() is report
    assert home.cost_report.isChecked() and app.activeModalWidget() is None
    assert report.filtered == page.filtered and "Dashboard" in report.scope.currentText()
    report.edit(0)
    app.processEvents()
    dialog = app.activeModalWidget()
    dialog.rows[0][1].setText("Setup")
    dialog.rows[0][2].setText("25")
    dialog.accept()
    report.search.setText("expense:setup")
    report.view.group.button(1).click()
    home.nav.button(0).click()
    assert [v.text() for v in page.profits.values] == ["25.00", "375.00", "-25.00"]
    home.cost_report.click()
    assert report.charts.isVisible() and report.search.text() == "expense:setup"
    assert len(report.charts.plot.points) == 1
    home.refresh()
    assert report.filtered[0] is page.filtered[0]
    home.navigate(home.browser)
    home.browser.search.setText("status:paid")
    home.cost_report.click()
    assert report.scope.currentText().startswith("Invoice results")
    assert not report.filtered
    report.reset()
    assert len(report.filtered) == 1 and report.filtered[0].status == "Paid"


def test_empty_dashboard_and_brand_icon(app, workspace, tmp_path, monkeypatch):
    window = MainWindow(workspace)
    window.show()
    app.processEvents()
    assert window.dashboard.empty.isVisible()
    assert not window.dashboard.content.isVisible()
    assert app.desktopFileName() == APPLICATION_ID
    assert {16, 32, 128, 256, 512} <= {size.width() for size in window.windowIcon().availableSizes()}
    executable = tmp_path / "IDSL Invoices"
    executable.touch()
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(executable))
    path = install_launcher(tmp_path / "applications")
    assert path.name == APPLICATION_ID + ".desktop"
    launch = path.read_text()
    expected_path = str(executable).replace("\\", "\\\\\\\\")
    assert f'Exec="{expected_path}"' in launch
    assert "Icon=" + str(SYMBOL).replace("\\", "\\\\") in launch
    assert SYMBOL.is_file() and SYMBOL.name == "idsl-symbol-color.svg"
    window.close()
    window.deleteLater()
