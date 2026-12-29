"""Build a windowed app with public resources only, on the target OS."""

import sys
from pathlib import Path

from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

name = "IDSL Invoices"
root = Path(SPECPATH)
icon = root / "build" / "app.png"
icon.parent.mkdir(exist_ok=True)
image = QImage(1024, 1024, QImage.Format.Format_ARGB32)
image.fill(0)
painter = QPainter(image)
QSvgRenderer(str(root / "assets/logos/idsl-symbol-color.svg")).render(painter)
painter.end()
image.save(str(icon))
resources = [
    ("assets", "idsl_invoices/resources/assets"),
    ("config/issuer.public.json", "idsl_invoices/resources/config"),
    ("LICENSE", "."),
]
analysis = Analysis(
    ["desktop.pyw", "console.py"],
    pathex=[str(root / "src")],
    datas=resources,
    hiddenimports=["PySide6.QtSvg"],
)
archive = PYZ(analysis.pure)
# Both executables need the same runtime hooks and a single entry point.
hooks = [entry for entry in analysis.scripts if entry[0] not in {"desktop", "console"}]
entries = {entry[0]: entry for entry in analysis.scripts}
executable = EXE(
    archive,
    [*hooks, entries["desktop"]],
    [],
    exclude_binaries=True,
    name=name,
    console=False,
    icon=str(icon),
    upx=False,
)
console = EXE(
    archive,
    [*hooks, entries["console"]],
    [],
    exclude_binaries=True,
    name="idsl-invoice",
    console=True,
    icon=str(icon),
    upx=False,
)
folder = COLLECT(executable, console, analysis.binaries, analysis.datas, name=name, upx=False)
if sys.platform == "darwin":
    app = BUNDLE(folder, name=name + ".app", icon=str(icon), bundle_identifier="bd.com.idsl.invoices")
