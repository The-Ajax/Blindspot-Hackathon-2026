"""Unit tests for Layer 3 — Hangul decomposition, romanization and phonetic name matching."""
import pytest

from backend.app.core.phonetic_matcher import (
    SURNAME_ROMANIZATIONS,
    candidate_parses,
    compare_names,
    compose_syllable,
    contains_hangul,
    decompose_syllable,
    decompose_text,
    phonetic_key,
    romanize,
    split_hangul_name,
    surname_variants,
)

MATCH = "MATCH_OR_ROMANIZATION_VARIANT"


# ------------------------------------------------------------------ Unicode decomposition
@pytest.mark.parametrize("syllable, expected", [
    ("김", ("ㄱ", "ㅣ", "ㅁ")),
    ("가", ("ㄱ", "ㅏ", "")),
    ("힣", ("ㅎ", "ㅣ", "ㅎ")),       # last code point U+D7A3
    ("박", ("ㅂ", "ㅏ", "ㄱ")),
    ("쌍", ("ㅆ", "ㅏ", "ㅇ")),
    ("뷁", ("ㅂ", "ㅞ", "ㄺ")),
])
def test_decompose_syllable(syllable, expected):
    assert decompose_syllable(syllable) == expected


def test_decompose_non_hangul_returns_none():
    assert decompose_syllable("A") is None
    assert decompose_syllable("ㄱ") is None           # bare jamo is outside the syllable block


def test_compose_roundtrip_over_entire_block():
    for code in range(0xAC00, 0xD7A4, 97):
        ch = chr(code)
        assert compose_syllable(*decompose_syllable(ch)) == ch


def test_decompose_text_keeps_non_hangul():
    assert decompose_text("김A") == "ㄱㅣㅁA"


# ------------------------------------------------------------------ romanization
@pytest.mark.parametrize("hangul, rr", [
    ("김민수", "gimminsu"), ("이은정", "ieunjeong"), ("박지영", "bakjiyeong"),
    ("최영희", "choeyeonghui"), ("한상우", "hansangu"), ("설란", "seollan"),
])
def test_revised_romanization(hangul, rr):
    assert romanize(hangul) == rr


def test_split_compound_surname():
    assert split_hangul_name("남궁민수") == ("남궁", "민수")
    assert split_hangul_name("김민수") == ("김", "민수")
    assert split_hangul_name("선우재덕") == ("선우", "재덕")


@pytest.mark.parametrize("surname, required", [
    ("김", {"Kim", "Gim"}), ("이", {"Lee", "Rhee", "Yi", "I"}), ("박", {"Park", "Pak", "Bak"}),
    ("최", {"Choi", "Choe", "Chey"}), ("정", {"Jung", "Jeong", "Chung"}), ("강", {"Kang", "Gang"}),
    ("조", {"Cho", "Jo"}), ("윤", {"Yoon", "Yun", "Youn"}), ("장", {"Jang", "Chang"}),
    ("임", {"Lim", "Im", "Yim"}), ("신", {"Shin", "Sin"}), ("유", {"Yoo", "Yu", "Ryu"}),
    ("한", {"Han", "Hahn"}), ("서", {"Seo", "Suh"}), ("권", {"Kwon", "Gwon"}),
])
def test_historical_surname_table(surname, required):
    assert required <= set(surname_variants(surname))


# ------------------------------------------------------------------ phonetic key
@pytest.mark.parametrize("a, b", [
    ("Kyung", "Gyeong"), ("Soo", "Su"), ("Jeong", "Jung"), ("Chung", "Jung"), ("Hahn", "Han"),
    ("Rhee", "Lee"), ("Young", "Yeong"), ("Hyuk", "Hyeok"), ("Sohn", "Son"), ("Bak", "Park"),
])
def test_phonetic_key_collapses_romanization_variants(a, b):
    assert phonetic_key(a) == phonetic_key(b)


def test_phonetic_key_distinguishes_different_names():
    assert phonetic_key("Minsoo") != phonetic_key("Jiyoung")


# ------------------------------------------------------------------ name order parsing
def test_candidate_parses_registry_order():
    parses = candidate_parses("KIM, Min-soo")
    assert len(parses) == 1 and parses[0].surname == "KIM" and parses[0].given == "Minsoo"


