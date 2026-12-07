"""CLI entrypoint for generating and scaffolding A4 official IDSL client invoices."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from . import __version__
from .config import REPO_ROOT, get_outs_dir, load_issuer_config
from .renderer import render_invoice_pdf
from .schema import InvoiceSpec


def _resolve_spec_input(raw_arg: str, outs_dir: Path) -> Path:
    raw_path = Path(raw_arg)
    if raw_path.is_absolute():
        path = raw_path
    else:
        direct = REPO_ROOT / raw_path
        under_outs = outs_dir / raw_path
        path = direct if direct.exists() else (under_outs if under_outs.exists() else direct)

    if path.is_dir():
        for candidate in (path / "invoice.json", path / f"{path.name}.json"):
            if candidate.exists():
                return candidate
        return path / "invoice.json"
    return path


def resolve_targets(args: argparse.Namespace, outs_dir: Path) -> list[Path]:
    if args.all:
        found: set[Path] = set()
        if outs_dir.exists():
            for pattern in ("*/INV-*/invoice.json", "*/INV-*/INV-*.json"):
                for p in outs_dir.glob(pattern):
                    found.add(p)
        return sorted(found)
    if args.demo:
        return sorted((REPO_ROOT / "examples").glob("INV-*/invoice.json"))
    if args.specs:
        return [_resolve_spec_input(s, outs_dir) for s in args.specs]
    return []


def _format_display_date(d: date) -> str:
    return d.strftime("%d %b %Y")


def _slugify_segment(value: str, *, field: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-")
    if not cleaned:
        raise ValueError(f"Invalid {field}: {value!r}")
    return cleaned


def cmd_new(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice new",
        description="Scaffold a new per-invoice child directory under outs/<client>/<invoice_number>/.",
    )
    parser.add_argument("client", help="Client folder slug under outs/ (e.g., acme, northstar)")
    parser.add_argument("invoice_number", help="Invoice number / child folder name (e.g., INV-2026-0002)")
    parser.add_argument("--client-name", default="", help="Client display name (used if creating client.json)")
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
    inv_dir_name = _slugify_segment(inv_no, field="invoice number")

    client_dir = outs_dir / client_slug
    inv_dir = client_dir / inv_dir_name
    client_json_path = client_dir / "client.json"
    invoice_json_path = inv_dir / "invoice.json"

    if invoice_json_path.exists() and not args.force:
        raise FileExistsError(
            f"Invoice spec already exists: {invoice_json_path} (pass --force to overwrite)"
        )

    client_dir.mkdir(parents=True, exist_ok=True)
    inv_dir.mkdir(parents=True, exist_ok=True)

    created_client = False
    if not client_json_path.exists():
        client_template = {
            "id": client_slug,
            "name": args.client_name.strip() or client_slug.replace("-", " ").title(),
            "addressLines": ["Street Address", "Dhaka, Bangladesh"],
            "phone": "+880 1XXX-XXXXXX",
            "email": f"accounts@{client_slug}.com",
            "website": f"{client_slug}.com",
        }
        client_json_path.write_text(json.dumps(client_template, indent=2) + "\n", encoding="utf-8")
        created_client = True

    issuer_pub = load_issuer_config(include_private=False)
    whatsapp_phone = issuer_pub.get("contact", {}).get("phone", "+880 1521-359243")

    today = date.today()
    due = today + timedelta(days=args.due_days)
    terms = "Due on Receipt" if args.due_days == 0 else f"Net {args.due_days}"
    period_label = args.period.strip() or today.strftime("%B %Y")

    invoice_template = {
        "invoiceNumber": inv_no,
        "issueDate": _format_display_date(today),
        "dueDate": _format_display_date(due),
        "paymentTerms": terms,
        "paid": False,
        "paidDate": "",
        "billingPeriod": period_label,
        "project": args.project.strip() or "Software & Infrastructure Services",
        "items": [
            {
                "category": "Services",
                "title": f"Monthly Service Charge — {period_label}",
                "description": "Replace with exact deliverables or hosting particulars.",
                "period": period_label,
                "quantity": 1,
                "unitPrice": 0.00,
            }
        ],
        "discount": 0.00,
        "vatPercent": 0.0,
        "notes": (
            f"Please include Invoice {inv_no} as your transfer reference and share payment "
            f"confirmation via WhatsApp ({whatsapp_phone}) or email."
        ),
    }
    invoice_json_path.write_text(json.dumps(invoice_template, indent=2) + "\n", encoding="utf-8")

    if created_client:
        print(f"Created client profile: {client_json_path}")
    print(f"Created invoice spec:   {invoice_json_path}")
    print(f"Next step: edit {invoice_json_path.name}, then run: uv run idsl-invoice {client_slug}/{inv_dir_name}")
    return 0


def cmd_build(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="idsl-invoice",
        description=(
            "Generate A4 print-compatible BDT invoices on IDSL executive letterhead (ReportLab).\n"
            "Tip: run 'idsl-invoice new <client> <INV-YYYY-XXXX>' to scaffold a new invoice."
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

    include_private = not (args.redacted or args.demo)
    issuer_cfg = load_issuer_config(
        include_private=include_private,
        private_config_path=args.private_config,
    )

    for spec_path in targets:
        if not spec_path.exists():
            print(f"Error: Invoice spec not found: {spec_path}", file=sys.stderr)
            return 1
        spec = InvoiceSpec.from_file(spec_path)
        pdf_path = args.output if args.output else (spec_path.parent / f"{spec.safe_filename}.pdf")
        render_invoice_pdf(spec, issuer_cfg, pdf_path)
        rel = pdf_path.relative_to(REPO_ROOT) if pdf_path.is_relative_to(REPO_ROOT) else pdf_path
        print(
            f"Generated {rel}  ({spec.invoice_number} · {spec.client.name} · "
            f"BDT {spec.totals.balance_due:,.2f})"
        )

    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if raw_argv and raw_argv[0] == "new":
            return cmd_new(raw_argv[1:])
        return cmd_build(raw_argv)
    except (FileNotFoundError, FileExistsError, ValueError, TypeError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
