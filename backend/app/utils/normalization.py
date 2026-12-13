"""Deterministic normalization for the first supported comparison fields."""

import re
import unicodedata
from datetime import date, datetime

_KOREAN_DATE = re.compile(
    r"^\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일?\s*$"
)


def normalize_date(value: str) -> str | None:
    """Return an ISO date when the input is an unambiguous supported format."""
    text = unicodedata.normalize("NFKC", value).strip()
    korean_match = _KOREAN_DATE.fullmatch(text)
    if korean_match:
        try:
            return date(*(int(part) for part in korean_match.groups())).isoformat()
        except ValueError:
            return None

    formats = (
        "%Y-%m-%d",
        "%Y.%m.%d",
        "%Y/%m/%d",
        "%B %d, %Y",
        "%B %d %Y",
        "%b %d, %Y",
        "%b %d %Y",
    )
    for date_format in formats:
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            continue
    return None


def normalize_case_number(value: str) -> str | None:
    """Normalize conservative formatting differences without guessing identifiers."""
    text = unicodedata.normalize("NFKC", value).strip().casefold()
    normalized = re.sub(r"[\s-]+", "", text)
    return normalized or None


_SEX_ALIASES = {
    "m": "male",
    "male": "male",
    "남": "male",
    "남자": "male",
    "남성": "male",
    "f": "female",
    "female": "female",
    "여": "female",
    "여자": "female",
    "여성": "female",
}


def normalize_sex(value: str) -> str | None:
    text = unicodedata.normalize("NFKC", value).strip().casefold()
    return _SEX_ALIASES.get(text)
