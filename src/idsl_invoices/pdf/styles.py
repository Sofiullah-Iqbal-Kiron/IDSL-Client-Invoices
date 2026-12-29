"""Page geometry, typography and colors."""

from __future__ import annotations

import html

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont

from ..config import FONTS_DIR

# IDSL Brand Palette
NAVY = colors.HexColor("#0E2148")
NAVY_RING_1 = colors.HexColor("#132C5C")
NAVY_RING_2 = colors.HexColor("#183770")
CYAN = colors.HexColor("#18A4E0")
CYAN_TEXT = colors.HexColor("#0369A1")
CYAN_LIGHT = colors.HexColor("#38BDF8")
ORANGE = colors.HexColor("#FF7A1C")
ORANGE_TEXT = colors.HexColor("#C2410C")
SUCCESS = colors.HexColor("#0F766E")
SLATE = colors.HexColor("#475569")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#D8E1EC")
ROW_ALT = colors.HexColor("#F8FAFC")
BAND_BG = colors.HexColor("#F4F7FB")
SECTION_BG = colors.HexColor("#EDF2F8")
WHITE = colors.white
ON_DARK_SUB = colors.HexColor("#CBD5E1")

PAGE_W, PAGE_H = A4
MARGIN_X = 18 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X  # 174 mm

_FONTS_REGISTERED = False


def register_fonts() -> None:
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    font_files = {
        "Manrope-Regular": "Manrope-Regular.ttf",
        "Manrope-Medium": "Manrope-Medium.ttf",
        "Manrope-SemiBold": "Manrope-SemiBold.ttf",
        "Manrope-Bold": "Manrope-Bold.ttf",
        "Manrope-ExtraBold": "Manrope-ExtraBold.ttf",
        "Mono-Regular": "NotoSansMono-Regular.ttf",
        "Mono-Bold": "NotoSansMono-Bold.ttf",
    }
    for name, fname in font_files.items():
        path = FONTS_DIR / fname
        if not path.exists():
            raise FileNotFoundError(f"Bundled font missing: {path}")
        pdfmetrics.registerFont(TTFont(name, str(path)))

    registerFontFamily(
        "Manrope",
        normal="Manrope-Regular",
        bold="Manrope-Bold",
        italic="Manrope-Regular",
        boldItalic="Manrope-Bold",
    )
    registerFontFamily(
        "Mono",
        normal="Mono-Regular",
        bold="Mono-Bold",
        italic="Mono-Regular",
        boldItalic="Mono-Bold",
    )
    _FONTS_REGISTERED = True


def _esc(val: object) -> str:
    return html.escape(str(val), quote=False)


