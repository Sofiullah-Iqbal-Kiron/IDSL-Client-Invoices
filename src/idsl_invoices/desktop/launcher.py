"""Register this installation with the Linux desktop when requested in Settings."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from ..config import LOGOS_DIR
from ..storage import write_files

APPLICATION_ID = "bd.com.idsl.invoices"
SYMBOL = LOGOS_DIR / "idsl-symbol-color.svg"


def install_launcher(directory: Path | None = None) -> Path:
    if directory is None:
        directory = Path(
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.ApplicationsLocation)
        )
    executable = Path(sys.executable)
    frozen = getattr(sys, "frozen", False)
    if not frozen:
        executable = executable.with_name("idsl-invoices")
    if not executable.is_file() or not SYMBOL.is_file():
        raise ValueError("Install the application with uv sync or use the desktop build first.")
    if any(c in str(executable) + str(SYMBOL) for c in "\n\r\0"):
        raise ValueError("The installation path contains an unsupported character.")
    # Desktop files have their own quoting rules. Keep the virtual environment path intact.
    path = str(executable.absolute()).replace("%", "%%")
    for character in ("\\", '"', "$", chr(96)):
        path = path.replace(character, "\\" + character)
    path = path.replace("\\", "\\\\")
    symbol = str(SYMBOL).replace("\\", "\\\\")
    launcher = f"""[Desktop Entry]
Type=Application
Name=IDSL Invoices
Comment=Review client billing and create invoices
Exec="{path}"
Icon={symbol}
StartupWMClass=IDSL Invoices
Terminal=false
Categories=Office;Finance;
"""
    filename = APPLICATION_ID + ".desktop"
    write_files(directory, {filename: launcher.encode("utf-8")})
    return directory / filename
