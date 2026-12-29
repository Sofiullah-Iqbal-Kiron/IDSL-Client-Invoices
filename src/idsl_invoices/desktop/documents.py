"""Read a saved PDF from memory for desktop actions."""

from __future__ import annotations

import re

from PySide6.QtCore import QBuffer, QIODevice, QObject
from PySide6.QtPdf import QPdfDocument

from ..billing import Record
from ..library import Library
from ..storage import read_object


def load_document(parent: QObject | None, name: str, data: bytes) -> QPdfDocument:
    doc = QPdfDocument(parent)
    buffer = QBuffer(doc)
    buffer.setData(data)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    doc.load(buffer)
    if doc.status() != QPdfDocument.Status.Ready or not doc.pageCount():
        raise ValueError(f"Could not read {name}. Regenerate its PDF and try again.")
    return doc


def saved_pdf(record: Record, library: Library) -> bytes:
    """Validate the exact bytes used for reading, printing, exporting and sharing."""
    path = record.pdf_path
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(library.outs):
        raise ValueError("Use Regenerate PDF to save this invoice before continuing.")
    if read_object(record.path) != record.raw:
        raise ValueError("The invoice changed on disk. Refresh and review it first.")
    data = path.read_bytes()
    doc = load_document(None, path.name, data)
    title = doc.metaData(QPdfDocument.MetaDataField.Title) or ""
    spec = record.spec
    # Historical IDSL documents used a different separator between the number and name.
    pattern = rf"{re.escape(spec.invoice_number)} [^\w\s] {re.escape(spec.client.name)} \| "
    if not re.match(pattern, title):
        raise ValueError("The PDF does not match this invoice and client. Check or regenerate the PDF.")
    return data
