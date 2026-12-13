"""
Layer 3 — Phonetic Hangul ↔ English name resolver.

Pipeline for comparing two child / parent names that may be written in Hangul, in any historical
romanization (Revised Romanization, McCune–Reischauer, ad-hoc agency spellings), with hyphenated
or spaced given names, and in Eastern (Kim Min-soo) or Western (Min-soo Kim) order:

1. Exact Hangul Unicode decomposition (U+AC00–U+D7A3 → choseong / jungseong / jongseong).
2. Revised Romanization of each syllable from its jamo.
3. A canonical *phonetic key* that collapses historically interchangeable spellings
   (g/k, b/p, d/t, j/ch, r/l, eo/u/o, oo/u, ee/i, ...).
4. Historical surname table (김 ↔ Kim/Gim, 이 ↔ Lee/Rhee/Yi/I, 박 ↔ Park/Pak/Bak, ...).
5. Score = transparent blend of RapidFuzz ratio on phonetic keys, Double Metaphone similarity and
   RapidFuzz token-sort ratio, with every component returned for display.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from rapidfuzz import fuzz

try:  # Double Metaphone (pip install metaphone)
    from metaphone import doublemetaphone as _doublemetaphone

    HAS_METAPHONE = True
except Exception:  # pragma: no cover - exercised only when the optional package is missing
    HAS_METAPHONE = False

    def _doublemetaphone(s: str) -> Tuple[str, str]:
        """Tiny consonant-skeleton fallback so the matcher never crashes."""
        s = re.sub(r"[^a-z]", "", s.lower())
        if not s:
            return "", ""
        skel = s[0] + re.sub(r"[aeiouyhw]", "", s[1:])
        return skel.upper(), ""

# ---------------------------------------------------------------------------------------------
# 1. Hangul decomposition
# ---------------------------------------------------------------------------------------------
HANGUL_BASE, HANGUL_END = 0xAC00, 0xD7A3
CHOSEONG = ["ㄱ", "ㄲ", "ㄴ", "ㄷ", "ㄸ", "ㄹ", "ㅁ", "ㅂ", "ㅃ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅉ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
JUNGSEONG = ["ㅏ", "ㅐ", "ㅑ", "ㅒ", "ㅓ", "ㅔ", "ㅕ", "ㅖ", "ㅗ", "ㅘ", "ㅙ", "ㅚ", "ㅛ", "ㅜ", "ㅝ", "ㅞ", "ㅟ", "ㅠ", "ㅡ", "ㅢ", "ㅣ"]
JONGSEONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ",
             "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]

RR_INITIAL = {"ㄱ": "g", "ㄲ": "kk", "ㄴ": "n", "ㄷ": "d", "ㄸ": "tt", "ㄹ": "r", "ㅁ": "m", "ㅂ": "b", "ㅃ": "pp",
              "ㅅ": "s", "ㅆ": "ss", "ㅇ": "", "ㅈ": "j", "ㅉ": "jj", "ㅊ": "ch", "ㅋ": "k", "ㅌ": "t", "ㅍ": "p", "ㅎ": "h"}
RR_VOWEL = {"ㅏ": "a", "ㅐ": "ae", "ㅑ": "ya", "ㅒ": "yae", "ㅓ": "eo", "ㅔ": "e", "ㅕ": "yeo", "ㅖ": "ye", "ㅗ": "o",
            "ㅘ": "wa", "ㅙ": "wae", "ㅚ": "oe", "ㅛ": "yo", "ㅜ": "u", "ㅝ": "wo", "ㅞ": "we", "ㅟ": "wi", "ㅠ": "yu",
            "ㅡ": "eu", "ㅢ": "ui", "ㅣ": "i"}
RR_FINAL = {"": "", "ㄱ": "k", "ㄲ": "k", "ㄳ": "k", "ㄴ": "n", "ㄵ": "n", "ㄶ": "n", "ㄷ": "t", "ㄹ": "l", "ㄺ": "k",
            "ㄻ": "m", "ㄼ": "l", "ㄽ": "l", "ㄾ": "l", "ㄿ": "p", "ㅀ": "l", "ㅁ": "m", "ㅂ": "p", "ㅄ": "p", "ㅅ": "t",
            "ㅆ": "t", "ㅇ": "ng", "ㅈ": "t", "ㅊ": "t", "ㅋ": "k", "ㅌ": "t", "ㅍ": "p", "ㅎ": "t"}


def is_hangul_syllable(ch: str) -> bool:
    return len(ch) == 1 and HANGUL_BASE <= ord(ch) <= HANGUL_END


def contains_hangul(s: str) -> bool:
    return any(is_hangul_syllable(c) for c in s)


def contains_latin(s: str) -> bool:
    return bool(re.search(r"[A-Za-z]", s))


def decompose_syllable(ch: str) -> Optional[Tuple[str, str, str]]:
    """'김' -> ('ㄱ', 'ㅣ', 'ㅁ'). Returns None for non-Hangul characters."""
    if not is_hangul_syllable(ch):
        return None
    code = ord(ch) - HANGUL_BASE
    cho, rem = divmod(code, 21 * 28)
    jung, jong = divmod(rem, 28)
    return CHOSEONG[cho], JUNGSEONG[jung], JONGSEONG[jong]


def compose_syllable(cho: str, jung: str, jong: str = "") -> str:
    return chr(HANGUL_BASE + (CHOSEONG.index(cho) * 21 + JUNGSEONG.index(jung)) * 28 + JONGSEONG.index(jong))


def decompose_text(s: str) -> str:
    """Flatten a string into a jamo sequence (non-Hangul characters are kept verbatim)."""
    out = []
    for ch in s:
        parts = decompose_syllable(ch)
        out.append("".join(parts) if parts else ch)
    return "".join(out)


def romanize_syllable(ch: str) -> str:
    parts = decompose_syllable(ch)
    if not parts:
        return ch
    cho, jung, jong = parts
    return RR_INITIAL[cho] + RR_VOWEL[jung] + RR_FINAL[jong]


def romanize(hangul: str) -> str:
    """Revised Romanization of a Hangul string (syllable-wise, with ㄹ → l at syllable-initial after ㄹ)."""
    out = []
    prev_final = ""
    for ch in hangul:
        parts = decompose_syllable(ch)
        if not parts:
            out.append(ch)
            prev_final = ""
            continue
        cho, jung, jong = parts
        init = RR_INITIAL[cho]
        if cho == "ㄹ" and prev_final == "ㄹ":
            init = "l"
        out.append(init + RR_VOWEL[jung] + RR_FINAL[jong])
        prev_final = jong
    return "".join(out)


# ---------------------------------------------------------------------------------------------
# 2. Historical surname table
# ---------------------------------------------------------------------------------------------
SURNAME_ROMANIZATIONS: Dict[str, List[str]] = {
    "김": ["kim", "gim", "kym", "ghim"], "이": ["lee", "rhee", "yi", "i", "ree", "rhie", "lie", "li"],
    "박": ["park", "pak", "bak", "bark", "parke"], "최": ["choi", "choe", "chey", "chwe", "choy"],
    "정": ["jung", "jeong", "chung", "cheong", "joung"], "강": ["kang", "gang", "kahng"], "조": ["cho", "jo", "joe", "chough"],
    "윤": ["yoon", "yun", "youn"], "장": ["jang", "chang", "zhang"], "임": ["lim", "im", "yim", "rim", "lym"],
    "신": ["shin", "sin", "shinn"], "유": ["yoo", "yu", "ryu", "you", "yuh"], "한": ["han", "hahn"],
    "서": ["seo", "suh", "so", "sur"], "권": ["kwon", "gwon", "kweon"], "황": ["hwang", "whang"], "안": ["ahn", "an"],
    "송": ["song"], "전": ["jeon", "jun", "chun", "chon", "jeun"], "홍": ["hong"], "고": ["ko", "go", "koh"],
    "문": ["moon", "mun"], "양": ["yang", "ryang"], "손": ["son", "sohn"], "배": ["bae", "pae", "bai"],
    "백": ["baek", "paik", "paek", "baik", "back"], "허": ["heo", "hur", "huh", "her"], "남": ["nam"],
    "노": ["noh", "roh", "no", "ro"], "하": ["ha"], "곽": ["kwak", "gwak"], "성": ["sung", "seong"], "차": ["cha"],
    "주": ["joo", "ju", "chu", "choo"], "우": ["woo", "u", "wu"], "구": ["koo", "ku", "gu", "goo"], "민": ["min"],
    "류": ["ryu", "yoo", "yu", "rhyu"], "나": ["na", "ra", "rah"], "진": ["jin", "chin"], "지": ["ji", "chi"],
    "엄": ["eom", "um", "uhm"], "채": ["chae", "chai"], "원": ["won"], "천": ["cheon", "chun", "chon"],
    "방": ["bang", "pang"], "공": ["kong", "gong"], "현": ["hyun", "hyeon"], "함": ["ham", "hahm"],
    "변": ["byun", "byeon", "pyun", "pyon"], "염": ["yeom", "yum", "youm"], "여": ["yeo", "yuh", "yu", "yo"],
    "추": ["choo", "chu"], "도": ["do", "toh", "doh"], "석": ["seok", "suk", "sok"], "설": ["seol", "sul", "sol"],
    "길": ["gil", "kil"], "표": ["pyo"], "명": ["myung", "myeong"], "기": ["ki", "gi"], "반": ["ban", "pan"],
    "왕": ["wang"], "금": ["geum", "keum", "kum"], "옥": ["ok", "oak"], "육": ["yuk", "yook"], "인": ["in"],
    "맹": ["maeng"], "제": ["je", "jeh", "che"], "탁": ["tak", "tahk"], "국": ["kook", "guk", "kuk"],
    "남궁": ["namgung", "namkung", "namkoong"], "황보": ["hwangbo"], "제갈": ["jegal", "chegal"],
    "선우": ["sunwoo", "seonu", "sunu"], "독고": ["dokgo", "tokko"], "사공": ["sagong"],
}
COMPOUND_SURNAMES = [s for s in SURNAME_ROMANIZATIONS if len(s) == 2]
# Reverse index: latin spelling -> set of hangul surnames
LATIN_TO_SURNAMES: Dict[str, List[str]] = {}
for _ko, _variants in SURNAME_ROMANIZATIONS.items():
    for _v in _variants:
        LATIN_TO_SURNAMES.setdefault(_v, []).append(_ko)


def surname_variants(hangul_surname: str) -> List[str]:
    """All historically attested romanizations for a Hangul surname (title-cased)."""
    base = SURNAME_ROMANIZATIONS.get(hangul_surname)
    if base is None:
        base = [romanize(hangul_surname)]
    return [v.title() for v in base]


def split_hangul_name(name: str) -> Tuple[str, str]:
    """'남궁민수' -> ('남궁', '민수'); '김민수' -> ('김', '민수')."""
    compact = re.sub(r"[^가-힣]", "", name)
    if len(compact) >= 3 and compact[:2] in COMPOUND_SURNAMES:
        return compact[:2], compact[2:]
    return compact[:1], compact[1:]


# ---------------------------------------------------------------------------------------------
# 3. Phonetic key
# ---------------------------------------------------------------------------------------------
_KEY_RULES: List[Tuple[str, str]] = [
    ("tch", "j"), ("ch", "j"), ("sh", "s"), ("kk", "k"), ("gg", "k"), ("ck", "k"), ("q", "k"), ("c", "k"),
    ("g", "k"), ("pp", "p"), ("bb", "p"), ("b", "p"), ("f", "p"), ("tt", "t"), ("dd", "t"), ("d", "t"),
    ("ss", "s"), ("z", "j"), ("r", "l"), ("yeo", "yu"), ("eo", "u"), ("oo", "u"), ("ou", "u"), ("eu", "u"),
    ("ee", "i"), ("ui", "i"), ("ea", "i"), ("ae", "e"), ("ai", "e"), ("ay", "e"), ("wo", "o"), ("oe", "e"),
]


def phonetic_key(s: str) -> str:
    """Canonical key that collapses Korean romanization variants: 'Gyeong' == 'Kyung' == 'Kyoung'."""
    s = unicodedata.normalize("NFKD", s).lower()
    s = re.sub(r"[^a-z]", "", s)
    if not s:
        return ""
    s = re.sub(r"(?<=[aeiou])r(?=[^aeiouy]|$)", "", s)   # non-rhotic English spellings: Park == Pak, Hur == Hu
    for a, b in _KEY_RULES:                 # digraphs (ch, sh, ...) are consumed before bare 'h' is dropped
        s = s.replace(a, b)
    s = s[0] + s[1:].replace("h", "")       # silent / aspirating h: Hahn == Han, Rhee == Lee, Sohn == Son
    return re.sub(r"(.)\1+", r"\1", s)


def metaphone_similarity(a: str, b: str) -> float:
    """Best pairwise similarity between Double Metaphone codes (primary/secondary) of two strings."""
    ca = [c for c in _doublemetaphone(a) if c]
    cb = [c for c in _doublemetaphone(b) if c]
    if not ca or not cb:
        return 0.0
    return max(fuzz.ratio(x, y) / 100.0 for x in ca for y in cb)


# ---------------------------------------------------------------------------------------------
# 4. Name parsing
# ---------------------------------------------------------------------------------------------
@dataclass
class ParsedLatinName:
    surname: str
    given: str
    order: str            # "eastern" | "western" | "registry" (SURNAME, Given)


def _clean_latin(name: str) -> str:
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"\(.*?\)", " ", name)                   # drop "(estimated)", "(f)" ...
    name = re.sub(r"[^A-Za-z,\-\s']", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def candidate_parses(name: str) -> List[ParsedLatinName]:
    """Every plausible (surname, given) split of a romanized Korean name."""
    cleaned = _clean_latin(name)
    if not cleaned:
        return []
    if "," in cleaned:
        sur, _, giv = cleaned.partition(",")
        return [ParsedLatinName(sur.strip(), giv.replace("-", "").replace(" ", "").strip(), "registry")]
    tokens = [t for t in re.split(r"\s+", cleaned) if t]
    if len(tokens) == 1:
        parts = tokens[0].split("-")
        if len(parts) >= 2:
            return [ParsedLatinName(parts[0], "".join(parts[1:]), "eastern"), ParsedLatinName(parts[-1], "".join(parts[:-1]), "western")]
        return [ParsedLatinName(tokens[0], "", "eastern")]
    first, last = tokens[0], tokens[-1]
    return [
        ParsedLatinName(first, "".join(tokens[1:]).replace("-", ""), "eastern"),
        ParsedLatinName(last, "".join(tokens[:-1]).replace("-", ""), "western"),
    ]


# ---------------------------------------------------------------------------------------------
# 5. Comparison
# ---------------------------------------------------------------------------------------------
MATCH_THRESHOLD = 0.85
PARTIAL_THRESHOLD = 0.60


@dataclass
class NameComparison:
    name_a: str
    name_b: str
    score: float
    classification: str                     # MATCH_OR_ROMANIZATION_VARIANT | PARTIAL_MISMATCH | CONFLICT
    mode: str                               # hangul-latin | latin-latin | hangul-hangul
    surname_score: float
    given_score: float
    metaphone_score: float
    token_sort_score: float
    keys_identical: bool
    detected_order: Optional[str]
    romanized_a: str
    romanized_b: str
    explanation: str
    components: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return asdict(self)


def classify_score(score: float) -> str:
    if score >= MATCH_THRESHOLD:
        return "MATCH_OR_ROMANIZATION_VARIANT"
    if score >= PARTIAL_THRESHOLD:
        return "PARTIAL_MISMATCH"
    return "CONFLICT"


def _surname_score_hangul_latin(hangul_surname: str, latin_surname: str) -> float:
    lat = re.sub(r"[^a-z]", "", latin_surname.lower())
    if not lat:
        return 0.0
    variants = SURNAME_ROMANIZATIONS.get(hangul_surname, [])
    if lat in variants:
        return 1.0
    rr = romanize(hangul_surname)
    keys = {phonetic_key(v) for v in variants} | {phonetic_key(rr)}
    k = phonetic_key(lat)
    if k in keys:
        return 0.95
    best = max(fuzz.ratio(k, kk) / 100.0 for kk in keys)
    return round(0.7 * best + 0.3 * metaphone_similarity(lat, variants[0] if variants else rr), 4)


def _given_score(rr_given: str, latin_given: str) -> Tuple[float, float, float]:
    ka, kb = phonetic_key(rr_given), phonetic_key(latin_given)
    if not ka and not kb:
        return 1.0, 1.0, 1.0
    if not ka or not kb:
        return 0.0, 0.0, 0.0
    key_ratio = fuzz.ratio(ka, kb) / 100.0
    meta = metaphone_similarity(rr_given, latin_given)
    blended = 1.0 if ka == kb else 0.7 * key_ratio + 0.3 * meta
    return round(blended, 4), round(key_ratio, 4), round(meta, 4)


def _compare_hangul_latin(hangul: str, latin: str) -> NameComparison:
    h_sur, h_given = split_hangul_name(hangul)
    rr_given = romanize(h_given)
    rr_full = f"{romanize(h_sur).title()} {rr_given.title()}"
    best: Optional[Tuple[float, ParsedLatinName, float, float, float, float]] = None
    for parse in candidate_parses(latin):
        s_score = _surname_score_hangul_latin(h_sur, parse.surname)
        g_score, _, meta = _given_score(rr_given, parse.given)
        total = 0.35 * s_score + 0.65 * g_score
        if best is None or total > best[0]:
            best = (total, parse, s_score, g_score, meta, 0.0)
    if best is None:
        return _empty(hangul, latin, "hangul-latin")
    total, parse, s_score, g_score, meta, _ = best
    canonical_latin = f"{parse.surname} {parse.given}"
    token_sort = fuzz.token_sort_ratio(phonetic_key(rr_full.split()[0]) + " " + phonetic_key(rr_given),
                                       phonetic_key(parse.surname) + " " + phonetic_key(parse.given)) / 100.0
    score = round(0.85 * total + 0.15 * token_sort, 4)
    keys_identical = s_score >= 0.95 and g_score == 1.0
    if keys_identical:
        score = max(score, 0.97)
    cls = classify_score(score)
    order_txt = {"eastern": "Eastern order (surname first)", "western": "Western order (given name first)",
                 "registry": "registry order (SURNAME, Given)"}[parse.order]
    if cls == "MATCH_OR_ROMANIZATION_VARIANT":
        expl = (f"'{latin}' is a valid romanization of '{hangul}' ({rr_full}) written in {order_txt}. "
                f"Surname '{parse.surname}' is an attested spelling of {h_sur}.")
    elif cls == "PARTIAL_MISMATCH":
        expl = (f"'{latin}' only partially matches '{hangul}' ({rr_full}): surname similarity {s_score:.2f}, "
                f"given-name similarity {g_score:.2f}. Likely a transcription or spelling error.")
    else:
        expl = (f"'{latin}' does not correspond to '{hangul}' ({rr_full}). Surname similarity {s_score:.2f}, "
                f"given-name similarity {g_score:.2f} — these appear to be different names.")
    return NameComparison(hangul, latin, score, cls, "hangul-latin", round(s_score, 4), round(g_score, 4), round(meta, 4),
                          round(token_sort, 4), keys_identical, parse.order, rr_full, canonical_latin, expl,
                          {"surname_weight": 0.35, "given_weight": 0.65, "token_sort_weight": 0.15})


def _latin_canonical(parse: ParsedLatinName) -> Tuple[str, str]:
    sur = re.sub(r"[^a-z]", "", parse.surname.lower())
    hangul = LATIN_TO_SURNAMES.get(sur)
    sur_key = "SUR:" + hangul[0] if hangul else phonetic_key(sur)
    return sur_key, phonetic_key(parse.given)


def _compare_latin_latin(a: str, b: str) -> NameComparison:
    best = None
    for pa in candidate_parses(a):
        for pb in candidate_parses(b):
            sa, ga = _latin_canonical(pa)
            sb, gb = _latin_canonical(pb)
            if sa.startswith("SUR:") and sb.startswith("SUR:"):
                set_a = set(LATIN_TO_SURNAMES.get(re.sub(r"[^a-z]", "", pa.surname.lower()), []))
                set_b = set(LATIN_TO_SURNAMES.get(re.sub(r"[^a-z]", "", pb.surname.lower()), []))
                s_score = 1.0 if set_a & set_b else 0.0
            else:
                s_score = fuzz.ratio(sa.replace("SUR:", ""), sb.replace("SUR:", "")) / 100.0
            g_ratio = 1.0 if ga == gb else fuzz.ratio(ga, gb) / 100.0
            meta = metaphone_similarity(pa.given, pb.given) if pa.given and pb.given else (1.0 if pa.given == pb.given else 0.0)
            g_score = 1.0 if ga == gb else 0.7 * g_ratio + 0.3 * meta
            total = 0.35 * s_score + 0.65 * g_score
            if best is None or total > best[0]:
                best = (total, pa, pb, s_score, g_score, meta, ga == gb and s_score == 1.0)
    if best is None:
        return _empty(a, b, "latin-latin")
    total, pa, pb, s_score, g_score, meta, identical = best
    token_sort = fuzz.token_sort_ratio(_clean_latin(a).lower().replace("-", " "), _clean_latin(b).lower().replace("-", " ")) / 100.0
    score = 0.97 if identical else round(0.85 * total + 0.15 * token_sort, 4)
    cls = classify_score(score)
    if identical:
        expl = f"'{a}' and '{b}' are the same name written with different romanization, hyphenation or word order."
    elif cls == "MATCH_OR_ROMANIZATION_VARIANT":
        expl = f"'{a}' and '{b}' are phonetically equivalent (score {score:.2f}) but differ in spelling."
    elif cls == "PARTIAL_MISMATCH":
        expl = f"'{a}' and '{b}' share components but differ (surname {s_score:.2f}, given name {g_score:.2f})."
    else:
        expl = f"'{a}' and '{b}' are different names (surname {s_score:.2f}, given name {g_score:.2f})."
    return NameComparison(a, b, score, cls, "latin-latin", round(s_score, 4), round(g_score, 4), round(meta, 4),
                          round(token_sort, 4), identical, pb.order, f"{pa.surname} {pa.given}", f"{pb.surname} {pb.given}",
                          expl, {"surname_weight": 0.35, "given_weight": 0.65, "token_sort_weight": 0.15})


def _compare_hangul_hangul(a: str, b: str) -> NameComparison:
    ca, cb = re.sub(r"[^가-힣]", "", a), re.sub(r"[^가-힣]", "", b)
    if ca == cb:
        return NameComparison(a, b, 1.0, "MATCH_OR_ROMANIZATION_VARIANT", "hangul-hangul", 1.0, 1.0, 1.0, 1.0, True, None,
                              romanize(ca), romanize(cb), f"'{a}' and '{b}' are identical in Hangul.", {})
    sa, ga = split_hangul_name(ca)
    sb, gb = split_hangul_name(cb)
    jamo_ratio = fuzz.ratio(decompose_text(ca), decompose_text(cb)) / 100.0
    s_score = 1.0 if sa == sb else fuzz.ratio(decompose_text(sa), decompose_text(sb)) / 100.0
    g_score = fuzz.ratio(decompose_text(ga), decompose_text(gb)) / 100.0
    meta = metaphone_similarity(romanize(ca), romanize(cb))
    score = round(0.6 * jamo_ratio + 0.25 * (0.35 * s_score + 0.65 * g_score) + 0.15 * meta, 4)
    cls = classify_score(score)
    diff_syllables = sum(1 for x, y in zip(ca, cb) if x != y) + abs(len(ca) - len(cb))
    if cls != "CONFLICT":
        expl = (f"'{a}' and '{b}' differ in {diff_syllables} syllable(s) but share {jamo_ratio:.0%} of their jamo — "
                f"consistent with an OCR or handwriting transcription error.")
    else:
        expl = f"'{a}' and '{b}' are different Hangul names (jamo similarity {jamo_ratio:.0%})."
    return NameComparison(a, b, score, cls, "hangul-hangul", round(s_score, 4), round(g_score, 4), round(meta, 4),
                          round(jamo_ratio, 4), False, None, romanize(ca), romanize(cb), expl, {"jamo_ratio": jamo_ratio})


def _empty(a: str, b: str, mode: str) -> NameComparison:
    return NameComparison(a, b, 0.0, "CONFLICT", mode, 0.0, 0.0, 0.0, 0.0, False, None, a, b,
                          "One of the names could not be parsed.", {})


def compare_names(a: str, b: str) -> NameComparison:
    """Compare two names in any script / romanization / order. Symmetric for the score."""
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b:
        return _empty(a, b, "unknown")
    ha, hb = contains_hangul(a), contains_hangul(b)
    if ha and hb:
        return _compare_hangul_hangul(a, b)
    if ha and not hb:
        return _compare_hangul_latin(a, b)
    if hb and not ha:
        res = _compare_hangul_latin(b, a)
        res.name_a, res.name_b = a, b
        res.romanized_a, res.romanized_b = res.romanized_b, res.romanized_a
        return res
    return _compare_latin_latin(a, b)


def best_variant_table(hangul_name: str) -> Dict[str, List[str]]:
    """Human-readable list of acceptable spellings, used in the evidence dossier."""
    sur, given = split_hangul_name(hangul_name)
    return {"surname": surname_variants(sur), "given_rr": [romanize(given).title()]}


__all__ = [
    "NameComparison", "compare_names", "decompose_syllable", "compose_syllable", "decompose_text", "romanize",
    "romanize_syllable", "phonetic_key", "metaphone_similarity", "surname_variants", "split_hangul_name",
    "candidate_parses", "contains_hangul", "contains_latin", "classify_score", "best_variant_table",
    "SURNAME_ROMANIZATIONS", "HAS_METAPHONE",
]

