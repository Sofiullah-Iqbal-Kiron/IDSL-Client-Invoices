"""Workspace-wide invoice identities and yearly sequence suggestions."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from .storage import folders, invoice_source, read_object, safe_component

_SEQUENCE = re.compile(r"inv-([0-9]{4})-([0-9]+)")


def invoice_filename(number: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", number.strip()).strip("-")


def number_key(number: str) -> str:
    """Match filenames across case-insensitive systems and ignore sequence padding."""
    key = invoice_filename(number).casefold()
    match = _SEQUENCE.fullmatch(key)
    if match:
        year, sequence = match.groups()
        return f"inv-{year}-{sequence.lstrip('0') or '0'}"
    return key


class InvoiceNumbers:
    def __init__(self):
        self.owners: dict[str, set[Path]] = defaultdict(set)

    def reserve(self, folder: Path, number: str = "") -> None:
        # Legacy folder names can differ from the number printed on the invoice.
        self.owners[number_key(folder.name)].add(folder)
        if number:
            self.owners[number_key(number)].add(folder)

    @classmethod
    def scan(cls, outs: Path) -> InvoiceNumbers:
        index = cls()
        for client in folders(outs):
            for folder in folders(client):
                path = invoice_source(folder)
                number = ""
                if path.is_file():
                    try:
                        number = str(read_object(path).get("invoiceNumber", ""))
                    except (ValueError, TypeError):
                        # A damaged file still reserves its folder name.
                        pass
                index.reserve(folder, number)
        return index

    def require_available(self, number: str, owner: Path | None = None) -> None:
        safe_component(invoice_filename(number))
        conflicts = self.owners.get(number_key(number), set()) - {owner}
        if conflicts:
            raise ValueError("Invoice number already exists in this workspace. Choose another number.")

    def next_number(self, year: int) -> str:
        prefix = f"inv-{year:04d}-"
        used = [
            int(key[len(prefix) :])
            for key in self.owners
            if key.startswith(prefix) and _SEQUENCE.fullmatch(key) and len(key) <= 95
        ]
        return f"{prefix.upper()}{max(used, default=0) + 1:04d}"

    def conflicts(self) -> list[str]:
        errors = []
        for owners in self.owners.values():
            if len(owners) > 1:
                locations = ", ".join(f"{p.parent.name}/{p.name}" for p in sorted(owners))
                errors.append(f"Duplicate invoice number in {locations}")
        return errors
