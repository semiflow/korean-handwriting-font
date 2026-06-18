"""Normalize raw cropped glyph bitmaps:

  binarize  →  denoise  →  find ink bbox  →  center on canvas  →  resize.

Reads work/glyphs_raw/*.png, writes work/glyphs_clean/*.png.
The clean bitmaps are square (cfg.normalize.out_size px) with consistent
margins, ready to feed into potrace.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np

from .utils import load_config, ensure_dir


def _binarize(gray: np.ndarray) -> np.ndarray:
    """Return uint8 mask (255=ink, 0=background)."""
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, th = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # remove tiny noise specks
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, kernel)
    return th


def _ink_bbox(mask: np.ndarray):
    ys, xs = np.where(mask > 0)
    if xs.size == 0 or ys.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def normalize_one(src_img: np.ndarray, out_size: int, margin_ratio: float) -> np.ndarray:
    """Return uint8 bitmap (out_size x out_size, white background, black ink)."""
    if src_img.ndim == 3:
        src_img = cv2.cvtColor(src_img, cv2.COLOR_BGR2GRAY)
    mask = _binarize(src_img)
    bbox = _ink_bbox(mask)

    canvas = np.full((out_size, out_size), 255, dtype=np.uint8)
    if bbox is None:
        return canvas

    x0, y0, x1, y1 = bbox
    crop = mask[y0:y1 + 1, x0:x1 + 1]
    ch, cw = crop.shape
    if ch == 0 or cw == 0:
        return canvas

    inner = int(out_size * (1 - 2 * margin_ratio))
    scale = inner / max(ch, cw)
    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))
    resized = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA)

    # paste centered, inverting back to black-ink-on-white
    inv = 255 - resized
    ox = (out_size - new_w) // 2
    oy = (out_size - new_h) // 2
    canvas[oy:oy + new_h, ox:ox + new_w] = inv
    return canvas


def process(config_path="config.yaml"):
    cfg = load_config(config_path)
    src_dir = Path(cfg["paths"]["work_dir"]) / "glyphs_raw"
    out_dir = ensure_dir(Path(cfg["paths"]["work_dir"]) / "glyphs_clean")
    out_size = cfg["normalize"]["out_size"]
    margin_ratio = cfg["normalize"]["margin_ratio"]

    if not src_dir.exists():
        raise FileNotFoundError(f"No raw glyphs at {src_dir} — run scan_processor first.")

    count = 0
    for png in sorted(src_dir.glob("*.png")):
        img = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        out = normalize_one(img, out_size, margin_ratio)
        cv2.imwrite(str(out_dir / png.name), out)
        count += 1
    print(f"Normalized {count} glyphs to {out_dir}")
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", default="config.yaml")
    args = ap.parse_args()
    process(args.config)


if __name__ == "__main__":
    main()
