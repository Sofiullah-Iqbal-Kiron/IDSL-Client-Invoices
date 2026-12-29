"""Client, service, totals and remittance tables."""

from __future__ import annotations

from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from ..currency import format_bdt
from ..schema import InvoiceSpec
from .styles import BAND_BG, BORDER, CONTENT_W, CYAN, NAVY, ORANGE, ROW_ALT, SECTION_BG, SUCCESS, _esc


def _build_title_band(spec: InvoiceSpec, styles: dict[str, ParagraphStyle]) -> Table:
    band = Table(
        [
            [
                Paragraph("INVOICE", styles["inv_title"]),
                Paragraph(_esc(spec.invoice_number), styles["inv_no_right"]),
            ]
        ],
        colWidths=[CONTENT_W * 0.45, CONTENT_W * 0.55],
    )
    band.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5 * mm),
                ("LINEBELOW", (0, 0), (-1, 0), 0.7, BORDER),
            ]
        )
    )
    return band


def _build_client_and_meta(spec: InvoiceSpec, styles: dict[str, ParagraphStyle]) -> Table:
    cl = spec.client
    left_flow: list = [
        Paragraph("BILLED TO", styles["kicker"]),
        Spacer(1, 1.5 * mm),
        Paragraph(_esc(cl.name), styles["client_name"]),
        Spacer(1, 1.0 * mm),
    ]
    detail_lines: list[str] = []
    if cl.attention:
        detail_lines.append(f"<b>Attention:</b> {_esc(cl.attention)}")
    detail_lines.extend(_esc(line) for line in cl.address_lines)
    if cl.phone and cl.email:
        detail_lines.append(f"{_esc(cl.phone)}  ·  {_esc(cl.email)}")
    elif cl.phone:
        detail_lines.append(_esc(cl.phone))
    elif cl.email:
        detail_lines.append(_esc(cl.email))
    if cl.website:
        detail_lines.append(_esc(cl.website))
    if cl.bin_or_tin:
        detail_lines.append(f"Tax ID: {_esc(cl.bin_or_tin)}")

    if detail_lines:
        left_flow.append(Paragraph("<br/>".join(detail_lines), styles["body"]))

    due_val = f"{spec.due_date} ({spec.payment_terms})" if spec.payment_terms else spec.due_date
    meta_rows = [
        ("Issue Date", spec.issue_date),
        ("Due Date", due_val),
    ]
    if spec.is_paid and spec.paid_date:
        meta_rows.append(("Paid Date", spec.paid_date))
    if spec.billing_period:
        meta_rows.append(("Billing Period", spec.billing_period))
    if spec.project:
        meta_rows.append(("Engagement", spec.project))
    if spec.po_number:
        meta_rows.append(("PO / Ref No.", spec.po_number))
    meta_rows.append(("Currency", "BDT (Bangladeshi Taka)"))

    kv_table = Table(
        [
            [Paragraph(_esc(k), styles["kv_label"]), Paragraph(_esc(v), styles["kv_val"])]
            for k, v in meta_rows
        ],
        colWidths=[28 * mm, 52 * mm],
    )
    kv_table.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -2), 0.35, colors.HexColor("#E8EEF5")),
            ]
        )
    )

    right_flow = [
        Paragraph("INVOICE DETAILS", styles["kicker"]),
        Spacer(1, 1.5 * mm),
        kv_table,
    ]

    grid = Table([[left_flow, right_flow]], colWidths=[88 * mm, 86 * mm])
    grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 6 * mm),
                ("LEFTPADDING", (1, 0), (1, 0), 6 * mm),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4.2 * mm),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.8 * mm),
                ("LINEAFTER", (0, 0), (0, 0), 0.55, BORDER),
            ]
        )
    )
    return grid


