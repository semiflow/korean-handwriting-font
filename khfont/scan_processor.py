"""Convert a scanned/filled template (PDF or images) into per-glyph PNGs.

Pipeline per page:
  1. Render page to grayscale image (PyMuPDF for PDF, Pillow for image files).
  2. Detect 4 corner fiducial markers → compute perspective transform that
     maps the scan back to template coordinates.
  3. Iterate the same cell grid the template generator used, crop each cell,
     binarize, save as work/glyphs_raw/U{codepoint}.png.

The result mirrors the order of characters.all_input_chars().
"""
import argparse
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np

from .characters import all_input_chars
from .utils import load_config, ensure_dir, glyph_id


# A4 mm
PAGE_W_MM, PAGE_H_MM = 210.0, 297.0


def _load_pages(input_path: Path, dpi: int = 300) -> List[np.ndarray]:
    """Return list of grayscale numpy arrays, one per page."""
    pages = []
    if input_path.suffix.lower() == ".pdf":
        import fitz  # PyMuPDF
        doc = fitz.open(str(input_path))
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        for page in doc:
            pix = page.get_pixmap(matrix=mat, colorspace=fitz.csGRAY)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
            pages.append(arr.copy())
        doc.close()
    else:
        img = cv2.imread(str(input_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise IOError(f"Could not read image: {input_path}")
        pages.append(img)
    return pages


def _detect_fiducials(gray: np.ndarray) -> np.ndarray:
    """Find 4 large dark squares near the page corners.

    Returns 4x2 array of (x, y) in scan pixels, ordered TL, TR, BL, BR.
    """
    h, w = gray.shape
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # close gaps
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE,
                              cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    candidates = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < (w * h) * 0.0001 or area > (w * h) * 0.01:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.04 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            x, y, ww, hh = cv2.boundingRect(approx)
            aspect = ww / hh if hh else 0
            if 0.7 < aspect < 1.3:
                cx, cy = x + ww / 2, y + hh / 2
                candidates.append((cx, cy, area))

    if len(candidates) < 4:
        raise RuntimeError(
            f"only {len(candidates)} fiducial markers found (need 4). "
            "Ensure the scan includes the full page including corner markers."
        )

    # Pick the 4 closest to the page corners
    corners_target = [(0, 0), (w, 0), (0, h), (w, h)]
    chosen = []
    for tx, ty in corners_target:
        best = min(candidates, key=lambda c: (c[0] - tx) ** 2 + (c[1] - ty) ** 2)
        chosen.append((best[0], best[1]))
    return np.array(chosen, dtype=np.float32)


def _warp_to_template(gray: np.ndarray, fiducials: np.ndarray, dpi: int = 300) -> np.ndarray:
    """Apply perspective transform so the output matches a clean A4 at given DPI."""
    px_per_mm = dpi / 25.4
    out_w = int(PAGE_W_MM * px_per_mm)
    out_h = int(PAGE_H_MM * px_per_mm)
    cfg = load_config()
    margin = cfg["template"]["margin_mm"]
    marker = cfg["scan"]["marker_size_mm"]
    # template fiducial centers (mm)
    tl = ((margin - marker - 1) + marker / 2, (margin - marker - 1) + marker / 2)
    tr = ((PAGE_W_MM - margin + 1) + marker / 2, (margin - marker - 1) + marker / 2)
    bl = ((margin - marker - 1) + marker / 2, (PAGE_H_MM - margin + 1) + marker / 2)
    br = ((PAGE_W_MM - margin + 1) + marker / 2, (PAGE_H_MM - margin + 1) + marker / 2)
    dst = np.array([
        [tl[0] * px_per_mm, tl[1] * px_per_mm],
        [tr[0] * px_per_mm, tr[1] * px_per_mm],
        [bl[0] * px_per_mm, bl[1] * px_per_mm],
        [br[0] * px_per_mm, br[1] * px_per_mm],
    ], dtype=np.float32)
    M = cv2.getPerspectiveTransform(fiducials, dst)
    warped = cv2.warpPerspective(gray, M, (out_w, out_h),
                                 flags=cv2.INTER_LINEAR,
                                 borderValue=255)
    return warped


def _cell_geometry(cfg, dpi):
    """Replicate template_generator's grid layout in pixel coordinates."""
    px_per_mm = dpi / 25.4
    tcfg = cfg["template"]
    cols = tcfg["cols"]
    cell_mm = tcfg["cell_size_mm"]
    margin = tcfg["margin_mm"]
    usable_w_mm = PAGE_W_MM - 2 * margin
    cell_w_mm = usable_w_mm / cols
    rows_per_page = int((PAGE_H_MM - 2 * margin - 10) // cell_mm)

    cells = []  # list of (col, row) pixel rects (x, y, w, h)
    for r in range(rows_per_page):
        for col in range(cols):
            x_mm = margin + col * cell_w_mm
            y_mm = margin + 6 + r * cell_mm  # top-down in pixel space
            cells.append((int(x_mm * px_per_mm), int(y_mm * px_per_mm),
                          int(cell_w_mm * px_per_mm), int(cell_mm * px_per_mm)))
    return cells, rows_per_page * cols


def _crop_cell(warped: np.ndarray, rect: Tuple[int, int, int, int],
               pad_ratio: float = 0.12) -> np.ndarray:
    x, y, w, h = rect
    # shrink rectangle slightly to drop the border + label area
    px = int(w * pad_ratio)
    py_top = int(h * 0.20)  # exclude label band
    py_bot = int(h * pad_ratio)
    x0, x1 = x + px, x + w - px
    y0, y1 = y + py_top, y + h - py_bot
    return warped[max(0, y0):y1, max(0, x0):x1].copy()


def process(config_path="config.yaml", input_glob="*"):
    cfg = load_config(config_path)
    in_dir = Path(cfg["paths"]["input_dir"])
    work_dir = ensure_dir(Path(cfg["paths"]["work_dir"]) / "glyphs_raw")
    chars = all_input_chars()

    inputs = sorted([p for p in in_dir.glob(input_glob)
                     if p.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")])
    if not inputs:
        raise FileNotFoundError(f"No scan files found under {in_dir}")

    dpi = 300
    cells, cells_per_page = _cell_geometry(cfg, dpi)

    global_idx = 0
    saved = 0
    for src in inputs:
        print(f"-> {src.name}")
        for page_no, gray in enumerate(_load_pages(src, dpi=dpi)):
            try:
                fiducials = _detect_fiducials(gray)
            except RuntimeError as e:
                print(f"   page {page_no + 1}: skipped ({e})")
                global_idx += cells_per_page  # advance so other pages line up
                continue
            warped = _warp_to_template(gray, fiducials, dpi=dpi)
            for rect in cells:
                if global_idx >= len(chars):
                    break
                cell_img = _crop_cell(warped, rect)
                ch = chars[global_idx]
                out_path = work_dir / f"{glyph_id(ord(ch))}.png"
                if cell_img.size > 0:
                    cv2.imwrite(str(out_path), cell_img)
                    saved += 1
                global_idx += 1
            if global_idx >= len(chars):
                break
        if global_idx >= len(chars):
            break
    print(f"Saved {saved} cell crops to {work_dir}")
    return saved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("-g", "--glob", default="*", help="filename glob inside input/")
    args = ap.parse_args()
    process(args.config, args.glob)


if __name__ == "__main__":
    main()
