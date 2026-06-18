"""Generate the handwriting template PDF.

Layout per cell:
    ┌─────────────────────────────┐
    │ U+nnnn   (label)            │
    │                             │
    │ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │  ← cap-height guide
    │                             │
    │ ─────────────────────────── │  ← baseline (solid, darker)
    │                             │
    │  글자                       │  ← printed reference (very light)
    └─────────────────────────────┘

Four black square fiducial markers are placed at the page corners so
scan_processor.py can detect the page rotation/scale.
"""
import argparse
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .characters import all_input_chars
from .utils import load_config, ensure_dir


def _register_korean_font():
    """Try to register a Korean-capable system font for the reference printout.

    Falls back silently if not found — labels stay ASCII-only then.
    """
    candidates = [
        r"C:\Windows\Fonts\malgun.ttf",
        r"C:\Windows\Fonts\malgunbd.ttf",
        r"C:\Windows\Fonts\gulim.ttc",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                pdfmetrics.registerFont(TTFont("KRRef", p))
                return "KRRef"
            except Exception:
                continue
    return None


def _draw_fiducial(c, x_mm, y_mm, size_mm):
    c.setFillColorRGB(0, 0, 0)
    c.rect(x_mm * mm, y_mm * mm, size_mm * mm, size_mm * mm, fill=1, stroke=0)


def _draw_cell(c, x, y, w, h, label_text, ref_char, baseline_ratio,
               guide_color_hex, label_size, ref_font):
    # cell border (very light)
    c.setStrokeColorRGB(0.8, 0.8, 0.8)
    c.setLineWidth(0.3)
    c.rect(x, y, w, h, stroke=1, fill=0)

    # label (top-left)
    c.setFillColorRGB(0.45, 0.45, 0.45)
    c.setFont("Helvetica", label_size)
    c.drawString(x + 1 * mm, y + h - (label_size + 1), label_text)

    # baseline (solid)
    baseline_y = y + h * (1 - baseline_ratio)
    cr = int(guide_color_hex[1:3], 16) / 255
    cg = int(guide_color_hex[3:5], 16) / 255
    cb = int(guide_color_hex[5:7], 16) / 255
    c.setStrokeColorRGB(cr, cg, cb)
    c.setLineWidth(0.5)
    c.line(x + 0.5 * mm, baseline_y, x + w - 0.5 * mm, baseline_y)

    # cap-height guide (dashed, lighter)
    cap_y = baseline_y + (h * baseline_ratio * 0.75)
    c.setDash(1, 2)
    c.setLineWidth(0.3)
    c.line(x + 0.5 * mm, cap_y, x + w - 0.5 * mm, cap_y)
    c.setDash()  # reset

    # reference glyph faintly behind
    if ref_font and ref_char and ref_char != " ":
        c.setFillColorRGB(0.85, 0.85, 0.85)
        ref_size = (h * baseline_ratio) * 0.95
        c.setFont(ref_font, ref_size)
        # measured width may not be accurate for Korean — best effort centering
        tw = c.stringWidth(ref_char, ref_font, ref_size)
        c.drawString(x + (w - tw) / 2, baseline_y, ref_char)


def generate(config_path="config.yaml", output_path=None):
    cfg = load_config(config_path)
    tcfg = cfg["template"]
    chars = all_input_chars()

    out_dir = ensure_dir(cfg["paths"]["templates_dir"])
    if output_path is None:
        output_path = out_dir / f"{cfg['font']['family_name']}_template.pdf"
    output_path = Path(output_path)

    c = canvas.Canvas(str(output_path), pagesize=A4)
    page_w_mm, page_h_mm = 210, 297

    ref_font = _register_korean_font()

    cols = tcfg["cols"]
    cell_mm = tcfg["cell_size_mm"]
    margin = tcfg["margin_mm"]
    marker_mm = cfg["scan"]["marker_size_mm"]

    usable_w_mm = page_w_mm - 2 * margin
    rows_per_page = int((page_h_mm - 2 * margin - 10) // cell_mm)
    cells_per_page = cols * rows_per_page

    # adjust cell width to fill usable width
    cell_w_mm = usable_w_mm / cols

    page_num = 1
    idx = 0
    while idx < len(chars):
        # corner fiducials
        _draw_fiducial(c, margin - marker_mm - 1, margin - marker_mm - 1, marker_mm)
        _draw_fiducial(c, page_w_mm - margin + 1, margin - marker_mm - 1, marker_mm)
        _draw_fiducial(c, margin - marker_mm - 1, page_h_mm - margin + 1, marker_mm)
        _draw_fiducial(c, page_w_mm - margin + 1, page_h_mm - margin + 1, marker_mm)

        # page header
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(margin * mm, (page_h_mm - margin + 2) * mm,
                     f"{cfg['font']['family_name']} — page {page_num}")
        c.setFont("Helvetica", 7)
        c.setFillColorRGB(0.5, 0.5, 0.5)
        c.drawString(margin * mm, (page_h_mm - margin - 2) * mm,
                     "Write each character INSIDE the cell, sitting on the solid baseline.")

        for r in range(rows_per_page):
            for col in range(cols):
                if idx >= len(chars):
                    break
                ch = chars[idx]
                cp = ord(ch)
                x = (margin + col * cell_w_mm) * mm
                y = (page_h_mm - margin - 6 - (r + 1) * cell_mm) * mm
                label = f"#{idx:04d} U+{cp:04X}"
                _draw_cell(c, x, y, cell_w_mm * mm, cell_mm * mm,
                           label, ch,
                           tcfg["baseline_ratio"],
                           tcfg["guide_color"],
                           tcfg["label_font_size"],
                           ref_font)
                idx += 1

        c.showPage()
        page_num += 1

    c.save()
    return output_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args()
    out = generate(args.config, args.output)
    print(f"Template written: {out}")


if __name__ == "__main__":
    main()
