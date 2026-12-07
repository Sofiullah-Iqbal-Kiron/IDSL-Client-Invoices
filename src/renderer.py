"""Pure-vector ReportLab Platypus A4 Executive Navy Masthead invoice renderer."""
from __future__ import annotations

import html
import math
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from PIL import Image
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing, Group
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from svglib.svglib import svg2rlg

from .config import FONTS_DIR, LOGOS_DIR
from .currency import format_bdt
from .schema import InvoiceSpec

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


def _scale_drawing(drawing: Drawing, *, target_height: float) -> Drawing:
    scale = target_height / float(drawing.height)
    d = Drawing(float(drawing.width) * scale, target_height)
    g = Group(drawing)
    g.scale(scale, scale)
    d.add(g)
    return d


def _blend_white(color: object, white_ratio: float) -> object:
    if isinstance(color, colors.Color):
        r = color.red * (1.0 - white_ratio) + white_ratio
        g = color.green * (1.0 - white_ratio) + white_ratio
        b = color.blue * (1.0 - white_ratio) + white_ratio
        return colors.Color(r, g, b)
    return color


def _tint_node(node: object, white_ratio: float) -> None:
    if hasattr(node, "fillColor") and node.fillColor is not None:
        node.fillColor = _blend_white(node.fillColor, white_ratio)
    if hasattr(node, "strokeColor") and node.strokeColor is not None:
        node.strokeColor = _blend_white(node.strokeColor, white_ratio)
    if hasattr(node, "contents"):
        for child in node.contents:
            _tint_node(child, white_ratio)


def _load_svg(path: Path) -> Drawing:
    drawing = svg2rlg(str(path))
    if drawing is None:
        raise RuntimeError(f"Failed to parse SVG brand asset: {path}")
    return drawing


def _load_watermark(size: float) -> Drawing:
    raw = _load_svg(LOGOS_DIR / "idsl-symbol-color.svg")
    _tint_node(raw, 0.962)
    return _scale_drawing(raw, target_height=size)


@lru_cache(maxsize=4)
def _prepare_stamp_image(
    stamp_path: str, angle_deg: float = -8.0, ink_opacity: float = 0.88
) -> ImageReader:
    """Pre-rotate the RGBA stamp with clean navy RGB + bicubic soft alpha (zero halo, transparent bg)."""
    im = Image.open(stamp_path).convert("RGBA")
    _, _, _, a = im.split()
    a = a.point(lambda px: int(px * ink_opacity))
    # Fill RGB uniformly with IDSL Deep Navy (#0E2148) so transparent edge interpolation never halos
    navy_rgb = Image.new("RGB", im.size, (14, 33, 72))
    clean_rgba = Image.merge("RGBA", (*navy_rgb.split(), a))
    pad = int(im.width * 0.14)
    padded = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (14, 33, 72, 0))
    padded.paste(clean_rgba, (pad, pad))
    rotated = padded.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=False)
    return ImageReader(rotated)


def _draw_arc_text(
    c: pdfcanvas.Canvas,
    text: str,
    radius: float,
    *,
    top: bool,
    font_name: str,
    font_size: float,
    tracking: float = 1.0,
) -> None:
    """Draw evenly spaced characters along a circular arc centered at (0, 0)."""
    widths = [pdfmetrics.stringWidth(ch, font_name, font_size) + tracking for ch in text]
    total_arc = sum(widths) - tracking
    total_angle = total_arc / radius

    c.setFont(font_name, font_size)
    if top:
        cur_angle = math.pi / 2.0 + total_angle / 2.0
        for ch, w in zip(text, widths, strict=True):
            char_angle = w / radius
            mid = cur_angle - char_angle / 2.0
            c.saveState()
            c.translate(radius * math.cos(mid), radius * math.sin(mid))
            c.rotate(math.degrees(mid) - 90.0)
            c.drawCentredString(0, -font_size * 0.34, ch)
            c.restoreState()
            cur_angle -= char_angle
    else:
        cur_angle = -math.pi / 2.0 - total_angle / 2.0
        for ch, w in zip(text, widths, strict=True):
            char_angle = w / radius
            mid = cur_angle + char_angle / 2.0
            c.saveState()
            c.translate(radius * math.cos(mid), radius * math.sin(mid))
            c.rotate(math.degrees(mid) + 90.0)
            c.drawCentredString(0, -font_size * 0.34, ch)
            c.restoreState()
            cur_angle += char_angle


