"""Headless commands for local invoicing and JSON automation."""

from __future__ import annotations

import argparse
import json
import re
import sys
from contextlib import nullcontext
from datetime import date, timedelta
from pathlib import Path

from . import __version__
from .billing import DOCUMENT_ERRORS, billing_month, display_date, is_default_note, monthly_copy, payment_note
from .config import (
    PUBLIC_CONFIG_PATH,
    REPO_ROOT,
    default_workspace,
    get_outs_dir,
    in_examples,
    load_issuer_config,
)
from .currency import to_decimal
from .library import Library
from .numbering import InvoiceNumbers, invoice_filename
from .pdf.renderer import invoice_pdf
from .query import AMOUNT_FIELDS, DATE_FIELDS, SORT_KEYS, InvoiceQuery, Ranges, sort_value
from .schema import InvoiceSpec
from .storage import encode, folders, invoice_source, read_object, safe_component, workspace_lock, write_files


def _resolve_spec_input(raw_arg: str, outs_dir: Path) -> Path:
    raw_path = Path(raw_arg)
    if raw_path.is_absolute():
        path = raw_path
    else:
        direct = Path.cwd() / raw_path
        if not direct.exists():
            direct = REPO_ROOT / raw_path
        under_outs = outs_dir / raw_path
        path = direct if direct.exists() else (under_outs if under_outs.exists() else direct)

    return invoice_source(path) if path.is_dir() else path


def resolve_targets(args: argparse.Namespace, outs_dir: Path) -> list[Path]:
    if args.all:
        paths = (invoice_source(folder) for client in folders(outs_dir) for folder in folders(client))
        return [path for path in paths if path.is_file()]
    if args.demo:
        return sorted((REPO_ROOT / "examples").glob("INV-*/invoice.json"))
    if args.specs:
        return [_resolve_spec_input(s, outs_dir) for s in args.specs]
    return []


