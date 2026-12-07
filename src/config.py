"""Issuer configuration loader with strict public/private separation."""
from __future__ import annotations

import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = REPO_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
LOGOS_DIR = ASSETS_DIR / "logos"
CONFIG_DIR = REPO_ROOT / "config"

PUBLIC_CONFIG_PATH = CONFIG_DIR / "issuer.public.json"
PRIVATE_CONFIG_PATH = CONFIG_DIR / "issuer.private.json"
SIBLING_PRIVATE_CONFIG_PATH = (
    REPO_ROOT.parent
    / "brand-assets"
    / "final-assets"
    / "src"
    / "brand_kit"
    / "brand-config.private.json"
)


def get_outs_dir() -> Path:
    """Return the local client invoices root (overridable via IDSL_OUTS_DIR)."""
    env_dir = os.environ.get("IDSL_OUTS_DIR")
    return Path(env_dir).expanduser() if env_dir else (REPO_ROOT / "outs")


def deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def resolve_public_config_path(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit
    env_path = os.environ.get("IDSL_ISSUER_PUBLIC_CONFIG")
    return Path(env_path).expanduser() if env_path else PUBLIC_CONFIG_PATH


def resolve_private_config_path(explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.exists() else None
    env_path = os.environ.get("IDSL_ISSUER_PRIVATE_CONFIG")
    if env_path:
        p = Path(env_path).expanduser()
        if p.exists():
            return p
    if PRIVATE_CONFIG_PATH.exists():
        return PRIVATE_CONFIG_PATH
    if SIBLING_PRIVATE_CONFIG_PATH.exists():
        return SIBLING_PRIVATE_CONFIG_PATH
    return None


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
    cfg = json.loads(pub.read_text(encoding="utf-8"))

    if include_private:
        priv = resolve_private_config_path(private_config_path)
        if priv is None:
            raise FileNotFoundError(
                "Private issuer config not found. Copy config/issuer.private.example.json "
                "to config/issuer.private.json (gitignored), set IDSL_ISSUER_PRIVATE_CONFIG, "
                "or pass --redacted for a public demo build."
            )
        cfg = deep_merge(cfg, json.loads(priv.read_text(encoding="utf-8")))

    return cfg
