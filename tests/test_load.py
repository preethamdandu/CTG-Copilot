"""Header metadata parsing. Record 1001's published header is the known case."""

from ctg.load import parse_header_comments

# Public header fields for CTU-UHB record 1001 (PhysioNet 1.0.0).
RECORD_1001_COMMENTS = [
    "#----- Additional parameters for record 1001",
    "#-- Outcome measures",
    "#pH           7.14",
    "#BDecf        8.14",
    "#pCO2         7.7",
    "#BE           -10.5",
    "#Apgar1       6",
    "#Apgar5       8",
    "#-- Fetus/Neonate descriptors",
    "#Gest. weeks  37",
    "#Weight(g)    2660",
    "#Sex          2",
    "#-- Delivery descriptors",
    "#Presentation 2",
    "#Induced      0",
    "#I.stage      232",
    "#II.stage     20",
    "#Deliv. type  1",
    "#dbID         974204",
    "#Sig2Birth    0",
]


def test_record_1001_ph_and_clinical_fields() -> None:
    meta = parse_header_comments(RECORD_1001_COMMENTS)
    assert meta["ph"] == 7.14
    assert meta["bdecf"] == 8.14
    assert meta["pco2"] == 7.7
    assert meta["be"] == -10.5
    assert meta["apgar1"] == 6
    assert meta["apgar5"] == 8
    assert meta["gest_weeks"] == 37
    assert meta["weight_g"] == 2660
    assert meta["deliv_type"] == 1
    assert meta["delivery_type"] == "vaginal"
    assert meta["stage1_min"] == 232
    assert meta["sig2birth"] == 0


def test_comments_without_hash_and_unknown_field() -> None:
    meta = parse_header_comments(["pH 7.20", "Extra marker 4"])
    assert meta["ph"] == 7.20
    assert meta["extra_marker"] == 4


def test_cesarean_code_is_labeled() -> None:
    meta = parse_header_comments(["Deliv. type 2"])
    assert meta["deliv_type"] == 2
    assert meta["delivery_type"] == "cesarean"


def test_banner_lines_are_ignored() -> None:
    meta = parse_header_comments(["#-- Outcome measures", "#----- Additional", "pH 7.01"])
    assert list(meta) == ["ph"]