def _build_styles() -> dict[str, ParagraphStyle]:
    return {
        "kicker": ParagraphStyle(
            "kicker",
            fontName="Manrope-ExtraBold",
            fontSize=7.2,
            leading=9.5,
            textColor=CYAN_TEXT,
        ),
        "inv_title": ParagraphStyle(
            "inv_title",
            fontName="Manrope-ExtraBold",
            fontSize=22,
            leading=24,
            textColor=NAVY,
        ),
        "inv_no_right": ParagraphStyle(
            "inv_no_right",
            fontName="Manrope-ExtraBold",
            fontSize=22,
            leading=24,
            alignment=TA_RIGHT,
            textColor=NAVY,
        ),
        "client_name": ParagraphStyle(
            "client_name",
            fontName="Manrope-ExtraBold",
            fontSize=11,
            leading=14,
            textColor=NAVY,
        ),
        "body": ParagraphStyle(
            "body",
            fontName="Manrope-Regular",
            fontSize=8.2,
            leading=12,
            textColor=SLATE,
        ),
        "footer_note": ParagraphStyle(
            "footer_note",
            fontName="Manrope-Regular",
            fontSize=7.5,
            leading=10.6,
            textColor=SLATE,
        ),
        "kv_label": ParagraphStyle(
            "kv_label",
            fontName="Manrope-Medium",
            fontSize=8.0,
            leading=11.2,
            textColor=MUTED,
        ),
        "kv_val": ParagraphStyle(
            "kv_val",
            fontName="Manrope-Bold",
            fontSize=8.1,
            leading=11.2,
            alignment=TA_RIGHT,
            textColor=NAVY,
        ),
        "th": ParagraphStyle(
            "th",
            fontName="Manrope-ExtraBold",
            fontSize=7.0,
            leading=9.2,
            textColor=WHITE,
        ),
        "th_r": ParagraphStyle(
            "th_r",
            fontName="Manrope-ExtraBold",
            fontSize=7.0,
            leading=9.2,
            alignment=TA_RIGHT,
            textColor=WHITE,
        ),
        "sec_hdr": ParagraphStyle(
            "sec_hdr",
            fontName="Manrope-ExtraBold",
            fontSize=7.6,
            leading=10,
            textColor=NAVY,
        ),
        "cell_idx": ParagraphStyle(
            "cell_idx",
            fontName="Mono-Bold",
            fontSize=8.0,
            leading=11,
            textColor=MUTED,
        ),
        "item_cat": ParagraphStyle(
            "item_cat",
            fontName="Manrope-ExtraBold",
            fontSize=6.6,
            leading=8.8,
            textColor=CYAN_TEXT,
        ),
        "item_title": ParagraphStyle(
            "item_title",
            fontName="Manrope-Bold",
            fontSize=8.8,
            leading=11.8,
            textColor=NAVY,
        ),
        "item_desc": ParagraphStyle(
            "item_desc",
            fontName="Manrope-Regular",
            fontSize=7.7,
            leading=10.8,
            textColor=SLATE,
        ),
        "item_bullet": ParagraphStyle(
            "item_bullet",
            fontName="Manrope-Regular",
            fontSize=7.4,
            leading=10.4,
            leftIndent=6,
            textColor=SLATE,
        ),
        "cell_unit": ParagraphStyle(
            "cell_unit",
            fontName="Manrope-Medium",
            fontSize=7.8,
            leading=11,
            textColor=SLATE,
        ),
        "cell_num": ParagraphStyle(
            "cell_num",
            fontName="Mono-Regular",
            fontSize=7.9,
            leading=11,
            alignment=TA_RIGHT,
            textColor=NAVY,
        ),
        "cell_amt": ParagraphStyle(
            "cell_amt",
            fontName="Mono-Bold",
            fontSize=8.1,
            leading=11,
            alignment=TA_RIGHT,
            textColor=NAVY,
        ),
        "words_val": ParagraphStyle(
            "words_val",
            fontName="Manrope-Bold",
            fontSize=8.8,
            leading=12.4,
            textColor=NAVY,
        ),
        "tot_label": ParagraphStyle(
            "tot_label",
            fontName="Manrope-Medium",
            fontSize=8.3,
            leading=11.5,
            textColor=SLATE,
        ),
        "tot_val": ParagraphStyle(
            "tot_val",
            fontName="Mono-Regular",
            fontSize=8.4,
            leading=11.5,
            alignment=TA_RIGHT,
            textColor=NAVY,
        ),
        "grand_label": ParagraphStyle(
            "grand_label",
            fontName="Manrope-ExtraBold",
            fontSize=9.2,
            leading=12.5,
            textColor=NAVY,
        ),
        "grand_val": ParagraphStyle(
            "grand_val",
            fontName="Mono-Bold",
            fontSize=10.8,
            leading=13.5,
            alignment=TA_RIGHT,
            textColor=ORANGE_TEXT,
        ),
        "grand_val_paid": ParagraphStyle(
            "grand_val_paid",
            fontName="Mono-Bold",
            fontSize=10.8,
            leading=13.5,
            alignment=TA_RIGHT,
            textColor=SUCCESS,
        ),
        "pay_head": ParagraphStyle(
            "pay_head",
            fontName="Manrope-ExtraBold",
            fontSize=7.5,
            leading=10.5,
            textColor=NAVY,
        ),
        "pay_line": ParagraphStyle(
            "pay_line",
            fontName="Manrope-Regular",
            fontSize=7.7,
            leading=11.4,
            textColor=SLATE,
        ),
    }
