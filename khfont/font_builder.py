"""Build a TTF from the vectorized handwriting + composition plan.

Reads work/glyphs_svg/manifest.json and emits output/<family>.ttf.

Pipeline:
  1. Load manifest (per-jamo SVG path data + viewBox).
  2. Build a defcon UFO Font in memory.
  3. For each plan (jamo standalone, ASCII char, composed syllable),
     draw component paths into a UFO Glyph via the glyph pen, applying
     the placement transform.
  4. Compile via ufo2ft.compileTTF.

Two build modes (config.build.mode):
  - "compose": emit 11172 syllables + jamo + ASCII (default)
  - "direct": only emit glyphs that have an SVG (no composition)
"""
import argparse
import json
import re
from pathlib import Path
from typing import Dict, Optional, Tuple  # noqa: F401

from defcon import Font, Glyph
from ufo2ft import compileTTF

from .characters import (
    INITIALS_COMPAT, VOWELS_COMPAT, FINALS_COMPAT,
    ASCII_BASIC, all_input_chars,
)
from .jamo_composer import (
    plan_all_syllables, plan_simple_glyph, SyllablePlan, JitterConfig,
)
from .utils import load_config, ensure_dir, glyph_id


# ---------- SVG path parser → pen ----------
_TOKEN_RE = re.compile(r'[MLCZmlcz]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')


def draw_svg_path(d: str, pen, transform=None):
    """Draw an SVG path d-string to a fontTools/defcon-compatible pen.

    Supports M/L/C/Z (absolute and relative) — the subset potrace emits.
    `transform` is an optional callable (x, y) → (x', y').
    """
    tx = transform or (lambda p: p)
    tokens = _TOKEN_RE.findall(d)
    i = 0
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    last_cmd = None
    path_open = False

    def take():
        nonlocal i
        v = float(tokens[i]); i += 1
        return v

    while i < len(tokens):
        tok = tokens[i]
        if tok in "MmLlCcZz":
            cmd = tok; i += 1
        else:
            # implicit continuation: M→L, m→l
            cmd = {"M": "L", "m": "l"}.get(last_cmd, last_cmd)
            if cmd is None:
                raise ValueError(f"unexpected token: {tok}")

        if cmd in ("M", "m"):
            x = take(); y = take()
            if cmd == "m":
                x += cur[0]; y += cur[1]
            if path_open:
                # Some SVGs leave a path open; close it implicitly is wrong —
                # potrace always closes, so this branch shouldn't fire.
                pass
            pen.moveTo(tx((x, y)))
            cur = (x, y); start = (x, y); path_open = True
        elif cmd in ("L", "l"):
            x = take(); y = take()
            if cmd == "l":
                x += cur[0]; y += cur[1]
            pen.lineTo(tx((x, y))); cur = (x, y)
        elif cmd in ("C", "c"):
            x1 = take(); y1 = take()
            x2 = take(); y2 = take()
            x = take(); y = take()
            if cmd == "c":
                x1 += cur[0]; y1 += cur[1]
                x2 += cur[0]; y2 += cur[1]
                x += cur[0]; y += cur[1]
            pen.curveTo(tx((x1, y1)), tx((x2, y2)), tx((x, y)))
            cur = (x, y)
        elif cmd in ("Z", "z"):
            pen.closePath(); cur = start; path_open = False
        else:
            raise ValueError(f"unsupported SVG command: {cmd}")
        last_cmd = cmd


# ---------- ink bbox (replaces using SVG viewBox for placement) ----------

class _BBoxPen:
    """Pen that records the min/max coords of every drawn point."""
    def __init__(self):
        self.min_x = float("inf"); self.min_y = float("inf")
        self.max_x = float("-inf"); self.max_y = float("-inf")
    def _push(self, p):
        if p[0] < self.min_x: self.min_x = p[0]
        if p[1] < self.min_y: self.min_y = p[1]
        if p[0] > self.max_x: self.max_x = p[0]
        if p[1] > self.max_y: self.max_y = p[1]
    def moveTo(self, p):  self._push(p)
    def lineTo(self, p):  self._push(p)
    def curveTo(self, p1, p2, p3): self._push(p1); self._push(p2); self._push(p3)
    def closePath(self):  pass


