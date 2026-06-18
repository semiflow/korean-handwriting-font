from khfont.characters import (
    S_COUNT, L_COUNT, V_COUNT, T_COUNT,
    INITIALS_COMPAT, VOWELS_COMPAT, FINALS_COMPAT,
    all_input_chars, all_syllables,
    decompose_syllable, vowel_kind,
)


def test_jamo_counts():
    assert L_COUNT == 19 == len(INITIALS_COMPAT)
    assert V_COUNT == 21 == len(VOWELS_COMPAT)
    # Finals (T): T_BASE+0 is the "no final" filler, so 27 actual final shapes.
    assert T_COUNT == 28
    assert len(FINALS_COMPAT) == 27


def test_syllable_total():
    assert S_COUNT == 11172
    assert len(all_syllables()) == 11172


def test_decompose_known():
    # 가 = ㄱ + ㅏ (no final)
    L, V, T = decompose_syllable("가")
    assert L == 0 and V == 0 and T is None
    # 강 = ㄱ + ㅏ + ㅇ
    L, V, T = decompose_syllable("강")
    assert L == 0 and V == 0
    assert FINALS_COMPAT[T] == "ㅇ"
    # 힣 = ㅎ + ㅣ + ㅎ (last syllable)
    L, V, T = decompose_syllable("힣")
    assert INITIALS_COMPAT[L] == "ㅎ"
    assert VOWELS_COMPAT[V] == "ㅣ"
    assert FINALS_COMPAT[T] == "ㅎ"


def test_vowel_kinds():
    assert vowel_kind("ㅏ") == "vertical"
    assert vowel_kind("ㅗ") == "horizontal"
    assert vowel_kind("ㅘ") == "composite"


def test_input_chars_unique_codepoints():
    chars = all_input_chars()
    # ASCII contains a space; jamo block shouldn't overlap with ASCII.
    cps = [ord(c) for c in chars if c != " "]
    assert len(set(cps)) == len(cps)
