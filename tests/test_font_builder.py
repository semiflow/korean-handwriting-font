"""Smoke test the font builder with a synthetic single-glyph manifest."""
import json
from pathlib import Path

import pytest

from khfont.font_builder import draw_svg_path, build
from khfont.utils import load_config


class _RecPen:
    def __init__(self): self.ops = []
    def moveTo(self, p): self.ops.append(("M", p))
    def lineTo(self, p): self.ops.append(("L", p))
    def curveTo(self, p1, p2, p3): self.ops.append(("C", p1, p2, p3))
    def closePath(self): self.ops.append(("Z",))


def test_svg_path_parser_handles_M_L_C_Z():
    pen = _RecPen()
    draw_svg_path("M 0 0 L 10 0 C 10 5 15 10 20 10 Z", pen)
    kinds = [op[0] for op in pen.ops]
    assert kinds == ["M", "L", "C", "Z"]


def test_relative_commands():
    pen = _RecPen()
    draw_svg_path("m 5 5 l 5 0 l 0 5 z", pen)
    assert pen.ops[0] == ("M", (5.0, 5.0))
    assert pen.ops[1] == ("L", (10.0, 5.0))
    assert pen.ops[2] == ("L", (10.0, 10.0))
    assert pen.ops[3] == ("Z",)


def test_build_minimal_font(tmp_path, monkeypatch):
    # Construct a fake manifest covering ASCII 'A' so a TTF can be built.
    cfg = load_config()
    work = Path(cfg["paths"]["work_dir"]) / "glyphs_svg"
    work.mkdir(parents=True, exist_ok=True)
    manifest = {
        f"U{ord('A'):05X}": {
            "viewBox": [0, 0, 100, 100],
            "paths": ["M 20 20 L 80 20 L 80 80 L 20 80 Z"],
            "transform": None
        }
    }
    (work / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    try:
        ttf = build()
        assert Path(ttf).exists()
        assert Path(ttf).stat().st_size > 1000
    finally:
        # leave manifest behind for inspection — tests run from project root
        pass
