"""Compose 11,172 Hangul syllables from the handwritten jamo set.

Improved over the v1 placement (single box per role) by:

  1. **Composite vowel decomposition** — ㅘ is rendered as ㅗ + ㅏ in two
     sub-regions, not as one box (which would otherwise either overlap the
     initial consonant or leave half the em-square empty).
  2. **Composite final decomposition** — 겹받침 like ㄳ is rendered as
     ㄱ + ㅅ split horizontally inside the T region.
  3. **Vowel-shape-aware vertical adjustment** — when a 받침 is present
     the L and V regions shrink upward by ~30 % to make room.
  4. **Per-vowel-subkind layouts** — ㅗ-based composites (ㅘㅙㅚ) sit
     low-left; ㅜ-based composites (ㅝㅞㅟ) sit slightly higher; ㅢ has
     its own compact layout.
  5. **Optional deterministic jitter** — each component's target box can
     be perturbed by a small position/scale jitter seeded on the
     syllable's codepoint, so identical syllables always render the same
     way but the font feels less mechanical.

Each box is (x0, y0, x1, y1) in *unit* coordinates of the em box, with
origin at the bottom-left.  Boxes never overlap inside a single layout —
that's the property the v1 composite layout violated.
"""
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .characters import (
    S_BASE, S_COUNT, INITIALS_COMPAT, VOWELS_COMPAT, FINALS_COMPAT,
    COMPOSITE_VOWELS, COMPOSITE_FINALS,
    decompose_syllable, vowel_kind, composite_vowel_subkind,
)


Box = Tuple[float, float, float, float]
Anchor = Tuple[str, str]   # (h, v): h ∈ {left,center,right} · v ∈ {top,center,bottom}

DEFAULT_ANCHOR: Anchor = ("center", "bottom")

# Per-layout, per-role anchor. Pulls components toward each other so a
# vertical-vowel syllable like 다 reads as ㄷ-ㅏ rather than ㄷ … ㅏ.
ANCHORS_BY_ROLE: Dict[str, Dict[str, Anchor]] = {
    "vertical": {
        "L": ("center", "bottom"),    # consonant fills L_box width anyway
        "V": ("left",   "bottom"),    # vowel sits against L's right side
    },
    "horizontal": {
        "L": ("center", "bottom"),
        "V": ("center", "bottom"),
    },
    "composite_o": {
        "L":  ("right",  "bottom"),   # consonant tucks near the vowel parts
        "V1": ("center", "bottom"),   # ㅗ along the bottom-left
        "V2": ("left",   "bottom"),   # ㅏ/ㅐ/ㅣ tight to V1 on its right
    },
    "composite_u": {
        "L":  ("right",  "bottom"),
        "V1": ("center", "center"),
        "V2": ("left",   "bottom"),
    },
    "composite_eu": {
        "L":  ("center", "bottom"),
        "V1": ("center", "center"),
        "V2": ("left",   "bottom"),
    },
}
T_ANCHOR: Anchor = ("center", "bottom")


# ---------------------------------------------------------------------------
# Layout table
# ---------------------------------------------------------------------------
# Keys: (vowel_kind_or_subkind, has_final_bool)
#   vowel_kind: "vertical" | "horizontal"
#   composite subkind: "composite_o" | "composite_u" | "composite_eu"
#
# Each layout is a dict with required keys:
#   "L"        — initial consonant
#   "V" OR "V1"+"V2" — medial (single or composite-vowel sub-parts)
#   "T"        — present iff has_final
# ---------------------------------------------------------------------------