def _build_ledger_table(spec: InvoiceSpec, styles: dict[str, ParagraphStyle]) -> Table:
    col_widths = [8 * mm, 76 * mm, 22 * mm, 11 * mm, 28.5 * mm, 28.5 * mm]  # = 174 mm

    rows: list[list] = [
        [
            Paragraph("#", styles["th"]),
            Paragraph("SERVICE / PARTICULARS", styles["th"]),
            Paragraph("PERIOD / UNIT", styles["th"]),
            Paragraph("QTY", styles["th_r"]),
            Paragraph("RATE (BDT)", styles["th_r"]),
            Paragraph("AMOUNT (BDT)", styles["th_r"]),
        ]
    ]

    style_cmds: list[tuple] = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("LINEBELOW", (0, 0), (-1, 0), 1.6, CYAN),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (0, -1), 6),
        ("RIGHTPADDING", (-1, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 7.5),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7.5),
    ]

    last_section = ""
    row_cursor = 1

    for item_idx, item in enumerate(spec.items, start=1):
        if item.section and item.section != last_section:
            last_section = item.section
            rows.append(
                [
                    Paragraph(_esc(item.section.upper()), styles["sec_hdr"]),
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )
            style_cmds.extend(
                [
                    ("SPAN", (0, row_cursor), (-1, row_cursor)),
                    ("BACKGROUND", (0, row_cursor), (-1, row_cursor), SECTION_BG),
                    ("TOPPADDING", (0, row_cursor), (-1, row_cursor), 5),
                    ("BOTTOMPADDING", (0, row_cursor), (-1, row_cursor), 5),
                    ("LINEBELOW", (0, row_cursor), (-1, row_cursor), 0.45, BORDER),
                ]
            )
            row_cursor += 1

        particulars: list = []
        if item.category:
            particulars.append(Paragraph(_esc(item.category.upper()), styles["item_cat"]))
        particulars.append(Paragraph(_esc(item.title), styles["item_title"]))
        if item.description:
            particulars.append(Spacer(1, 1.5))
            particulars.append(Paragraph(_esc(item.description), styles["item_desc"]))
        if item.details:
            particulars.append(Spacer(1, 2.0))
            for bullet in item.details:
                particulars.append(Paragraph(f"•  {_esc(bullet)}", styles["item_bullet"]))

        rows.append(
            [
                Paragraph(f"{item_idx:02d}", styles["cell_idx"]),
                particulars,
                Paragraph(_esc(item.period_or_unit), styles["cell_unit"]),
                Paragraph(_esc(item.quantity_display), styles["cell_num"]),
                Paragraph(format_bdt(item.unit_price), styles["cell_num"]),
                Paragraph(format_bdt(item.line_total), styles["cell_amt"]),
            ]
        )

        if len(spec.items) > 1 and item_idx % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, row_cursor), (-1, row_cursor), ROW_ALT))
        style_cmds.extend(
            [
                ("TOPPADDING", (0, row_cursor), (-1, row_cursor), 5.8),
                ("BOTTOMPADDING", (0, row_cursor), (-1, row_cursor), 5.8),
                ("LINEBELOW", (0, row_cursor), (-1, row_cursor), 0.45, BORDER),
            ]
        )
        row_cursor += 1

    # Crisp closing navy rule under final ledger row
    style_cmds.append(("LINEBELOW", (0, row_cursor - 1), (-1, row_cursor - 1), 1.0, NAVY))

    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle(style_cmds))
    return table


def _build_totals_and_words(spec: InvoiceSpec, styles: dict[str, ParagraphStyle]) -> Table:
    t = spec.totals

    # Left side: Amount in words with vertical Cyan accent spine (unboxed!) + payment note
    words_block = Table(
        [
            [
                [
                    Paragraph("AMOUNT IN WORDS", styles["kicker"]),
                    Spacer(1, 1.0 * mm),
                    Paragraph(_esc(t.amount_in_words), styles["words_val"]),
                ]
            ]
        ],
        colWidths=[92 * mm],
    )
    words_block.setStyle(
        TableStyle(
            [
                ("LINEBEFORE", (0, 0), (0, 0), 2.4, CYAN),
                ("LEFTPADDING", (0, 0), (0, 0), 8),
                ("RIGHTPADDING", (0, 0), (0, 0), 4),
                ("TOPPADDING", (0, 0), (0, 0), 2),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
            ]
        )
    )

    left_col: list = [words_block]

    # Right side: Clean editorial accounting summary + Total Payable accent band
    summary_rows: list[list] = [
        [Paragraph("Subtotal", styles["tot_label"]), Paragraph(format_bdt(t.subtotal), styles["tot_val"])]
    ]
    disc_row: list | None = None
    if t.discount > Decimal("0.00"):
        disc_label = spec.discount_label or (
            f"Discount ({spec.discount_percent.normalize():f}%)" if spec.discount_percent > 0 else "Discount"
        )
        disc_row = [
            Paragraph(_esc(disc_label), styles["tot_label"]),
            Paragraph(f"-{format_bdt(t.discount)}", styles["tot_val"]),
        ]

    vat_label = f"VAT / Tax ({t.vat_percent.normalize():f}%)" if t.vat_percent > 0 else "VAT / Tax (0%)"
    vat_row = [
        Paragraph(vat_label, styles["tot_label"]),
        Paragraph(format_bdt(t.vat_amount), styles["tot_val"]),
    ]

    if spec.discount_after_vat:
        summary_rows.append(vat_row)
        if disc_row is not None:
            summary_rows.append(disc_row)
    else:
        if disc_row is not None:
            summary_rows.append(disc_row)
        summary_rows.append(vat_row)

    if t.paid_amount > Decimal("0.00") and (not spec.is_paid or t.balance_due > 0):
        summary_rows.append(
            [
                Paragraph("Invoice Total", styles["tot_label"]),
                Paragraph(format_bdt(t.grand_total), styles["tot_val"]),
            ]
        )
        summary_rows.append(
            [
                Paragraph("Less: Advance / Paid", styles["tot_label"]),
                Paragraph(f"-{format_bdt(t.paid_amount)}", styles["tot_val"]),
            ]
        )

    if spec.is_paid:
        final_label = "TOTAL PAID"
        final_amount = t.grand_total
        val_style = styles["grand_val_paid"]
        accent_bottom = SUCCESS
    elif t.paid_amount > Decimal("0.00"):
        final_label = "BALANCE DUE"
        final_amount = t.balance_due
        val_style = styles["grand_val"]
        accent_bottom = ORANGE
    else:
        final_label = "TOTAL PAYABLE"
        final_amount = t.grand_total
        val_style = styles["grand_val"]
        accent_bottom = ORANGE

    grand_idx = len(summary_rows)
    summary_rows.append(
        [
            Paragraph(final_label, styles["grand_label"]),
            Paragraph(format_bdt(final_amount), val_style),
        ]
    )

    totals_table = Table(summary_rows, colWidths=[35 * mm, 41 * mm])
    totals_table.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, grand_idx - 1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, grand_idx - 1), 3.5),
                ("LINEBELOW", (0, 0), (-1, grand_idx - 1), 0.35, colors.HexColor("#E2E8F0")),
                ("BACKGROUND", (0, grand_idx), (-1, grand_idx), BAND_BG),
                ("LINEABOVE", (0, grand_idx), (-1, grand_idx), 1.4, NAVY),
                ("LINEBELOW", (0, grand_idx), (-1, grand_idx), 1.6, accent_bottom),
                ("TOPPADDING", (0, grand_idx), (-1, grand_idx), 7.5),
                ("BOTTOMPADDING", (0, grand_idx), (-1, grand_idx), 7.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )

    outer = Table([[left_col, totals_table]], colWidths=[94 * mm, 80 * mm])
    outer.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 4 * mm),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return outer