def _slugify_segment(value: str, *, field: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-")
    if not cleaned:
        raise ValueError(f"Invalid {field}: {value!r}")
    return safe_component(cleaned)


def cmd_new(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice new",
        description="Scaffold a new per-invoice child directory under outs/<client>/<invoice_number>/.",
    )
    parser.add_argument("client", help="Client folder slug under outs/ (e.g., acme, northstar)")
    parser.add_argument("invoice_number", help="Invoice number / child folder name (e.g., INV-2026-0002)")
    parser.add_argument(
        "--client-name", default="", help="Client display name (used if creating client.json)"
    )
    parser.add_argument("--due-days", type=int, default=7, help="Payment due window in days (default: 7)")
    parser.add_argument("--period", default="", help="Billing period label (e.g., 'December 2026')")
    parser.add_argument("--project", default="", help="Engagement / project reference label")
    parser.add_argument("--force", action="store_true", help="Overwrite existing invoice.json if present")
    args = parser.parse_args(argv)

    if args.due_days < 0:
        raise ValueError("--due-days cannot be negative.")

    outs_dir = get_outs_dir()
    client_slug = _slugify_segment(args.client.lower(), field="client slug")
    inv_no = args.invoice_number.strip()
    inv_dir_name = safe_component(invoice_filename(inv_no))

    client_dir = outs_dir / client_slug
    inv_dir = client_dir / inv_dir_name
    client_json_path = client_dir / "client.json"
    invoice_json_path = inv_dir / "invoice.json"

    client_template = {
        "id": client_slug,
        "name": args.client_name.strip() or client_slug.replace("-", " ").title(),
        "addressLines": ["Street Address", "Dhaka, Bangladesh"],
        "phone": "",
        "email": "",
        "website": "",
    }
    today = date.today()
    due = today + timedelta(days=args.due_days)
    terms = "Due on Receipt" if args.due_days == 0 else f"Net {args.due_days}"
    period_label = args.period.strip() or billing_month(today)

    invoice_template = {
        "invoiceNumber": inv_no,
        "issueDate": display_date(today),
        "dueDate": display_date(due),
        "paymentTerms": terms,
        "paid": False,
        "paidDate": "",
        "billingPeriod": period_label,
        "project": args.project.strip() or "Software & Infrastructure Services",
        "items": [
            {
                "category": "Services",
                "title": f"Monthly Service Charge - {period_label}",
                "description": "Replace with exact deliverables or hosting particulars.",
                "period": period_label,
                "quantity": 1,
                "unitPrice": 0.00,
            }
        ],
        "discount": 0.00,
        "vatPercent": 0.0,
        "notes": payment_note(inv_no),
    }
    with workspace_lock(outs_dir):
        if client_dir.is_symlink() or inv_dir.is_symlink():
            raise ValueError("Choose a local client and invoice folder.")
        owner = None
        if args.force and invoice_json_path.is_file():
            if read_object(invoice_json_path).get("invoiceNumber") != inv_no:
                raise ValueError("The existing invoice has a different number.")
            owner = inv_dir
        InvoiceNumbers.scan(outs_dir).require_available(inv_no, owner)
        created_client = not client_json_path.exists()
        if created_client:
            write_files(client_dir, {"client.json": encode(client_template)})
        write_files(inv_dir, {"invoice.json": encode(invoice_template)})

    if created_client:
        print(f"Created client profile: {client_json_path}")
    print(f"Created invoice spec:   {invoice_json_path}")
    print(
        f"Next step: edit {invoice_json_path.name}, then run: uv run idsl-invoice {client_slug}/{inv_dir_name}"
    )
    return 0


def cmd_next_number(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice next-number", description="Suggest a number without reserving it."
    )
    parser.add_argument("--year", type=int, default=date.today().year)
    args = parser.parse_args(argv)
    if not 1 <= args.year <= 9999:
        raise ValueError("Enter a calendar year between 1 and 9999.")
    print(InvoiceNumbers.scan(get_outs_dir()).next_number(args.year))
    return 0


def cmd_list(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="idsl-invoice list", description="List local invoice balances.")
    parser.add_argument("--client", help="Filter by client folder ID")
    parser.add_argument("--status", choices=("paid", "partial", "unpaid", "overdue"), default="all")
    parser.add_argument("--search", default="", help='Words, "phrases", -exclusions or field:value')
    parser.add_argument("--sort", choices=SORT_KEYS, default="issued")
    parser.add_argument("--ascending", action="store_true", help="Use ascending order (default descending)")
    parser.add_argument("--date-field", choices=DATE_FIELDS, default="issued")
    parser.add_argument("--from", dest="start", type=date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--to", dest="end", type=date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--amount-field", choices=AMOUNT_FIELDS, default="total")
    parser.add_argument("--min", dest="minimum", type=to_decimal, metavar="BDT")
    parser.add_argument("--max", dest="maximum", type=to_decimal, metavar="BDT")
    parser.add_argument("--json", action="store_true", help="Write a JSON array for external tools")
    args = parser.parse_args(argv)
    library = Library(default_workspace())
    ranges = Ranges(args.date_field, args.start, args.end, args.amount_field, args.minimum, args.maximum)
    query = InvoiceQuery(args.search, args.client, args.status, ranges=ranges)
    records = [record for record in library.records if query.accepts(record)]
    records.sort(key=lambda record: sort_value(record, args.sort), reverse=not args.ascending)
    rows = []
    for record in records:
        spec = record.spec
        rows.append(
            {
                "invoiceNumber": spec.invoice_number,
                "client": record.client_id,
                "project": spec.project,
                "billingPeriod": spec.billing_period,
                "issueDate": spec.issue_date,
                "dueDate": spec.due_date,
                "paidDate": spec.paid_date,
                "status": record.status.lower(),
                "total": str(spec.totals.grand_total),
                "paidAmount": str(spec.totals.paid_amount),
                "balanceDue": str(spec.totals.balance_due),
                "path": str(record.path),
                "pdf": str(record.pdf_path),
            }
        )
    if args.json:
        print(json.dumps(rows, ensure_ascii=False))
    else:
        for invoice in rows:
            print("{invoiceNumber}  {client}  {status}  BDT {total}  Due {balanceDue}".format(**invoice))
    for error in library.errors:
        print(error, file=sys.stderr)
    return int(bool(library.errors))


def cmd_save(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice save", description="Save a JSON invoice from stdin and generate its PDF."
    )
    parser.add_argument("client", help="Existing client folder ID")
    parser.add_argument("--update", action="store_true", help="Replace a matching saved invoice")
    parser.add_argument(
        "--dry-run", action="store_true", help="Check input and render in memory without writing"
    )
    args = parser.parse_args(argv)
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise TypeError("Provide one invoice JSON object on stdin.")
    library = Library(default_workspace())
    original = library.lookup(args.client, data.get("invoiceNumber")) if args.update else None
    if args.dry_run:
        raw, spec = library.prepare_invoice(args.client, data, original)
        pdf = invoice_pdf(spec, library.issuer(raw.get("redacted", False)))
        print(
            json.dumps(
                {
                    "invoiceNumber": spec.invoice_number,
                    "total": str(spec.totals.grand_total),
                    "balanceDue": str(spec.totals.balance_due),
                    "pdfBytes": len(pdf),
                }
            )
        )
        return 0
    result = library.save_invoice(args.client, data, original)
    print(json.dumps({"path": str(result.path), "pdf": str(result.pdf_path)}))
    return 0


def cmd_client(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice client", description="Save a client profile from JSON on stdin."
    )
    parser.add_argument("client", help="Client folder ID")
    parser.add_argument("--update", action="store_true", help="Replace an existing profile")
    args = parser.parse_args(argv)
    profile = json.load(sys.stdin)
    if not isinstance(profile, dict):
        raise TypeError("Provide one client JSON object on stdin.")
    library = Library(default_workspace())
    library.save_client(args.client, dict(profile, id=args.client), create=not args.update)
    print(json.dumps({"client": args.client}))
    return 0


def cmd_change(argv: list[str]) -> int:
    action = argv[0]
    parser = argparse.ArgumentParser(prog=f"idsl-invoice {action}")
    parser.add_argument("client", help="Client folder ID")
    parser.add_argument("number", help="Existing invoice number")
    if action == "repeat":
        parser.add_argument("new_number", help="Unique number for next month's invoice")
    elif action == "pay":
        parser.add_argument(
            "--amount", required=True, help="Cumulative BDT received, including past payments"
        )
        parser.add_argument("--date", type=date.fromisoformat, help="Payment date (YYYY-MM-DD)")
    args = parser.parse_args(argv[1:])
    library = Library(default_workspace())
    record = library.lookup(args.client, args.number)
    if action == "show":
        print(json.dumps(record.raw, ensure_ascii=False))
        return 0
    if action == "repeat":
        raw = monthly_copy(record, args.new_number)
        result = library.save_invoice(args.client, raw)
    else:
        received = to_decimal(args.amount)
        totals = record.spec.totals
        if received <= 0 or received < totals.paid_amount or received > totals.grand_total:
            raise ValueError("Enter the cumulative amount paid, up to the invoice total.")
        paid = received == totals.grand_total
        raw = dict(record.raw, paid=paid, paidAmount=str(received))
        raw.pop("status", None)
        raw.pop("amountInWords", None)
        raw["paidDate"] = (
            display_date(args.date)
            if args.date
            else (record.spec.paid_date if received == totals.paid_amount else "")
        )
        if paid and is_default_note(record.spec.notes, record.spec.invoice_number):
            raw["notes"] = payment_note(record.spec.invoice_number, paid=True)
        result = library.save_invoice(args.client, raw, record)
    print(
        json.dumps(
            {
                "invoiceNumber": result.spec.invoice_number,
                "status": result.status.lower(),
                "balanceDue": str(result.spec.totals.balance_due),
                "pdf": str(result.pdf_path),
            }
        )
    )
    return 0


def cmd_build(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice",
        description=(
            "Generate A4 print-compatible BDT invoices on IDSL executive letterhead (ReportLab).\n"
            "Commands: list, show, client (JSON), save (JSON), pay, repeat, next-number, new (scaffold).\n"
            "Use idsl-invoice COMMAND --help for options."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "specs",
        nargs="*",
        help="Invoice directory or JSON spec path(s), e.g., outs/acme/INV-2026-0001 or acme/INV-2026-0001",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Build all local client invoices inside outs/ (outs/*/INV-*/invoice.json).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Build all public redacted demo invoices under examples/ (unpaid & paid).",
    )
    parser.add_argument(
        "--redacted",
        action="store_true",
        help="Use public issuer config only (redacts bank A/C and MFS number).",
    )
    parser.add_argument(
        "--private-config",
        type=Path,
        default=None,
        help="Explicit path to issuer.private.json (default: config/issuer.private.json).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Custom output PDF path (only valid when building a single invoice spec).",
    )
    args = parser.parse_args(argv)
    if (args.demo and args.all) or (args.specs and (args.demo or args.all)):
        raise ValueError("Choose an invoice path, --all or --demo.")

    outs_dir = get_outs_dir()
    targets = resolve_targets(args, outs_dir)
    if not targets:
        if args.all:
            print(f"No invoice specs found under {outs_dir}.", file=sys.stderr)
            return 1
        parser.print_help()
        return 1
    if args.output and len(targets) != 1:
        print("Error: --output can only be used with a single invoice spec.", file=sys.stderr)
        return 1

    for spec_path in targets:
        if not spec_path.exists():
            print(f"Error: Invoice spec not found: {spec_path}", file=sys.stderr)
            return 1
        if args.output and args.output.suffix.lower() != ".pdf":
            raise ValueError("Output must be a PDF filename.")
        source = spec_path.resolve()
        example = args.demo or in_examples(source)
        lock = workspace_lock(outs_dir) if not example and outs_dir.exists() else nullcontext()
        with lock:
            raw = read_object(source)
            spec = InvoiceSpec.from_file(source)
            default_pdf = source.parent / f"{spec.safe_filename}.pdf"
            pdf_path = args.output or default_pdf
            if in_examples(pdf_path) and (not example or pdf_path.resolve() != default_pdf):
                raise ValueError("Only matching public demo PDFs can be written under examples.")
            if pdf_path.resolve().is_relative_to(outs_dir) and pdf_path.resolve() != default_pdf:
                raise ValueError("Choose an export location outside the invoice workspace.")
            if not example and outs_dir.exists():
                owner = source.parent if invoice_source(source.parent) == source else None
                InvoiceNumbers.scan(outs_dir).require_available(spec.invoice_number, owner)
            issuer_cfg = load_issuer_config(
                include_private=not (args.redacted or example or raw.get("redacted")),
                public_config_path=PUBLIC_CONFIG_PATH if example else None,
                private_config_path=args.private_config,
            )
            data = invoice_pdf(spec, issuer_cfg)
            if read_object(source) != raw:
                raise ValueError("Invoice changed on disk. Run the command again.")
            write_files(pdf_path.parent, {pdf_path.name: data})
        rel = pdf_path.relative_to(REPO_ROOT) if pdf_path.is_relative_to(REPO_ROOT) else pdf_path
        print(
            f"Generated {rel}  ({spec.invoice_number} · {spec.client.name} · "
            f"BDT {spec.totals.balance_due:,.2f})"
        )

    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if raw_argv and raw_argv[0] in {"pay", "repeat", "show"}:
            return cmd_change(raw_argv)
        commands = {
            "client": cmd_client,
            "new": cmd_new,
            "list": cmd_list,
            "save": cmd_save,
            "next-number": cmd_next_number,
        }
        if raw_argv and raw_argv[0] in commands:
            return commands[raw_argv[0]](raw_argv[1:])
        return cmd_build(raw_argv)
    except DOCUMENT_ERRORS as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