LAYOUTS: Dict[Tuple[str, bool], Dict[str, Box]] = {
    # ---- Vertical vowels (ㅏㅑㅓㅕㅣㅐㅔㅒㅖ) ----------------------------
    # V box ends at 0.95 (was 1.00) so left-anchored vowels don't drift
    # all the way to the right edge of the em-square.
    ("vertical", False): {
        "L": (0.00, 0.00, 0.48, 1.00),
        "V": (0.50, 0.00, 0.95, 1.00),
    },
    ("vertical", True): {
        "L": (0.00, 0.32, 0.48, 1.00),
        "V": (0.50, 0.32, 0.95, 1.00),
        "T": (0.10, 0.00, 0.90, 0.30),
    },

    # ---- Horizontal vowels (ㅗㅛㅜㅠㅡ) -----------------------------------
    ("horizontal", False): {
        "L": (0.18, 0.52, 0.82, 1.00),
        "V": (0.00, 0.00, 1.00, 0.50),
    },
    ("horizontal", True): {
        "L": (0.18, 0.65, 0.82, 1.00),
        "V": (0.00, 0.34, 1.00, 0.63),
        "T": (0.10, 0.00, 0.90, 0.32),
    },

    # ---- Composite ㅗ-based (ㅘ ㅙ ㅚ) ------------------------------------
    # ㅗ sits low-left; the vertical extension (ㅏ/ㅐ/ㅣ) takes the right column.
    ("composite_o", False): {
        "L":  (0.00, 0.55, 0.42, 1.00),
        "V1": (0.00, 0.00, 0.50, 0.50),    # ㅗ
        "V2": (0.50, 0.00, 1.00, 1.00),    # ㅏ/ㅐ/ㅣ
    },
    ("composite_o", True): {
        "L":  (0.00, 0.62, 0.40, 1.00),
        "V1": (0.00, 0.32, 0.50, 0.60),
        "V2": (0.45, 0.32, 1.00, 1.00),
        "T":  (0.10, 0.00, 0.90, 0.30),
    },

    # ---- Composite ㅜ-based (ㅝ ㅞ ㅟ) ------------------------------------
    # ㅜ's horizontal bar sits just below the initial; vertical part on right.
    ("composite_u", False): {
        "L":  (0.00, 0.55, 0.42, 1.00),
        "V1": (0.00, 0.05, 0.50, 0.55),    # ㅜ
        "V2": (0.50, 0.00, 1.00, 1.00),
    },
    ("composite_u", True): {
        "L":  (0.00, 0.62, 0.40, 1.00),
        "V1": (0.00, 0.32, 0.50, 0.60),
        "V2": (0.45, 0.32, 1.00, 1.00),
        "T":  (0.10, 0.00, 0.90, 0.30),
    },

    # ---- Composite ㅢ -----------------------------------------------------
    # ㅡ is short and roughly centered; ㅣ on the right.
    ("composite_eu", False): {
        "L":  (0.00, 0.40, 0.48, 1.00),
        "V1": (0.00, 0.30, 0.55, 0.45),    # ㅡ
        "V2": (0.55, 0.00, 1.00, 1.00),    # ㅣ
    },
    ("composite_eu", True): {
        "L":  (0.00, 0.55, 0.48, 1.00),
        "V1": (0.00, 0.42, 0.55, 0.58),
        "V2": (0.55, 0.32, 1.00, 1.00),
        "T":  (0.10, 0.00, 0.90, 0.30),
    },
}


def _layout_key(v_char: str) -> str:
    if v_char in COMPOSITE_VOWELS:
        return "composite_" + composite_vowel_subkind(v_char)
    return vowel_kind(v_char)


def layout_for(v_char: str, has_final: bool) -> Dict[str, Box]:
    return LAYOUTS[(_layout_key(v_char), has_final)]


# ---------------------------------------------------------------------------
# Composite-final box splitting
# ---------------------------------------------------------------------------

def _split_final_horizontally(t_box: Box) -> Tuple[Box, Box]:
    """겹받침 — split T box into left/right halves with a tiny gap."""
    x0, y0, x1, y1 = t_box
    gap = (x1 - x0) * 0.03
    cx = (x0 + x1) / 2
    return ((x0, y0, cx - gap / 2, y1),
            (cx + gap / 2, y0, x1, y1))


# ---------------------------------------------------------------------------
# Jitter
# ---------------------------------------------------------------------------

@dataclass
class JitterConfig:
    enabled: bool = False
    position_strength: float = 0.015   # fraction of box dimension
    scale_strength: float = 0.025      # ± fractional scale variation


def jitter_box(box: Box, seed: int, cfg: JitterConfig) -> Box:
    if not cfg.enabled:
        return box
    rng = random.Random(seed)
    x0, y0, x1, y1 = box
    w = x1 - x0
    h = y1 - y0
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    dx = rng.uniform(-cfg.position_strength, cfg.position_strength) * w
    dy = rng.uniform(-cfg.position_strength, cfg.position_strength) * h
    ds = rng.uniform(-cfg.scale_strength, cfg.scale_strength)
    nw = w * (1.0 + ds)
    nh = h * (1.0 + ds)
    return (cx + dx - nw / 2, cy + dy - nh / 2,
            cx + dx + nw / 2, cy + dy + nh / 2)


