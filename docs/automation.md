# Headless invoicing

Use `idsl-invoice` for automation and `idsl-invoices` to launch the desktop app. In a source checkout, prefix commands with `uv run`. The bundled `idsl-invoice` executable works without a display. It uses Qt Core for workspace preferences and file locking.

## Choose the workspace

Set `IDSL_WORKSPACE` to the absolute workspace folder for unattended use. Otherwise the command uses the workspace selected in the desktop app or its default location. Direct overrides take precedence over the workspace.

| Variable | Purpose |
| --- | --- |
| `IDSL_OUTS_DIR` | Directory containing client folders |
| `IDSL_ISSUER_PRIVATE_CONFIG` | Local company and payment overrides |
| `IDSL_ISSUER_PUBLIC_CONFIG` | Public base configuration |

Keep private files outside source control. JSON responses include paths and may contain client data. Avoid sending them to shared logs.

## Read and search

```sh
idsl-invoice list --json
idsl-invoice list --client studio --status partial --json
idsl-invoice list --search 'item:server -status:paid' --sort balance --json
idsl-invoice list --date-field due --from 2027-01-01 --to 2027-01-31 --amount-field balance --min 1 --json
idsl-invoice show studio INV-2027-0001
```

`list --json` returns an array. Each row includes `invoiceNumber`, `client`, `project`, `billingPeriod`, dates, `status`, `total`, `paidAmount`, `balanceDue`, `path` and `pdf`. Monetary totals are decimal strings in BDT. `show` returns the saved invoice JSON.

- Use the [desktop search syntax](desktop.md#browse-and-search) with `--search`. Status choices are `unpaid`, `partial`, `paid` and `overdue`.
- Choose `issued`, `due` or `paid` for `--date-field`. Use `total`, `balance` or `received` for `--amount-field`. Both ranges are inclusive.
- Sort by any date or amount field, `invoice`, `client` or `status`. Default order is newest issue date first. Add `--ascending` to reverse direction.

## Create and update

Run `idsl-invoice next-number --year 2027` to print the next available number. This is a suggestion. All clients share the sequence. Saves and scaffolds check for conflicts under a workspace lock. On collision, request a new number and retry the creation. Case differences, sequence padding and identical sanitized filenames cannot bypass this check. Use `--update` only to revise the same invoice.

The following shell examples assume a disposable workspace and two UTF-8 files. Save the client as `studio.json`.

```json
{
  "name": "Example Studio",
  "addressLines": ["Dhaka, Bangladesh"],
  "email": "billing@example.com"
}
```

Save the invoice as `bill.json`.

```json
{
  "invoiceNumber": "INV-2027-0001",
  "issueDate": "01 Jan 2027",
  "dueDate": "07 Jan 2027",
  "paymentTerms": "Net 6",
  "billingPeriod": "December 2026",
  "project": "Hosting",
  "items": [
    {
      "title": "Managed server",
      "period": "Dec 2026",
      "quantity": 1,
      "unitPrice": "2500.00"
    }
  ],
  "vatPercent": "15",
  "discountAfterVat": true,
  "matchVat": true,
  "paid": false
}
```

```sh
idsl-invoice client studio < studio.json
idsl-invoice save studio --dry-run < bill.json
idsl-invoice save studio < bill.json
idsl-invoice pay studio INV-2027-0001 --amount 500
idsl-invoice pay studio INV-2027-0001 --amount 2500 --date 2027-01-05
idsl-invoice repeat studio INV-2027-0001 INV-2027-0002
```

- `client` and `save` read one JSON object from standard input. Existing records require `--update`. Supply the complete document. `save --dry-run` validates and renders in memory.
- `pay --amount` is cumulative. Pass `--date` for a partial or full payment. Increasing the amount without a date clears the previous payment date. Full payment creates a receipt and updates the standard note. Custom notes remain intact.
- `repeat` creates the next monthly invoice and PDF immediately. Use a billing period like `December 2026`. English ranges such as `01 Dec - 15 Dec 2026` advance to the same part of the new month. End-of-month ranges follow the new month's length. Review unusual dates in the desktop editor before saving.
- For a template instead, `idsl-invoice new studio INV-2027-0003 --due-days 6` scaffolds an editable JSON file.

Client fields include `name`, `attention`, `addressLines`, `phone`, `email`, `website` and `taxId`. Invoice items support `title`, `section`, `category`, `description`, `details` (a string array), `period` or `unit`, `quantity` and `unitPrice`. Optional invoice fields include `poNumber`, `notes`, `paidAmount`, `paidDate`, `discountLabel`, `amountInWords` and `redacted`. Use one discount method per invoice, either `discount`, `discountPercent` or `matchVat`. Supply decimal strings for precision.

## Build PDFs

```sh
idsl-invoice studio/INV-2027-0001
idsl-invoice studio/INV-2027-0001 --redacted -o preview.pdf
idsl-invoice --all
```

A path can point to an invoice folder or JSON file. Regular direct builds require private issuer settings unless the invoice is redacted. `--private-config PATH` overrides the private path. `--all` rebuilds saved PDFs in place. Back up the workspace first. Each invoice is written separately, so a later failure can leave earlier PDFs updated.

`--redacted` uses public issuer settings and preserves client information. With no `-o`, the output replaces the invoice's saved PDF. Choose a separate path outside `outs/` for a preview. Use `--demo` in a source checkout to rebuild both public examples. Direct example builds also use the bundled public issuer.

Keep cost items, expense totals, profit and margins in the desktop app's private ledger. Invoice and client JSON reject reserved internal fields. Use only fictional names and amounts in shared examples.

Check the exit status before consuming output. Success returns 0, document errors return 1, and invalid command syntax returns 2. Diagnostics go to standard error. A listing with unreadable records returns the readable subset and exits with 1.
