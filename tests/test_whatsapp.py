"""Test chat preparation without opening an external app or using a live clipboard."""

from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest

from idsl_invoices.contacts import whatsapp_number
from idsl_invoices.costs import CostItem, Costs
from idsl_invoices.desktop import whatsapp
from idsl_invoices.desktop.app import MainWindow


def test_numbers_normalize_without_guessing_international_prefixes():
    for phone in ("01700 000 000", "০১৭০০০০০০০০", "8801700000000", "+880 1700000000", "008801700000000"):
        assert whatsapp_number(phone) == "8801700000000"
    assert whatsapp_number("+1 (202) 555-0132") == "12025550132"
    for phone in (
        "",
        "+880 01700000000",
        "+000100001234",
        "+123",
        "+1234567890123456",
        "2025550132",
        "+1 2025550132?text=hi",
        "01700000000,01700000001",
        "abc",
    ):
        with pytest.raises(ValueError):
            whatsapp_number(phone)


@pytest.fixture
def chat(workspace, monkeypatch):
    record = workspace.save_invoice(
        "example",
        {
            "invoiceNumber": "INV-2027-0042",
            "issueDate": "01 Jan 2027",
            "dueDate": "07 Jan 2027",
            "items": [{"title": "Hosting", "unitPrice": 2882}],
        },
        costs=Costs((CostItem("Confidential rental", Decimal(1530)),)),
    )
    desktop, clipboard, errors = Mock(), Mock(), Mock()
    monkeypatch.setattr(whatsapp, "QDesktopServices", desktop)
    monkeypatch.setattr(whatsapp, "QApplication", Mock(clipboard=lambda: clipboard))
    monkeypatch.setattr(whatsapp, "show_error", errors)
    return record, desktop.openUrl, clipboard.setMimeData, errors


def test_reader_prepares_only_the_saved_file_and_phone(app, workspace, chat):
    record, opened, copied, errors = chat
    original = record.pdf_path.read_bytes()
    window = MainWindow(workspace)
    window.show()
    window.navigate(window.browser)
    browser = window.browser
    browser.activate(browser.proxy.index(0, 0))
    app.processEvents()
    reader = app.activeModalWidget()
    reader.share_button.click()
    app.processEvents()
    dialog = app.activeModalWidget()
    assert isinstance(dialog, whatsapp.WhatsAppDialog)
    assert not dialog.open_chat.isEnabled()
    dialog.edit.click()
    app.processEvents()
    profile = app.activeModalWidget()
    profile.entries["phone"].setText("+1 202 555 0159")
    profile.entries["phoneWhatsApp"].setText("+1 202 555 0132")
    profile.accept()
    app.processEvents()
    assert dialog.open_chat.isEnabled()
    assert workspace.clients["example"]["phoneWhatsApp"] == "+12025550132"
    opened.assert_not_called()
    copied.assert_not_called()
    dialog.open_chat.click()
    errors.assert_not_called()
    assert opened.call_count == copied.call_count == 1
    assert opened.call_args.args[0].toString() == "https://wa.me/12025550132"
    mime = copied.call_args.args[0]
    assert [Path(url.toLocalFile()) for url in mime.urls()] == [record.pdf_path]
    assert mime.text() == ""
    assert record.pdf_path.read_bytes() == original
    dialog.reject()
    reader.reject()
    window.close()


def test_stop_on_changed_invoice_or_contact(app, workspace, chat):
    record, opened, copied, errors = chat
    workspace.save_client("example", {"name": "Demo Client", "phone": "+1 202 555 0132"}, create=False)
    window = MainWindow(workspace)
    dialog = whatsapp.WhatsAppDialog(window, workspace, record)
    assert dialog.number == "12025550132"
    original = record.pdf_path.read_bytes()
    record.pdf_path.write_bytes(original + b"changed")
    dialog.prepare()
    assert errors.call_count == 1
    record.pdf_path.write_bytes(original)
    profile = record.path.parent.parent / "client.json"
    profile.write_text("{}", encoding="utf-8")
    dialog.prepare()
    assert errors.call_count == 2
    opened.assert_not_called()
    copied.assert_not_called()
    dialog.reject()
    window.close()


def test_missing_or_wrong_invoice_is_rejected(app, workspace, chat):
    record, opened, copied, _errors = chat
    record.pdf_path.unlink()
    with pytest.raises(ValueError, match="Regenerate"):
        whatsapp.saved_pdf(record, workspace)
    other = workspace.save_invoice("example", dict(record.raw, invoiceNumber="INV-2027-0042-2"))
    record.pdf_path.write_bytes(other.pdf_path.read_bytes())
    window = MainWindow(workspace)
    with pytest.raises(ValueError, match="does not match"):
        whatsapp.WhatsAppDialog(window, workspace, record)
    window.close()
    opened.assert_not_called()
    copied.assert_not_called()
