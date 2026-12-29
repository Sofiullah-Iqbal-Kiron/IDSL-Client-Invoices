"""Shared offscreen application and isolated invoice workspace for desktop tests."""

import os

import pytest
from PySide6.QtWidgets import QApplication

from idsl_invoices.desktop.ui import apply_theme
from idsl_invoices.library import Library


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    instance = QApplication.instance() or QApplication([])
    apply_theme(instance)
    return instance


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("IDSL_OUTS_DIR", str(tmp_path / "outs"))
    monkeypatch.setenv("IDSL_ISSUER_PRIVATE_CONFIG", str(tmp_path / "config/issuer.private.json"))
    lib = Library(tmp_path)
    lib.save_client("example", {"name": "Demo Client"}, create=True)
    return lib
