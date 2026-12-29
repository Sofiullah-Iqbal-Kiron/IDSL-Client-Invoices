"""Read existing client folders and publish invoice files only on explicit save."""

from __future__ import annotations

from pathlib import Path

from .billing import Record, parse_date
from .config import deep_merge, get_outs_dir, load_issuer_config, private_path, validate_issuer
from .costs import COST_FILE, Costs, cost_key, read_costs
from .numbering import InvoiceNumbers
from .pdf.renderer import invoice_pdf
from .schema import ClientProfile, InvoiceSpec
from .storage import (
    encode,
    export_archive,
    folders,
    invoice_source,
    read_object,
    safe_component,
    workspace_lock,
    write_files,
)


class Library:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        self.outs = get_outs_dir(self.root)
        self.settings_path = private_path(self.root)
        self.public = load_issuer_config(include_private=False)
        self.reload()

    def issuer(self, redacted: bool = False) -> dict:
        cfg = deep_merge(self.public, self.private)
        if redacted or cfg["payment"].get("redacted", True):
            cfg["payment"] = dict(self.public["payment"], redacted=True)
        return cfg

    def reload(self) -> None:
        self.private = validate_issuer(read_object(self.settings_path)) if self.settings_path.exists() else {}
        self.clients: dict[str, dict] = {}
        self.records: list[Record] = []
        self.errors: list[str] = []
        try:
            ledger = read_costs(self.outs)
        except (ValueError, OSError):
            self.errors.append(f"Unable to load private costs. Check {COST_FILE}.")
            ledger = {}
        self.numbers = InvoiceNumbers()
        for folder in folders(self.outs):
            profile = folder / "client.json"
            if profile.is_file():
                try:
                    client = read_object(profile)
                    ClientProfile.from_dict(client)
                    self.clients[folder.name] = client
                except (OSError, ValueError, TypeError) as exc:
                    self.errors.append(f"{profile.name} in {folder.name}: {exc}")
            for bill in folders(folder):
                path = invoice_source(bill)
                self.numbers.reserve(bill)
                if not path.is_file():
                    continue
                try:
                    raw = read_object(path)
                    self.numbers.reserve(bill, str(raw.get("invoiceNumber", "")))
                    profile_path = bill / "client.json"
                    profile_data = (
                        read_object(profile_path)
                        if profile_path.exists()
                        else self.clients.get(folder.name, {})
                    )
                    spec = InvoiceSpec.from_dict(raw, profile_data)
                    parse_date(spec.issue_date)
                    parse_date(spec.due_date)
                    if spec.paid_date:
                        parse_date(spec.paid_date)
                    self.records.append(
                        Record(path, raw, spec, ledger.get(cost_key(bill), Costs()), profile_data)
                    )
                except (OSError, ValueError, ArithmeticError, TypeError, AttributeError, IndexError) as exc:
                    self.errors.append(f"{folder.name}/{bill.name}: {exc}")
        self.errors.extend(self.numbers.conflicts())
        self.records.sort(key=lambda r: (parse_date(r.spec.issue_date), r.spec.invoice_number), reverse=True)

    def next_number(self, year: int) -> str:
        return InvoiceNumbers.scan(self.outs).next_number(year)

    def lookup(self, client: str, number: str) -> Record:
        for record in self.records:
            if record.client_id == client and record.spec.invoice_number == number:
                return record
        raise ValueError("No matching invoice.")

    def save_client(self, key: str, data: dict, *, create: bool) -> None:
        ClientProfile.from_dict(data)
        if create:
            safe_component(key)
        elif key not in self.clients:
            raise ValueError("Select an existing client.")
        folder = self.outs / key
        with workspace_lock(self.outs):
            if create:
                if any(p.name.casefold() == key.casefold() for p in self.outs.iterdir()):
                    raise ValueError("That client folder already exists. Choose a different ID.")
            elif read_object(folder / "client.json") != self.clients[key]:
                raise ValueError("Client changed on disk. Refresh before editing.")
            write_files(folder, {"client.json": encode(data)})
        self.clients[key] = data

    def check_settings(self) -> None:
        current = read_object(self.settings_path) if self.settings_path.exists() else {}
        if current != self.private:
            raise ValueError("Settings changed on disk. Refresh this workspace first.")

    def save_settings(self, private: dict) -> None:
        validate_issuer(private)
        with workspace_lock(self.outs):
            self.check_settings()
            write_files(self.settings_path.parent, {self.settings_path.name: encode(private)})
        self.private = private

    def backup(self, destination: Path) -> None:
        if destination.resolve().is_relative_to(self.outs):
            raise ValueError("Choose a backup location outside the invoice folder.")
        with workspace_lock(self.outs):
            entries = [
                (path, "outs/" + path.relative_to(self.outs).as_posix())
                for path in self.outs.rglob("*")
                if path.is_file()
                and not path.is_symlink()
                and not any(part.startswith(".") for part in path.relative_to(self.outs).parts)
            ]
            if self.settings_path.exists():
                entries.append((self.settings_path, "config/issuer.private.json"))
            export_archive(destination, entries)

    def regenerate(self, record: Record) -> bytes:
        """Recreate a saved PDF without rewriting invoice or client data."""
        with workspace_lock(self.outs):
            self.check_settings()
            self.check_profile(record.client_id, record)
            if read_object(record.path) != record.raw:
                raise ValueError("This invoice has changed. Refresh before regenerating.")
            InvoiceNumbers.scan(self.outs).require_available(record.spec.invoice_number, record.path.parent)
            data = invoice_pdf(record.spec, self.issuer(record.raw.get("redacted", False)))
            write_files(record.path.parent, {record.pdf_path.name: data})
        return data

    def profile_for(self, key: str, original: Record | None = None) -> dict:
        if original and original.client_id == key and original.profile is not None:
            return original.profile
        return self.clients.get(key, {})

    def check_profile(self, key: str, original: Record | None = None) -> None:
        path = self.outs / key / "client.json"
        if original and original.client_id == key:
            local = original.path.with_name("client.json")
            if local.exists():
                path = local
        current = read_object(path) if path.exists() else {}
        if current != self.profile_for(key, original):
            raise ValueError("The client profile changed. Refresh and try again.")

    def specification(self, key: str, raw: dict, original: Record | None = None) -> InvoiceSpec:
        return InvoiceSpec.from_dict(raw, self.profile_for(key, original))

    def prepare_invoice(
        self, key: str, raw: dict, original: Record | None = None
    ) -> tuple[dict, InvoiceSpec]:
        if key not in self.clients and not (original and original.client_id == key):
            raise ValueError("Choose a client first.")
        spec = self.specification(key, raw, original)
        if parse_date(spec.due_date) < parse_date(spec.issue_date):
            raise ValueError("Due date must be on or after the issue date.")
        if spec.paid_date:
            parse_date(spec.paid_date)
        if spec.is_paid and spec.paid_amount and not raw.get("paid"):
            raw = dict(raw, paid=True, status="Paid")
        if raw.get("matchVat"):
            raw = dict(raw, discount=str(spec.totals.discount))
        self.numbers.require_available(spec.invoice_number, original.path.parent if original else None)
        return raw, spec

    def _cost_update(self, original: Record | None, target: Path, costs: Costs | None) -> dict[str, bytes]:
        """Prepare an optional private ledger change under the same lock as the invoice."""
        current = cost_key(target)
        previous = cost_key(original.path.parent) if original else current
        changed = costs is not None and costs != (original.costs if original else Costs())
        if not changed and original and previous == current:
            return {}
        ledger = read_costs(self.outs)
        if (not original or current != previous) and current in ledger:
            raise ValueError("Private costs already exist for this destination. Choose a different number.")
        if changed and original and ledger.get(previous, Costs()) != original.costs:
            raise ValueError("Costs changed on disk. Refresh and reopen the invoice.")
        if not changed and previous not in ledger:
            return {}
        items = ledger.pop(previous, Costs())
        if changed:
            items = costs
        if items.items:
            ledger[current] = items
        return {COST_FILE: encode({key: value.as_dict() for key, value in ledger.items()})}

    def save_costs(self, record: Record, costs: Costs) -> None:
        """Update only the private ledger, leaving the client folder intact."""
        with workspace_lock(self.outs):
            if read_object(record.path) != record.raw:
                raise ValueError("Invoice changed on disk. Refresh before editing costs.")
            files = self._cost_update(record, record.path.parent, costs)
            if files:
                write_files(self.outs, files)
                record.costs = costs

    def save_invoice(
        self, key: str, raw: dict, original: Record | None = None, *, costs: Costs | None = None
    ) -> Record:
        raw, spec = self.prepare_invoice(key, raw, original)
        target = self.outs / key / spec.safe_filename
        if original and original.client_id == key and original.spec.invoice_number == spec.invoice_number:
            target = original.path.parent
        pdf = invoice_pdf(spec, self.issuer(raw.get("redacted", False)))
        filename = spec.safe_filename + ".pdf"
        folder = target.relative_to(self.outs)
        files = {str(folder / filename): pdf, str(folder / "invoice.json"): encode(raw)}
        with workspace_lock(self.outs):
            self.check_settings()
            self.check_profile(key, original)
            if original and read_object(original.path) != original.raw:
                raise ValueError("Invoice changed on disk. Reopen it before saving.")
            files.update(self._cost_update(original, target, costs))
            # The editor may have been open while another process saved a bill.
            InvoiceNumbers.scan(self.outs).require_available(
                spec.invoice_number, original.path.parent if original else None
            )
            if original and original.path.parent != target:
                if original.path.with_name("client.json").exists():
                    raise ValueError(
                        "This invoice has its own client profile. Duplicate it to change folders."
                    )
                if target.exists():
                    raise ValueError("The destination invoice folder already exists.")
                original.path.parent.rename(target)
            elif not original:
                target.mkdir()
            try:
                write_files(self.outs, files)
            except Exception:
                if original and target != original.path.parent:
                    target.rename(original.path.parent)
                elif not original:
                    target.rmdir()
                raise
            if original:
                for old_file, current in ((original.path, "invoice.json"), (original.pdf_path, filename)):
                    previous = target / old_file.name
                    if previous.exists() and not previous.samefile(target / current):
                        previous.unlink()
        self.reload()
        return self.lookup(key, spec.invoice_number)
