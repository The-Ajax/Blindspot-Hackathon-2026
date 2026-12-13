import pytest

from backend.app.utils.normalization import (
    normalize_case_number,
    normalize_date,
    normalize_sex,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1978-03-12", "1978-03-12"),
        ("1978.03.12", "1978-03-12"),
        ("1978/3/12", "1978-03-12"),
        ("1978년 3월 12일", "1978-03-12"),
        ("March 12, 1978", "1978-03-12"),
        ("Mar 12 1978", "1978-03-12"),
        ("1978-02-30", None),
        ("not a date", None),
    ],
)
def test_normalize_date(raw: str, expected: str | None) -> None:
    assert normalize_date(raw) == expected


def test_normalize_case_number() -> None:
    assert normalize_case_number(" ＫＳＳ- 001 ") == "kss001"
    assert normalize_case_number("---") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Female", "female"), ("여", "female"), ("남자", "male"), ("unknown", None)],
)
def test_normalize_sex(raw: str, expected: str | None) -> None:
    assert normalize_sex(raw) == expected
