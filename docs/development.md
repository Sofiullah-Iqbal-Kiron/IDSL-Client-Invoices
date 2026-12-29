# Development and packaging

## Environment

Run from the repository root with [uv](https://docs.astral.sh/uv/) and Python 3.11 through 3.14. Python 3.13 is used by CI. The lockfile includes Qt 6.12 wheels for Windows x64 and ARM64, macOS 14 or newer, and Linux x86-64 and ARM64. Linux wheels require glibc 2.34 or newer on x86-64 and 2.39 or newer on ARM64.

```sh
uv sync --locked
uv run idsl-invoices
uv run idsl-invoice --help
```

On Ubuntu, Qt uses Wayland when available. For an X11 session with missing XCB libraries, install the desktop dependencies.

```sh
sudo apt install libegl1 libgl1 libxkbcommon0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0
```

## Code map

All Python application code lives in `src/idsl_invoices/`.

| Module | Responsibility |
| --- | --- |
| `desktop/app.py` | Startup, navigation, workspace switching and editor lifetime |
| `desktop/dashboard.py`, `desktop/dashboard_widgets.py` | Shared home filters, payment status, client rankings and invoice queue |
| `desktop/browser.py`, `register_model.py`, `invoice_views.py` | Invoice actions, filtered model, list and grid |
| `desktop/clients.py`, `forms.py`, `editor.py`, `preview.py` | Client directory, data entry, background rendering and PDF viewing |
| `desktop/ui.py`, `inputs.py`, `checkbox.py`, `date_picker.py` | Reusable Qt controls, field validation and local Lucide icons |
| `desktop/menus.py`, `desktop/feedback.py` | Keyboard-accessible actions, alerts and dismissible notices |
| `desktop/printing.py`, `desktop/documents.py` | Batch selection, shared PDF validation and single-job printing |
| `contacts.py`, `desktop/whatsapp.py` | Normalize recipient numbers, check PDF identity and prepare local files for WhatsApp |
| `costs.py`, `profit_query.py`, `desktop/costs.py` | Expense items, private searches, grouping, subtotals and cost editing |
| `analytics.py`, `desktop/billing_charts.py` | Issue periods, client groups, invoice balances and collection rates |
| `desktop/chart_panel.py`, `desktop/chart_plot.py` | Shared chart controls, Qt drawing, keyboard selection and invoice navigation |
| `desktop/profit_charts.py` | Private profit, margin and expense coverage series |
| `desktop/theme.py`, `stylesheet.py`, `appearance.py` | Color roles, Qt styling and live appearance settings |
| `desktop/brand.py`, `desktop/launcher.py` | IDSL artwork, application icon, fonts and per-user Linux launcher |
| `cli.py` | Headless commands and JSON input/output |
| `schema.py`, `currency.py`, `billing.py` | Validation, decimal arithmetic, dates and recurring invoices |
| `numbering.py` | Workspace-wide number checks and annual sequence suggestions |
| `query.py` | Shared search, range filters and sort keys |
| `config.py`, `library.py`, `storage.py` | Settings, workspace records, locks, staged writes and ZIP exports |
| `pdf/` | ReportLab styles, brand artwork, content sections and A4 document assembly |

Keep business rules in shared modules. Use the same `invoice_pdf()` function for preview and output. The editor debounces rendering and ignores stale results. GUI updates run on the main Qt thread.

Store appearance preferences in Qt's per-user settings. Keep theme colors out of the PDF renderer. The preview composites the original page on white. Run `uv run pytest tests/test_appearance.py` when changing themes, brand assets or date and checkbox controls.

## Local records

```text
workspace/
  config/issuer.private.json
  outs/studio/
    client.json
    INV-2027-0001/
      invoice.json
      INV-2027-0001.pdf
```

The reader also supports a JSON file named after the invoice folder and an invoice-specific `client.json`. Inline client fields override the resolved client profile. App builds include public issuer defaults, logos, fonts and icons. Keep workspace data separate from `build/` and `dist/` because packaging replaces those outputs.

## Verification

```sh
uv run python tools/check_release.py
uv run ruff check src tests tools desktop.pyw console.py invoices.spec
uv run ruff format --check src tests tools desktop.pyw console.py invoices.spec
uv run pytest -v
```

Tests use temporary records and Qt's offscreen platform. For PDF changes, generate and inspect both public demos. Test multi-page layouts, partial payments, discounts, notes and the paid seal. For UI changes, check keyboard navigation, compact windows, both views and filtered exports. Use fictional data for screenshots.

Run `uv run pytest tests/test_costs_and_printing.py` for the private ledger and printing. Tests send jobs to a temporary PDF. Keep private amounts out of `InvoiceSpec` and all client exports. Move ledger keys under the workspace lock when an invoice folder changes. Only a full private backup should contain the ledger.

Run `uv run pytest tests/test_dashboard.py tests/test_billing_charts.py tests/test_profit_charts.py` for home filters, privacy, navigation, partial payments, overdue balances, margins, missing costs and period comparisons. Use `analytics.group_records` for client and calendar comparisons. Keep calculations in `Decimal` until converting to screen coordinates. Use the same overdue rule as the register. Client-facing charts must remain independent of the private ledger.

Run `uv run pytest tests/test_whatsapp.py` to verify recipient selection, PDF identity and stale-file checks. Mock the URL launcher and clipboard. Only the recipient's international digits belong in the chat URL. Keep private field selectors in `profit_query.py` so public invoice searches cannot expose expenses.

## Native builds

Build on each target OS. The GitHub Actions matrix checks Linux, Windows and macOS, runs tests and packages the launchers. See [the release checklist](releasing.md) before sharing a build.

```sh
uv sync --locked --group bundle
uv run --no-sync pyinstaller --noconfirm invoices.spec
uv build
uv run --no-sync python tools/check_release.py --dist dist
```

PyInstaller places **IDSL Invoices** and **idsl-invoice** in `dist/IDSL Invoices/`. Windows adds `.exe`. Keep the shared `_internal` directory with the executables. On macOS, the GUI bundle is `dist/IDSL Invoices.app`. These local builds do not include release signing or notarization. `uv build` additionally produces the Python wheel and source archive.

Run the bundled CLI with `--redacted examples/INV-2026-DEMO -o build/check.pdf` from the checkout. Inspect the package contents for private records before sharing. Local backups and client exports must stay outside release artifacts.
