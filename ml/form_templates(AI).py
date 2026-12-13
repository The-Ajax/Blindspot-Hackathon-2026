from __future__ import annotations

import importlib.util
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, List, Tuple


def _load_sibling(filename: str, module_name: str):
    """Load a file from ml/ by its exact name. Needed because "(AI)" in a file name is not a valid
    Python module name, so a normal import statement cannot reach it."""
    if module_name in sys.modules:
        return sys.modules[module_name]
    spec = importlib.util.spec_from_file_location(module_name, Path(__file__).resolve().parent / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module          # registered first so dataclasses can resolve the module
    spec.loader.exec_module(module)
    return module


_gen = _load_sibling("generate_synthetic_data(AI).py", "generate_synthetic_data_ai")
ChildRecord, Person, Segment, _maybe_redact = _gen.ChildRecord, _gen.Person, _gen.Segment, _gen._maybe_redact
fmt_date_en, fmt_date_ko, fmt_loc_en, fmt_loc_ko = _gen.fmt_date_en, _gen.fmt_date_ko, _gen.fmt_loc_en, _gen.fmt_loc_ko
origin_abandoned_en, origin_abandoned_ko = _gen.origin_abandoned_en, _gen.origin_abandoned_ko
origin_known_en, origin_known_ko = _gen.origin_known_en, _gen.origin_known_ko

MAX_WORDS = 60          # stay under the backend's 64-word NER window
Group = List[Segment]   # one field (label + value) that is never split across windows

AGENCY_KO = "한국사회봉사회"
AGENCY_EN = "Korea Social Service, Inc."

def spaced(label: str) -> str:
    return " ".join(label)


def fmt_date_hanja(d: date, rng: random.Random) -> str:
    style = rng.randrange(4 if d.year < 1962 else 3)
    if style == 0:
        return f"{d.year}年 {d.month}月 {d.day}日"
    if style == 1:
        return f"19{str(d.year)[2:]} 年 {d.month} 月 {d.day} 日"
    if style == 2:
        return f"{str(d.year)[2:]}. {d.month}. {d.day}."
    return f"檀紀 {d.year + 2333}年 {d.month}月 {d.day}日"


def age_at(dob: date, at: date) -> Tuple[int, int]:
    months = (at.year - dob.year) * 12 + (at.month - dob.month) - (1 if at.day < dob.day else 0)
    months = max(0, months)
    return months // 12, months % 12


def worker(r: ChildRecord) -> Person:
    return Person(r.mother.surname_ko, r.mother.surname_roms, [r.mother.given[0], r.father.given[1]])


def sibling(r: ChildRecord) -> Person:
    return Person(r.child.surname_ko, r.child.surname_roms, [r.child.given[0], r.mother.given[1]])


def parent_dob(r: ChildRecord, rng: random.Random) -> date:
    return r.dob - timedelta(days=rng.randrange(18 * 365, 40 * 365))


def take_window(groups: List[Group], rng: random.Random, max_words: int = MAX_WORDS) -> List[Segment]:
    size = [sum(len(t.split()) for t, _ in g) for g in groups]
    # Bias the anchor toward fields that carry labels, most of all the child's name / DOB,
    # which sit in one small block at the top of page 1 and would otherwise be rare.
    weight = [1 + 3 * any(l != "O" for _, l in g) + 8 * any(l in ("CHILD_NAME", "DOB") for _, l in g) for g in groups]
    lo = hi = rng.choices(range(len(groups)), weights=weight)[0]
    n = size[lo]
    while hi + 1 < len(groups) and n + size[hi + 1] <= max_words:
        hi += 1
        n += size[hi]
    while lo > 0 and n + size[lo - 1] <= max_words:
        lo -= 1
        n += size[lo]
    return [seg for g in groups[lo:hi + 1] for seg in g]


# 1 + 2. 입양의뢰신청서 (Adoption Request Application) — koreamodern.png / koreaold.png

EDU_KO = ["국졸", "중졸", "고졸", "고중퇴", "대졸", "무학"]
JOB_KO = ["농업", "노동", "회사원", "무직", "상업", "공원", "가사", "미용사"]
RELIGION_KO = ["무", "불교", "기독교", "천주교"]
BLOOD_KO = ["A형", "B형", "O형", "AB형", "미상"]
PERSONALITY_KO = ["온순함", "명랑함", "내성적임", "활발함", "고집이 셈"]
HEALTH_KO = ["양호", "건강함", "보통"]
SIBS_KO = ["1남 1녀", "2남 1녀", "3남 2녀", "1남 3녀", "외동"]
CHILD_NATURE_KO = ["순하고 잘 웃음", "잠투정이 심함", "건강하고 활발함", "특이사항 없음", "낯을 가림"]

# English translator overlays printed on koreaold.png (red text under each Korean label)
OVERLAY_EN = {
    "아동성명": "Child's name", "생년월일": "Birthday", "성별": "Sex", "출생지": "Place of birth",
    "신청인의 본적": "The applicant's family address", "현주소": "Current address", "연락처": "Contact number",
    "성명": "Name", "학력": "Education", "직업": "Occupation", "종교": "Religion", "결혼": "Marital Status",
    "혈액형": "Blood Type", "신청일": "The date of applying", "신청자": "Applicant",
    "아동과의 관계": "Relation to the Child", "담당상담원": "Consultant in charge",
}


def _adoption_request(r: ChildRecord, rng: random.Random, red_p: float, old: bool) -> List[Group]:
    red = min(0.5, red_p * 2)                       # real samples are heavily blacked out
    overlay = old and rng.random() < 0.5            # some copies carry English translations
    abandoned = rng.random() < 0.1                  # filed by an institution, parents unknown
    unknown = "미상"
    d = fmt_date_ko if not old else (lambda x, g: f"{x.year}년 {x.month}월 {x.day}일")

    def lab(k: str) -> str:
        t = spaced(k) if old and len(k) <= 4 and rng.random() < 0.7 else k
        if overlay and k in OVERLAY_EN:
            t += " " + OVERLAY_EN[k]
        return t + " :"

    def kv(k: str, value: str, label: str) -> Group:
        v, l = _maybe_redact(value, label, "ko", rng, red if label != "O" else 0)
        return [(lab(k), "O"), (v, l)]

    groups: List[Group] = [[(spaced("입양의뢰신청서"), "O")] if old or rng.random() < 0.5 else [("입양의뢰신청서", "O")]]
    if overlay:
        groups[0].insert(0, ("Application form for adoption (입양 의뢰 신청서)", "O"))
    groups.append(kv("아동성명", r.child.hangul, "CHILD_NAME")
                  + kv("생년월일", d(r.dob, rng), "DOB")
                  + [(lab("성별"), "O"), (rng.choice(["남", "여"]), "O")])
    groups.append(kv("출생지", unknown if abandoned else fmt_loc_ko(r.city, r.district, rng), "LOCATION"))
    groups.append(kv("신청인의 본적", fmt_loc_ko(r.city, r.district, rng), "LOCATION")
                  + [("(호주 :", "O"), (unknown if abandoned else r.father.hangul, "PARENT_NAME"), (")", "O")])
    groups.append([(lab("현주소"), "O"), (f"{r.city['ko']}시 {r.neighborhood[0]}", "O"),
                   ("(세대주 :", "O"), (rng.choice(["■■■", worker(r).hangul]), "O"), (")", "O")])
    groups.append([(lab("연락처"), "O"), (f"{rng.randrange(20, 99)}-{rng.randrange(1000, 9999)}", "O")])

    # 1. 부모의 인적사항 — two-column table (부 | 모), read row by row
    groups.append([("1. 부모의 인적사항", "O")] + ([("1.Parents' details", "O")] if overlay else [])
                  + [("부", "O"), ("모", "O")])
    f_name = unknown if abandoned or rng.random() < 0.15 else r.father.hangul
    m_name = unknown if abandoned else r.mother.hangul
    fv, fl = _maybe_redact(f_name, "PARENT_NAME", "ko", rng, red)
    mv, ml = _maybe_redact(m_name, "PARENT_NAME", "ko", rng, red)
    groups.append([(lab("성명")[:-2], "O"), (fv, fl), (mv, ml)])
    groups.append([(lab("생년월일")[:-2], "O"),                       # parents' DOBs: hard negatives
                   (fmt_date_ko(parent_dob(r, rng), rng), "O"), (fmt_date_ko(parent_dob(r, rng), rng), "O")])
    for k, pool in (("학력", EDU_KO), ("직업", JOB_KO), ("종교", RELIGION_KO), ("결혼", ["기혼", "미혼"]),
                    ("혈액형", BLOOD_KO), ("경력", JOB_KO), ("성격", PERSONALITY_KO),
                    ("과거병력", ["없음", "무"]), ("건강상태", HEALTH_KO), ("부모형제", SIBS_KO)):
        if rng.random() < 0.8:
            groups.append([(lab(k)[:-2], "O"), (rng.choice(pool), "O"), (rng.choice(pool), "O")])
    groups.append([(lab("신장"), "O"), (f"{rng.randrange(155, 182)}cm", "O"),
                   (lab("체중"), "O"), (f"{rng.randrange(45, 80)}kg", "O")])

    # 2. 가족관계 — sibling table (names and dates here are NOT the child's)
    fam: Group = [("2. 가족관계", "O"), ("관계 성명 생년월일 성별", "O")]
    if rng.random() < 0.5:
        fam += [(rng.choice(["형", "누나", "오빠", "언니"]), "O"), (sibling(r).hangul, "O"),
                (fmt_date_ko(r.dob - timedelta(days=rng.randrange(400, 2500)), rng), "O"),
                (rng.choice(["남", "여"]), "O")]
    groups.append(fam)

    groups.append([("3. 출생경력, 예방접종 및 병력", "O"),
                   (rng.choice([f"{r.hospital[0]}병원에서 정상 분만", "자택 분만", "만삭 정상 분만"]), "O"),
                   (rng.choice(["BCG 접종", "예방접종 완료", "접종 기록 없음"]), "O")])
    groups.append([("4. 아동의 성격, 문제점 또는 양육시 주의를 요하는 점", "O"), (rng.choice(CHILD_NATURE_KO), "O")])
    origin = origin_abandoned_ko(r, rng) if abandoned else origin_known_ko(r, rng)
    ov, ol = _maybe_redact(origin, "ORIGIN_STATUS", "ko", rng, red)
    groups.append([("5. 입양신청의 동기", "O")] + ([("5. Reason for filing this Adoption Request", "O")] if overlay else [])
                  + [(ov, ol)])

    tail: Group = [("위와 같이 신청함", "O")] if old else []
    tail += [(lab("신청일"), "O"), (d(r.doc_date, rng), "O")]
    if abandoned:
        tail += [(lab("신청자"), "O"), (worker(r).hangul, "O"), (lab("아동과의 관계"), "O"), ("보호시설장", "O")]
    else:
        by_father = r.origin_reason == 2
        applicant = r.father.hangul if by_father else r.mother.hangul
        av, al = _maybe_redact(applicant, "PARENT_NAME", "ko", rng, red)
        tail += [(lab("신청자"), "O"), (av, al), (lab("아동과의 관계"), "O"),
                 (rng.choice(["부", "친부"]) if by_father else rng.choice(["모", "친모"]), "O")]
    groups.append(tail)
    groups.append([(f"{AGENCY_KO} 장 귀하", "O"), (lab("담당상담원"), "O"), (worker(r).hangul, "O")])
    return groups


def form_kss_request_modern(r: ChildRecord, rng: random.Random, red_p: float) -> List[Group]:
    """koreamodern.png — 입양의뢰신청서, typed modern print (2 pages)."""
    return _adoption_request(r, rng, red_p, old=False)


def form_kss_request_old(r: ChildRecord, rng: random.Random, red_p: float) -> List[Group]:
    """koreaold.png — 입양의뢰신청서, older print with spaced-out labels (2 pages)."""
    return _adoption_request(r, rng, red_p, old=True)


# 3. 入養兒童調書 (Hanja child study report) — koreaoldest.png

def form_kss_study_hanja(r: ChildRecord, rng: random.Random, red_p: float) -> List[Group]:
    red = min(0.5, red_p * 2)
    abandoned = rng.random() < 0.5
    unknown = rng.choice(["未詳", "미상", "不明"])
    hd = fmt_date_hanja
    yrs, mos = age_at(r.dob, r.doc_date)

    def kv(k: str, value: str, label: str) -> Group:
        v, l = _maybe_redact(value, label, "ko", rng, red if label != "O" else 0)
        return [(k, "O"), (v, l)]

    g: List[Group] = [[("入養兒童調書", "O"), ("仰決裁 會長 部長 次長 担任", "O")]]
    g.append([("依賴機關名", "O"), (rng.choice(["市立兒童相談所", f"{r.city['ko']}시청", "■■■"]), "O"),
              ("記錄者 姓名", "O"), (worker(r).hangul, "O"), ("記錄年月日", "O"), (hd(r.doc_date, rng), "O")])
    g.append(kv("兒童 姓名", r.child.hangul, "CHILD_NAME")
             + [(rng.choice(["(男)", "(女)", "(男·女)"]), "O")]
             + kv("生年月日", hd(r.dob, rng), "DOB")
             + [("當年", "O"), (f"{yrs}歲 {mos}個月", "O")])
    g.append([("現住所", "O"), (f"{r.city['ko']}시 {r.neighborhood[0]}", "O")])      # current address ≠ birthplace
    g.append(kv("出生地", unknown if abandoned and rng.random() < 0.6 else fmt_loc_ko(r.city, r.district, rng), "LOCATION"))
    g.append([("親父母의 血統", "O"), ("(○) 韓國人 ( ) 白人 ( ) 黑人 ( ) 其他", "O")])
    g.append([("現在保育者 姓名", "O"), (rng.choice(["■■■", worker(r).hangul]), "O"), ("兒童과의 關係", "O"),
              (rng.choice(["保育院長", "위탁모", "院長"]), "O"), ("保育始作年月日", "O"),
              (hd(r.dob + timedelta(days=rng.randrange(1, 200)), rng), "O")])
    if abandoned:
        g.append([("入養承諾者 姓名", "O"), (worker(r).hangul, "O"), ("關係", "O"), ("後見人", "O")])
    else:
        g.append(kv("入養承諾者 姓名", r.mother.hangul, "PARENT_NAME") + [("關係", "O"), ("親母", "O"),
                 ("承諾年月日", "O"), (hd(r.doc_date - timedelta(days=rng.randrange(5, 60)), rng), "O")])
    g.append([("後見人指定年月日", "O"), (hd(r.doc_date, rng), "O"), ("依賴機關", "O"), (AGENCY_KO, "O")])

    g.append([("I 家族事項 Family Matters", "O"), ("親母", "O")]
             + kv("姓名", unknown if abandoned else r.mother.hangul, "PARENT_NAME")
             + [("生年月日", "O"), ("" if abandoned else hd(parent_dob(r, rng), rng), "O")])
    g.append([("職業 過去", "O"), (unknown if abandoned else rng.choice(JOB_KO), "O"),
              ("兒童의 親父와의 關係", "O"),
              (unknown if abandoned else rng.choice(["正式結婚", "契約結婚", "約婚", "其他"]), "O")])
    g.append([("體軀 및 外貌", "O"), ("( )큰편 ( )普通 ( )적은편", "O"), ("健康狀態", "O"), ("( )優 ( )良 ( )可", "O"),
              ("特別한 病歷", "O"), (unknown if abandoned else "無", "O")])
    g.append([("親父", "O")] + kv("姓名", unknown if abandoned else r.father.hangul, "PARENT_NAME")
             + [("年令 當 歲", "O"), ("職業", "O"), (unknown if abandoned else rng.choice(JOB_KO), "O"),
                ("國籍 및 血統", "O"), ("韓國", "O")])

    g.append([("兄弟姉妹", "O"), ("姓名 性別 年令 學歷 現在同居與否 血統 同居期間", "O"),
              (unknown if abandoned else sibling(r).hangul, "O")])
    g.append([("養父母 또는 後見人", "O"), ("姓名 年令 學歷 兒童과의 關係 職業", "O"),
              ("保育事項 保育程度 ( )우 ( )양 ( )가", "O")])
    g.append([("II 過去保育敎育 및 病歷", "O"), ("保育期間 自", "O"), (hd(r.dob + timedelta(days=rng.randrange(1, 90)), rng), "O"),
              ("至", "O"), (hd(r.doc_date, rng), "O"), ("保育者", "O"), (rng.choice(["保育院", "위탁가정", "市立乳兒院"]), "O")])
    g.append([("學歷", "O"), ("해당없음", "O"), ("過去健康事項 分娩", "O"), ("(○) 正常 ( ) 早期", "O")])
    g.append([("病歷", "O"), ("無", "O"), ("豫防注射 種痘 DPT Diphtheria Polio BCG", "O"),
              ("回數", "O"), (str(rng.randrange(0, 4)), "O"), ("最終接種日", "O"), (hd(r.doc_date, rng), "O")])
    origin = origin_abandoned_ko(r, rng) if abandoned else origin_known_ko(r, rng)
    ov, ol = _maybe_redact(origin, "ORIGIN_STATUS", "ko", rng, red)
    g.append([("第II項에 關한 特記事項", "O"), (ov, ol)])

    g.append([("III 兒童觀察事項", "O"), ("身長 및 體重", "O"), (f"{rng.randrange(50, 95)} Cm {rng.randrange(4, 14)} Kg", "O"),
              ("現在", "O"), (hd(r.doc_date, rng), "O")])
    g.append([("外貌印象 皮膚色", "O"), ("黃", "O"), ("머리色", "O"), ("黑", "O"), ("眼色", "O"), ("黑", "O"),
              ("年令에 比하여 ( )큰편 (○)正常 ( )적은편", "O")])
    g.append([("性格의 特性 및 成熟의 度", "O"), ("活潑性 ( )특별 (○)보통이상 ( )보통 ( )보통이하", "O"),
              ("他人과의 關係", "O"), ("母와의 關係 ( )특별 ( )보통이상 (○)보통", "O")])
    g.append([("좋아하는 놀이 또는 特別한 才能", "O"), (rng.choice(["노래를 좋아함", "없음", "인형놀이"]), "O"),
              ("海外入養에 對하여", "O"), ("(○)아주가고싶어하는편 ( )보통 ( )싫어하는편", "O")])
    g.append([("特別한 問題點", "O"), ("없음", "O"), ("其他 觀察事項", "O"), ("■■■", "REDACTED")])
    return g


# 4. ADOPTIVE CHILD STUDY SUMMARY (English) — englishstandard.png

JOB_EN = ["farmer", "laborer", "factory worker", "housewife", "unemployed", "peddler", "office clerk"]


def form_kss_study_en(r: ChildRecord, rng: random.Random, red_p: float) -> List[Group]:
    red = min(0.5, red_p * 2)
    abandoned = rng.random() < 0.5
    female = rng.random() < 0.5
    pron, poss = ("she", "her") if female else ("he", "his")
    w = worker(r)

    def kv(k: str, value: str, label: str) -> Group:
        v, l = _maybe_redact(value, label, "en", rng, red if label != "O" else 0)
        return [(k, "O"), (v, l)]

    g: List[Group] = [[(AGENCY_EN, "O"), ("P. O. BOX 218, KWANG WHA MOON, SEOUL, KOREA", "O"),
                       ("재단법인 한국사회봉사회", "O"), ("Date:", "O"), (fmt_date_en(r.doc_date, rng), "O")]]
    g.append([("ADOPTIVE CHILD STUDY SUMMARY", "O")] + kv("Case No.", r.agency_id, "AGENCY_ID"))
    g.append([("CHILD : Name", "O")] + kv("", r.child.romanize(rng), "CHILD_NAME")[1:]
             + [("(Last) (First & Middle)", "O"), ("Sex", "O"), ("Female" if female else "Male", "O")]
             + kv("Birthdate", fmt_date_en(r.dob, rng) + (" (estimated)" if abandoned and rng.random() < 0.4 else ""), "DOB"))
    g.append(kv("Place of birth", ("Unknown" if rng.random() < 0.5 else "Unknown; found in " + rng.choice(r.city["en"]))
                if abandoned else fmt_loc_en(r.city, r.district, rng), "LOCATION"))
    parentage = (rng.choice(["Both parents are unknown.", "Unknown. Foundling.", "Parents unknown."]) if abandoned
                 else rng.choice(["Born out of wedlock.", "Born to a legally married couple.", "Born to an unwed mother."]))
    g.append(kv("Parentage", parentage, "ORIGIN_STATUS"))
    g.append([("Present living", "O"), (rng.choice(["Children's Home", "Foster home of Korea Social Service", "Reception Center"]), "O")])
    g.append([("Date of release for adoption", "O"), (fmt_date_en(r.doc_date - timedelta(days=rng.randrange(10, 120)), rng), "O"),
              ("Legal custody", "O"), (AGENCY_EN, "O")])

    g.append([("I. Family Status:", "O"), ("Mother:", "O")]
             + kv("Name, age and occupation", rng.choice(["Both parents are unknown.", "Unknown."]) if abandoned
                  else r.mother.romanize(rng), "PARENT_NAME")
             + ([] if abandoned else [(f", {rng.randrange(18, 42)}, {rng.choice(JOB_EN)}.", "O")]))
    g.append([("Nationality and race", "O"), (rng.choice(["Presumed to be a Korean.", "Korean."]), "O"),
              ("Marital relationship with the child's father", "O"),
              ("Unknown." if abandoned else rng.choice(["Unmarried.", "Legally married.", "Common-law marriage."]), "O")])
    g.append([("Physical condition and health", "O"), ("Unknown." if abandoned else "Good.", "O")])
    g.append([("Father:", "O")]
             + kv("Name, age and occupation", "Unknown." if abandoned or rng.random() < 0.2 else r.father.romanize(rng), "PARENT_NAME")
             + [("Nationality and race", "O"), (rng.choice(["Presumed to be a Korean.", "Korean."]), "O"),
                ("Physical condition and health", "O"), ("Unknown." if abandoned else "Good.", "O")])

    g.append([("Siblings :", "O"), ("Name, sex, age and his/her relationship with the child", "O"),
              ("Unknown." if abandoned else rng.choice(["None.", f"{sibling(r).romanize(rng)}, older sibling."]), "O")])
    g.append([("Foster Parents or Guardian :", "O"), ("Name, age and occupation", "O"), ("■■■■■■", "REDACTED"),
              ("Competency of his/her care and attitude toward the child", "O"),
              (f"The foster mother cares for {poss} needs warmly.", "O")])
    g.append([("Additional information relating to the Item I.", "O"), ("None.", "O")])
    origin = origin_abandoned_en(r, rng) if abandoned else origin_known_en(r, rng)
    ov, ol = _maybe_redact(origin, "ORIGIN_STATUS", "en", rng, red)
    g.append([("II. Background Information of the Child:", "O"), ("Care of the child during the past time", "O"), (ov, ol),
              (f"Since then {pron} has been cared for at the {rng.choice(['Children', 'Babies'])}' Home.", "O")])
    g.append([("Living experiences with any sibling", "O"), ("None.", "O"),
              ("Number of years attended school and school achievement", "O"), ("Not applicable.", "O")])
    g.append([("Physical and health condition during the past time", "O"),
              (f"According to the records of the Children's Home {pron} was healthy enough at that time of placement "
               f"and since then has been very well without any medical problem.", "O")])
    g.append([("Medical history of severe or heriditary disease, or operation", "O"), ("None.", "O"),
              ("Vaccinations given against Smallpox DPT Diphtheria Polio BCG", "O"), ("Number of times", "O"),
              ("Date of last injection", "O"), (rng.choice(["None.", fmt_date_en(r.doc_date, rng)]), "O")])

    g.append([("III. Worker's Observation on the Child:", "O"), ("Height and Weight", "O"),
              (f"{rng.randrange(20, 38)} Inches {rng.randrange(10, 30)} Pounds as of {fmt_date_en(r.doc_date, rng)}", "O")])
    g.append([("Physical appearance and health", "O"), (f"{pron.capitalize()} has black hair and dark brown eyes.", "O"),
              ("Personality and maturity", "O"), (rng.choice(["Cheerful and friendly.", "Shy with strangers.", "Active."]), "O")])
    g.append([("Particular interest and talent", "O"), ("None noted.", "O"),
              ("Additional information relating to the Item III.", "O"), ("■■■■", "REDACTED")])
    rec_name, rec_lab = _maybe_redact(r.child.romanize(rng), "CHILD_NAME", "en", rng, red)
    g.append([("IV. Recommendation:", "O"), (rec_name, rec_lab),
              (f"is in need of any proper adoptive placement for {poss} better opportunity for normal growth and "
               f"development in future and is recommended for consideration of overseas adoptive placement.", "O"),
              (f"(Mrs.) {w.romanize(rng)} Social Worker", "O")])
    return g

# Registry — build_ner_split in "generate_synthetic_data(AI).py" cycles through these

FormFn = Callable[[ChildRecord, random.Random, float], List[Group]]

FORM_TEMPLATES: List[Tuple[str, str, str, FormFn]] = [
    # (template id,         doc_type,             lang, function)
    ("kss_request_modern", "AGENCY_INTAKE",      "ko", form_kss_request_modern),
    ("kss_request_old",    "AGENCY_INTAKE",      "ko", form_kss_request_old),
    ("kss_study_hanja",    "CHILD_STUDY_REPORT", "ko", form_kss_study_hanja),
    ("kss_study_en",       "CHILD_STUDY_REPORT", "en", form_kss_study_en),
]


if __name__ == "__main__":   # quick look: python "ml/form_templates(AI).py"
    build_pools, make_record = _gen.build_pools, _gen.make_record
    pools, _ = build_pools(2025)
    rng = random.Random(1)
    rec = make_record(pools, rng, 0)
    for tid, _, _, fn in FORM_TEMPLATES:
        print(f"\n=== {tid} (one {MAX_WORDS}-word window) ===")
        print(" ".join(f"[{t}]/{l}" if l != "O" else t for t, l in take_window(fn(rec, rng, 0.12), rng) if t))
