# Data handling and vulnerability reports

## Report a problem privately

Use GitHub's private vulnerability reporting option if the repository offers it. Otherwise contact the maintainer through the public IDSL contact address in [the public configuration](config/issuer.public.json). Include the affected version, operating system, steps to reproduce with fictional inputs, expected behavior and impact.

Keep client names, recipient numbers, real invoice files, costs, payment instructions and workspace backups out of public issues. Remove local paths and account details from logs and screenshots. Use the public examples to demonstrate rendering issues.

## What stays private

The app stores JSON and PDFs on the local filesystem. Anyone with access to the workspace can read them. The dashboard visibility switch is a display preference. Use operating system permissions to limit access.

| Data | Where it goes |
| --- | --- |
| Client profiles and invoice documents | `outs/<client>/` and any copies you export |
| IDSL costs | `outs/idsl-costs.private.json` and full private backups |
| Issuer overrides | `config/issuer.private.json` and full private backups |
| PDF and CSV exports | The destination you select |
| WhatsApp handoff | The recipient number goes into a click-to-chat URL. The clipboard can retain a reference to the local file. |

Redaction hides payment instructions. Review names, amounts, notes, addresses and references separately. Never put private expense information into client-facing text fields. The CLI can print client details and filesystem paths.

## Operational precautions

- Protect backups and export destinations. ZIP files are unencrypted. Restore a trusted archive into an empty folder and verify it before replacing any records.
- Check the recipient and attachment before sending. The app checks the PDF title against the invoice and client. This check cannot authenticate the file or detect every change to its contents.
- Treat an unexpected file change as a reason to refresh and compare records. Preserve the originals before repairing a damaged workspace.
- If sensitive data was pushed, restrict access, revoke any exposed credentials and coordinate cleanup of history and shared copies. Deleting a file in a new commit leaves earlier revisions accessible.
