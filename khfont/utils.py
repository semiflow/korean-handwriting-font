"""Common helpers: config loader, path helpers, glyph ID encoding."""
from pathlib import Path
import yaml


def load_config(config_path="config.yaml"):
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def project_root(config_path="config.yaml"):
    return Path(config_path).resolve().parent


def ensure_dir(p):
    p = Path(p)
    p.mkdir(parents=True, exist_ok=True)
    return p


def glyph_id(codepoint: int) -> str:
    """Stable filename-safe ID for a codepoint."""
    return f"U{codepoint:05X}"


def parse_glyph_id(id_str: str) -> int:
    if not id_str.startswith("U"):
        raise ValueError(f"bad glyph id: {id_str}")
    return int(id_str[1:], 16)
