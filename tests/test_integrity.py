"""Regression checks at the boundaries between private workspaces and client documents."""

from __future__ import annotations

import json
import os
import shutil
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QFileDialog

from idsl_invoices import cli
from idsl_invoices.billing import monthly_copy, payment_note
from idsl_invoices.config import load_issuer_config
from idsl_invoices.desktop import browser, whatsapp
from idsl_invoices.desktop.app import MainWindow
from idsl_invoices.desktop.documents import saved_pdf
from idsl_invoices.desktop.printing import invoice_bytes
from idsl_invoices.library import Library
from idsl_invoices.schema import InvoiceSpec
from idsl_invoices.storage import export_path


def test_bad_payment_settings_cannot_disable_redaction(workspace, tmp_path):
    public = tmp_path / "public.json"
    data = workspace.public
    data["payment"]["redacted"] = False
    public.write_text(json.dumps(data))
    cfg = load_issuer_config(include_private=False, public_config_path=public)
    assert cfg["payment"]["redacted"] is True
    with pytest.raises(TypeError, match="redaction"):
        workspace.save_settings({"payment": {"redacted": 0}})
    assert not workspace.settings_path.exists()


def test_exports_protect_nonmatching_and_existing_files(tmp_path):
    private = tmp_path / "issuer.private.json"
    private.write_text("{}")
    with pytest.raises(ValueError, match="ending"):
        export_path(private, ".csv")
    assert export_path(tmp_path / "report", ".csv").name == "report.csv"
    (tmp_path / "report.csv").touch()
    with pytest.raises(ValueError, match="exists"):
        export_path(tmp_path / "report", ".csv")
    assert private.read_text() == "{}"


def invoice(number="INV-2027-0001", **extra):
    return {
        "invoiceNumber": number,
        "issueDate": "01 Jan 2027",
        "dueDate": "07 Jan 2027",
        "billingPeriod": "January 2027",
        "items": [{"title": "Hosting", "unitPrice": 1000}],
        **extra,
    }


def test_public_examples_always_use_public_issuer(workspace, tmp_path, monkeypatch):
    sample = "INV-2026-DEMO"
    folder = tmp_path / "examples" / sample
    folder.mkdir(parents=True)
    (tmp_path / "pyproject.toml").touch()
    (folder / "invoice.json").write_text(json.dumps(invoice(sample, client={"name": "Example"})))
    workspace.save_settings({"payment": {"redacted": False}})
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("IDSL_ISSUER_PUBLIC_CONFIG", str(tmp_path / "untrusted.json"))
    render = Mock(return_value=b"public")
    monkeypatch.setattr(cli, "invoice_pdf", render)
    assert cli.main([str(folder)]) == 0
    assert render.call_args.args[1]["payment"]["redacted"] is True
    output = folder / (sample + ".pdf")
    other = tmp_path / "other.json"
    other.write_text(json.dumps(invoice(client={"name": "Private Example"})))
    assert cli.main([str(other), "--redacted", "-o", str(output)]) == 1
    assert output.read_bytes() == b"public"


@pytest.mark.parametrize(
    "data",
    [
        {"paidAmount": 1001},
        {"paidAmount": 500, "paid": True},
        {"costs": []},
        {"profitMargin": 50},
        {"client": {"actual_cost": 1}},
        {"items": [{"title": "Service", "unitPrice": 1000, "cost": 100}]},
    ],
)
def test_inconsistent_payments_and_private_fields_fail_before_save(workspace, data):
    with pytest.raises(ValueError):
        workspace.save_invoice("example", invoice(**data))
    assert not list(workspace.outs.rglob("invoice.json"))


def test_full_amount_renders_as_a_receipt_with_match_vat():
    spec = InvoiceSpec.from_dict(
        invoice(paidAmount=1000, matchVat=True, vatPercent=15, discountAfterVat=True), {"name": "Demo"}
    )
    assert spec.is_paid and not spec.totals.balance_due
    assert "One Thousand" in spec.totals.amount_in_words


def test_repeat_keeps_partial_period_and_percentage_discount(workspace):
    raw = invoice(vatPercent=25, discountAfterVat=True, discountPercent=20)
    raw["items"][0]["description"] = "01 Jan - 15 Jan 2027"
    record = workspace.save_invoice("example", raw)
    repeat = monthly_copy(record, "INV-2027-0002")
    assert repeat["items"][0]["description"] == "01 Feb - 15 Feb 2027"
    assert not repeat.get("matchVat")
    assert workspace.save_invoice("example", repeat).spec.totals.grand_total == 1000


