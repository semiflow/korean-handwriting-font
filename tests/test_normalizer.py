import numpy as np
import cv2

from khfont.glyph_normalizer import normalize_one


def test_blank_input_returns_white_canvas():
    src = np.full((100, 100), 255, dtype=np.uint8)
    out = normalize_one(src, out_size=128, margin_ratio=0.1)
    assert out.shape == (128, 128)
    assert (out == 255).all()


def test_inked_input_is_centered():
    src = np.full((200, 200), 255, dtype=np.uint8)
    # off-center black square
    src[20:60, 20:60] = 0
    out = normalize_one(src, out_size=128, margin_ratio=0.1)
    assert out.shape == (128, 128)
    # ink (low values) should be roughly centered
    ys, xs = np.where(out < 128)
    assert xs.size > 0
    cx = xs.mean(); cy = ys.mean()
    assert abs(cx - 64) < 10
    assert abs(cy - 64) < 10
