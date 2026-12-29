"""Theme selection, device preferences, and unmodified IDSL invoice artwork."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QDate, QPoint, QSettings, Qt
from PySide6.QtGui import QFontInfo, QPalette
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.brand import BODY_FONT, NUMBER_FONT, BrandLogo
from idsl_invoices.desktop.checkbox import CheckBox
from idsl_invoices.desktop.date_picker import DateField
from idsl_invoices.desktop.inputs import ChoiceField, NumberField, TextArea, TextField
from idsl_invoices.desktop.preview import Preview
from idsl_invoices.desktop.theme import THEMES, Appearance, colors, themes
from idsl_invoices.desktop.ui import apply_theme
from idsl_invoices.library import Library


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("IDSL_OUTS_DIR", str(tmp_path / "outs"))
    monkeypatch.setenv("IDSL_ISSUER_PRIVATE_CONFIG", str(tmp_path / "config/issuer.private.json"))
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    apply_theme(app, settings)
    library = Library(tmp_path)
    window = MainWindow(library, settings)
    window.show()
    window.navigate(window.browser)
    app.processEvents()
    yield app, window, settings
    window.close()
    window.deleteLater()
    QTest.qWait(10)
    app.processEvents()
    themes().apply(Appearance())


def test_system_resolves_only_when_requested():
    assert Appearance("Ocean", "System").resolve(Qt.ColorScheme.Dark).dark
    assert not Appearance("Ocean", "System").resolve(Qt.ColorScheme.Light).dark
    assert Appearance("Ember", "Dark").resolve(Qt.ColorScheme.Light).dark
    assert not Appearance("Ember", "Light").resolve(Qt.ColorScheme.Dark).dark


def test_live_preview_and_cancel(desktop):
    app, window, settings = desktop
    window.settings()
    app.processEvents()
    dialog = app.activeModalWidget()
    panel = dialog.appearance
    original = themes().selection
    palettes = set()
    for mode in ("Light", "Dark"):
        next(button for button in panel.modes.buttons() if button.text() == mode).click()
        for tile in panel.options.buttons():
            tile.click()
            app.processEvents()
            assert themes().selection == Appearance(tile.name, mode)
            expected = THEMES[tile.name][int(mode == "Dark")]
            assert colors() == expected
            assert tile.height() >= 110
            assert app.palette().base().color().name() == expected.surface
            assert QFontInfo(window.font()).family() == BODY_FONT
            assert not app.windowIcon().isNull()
            for logo in (window.logo, dialog.findChild(BrandLogo)):
                assert logo.renderer().isValid()
                assert logo.variant == ("on-dark" if mode == "Dark" else "color")
            palettes.add((expected.background, expected.accent))
    assert len(palettes) == 10
    dialog.reject()
    app.processEvents()
    assert themes().selection == original
    assert not settings.contains("appearance/theme")
    assert not window.library.settings_path.exists()


def test_save_preferences_only_and_restore(desktop):
    app, window, settings = desktop
    window.library.save_settings({"payment": {"redacted": True}})
    before = window.library.settings_path.read_bytes()
    window.browser.search.setText("hosting")
    window.settings()
    app.processEvents()
    dialog = app.activeModalWidget()
    panel = dialog.appearance
    next(b for b in panel.modes.buttons() if b.text() == "Dark").click()
    next(b for b in panel.options.buttons() if b.name == "Graphite").click()
    dialog.accept()
    app.processEvents()
    assert window.library.settings_path.read_bytes() == before
    assert window.browser.search.text() == "hosting"
    settings.sync()
    themes().apply(Appearance())
    apply_theme(app, QSettings(settings.fileName(), QSettings.Format.IniFormat))
    assert themes().selection == Appearance("Graphite", "Dark")
    window.edit()
    app.processEvents()
    assert QFontInfo(window.editor.number.font()).family() == NUMBER_FONT
    assert window.editor.findChild(BrandLogo).variant == "on-dark"
    window.editor.close_editor()
    settings.setValue("appearance/theme", "unavailable")
    settings.setValue("appearance/mode", "bad-mode")
    assert Appearance.load(settings) == Appearance()


def test_preview_is_identical_in_all_themes(desktop):
    app, _, _settings = desktop
    preview = Preview()
    preview.resize(600, 600)
    preview.show()
    source = Path(__file__).parents[1] / "examples/INV-2026-DEMO/INV-2026-DEMO.pdf"
    data = source.read_bytes()
    reference = {}
    preview.load(data, source.name)
    app.processEvents()
    assert preview.doc.pageCount() == 2
    for name in THEMES:
        for mode in ("Dark", "Light"):
            themes().apply(Appearance(name, mode))
            app.processEvents()
            for index in range(2):
                preview.index = index
                preview.paint_page()
                bitmap = preview.page.pixmap().toImage()
                assert bitmap.pixelColor(2, bitmap.height() // 2).name() == "#ffffff"
                assert reference.setdefault(index, bitmap) == bitmap
                assert bytes(preview.buffer.data()) == data
    preview.close()


def test_date_picker_navigation_and_cancel(desktop):
    app, window, _ = desktop
    window.browser.advanced.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    dialog.from_date.click()
    field = dialog.start
    assert isinstance(field, DateField)
    field.setDate(QDate(2028, 2, 28))
    QTest.keyClick(field, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    app.processEvents()
    picker = field.picker
    assert picker.isVisible()
    QTest.keyClick(picker.focused_cell, Qt.Key.Key_Right)
    assert picker.cursor_date == QDate(2028, 2, 29)
    QTest.keyClick(picker.focused_cell, Qt.Key.Key_PageDown)
    assert picker.cursor_date == QDate(2028, 3, 29)
    QTest.keyClick(picker.focused_cell, Qt.Key.Key_Escape)
    assert not picker.isVisible() and dialog.isVisible()
    assert field.date() == QDate(2028, 2, 28)
    field.trigger.click()
    picker.next.click()
    picker.previous.click()
    next(cell for cell in picker.days if cell.value == QDate(2028, 2, 29)).click()
    assert field.date() == QDate(2028, 2, 29)
    field.trigger.click()
    picker.year.click()
    picker.previous.click()
    next(cell for cell in picker.options if cell.value.year() == 2027).click()
    picker.options[11].click()
    next(cell for cell in picker.days if cell.value == QDate(2027, 12, 31)).click()
    assert field.date() == QDate(2027, 12, 31)
    field.trigger.click()
    picker.today.click()
    assert field.date() == QDate.currentDate()
    dialog.reject()


def test_checkbox_respects_keyboard_theme_and_disabled_state(desktop):
    app, window, _ = desktop
    window.browser.advanced.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    check = dialog.from_date
    assert isinstance(check, CheckBox)
    assert not check.isChecked() and not dialog.start.isEnabled()
    finished = QSignalSpy(check.transition.finished)
    check.setFocus()
    QTest.keyClick(check, Qt.Key.Key_Space)
    if check.progress != 1:
        assert finished.wait(2000)
    assert check.isChecked() and dialog.start.isEnabled() and check.progress == 1
    themes().apply(Appearance("Forest", "Dark"))
    check.setDisabled(True)
    QTest.mouseClick(check, Qt.MouseButton.LeftButton)
    assert check.isChecked()
    check.setEnabled(True)
    QTest.mouseClick(check, Qt.MouseButton.LeftButton)
    if check.progress != 0:
        assert finished.wait(2000)
    assert not check.isChecked() and not dialog.start.isEnabled() and check.progress == 0
    dialog.reject()


def test_input_actions_and_filter_validation(desktop):
    app, window, _ = desktop
    search = window.browser.search
    assert isinstance(search, TextField)
    window.activateWindow()
    app.processEvents()
    QTest.mouseClick(search, Qt.MouseButton.LeftButton)
    QTest.keyClicks(search, "cloud")
    assert search.clear_action.isVisible()
    search.clear_action.trigger()
    assert search.text() == "" and search.isUndoAvailable()
    search.undo()
    assert search.text() == "cloud"

    window.browser.advanced.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    assert isinstance(dialog.when, ChoiceField)
    dialog.when.setFocus()
    QTest.keyClick(dialog.when, Qt.Key.Key_Down)
    assert dialog.when.currentText() == "Due date"
    dialog.minimum.setText("500")
    dialog.maximum.setText("400")
    dialog.accept()
    assert dialog.maximum.property("invalid") and dialog.isVisible()
    dialog.minimum.setText("200")
    assert not dialog.maximum.property("invalid")
    dialog.from_date.click()
    dialog.to_date.click()
    dialog.start.setDate(QDate(2027, 1, 11))
    dialog.end.setDate(QDate(2027, 1, 10))
    dialog.accept()
    assert dialog.end.property("invalid")
    dialog.to_date.click()
    assert not dialog.end.property("invalid")
    dialog.accept()
    assert dialog.ranges.minimum == 200 and dialog.ranges.maximum == 400


def test_editor_fields_round_trip_across_themes(desktop):
    app, window, _ = desktop
    window.edit()
    editor = window.editor
    try:
        editor.vat.setText("101")
        assert editor.vat.property("invalid")
        editor.vat.setText("7.5")
        assert not editor.vat.property("invalid")
        editor.discount.setText("250")
        editor.discount_type.setCurrentText("Percentage")
        assert editor.discount.unit.text() == "%" and editor.discount.property("invalid")
        editor.discount_type.setCurrentText("Match VAT")
        assert editor.discount.unit.text() == "BDT" and not editor.discount.property("invalid")
        assert not editor.discount.isEnabled()
        editor.state.setCurrentText("Partial")
        editor.advance.setText("invalid")
        assert editor.advance.property("invalid")
        editor.state.setCurrentText("Unpaid")
        assert not editor.advance.isEnabled() and not editor.advance.property("invalid")

        editor.edit_item()
        app.processEvents()
        dialog = app.activeModalWidget()
        dialog.accept()
        assert dialog.entries["title"].property("invalid")
        dialog.entries["title"].setText("Hosting")
        rate = dialog.entries["unitPrice"]
        quantity = dialog.entries["quantity"]
        assert isinstance(rate, NumberField) and isinstance(dialog.description, TextArea)
        rate.setText("1200.80")
        quantity.setText("0")
        assert quantity.property("invalid")
        quantity.setText("1.25")
        assert not quantity.property("invalid")
        assert "1,501.00" in dialog.total.text()
        for mode in ("Dark", "Light"):
            themes().apply(Appearance("Plum", mode))
            app.processEvents()
            assert rate.text() == "1200.80" and rate.unit.text() == "BDT"
            assert rate.textMargins().left() > rate.unit.width()
            assert QFontInfo(rate.font()).family() == NUMBER_FONT
            assert rate.palette().color(QPalette.ColorRole.PlaceholderText).name() == colors().placeholder
            assert dialog.description.height() >= rate.height() * 1.5
        dialog.accept()
        assert editor.items[0]["quantity"] == "1.25" and editor.items[0]["unitPrice"] == "1200.80"
    finally:
        editor.dirty = False
        editor.close_editor()


def test_payment_fields_follow_settings_checkbox(desktop):
    app, window, _ = desktop
    window.settings()
    app.processEvents()
    dialog = app.activeModalWidget()
    dialog.tabs.setCurrentIndex(3)
    account = dialog.entries["payment.bank.accountNumber"]
    assert not account.isEnabled()
    dialog.include_payment.click()
    assert account.isEnabled()
    assert dialog.path.isReadOnly() and not dialog.path.clear_action.isVisible()
    dialog.reject()


def test_scrollbars_are_draggable_in_both_directions(desktop):
    app, _, _ = desktop
    box = QScrollArea()
    box.resize(320, 250)
    content = QWidget()
    content.resize(960, 780)
    box.setWidget(content)
    box.show()
    for mode in ("Light", "Dark"):
        themes().apply(Appearance("Forest", mode))
        app.processEvents()
        for bar, delta in (
            (box.verticalScrollBar(), QPoint(0, 60)),
            (box.horizontalScrollBar(), QPoint(60, 0)),
        ):
            bar.setValue(0)
            start = QPoint(6, 6)
            QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=start)
            assert bar.isSliderDown()
            QTest.mouseMove(bar, start + delta)
            QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=start + delta)
            assert bar.value() > 0
    box.close()


def test_sort_menu_and_notice_follow_active_theme(desktop):
    app, window, _ = desktop
    browser = window.browser
    themes().apply(Appearance("Ember", "Dark"))
    browser.sort_button.click()
    app.processEvents()
    menu = app.activePopupWidget()
    assert menu.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    checked = [action for action in menu.actions() if action.isChecked()]
    assert len(checked) == 1 and not checked[0].icon().isNull()
    menu.setActiveAction(next(action for action in menu.actions() if action.text() == "Highest total"))
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert browser.proxy.sortColumn() == 4
    window.notice.notify("Export complete")
    app.processEvents()
    assert window.notice.isVisible()
    assert window.rect().contains(window.notice.geometry())
