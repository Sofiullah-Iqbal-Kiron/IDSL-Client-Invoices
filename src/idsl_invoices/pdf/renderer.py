"""Assemble the A4 invoice in memory."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from threading import Lock

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
)

from ..schema import InvoiceSpec
from .branding import NumberedCanvas, SignatoryStampBlock, _make_page_decorators
from .sections import (
    _build_client_and_meta,
    _build_ledger_table,
    _build_payment_remittance,
    _build_title_band,
    _build_totals_and_words,
)
from .styles import CONTENT_W, MARGIN_X, PAGE_H, _build_styles, _esc, register_fonts

_render_lock = Lock()


def invoice_pdf(spec: InvoiceSpec, issuer_cfg: dict) -> bytes:
    # ReportLab shares registered fonts and image caches between documents.
    with _render_lock:
        return _render_pdf(spec, issuer_cfg)


def _render_pdf(spec: InvoiceSpec, issuer_cfg: dict) -> bytes:
    """Render the same A4 document for preview, printing and saving."""
    register_fonts()
    output = BytesIO()

    brand = issuer_cfg["brand"]
    footer_left = f"{brand['fullName']}  ·  {brand['cityCountry']}"
    footer_meta = {
        "left": footer_left,
        "tagline": brand["tagline"],
        "notes": spec.notes,
    }

    styles = _build_styles()
    on_first_page, on_later_pages = _make_page_decorators(spec, issuer_cfg)

    # Dynamically reserve bottom space so multi-line Terms & Payment Notes never overlap content
    bottom_pad = 20 * mm
    if spec.notes.strip():
        note_p = Paragraph(_esc(spec.notes.strip()), styles["footer_note"])
        _, note_h = note_p.wrap(CONTENT_W, 80 * mm)
        bottom_pad = max(26.5 * mm, 15.0 * mm + 2.8 * mm + note_h + 6.5 * mm)

    frame_first = Frame(
        MARGIN_X,
        bottom_pad,
        CONTENT_W,
        PAGE_H - 36.5 * mm - bottom_pad,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="first",
    )
    frame_later = Frame(
        MARGIN_X,
        bottom_pad,
        CONTENT_W,
        PAGE_H - 23.5 * mm - bottom_pad,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="later",
    )

    doc = BaseDocTemplate(
        output,
        pagesize=A4,
        title=f"{spec.invoice_number} - {spec.client.name} | {brand['fullName']}",
        author=brand["fullName"],
        subject=f"Invoice {spec.invoice_number} for {spec.client.name}",
        creator="IDSL Client Invoice Generator (ReportLab)",
    )
    doc.addPageTemplates(
        [
            PageTemplate(id="FirstPage", frames=[frame_first], onPage=on_first_page),
            PageTemplate(id="LaterPages", frames=[frame_later], onPage=on_later_pages),
        ]
    )

    story: list = [
        NextPageTemplate("LaterPages"),
        _build_title_band(spec, styles),
        _build_client_and_meta(spec, styles),
        Spacer(1, 2.0 * mm),
        _build_ledger_table(spec, styles),
        Spacer(1, 4.5 * mm),
        KeepTogether(
            [
                _build_totals_and_words(spec, styles),
                Spacer(1, 4.8 * mm),
                _build_payment_remittance(spec, issuer_cfg, styles),
                Spacer(1, 4.0 * mm),
                SignatoryStampBlock(spec, issuer_cfg, CONTENT_W),
            ]
        ),
    ]

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, footer_meta=footer_meta, **kwargs),
    )
    return output.getvalue()


def render_invoice_pdf(spec: InvoiceSpec, issuer_cfg: dict, output_pdf: Path) -> Path:
    data = invoice_pdf(spec, issuer_cfg)
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    output_pdf.write_bytes(data)
    return output_pdf