def _draw_paid_stamp(
    c: pdfcanvas.Canvas,
    cx: float,
    cy: float,
    *,
    radius: float = 13.6 * mm,
    paid_date: str = "",
    angle_deg: float = -8.0,
) -> None:
    """Draw a crisp pure-vector IDSL Official PAID Rubber Stamp matching the navy seal geometry."""
    c.saveState()
    c.translate(cx, cy)
    c.rotate(angle_deg)
    c.setStrokeColor(SUCCESS)
    c.setFillColor(SUCCESS)

    # Concentric rings matching IDSL official rubber stamp proportions
    c.setLineWidth(1.55)
    c.circle(0, 0, radius, stroke=1, fill=0)
    c.setLineWidth(0.55)
    c.circle(0, 0, radius * 0.925, stroke=1, fill=0)
    c.circle(0, 0, radius * 0.615, stroke=1, fill=0)

    # Top and bottom curved arc lettering
    text_r = radius * 0.77
    _draw_arc_text(
        c,
        "ISAAC DIGITAL SOLUTION LAB",
        text_r,
        top=True,
        font_name="Manrope-ExtraBold",
        font_size=4.55,
        tracking=0.55,
    )
    _draw_arc_text(
        c,
        "DHAKA · BANGLADESH",
        text_r,
        top=False,
        font_name="Manrope-Bold",
        font_size=4.4,
        tracking=0.8,
    )

    # Left & right signature Spark-S diamond markers at 9 o'clock and 3 o'clock
    for side in (-1, 1):
        c.saveState()
        c.translate(side * text_r, -0.5 * mm)
        c.rotate(45)
        d = 1.05 * mm
        c.roundRect(-d / 2.0, -d / 2.0, d, d, 0.2 * mm, stroke=0, fill=1)
        c.restoreState()

    # Center PAID banner framed by crisp horizontal rules
    band_hw = radius * 0.49
    c.setLineWidth(0.75)
    c.line(-band_hw, 3.0 * mm, band_hw, 3.0 * mm)
    c.line(-band_hw, -2.2 * mm, band_hw, -2.2 * mm)

    c.setFont("Manrope-ExtraBold", 11.2)
    c.drawCentredString(0, -0.6 * mm, "PAID")

    sub_label = paid_date.upper() if paid_date else "SETTLED · IDSL"
    c.setFont("Mono-Bold" if paid_date else "Manrope-Bold", 4.6)
    c.drawCentredString(0, -4.6 * mm, sub_label)

    c.restoreState()


class SignatoryStampBlock(Flowable):
    """Executive signatory block: official IDSL seal (or PAID seal) on left, signatory on right."""

    def __init__(self, spec: InvoiceSpec, issuer_cfg: dict, width: float) -> None:
        super().__init__()
        self.spec = spec
        self.issuer_cfg = issuer_cfg
        self.width = width
        self.height = 29 * mm

    def draw(self) -> None:
        c = self.canv
        brand = self.issuer_cfg["brand"]
        person = self.issuer_cfg.get("signatory") or self.issuer_cfg["samplePerson"]
        stamp_path = LOGOS_DIR / "official-stamp-navy-1024.png"

        c.saveState()

        # Left side: Paid emerald seal when invoice is paid, otherwise official IDSL navy seal
        if self.spec.is_paid:
            _draw_paid_stamp(
                c,
                cx=16.0 * mm,
                cy=14.5 * mm,
                radius=12.6 * mm,
                paid_date=self.spec.paid_date,
                angle_deg=-8.0,
            )
        elif stamp_path.exists():
            stamp_box = 28.5 * mm
            stamp_x = 1.8 * mm
            stamp_y = 0.3 * mm
            stamp_reader = _prepare_stamp_image(str(stamp_path), angle_deg=-8.0, ink_opacity=0.88)
            c.drawImage(
                stamp_reader,
                stamp_x,
                stamp_y,
                width=stamp_box,
                height=stamp_box,
                mask="auto",
                preserveAspectRatio=True,
            )

        # Right side: Authorised Signatory rule + name + role
        sig_w = 68 * mm
        sig_x0 = self.width - sig_w
        rule_y = 10.2 * mm

        c.setFont("Manrope-ExtraBold", 6.6)
        c.setFillColor(CYAN_TEXT)
        c.drawRightString(self.width, rule_y + 2.4 * mm, "AUTHORISED SIGNATORY")

        c.setStrokeColor(NAVY)
        c.setLineWidth(0.95)
        c.line(sig_x0, rule_y, self.width, rule_y)

        c.setFont("Manrope-ExtraBold", 9.4)
        c.setFillColor(NAVY)
        c.drawRightString(self.width, rule_y - 4.5 * mm, person["name"])

        c.setFont("Manrope-Medium", 7.5)
        c.setFillColor(SLATE)
        c.drawRightString(
            self.width,
            rule_y - 8.3 * mm,
            f"{person['role']}  ·  {brand['fullName']}",
        )

        c.restoreState()