def compute_ink_bbox(d_strings) -> Optional[Tuple[float, float, float, float]]:
    """Tight bounding box of the actual path coordinates.

    potrace emits paths whose coords are in its own internal space (10×
    viewBox, math-y-up). We work in this space throughout — both source
    bbox and the on-pen drawing — so the scaling factor cancels out and
    no axis flip is needed when mapping into em-space (which is also
    y-up).
    """
    pen = _BBoxPen()
    for d in d_strings:
        draw_svg_path(d, pen)
    if pen.min_x == float("inf"):
        return None
    return (pen.min_x, pen.min_y, pen.max_x, pen.max_y)


# ---------- composition / drawing ----------

def _emit_component(pen, manifest_entry: Dict,
                    target_box: Tuple[float, float, float, float],
                    em_box: Tuple[float, float, float, float],
                    anchor: Tuple[str, str] = ("center", "bottom")):
    """Draw one jamo's SVG paths into the glyph, mapped into target_box.

    Uses the actual ink bbox (not viewBox) so handwriting whitespace
    padding does not push glyphs off the baseline. `anchor` controls
    how the scaled ink is positioned within the target box:

        h ∈ {"left", "center", "right"}
        v ∈ {"top",  "center", "bottom"}

    A vertical-vowel syllable uses ("left", "bottom") for the vowel so
    it tucks against the consonant on its left instead of drifting to
    the right edge of the V column.
    """
    ink = compute_ink_bbox(manifest_entry["paths"])
    if ink is None:
        return False
    bb_x0, bb_y0, bb_x1, bb_y1 = ink
    bb_w = bb_x1 - bb_x0
    bb_h = bb_y1 - bb_y0
    if bb_w <= 0 or bb_h <= 0:
        return False

    em_x0, em_y0, em_x1, em_y1 = em_box
    em_w = em_x1 - em_x0
    em_h = em_y1 - em_y0
    tx0 = em_x0 + target_box[0] * em_w
    ty0 = em_y0 + target_box[1] * em_h
    tx1 = em_x0 + target_box[2] * em_w
    ty1 = em_y0 + target_box[3] * em_h

    s = min((tx1 - tx0) / bb_w, (ty1 - ty0) / bb_h)
    out_w = bb_w * s
    out_h = bb_h * s

    h_anchor, v_anchor = anchor
    if h_anchor == "left":
        ox = tx0
    elif h_anchor == "right":
        ox = tx1 - out_w
    else:  # "center"
        ox = tx0 + ((tx1 - tx0) - out_w) / 2

    if v_anchor == "top":
        oy = ty1 - out_h
    elif v_anchor == "center":
        oy = ty0 + ((ty1 - ty0) - out_h) / 2
    else:  # "bottom"
        oy = ty0

    def tf(p):
        # path-coord y is already math-y-up (same as em); no flip.
        return ((p[0] - bb_x0) * s + ox,
                (p[1] - bb_y0) * s + oy)

    for d in manifest_entry["paths"]:
        draw_svg_path(d, pen, transform=tf)
    return True


def _draw_plan(glyph: Glyph, plan: SyllablePlan,
               manifest: Dict[str, Dict],
               jamo_id_lookup: Dict[str, str],
               em_box: Tuple[float, float, float, float],
               advance: int):
    pen = glyph.getPen()
    drew_any = False
    for jamo_char, target_box, anchor in plan.components:
        entry_id = jamo_id_lookup.get(jamo_char)
        if entry_id is None:
            continue
        entry = manifest.get(entry_id)
        if entry is None:
            continue
        if _emit_component(pen, entry, target_box, em_box, anchor):
            drew_any = True
    glyph.unicode = plan.codepoint
    glyph.width = advance        # uniform advance width across every glyph
    return drew_any