def test_candidate_parses_both_orders_for_spaced_names():
    orders = {p.order for p in candidate_parses("Min Soo Kim")}
    assert orders == {"eastern", "western"}


# ------------------------------------------------------------------ Hangul ↔ Latin matching
@pytest.mark.parametrize("hangul, latin", [
    ("김민수", "Kim Min-soo"),            # Eastern order, hyphenated
    ("김민수", "Min-soo Kim"),            # Western order
    ("김민수", "Min Soo Kim"),            # spaced given name, Western order
    ("김민수", "KIM, Minsu"),             # registry order, RR spelling
    ("김민수", "Gim Minsu"),              # strict Revised Romanization surname
    ("이은정", "Rhee Eun Jeong"),         # historical Rhee
    ("이은정", "Eun-jung Lee"),
    ("이은정", "Yi Eunjeong"),
    ("박지영", "Ji Young Park"),
    ("박지영", "Pak Chi-yong"),           # McCune–Reischauer
    ("최영희", "Choe Yong-hi"),
    ("정은희", "Chung Eun-hee"),
    ("한상우", "Hahn Sang Woo"),
    ("서동석", "Suh Dong-suk"),
    ("권혁", "Gwon Hyeok"),
    ("윤미경", "Youn Mi Kyung"),
    ("임순자", "Yim Soon-ja"),
    ("유재준", "Ryu Jae-joon"),
    ("남궁민", "Namkung Min"),            # compound surname
])
def test_valid_romanizations_match(hangul, latin):
    res = compare_names(hangul, latin)
    assert res.classification == MATCH, (hangul, latin, res.score, res.explanation)
    assert res.score >= 0.85


@pytest.mark.parametrize("hangul, latin", [
    ("박지영", "Eun-hee Chung"),          # identity substitution (demo case 2)
    ("김민수", "Park Ji-young"),
    ("이은정", "Kang Sung-ho"),
])
def test_different_people_conflict(hangul, latin):
    res = compare_names(hangul, latin)
    assert res.classification == "CONFLICT", (hangul, latin, res.score)
    assert res.score < 0.6


def test_detected_order_is_reported():
    assert compare_names("김민수", "Min-soo Kim").detected_order == "western"
    assert compare_names("김민수", "Kim Min-soo").detected_order == "eastern"
    assert compare_names("김민수", "KIM, Min-soo").detected_order == "registry"


def test_compare_is_symmetric_in_score():
    a = compare_names("이은정", "RHEE, Eun Jeong")
    b = compare_names("RHEE, Eun Jeong", "이은정")
    assert a.score == b.score and a.classification == b.classification


def test_score_components_are_transparent():
    res = compare_names("김민수", "Min Soo Kim")
    d = res.to_dict()
    for key in ("surname_score", "given_score", "metaphone_score", "token_sort_score", "romanized_a", "explanation"):
        assert key in d
    assert 0.0 <= res.score <= 1.0


# ------------------------------------------------------------------ Latin ↔ Latin and Hangul ↔ Hangul
def test_latin_latin_variants_match():
    res = compare_names("Min Soo Kim", "KIM, Min-su")
    assert res.classification == MATCH and res.keys_identical


def test_latin_latin_typo_is_near_match_not_identical():
    res = compare_names("Kim Min-soo", "Kim Minsoe")
    assert not res.keys_identical
    assert res.score >= 0.6


def test_latin_surname_variants_resolve_to_same_hangul():
    assert compare_names("Lee Eun-jung", "Rhee Eun-jung").keys_identical


def test_hangul_ocr_lookalike_is_close_but_not_identical():
    res = compare_names("김민수", "깅민수")           # common OCR confusion 김 → 깅
    assert res.mode == "hangul-hangul"
    assert res.classification != "CONFLICT"
    assert not res.keys_identical


def test_hangul_identical():
    res = compare_names("이순자", "이순자")
    assert res.score == 1.0 and res.keys_identical


def test_empty_inputs_are_conflict():
    assert compare_names("", "Kim").classification == "CONFLICT"


def test_contains_hangul():
    assert contains_hangul("이은정 (Lee)") and not contains_hangul("Lee")


def test_surname_table_has_no_empty_entries():
    assert all(v for v in SURNAME_ROMANIZATIONS.values())

