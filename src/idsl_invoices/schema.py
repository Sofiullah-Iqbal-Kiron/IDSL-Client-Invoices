"""Invoice and client data models with validation and totals calculation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .config import deep_merge
from .currency import bdt_to_words, to_decimal
from .numbering import invoice_filename

_PRIVATE_FIELDS = {
    "cost",
    "costs",
    "costitems",
    "actualcost",
    "actualcosts",
    "idslcost",
    "idslcosts",
    "unitcost",
    "totalcost",
    "privatecosts",
    "expenses",
    "profit",
    "profits",
    "profitmargin",
    "billedprofit",
    "collectedprofit",
    "billedmargin",
    "collectedmargin",
    "margin",
}


def validate_client_fields(data: object) -> None:
    """Reject internal ledger fields before copying input into client files or CLI output."""
    if isinstance(data, list):
        for value in data:
            validate_client_fields(value)
    elif isinstance(data, dict):
        for key, value in data.items():
            normalized = key.casefold().replace("_", "").replace("-", "").replace(" ", "")
            if normalized in _PRIVATE_FIELDS:
                raise ValueError("Keep private costs and profit in the IDSL cost ledger.")
            validate_client_fields(value)


def parse_decimal(value: object, *, field_name: str) -> Decimal:
    """Parse a quantity or percentage without rounding it to a currency precision."""
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for '{field_name}': {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite numeric value for '{field_name}': {value!r}")
    if dec.adjusted() > 14 or dec.adjusted() < -12:
        raise ValueError(f"'{field_name}' is outside the supported range.")
    return dec


def _require_str(raw: dict, key: str) -> str:
    val = raw.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"Invoice spec requires a non-empty '{key}'.")
    return val.strip()


def _validate_text_fields(data: dict, names: tuple[str, ...], lines: str | None = None) -> None:
    for key in names:
        if key in data and not isinstance(data[key], str):
            raise TypeError(f"'{key}' must be text.")
    if lines and lines in data:
        values = data[lines]
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            raise TypeError(f"'{lines}' must be an array of strings.")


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
        if not isinstance(data, dict):
            raise TypeError("Expected a client JSON object.")
        validate_client_fields(data)
        _validate_text_fields(
            data, ("name", "attention", "phone", "phoneWhatsApp", "email", "website", "taxId"), "addressLines"
        )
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
        if not isinstance(data, dict):
            raise TypeError("Each invoice item must be an object.")
        _validate_text_fields(
            data, ("title", "period", "unit", "category", "section", "description"), "details"
        )
        title = str(data.get("title", "")).strip()
        if not title:
            raise ValueError("Every invoice item requires a non-empty 'title'.")
        period = str(data.get("period") or data.get("unit") or "Unit").strip()
        return cls(
            title=title,
            unit_price=to_decimal(data.get("unitPrice", 0), field_name="unitPrice"),
            quantity=parse_decimal(data.get("quantity", 1), field_name="quantity"),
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
    discount_label: str = ""
    totals: InvoiceTotals = field(init=False)

    @property
    def is_paid(self) -> bool:
        return self.paid or self.status.strip().lower() == "paid"

    @property
    def safe_filename(self) -> str:
        return invoice_filename(self.invoice_number) or "invoice"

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
        if self.paid_amount > grand_total:
            raise ValueError("Amount received exceeds the invoice total.")
        if self.is_paid and self.paid_amount not in (0, grand_total):
            raise ValueError("A paid invoice must have its total fully settled.")
        if self.paid_amount and self.paid_amount == grand_total and not self.is_paid:
            object.__setattr__(self, "paid", True)
            object.__setattr__(self, "status", "Paid")
        # Legacy paid receipts often only have a paid flag.
        paid = grand_total if self.is_paid else to_decimal(self.paid_amount)
        balance_due = to_decimal(max(Decimal("0.00"), grand_total - paid))
        words_target = grand_total if self.is_paid or paid == 0 else balance_due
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
        return cls.from_dict(raw, client_data)

    @classmethod
    def from_dict(cls, raw: dict, client_data: dict) -> InvoiceSpec:
        if not isinstance(raw, dict):
            raise TypeError("Expected an invoice JSON object.")
        validate_client_fields(raw)
        if not isinstance(client_data, dict) or not isinstance(raw.get("client", {}), dict):
            raise TypeError("Expected a client JSON object.")
        if not isinstance(raw.get("items", []), list):
            raise TypeError("Expected an array of invoice items.")
        _validate_text_fields(
            raw,
            (
                "project",
                "paidDate",
                "paymentTerms",
                "billingPeriod",
                "poNumber",
                "notes",
                "amountInWords",
                "discountLabel",
                "status",
            ),
        )
        for flag in ("matchVat", "redacted"):
            if flag in raw and not isinstance(raw[flag], bool):
                raise TypeError(f"'{flag}' must be a boolean.")
        if isinstance(raw.get("client"), dict):
            client_data = deep_merge(client_data, raw["client"])

        raw_paid = raw.get("paid", False)
        if not isinstance(raw_paid, bool):
            raise TypeError(
                f"Invoice '{raw.get('invoiceNumber', '')}': 'paid' must be a boolean (true/false)."
            )
        status_str = str(raw.get("status", "Paid" if raw_paid else "Unpaid")).strip()

        raw_after_vat = raw.get("discountAfterVat", False)
        if not isinstance(raw_after_vat, bool):
            raise TypeError(
                f"Invoice '{raw.get('invoiceNumber', '')}': 'discountAfterVat' must be a boolean (true/false)."
            )

        spec = cls(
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
            discount=to_decimal(0 if raw.get("matchVat") else raw.get("discount", 0), field_name="discount"),
            discount_percent=parse_decimal(raw.get("discountPercent", 0), field_name="discountPercent"),
            discount_after_vat=raw_after_vat,
            vat_percent=parse_decimal(raw.get("vatPercent", 0), field_name="vatPercent"),
            paid_amount=to_decimal(raw.get("paidAmount", 0), field_name="paidAmount"),
            notes=str(raw.get("notes", "")).strip(),
            amount_in_words_override=str(raw.get("amountInWords", "")).strip(),
            discount_label=str(raw.get("discountLabel") or "").strip(),
        )
        if raw.get("matchVat"):
            if not spec.discount_after_vat or spec.discount_percent:
                raise ValueError("Match VAT requires a fixed discount after VAT.")
            spec = replace(spec, discount=spec.totals.vat_amount)
        return spec
