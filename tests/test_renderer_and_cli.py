"""End-to-end tests for ReportLab A4 PDF rendering and CLI commands."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from idsl_invoices.cli import main
from idsl_invoices.config import load_issuer_config
from idsl_invoices.pdf.renderer import render_invoice_pdf
from idsl_invoices.schema import ClientProfile, InvoiceItem, InvoiceSpec


def _assert_valid_a4_pdf(pdf_path: Path) -> None:
    data = pdf_path.read_bytes()
    assert data.startswith(b"%PDF-")
    assert len(data) > 5_000
    # ReportLab writes ISO A4 MediaBox [ 0 0 595.2756 841.8898 ]
    match = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", data)
    assert match is not None, "PDF MediaBox not found"
    width, height = float(match.group(1)), float(match.group(2))
    assert abs(width - 595.28) < 0.5
    assert abs(height - 841.89) < 0.5


def test_render_single_page_and_long_note_pdf(tmp_path: Path) -> None:
    issuer_cfg = load_issuer_config(include_private=False)
    spec = InvoiceSpec(
        invoice_number="INV-TEST-0001",
        issue_date="07 Dec 2026",
        due_date="14 Dec 2026",
        client=ClientProfile(name="Test Client Ltd.", address_lines=("Dhaka 1000, Bangladesh",)),
        items=(
            InvoiceItem(
                category="Engineering",
                title="Enterprise Retainer",
                description="Full-stack delivery & cloud operations.",
                period_or_unit="Nov 2026",
                unit_price=1_250_000,
            ),
        ),
        notes=(
            "Line 1: Please include INV-TEST-0001 in transfer remarks. "
            "Line 2: Payments via BEFTN/NPSB settle within 1 business day. "
            "Line 3: Share your deposit slip or transaction ID via WhatsApp or email for instant confirmation."
        ),
    )
    out_pdf = tmp_path / "INV-TEST-0001.pdf"
    render_invoice_pdf(spec, issuer_cfg, out_pdf)
    _assert_valid_a4_pdf(out_pdf)


def test_cli_new_and_redacted_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IDSL_OUTS_DIR", str(tmp_path))

    rc = main(["new", "acme", "INV-2026-0005", "--client-name", "Acme BD", "--due-days", "10"])
    assert rc == 0

    inv_json = tmp_path / "acme" / "INV-2026-0005" / "invoice.json"
    assert (tmp_path / "acme" / "client.json").exists()
    assert inv_json.exists()

    # Populate a real price and build in redacted mode via shorthand path
    raw = json.loads(inv_json.read_text(encoding="utf-8"))
    raw["items"][0]["unitPrice"] = 4500.00
    inv_json.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    rc_build = main(["acme/INV-2026-0005", "--redacted"])
    assert rc_build == 0
    out_pdf = tmp_path / "acme" / "INV-2026-0005" / "INV-2026-0005.pdf"
    assert out_pdf.exists()
    _assert_valid_a4_pdf(out_pdf)

    # Duplicate scaffold without --force must fail gracefully with exit code 1
    assert main(["new", "acme", "INV-2026-0005"]) == 1


def test_render_paid_invoice_replaces_stamp(tmp_path: Path) -> None:
    issuer_cfg = load_issuer_config(include_private=False)
    spec = InvoiceSpec(
        invoice_number="INV-TEST-PAID",
        issue_date="07 Dec 2026",
        due_date="14 Dec 2026",
        paid=True,
        paid_date="10 Dec 2026",
        client=ClientProfile(name="Paid Client Ltd.", address_lines=("Dhaka 1000, Bangladesh",)),
        items=(InvoiceItem(category="Cloud", title="Monthly Server", unit_price=2882),),
    )
    out_pdf = tmp_path / "INV-TEST-PAID.pdf"
    render_invoice_pdf(spec, issuer_cfg, out_pdf)
    _assert_valid_a4_pdf(out_pdf)


def test_cli_demo_builds_unpaid_and_paid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shutil.copytree(Path(__file__).parents[1] / "examples", tmp_path / "examples")
    monkeypatch.setattr("idsl_invoices.cli.REPO_ROOT", tmp_path)
    out_unpaid = tmp_path / "demo.pdf"
    out_paid = tmp_path / "demo-paid.pdf"
    assert main(["examples/INV-2026-DEMO", "--redacted", "-o", str(out_unpaid)]) == 0
    assert main(["examples/INV-2026-DEMO-PAID", "--redacted", "-o", str(out_paid)]) == 0
    _assert_valid_a4_pdf(out_unpaid)
    _assert_valid_a4_pdf(out_paid)
    assert main(["--demo"]) == 0
