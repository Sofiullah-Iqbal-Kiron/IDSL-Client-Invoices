"""Issuer configuration loader with strict public/private separation."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

PACKAGE = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE.parents[1]
RESOURCES = PACKAGE / "resources" if (PACKAGE / "resources").is_dir() else REPO_ROOT
ASSETS_DIR = RESOURCES / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
LOGOS_DIR = ASSETS_DIR / "logos"
PUBLIC_CONFIG_PATH = RESOURCES / "config/issuer.public.json"


def preferences() -> QSettings:
    return QSettings("IDSL", "IDSL Invoices")


def default_workspace() -> Path:
    explicit = os.environ.get("IDSL_WORKSPACE") or preferences().value("workspace")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if getattr(sys, "frozen", False):
        for parent in Path(sys.executable).resolve().parents[:6]:
            if (parent / "config/issuer.public.json").is_file() and (parent / "outs").is_dir():
                return parent
    elif RESOURCES == REPO_ROOT and (REPO_ROOT / "pyproject.toml").is_file():
        return REPO_ROOT
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(location) / "IDSL" / "IDSL Invoices"


def get_outs_dir(root: Path | None = None) -> Path:
    return (
        Path(os.environ.get("IDSL_OUTS_DIR") or (root or default_workspace()) / "outs").expanduser().resolve()
    )


def private_path(root: Path | None = None) -> Path:
    path = (
        os.environ.get("IDSL_ISSUER_PRIVATE_CONFIG")
        or (root or default_workspace()) / "config/issuer.private.json"
    )
    return Path(path).expanduser().resolve()


def in_examples(path: Path) -> bool:
    """Recognize checkout examples even when running the installed or frozen CLI."""
    path = path.resolve()
    return any(
        parent.name == "examples"
        and (parent.parent == REPO_ROOT or (parent.parent / "pyproject.toml").is_file())
        for parent in path.parents
    )


def deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def validate_issuer(data: dict) -> dict:
    """Reject malformed overrides before a settings form or PDF uses them."""
    if not isinstance(data, dict):
        raise TypeError("Issuer settings must be a JSON object.")
    for key in ("brand", "contact", "payment", "signatory"):
        block = data.get(key, {})
        if not isinstance(block, dict):
            raise TypeError(f"Issuer '{key}' must be an object.")
        for name, value in block.items():
            if key == "payment" and name == "redacted":
                if not isinstance(value, bool):
                    raise TypeError("Payment redaction must be true or false.")
            elif key == "payment" and name == "bank":
                if not isinstance(value, dict) or any(not isinstance(v, str) for v in value.values()):
                    raise TypeError("Bank settings must be an object of text fields.")
            elif not isinstance(value, str):
                raise TypeError(f"Issuer '{key}.{name}' must be text.")
    return data


def resolve_public_config_path(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit
    env_path = os.environ.get("IDSL_ISSUER_PUBLIC_CONFIG")
    return Path(env_path).expanduser() if env_path else PUBLIC_CONFIG_PATH


def load_issuer_config(
    *,
    include_private: bool = True,
    public_config_path: Path | None = None,
    private_config_path: Path | None = None,
) -> dict:
    """Load public IDSL issuer config, optionally merged with local private bank/MFS details."""
    pub = resolve_public_config_path(public_config_path)
    if not pub.exists():
        raise FileNotFoundError(f"Public issuer config missing: {pub}")
    cfg = validate_issuer(json.loads(pub.read_text(encoding="utf-8")))
    if not all(key in cfg for key in ("brand", "contact", "payment", "signatory")):
        raise ValueError("Public issuer settings are incomplete.")
    cfg["payment"]["redacted"] = True

    if include_private:
        priv = private_config_path or private_path()
        if not priv.is_file():
            raise FileNotFoundError(
                "Private issuer config not found. Copy config/issuer.private.example.json "
                "to config/issuer.private.json (gitignored), set IDSL_ISSUER_PRIVATE_CONFIG, "
                "or pass --redacted for a public demo build."
            )
        cfg = deep_merge(cfg, validate_issuer(json.loads(priv.read_text(encoding="utf-8"))))

    return cfg