def _build_payment_remittance(
    spec: InvoiceSpec, issuer_cfg: dict, styles: dict[str, ParagraphStyle]
) -> Table:
    pay = issuer_cfg["payment"]
    bank = pay["bank"]

    if pay.get("redacted"):
        bank_lines = [
            Paragraph("Bank Transfer (BEFTN / NPSB / RTGS)", styles["pay_head"]),
            Spacer(1, 1.0 * mm),
            Paragraph(
                "Commercial bank account &amp; routing details are populated from "
                "<font name='Mono-Regular'>config/issuer.private.json</font> on official client invoices.",
                styles["pay_line"],
            ),
        ]
        mfs_lines = [
            Paragraph(f"Mobile Financial Services ({_esc(pay['mfsProviders'])})", styles["pay_head"]),
            Spacer(1, 1.0 * mm),
            Paragraph(
                "MFS payment number is populated on official client invoices.<br/>"
                f"<b>Reference:</b> <font name='Mono-Bold'>{_esc(spec.invoice_number)}</font>",
                styles["pay_line"],
            ),
        ]
    else:
        bank_lines = [
            Paragraph("Bank Transfer (BEFTN / NPSB / RTGS)", styles["pay_head"]),
            Spacer(1, 1.0 * mm),
            Paragraph(
                f"<b>Bank:</b> {_esc(bank['bankName'])}  ·  <b>Branch:</b> {_esc(bank['branchName'])}<br/>"
                f"<b>A/C Name:</b> {_esc(bank['accountName'])}<br/>"
                f"<b>A/C No:</b> <font name='Mono-Bold'>{_esc(bank['accountNumber'])}</font>  ·  "
                f"<b>Routing:</b> <font name='Mono-Bold'>{_esc(bank['routingNumber'])}</font>",
                styles["pay_line"],
            ),
        ]
        mfs_lines = [
            Paragraph("Mobile Financial Services (MFS)", styles["pay_head"]),
            Spacer(1, 1.0 * mm),
            Paragraph(
                f"<b>Providers:</b> {_esc(pay['mfsProviders'])}<br/>"
                f"<b>Number:</b> <font name='Mono-Bold'>{_esc(pay['mfsNumber'])}</font><br/>"
                f"<b>Reference:</b> <font name='Mono-Bold'>{_esc(spec.invoice_number)}</font>",
                styles["pay_line"],
            ),
        ]

    header_row = [Paragraph("PAYMENT INSTRUCTIONS", styles["kicker"]), ""]
    body_row = [bank_lines, mfs_lines]

    remit = Table([header_row, body_row], colWidths=[100 * mm, 74 * mm])
    remit.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (1, 0)),
                ("BACKGROUND", (0, 0), (-1, -1), BAND_BG),
                ("LINEABOVE", (0, 0), (-1, 0), 1.1, NAVY),
                ("LINEBELOW", (0, -1), (-1, -1), 0.6, BORDER),
                ("LINEAFTER", (0, 1), (0, 1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (1, 1), (1, 1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 6.5),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 2.5),
                ("TOPPADDING", (0, 1), (-1, 1), 2.0),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 7.5),
            ]
        )
    )
    return remit
