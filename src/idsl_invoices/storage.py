"""Stage file replacements and create private archives."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QLockFile

from .config import in_examples


def export_path(destination: Path, suffix: str) -> Path:
    if not destination.suffix:
        destination = destination.with_suffix(suffix)
        if destination.exists():
            raise ValueError("That file exists. Choose its full filename to replace it.")
    if destination.suffix.casefold() != suffix:
        raise ValueError(f"Choose a filename ending in {suffix}.")
    if destination.is_symlink() or in_examples(destination):
        raise ValueError("Choose a local export file outside the public examples.")
    return destination


def export_archive(
    destination: Path, entries: list[tuple[Path, str]], *, read: Callable[[Path], bytes] | None = None
) -> None:
    destination = export_path(destination, ".zip")
    if not entries:
        raise ValueError("No files to export.")
    names = [name.casefold() for _, name in entries]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate archive filenames. Check invoice numbers.")
    with TemporaryDirectory(dir=destination.parent, prefix=".export-") as tmp:
        staged = Path(tmp) / "files.zip"
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
            for source, name in entries:
                if source.is_symlink() or not source.is_file():
                    raise FileNotFoundError(f"Missing or linked file: {source.name}")
                if read:
                    archive.writestr(name, read(source))
                else:
                    archive.write(source, name)
        staged.chmod(0o600)
        os.replace(staged, destination)


def read_object(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"Expected a JSON object in {path.name}.")
    return data


def encode(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def write_files(folder: Path, files: dict[str, bytes]) -> None:
    """Stage complete files on the destination device and undo partial replacement on failure."""
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder, prefix=".save-") as name:
        stage = Path(name)
        written = []
        staged = []
        for i, (filename, content) in enumerate(files.items()):
            target = folder / filename
            if not target.resolve().is_relative_to(folder.resolve()) or target.is_symlink():
                raise ValueError("Cannot replace files outside the destination folder.")
            source = stage / str(i)
            source.write_bytes(content)
            if target.name.endswith(".private.json"):
                source.chmod(0o600)
            staged.append((source, target))
        try:
            for source, target in staged:
                backup = source.with_suffix(".old")
                if target.exists():
                    backup.write_bytes(target.read_bytes())
                    backup.chmod(target.stat().st_mode & 0o777)
                os.replace(source, target)
                written.append((target, backup))
        except OSError:
            for target, backup in reversed(written):
                if backup.exists():
                    os.replace(backup, target)
                else:
                    target.unlink()
            raise


def safe_component(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,94}", value) or value.endswith("."):
        raise ValueError("Use letters, numbers, hyphens, dots or underscores in the folder name.")
    if re.fullmatch(r"(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?", value, re.IGNORECASE):
        raise ValueError("Choose a folder name compatible with Windows.")
    return value


@contextmanager
def workspace_lock(outs: Path) -> Iterator[None]:
    outs.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(outs / ".invoices.lock"))
    if not lock.tryLock(500):
        raise RuntimeError("Another window is saving invoices. Try again shortly.")
    try:
        yield
    finally:
        lock.unlock()


def folders(parent: Path) -> Iterator[Path]:
    if parent.is_dir():
        for path in sorted(parent.iterdir()):
            if not path.name.startswith(".") and not path.is_symlink() and path.is_dir():
                yield path


def invoice_source(folder: Path) -> Path:
    path = folder / "invoice.json"
    legacy = folder / f"{folder.name}.json"
    return legacy if not path.exists() and legacy.is_file() else path
