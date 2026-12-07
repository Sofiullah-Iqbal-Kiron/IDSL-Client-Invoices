"""Invoice and client data models with validation and totals calculation."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .config import deep_merge
from .currency import bdt_to_words, to_decimal


def _parse_decimal(value: object, *, field_name: str) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for '{field_name}': {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite numeric value for '{field_name}': {value!r}")
    return dec


def _require_str(raw: dict, key: str) -> str:
    val = str(raw.get(key, "")).strip()
    if not val:
        raise ValueError(f"Invoice spec requires a non-empty '{key}'.")
    return val


@dataclass(frozen=True)
class ClientProfile:
    name: str
    address_lines: tuple[str, ...] = ()
    attention: str = ""
    phone: str = ""
    email: str = ""
    website: str = ""
    bin_or_tin: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> ClientProfile:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("Client profile requires a non-empty 'name'.")
        return cls(
            name=name,
            address_lines=tuple(str(x).strip() for x in data.get("addressLines", []) if str(x).strip()),
            attention=str(data.get("attention", "")).strip(),
            phone=str(data.get("phone", "")).strip(),
            email=str(data.get("email", "")).strip(),
            website=str(data.get("website", "")).strip(),
            bin_or_tin=str(data.get("taxId", "")).strip(),
        )


@dataclass(frozen=True)
class InvoiceItem:
    title: str
    unit_price: Decimal
    quantity: Decimal = Decimal(1)
    period_or_unit: str = "Unit"
    category: str = ""
    section: str = ""
    description: str = ""
    details: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.title:
            raise ValueError("Every invoice item requires a non-empty 'title'.")
        if self.quantity <= 0:
            raise ValueError(f"Item '{self.title}' must have quantity > 0 (got {self.quantity}).")
        if self.unit_price < 0:
            raise ValueError(f"Item '{self.title}' must have unitPrice >= 0 (got {self.unit_price}).")

    @property
    def line_total(self) -> Decimal:
        return to_decimal(self.quantity * self.unit_price)

    @property
    def quantity_display(self) -> str:
        if self.quantity == self.quantity.to_integral_value():
            return str(int(self.quantity))
        return f"{self.quantity.normalize():f}"

    @classmethod
    def from_dict(cls, data: dict) -> InvoiceItem:
        title = str(data.get("title", "")).strip()
        if not title:
            raise ValueError("Every invoice item requires a non-empty 'title'.")
        period = str(data.get("period") or data.get("unit") or "Unit").strip()
        return cls(
            title=title,
            unit_price=to_decimal(data.get("unitPrice", 0), field_name="unitPrice"),
            quantity=_parse_decimal(data.get("quantity", 1), field_name="quantity"),
            period_or_unit=period,
            category=str(data.get("category", "")).strip(),
            section=str(data.get("section", "")).strip(),
            description=str(data.get("description", "")).strip(),
            details=tuple(str(x).strip() for x in data.get("details", []) if str(x).strip()),
        )


@dataclass(frozen=True)
class InvoiceTotals:
    subtotal: Decimal
    discount: Decimal
    vat_percent: Decimal
    vat_amount: Decimal
    grand_total: Decimal
    paid_amount: Decimal
    balance_due: Decimal
    amount_in_words: str


@dataclass(frozen=True)
class InvoiceSpec:
    invoice_number: str
    issue_date: str
    due_date: str
    client: ClientProfile
    items: tuple[InvoiceItem, ...]
    payment_terms: str = ""
    paid: bool = False
    paid_date: str = ""
    status: str = "Unpaid"
    billing_period: str = ""
    project: str = ""
    po_number: str = ""
    discount: Decimal = Decimal("0.00")
    discount_percent: Decimal = Decimal("0.00")
    discount_after_vat: bool = False
    vat_percent: Decimal = Decimal("0.00")
    paid_amount: Decimal = Decimal("0.00")
    notes: str = ""
    amount_in_words_override: str = ""
    totals: InvoiceTotals = field(init=False)

    @property
    def is_paid(self) -> bool:
        return self.paid or self.status.strip().lower() == "paid"

    @property
    def safe_filename(self) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", self.invoice_number).strip("-")
        return cleaned or "invoice"

    def __post_init__(self) -> None:
        if not self.invoice_number:
            raise ValueError("Invoice requires a non-empty 'invoiceNumber'.")
        if not self.items:
            raise ValueError(f"Invoice {self.invoice_number} must contain at least one item.")
        if self.discount < 0:
            raise ValueError(f"Invoice {self.invoice_number}: 'discount' cannot be negative.")
        if not (Decimal(0) <= self.discount_percent <= Decimal(100)):
            raise ValueError(f"Invoice {self.invoice_number}: 'discountPercent' must be between 0 and 100.")
        if self.discount > 0 and self.discount_percent > 0:
            raise ValueError(
                f"Invoice {self.invoice_number}: specify either 'discount' or 'discountPercent', not both."
            )
        if not (Decimal(0) <= self.vat_percent <= Decimal(100)):
            raise ValueError(f"Invoice {self.invoice_number}: 'vatPercent' must be between 0 and 100.")
        if self.paid_amount < 0:
            raise ValueError(f"Invoice {self.invoice_number}: 'paidAmount' cannot be negative.")

        subtotal = to_decimal(sum((item.line_total for item in self.items), Decimal("0.00")))
        if self.discount_after_vat:
            vat_amount = to_decimal(subtotal * self.vat_percent / Decimal(100))
            pre_discount_total = subtotal + vat_amount
            if self.discount_percent > 0:
                discount = to_decimal(pre_discount_total * self.discount_percent / Decimal(100))
            else:
                discount = to_decimal(self.discount)
            if discount > pre_discount_total:
                raise ValueError(
                    f"Invoice {self.invoice_number}: discount ({discount}) exceeds total ({pre_discount_total})."
                )
            grand_total = to_decimal(pre_discount_total - discount)
        else:
            if self.discount_percent > 0:
                discount = to_decimal(subtotal * self.discount_percent / Decimal(100))
            else:
                discount = to_decimal(self.discount)
            if discount > subtotal:
                raise ValueError(
                    f"Invoice {self.invoice_number}: discount ({discount}) exceeds subtotal ({subtotal})."
                )
            taxable = subtotal - discount
            vat_amount = to_decimal(taxable * self.vat_percent / Decimal(100))
            grand_total = to_decimal(taxable + vat_amount)
        paid = to_decimal(self.paid_amount)
        balance_due = to_decimal(max(Decimal("0.00"), grand_total - paid))
        words_target = balance_due if paid > 0 else grand_total
        words = self.amount_in_words_override or bdt_to_words(words_target)
        object.__setattr__(
            self,
            "totals",
            InvoiceTotals(
                subtotal=subtotal,
                discount=discount,
                vat_percent=self.vat_percent,
                vat_amount=vat_amount,
                grand_total=grand_total,
                paid_amount=paid,
                balance_due=balance_due,
                amount_in_words=words,
            ),
        )

    @classmethod
    def from_file(cls, spec_path: Path) -> InvoiceSpec:
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
        client_data: dict = {}
        # Look for client.json in the invoice folder first, then its parent client folder.
        for candidate in (spec_path.parent / "client.json", spec_path.parent.parent / "client.json"):
            if candidate.exists():
                client_data = json.loads(candidate.read_text(encoding="utf-8"))
                break
        if isinstance(raw.get("client"), dict):
            client_data = deep_merge(client_data, raw["client"])

        raw_paid = raw.get("paid", False)
        if not isinstance(raw_paid, bool):
            raise TypeError(f"Invoice '{raw.get('invoiceNumber', '')}': 'paid' must be a boolean (true/false).")
        status_str = str(raw.get("status", "Paid" if raw_paid else "Unpaid")).strip()

        raw_after_vat = raw.get("discountAfterVat", False)
        if not isinstance(raw_after_vat, bool):
            raise TypeError(
                f"Invoice '{raw.get('invoiceNumber', '')}': 'discountAfterVat' must be a boolean (true/false)."
            )

        return cls(
            invoice_number=_require_str(raw, "invoiceNumber"),
            issue_date=_require_str(raw, "issueDate"),
            due_date=_require_str(raw, "dueDate"),
            client=ClientProfile.from_dict(client_data),
            items=tuple(InvoiceItem.from_dict(it) for it in raw.get("items", [])),
            payment_terms=str(raw.get("paymentTerms", "")).strip(),
            paid=raw_paid or status_str.lower() == "paid",
            paid_date=str(raw.get("paidDate", "")).strip(),
            status=status_str,
            billing_period=str(raw.get("billingPeriod", "")).strip(),
            project=str(raw.get("project", "")).strip(),
            po_number=str(raw.get("poNumber", "")).strip(),
            discount=to_decimal(raw.get("discount", 0), field_name="discount"),
            discount_percent=_parse_decimal(raw.get("discountPercent", 0), field_name="discountPercent"),
            discount_after_vat=raw_after_vat,
            vat_percent=_parse_decimal(raw.get("vatPercent", 0), field_name="vatPercent"),
            paid_amount=to_decimal(raw.get("paidAmount", 0), field_name="paidAmount"),
            notes=str(raw.get("notes", "")).strip(),
            amount_in_words_override=str(raw.get("amountInWords", "")).strip(),
        )
