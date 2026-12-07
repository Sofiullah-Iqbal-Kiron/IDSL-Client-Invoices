<p align="center">
  <img src="./assets/logos/idsl-horizontal-tagline-color.svg" alt="Isaac Digital Solution Lab (IDSL)" height="72">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/PDF%20Engine-ReportLab%20Platypus-0E2148?style=for-the-badge" alt="ReportLab">
  <img src="https://img.shields.io/badge/Paper%20Format-ISO%20A4%20Print--Ready-18A4E0?style=for-the-badge" alt="ISO A4">
  <img src="https://img.shields.io/badge/Currency-BDT%20%2B%20In--Words-FF7A1C?style=for-the-badge" alt="BDT">
  <img src="https://img.shields.io/badge/Python-3.11%2B%20%C2%B7%20uv-475569?style=for-the-badge" alt="Python uv">
  <img src="https://img.shields.io/badge/License-MIT-0F766E?style=for-the-badge" alt="MIT License">
</p>

# IDSL Client Invoices

Reusable, print-compatible **ISO A4 vector PDF invoice generator** for **Isaac Digital Solution Lab (IDSL)** — *“let’s fix your issues together.”*

Built with Python, [`uv`](https://docs.astral.sh/uv/), and **ReportLab Platypus**, this repository generates consistent, executive-grade **BDT** invoices for any client engagement — from a single monthly cloud bill to multi-page, multi-service software engineering retainers, including automatic **Paid Receipt** seal switching.

---

## Previews (Redacted Public Demos)

Generated directly from [`examples/`](./examples/) via `uv run idsl-invoice --demo`:

### 1. Unpaid Multi-Service Invoice ([`INV-2026-DEMO.pdf`](./examples/INV-2026-DEMO/INV-2026-DEMO.pdf))

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Page 1 — Executive Masthead &amp; Multi-Service Ledger</strong><br><br>
      <img src="./examples/INV-2026-DEMO/preview-page-1.png" alt="IDSL Unpaid Invoice Preview Page 1" width="100%">
    </td>
    <td width="50%" align="center">
      <strong>Page 2 — Continuation Header, Totals, Payment &amp; Official Seal</strong><br><br>
      <img src="./examples/INV-2026-DEMO/preview-page-2.png" alt="IDSL Unpaid Invoice Preview Page 2" width="100%">
    </td>
  </tr>
</table>

### 2. Paid Receipt Variant ([`INV-2026-DEMO-PAID.pdf`](./examples/INV-2026-DEMO-PAID/INV-2026-DEMO-PAID.pdf))

Flip `"paid": true` (and optional `"paidDate"`) in `invoice.json` to replace the official navy seal with the pure-vector emerald **`PAID`** seal and switch the summary bar to **`TOTAL PAID`**:

<p align="center">
  <img src="./examples/INV-2026-DEMO-PAID/preview-page-1.png" alt="IDSL Paid Invoice Preview" width="60%">
</p>

---

## Key Features

- **Pure-Vector A4 Print Compatibility:** Exact ISO A4 (`210mm × 297mm` / `595.28 × 841.89 pt`) generated natively with ReportLab — zero browser or headless Chrome dependencies.
- **Consistent IDSL Brand Identity:** Compact Deep Navy (`#0E2148`) executive masthead with subtle orbital arc texture, tagline horizontal vector logo, Cyan-Sky (`#18A4E0`) + Warm Orange (`#FF7A1C`) precision divider, bundled static **Manrope** (`400`–`800`) + **Noto Sans Mono** tabular numerals, pure-vector centered symbol watermark, and official navy rubber stamp.
- **Automatic Paid Seal Mode:** Flip `"paid": true` (and optional `"paidDate"`) in `invoice.json` to automatically swap the official navy seal for a pure-vector emerald **`PAID`** official IDSL rubber stamp and update the summary to **`TOTAL PAID`**.
- **Multi-Service & Multi-Page Ready:** Supports single-line server bills or 20+ items grouped into service sections (`section`, `category`, `description`, bulleted `details`, `period`), with repeating ledger headers, continuation mastheads, `Page X of Y` footers, and dynamic bottom-padding for multi-line Terms & Payment Notes.
- **Always BDT + Official Amount in Words:** Decimal-exact BDT math (`subtotal`, flat or percentage `discount`, `vatPercent`, optional `paidAmount` / `Balance Due`) with automatic official wording (e.g., *`BDT Two Thousand Eight Hundred Eighty-Two Only`*).
- **Strict Public-Repo Privacy Model:** Local bank/MFS details (`config/issuer.private.json`) and real client folders (`outs/`) are strictly `.gitignore`d and enforced in GitHub Actions CI.

---

## Quick Start (`uv`)

### 1. Create the Local Virtual Environment

```bash
uv sync
```

### 2. Build the Public Redacted Demo Invoices

```bash
uv run idsl-invoice --demo
```

This renders both [`examples/INV-2026-DEMO/INV-2026-DEMO.pdf`](./examples/INV-2026-DEMO/INV-2026-DEMO.pdf) (unpaid multi-service) and [`examples/INV-2026-DEMO-PAID/INV-2026-DEMO-PAID.pdf`](./examples/INV-2026-DEMO-PAID/INV-2026-DEMO-PAID.pdf) (paid receipt) using [`config/issuer.public.json`](./config/issuer.public.json) without needing private banking details.

### 3. Configure Local Private Payment Details (Local Only — Gitignored)

Copy the template and fill in your real bank account, routing number, and MFS number:

```bash
cp config/issuer.private.example.json config/issuer.private.json
```

> **Note:** `config/issuer.private.json` is listed in [`.gitignore`](./.gitignore) and will never be committed.

### 4. Scaffold & Generate Client Invoices

All real client folders live inside `outs/` (gitignored), with one directory per client (`outs/<client>/client.json`) and **one child directory per invoice** (`outs/<client>/INV-YYYY-XXXX/`) holding `invoice.json`, the generated PDF, and any supporting receipts for that bill:

```bash
# Scaffold a new client & invoice directory (creates client.json if missing)
uv run idsl-invoice new acme INV-2026-0002 --project "Cloud Hosting" --period "December 2026"

# Generate PDF (accepts full path, shorthand relative to outs/, or explicit JSON path)
uv run idsl-invoice outs/acme/INV-2026-0001
uv run idsl-invoice acme/INV-2026-0001
uv run idsl-invoice outs/acme/INV-2026-0001/invoice.json

# Custom output path
uv run idsl-invoice acme/INV-2026-0001 -o /tmp/Acme-Nov-2026.pdf

# Rebuild all local client invoices under outs/
uv run idsl-invoice --all

# Build any invoice in redacted mode (no Bank / MFS numbers)
uv run idsl-invoice acme/INV-2026-0001 --redacted
```

### Portable Environment Overrides

To reuse this generator with another company profile or store `outs/` in synced cloud storage:

| Environment Variable | Purpose |
|---|---|
| `IDSL_OUTS_DIR` | Override default `./outs` directory for real client folders |
| `IDSL_ISSUER_PUBLIC_CONFIG` | Override default `./config/issuer.public.json` |
| `IDSL_ISSUER_PRIVATE_CONFIG` | Override default `./config/issuer.private.json` |

---

## Repository Structure

```text
client-invoices/
├── .github/workflows/ci.yml          # Automated Ruff lint, pytest, demo build & privacy guard
├── assets/
│   ├── fonts/                        # Static Manrope (400–800) & Noto Sans Mono TTFs (OFL)
│   └── logos/                        # IDSL vector SVGs & high-DPI official navy rubber stamp
├── config/
│   ├── issuer.public.json            # Public IDSL brand, contact & signatory metadata
│   ├── issuer.private.example.json   # Safe template for local Bank / MFS fields
│   └── issuer.private.json           # [GITIGNORED] Local private bank & MFS details
├── examples/
│   ├── client.json                   # Fictional demo client profile
│   ├── INV-2026-DEMO/
│   │   ├── invoice.json              # Multi-service unpaid demo invoice spec
│   │   ├── INV-2026-DEMO.pdf         # Redacted public demo PDF (2 pages)
│   │   └── preview-page-*.png        # Rendered previews for this README
│   └── INV-2026-DEMO-PAID/
│       ├── invoice.json              # Paid receipt demo spec (`paid: true`)
│       ├── INV-2026-DEMO-PAID.pdf    # Redacted paid demo PDF (1 page)
│       └── preview-page-1.png        # Rendered preview for this README
├── src/
│   ├── cli.py                        # `idsl-invoice` CLI (`build` & `new` scaffolding)
│   ├── config.py                     # Public/private issuer config & env loader
│   ├── currency.py                   # Decimal BDT formatter & amount-in-words engine
│   ├── renderer.py                   # ReportLab Platypus A4 Executive Navy Masthead renderer
│   └── schema.py                     # Validated Client & Invoice models + totals math
├── tests/                            # Pytest suite (currency, schema, CLI & A4 PDF geometry)
├── outs/                             # [GITIGNORED] All real client billing folders
│   ├── acme/
│   │   ├── client.json
│   │   └── INV-2026-0001/
│   │       ├── invoice.json
│   │       └── INV-2026-0001.pdf
│   └── northstar/
├── LICENSE                           # MIT License
├── pyproject.toml
├── uv.lock
└── .gitignore
```

---

## Invoice JSON Schema

### `client.json` (placed inside `outs/<client>/client.json`)

```json
{
  "id": "acme",
  "name": "Acme Logistics Ltd.",
  "attention": "Accounts & Finance",
  "addressLines": [
    "House 24, Road 11, Banani",
    "Dhaka 1213, Bangladesh"
  ],
  "phone": "+880 1700-000000",
  "email": "accounts@acme.com.bd",
  "website": "acme.com.bd"
}
```

### `invoice.json` (placed inside `outs/<client>/INV-YYYY-XXXX/invoice.json`)

```json
{
  "invoiceNumber": "INV-2026-0001",
  "issueDate": "07 Dec 2026",
  "dueDate": "14 Dec 2026",
  "paymentTerms": "Net 7",
  "paid": false,
  "paidDate": "",
  "billingPeriod": "November 2026",
  "project": "Production Server & Cloud Hosting",
  "poNumber": "",
  "items": [
    {
      "section": "01 · Cloud Infrastructure",
      "category": "Cloud Hosting",
      "title": "Server & Cloud Infrastructure — November 2026",
      "description": "Monthly production server, managed DB, and object storage charges.",
      "details": [
        "Optional bullet line 1",
        "Optional bullet line 2"
      ],
      "period": "Nov 2026",
      "quantity": 1,
      "unitPrice": 2882.00
    }
  ],
  "discount": 0.00,
  "discountPercent": 0.0,
  "vatPercent": 0.0,
  "paidAmount": 0.00,
  "notes": "Please reference the invoice number on payment."
}
```

- Set `"paid": true` (and optional `"paidDate": "10 Dec 2026"`) to replace the official navy seal with the emerald **`PAID`** seal and switch the summary bar to **`TOTAL PAID`**.
- `section`, `category`, `details`, `poNumber`, `discount`, `discountPercent`, `discountAfterVat`, `vatPercent`, `paidAmount`, `paidDate`, and `amountInWords` are all optional.

---

## Development & Verification

```bash
uv run ruff check src tests
uv run pytest -v
```

---

## Privacy & Public GitHub Safety

Before pushing to a public GitHub repository, verify with `git status` that none of the following are staged:

- `config/issuer.private.json` (contains bank account, routing number, and MFS number)
- Real client billing directory (`outs/`, containing all per-client profiles, specs, and receipts)
- Generated client PDFs (all `*.pdf` files are ignored by default except redacted demos under `examples/`)

---

## License & Attribution

- Generator source code: [MIT License](./LICENSE) — © 2026 **Isaac Digital Solution Lab (IDSL)**.
- Typography: **Manrope** & **Noto Sans Mono** licensed under the SIL Open Font License 1.1 ([`assets/fonts/OFL.txt`](./assets/fonts/OFL.txt)).
- Brand marks & official seal: © 2026 **Isaac Digital Solution Lab (IDSL)**.
