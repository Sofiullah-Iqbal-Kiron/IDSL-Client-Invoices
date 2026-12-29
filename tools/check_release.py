"""Check the proposed checkout and optional release builds without printing file contents."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ("INV-2026-DEMO", "INV-2026-DEMO-PAID")
PUBLIC_JSON = {
    "config/issuer.public.json",
    "config/issuer.private.example.json",
    "examples/client.json",
    *(f"examples/{name}/invoice.json" for name in DEMOS),
}
PUBLIC_PDFS = {f"examples/{name}/{name}.pdf" for name in DEMOS}
PRIVATE_DIRS = {"outs", "clients", "private", "output", ".aws", ".ssh", ".codex", ".agents"}
CREDENTIAL = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----|(?:AKIA|ASIA)[A-Z0-9]{16}\b"
    rb"|github_pat_[A-Za-z0-9_]{40,}|gh[pousr]_[A-Za-z0-9]{30,}"
    rb"|(?:postgres(?:ql)?|mysql|redis|mongodb)://[^ \r\n:@]+:[^ \r\n]+@"
    rb"""|(?i:(?:api_key|secret|password|access_token)["']?\s*[:=]\s*["'][^'"\s]{8,})"""
)


def private_path(path: PurePosixPath) -> bool:
    name = path.name.casefold()
    return (
        any(part.casefold() in PRIVATE_DIRS for part in path.parts)
        or (name.startswith(".env") and name != ".env.example")
        or name.endswith((".private.json", ".key", ".pem", ".pfx", ".p12", ".csv", ".sqlite", ".db"))
    )


def check_checkout() -> list[str]:
    names = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
    )
    files = {ROOT / name.decode() for name in names.split(b"\0") if name}
    errors = []
    for path in sorted(files):
        rel = path.relative_to(ROOT).as_posix()
        if path.is_symlink() or private_path(path.relative_to(ROOT)):
            errors.append(f"Private or linked file: {rel}")
            continue
        if not path.is_file():
            continue  # Unstaged deletion.
        suffix = path.suffix.casefold()
        if (
            (suffix == ".json" and rel not in PUBLIC_JSON)
            or (suffix == ".pdf" and rel not in PUBLIC_PDFS)
            or suffix in {".zip", ".whl", ".gz"}
        ):
            errors.append(f"Unexpected data or archive: {rel}")
        if CREDENTIAL.search(path.read_bytes()):
            errors.append(f"Possible credential in {rel}")
        if suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                target = link.partition("#")[0]
                if target and not target.startswith(("https://", "http://", "mailto:")):
                    local = (path.parent / target).resolve()
                    if local not in files or not local.is_file():
                        errors.append(f"Missing local link in {rel}: {target}")
    issuer = json.loads((ROOT / "config/issuer.public.json").read_text(encoding="utf-8"))
    if issuer["payment"].get("redacted") is not True:
        errors.append("Public issuer must be redacted.")
    for name in DEMOS:
        invoice = ROOT / "examples" / name / "invoice.json"
        raw = json.loads(invoice.read_text(encoding="utf-8"))
        if raw.get("redacted") is not True or raw.get("invoiceNumber") != name:
            errors.append(f"Check public invoice {name}.")
    return errors


def check_build(folder: Path) -> list[str]:
    errors = []
    for file in sorted(folder.iterdir()):
        if file.is_dir():
            paths = [p.relative_to(file).as_posix() for p in file.rglob("*") if p.is_file()]
        elif file.suffix == ".whl":
            with ZipFile(file) as wheel:
                paths = wheel.namelist()
        elif file.name.endswith(".tar.gz"):
            with tarfile.open(file) as source:
                paths = source.getnames()
        else:
            continue
        for name in paths:
            member = PurePosixPath(name)
            if (
                private_path(member)
                or member.suffix.lower() == ".pdf"
                or (member.suffix.lower() == ".json" and member.name != "issuer.public.json")
            ):
                errors.append(f"Unexpected data in {file.name}: {name}")
        for required in (
            "config/issuer.public.json",
            "assets/logos/idsl-symbol-color.svg",
            "assets/icons/LICENSE",
        ):
            if not any(name.endswith(required) for name in paths):
                errors.append(f"Missing {required} in {file.name}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, help="Also inspect a directory of native and Python builds.")
    args = parser.parse_args()
    errors = check_checkout()
    if args.dist:
        errors.extend(check_build(args.dist))
    if errors:
        print("\n".join(errors))
        return 1
    print("Release checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
