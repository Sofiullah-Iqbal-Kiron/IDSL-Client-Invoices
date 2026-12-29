"""Application-wide appearance preferences, independent of billing and PDF settings."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property, lru_cache

from PySide6.QtCore import QObject, QSettings, Qt, Signal, Slot
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMenu, QProxyStyle

from .stylesheet import stylesheet


@dataclass(frozen=True)
class Colors:
    background: str
    surface: str
    text: str
    muted: str
    accent: str
    soft: str
    dark: bool = False

    @cached_property
    def line(self) -> str:
        return mix(self.surface, self.text, 0.14)

    @cached_property
    def border(self) -> str:
        return mix(self.surface, self.text, 0.24)

    @cached_property
    def field(self) -> str:
        return mix(self.surface, self.background, 0.45)

    @cached_property
    def field_hover(self) -> str:
        return mix(self.border, self.accent, 0.55)

    @cached_property
    def secondary(self) -> str:
        return mix(self.surface, self.text, 0.8)

    @cached_property
    def placeholder(self) -> str:
        return mix(self.surface, self.text, 0.67)

    @cached_property
    def disabled(self) -> str:
        return mix(self.surface, self.text, 0.46)

    @cached_property
    def handle(self) -> str:
        return mix(self.surface, self.muted, 0.63)

    @cached_property
    def handle_hover(self) -> str:
        return mix(self.muted, self.accent, 0.46)

    @cached_property
    def hover(self) -> str:
        return mix(self.surface, self.soft, 0.52)

    @cached_property
    def active(self) -> str:
        return mix(self.soft, self.accent, 0.13)

    @cached_property
    def danger_hover(self) -> str:
        return mix(self.surface, self.danger, 0.13)

    @cached_property
    def pressed(self) -> str:
        return mix(self.accent, self.on_accent, 0.09) if self.dark else mix(self.accent, "#000000", 0.15)

    @cached_property
    def primary_hover(self) -> str:
        return mix(self.accent, "#ffffff" if self.dark else "#000000", 0.11)

    @property
    def on_accent(self) -> str:
        return "#111419" if self.dark else "#ffffff"

    @property
    def danger(self) -> str:
        return "#ff938c" if self.dark else "#ae322c"

    @property
    def status(self) -> dict[str, tuple[str, str]]:
        return DARK_STATUS if self.dark else LIGHT_STATUS

    @property
    def avatars(self) -> tuple[tuple[str, str], ...]:
        return DARK_AVATARS if self.dark else LIGHT_AVATARS


def mix(base: str, tint: str, weight: float) -> str:
    first, second = QColor(base).getRgb(), QColor(tint).getRgb()
    channels = (round(a + (b - a) * weight) for a, b in zip(first[:3], second[:3], strict=True))
    return QColor(*channels).name()


THEMES = {
    "Ocean": (
        Colors("#f5f7fb", "#ffffff", "#15284c", "#596b85", "#2259d6", "#e9f0ff"),
        Colors("#101724", "#192335", "#ecf3ff", "#acbdd4", "#8ebaff", "#283d5c", True),
    ),
    "Graphite": (
        Colors("#f5f5f5", "#ffffff", "#1c1c1c", "#606060", "#202020", "#e9e9e9"),
        Colors("#161616", "#222222", "#f2f2f2", "#b5b5b5", "#fafafa", "#393939", True),
    ),
    "Forest": (
        Colors("#edf5f0", "#fcfffd", "#14382d", "#4b6b60", "#00684c", "#d9f2e7"),
        Colors("#0c1d19", "#152b24", "#e1f6ed", "#a3c5b7", "#68ddaf", "#1c493b", True),
    ),
    "Plum": (
        Colors("#f6f2fa", "#fffdff", "#362340", "#6f587b", "#7836ab", "#f0e5fb"),
        Colors("#1c1525", "#2a2035", "#f8edff", "#cbb6db", "#d6a6ff", "#48315e", True),
    ),
    "Ember": (
        Colors("#fbf3ed", "#fffdfa", "#41291f", "#765c51", "#a83c15", "#fce5d6"),
        Colors("#221913", "#31241e", "#fff0e6", "#d6baaa", "#ffad7c", "#533626", True),
    ),
}
MODES = ("System", "Light", "Dark")
LIGHT_STATUS = {
    "Paid": ("#087052", "#e3f6ee"),
    "Unpaid": ("#964a0b", "#fff1db"),
    "Partial": ("#6842ba", "#f1eaff"),
}
DARK_STATUS = {
    "Paid": ("#85e8bc", "#163d32"),
    "Unpaid": ("#ffca84", "#4c341e"),
    "Partial": ("#d5b6ff", "#402f58"),
}
LIGHT_AVATARS = (
    ("#285dc5", "#e7efff"),
    ("#8041b1", "#f2e7fc"),
    ("#0a796a", "#dff6f1"),
    ("#b25433", "#ffebe1"),
    ("#a53869", "#fce4ef"),
    ("#4d53ba", "#e7e9ff"),
)
DARK_AVATARS = (
    ("#b4d2ff", "#243e64"),
    ("#dfb8ff", "#493159"),
    ("#90e4d4", "#17423d"),
    ("#ffc5a4", "#533326"),
    ("#ffb9d3", "#532d42"),
    ("#c2c4ff", "#36385c"),
)


@dataclass(frozen=True)
class Appearance:
    theme: str = "Ocean"
    mode: str = "System"

    @classmethod
    def load(cls, settings: QSettings | None) -> Appearance:
        if settings is None:
            return cls()
        theme = settings.value("appearance/theme")
        mode = settings.value("appearance/mode")
        return cls(
            theme if isinstance(theme, str) and theme in THEMES else cls.theme,
            mode if mode in MODES else cls.mode,
        )

    def save(self, settings: QSettings) -> None:
        settings.setValue("appearance/theme", self.theme)
        settings.setValue("appearance/mode", self.mode)

    def resolve(self, system: Qt.ColorScheme) -> Colors:
        dark = self.mode == "Dark" or (self.mode == "System" and system == Qt.ColorScheme.Dark)
        return THEMES[self.theme][int(dark)]


def palette(colors: Colors) -> QPalette:
    result = QPalette()
    role = QPalette.ColorRole
    for key, value in {
        role.Window: colors.background,
        role.Base: colors.surface,
        role.AlternateBase: colors.background,
        role.Button: colors.surface,
        role.Text: colors.text,
        role.WindowText: colors.text,
        role.ButtonText: colors.text,
        role.Highlight: colors.accent,
        role.HighlightedText: colors.on_accent,
        role.Accent: colors.accent,
        role.Link: colors.accent,
        role.PlaceholderText: colors.placeholder,
        role.ToolTipBase: colors.text,
        role.ToolTipText: colors.surface,
        role.Mid: colors.border,
        role.Light: colors.line,
        role.Midlight: colors.line,
        role.Dark: colors.border,
        role.Shadow: colors.handle,
    }.items():
        result.setColor(key, QColor(value))
    for key in (role.Text, role.WindowText, role.ButtonText):
        result.setColor(QPalette.ColorGroup.Disabled, key, QColor(colors.disabled))
    return result


class DesktopStyle(QProxyStyle):
    def polish(self, target):
        # This also covers the context menus Qt creates for text fields and scrollbars.
        if isinstance(target, QMenu):
            target.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        return super().polish(target)


class ThemeManager(QObject):
    changed = Signal()

    def __init__(self, app: QApplication):
        super().__init__(app)
        self.app = app
        self.selection = Appearance()
        self.colors = self.selection.resolve(app.styleHints().colorScheme())
        app.setStyle(DesktopStyle("Fusion"))
        # Qt announces the scheme before it finishes installing the system palette.
        app.styleHints().colorSchemeChanged.connect(self.refresh, Qt.ConnectionType.QueuedConnection)

    def apply(self, choice: Appearance) -> None:
        if choice == self.selection and self.app.styleSheet():
            return
        self.selection = choice
        self.refresh()

    @Slot()
    def refresh(self) -> None:
        self.colors = self.selection.resolve(self.app.styleHints().colorScheme())
        self.app.setPalette(palette(self.colors))
        self.app.setStyleSheet(stylesheet(self.colors))
        self.changed.emit()


@lru_cache(maxsize=1)
def themes() -> ThemeManager:
    return ThemeManager(QApplication.instance())


def colors() -> Colors:
    return themes().colors
