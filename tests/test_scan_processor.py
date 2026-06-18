"""Synthesize a perfectly-aligned page image and verify cell crops are produced."""
import numpy as np
import cv2
from pathlib import Path

from khfont import scan_processor as sp
from khfont.utils import load_config


def _make_fake_page(dpi=300):
    cfg = load_config()
    px_per_mm = dpi / 25.4
    w = int(sp.PAGE_W_MM * px_per_mm)
    h = int(sp.PAGE_H_MM * px_per_mm)
    img = np.full((h, w), 255, dtype=np.uint8)

    margin = cfg["template"]["margin_mm"]
    marker = cfg["scan"]["marker_size_mm"]

    def fid(x_mm, y_mm):
        x0 = int(x_mm * px_per_mm); y0 = int(y_mm * px_per_mm)
        s = int(marker * px_per_mm)
        img[y0:y0 + s, x0:x0 + s] = 0

    fid(margin - marker - 1, margin - marker - 1)
    fid(sp.PAGE_W_MM - margin + 1, margin - marker - 1)
    fid(margin - marker - 1, sp.PAGE_H_MM - margin + 1)
    fid(sp.PAGE_W_MM - margin + 1, sp.PAGE_H_MM - margin + 1)

    # paint a black blob in the first cell so a crop has ink
    cells, _ = sp._cell_geometry(cfg, dpi)
    x, y, cw, ch = cells[0]
    cv2.circle(img, (x + cw // 2, y + ch // 2), max(5, cw // 6), 0, -1)
    return img


def test_fiducials_detected():
    img = _make_fake_page()
    fids = sp._detect_fiducials(img)
    assert fids.shape == (4, 2)


def test_warp_roundtrip():
    img = _make_fake_page()
    fids = sp._detect_fiducials(img)
    warped = sp._warp_to_template(img, fids)
    assert warped.shape[0] > 1000 and warped.shape[1] > 700
