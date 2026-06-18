"""Character sets for the font.

We organize input characters into three categories:
- JAMO_COMPAT: 67 compatibility Hangul jamo the user actually writes by hand.
  These are mapped at compose time to position-aware shapes for 11172 syllables.
- ASCII_BASIC: letters/digits/basic punctuation.
- HANGUL_SYLLABLES: 11172 precomposed syllables (U+AC00..U+D7A3) — produced
  at compose time, not written by hand (except in "direct" build mode).

Hangul jamo decomposition uses the algorithm from Unicode TR-15.
"""
from typing import List, Tuple, Optional

# --- Hangul syllable block ---
S_BASE = 0xAC00
L_BASE = 0x1100        # initial (jamo)  ㄱ..ㅎ
V_BASE = 0x1161        # medial (jamo)   ㅏ..ㅣ
T_BASE = 0x11A7        # final (jamo) base. T index 0 = no final.
L_COUNT = 19
V_COUNT = 21
T_COUNT = 28
N_COUNT = V_COUNT * T_COUNT
S_COUNT = L_COUNT * N_COUNT     # = 11172

# --- Compatibility jamo (the shapes the user writes) ---
# U+3131..U+3163 covers 19 initials + 21 vowels (we extract finals from there too).
INITIALS_COMPAT = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
VOWELS_COMPAT   = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
# Finals (받침) — 27 distinct shapes. Order matches T_BASE+1..+27.
FINALS_COMPAT   = "ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"

# 67 unique characters total (some jamo shapes are shared between L/T but
# stored separately so the user can write a 받침-style variant if desired).

# --- ASCII basics ---
ASCII_BASIC = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789"
    ".,!?:;'\"()-—_/&@#%+=*"
    " "
)


def all_input_chars() -> List[str]:
    """Every glyph the user is asked to handwrite, in template order."""
    return list(INITIALS_COMPAT) + list(VOWELS_COMPAT) + list(FINALS_COMPAT) + list(ASCII_BASIC)


def all_syllables() -> List[str]:
    """The 11172 precomposed Hangul syllables."""
    return [chr(S_BASE + i) for i in range(S_COUNT)]


def decompose_syllable(syllable: str) -> Tuple[int, int, Optional[int]]:
    """Decompose a precomposed Hangul syllable to (L_index, V_index, T_index_or_None).

    Indices are 0-based into the jamo blocks (not codepoints).
    T_index is None when there is no final consonant.
    """
    if len(syllable) != 1:
        raise ValueError("decompose_syllable expects a single character")
    s = ord(syllable) - S_BASE
    if not (0 <= s < S_COUNT):
        raise ValueError(f"not a precomposed Hangul syllable: {syllable!r}")
    l_index = s // N_COUNT
    v_index = (s % N_COUNT) // T_COUNT
    t_index = s % T_COUNT
    return (l_index, v_index, (t_index - 1) if t_index > 0 else None)


def compat_jamo_for(l_index: int, v_index: int, t_index: Optional[int]):
    """Map jamo indices to compatibility-jamo characters the user wrote."""
    l_char = INITIALS_COMPAT[l_index]
    v_char = VOWELS_COMPAT[v_index]
    t_char = FINALS_COMPAT[t_index] if t_index is not None else None
    return (l_char, v_char, t_char)


# --- Vowel orientation, used by jamo_composer for placement decisions ---
VOWEL_HORIZONTAL = set("ㅗㅛㅜㅠㅡ")
VOWEL_VERTICAL   = set("ㅏㅑㅓㅕㅣㅐㅔㅒㅖ")
VOWEL_COMPOSITE  = set("ㅘㅙㅚㅝㅞㅟㅢ")


def vowel_kind(vowel_char: str) -> str:
    if vowel_char in VOWEL_HORIZONTAL: return "horizontal"
    if vowel_char in VOWEL_COMPOSITE:  return "composite"
    return "vertical"


# --- Composite jamo decomposition (Unicode-defined) ---
# Composite vowels are visually two glyphs combined; we render them by
# placing the two base jamo the user actually wrote in two sub-regions.

COMPOSITE_VOWELS = {
    "ㅘ": ("ㅗ", "ㅏ"),
    "ㅙ": ("ㅗ", "ㅐ"),
    "ㅚ": ("ㅗ", "ㅣ"),
    "ㅝ": ("ㅜ", "ㅓ"),
    "ㅞ": ("ㅜ", "ㅔ"),
    "ㅟ": ("ㅜ", "ㅣ"),
    "ㅢ": ("ㅡ", "ㅣ"),
}

# Composite finals (겹받침). Same idea — split horizontally inside T box.
COMPOSITE_FINALS = {
    "ㄳ": ("ㄱ", "ㅅ"),
    "ㄵ": ("ㄴ", "ㅈ"),
    "ㄶ": ("ㄴ", "ㅎ"),
    "ㄺ": ("ㄹ", "ㄱ"),
    "ㄻ": ("ㄹ", "ㅁ"),
    "ㄼ": ("ㄹ", "ㅂ"),
    "ㄽ": ("ㄹ", "ㅅ"),
    "ㄾ": ("ㄹ", "ㅌ"),
    "ㄿ": ("ㄹ", "ㅍ"),
    "ㅀ": ("ㄹ", "ㅎ"),
    "ㅄ": ("ㅂ", "ㅅ"),
}


def composite_vowel_subkind(v_char: str) -> str:
    """Return 'o' (ㅗ-based), 'u' (ㅜ-based), or 'eu' (ㅡ-based) — drives placement."""
    if v_char in ("ㅘ", "ㅙ", "ㅚ"): return "o"
    if v_char in ("ㅝ", "ㅞ", "ㅟ"): return "u"
    if v_char == "ㅢ":             return "eu"
    raise ValueError(f"not a composite vowel: {v_char!r}")
