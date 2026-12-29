"""Original IDSL artwork and typefaces shared by the desktop views."""

from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QApplication

from ..config import FONTS_DIR, LOGOS_DIR
from .launcher import APPLICATION_ID, SYMBOL
from .theme import colors, themes

BODY_FONT = "Manrope"
NUMBER_FONT = "Noto Sans Mono"


def install_brand(app: QApplication) -> None:
    app.setDesktopFileName(APPLICATION_ID)
    renderer = QSvgRenderer(str(SYMBOL))
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        image = QPixmap(size, size)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            renderer.render(painter)
        icon.addPixmap(image)
    app.setWindowIcon(icon)
    for font in FONTS_DIR.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    app.setFont(QFont(BODY_FONT, 10))


class BrandLogo(QSvgWidget):
    def __init__(self, width: int, *, tagline: bool = False):
        super().__init__()
        self.setAccessibleName("Isaac Digital Solution Lab")
        self.artwork = "idsl-horizontal-tagline" if tagline else "idsl-horizontal"
        self.variant = ""
        self.refresh()
        size = self.renderer().defaultSize()
        self.setFixedSize(width, round(width * size.height() / size.width()))
        themes().changed.connect(self.refresh)

    @Slot()
    def refresh(self) -> None:
        variant = "on-dark" if colors().dark else "color"
        if self.variant != variant:
            self.variant = variant
            self.load(str(LOGOS_DIR / f"{self.artwork}-{variant}.svg"))