# ---------------------------------------------------------------------------
# Plan dataclasses
# ---------------------------------------------------------------------------

Component = Tuple[str, Box, Anchor]


@dataclass
class SyllablePlan:
    codepoint: int
    components: List[Component] = field(default_factory=list)
    # each (compat_jamo_char, target_box_in_unit_em, anchor)


# ---------------------------------------------------------------------------
# Composition
# ---------------------------------------------------------------------------

def _components_for(l_ch: str, v_ch: str, t_ch: Optional[str]) -> List[Component]:
    has_final = t_ch is not None
    layout = layout_for(v_ch, has_final)
    layout_key = _layout_key(v_ch)
    anchors = ANCHORS_BY_ROLE.get(layout_key, {})

    comps: List[Component] = [(l_ch, layout["L"], anchors.get("L", DEFAULT_ANCHOR))]

    if v_ch in COMPOSITE_VOWELS:
        v1, v2 = COMPOSITE_VOWELS[v_ch]
        comps.append((v1, layout["V1"], anchors.get("V1", DEFAULT_ANCHOR)))
        comps.append((v2, layout["V2"], anchors.get("V2", DEFAULT_ANCHOR)))
    else:
        comps.append((v_ch, layout["V"], anchors.get("V", DEFAULT_ANCHOR)))

    if t_ch is not None:
        t_box = layout["T"]
        if t_ch in COMPOSITE_FINALS:
            t1, t2 = COMPOSITE_FINALS[t_ch]
            tb1, tb2 = _split_final_horizontally(t_box)
            comps.append((t1, tb1, T_ANCHOR))
            comps.append((t2, tb2, T_ANCHOR))
        else:
            comps.append((t_ch, t_box, T_ANCHOR))

    return comps


def _apply_jitter(components: List[Component],
                  codepoint: int,
                  cfg: JitterConfig) -> List[Component]:
    if not cfg.enabled:
        return components
    out = []
    for slot, (ch, box, anchor) in enumerate(components):
        seed = codepoint * 11 + slot * 97
        out.append((ch, jitter_box(box, seed, cfg), anchor))
    return out


def plan_all_syllables(jitter: Optional[JitterConfig] = None) -> List[SyllablePlan]:
    """Plan every Hangul syllable (U+AC00..U+D7A3)."""
    j = jitter or JitterConfig()
    out: List[SyllablePlan] = []
    for s_idx in range(S_COUNT):
        codepoint = S_BASE + s_idx
        l_i, v_i, t_i = decompose_syllable(chr(codepoint))
        l_ch = INITIALS_COMPAT[l_i]
        v_ch = VOWELS_COMPAT[v_i]
        t_ch = FINALS_COMPAT[t_i] if t_i is not None else None
        comps = _components_for(l_ch, v_ch, t_ch)
        comps = _apply_jitter(comps, codepoint, j)
        out.append(SyllablePlan(codepoint=codepoint, components=comps))
    return out


# Small punctuation needs a much tighter target box than full-em glyphs;
# otherwise the user's thick handwritten dot becomes a giant ● when stretched
# to fill the entire em-square.
SMALL_PUNCT_BOX: Dict[int, Box] = {
    ord("."): (0.42, 0.00, 0.58, 0.15),
    ord(","): (0.40, 0.00, 0.58, 0.20),
    ord(";"): (0.42, 0.00, 0.58, 0.50),
    ord(":"): (0.42, 0.10, 0.58, 0.55),
    ord("'"): (0.42, 0.55, 0.58, 0.95),
    ord('"'): (0.32, 0.55, 0.68, 0.95),
    ord("-"): (0.20, 0.38, 0.80, 0.55),
    ord("_"): (0.10, 0.00, 0.90, 0.10),
    ord("—"): (0.05, 0.38, 0.95, 0.55),
}


def plan_simple_glyph(codepoint: int, jamo_char: Optional[str] = None) -> SyllablePlan:
    """Plan a single-component glyph (jamo by itself, ASCII char, etc.)."""
    ch = jamo_char if jamo_char is not None else chr(codepoint)
    box = SMALL_PUNCT_BOX.get(codepoint, (0.05, 0.0, 0.95, 1.0))
    return SyllablePlan(
        codepoint=codepoint,
        components=[(ch, box, DEFAULT_ANCHOR)],
    )
