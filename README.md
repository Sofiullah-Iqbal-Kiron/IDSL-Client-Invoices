# IDSL Invoices

Create, collect and review BDT invoices for Isaac Digital Solution Lab. The PySide6 desktop app and headless CLI use the same client folders, invoice numbers, payment calculations and A4 PDF renderer.

## Download v2.0.0

Each download includes the **desktop app (GUI)** and the **command-line tool (CLI)**. Both run without a separate Python or uv installation.

| Platform | Direct download | Installation |
| --- | --- | --- |
| Windows x64 | [Download ZIP](https://github.com/Sofiullah-Iqbal-Kiron/IDSL-Client-Invoices/releases/download/v2.0.0/IDSL-Invoices-v2.0.0-Windows-X64.zip) | [Windows instructions](#windows) |
| macOS on Apple silicon | [Download TAR.GZ](https://github.com/Sofiullah-Iqbal-Kiron/IDSL-Client-Invoices/releases/download/v2.0.0/IDSL-Invoices-v2.0.0-macOS-ARM64.tar.gz) | [macOS instructions](#macos) |
| Linux x86-64 | [Download TAR.GZ](https://github.com/Sofiullah-Iqbal-Kiron/IDSL-Client-Invoices/releases/download/v2.0.0/IDSL-Invoices-v2.0.0-Linux-X64.tar.gz) | [Linux instructions](#linux) |

See the [release notes](https://github.com/Sofiullah-Iqbal-Kiron/IDSL-Client-Invoices/releases/tag/v2.0.0) and [SHA-256 checksums](https://github.com/Sofiullah-Iqbal-Kiron/IDSL-Client-Invoices/releases/download/v2.0.0/SHA256SUMS). These builds have no publisher signature or Apple notarization.

![IDSL dashboard with fictional client records](docs/images/dashboard.png)

## Install the GUI and CLI

Extract the whole archive. Keep the launchers and their `_internal` folder together, even if you use only the CLI. Back up your existing workspace before upgrading.

### Windows

Right-click the ZIP, choose **Extract All**, then open the extracted **IDSL Invoices** folder.

- **GUI**. Double-click `IDSL Invoices.exe`.
- **CLI**. Open PowerShell in that same folder and run the following command.

```powershell
.\idsl-invoice.exe --help
```

### macOS

Open Terminal in the folder containing the downloaded archive. These commands install both components under your user account and check the CLI.

```sh
mkdir -p "$HOME/Applications"
tar -xzf IDSL-Invoices-v2.0.0-macOS-ARM64.tar.gz -C "$HOME/Applications"
"$HOME/Applications/IDSL Invoices/idsl-invoice" --help
```

For the **GUI**, open `~/Applications/IDSL Invoices.app` in Finder. The separate `~/Applications/IDSL Invoices/` folder contains the **CLI** and its runtime.

### Linux

Open a terminal in the download folder. Extract both components and check the CLI.

```sh
mkdir -p "$HOME/.local/opt"
tar -xzf IDSL-Invoices-v2.0.0-Linux-X64.tar.gz -C "$HOME/.local/opt"
"$HOME/.local/opt/IDSL Invoices/idsl-invoice" --help
```

Launch the **GUI** with the following command. On Ubuntu, choose **Settings > Appearance > Add to app menu** to register the IDSL launcher.

```sh
"$HOME/.local/opt/IDSL Invoices/IDSL Invoices"
```

If the GUI reports missing Qt libraries, see the [Linux dependencies](docs/development.md#environment).

### Run from source

Install [uv](https://docs.astral.sh/uv/), then run these commands in the repository root. The project supports Python 3.11 through 3.14. The singular command starts the CLI and the plural command opens the GUI.

```sh
uv sync --locked
uv run idsl-invoice --help
uv run idsl-invoices
```

Start with the [first invoice walkthrough](docs/getting-started.md). To inspect the output without setting up a workspace, open the fictional [unpaid invoice](examples/INV-2026-DEMO/INV-2026-DEMO.pdf) or [paid receipt](examples/INV-2026-DEMO-PAID/INV-2026-DEMO-PAID.pdf).

## Find the right view

| View | What you can do |
| --- | --- |
| [Dashboard](docs/desktop.md#dashboard) | Review billed, collected, outstanding and overdue balances. Compare clients, months, quarters and years. Click a chart to inspect the invoices behind a figure. |
| [Invoices](docs/desktop.md#browse-and-search) | Search [cards](docs/images/invoices.png) or a sortable list, edit older records, repeat monthly bills and record payments. |
| [Clients](docs/desktop.md#analyze-invoices-and-clients) | Manage contact details, compare collection rates and open a client's billing history. |
| [Costs & profit](docs/desktop.md#track-private-idsl-costs) | Record expenses and compare [billed and collected profit](docs/images/dashboard-profit.png). Missing costs stay pending. |

Choose from five [light and dark themes](docs/images/graphite.png). PDF previews retain the original paper colors. [Print a batch](docs/desktop.md#print-one-or-more-invoices), export selected results or [prepare a saved PDF for WhatsApp](docs/desktop.md#share-an-invoice-on-whatsapp). You review and send the attachment yourself.

## Protect your workspace

The checkout uses `outs/` and `config/issuer.private.json` by default. A standalone installation can use a different data folder. Choose **Settings > Browse** to select a workspace. Back up existing records before moving or upgrading them.

- **Hide costs** removes internal figures from the dashboard. The private report remains accessible.
- Expenses stay in `outs/idsl-costs.private.json`. The app excludes them from invoice JSON, client PDFs, printed pages, CSV reports and filtered PDF archives.
- Full workspace backups contain private data and are unencrypted. Keep them off GitHub. A redacted invoice still includes the client and billed amounts.

See [data handling and reporting issues](SECURITY.md).

## Automate and contribute

These examples use a source checkout. For a downloaded build, replace `uv run idsl-invoice` with the CLI path shown for your platform.

```sh
uv run idsl-invoice --help
uv run idsl-invoice list --status overdue --json
uv run idsl-invoice next-number
```

The CLI works without a display. Use an explicit `IDSL_WORKSPACE` for unattended jobs. See the [automation guide](docs/automation.md) for JSON examples, payment semantics and exit codes.

- [Desktop guide](docs/desktop.md) covers billing, analysis, printing and recovery.
- [Development guide](docs/development.md) explains the code, tests and platform builds.
- [Contributor guide](AGENTS.md) and [release checklist](docs/releasing.md) cover proposed changes and publication.
- [Change log](CHANGELOG.md) lists the changes since the original CLI.

## License and assets

The source code uses the [MIT license](LICENSE). IDSL owns its brand marks and official seal. The bundled fonts include the [SIL Open Font License](assets/fonts/OFL.txt). [Lucide icons](https://lucide.dev/icons/) include their [license and attribution](assets/icons/LICENSE).
