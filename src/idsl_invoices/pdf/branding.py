"""Letterhead, footer, seals and page numbers."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from PIL import Image
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing, Group
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Paragraph,
)
from svglib.svglib import svg2rlg

from ..config import LOGOS_DIR
from ..schema import InvoiceSpec
from .styles import (
    BORDER,
    CONTENT_W,
    CYAN,
    CYAN_LIGHT,
    CYAN_TEXT,
    MARGIN_X,
    MUTED,
    NAVY,
    NAVY_RING_1,
    NAVY_RING_2,
    ON_DARK_SUB,
    ORANGE,
    PAGE_H,
    PAGE_W,
    SLATE,
    SUCCESS,
    WHITE,
    _esc,
)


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
def _prepare_stamp_image(stamp_path: str, angle_deg: float = -8.0, ink_opacity: float = 0.88) -> ImageReader:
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
