"""Every client and every entry point share the same invoice sequence."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from idsl_invoices.cli import main
from idsl_invoices.library import Library


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("IDSL_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("IDSL_OUTS_DIR", str(tmp_path / "outs"))
    monkeypatch.setenv("IDSL_ISSUER_PRIVATE_CONFIG", str(tmp_path / "config/issuer.private.json"))
    return Library(tmp_path)


def bill(number: str) -> dict:
    return {
        "invoiceNumber": number,
        "issueDate": "01 Jan 2027",
        "dueDate": "07 Jan 2027",
        "items": [{"title": "Hosting", "unitPrice": "1000.00"}],
    }


def test_cross_client_numbers_and_renaming(workspace, capsys):
    assert main(["new", "first", "inv-2027-7"]) == 0
    assert main(["new", "second", "INV-2027-0007", "--force"]) == 1
    assert not (workspace.outs / "second").exists()
    capsys.readouterr()
    assert main(["next-number", "--year", "2027"]) == 0
    assert capsys.readouterr().out.strip() == "INV-2027-0008"
    workspace.reload()
    workspace.save_client("second", {"name": "Another client"}, create=True)
    original = workspace.save_invoice("second", bill("INV-2027-0008"))
    changed = workspace.save_invoice("second", dict(original.raw, notes="Revised"), original)
    assert changed.spec.notes == "Revised"
    with pytest.raises(ValueError, match="already exists"):
        workspace.save_invoice("second", bill(" INV-2027-0007 "), changed)
    assert changed.path.is_file() and changed.pdf_path.is_file()
    assert workspace.next_number(2028) == "INV-2028-0001"


def test_legacy_and_stale_workspace(workspace):
    workspace.save_client("first", {"name": "First"}, create=True)
    workspace.save_client("second", {"name": "Second"}, create=True)
    old = workspace.outs / "first" / "legacy"
    old.mkdir()
    (old / "legacy.json").write_text(json.dumps(bill("INV-2027-0123")), encoding="utf-8")
    with pytest.raises(ValueError, match="already exists"):
        workspace.save_invoice("second", bill("INV-2027-0123"))
    assert workspace.next_number(2027) == "INV-2027-0124"
    duplicate = workspace.outs / "second" / "INV-2027-0123"
    duplicate.mkdir()
    (duplicate / "invoice.json").write_text(json.dumps(bill("inv-2027-123")), encoding="utf-8")
    workspace.reload()
    assert len(workspace.records) == 2
    assert any("Duplicate invoice number" in error for error in workspace.errors)
    with pytest.raises(ValueError, match="already exists"):
        workspace.regenerate(workspace.records[0])
    workspace.save_invoice("second", bill("INV-2027-0124"), workspace.lookup("second", "inv-2027-123"))
    assert not workspace.errors


def test_simultaneous_creations_have_one_winner(workspace):
    processes = [
        subprocess.Popen(
            [sys.executable, "-m", "idsl_invoices.cli", "new", client, "INV-2027-0001"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for client in ("alpha", "beta")
    ]
    for process in processes:
        process.communicate(timeout=30)
    assert sorted(p.returncode for p in processes) == [0, 1]
    workspace.reload()
    assert len(workspace.records) == 1
    assert not workspace.errors
