"""
Shared bilingual normalizers used by Layers 2–4.

* Field-key lexicon (Korean / English form labels → canonical field + parent role)
* Redaction / unknown markers and value-status classification
* OCR-tolerant multi-format date parsing (Korean, Dangi calendar, US, ISO, written months)
* Bilingual South Korean city / province normalization table
* Origin-story state classification (known family vs. abandoned foundling)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz

# ---------------------------------------------------------------------------------------------
# Field keys
# ---------------------------------------------------------------------------------------------
# (surface form, field, parent role)
FIELD_KEYS: List[Tuple[str, str, Optional[str]]] = [
    ("아동성명", "CHILD_NAME", None), ("아동 성명", "CHILD_NAME", None), ("아동명", "CHILD_NAME", None),
    ("성명", "CHILD_NAME", None), ("이름", "CHILD_NAME", None),
    ("Name of Child", "CHILD_NAME", None), ("Child's Name", "CHILD_NAME", None), ("Childs Name", "CHILD_NAME", None),
    ("Full Name", "CHILD_NAME", None), ("Child Name", "CHILD_NAME", None), ("Name", "CHILD_NAME", None),
    ("생년월일", "DOB", None), ("출생일", "DOB", None), ("출생일자", "DOB", None), ("출생", "DOB", None),
    ("Date of Birth", "DOB", None), ("Birth Date", "DOB", None), ("Birthdate", "DOB", None), ("DOB", "DOB", None),
    ("Born", "DOB", None),
    ("출생지", "LOCATION", None), ("출생장소", "LOCATION", None), ("본적", "LOCATION", None),
    ("Place of Birth", "LOCATION", None), ("Birthplace", "LOCATION", None), ("Birth Place", "LOCATION", None),
    ("친모", "PARENT_NAME", "mother"), ("생모", "PARENT_NAME", "mother"), ("모", "PARENT_NAME", "mother"),
    ("Birth Mother", "PARENT_NAME", "mother"), ("Natural Mother", "PARENT_NAME", "mother"), ("Mother", "PARENT_NAME", "mother"),
    ("친부", "PARENT_NAME", "father"), ("생부", "PARENT_NAME", "father"), ("부", "PARENT_NAME", "father"),
    ("Birth Father", "PARENT_NAME", "father"), ("Natural Father", "PARENT_NAME", "father"), ("Father", "PARENT_NAME", "father"),
    ("친부모", "PARENT_NAME", "parents"), ("부모", "PARENT_NAME", "parents"), ("Birth Parents", "PARENT_NAME", "parents"),
    ("Parents", "PARENT_NAME", "parents"), ("Parent(s)", "PARENT_NAME", "parents"),
    ("입양경위", "ORIGIN_STATUS", None), ("보호경위", "ORIGIN_STATUS", None), ("입소경위", "ORIGIN_STATUS", None),
    ("발견경위", "ORIGIN_STATUS", None), ("신분", "ORIGIN_STATUS", None),
    ("Background", "ORIGIN_STATUS", None), ("Circumstances of Referral", "ORIGIN_STATUS", None),
    ("Reason for Placement", "ORIGIN_STATUS", None), ("Origin", "ORIGIN_STATUS", None), ("Status", "ORIGIN_STATUS", None),
    ("Circumstances", "ORIGIN_STATUS", None),
    ("관리번호", "AGENCY_ID", None), ("사례번호", "AGENCY_ID", None), ("아동번호", "AGENCY_ID", None),
    ("Case No.", "AGENCY_ID", None), ("Case No", "AGENCY_ID", None), ("Case Number", "AGENCY_ID", None),
    ("Agency File No.", "AGENCY_ID", None), ("Agency File No", "AGENCY_ID", None), ("File No.", "AGENCY_ID", None),
    ("File No", "AGENCY_ID", None), ("Agency ID", "AGENCY_ID", None),
]
SINGLE_CHAR_KEYS = {k for k, _, _ in FIELD_KEYS if len(k) == 1}
CANONICAL_KEY = {
    "ko": {"CHILD_NAME": "아동성명", "DOB": "생년월일", "LOCATION": "출생지", "PARENT_NAME": "친모",
           "ORIGIN_STATUS": "입양경위", "AGENCY_ID": "관리번호", "NARRATIVE": "기록"},
    "en": {"CHILD_NAME": "Name", "DOB": "Date of Birth", "LOCATION": "Place of Birth", "PARENT_NAME": "Birth Mother",
           "ORIGIN_STATUS": "Background", "AGENCY_ID": "Case No.", "NARRATIVE": "Record"},
}
PARENT_KEY = {"ko": {"mother": "친모", "father": "친부", "parents": "친부모"},
              "en": {"mother": "Birth Mother", "father": "Birth Father", "parents": "Birth Parents"}}

_SORTED_KEYS = sorted(FIELD_KEYS, key=lambda k: -len(k[0]))
_KEY_ALT = "|".join(re.escape(k) for k, _, _ in _SORTED_KEYS)
# key at start of line, followed by separator (':' '：' '.' or whitespace) then value
KEY_VALUE_RE = re.compile(rf"^\s*(?P<key>{_KEY_ALT})\s*(?P<sep>[:：]|\s)\s*(?P<value>.+?)\s*$", re.IGNORECASE)
KEY_ONLY_RE = re.compile(rf"^\s*(?P<key>{_KEY_ALT})\s*[:：]?\s*$", re.IGNORECASE)


def lookup_key(surface: str) -> Optional[Tuple[str, Optional[str]]]:
    s = surface.strip().rstrip(":：").strip().lower()
    for k, f, role in _SORTED_KEYS:
        if k.lower() == s:
            return f, role
    return None


def match_key_value(text: str) -> Optional[Tuple[str, Optional[str], str, int, str]]:
    """Return (field, role, value, value_start_offset, key_surface) for a 'Key: value' line."""
    m = KEY_VALUE_RE.match(text)
    if not m:
        return None
    key = m.group("key")
    if key in SINGLE_CHAR_KEYS and m.group("sep") not in (":", "："):
        # 부/모 without a colon is too ambiguous (부산, 모집...) unless followed by whitespace + a short value
        if len(m.group("value")) > 12:
            return None
    if key.lower() in ("name", "born", "status", "origin") and m.group("sep") not in (":", "："):
        return None
    looked = lookup_key(key)
    if looked is None:
        return None
    value = clean_value(m.group("value"))
    if not value:
        return None
    return looked[0], looked[1], value, m.start("value"), key


def match_key_only(text: str) -> Optional[Tuple[str, Optional[str]]]:
    m = KEY_ONLY_RE.match(text)
    if not m:
        return None
    return lookup_key(m.group("key"))


def clean_value(v: str) -> str:
    v = re.sub(r"\s*(㊞|\(인\)|※|\|)+\s*$", "", v)
    return v.strip(" \t:：;,")


# ---------------------------------------------------------------------------------------------
# Value status
# ---------------------------------------------------------------------------------------------
REDACTION_RE = re.compile(r"\[\s*(REDACTED|WITHHELD|비공개|삭제)\s*\]|■{2,}|█{2,}|X{4,}|\bREDACTED\b|정보\s*비공개",
                          re.IGNORECASE)
UNKNOWN_RE = re.compile(r"미상|불명|기재\s*없음|해당\s*없음|알\s*수\s*없음|\bunknown\b|\bnot\s+recorded\b|\bn/a\b|"
                        r"\bnone\b|withheld|not\s+available|\bunavailable\b|^\s*[—\-–]+\s*$", re.IGNORECASE)


def value_status(value: Optional[str]) -> str:
    """PRESENT | REDACTED | UNKNOWN | EMPTY"""
    if value is None or not value.strip():
        return "EMPTY"
    if REDACTION_RE.search(value):
        return "REDACTED"
    if UNKNOWN_RE.search(value):
        return "UNKNOWN"
    return "PRESENT"


# ---------------------------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------------------------
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december"])}
MONTH_ABBR = {k[:3]: v for k, v in MONTHS.items()}
MONTH_ABBR["sept"] = 9


@dataclass
class ParsedDate:
    value: date
    estimated: bool
    fmt: str
    raw: str

    def iso(self) -> str:
        return self.value.isoformat()


def _fix_ocr_digits(s: str) -> str:
    """'l977.ll.O3' -> '1977.11.03' — only inside digit-dominated tokens."""
    table = str.maketrans({"l": "1", "I": "1", "|": "1", "O": "0", "o": "0", "S": "5", "B": "8"})
    numeric_context = sum(c.isdigit() for c in s) >= 4

    def fix(tok: str) -> str:
        digits = sum(c.isdigit() for c in tok)
        digit_like = all(c.isdigit() or c in "lI|OoSB" for c in tok)
        if digit_like and (digits > 0 or (numeric_context and len(tok) <= 2)):
            return tok.translate(table)
        if digits >= max(2, len(tok) - 1):
            return tok.translate(table)
        return tok
    return re.sub(r"[0-9A-Za-z|]+", lambda m: fix(m.group(0)), s)


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    try:
        if 1900 <= y <= 2100:
            return date(y, m, d)
    except ValueError:
        return None
    return None


def parse_date(text: Optional[str], prefer_us: bool = True) -> Optional[ParsedDate]:
    """Parse Korean / English / numeric dates found anywhere inside ``text``."""
    if not text:
        return None
    raw = text
    estimated = bool(re.search(r"estimat|approx|추정|about|circa|ca\.", text, re.IGNORECASE))
    t = _fix_ocr_digits(text)
    t = t.replace("．", ".").replace("／", "/")

    m = re.search(r"단기\s*(\d{4})\s*[년.]\s*(\d{1,2})\s*[월.]\s*(\d{1,2})", t)          # Dangi calendar
    if m:
        d = _safe_date(int(m.group(1)) - 2333, int(m.group(2)), int(m.group(3)))
        if d:
            return ParsedDate(d, estimated, "dangi", raw)
    m = re.search(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일?", t)
    if m:
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            return ParsedDate(d, estimated, "korean", raw)
    m = re.search(r"\b(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\b", t)
    if m:
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            return ParsedDate(d, estimated, "ymd", raw)
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", t)
    if m:
        mon = MONTHS.get(m.group(1).lower()) or MONTH_ABBR.get(m.group(1).lower()[:4]) or MONTH_ABBR.get(m.group(1).lower()[:3])
        if mon:
            d = _safe_date(int(m.group(3)), mon, int(m.group(2)))
            if d:
                return ParsedDate(d, estimated, "month_day_year", raw)
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", t)
    if m:
        mon = MONTHS.get(m.group(2).lower()) or MONTH_ABBR.get(m.group(2).lower()[:4]) or MONTH_ABBR.get(m.group(2).lower()[:3])
        if mon:
            d = _safe_date(int(m.group(3)), mon, int(m.group(1)))
            if d:
                return ParsedDate(d, estimated, "day_month_year", raw)
    m = re.search(r"\b(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})\b", t)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        first = _safe_date(y, a, b) if prefer_us else _safe_date(y, b, a)
        second = _safe_date(y, b, a) if prefer_us else _safe_date(y, a, b)
        d = first or second
        if d:
            return ParsedDate(d, estimated, "mdy" if (prefer_us and first) or (not prefer_us and not first) else "dmy", raw)
    return None


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------
# canonical key -> (korean forms, english forms, province key or None)
CITY_TABLE: Dict[str, Tuple[List[str], List[str], Optional[str]]] = {
    "Seoul": (["서울특별시", "서울시", "서울"], ["seoul", "keijo"], None),
    "Busan": (["부산직할시", "부산광역시", "부산시", "부산"], ["busan", "pusan"], None),
    "Daegu": (["대구직할시", "대구광역시", "대구시", "대구"], ["daegu", "taegu"], None),
    "Incheon": (["인천직할시", "인천광역시", "인천시", "인천"], ["incheon", "inchon"], None),
    "Gwangju": (["광주직할시", "광주광역시", "광주시", "광주"], ["gwangju", "kwangju"], "Jeollanam-do"),
    "Daejeon": (["대전직할시", "대전광역시", "대전시", "대전"], ["daejeon", "taejon", "taejeon"], "Chungcheongnam-do"),
    "Ulsan": (["울산광역시", "울산시", "울산"], ["ulsan"], "Gyeongsangnam-do"),
    "Suwon": (["수원시", "수원"], ["suwon"], "Gyeonggi-do"),
    "Seongnam": (["성남시", "성남"], ["seongnam", "songnam"], "Gyeonggi-do"),
    "Anyang": (["안양시", "안양"], ["anyang"], "Gyeonggi-do"),
    "Uijeongbu": (["의정부시", "의정부"], ["uijeongbu", "uijongbu"], "Gyeonggi-do"),
    "Pyeongtaek": (["평택시", "평택"], ["pyeongtaek", "pyongtaek"], "Gyeonggi-do"),
    "Cheongju": (["청주시", "청주"], ["cheongju", "chongju"], "Chungcheongbuk-do"),
    "Jeonju": (["전주시", "전주"], ["jeonju", "chonju"], "Jeollabuk-do"),
    "Chuncheon": (["춘천시", "춘천"], ["chuncheon", "chunchon"], "Gangwon-do"),
    "Pohang": (["포항시", "포항"], ["pohang"], "Gyeongsangbuk-do"),
    "Masan": (["마산시", "마산"], ["masan"], "Gyeongsangnam-do"),
    "Jinju": (["진주시", "진주"], ["jinju", "chinju"], "Gyeongsangnam-do"),
    "Mokpo": (["목포시", "목포"], ["mokpo"], "Jeollanam-do"),
    "Yeosu": (["여수시", "여수"], ["yeosu", "yosu"], "Jeollanam-do"),
    "Jeju": (["제주시", "제주"], ["jeju city", "cheju city", "jeju", "cheju"], "Jeju-do"),
}
PROVINCE_TABLE: Dict[str, Tuple[List[str], List[str]]] = {
    "Gyeonggi-do": (["경기도"], ["gyeonggi-do", "gyeonggi", "kyonggi-do", "kyonggi"]),
    "Gangwon-do": (["강원도"], ["gangwon-do", "gangwon", "kangwon-do", "kangwon"]),
    "Chungcheongbuk-do": (["충청북도", "충북"], ["chungcheongbuk-do", "north chungcheong", "chungbuk", "chungchongbuk-do"]),
    "Chungcheongnam-do": (["충청남도", "충남"], ["chungcheongnam-do", "south chungcheong", "chungnam", "chungchongnam-do"]),
    "Jeollabuk-do": (["전라북도", "전북"], ["jeollabuk-do", "north jeolla", "chollabuk-do", "jeonbuk"]),
    "Jeollanam-do": (["전라남도", "전남"], ["jeollanam-do", "south jeolla", "chollanam-do", "jeonnam"]),
    "Gyeongsangbuk-do": (["경상북도", "경북"], ["gyeongsangbuk-do", "north gyeongsang", "kyongsangbuk-do", "gyeongbuk"]),
    "Gyeongsangnam-do": (["경상남도", "경남"], ["gyeongsangnam-do", "south gyeongsang", "kyongsangnam-do", "gyeongnam"]),
    "Jeju-do": (["제주도", "제주특별자치도"], ["jeju-do", "cheju-do", "jeju province"]),
}


@dataclass
class LocationInfo:
    city: Optional[str]
    province: Optional[str]
    raw: str
    unknown_marker: bool
    found_context: bool          # "found in ..." — place of discovery, not of birth

    @property
    def display(self) -> str:
        if self.city and self.province:
            return f"{self.city}, {self.province}"
        return self.city or self.province or self.raw


def normalize_location(text: Optional[str]) -> LocationInfo:
    raw = (text or "").strip()
    low = raw.lower()
    city: Optional[str] = None
    province: Optional[str] = None
    best_pos = 10 ** 6
    for key, (ko_forms, en_forms, prov) in CITY_TABLE.items():
        for form in ko_forms:
            pos = raw.find(form)
            if pos >= 0 and pos < best_pos:
                city, province, best_pos = key, prov, pos
        for form in en_forms:
            m = re.search(rf"\b{re.escape(form)}\b", low)
            if m and m.start() < best_pos:
                city, province, best_pos = key, prov, m.start()
    if city is None:                                      # OCR-tolerant fuzzy pass on latin tokens
        for tok in re.findall(r"[a-z]{4,}", low):
            for key, (_, en_forms, prov) in CITY_TABLE.items():
                if any(fuzz.ratio(tok, f) >= 80 for f in en_forms):
                    city, province = key, prov
                    break
            if city:
                break
    for pkey, (ko_forms, en_forms) in PROVINCE_TABLE.items():
        if any(f in raw for f in ko_forms) or any(re.search(rf"\b{re.escape(f)}\b", low) for f in en_forms):
            province = pkey
            break
    return LocationInfo(city=city, province=province, raw=raw, unknown_marker=bool(UNKNOWN_RE.search(raw)),
                        found_context=bool(re.search(r"found|발견|abandon|기아", raw, re.IGNORECASE)))


# ---------------------------------------------------------------------------------------------
# Origin story state
# ---------------------------------------------------------------------------------------------
ABANDON_RE = re.compile(r"abandon|foundling|\bfound\b|police\s*box|police\s*station|street|파출소|경찰서|기아|발견|노상|"
                        r"unknown\s+parent|parents?\s+unknown|부모\s*미상|no\s+information\s+on\s+(the\s+)?birth", re.IGNORECASE)
KNOWN_RE = re.compile(r"relinquish|surrender|birth\s+mother|birth\s+father|unwed|divorce|poverty|hardship|"
                      r"illness|requested|consent|hospital|친모|친부|생모|생부|미혼모|이혼|의뢰|생활고|경제적|병원|동의",
                      re.IGNORECASE)


def classify_origin(text: Optional[str]) -> str:
    """KNOWN_FAMILY | ABANDONED_FOUNDLING | REDACTED | UNKNOWN | NOT_STATED"""
    if text is None or not text.strip():
        return "NOT_STATED"
    if REDACTION_RE.search(text):
        return "REDACTED"
    abandoned = bool(ABANDON_RE.search(text))
    known = bool(KNOWN_RE.search(text))
    if abandoned:
        return "ABANDONED_FOUNDLING"
    if known:
        return "KNOWN_FAMILY"
    if UNKNOWN_RE.search(text):
        return "UNKNOWN"
    return "UNKNOWN"


# ---------------------------------------------------------------------------------------------
# Agency ids & language
# ---------------------------------------------------------------------------------------------
def normalize_agency_id(text: Optional[str]) -> str:
    t = _fix_ocr_digits(text or "").upper()
    return re.sub(r"[^A-Z0-9]", "", t)


def detect_language(text: str) -> str:
    hangul = len(re.findall(r"[가-힣]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if hangul == 0 and latin == 0:
        return "mixed"
    if hangul >= 2 * latin:
        return "ko"
    if latin >= 4 * hangul:
        return "en"
    return "mixed"


def claim_text(field: str, value: str, lang: str, role: Optional[str] = None) -> str:
    """Render a field value as the claim format the discrepancy model was trained on."""
    lang = "ko" if lang == "ko" else "en"
    key = PARENT_KEY[lang][role] if field == "PARENT_NAME" and role in PARENT_KEY[lang] else CANONICAL_KEY[lang].get(field, field)
    return f"{key}: {value}"