def build(config_path="config.yaml"):
    cfg = load_config(config_path)
    fcfg = cfg["font"]
    bcfg = cfg["build"]
    svg_dir = Path(cfg["paths"]["work_dir"]) / "glyphs_svg"
    manifest_path = svg_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"vectorizer manifest missing: {manifest_path}")
    manifest: Dict[str, Dict] = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Map character → manifest entry key (we keyed by U{codepoint:05X})
    jamo_id_lookup = {ch: glyph_id(ord(ch)) for ch in all_input_chars()}

    # ----- build UFO -----
    font = Font()
    info = font.info
    info.familyName = fcfg["family_name"]
    info.styleName = fcfg["style_name"]
    info.versionMajor = int(str(fcfg["version"]).split(".")[0])
    info.versionMinor = int(str(fcfg["version"]).split(".")[1]) if "." in str(fcfg["version"]) else 0
    info.unitsPerEm = fcfg["units_per_em"]
    info.ascender = fcfg["ascender"]
    info.descender = fcfg["descender"]
    info.capHeight = fcfg["cap_height"]
    info.xHeight = fcfg["x_height"]
    info.copyright = fcfg.get("copyright", "")

    # required .notdef
    notdef = font.newGlyph(".notdef")
    notdef.width = fcfg["default_advance"]
    pen = notdef.getPen()
    pen.moveTo((50, 0)); pen.lineTo((950, 0)); pen.lineTo((950, fcfg["cap_height"]))
    pen.lineTo((50, fcfg["cap_height"])); pen.closePath()
    pen.moveTo((100, 50)); pen.lineTo((900, 50)); pen.lineTo((900, fcfg["cap_height"] - 50))
    pen.lineTo((100, fcfg["cap_height"] - 50)); pen.closePath()

    em_box = tuple(bcfg["glyph_em_box"])  # x0, y0, x1, y1
    advance = fcfg["default_advance"]

    # ----- enumerate plans -----
    plans = []

    # standalone compat jamo (still useful as fallback / direct mode)
    for ch in INITIALS_COMPAT + VOWELS_COMPAT + FINALS_COMPAT:
        plans.append(plan_simple_glyph(ord(ch)))
    # ASCII
    for ch in ASCII_BASIC:
        if ch == " ":
            continue
        plans.append(plan_simple_glyph(ord(ch)))
    # composed syllables (if mode allows)
    if bcfg["mode"] == "compose":
        jcfg = bcfg.get("jitter") or {}
        jitter = JitterConfig(
            enabled=bool(jcfg.get("enabled", False)),
            position_strength=float(jcfg.get("position_strength", 0.015)),
            scale_strength=float(jcfg.get("scale_strength", 0.025)),
        )
        plans.extend(plan_all_syllables(jitter=jitter))

    # ----- draw -----
    skipped = 0
    for plan in plans:
        # name glyphs by AGL-style "uniXXXX"
        gname = f"uni{plan.codepoint:04X}"
        if gname in font:
            continue
        g = font.newGlyph(gname)
        drew = _draw_plan(g, plan, manifest, jamo_id_lookup, em_box, advance)
        if not drew:
            del font[gname]
            skipped += 1

    # space glyph (advance only)
    space = font.newGlyph("space")
    space.unicode = ord(" ")
    space.width = int(advance * 0.4)

    # ----- compile -----
    out_dir = ensure_dir(cfg["paths"]["output_dir"])
    ttf_path = Path(out_dir) / f"{fcfg['family_name']}.ttf"
    print(f"compiling {len(font)} glyphs (skipped {skipped} for missing components)…")
    ttf = compileTTF(font)
    ttf.save(str(ttf_path))
    print(f"Wrote {ttf_path}")
    return ttf_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", default="config.yaml")
    args = ap.parse_args()
    build(args.config)


if __name__ == "__main__":
    main()
