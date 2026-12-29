"""Tests for client/invoice dataclasses, totals calculation, and validation."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from idsl_invoices.schema import ClientProfile, InvoiceItem, InvoiceSpec


def _sample_client() -> ClientProfile:
    return ClientProfile(name="Acme Corp", address_lines=("Dhaka, Bangladesh",))


def test_totals_with_discount_vat_and_advance() -> None:
    spec = InvoiceSpec(
        invoice_number="INV-2026-0099",
        issue_date="07 Dec 2026",
        due_date="14 Dec 2026",
        client=_sample_client(),
        items=(
            InvoiceItem(title="Dev", unit_price=Decimal("10000.00"), quantity=Decimal(2)),
            InvoiceItem(title="Hosting", unit_price=Decimal("5000.00"), quantity=Decimal(1)),
        ),
        discount_percent=Decimal(10),
        vat_percent=Decimal(15),
        paid_amount=Decimal("5000.00"),
    )
    t = spec.totals
    assert t.subtotal == Decimal("25000.00")
    assert t.discount == Decimal("2500.00")
    assert t.vat_amount == Decimal("3375.00")
    assert t.grand_total == Decimal("25875.00")
    assert t.balance_due == Decimal("20875.00")
    assert t.amount_in_words == "BDT Twenty Thousand Eight Hundred Seventy-Five Only"


def test_totals_discount_after_vat_offset() -> None:
    spec = InvoiceSpec(
        invoice_number="INV-2026-0001",
        issue_date="07 Dec 2026",
        due_date="14 Dec 2026",
        client=_sample_client(),
        items=(
            InvoiceItem(title="Application Dyno", unit_price=Decimal("1572.00")),
            InvoiceItem(title="Database Postgres", unit_price=Decimal("1020.00")),
            InvoiceItem(title="Storage S3", unit_price=Decimal("290.00")),
        ),
        vat_percent=Decimal(15),
        discount_after_vat=True,
        discount=Decimal("432.30"),
    )
    t = spec.totals
    assert t.subtotal == Decimal("2882.00")
    assert t.vat_amount == Decimal("432.30")
    assert t.discount == Decimal("432.30")
    assert t.grand_total == Decimal("2882.00")
    assert t.amount_in_words == "BDT Two Thousand Eight Hundred Eighty-Two Only"


def test_safe_filename_sanitizes_slashes() -> None:
    spec = InvoiceSpec(
        invoice_number="IDSL/2026/001",
        issue_date="07 Dec 2026",
        due_date="14 Dec 2026",
        client=_sample_client(),
        items=(InvoiceItem(title="Item", unit_price=Decimal("100.00")),),
    )
    assert spec.safe_filename == "IDSL-2026-001"


def test_paid_receipt_uses_settled_total_in_words(tmp_path: Path) -> None:
    path = tmp_path / "invoice.json"
    path.write_text(
        json.dumps(
            {
                "invoiceNumber": "INV-TEST-PAID",
                "issueDate": "07 Dec 2026",
                "dueDate": "14 Dec 2026",
                "client": {"name": "Acme Corp"},
                "items": [{"title": "Design", "unitPrice": "400.00"}],
                "discount": "100.00",
                "discountLabel": "Settlement Discount",
                "paid": True,
                "paidAmount": "300.00",
            }
        ),
        encoding="utf-8",
    )

    spec = InvoiceSpec.from_file(path)
    assert spec.is_paid
    assert spec.discount_label == "Settlement Discount"
    assert spec.totals.balance_due == Decimal("0.00")
    assert spec.totals.amount_in_words == "BDT Three Hundred Only"


def test_validation_guards() -> None:
    with pytest.raises(ValueError, match="quantity > 0"):
        InvoiceItem(title="Bad", unit_price=Decimal("100.00"), quantity=Decimal(0))
    with pytest.raises(ValueError, match="unitPrice >= 0"):
        InvoiceItem(title="Bad", unit_price=Decimal("-10.00"))
    with pytest.raises(ValueError, match="not both"):
        InvoiceSpec(
            invoice_number="INV-1",
            issue_date="01 Dec 2026",
            due_date="08 Dec 2026",
            client=_sample_client(),
            items=(InvoiceItem(title="A", unit_price=Decimal("1000.00")),),
            discount=Decimal("100.00"),
            discount_percent=Decimal(10),
        )
    with pytest.raises(ValueError, match="exceeds subtotal"):
        InvoiceSpec(
            invoice_number="INV-1",
            issue_date="01 Dec 2026",
            due_date="08 Dec 2026",
            client=_sample_client(),
            items=(InvoiceItem(title="A", unit_price=Decimal("500.00")),),
            discount=Decimal("600.00"),
        )


def test_from_file_resolves_parent_client_json(tmp_path: Path) -> None:
    client_dir = tmp_path / "acme"
    inv_dir = client_dir / "INV-2026-0001"
    inv_dir.mkdir(parents=True)

    (client_dir / "client.json").write_text(
        json.dumps({"name": "Acme Ltd.", "addressLines": ["Dhaka 1212"]}),
        encoding="utf-8",
    )
    spec_file = inv_dir / "invoice.json"
    spec_file.write_text(
        json.dumps(
            {
                "invoiceNumber": "INV-2026-0001",
                "issueDate": "07 Dec 2026",
                "dueDate": "14 Dec 2026",
                "items": [{"title": "Cloud Hosting", "unitPrice": 2882.00}],
            }
        ),
        encoding="utf-8",
    )

    spec = InvoiceSpec.from_file(spec_file)
    assert spec.client.name == "Acme Ltd."
    assert spec.totals.grand_total == Decimal("2882.00")