def test_stale_issuer_or_client_prevents_writing(workspace):
    record = workspace.save_invoice("example", invoice())
    before = record.pdf_path.read_bytes()
    other = Library(workspace.root)
    other.save_settings({"payment": {"redacted": True}})
    with pytest.raises(ValueError, match="Settings changed"):
        workspace.regenerate(record)
    with pytest.raises(ValueError, match="Settings changed"):
        workspace.save_invoice("example", invoice(paid=True), record)
    workspace.reload()
    other.save_client("example", {"name": "Changed Example"}, create=False)
    with pytest.raises(ValueError, match="client profile changed"):
        workspace.regenerate(workspace.records[0])
    assert record.pdf_path.read_bytes() == before


def test_wrong_pdf_cannot_be_printed_or_exported(app, workspace, tmp_path, monkeypatch):
    workspace.save_invoice("example", invoice())
    workspace.save_client("other", {"name": "Other Demo"}, create=True)
    other = workspace.save_invoice("other", invoice("INV-2027-0002"))
    record = workspace.lookup("example", "INV-2027-0001")
    shutil.copyfile(other.pdf_path, record.pdf_path)
    with pytest.raises(ValueError, match="does not match"):
        invoice_bytes(record, workspace)
    path = tmp_path / "export.zip"
    path.write_bytes(b"previous export")
    errors = Mock()
    monkeypatch.setattr(browser, "show_error", errors)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    window = MainWindow(workspace)
    window.browser.export_pdfs()
    errors.assert_called_once()
    assert path.read_bytes() == b"previous export"
    window.close()
    window.deleteLater()


def test_invoice_specific_contact_does_not_inherit_folder_number(app, workspace, monkeypatch):
    workspace.save_client("example", {"name": "Parent", "phoneWhatsApp": "+1 202 555 0159"}, create=False)
    record = workspace.save_invoice(
        "example", invoice(client={"name": "Other recipient", "phone": "+1 202 555 0132"})
    )
    window = MainWindow(workspace)
    dialog = whatsapp.WhatsAppDialog(window, workspace, record)
    assert dialog.number == "12025550132" and dialog.edit.isHidden()
    contact = record.path.with_name("client.json")
    contact.write_text(json.dumps({"name": "Changed client"}))
    open_url, errors = Mock(), Mock()
    monkeypatch.setattr(whatsapp, "QDesktopServices", open_url)
    monkeypatch.setattr(whatsapp, "show_error", errors)
    dialog.prepare()
    errors.assert_called_once()
    open_url.openUrl.assert_not_called()
    dialog.reject()
    window.close()
    window.deleteLater()


@pytest.mark.parametrize("inline", [True, False])
def test_invoice_only_client_and_partial_payment_round_trip(app, workspace, inline):
    folder = workspace.outs / "legacy" / "old"
    folder.mkdir(parents=True)
    raw = invoice(paidAmount=100, paidDate="04 Jan 2027", notes="Keep this reference.")
    client = {"name": "Legacy Demo"}
    if inline:
        raw["client"] = client
    else:
        (folder / "client.json").write_text(json.dumps(client))
    (folder / "old.json").write_text(json.dumps(raw))
    workspace.reload()
    window = MainWindow(workspace)
    assert any(client.key == "legacy" for client in window.clients.profiles)
    window.edit(workspace.records[0])
    editor = window.editor
    key, updated = editor.values()
    assert key == "legacy" and updated["paidDate"] == "04 Jan 2027"
    editor.state.setCurrentText("Paid")
    assert editor.values()[1]["notes"] == "Keep this reference."
    editor.stop_preview()
    saved = workspace.save_invoice(key, updated, editor.original)
    assert saved.path.parent == folder and saved.spec.paid_date == raw["paidDate"]
    assert saved_pdf(saved, workspace).startswith(b"%PDF")
    editor.dirty = False
    window.close()
    window.deleteLater()


def test_new_payment_clears_previous_date_but_keeps_custom_notes(workspace):
    raw = invoice(paidAmount=400, paidDate="03 Jan 2027", notes="Custom terms")
    workspace.save_invoice("example", raw)
    assert cli.main(["pay", "example", raw["invoiceNumber"], "--amount", "1000"]) == 0
    workspace.reload()
    record = workspace.records[0]
    assert record.status == "Paid" and not record.spec.paid_date
    assert record.spec.notes == "Custom terms"
    number = "INV-2027-0002"
    workspace.save_invoice("example", invoice(number, notes=payment_note(number)))
    assert cli.main(["pay", "example", number, "--amount", "1000"]) == 0
    workspace.reload()
    assert workspace.lookup("example", number).spec.notes == payment_note(number, True)


@pytest.mark.skipif(os.name == "nt", reason="POSIX mode bits")
def test_private_backup_is_owner_only(workspace, tmp_path):
    workspace.save_invoice("example", invoice())
    path = tmp_path / "private.zip"
    workspace.backup(path)
    assert path.stat().st_mode & 0o077 == 0
