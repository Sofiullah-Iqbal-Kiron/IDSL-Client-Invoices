"""Qt widget styling with color roles supplied by the active theme."""

from __future__ import annotations

from string import Template
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .theme import Colors


def stylesheet(colors: Colors) -> str:
    return WIDGETS.substitute({key: getattr(colors, key) for key in WIDGETS.get_identifiers()})


WIDGETS = Template("""
    QWidget {font-size: 13px; color: $text;}
    QMainWindow, QDialog, QWidget#page {background: $background;}
    QFrame#panel, QFrame#top {background: $surface; border: 1px solid $line; border-radius: 12px;}
    QFrame#top {border-radius: 0; border-width: 0 0 1px 0;}
    QFrame#rail {background: $surface; border-right: 1px solid $line;}
    QFrame#divider {background: $line; max-height: 1px; min-height: 1px;}
    QFrame#preview {background: $line; border-radius: 10px;}
    QFrame#notice {background: $surface; border: 1px solid $field_hover; border-radius: 14px;}
    QFrame#attachment {background: $surface; border: 1px dashed $field_hover; border-radius: 12px;}
    QFrame#attachment:hover {background: $hover; border-color: $accent;}
    QFrame#switch {background: $field; border-radius: 11px; border: 1px solid $border;}
    QLabel {background: transparent;}
    QLabel#paper {background: $surface; color: $muted;}
    QLabel[kind="h1"] {font-size: 27px; font-weight: 800; letter-spacing: -0.7px; color: $text;}
    QLabel[kind="h2"] {font-size: 17px; font-weight: 800; color: $text;}
    QLabel[kind="sum"] {font-size: 22px; font-weight: 800; color: $text;}
    QLabel[kind="small"], QLabel[kind="muted"] {color: $muted; font-size: 12px; font-weight: 500;}
    QLabel[kind="field"] {color: $secondary; font-size: 12px; font-weight: 650; padding-top: 4px;}
    QLabel[kind="bold"] {font-size: 13px; font-weight: 750;}
    QLabel[kind="message"] {color: $secondary; font-size: 14px;}
    QLabel[kind="error"] {color: $danger; font-size: 12px; background: $danger_hover;
        padding: 8px 12px; border-radius: 8px;}
    QLabel[kind="caption"] {font-size: 10px; color: $muted; font-weight: 800; letter-spacing: 1.1px;}
    QLabel[kind="accent"] {font-weight: 750; color: $accent; font-size: 15px;}

    QPushButton {font-weight: 650; color: $secondary; background: $surface; padding: 9px 14px;
        border: 1px solid $border; border-radius: 10px; min-height: 20px;}
    QPushButton:hover {color: $accent; background: $hover; border-color: $field_hover;}
    QPushButton:pressed {color: $accent; background: $active; border-color: $field_hover;}
    QPushButton:focus {border-color: $accent;}
    QPushButton[kind="primary"] {color: $on_accent; background: $accent; font-weight: 750;
        border-color: transparent;}
    QPushButton[kind="primary"]:hover {background: $primary_hover;}
    QPushButton[kind="primary"]:pressed {background: $pressed;}
    QPushButton[kind="danger"] {background: $danger; color: $on_accent; border-color: transparent;}
    QPushButton[kind="danger"]:hover {background: $danger_hover; color: $danger; border-color: $danger;}
    QPushButton[kind="danger"]:pressed {background: $danger; color: $on_accent;}
    QPushButton[kind="soft"] {color: $accent; background: $soft; border-color: transparent;
        font-weight: 700; padding: 8px 12px;}
    QPushButton[kind="soft"]:hover {background: $active;}
    QPushButton[kind="soft"]:pressed {border-color: $field_hover; background: $active;}
    QPushButton[kind="group"] {text-align: left; background: $soft; color: $accent;
        border-color: transparent; border-radius: 0; padding: 6px 10px; font-weight: 750;}
    QPushButton[kind="group"]:hover, QPushButton[kind="group"]:pressed {background: $active;}
    QPushButton[kind="icon"], QPushButton[kind="link"], QPushButton[kind="tab"],
    QPushButton[kind="nav"], QPushButton[kind="switch"], QPushButton[kind="calendarTrigger"],
    QPushButton[kind="calendarHeader"] {border-color: transparent; background: transparent;}
    QPushButton[kind="icon"] {padding: 7px; min-width: 20px; border-radius: 9px;}
    QPushButton[kind="link"] {color: $accent; padding: 7px 8px;}
    QPushButton[kind="tab"] {padding: 6px 12px; color: $muted; border-radius: 16px;}
    QPushButton[kind="nav"] {text-align: left; padding: 11px 12px; font-size: 14px;}
    QPushButton[kind="switch"] {color: $muted; padding: 5px 10px; border-radius: 8px;}
    QPushButton[kind="series"] {font-size: 12px; color: $muted; padding: 3px 5px;
        background: transparent; border-color: transparent; border-radius: 7px;}
    QPushButton[kind="series"]:checked {color: $text;}
    QPushButton[kind="series"]:hover {background: $hover;}
    QPushButton[kind="series"]:focus {border-color: $accent;}
    QPushButton[kind="calendarTrigger"] {padding: 2px; border-radius: 7px;}
    QPushButton[kind="calendarHeader"] {font-size: 14px; font-weight: 750; padding: 6px 5px;}
    QPushButton[kind="icon"]:hover, QPushButton[kind="link"]:hover, QPushButton[kind="nav"]:hover,
    QPushButton[kind="tab"]:hover, QPushButton[kind="switch"]:hover, QPushButton[kind="calendarTrigger"]:hover,
    QPushButton[kind="calendarHeader"]:hover {color: $accent; background: $hover;}
    QPushButton[kind="nav"]:checked, QPushButton[kind="tab"]:checked, QPushButton[kind="switch"]:checked,
    QPushButton[kind="calendarHeader"]:checked {background: $soft; color: $accent; font-weight: 750;}
    QPushButton[kind="switch"]:checked {border-color: $line;}
    QPushButton[kind="icon"]:pressed, QPushButton[kind="link"]:pressed, QPushButton[kind="nav"]:pressed,
    QPushButton[kind="tab"]:pressed, QPushButton[kind="switch"]:pressed, QPushButton[kind="calendarTrigger"]:pressed,
    QPushButton[kind="calendarHeader"]:pressed {background: $active;}
    QPushButton[destructive="true"]:hover {background: $danger_hover;}
    QPushButton[destructive="true"]:pressed {border-color: $danger;}
    QPushButton#rankedClient {text-align: left; padding-left: 0;}
    QPushButton[kind="theme"] {background: $surface; padding: 4px; border-radius: 10px;
        color: $secondary; min-height: 104px;}
    QPushButton[kind="theme"]:checked {color: $accent; background: $soft; border: 2px solid $accent;}
    QPushButton[kind="theme"]:hover {border-color: $accent;}
    QPushButton[kind="theme"]:focus {border-style: dashed;}
    QPushButton:disabled, QPushButton[kind]:disabled {background: $line; color: $disabled; border-color: transparent;}
    QPushButton[kind="icon"]:disabled, QPushButton[kind="link"]:disabled,
    QPushButton[kind="calendarTrigger"]:disabled {background: transparent;}

    QLineEdit, QDateEdit, QPlainTextEdit, QComboBox {
        border: 1px solid $border; border-radius: 9px; background: $field;
        padding: 8px 10px; placeholder-text-color: $placeholder;
        selection-background-color: $accent; selection-color: $on_accent;}
    QLineEdit, QDateEdit, QComboBox {min-height: 22px;}
    QLineEdit:hover, QDateEdit:hover, QPlainTextEdit:hover, QComboBox:hover {border-color: $field_hover;}
    QLineEdit:focus, QDateEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QComboBox:on {
        border: 2px solid $accent; padding: 7px 9px; background: $surface;}
    QLineEdit[readOnly="true"] {background: $background; color: $muted;}
    QLineEdit[invalid="true"], QDateEdit[invalid="true"], QComboBox[invalid="true"] {
        border: 2px solid $danger; padding: 7px 9px;}
    QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QPlainTextEdit:disabled {
        border-color: $line; color: $muted; background: $background;}
    QLabel[kind="unit"] {color: $accent; background: $soft; border-radius: 5px;
        font-size: 11px; font-weight: 750; padding: 3px 6px;}
    QLabel[kind="unit"]:disabled {background: $line; color: $muted;}
    QDateEdit {padding-right: 35px;}
    QDateEdit:focus, QDateEdit[invalid="true"] {padding-right: 34px;}
    QDateEdit QLineEdit {background: transparent; border: none; padding: 0;}
    QFrame#calendar {border: 1px solid $border; border-radius: 14px; background: $surface;}
    QComboBox[customArrow="true"]::drop-down {border: none; width: 30px;}
    QComboBox[customArrow="true"]::down-arrow {image: none; width: 0; height: 0;}
    QCheckBox {spacing: 4px; color: $secondary; font-weight: 550;}
    QCheckBox:hover, QCheckBox:checked {color: $text;}
    QCheckBox:disabled {color: $muted;}
    QCheckBox[customCheck="true"]::indicator {width: 28px; height: 28px; background: transparent; border: none;}
    QScrollArea, QScrollArea > QWidget > QWidget {background: transparent;}
    QAbstractScrollArea::corner, QScrollBar, QScrollBar::add-page, QScrollBar::sub-page,
    QScrollBar::add-line, QScrollBar::sub-line {background: transparent; border: none; margin: 0;}
    QScrollBar:vertical {width: 14px;}
    QScrollBar:horizontal {height: 14px;}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height: 0;}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {width: 0;}
    QScrollBar::handle {background: $handle; border-radius: 3px;}
    QScrollBar::handle:vertical {margin: 2px 4px; min-height: 30px;}
    QScrollBar::handle:horizontal {margin: 4px 2px; min-width: 30px;}
    QScrollBar::handle:hover {background: $handle_hover; border-radius: 5px; margin: 2px;}
    QScrollBar::handle:pressed {background: $accent; border-radius: 5px; margin: 2px;}
    QScrollBar::handle:disabled {background: transparent;}

    QListView#invoiceGrid {border: none; background: $surface; padding: 0 8px 8px 8px;}
    QTableView {border: none; background: $surface; outline: none; gridline-color: $line;}
    QTableWidget#profit::item {padding: 0 8px; border-bottom: 1px solid $line;}
    QTableWidget#profit::item:hover {background: $hover;}
    QTableWidget#profit::item:selected {background: $soft; color: $accent;}
    QHeaderView::section {background: $background; padding: 11px 8px; color: $secondary;
        border: none; border-bottom: 1px solid $line; font-weight: 650; font-size: 12px;}
    QFrame#choices {background: transparent; border: none;}
    QComboBox QAbstractItemView {background: $surface; border: 1px solid $border; padding: 5px; border-radius: 11px;
        selection-background-color: $soft; selection-color: $accent; outline: none;}
    QMenu {background: $surface; color: $text; border: 1px solid $border; border-radius: 13px;
        padding: 6px; font-weight: 550;}
    QMenu::item {padding: 9px 18px 9px 15px; border-radius: 8px; background: transparent;}
    QMenu::item:selected {background: $soft; color: $accent;}
    QMenu::item:disabled {color: $disabled; background: transparent;}
    QMenu::icon {padding-left: 10px;}
    QMenu::separator {height: 1px; background: $line; margin: 5px 9px;}
    QToolTip {color: $surface; background: $text; padding: 6px 9px; border: 0; font-size: 12px;}
    QSplitter::handle {background: transparent;}
    QSplitter::handle:hover {background: $hover; border-radius: 7px;}
    QTabWidget::pane {background: $surface; border: 1px solid $line; border-radius: 12px; top: 0;}
    QTabBar::tab {background: transparent; color: $muted; padding: 9px 13px; font-weight: 650;
        border: 1px solid transparent; border-radius: 9px; margin: 1px 4px 8px 0;}
    QTabBar::tab:hover {background: $hover; color: $accent;}
    QTabBar::tab:selected {color: $accent; border-color: $line; background: $soft;}
    QTabBar::tab:focus {border-color: $accent;}
    QTabBar::tab:disabled {color: $disabled;}
    QGroupBox {border: 1px solid $line; border-radius: 10px; margin-top: 12px; padding: 8px;}
    QGroupBox::title {subcontrol-origin: margin; left: 10px; padding: 0 4px; color: $secondary; font-weight: 700;}
    QSpinBox, QDoubleSpinBox {border: 1px solid $border; border-radius: 8px; background: $field; padding: 6px;}
    QSpinBox:focus, QDoubleSpinBox:focus {border-color: $accent;}
    QProgressBar {background: $line; color: $text; border: none; border-radius: 5px; text-align: center;}
    QProgressBar::chunk {background: $accent; border-radius: 5px;}
    QDialogButtonBox QPushButton:default {border-color: $accent; color: $accent; background: $soft;}
    QToolButton {background: $surface; color: $secondary; border: 1px solid $border; border-radius: 7px; padding: 5px;}
    QToolButton:hover, QToolButton:pressed {background: $soft; color: $accent;}
    QLineEdit QToolButton {background: transparent; border: none; padding: 0;}
""")
