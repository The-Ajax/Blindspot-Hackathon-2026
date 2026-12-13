"""Archive-photo OCR helpers and Korea Social Service form vocabulary.

Cases come from running PaddleOCR on the four real sample photos (see "ml/form_templates(AI).py").
None of these tests need PaddleOCR installed."""
import numpy as np
import pytest

from backend.app.core.normalizers import classify_origin, match_key_value, parse_date, value_status
from backend.app.core.ocr import find_page_spans, is_english_page, needs_hanja_check, prefer_hanja, prefer_latin


# ---------------------------------------------------------------------------------------------
# Page splitting
# ---------------------------------------------------------------------------------------------
def _page(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    """A beige page with random dark 'text' specks, so its columns are not uniform."""
    p = np.full((h, w), 225, dtype=np.uint8)
    ys, xs = rng.integers(0, h, 4000), rng.integers(0, w, 4000)
    p[ys, xs] = 20
    return p


def test_split_black_gutters_into_three_pages():
    rng = np.random.default_rng(0)
    bar = np.zeros((600, 20), dtype=np.uint8)
    img = np.hstack([_page(600, 400, rng), bar, _page(600, 400, rng), bar, _page(600, 400, rng)])
    spans = find_page_spans(img)
    assert len(spans) == 3
    assert spans[0][0] == 0 and spans[-1][1] == img.shape[1]
    assert 400 <= spans[0][1] <= 420 and 820 <= spans[1][1] <= 840


def test_split_white_gutter_into_two_pages():
    rng = np.random.default_rng(1)
    gap = np.full((600, 30), 255, dtype=np.uint8)
    img = np.hstack([_page(600, 500, rng), gap, _page(600, 500, rng)])
    assert len(find_page_spans(img)) == 2


def test_single_page_with_ruled_lines_is_not_split():
    rng = np.random.default_rng(2)
    img = _page(800, 600, rng)
    img[:, 300:302] = 0          # thin vertical table rule, not a gutter
    assert find_page_spans(img) == [(0, 600)]


def test_narrow_margin_is_not_a_page():
    rng = np.random.default_rng(3)
    img = np.hstack([_page(600, 900, rng), np.zeros((600, 15), dtype=np.uint8), _page(600, 60, rng)])
    assert len(find_page_spans(img)) == 1


# ---------------------------------------------------------------------------------------------
# Second-pass selection rules (values observed on koreaoldest.png / englishstandard.png)
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ko_conf,cht,cht_conf,expected", [
    (0.60, "天養兒童調書", 0.92, True),     # 入養兒童調書 title
    (0.65, "後見人", 0.97, True),
    (0.65, "性格", 0.89, True),
    (0.89, "Yellou", 0.66, False),          # English line: keep the Korean model's read
    (0.85, "到牛色", 0.65, False),          # Chinese read less confident
    (1.00, "娃Name", 0.84, False),
    (0.55, "林a州ers", 0.19, False),        # noise
])
def test_prefer_hanja(ko_conf, cht, cht_conf, expected):
    assert prefer_hanja(ko_conf, cht, cht_conf) is expected


def test_needs_hanja_check():
    assert needs_hanja_check("林夏人", 0.99)      # Korean model already emitted Hanja
    assert needs_hanja_check("대출면탑", 0.60)    # low confidence
    assert not needs_hanja_check("아동성명", 0.99)


def test_english_page_detection():
    assert is_english_page(["ADOPTIVE", "CHILD", "STUDY", "SUMMARY", "광화문우체국", "Date:"])
    assert not is_english_page(["아동성명", "출생지", "본적", "Child's name", "부모의"])
    assert not is_english_page([])


@pytest.mark.parametrize("english_page,ko_conf,en,en_conf,expected", [
    (True, 0.99, "Social", 0.97, True),            # "Sscial" → "Social"
    (True, 0.95, "Service", 0.86, True),           # Korean model overconfident on Latin
    (True, 0.59, "adoption", 0.95, True),          # "1GO510"
    (True, 0.96, "", 0.0, False),                  # 광화문우체국: English model can't read Hangul
    (True, 1.00, "Pa", 0.19, False),               # unsure English read, confident Korean read
    (False, 0.96, "Child's name", 0.97, True),     # translator overlay on a Korean form
    (False, 0.99, "Name", 0.70, False),
])
def test_prefer_latin(english_page, ko_conf, en, en_conf, expected):
    assert prefer_latin(english_page, ko_conf, en, en_conf) is expected


# ---------------------------------------------------------------------------------------------
# Form vocabulary
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,field,role,value", [
    ("兒童 姓名 김민수", "CHILD_NAME", None, "김민수"),
    ("生年月日: 1968年 3月 12日", "DOB", None, "1968年 3月 12日"),
    ("出生地 대구시 중구", "LOCATION", None, "대구시 중구"),
    ("親母 未詳", "PARENT_NAME", "mother", "未詳"),
    ("親父: 박정호", "PARENT_NAME", "father", "박정호"),
    ("Birthday: March 2, 1978", "DOB", None, "March 2, 1978"),
    ("Parentage: Both parents are unknown.", "ORIGIN_STATUS", None, "Both parents are unknown."),
    ("입양신청의 동기: 친모가 경제적 사정으로 입양을 의뢰함", "ORIGIN_STATUS", None, "친모가 경제적 사정으로 입양을 의뢰함"),
])
def test_kss_form_keys(text, field, role, value):
    m = match_key_value(text)
    assert m is not None and m[0] == field and m[1] == role and m[2] == value


@pytest.mark.parametrize("text,iso", [
    ("1968年 3月 12日", "1968-03-12"),
    ("19 68 年 3 月 12 日", "1968-03-12"),      # printed "19" + handwritten digits
    ("檀紀 4291年 5月 3日", "1958-05-03"),
    ("1978년 3월 2일", "1978-03-02"),           # unchanged Korean format
])
def test_hanja_dates(text, iso):
    d = parse_date(text)
    assert d is not None and d.iso() == iso


def test_kss_unknown_and_origin_phrases():
    assert value_status("未詳") == "UNKNOWN" and value_status("不明") == "UNKNOWN"
    assert classify_origin("Both parents are unknown.") == "ABANDONED_FOUNDLING"
    assert classify_origin("Parents unknown.") == "ABANDONED_FOUNDLING"
    assert classify_origin("父母 未詳") == "ABANDONED_FOUNDLING"
    assert classify_origin("Born out of wedlock.") == "KNOWN_FAMILY"
