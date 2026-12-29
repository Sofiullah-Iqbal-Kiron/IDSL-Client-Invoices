# GitHub release checklist

Use a clean checkout of the intended revision on each target platform. Keep the production workspace separate from the release checkout. Test with fictional clients and the shipped public issuer.

## 1. Review the proposed source

- Compare the working tree and staged diff with `master`. Include new files in the review. Check the package version in `pyproject.toml` and `src/idsl_invoices/__init__.py` against the [change log](../CHANGELOG.md).
- Run the checks below from the repository root. Inspect the two demo PDFs and published screenshots for real names, bank numbers, addresses and private expenses. The examples use IDSL's public branding and fictional clients.
- Inspect any staged changes and all commits being pushed for secrets. Check private paths, credentials, tokens and connection strings without printing their values. Verify the GitHub remote uses SSH. Keep release artifacts out of Git.

```sh
uv sync --locked --group bundle
uv run --no-sync python tools/check_release.py
uv run --no-sync ruff check src tests tools desktop.pyw console.py invoices.spec
uv run --no-sync ruff format --check src tests tools desktop.pyw console.py invoices.spec
uv run --no-sync pytest -q
git diff --check
git diff --cached --check
```

The release checker scans tracked and nonignored candidate files, checks the public issuer and demo flags, detects common credential patterns and verifies local Markdown links. It cannot inspect the content of screenshots, guarantee redaction or replace a review of Git history.

## 2. Build and inspect

```sh
uv run --no-sync pyinstaller --noconfirm invoices.spec
uv build
uv run --no-sync python tools/check_release.py --dist dist
```

The distribution check lists native bundle, wheel and source archive contents without extracting them. Verify the public config, IDSL logo, fonts and icon licenses are present. Verify no client records, private settings, backups or live screenshots are included.

- **Linux and Windows**. Keep the entire `dist/IDSL Invoices/` directory together. Verify both executables. On Ubuntu, test the launcher from the final installation path.
- **macOS**. Test `dist/IDSL Invoices.app` and the console executable in the separate application folder. Preserve permissions and symbolic links when archiving.
- **Python**. Install the built wheel in a clean environment outside the checkout. Check both entry points and render a fictional invoice using the packaged assets.

## 3. Verify and publish

1. In an empty workspace, create a client and invoice. Record a partial payment, a cost and a final payment. Check the dashboard and confirm the saved receipt contains no costs.
2. Open a legacy invoice from a disposable workspace. Test regeneration, print to a temporary PDF, and restore a private backup into another empty folder. Use a mocked WhatsApp handoff.
3. Check the GitHub Actions matrix and platform-specific build results. Record OS, CPU architecture, app version and signing status for each artifact. A successful Linux build establishes Linux coverage only.
4. After review and approval, publish the reviewed source on `master`. Tag the approved commit with the matching version and use the change log for release notes. Attach only tested artifacts and their checksums. Keep unsigned builds clearly identified.

If a check fails, correct the source and rerun the affected checks. For an accidental disclosure, follow [the reporting guide](../SECURITY.md).
