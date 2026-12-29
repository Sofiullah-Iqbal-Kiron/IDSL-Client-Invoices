"""Keyboard-editable dates with a themed day, month and year popup."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, QLocale, QPoint, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QDateEdit,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QStackedWidget,
    QWidget,
)

from .theme import colors
from .ui import Button, button, column, label, panel, row

ENGLISH = QLocale(QLocale.Language.English)


class DateField(QDateEdit):
    def __init__(self, value: date):
        super().__init__(QDate(value))
        self.setLocale(ENGLISH)
        self.setDisplayFormat("dd MMM yyyy")
        self.setKeyboardTracking(False)
        self.setButtonSymbols(QDateEdit.ButtonSymbols.NoButtons)
        self.trigger = button(
            "", self.open_picker, "calendar-days", "calendarTrigger", "Choose date (Alt+Down)"
        )
        self.trigger.setParent(self)
        self.trigger.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.picker: DatePicker | None = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.trigger.setGeometry(self.width() - 35, (self.height() - 28) // 2, 28, 28)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_F4, Qt.Key.Key_Space) or (
            event.key() == Qt.Key.Key_Down and event.modifiers() & Qt.KeyboardModifier.AltModifier
        ):
            self.open_picker()
        else:
            super().keyPressEvent(event)

    def open_picker(self):
        self.interpretText()
        if self.picker is None:
            self.picker = DatePicker(self)
        self.picker.open_at_field()


class CalendarCell(QAbstractButton):
    def __init__(self, picker: DatePicker):
        super().__init__()
        self.picker = picker
        self.value = QDate()
        self.selected = self.today = self.outside = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self.choose)

    def choose(self):
        self.picker.choose(self.value)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.choose()
            return
        columns = 7 if self.picker.page == "day" else 3
        moves = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -columns, Qt.Key.Key_Down: columns}
        if key in moves:
            offset = moves[key]
            if self.picker.page == "day":
                target = self.value.addDays(offset)
            elif self.picker.page == "month":
                target = self.value.addMonths(offset)
            else:
                target = self.value.addYears(offset)
            self.picker.display(target, focus=True)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        theme = colors()
        hover = self.underMouse() and self.isEnabled()
        focus = self.hasFocus() and self.picker.keyboard_focus
        fill = theme.accent if self.selected else theme.soft if hover or focus else "transparent"
        text = theme.text
        if not self.isEnabled() or self.outside:
            text = theme.disabled
        elif self.selected:
            text = theme.on_accent
        elif hover or focus or self.today:
            text = theme.accent
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor(theme.accent) if focus or self.today else Qt.PenStyle.NoPen)
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 9, 9)
            font = self.font()
            font.setBold(self.selected or self.today or self.picker.page != "day")
            painter.setFont(font)
            painter.setPen(QColor(text))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class DatePicker(QFrame):
    def __init__(self, field: DateField):
        super().__init__(field, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.field = field
        self.page = "day"
        self.cursor_date = field.date()
        self.keyboard_focus = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAccessibleName("Choose date")
        self.setFixedWidth(344)
        card = panel("calendar")
        column(self, 10).addWidget(card)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setColor(QColor(0, 0, 0, 46))
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 3)
        card.setGraphicsEffect(shadow)
        body = column(card, 14, 10)
        self.month = self.header_button("month")
        self.year = self.header_button("year")
        self.previous = button("", lambda: self.step(-1), "chevron-left", "icon", "Previous month")
        self.next = button("", lambda: self.step(1), "chevron-right", "icon", "Next month")
        body.addLayout(row(self.month, self.year, None, self.previous, self.next, spacing=3))
        self.pages = QStackedWidget()
        body.addWidget(self.pages)
        self.first_weekday = QLocale.system().firstDayOfWeek().value
        self.days = self.make_grid(7, 6)
        self.options = self.make_grid(3, 4)
        body.addWidget(panel("divider"))
        self.summary = label("", "muted")
        self.today = button("Today", lambda: self.commit(QDate.currentDate()), "calendar-check", "soft")
        body.addLayout(row(self.summary, None, self.today))

    def header_button(self, page: str) -> Button:
        control = Button("", "chevron-down", "calendarHeader")
        control.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        control.setCheckable(True)
        control.clicked.connect(lambda: self.browse(page))
        return control

    def make_grid(self, columns: int, rows: int) -> list[CalendarCell]:
        page = QWidget()
        self.pages.addWidget(page)
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(3)
        days = columns == 7
        if days:
            for col in range(columns):
                weekday = (self.first_weekday - 1 + col) % 7 + 1
                name = label(ENGLISH.dayName(weekday, QLocale.FormatType.ShortFormat), "small")
                name.setAlignment(Qt.AlignmentFlag.AlignCenter)
                name.setFixedHeight(25)
                grid.addWidget(name, 0, col)
        cells = []
        for i in range(columns * rows):
            cell = CalendarCell(self)
            cell.setFixedSize(QSize(39, 34) if days else QSize(92, 54))
            grid.addWidget(cell, i // columns + int(days), i % columns)
            cells.append(cell)
        return cells

    def open_at_field(self):
        self.page = "day"
        self.keyboard_focus = False
        self.display(self.field.date())
        self.adjustSize()
        screen = self.field.screen().availableGeometry()
        anchor = self.field.mapToGlobal(QPoint(0, 0))
        x = min(anchor.x() - 10, screen.right() - self.width() + 1)
        y = anchor.y() + self.field.height() - 4
        if y + self.height() > screen.bottom() + 1:
            y = anchor.y() - self.height() + 4
        self.move(max(screen.left(), x), max(screen.top(), y))
        self.show()
        self.focused_cell.setFocus()

    def browse(self, page: str):
        self.page = "day" if self.page == page else page
        self.display(self.cursor_date)

    def shifted(self, delta: int) -> QDate:
        if self.page == "day":
            return self.cursor_date.addMonths(delta)
        return self.cursor_date.addYears(delta * (12 if self.page == "year" else 1))

    def step(self, delta: int, focus: bool = False):
        self.display(self.shifted(delta), focus=focus)

    def display(self, value: QDate, *, focus: bool = False):
        minimum, maximum = self.field.minimumDate(), self.field.maximumDate()
        value = self.cursor_date = max(minimum, min(value, maximum))
        self.keyboard_focus = focus
        self.month.setText(ENGLISH.monthName(value.month()))
        self.year.setText(str(value.year()))
        self.month.setChecked(self.page == "month")
        self.year.setChecked(self.page == "year")
        self.pages.setCurrentIndex(0 if self.page == "day" else 1)
        self.summary.setText(ENGLISH.toString(self.field.date(), "ddd, dd MMM yyyy"))
        today = QDate.currentDate()
        self.today.setEnabled(minimum <= today <= maximum)
        for control, delta, title in ((self.previous, -1, "Previous"), (self.next, 1, "Next")):
            target = self.shifted(delta)
            control.setEnabled(minimum <= target <= maximum)
            unit = {"day": "month", "month": "year", "year": "12 years"}[self.page]
            control.setToolTip(f"{title} {unit}")
            control.setAccessibleName(control.toolTip())

        first = QDate(value.year(), value.month(), 1)
        start = first.addDays(-((first.dayOfWeek() - self.first_weekday) % 7))
        cells = self.days if self.page == "day" else self.options
        selected = self.field.date()
        for i, cell in enumerate(cells):
            if self.page == "day":
                day = start.addDays(i)
                cell.setText(str(day.day()))
                cell.setAccessibleName(ENGLISH.toString(day, "dddd, dd MMMM yyyy"))
                cell.outside = day.month() != value.month()
                cell.today = day == today
                cell.selected = day == selected
            elif self.page == "month":
                day = value.addMonths(i + 1 - value.month())
                cell.setText(ENGLISH.monthName(i + 1, QLocale.FormatType.ShortFormat))
                cell.setAccessibleName(ENGLISH.toString(day, "MMMM yyyy"))
                cell.selected = day.year() == selected.year() and day.month() == selected.month()
            else:
                day = value.addYears(i - value.year() % 12)
                cell.setText(str(day.year()))
                cell.setAccessibleName(cell.text())
                cell.selected = day.year() == selected.year()
            cell.value = day
            cell.setEnabled(minimum <= day <= maximum)
            cell.setFocusPolicy(Qt.FocusPolicy.StrongFocus if day == value else Qt.FocusPolicy.ClickFocus)
            if day == value:
                self.focused_cell = cell
            cell.update()
        if focus:
            self.focused_cell.setFocus()

    def choose(self, value: QDate):
        if self.page == "day":
            self.commit(value)
        else:
            self.page = "month" if self.page == "year" else "day"
            self.display(value, focus=True)

    def commit(self, value: QDate):
        self.close()
        self.field.setDate(value)
        self.field.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.key() in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            self.step(-1 if event.key() == Qt.Key.Key_PageUp else 1, focus=True)
        else:
            super().keyPressEvent(event)