class NumberedCanvas(pdfcanvas.Canvas):
    """Two-pass canvas that renders crisp running footers with Page X of Y."""

    def __init__(self, *args, footer_meta: dict, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._footer_meta = footer_meta

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(self._pageNumber, total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_num: int, total_pages: int) -> None:
        meta = self._footer_meta
        y_rule = 15.0 * mm
        y_text = 10.2 * mm

        self.saveState()

        # Place Terms & Payment Note directly above the footer separator on the final page
        note_text = meta.get("notes", "").strip()
        if note_text and page_num == total_pages:
            note_style = ParagraphStyle(
                "footer_note",
                fontName="Manrope-Regular",
                fontSize=7.5,
                leading=10.6,
                textColor=SLATE,
            )
            note_p = Paragraph(_esc(note_text), note_style)
            _, nh = note_p.wrapOn(self, CONTENT_W, 24 * mm)
            y_note = y_rule + 2.8 * mm
            note_p.drawOn(self, MARGIN_X, y_note)

            self.setFont("Manrope-ExtraBold", 6.8)
            self.setFillColor(CYAN_TEXT)
            self.drawString(MARGIN_X, y_note + nh + 1.4 * mm, "TERMS & PAYMENT NOTE")

        self.setStrokeColor(BORDER)
        self.setLineWidth(0.55)
        self.line(MARGIN_X, y_rule, PAGE_W - MARGIN_X, y_rule)

        # Tiny IDSL accent notch on left of footer rule
        self.setStrokeColor(CYAN)
        self.setLineWidth(1.4)
        self.line(MARGIN_X, y_rule, MARGIN_X + 14 * mm, y_rule)
        self.setStrokeColor(ORANGE)
        self.line(MARGIN_X + 14 * mm, y_rule, MARGIN_X + 20 * mm, y_rule)

        self.setFont("Manrope-Regular", 7.3)
        self.setFillColor(MUTED)
        self.drawString(MARGIN_X, y_text, meta["left"])

        page_label = f"Page {page_num} of {total_pages}"
        self.setFont("Mono-Regular", 7.2)
        self.setFillColor(MUTED)
        self.drawRightString(PAGE_W - MARGIN_X, y_text, page_label)

        page_w = pdfmetrics.stringWidth(page_label, "Mono-Regular", 7.2)
        self.setFont("Manrope-SemiBold", 7.4)
        self.setFillColor(CYAN_TEXT)
        self.drawRightString(PAGE_W - MARGIN_X - page_w - 6 * mm, y_text, meta["tagline"])
        self.restoreState()


def _draw_orbital_accent(c: pdfcanvas.Canvas, masthead_y: float, masthead_h: float) -> None:
    """Subtle geometric orbital rings clipped inside the navy masthead."""
    c.saveState()
    clip = c.beginPath()
    clip.rect(0, masthead_y, PAGE_W, masthead_h)
    c.clipPath(clip, stroke=0, fill=0)

    cx = PAGE_W - 18 * mm
    cy = PAGE_H + 6 * mm
    c.setStrokeColor(NAVY_RING_1)
    c.setLineWidth(7 * mm)
    c.circle(cx, cy, 42 * mm, stroke=1, fill=0)
    c.setStrokeColor(NAVY_RING_2)
    c.setLineWidth(2.2 * mm)
    c.circle(cx, cy, 29 * mm, stroke=1, fill=0)
    c.restoreState()


def _make_page_decorators(spec: InvoiceSpec, issuer_cfg: dict):
    brand = issuer_cfg["brand"]
    contact = issuer_cfg["contact"]
    logo_dark_full = _scale_drawing(
        _load_svg(LOGOS_DIR / "idsl-horizontal-tagline-on-dark.svg"),
        target_height=15.8 * mm,
    )
    logo_dark_compact = _scale_drawing(
        _load_svg(LOGOS_DIR / "idsl-horizontal-on-dark.svg"),
        target_height=8.4 * mm,
    )
    watermark = _load_watermark(86 * mm)

    def draw_watermark(c: pdfcanvas.Canvas) -> None:
        wx = (PAGE_W - watermark.width) / 2.0
        wy = 104 * mm
        renderPDF.draw(watermark, c, wx, wy)

    def on_first_page(c: pdfcanvas.Canvas, _doc: BaseDocTemplate) -> None:
        c.saveState()
        # 1. Pure-vector centered watermark behind page content
        draw_watermark(c)

        # 2. Executive Deep Navy Masthead band (compact, balanced vertical padding)
        mh = 28.5 * mm
        my = PAGE_H - mh
        c.setFillColor(NAVY)
        c.rect(0, my, PAGE_W, mh, stroke=0, fill=1)
        _draw_orbital_accent(c, my, mh)

        # 3. Precision two-tone Cyan + Warm Orange divider stripe
        stripe_h = 1.5 * mm
        split_x = PAGE_W * 0.72
        c.setFillColor(CYAN)
        c.rect(0, my - stripe_h, split_x, stripe_h, stroke=0, fill=1)
        c.setFillColor(ORANGE)
        c.rect(split_x, my - stripe_h, PAGE_W - split_x, stripe_h, stroke=0, fill=1)

        # 4. Left: IDSL Horizontal On-Dark Vector Logo
        logo_y = my + (mh - logo_dark_full.height) / 2.0
        renderPDF.draw(logo_dark_full, c, MARGIN_X, logo_y)

        # 5. Right: Official IDSL Letterhead Details (vertically balanced 3-line block)
        rx = PAGE_W - MARGIN_X
        top_text_y = PAGE_H - 9.8 * mm
        c.setFont("Manrope-ExtraBold", 10.2)
        c.setFillColor(WHITE)
        c.drawRightString(rx, top_text_y, brand["fullName"])

        c.setFont("Manrope-Regular", 7.8)
        c.setFillColor(ON_DARK_SUB)
        c.drawRightString(rx, top_text_y - 4.5 * mm, brand["location"])

        c.setFont("Manrope-Regular", 7.5)
        c.setFillColor(ON_DARK_SUB)
        c.drawRightString(
            rx,
            top_text_y - 8.7 * mm,
            f"{contact['phoneWhatsApp']}  ·  {contact['email']}",
        )
        c.restoreState()

    def on_later_pages(c: pdfcanvas.Canvas, _doc: BaseDocTemplate) -> None:
        c.saveState()
        draw_watermark(c)

        mh = 16.5 * mm
        my = PAGE_H - mh
        c.setFillColor(NAVY)
        c.rect(0, my, PAGE_W, mh, stroke=0, fill=1)

        stripe_h = 1.1 * mm
        split_x = PAGE_W * 0.72
        c.setFillColor(CYAN)
        c.rect(0, my - stripe_h, split_x, stripe_h, stroke=0, fill=1)
        c.setFillColor(ORANGE)
        c.rect(split_x, my - stripe_h, PAGE_W - split_x, stripe_h, stroke=0, fill=1)

        logo_y = my + (mh - logo_dark_compact.height) / 2.0
        renderPDF.draw(logo_dark_compact, c, MARGIN_X, logo_y)

        rx = PAGE_W - MARGIN_X
        c.setFont("Manrope-Bold", 8.4)
        c.setFillColor(WHITE)
        c.drawRightString(rx, my + 8.8 * mm, f"INVOICE {spec.invoice_number}  ·  {spec.client.name}")

        c.setFont("Manrope-Regular", 7.3)
        c.setFillColor(CYAN_LIGHT)
        c.drawRightString(rx, my + 4.4 * mm, f"{brand['fullName']}  ·  Continued")
        c.restoreState()

    return on_first_page, on_later_pages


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
        disc_label = (
            f"Discount ({spec.discount_percent.normalize():f}%)"
            if spec.discount_percent > 0
            else "Discount"
        )
        disc_row = [
            Paragraph(disc_label, styles["tot_label"]),
            Paragraph(f"-{format_bdt(t.discount)}", styles["tot_val"]),
        ]

    vat_label = f"VAT / Tax ({t.vat_percent.normalize():f}%)" if t.vat_percent > 0 else "VAT / Tax (0%)"
    vat_row = [Paragraph(vat_label, styles["tot_label"]), Paragraph(format_bdt(t.vat_amount), styles["tot_val"])]

    if spec.discount_after_vat:
        summary_rows.append(vat_row)
        if disc_row is not None:
            summary_rows.append(disc_row)
    else:
        if disc_row is not None:
            summary_rows.append(disc_row)
        summary_rows.append(vat_row)

    if t.paid_amount > Decimal("0.00"):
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


def _build_payment_remittance(spec: InvoiceSpec, issuer_cfg: dict, styles: dict[str, ParagraphStyle]) -> Table:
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


def render_invoice_pdf(spec: InvoiceSpec, issuer_cfg: dict, output_pdf: Path) -> Path:
    """Render an exact A4 print-compatible vector PDF invoice using ReportLab."""
    register_fonts()
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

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
        str(output_pdf),
        pagesize=A4,
        title=f"{spec.invoice_number} — {spec.client.name} | {brand['fullName']}",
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
    return output_pdf
