from khfont.jamo_composer import (
    plan_all_syllables, plan_simple_glyph,
    layout_for, LAYOUTS, JitterConfig,
    _components_for, _split_final_horizontally,
    ANCHORS_BY_ROLE, SMALL_PUNCT_BOX, DEFAULT_ANCHOR,
)
from khfont.characters import (
    S_COUNT, COMPOSITE_VOWELS, COMPOSITE_FINALS,
)


# --- counts / coverage --------------------------------------------------

def test_plan_all_syllables_count():
    plans = plan_all_syllables()
    assert len(plans) == S_COUNT
    assert plans[0].codepoint == 0xAC00      # 가
    assert plans[-1].codepoint == 0xD7A3     # 힣


def test_layout_keys_complete():
    expected = {
        ("vertical", False), ("vertical", True),
        ("horizontal", False), ("horizontal", True),
        ("composite_o", False), ("composite_o", True),
        ("composite_u", False), ("composite_u", True),
        ("composite_eu", False), ("composite_eu", True),
    }
    assert expected.issubset(LAYOUTS.keys())


def test_layout_for_dispatch():
    assert layout_for("ㅏ", False) is LAYOUTS[("vertical", False)]
    assert layout_for("ㅗ", True) is LAYOUTS[("horizontal", True)]
    assert layout_for("ㅘ", False) is LAYOUTS[("composite_o", False)]
    assert layout_for("ㅝ", True) is LAYOUTS[("composite_u", True)]
    assert layout_for("ㅢ", False) is LAYOUTS[("composite_eu", False)]


# --- decomposition behaviour --------------------------------------------

def test_simple_syllable_two_components():
    # 가 = ㄱ + ㅏ, no final → exactly 2 components
    plans = {p.codepoint: p for p in plan_all_syllables()}
    comps = plans[ord("가")].components
    assert len(comps) == 2
    assert comps[0][0] == "ㄱ"
    assert comps[1][0] == "ㅏ"


def test_composite_vowel_expanded():
    # 과 = ㄱ + ㅘ (no final). ㅘ → ㅗ + ㅏ, so 3 components total.
    plans = {p.codepoint: p for p in plan_all_syllables()}
    comps = plans[ord("과")].components
    assert len(comps) == 3
    chars = [c[0] for c in comps]
    assert chars == ["ㄱ", "ㅗ", "ㅏ"]


def test_composite_final_expanded():
    # 값 = ㄱ + ㅏ + ㅄ; ㅄ → ㅂ + ㅅ, so 4 components total.
    plans = {p.codepoint: p for p in plan_all_syllables()}
    comps = plans[ord("값")].components
    assert len(comps) == 4
    chars = [c[0] for c in comps]
    assert chars == ["ㄱ", "ㅏ", "ㅂ", "ㅅ"]


def test_composite_vowel_and_final_together():
    # 왕 = ㅇ + ㅘ + ㅇ → ㅇ + (ㅗ+ㅏ) + ㅇ = 4 components.
    plans = {p.codepoint: p for p in plan_all_syllables()}
    comps = plans[ord("왕")].components
    assert len(comps) == 4
    assert [c[0] for c in comps] == ["ㅇ", "ㅗ", "ㅏ", "ㅇ"]


def test_all_composite_vowels_covered():
    """Every composite vowel must produce >=3 components."""
    for v_ch in COMPOSITE_VOWELS:
        comps = _components_for("ㄱ", v_ch, None)
        assert len(comps) == 3, f"{v_ch}: got {len(comps)} components"


def test_all_composite_finals_covered():
    for t_ch in COMPOSITE_FINALS:
        comps = _components_for("ㄱ", "ㅏ", t_ch)
        # ㄱ + ㅏ + (t1 + t2) = 4
        assert len(comps) == 4, f"{t_ch}: got {len(comps)} components"


# --- geometric invariants -----------------------------------------------

