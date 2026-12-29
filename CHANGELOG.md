# Change log

## 2.0.0 (unreleased)

### Desktop

- Added a native Qt dashboard, invoice browser, client directory and private cost report. The sidebar keeps all four views in one window.
- Added list, grid and chart views, date and amount filters, saved preferences and five light and dark themes.
- Added invoice editing, an A4 preview, monthly repeats, payment recording, individual and batch printing, exports and a WhatsApp handoff.
- Added the IDSL application icon and optional Linux app menu registration.

### Billing and automation

- Kept existing invoice folders and the A4 design. The original CLI command remains available alongside the desktop app.
- Added JSON commands, cumulative payments, cross-client invoice number checks and conflict detection during saves.
- Added a separate private expense ledger with billed profit, collected profit and cost coverage.
- Preserved partial payment dates, custom payment notes and partial service periods during edits and repeats.
- Added checks for mismatched PDFs, changed recipients, stale issuer settings and private fields in client data. Public examples use redacted issuer details.

### Upgrading

Back up your workspace. Use `uv sync --locked` from the checkout, then run `uv run idsl-invoices`. Select the directory containing your existing `outs/` and `config/` folders. No bulk conversion is required. Use [the setup guide](docs/getting-started.md) to verify the workspace and [the CLI guide](docs/automation.md) to update integrations.
