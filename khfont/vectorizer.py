"""Bitmap → SVG path via the `potrace` CLI.

Reads work/glyphs_clean/*.png, writes work/glyphs_svg/*.svg and a
manifest JSON keyed by glyph id describing the resulting `d=` strings
plus the originating bitmap's viewBox.
"""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

from .utils import load_config, ensure_dir


def _find_potrace(cfg) -> str:
    candidate = cfg["vectorize"]["potrace_path"]
    if shutil.which(candidate):
        return candidate
    # Common Windows install locations
    for p in [r"C:\Program Files\potrace\potrace.exe",
              r"C:\Program Files (x86)\potrace\potrace.exe"]:
        if Path(p).exists():
            return p
    raise FileNotFoundError(
        "potrace not found. Install from https://potrace.sourceforge.net/ "
        "or set vectorize.potrace_path in config.yaml."
    )


def _bitmap_to_svg(png_path: Path, potrace_path: str, cfg) -> str:
    """Run potrace on a PNG. Returns the raw SVG string."""
    # potrace expects PBM input; convert via PIL
    img = Image.open(png_path).convert("L")
    bw = img.point(lambda p: 0 if p < cfg["normalize"]["binarize_threshold"] else 255, mode="1")
    with tempfile.TemporaryDirectory() as td:
        pbm = Path(td) / "in.pbm"
        svg = Path(td) / "out.svg"
        bw.save(pbm)
        cmd = [
            potrace_path,
            "-s",  # SVG
            "-o", str(svg),
            "-t", str(cfg["vectorize"]["turdsize"]),
            "-a", str(cfg["vectorize"]["alphamax"]),
        ]
        if not cfg["vectorize"]["optcurve"]:
            cmd.append("-n")
        cmd.append(str(pbm))
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"potrace failed: {res.stderr}")
        return svg.read_text(encoding="utf-8")


_VIEWBOX_RE = re.compile(r'viewBox="([\d\.\s\-]+)"')
_PATH_D_RE = re.compile(r'<path[^>]*\sd="([^"]+)"')
_TRANSFORM_RE = re.compile(r'<g[^>]*transform="([^"]+)"')


def parse_svg(svg_text: str) -> Dict:
    """Extract path d-strings + the viewBox + the group transform potrace emits."""
    vb_m = _VIEWBOX_RE.search(svg_text)
    if not vb_m:
        raise ValueError("no viewBox in potrace SVG")
    vb = [float(x) for x in vb_m.group(1).split()]
    paths = _PATH_D_RE.findall(svg_text)
    tr_m = _TRANSFORM_RE.search(svg_text)
    transform = tr_m.group(1) if tr_m else None
    return {"viewBox": vb, "paths": paths, "transform": transform}


def process(config_path="config.yaml"):
    cfg = load_config(config_path)
    src_dir = Path(cfg["paths"]["work_dir"]) / "glyphs_clean"
    out_dir = ensure_dir(Path(cfg["paths"]["work_dir"]) / "glyphs_svg")
    if not src_dir.exists():
        raise FileNotFoundError(f"No clean glyphs at {src_dir}")

    potrace = _find_potrace(cfg)
    manifest = {}
    count = 0
    for png in sorted(src_dir.glob("*.png")):
        svg_text = _bitmap_to_svg(png, potrace, cfg)
        (out_dir / png.with_suffix(".svg").name).write_text(svg_text, encoding="utf-8")
        manifest[png.stem] = parse_svg(svg_text)
        count += 1

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Vectorized {count} glyphs → {out_dir}")
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", default="config.yaml")
    args = ap.parse_args()
    process(args.config)


if __name__ == "__main__":
    main()