def test_boxes_inside_unit_square():
    plans = plan_all_syllables()
    for p in plans[::500]:  # spot-check ~22 syllables
        for _, box, _ in p.components:
            x0, y0, x1, y1 = box
            assert -0.05 < x0 < x1 < 1.05
            assert -0.05 < y0 < y1 < 1.05


def test_split_final_does_not_overlap():
    left, right = _split_final_horizontally((0.1, 0.0, 0.9, 0.3))
    assert left[2] < right[0]    # gap exists


def test_baseline_consistency():
    """Bottom of T (when present) and bottom of V (when no final) should
    both sit at y=0 — that's the syllable baseline."""
    plans = {p.codepoint: p for p in plan_all_syllables()}
    # 가 (no final): the V box bottom should be 0
    _, v_box, _ = plans[ord("가")].components[1]
    assert v_box[1] == 0.0
    # 갈 (with final ㄹ): the T box bottom should be 0
    last_comp = plans[ord("갈")].components[-1]
    assert last_comp[1][1] == 0.0


# --- anchor system ------------------------------------------------------

def test_components_carry_anchor():
    """Every component must be a 3-tuple (char, box, anchor)."""
    comps = _components_for("ㄱ", "ㅏ", None)
    for c in comps:
        assert len(c) == 3
        char, box, anchor = c
        assert isinstance(char, str)
        assert len(box) == 4
        assert len(anchor) == 2
        assert anchor[0] in ("left", "center", "right")
        assert anchor[1] in ("top", "center", "bottom")


def test_vertical_vowel_anchor_pulls_left():
    """Fix for the 'big gap in 다, 바' issue: V in vertical layout must
    be left-anchored so the vowel hugs the consonant instead of drifting
    to the right edge of the em-square."""
    assert ANCHORS_BY_ROLE["vertical"]["V"][0] == "left"


def test_composite_v2_anchor_pulls_left():
    """The vertical extension of a composite vowel (e.g., ㅏ in ㅘ) should
    sit tight to its preceding horizontal partner (e.g., ㅗ)."""
    for kind in ("composite_o", "composite_u", "composite_eu"):
        assert ANCHORS_BY_ROLE[kind]["V2"][0] == "left"


# --- small punctuation --------------------------------------------------

def test_small_punctuation_uses_compact_box():
    """The period must not occupy the full em-square (would render as ●)."""
    plan = plan_simple_glyph(ord("."))
    assert len(plan.components) == 1
    _, box, _ = plan.components[0]
    x0, y0, x1, y1 = box
    # Tight box: width < 0.25, height < 0.25 of em.
    assert (x1 - x0) < 0.25
    assert (y1 - y0) < 0.25
    # And it must sit on the baseline, not float.
    assert y0 == 0.0


def test_ascii_letter_uses_full_box():
    """Regular ASCII letters should still use the full em-box."""
    plan = plan_simple_glyph(ord("A"))
    _, box, _ = plan.components[0]
    assert (box[2] - box[0]) > 0.5     # close to full width


# --- jitter --------------------------------------------------------------

def test_jitter_disabled_is_identity():
    plans_a = plan_all_syllables(JitterConfig(enabled=False))
    plans_b = plan_all_syllables(JitterConfig(enabled=False))
    assert plans_a[100].components == plans_b[100].components


def test_jitter_is_deterministic():
    cfg = JitterConfig(enabled=True, position_strength=0.02, scale_strength=0.03)
    a = plan_all_syllables(cfg)
    b = plan_all_syllables(cfg)
    # Two runs with the same config produce identical jitter (same seeds).
    for p1, p2 in zip(a[::1000], b[::1000]):
        assert p1.components == p2.components


def test_jitter_actually_perturbs():
    base = plan_all_syllables(JitterConfig(enabled=False))[123]
    jittered = plan_all_syllables(
        JitterConfig(enabled=True, position_strength=0.02, scale_strength=0.03)
    )[123]
    # At least one component box should differ.
    differ = any(b1 != b2 for (_, b1), (_, b2) in zip(base.components, jittered.components))
    assert differ
