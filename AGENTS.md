# Repository Guidelines

## Scope and structure

Work inside `client-invoices/`. Keep its Git history and workspace independent of sibling repositories. IDSL Invoices is a Qt desktop application with a separate headless CLI.

- `src/idsl_invoices/desktop/` contains the dashboard, invoice browser, client directory, private report, editor and PDF preview.
- `cli.py` exposes automation commands. Share rules through `billing.py`, `query.py`, `schema.py` and `currency.py`. Use `library.py` and `storage.py` for workspace changes.
- `src/idsl_invoices/pdf/` builds A4 invoices with ReportLab. `assets/` contains fonts, IDSL artwork and local Lucide SVGs.
- `tests/` contains pytest coverage. `examples/` and `docs/images/` use fictional data. See [development](docs/development.md) for the module map.

## Commands

Run from the repository root with Python 3.11 through 3.14 and uv.

- `uv sync --locked` installs the locked environment.
- `uv run idsl-invoices` launches the desktop app.
- `uv run idsl-invoice --help` lists CLI options.
- `uv run ruff check src tests tools` checks Python code.
- `uv run python tools/check_release.py` checks publication files and guide links.
- `uv run pytest -v` runs the full suite.

## Coding and testing

Use four spaces, type hints, Ruff formatting and a 110-character line limit. Use `snake_case` for functions, `PascalCase` for classes and existing camelCase invoice keys. Keep monetary calculations in `Decimal`. Preserve the current PDF design and compatibility with saved invoices.

Use `numbering.py` for unique invoice numbers across clients. Recheck the number under the workspace lock before writing.

Name tests `test_*.py` and functions `test_*`. Use `tmp_path` and fictional clients for writes. Exercise shared changes through both interfaces. Check list, grid and chart behavior for browser changes. Reconcile chart amounts with filtered invoice totals. For PDF layout work, run `uv run idsl-invoice --demo` and inspect both public PDFs.

## Privacy and contributions

Keep IDSL expenses in `outs/idsl-costs.private.json` and private searches in `profit_query.py`. Never include costs or profit in client files, CLI responses, print jobs or filtered exports. The private workspace backup includes this ledger. Test printing with a temporary PDF destination. Mock the clipboard and URL launcher for WhatsApp tests.

Keep `outs/`, `config/issuer.private.json`, backups, exports and live screenshots private. Before committing or pushing, scan staged files and outgoing history for secrets without printing values. Use SSH GitHub remotes and target `master`.

Write short, descriptive commit subjects. In pull requests, summarize the user-visible change, link relevant issues, report tests and platforms checked, and attach fictional screenshots or redacted previews for visual changes.
