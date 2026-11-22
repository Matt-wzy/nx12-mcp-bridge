"""Tests for the embedded GB/T 20330-2006 tap-drill tables

(tap_drill_tables, nx_query_tap_drill's data layer, shift 61).



Arbitration: the official scan (bzxz preview, 5 pages - cover/前言/

表1 both pages/表2 first page) pins 表1 (37 coarse rows) and 表2's

first 30 rows cell-for-cell against the 164580 transcription; the

小径 columns are locked across ALL 128 rows by two identities (D1

min == round(D - 1.0825317·P, 3); max - min == TD1(grade) with

per-pitch uniqueness - the same-pitch delta structure caught two

single-cell transcription typos in the 164580 page, arbitrated by

dozens of same-pitch rows as M38×1.5 5Hmax=36.612 and M48×3

6Hmax=45.252); the drill column (the answer itself) is pinned below

as literals generated from the parsed transcription (zero hand

transcription) and cross-checked against two manufacturer

quick-reference tables (mmsonline: 62/64 rows agree - its M12×1.25

10.7 is a house variant, arbitrated to the standard's 10.8 by the

MMC table) plus JIS-lineage spot checks. Archives in

work/tmp_gbt20330/.



nominal/pitch are exact (1e-6 window); M60+ is outside 表1 (mmson-

line carries coarse values beyond M56 - correctly NOT_IN_TABLE here).

"""



import pytest



from nx_mcp.tap_drill_tables import (

    _T1_ROWS,

    _T2_ROWS,

    query_tap_drill,

)

from nx_mcp.fit_tables import FitQueryError





# ---- 钻径列全量钉值（128 行，程序化生成字面钉死）---------------------------



# (公称直径, 螺距, 麻花钻直径)

_DRILL_PIN = [

    (1, 0.25, 0.75),

    (1.1, 0.25, 0.85),

    (1.2, 0.25, 0.95),

    (1.4, 0.3, 1.1),

    (1.6, 0.35, 1.25),

    (1.8, 0.35, 1.45),

    (2, 0.4, 1.6),

    (2.2, 0.45, 1.75),

    (2.5, 0.45, 2.05),

    (3, 0.5, 2.5),

    (3.5, 0.6, 2.9),

    (4, 0.7, 3.3),

    (4.5, 0.75, 3.7),

    (5, 0.8, 4.2),

    (6, 1, 5),

    (7, 1, 6),

    (8, 1.25, 6.8),

    (9, 1.25, 7.8),

    (10, 1.5, 8.5),

    (11, 1.5, 9.5),

    (12, 1.75, 10.2),

    (14, 2, 12),

    (16, 2, 14),

    (18, 2.5, 15.5),

    (20, 2.5, 17.5),

    (22, 2.5, 19.5),

    (24, 3, 21),

    (27, 3, 24),

    (30, 3.5, 26.5),

    (33, 3.5, 29.5),

    (36, 4, 32),

    (39, 4, 35),

    (42, 4.5, 37.5),

    (45, 4.5, 40.5),

    (48, 5, 43),

    (52, 5, 47),

    (56, 5.5, 50.5),

    (2.5, 0.35, 2.15),

    (3, 0.35, 2.65),

    (3.5, 0.35, 3.15),

    (4, 0.5, 3.5),

    (4.5, 0.5, 4),

    (5, 0.5, 4.5),

    (5.5, 0.5, 5),

    (6, 0.75, 5.2),

    (7, 0.75, 6.2),

    (8, 0.75, 7.2),

    (9, 0.75, 8.2),

    (10, 0.75, 9.2),

    (11, 0.75, 10.2),

    (8, 1, 7),

    (9, 1, 8),

    (10, 1, 9),

    (11, 1, 10),

    (12, 1, 11),

    (14, 1, 13),

    (15, 1, 14),

    (16, 1, 15),

    (17, 1, 16),

    (18, 1, 17),

    (20, 1, 19),

    (22, 1, 21),

    (24, 1, 23),

    (25, 1, 24),

    (27, 1, 26),

    (28, 1, 27),

    (30, 1, 29),

    (10, 1.25, 8.8),

    (12, 1.25, 10.8),

    (14, 1.25, 12.8),

    (12, 1.5, 10.5),

    (14, 1.5, 12.5),

    (15, 1.5, 13.5),

    (16, 1.5, 14.5),

    (17, 1.5, 15.5),

    (18, 1.5, 16.5),

    (20, 1.5, 18.5),

    (22, 1.5, 20.5),

    (24, 1.5, 22.5),

    (25, 1.5, 23.5),

    (26, 1.5, 24.5),

    (27, 1.5, 25.5),

    (28, 1.5, 26.5),

    (30, 1.5, 28.5),

    (32, 1.5, 30.5),

    (33, 1.5, 31.5),

    (35, 1.5, 33.5),

    (36, 1.5, 34.5),

    (38, 1.5, 36.5),

    (39, 1.5, 37.5),

    (40, 1.5, 38.5),

    (42, 1.5, 40.5),

    (45, 1.5, 43.5),

    (48, 1.5, 46.5),

    (50, 1.5, 48.5),

    (52, 1.5, 50.5),

    (18, 2, 16),

    (20, 2, 18),

    (22, 2, 20),

    (24, 2, 22),

    (25, 2, 23),

    (27, 2, 25),

    (28, 2, 26),

    (30, 2, 28),

    (32, 2, 30),

    (33, 2, 31),

    (36, 2, 34),

    (39, 2, 37),

    (40, 2, 38),

    (42, 2, 40),

    (45, 2, 43),

    (48, 2, 46),

    (50, 2, 48),

    (52, 2, 50),

    (30, 3, 27),

    (33, 3, 30),

    (36, 3, 33),

    (39, 3, 36),

    (40, 3, 37),

    (42, 3, 39),

    (45, 3, 42),

    (48, 3, 45),

    (50, 3, 47),

    (52, 3, 49),

    (42, 4, 38),

    (45, 4, 41),

    (48, 4, 44),

    (52, 4, 48),

]





@pytest.mark.parametrize("nom,pitch,drill", _DRILL_PIN)

def test_drill_column_all_rows(nom, pitch, drill):

    res = query_tap_drill(nom, pitch)

    assert res["count"] == 1

    row = res["rows"][0]

    assert row["pitch"] == pitch

    assert row["drill_mm"] == drill





# ---- 小径列恒等式防错网（128/128）-------------------------------------------

def test_minor_min_formula_identity():
    # 小径最小列 == round(D - 1.0825317·P, 3)（GB/T 197 小径基本值）
    for (d, p, h5, h6, h7, d1min, drill) in _T1_ROWS + _T2_ROWS:
        assert d1min == round(d - 1.0825317 * p, 3), (d, p)


def test_td1_per_pitch_uniqueness():
    # 等级最大-最小 == TD1（等级，P）且同螺距组内唯一——转录错侦测网
    from collections import defaultdict
    deltas = defaultdict(set)
    for (d, p, h5, h6, h7, d1min, drill) in _T1_ROWS + _T2_ROWS:
        for grade, v in (("5H", h5), ("6H", h6), ("7H", h7)):
            if v is not None:
                deltas[(p, grade)].add(round(v - d1min, 3))
    multi = {k: v for k, v in deltas.items() if len(v) > 1}
    assert multi == {}, multi


def test_corrected_cells_pinned():
    # 164580 两处单格转录错（结构恒等式侦测、同螺距几十行裁决）——
    # 钉死防"修"回错值
    r38 = query_tap_drill(38.0, 1.5)["rows"][0]
    assert r38["minor_5h_max"] == 36.612   # 164580 误印 35.612
    r48 = query_tap_drill(48.0, 3.0)["rows"][0]
    assert r48["minor_6h_max"] == 45.252   # 164580 误印 46.252


def test_official_scan_sample_pinned():
    # 官方扫描件逐格目检锚点（表1 首尾 + 表2 首页首尾）
    r = query_tap_drill(6.0, 1.0)["rows"][0]
    assert (r["minor_5h_max"], r["minor_6h_max"], r["minor_7h_max"],
            r["minor_min"], r["drill_mm"]) == (5.107, 5.153, 5.217,
                                               4.917, 5.0)
    r56 = query_tap_drill(56.0, 5.5)["rows"][0]
    assert (r56["minor_5h_max"], r56["drill_mm"]) == (50.646, 50.5)
    r25 = query_tap_drill(2.5, 0.35)["rows"][0]
    assert (r25["minor_5h_max"], r25["minor_7h_max"],
            r25["drill_mm"]) == (2.201, None, 2.15)
    r10 = query_tap_drill(10.0, 1.25)["rows"][0]
    assert (r10["minor_5h_max"], r10["drill_mm"]) == (8.859, 8.8)


def test_table_split_and_shares():
    # 表1 37 行粗牙止于 M56×5.5；表2 91 行细牙始于 2.5×0.35
    assert len(_T1_ROWS) == 37 and len(_T2_ROWS) == 91
    assert (_T1_ROWS[0][0], _T1_ROWS[0][1]) == (1.0, 0.25)
    assert (_T1_ROWS[-1][0], _T1_ROWS[-1][1]) == (56.0, 5.5)
    assert (_T2_ROWS[0][0], _T2_ROWS[0][1]) == (2.5, 0.35)
    assert (_T2_ROWS[-1][0], _T2_ROWS[-1][1]) == (52.0, 4.0)


def test_no_pitch_query_coarse_first():
    # 不带 pitch：返回该公称全部螺距行（粗牙在前）
    r6 = query_tap_drill(6.0)
    assert r6["count"] == 2
    assert r6["rows"][0]["series_cn"] == "粗牙"
    assert [x["pitch"] for x in r6["rows"]] == [1.0, 0.75]
    r10 = query_tap_drill(10.0)
    assert r10["count"] == 4
    assert r10["rows"][0]["pitch"] == 1.5


# ---- 覆盖外包络与负例 -------------------------------------------------------

def test_not_in_table_envelope():
    # 表1 止于 M56（mmsonline 的 M60~M100 粗牙值佐证此边界）
    for nom, p in ((60.0, 0.0), (64.0, 6.0), (0.9, 0.25)):
        with pytest.raises(FitQueryError) as ei:
            query_tap_drill(nom, p)
        assert ei.value.code == "NX_TAP_DRILL_NOT_IN_TABLE"
        assert "GB/T 20330-2006" in ei.value.message
    # 螺距组合不存在（M6 无 0.5 细牙；M12 无 2.0）
    for nom, p in ((6.0, 0.5), (12.0, 2.0), (10.0, 2.5)):
        with pytest.raises(FitQueryError) as ei:
            query_tap_drill(nom, p)
        assert ei.value.code == "NX_TAP_DRILL_NOT_IN_TABLE"
        assert "every pitch" in ei.value.message or "表3~6" in \
            ei.value.message


def test_bad_params_negative():
    for nom, p in ((0.0, 1.0), (-6.0, 1.0), (6.0, -0.5)):
        with pytest.raises(FitQueryError) as ei:
            query_tap_drill(nom, p)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window():
    res = query_tap_drill(6.0 + 5e-7, 1.0)
    assert res["rows"][0]["drill_mm"] == 5.0
    with pytest.raises(FitQueryError):
        query_tap_drill(6.1, 1.0)


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_tap_drill(6.0, 1.0)
    joined = "\n".join(res["notes"])
    assert "大径）减去螺距" in joined           # 范围章原则
    assert "5H/6H/7H" in joined and "GB/T 197" in joined
    assert "GB/T 193-2003" in joined           # 表1 依据
    assert "UNC/UNF" in joined                 # 表3~6 未收录指路
    assert "ISO 2306" in joined                # 采标
    assert "nx_query_counterbore" in joined    # 家族指路


def test_message_content():
    res = query_tap_drill(6.0, 1.0)
    assert "GB/T 20330-2006" in res["message"]
    assert "粗牙" in res["message"] and "5 mm" in res["message"]
    assert "5.107" in res["message"] and "4.917" in res["message"]
    res_f = query_tap_drill(10.0, 1.25)
    assert "细牙" in res_f["message"] and "8.8 mm" in res_f["message"]


def test_coverage_text():
    res = query_tap_drill(6.0)
    assert "GB/T 20330-2006" in res["coverage"]
    assert "表3~6" in res["coverage"]


def test_tables_constant_shapes():
    assert len(_T1_ROWS) + len(_T2_ROWS) == 128
    for row in _T1_ROWS + _T2_ROWS:
        (d, p, h5, h6, h7, d1min, drill) = row
        assert d > 0 and p > 0 and drill > 0
        # 钻径落在小径带内（min ≤ drill ≤ 6H 最大——官方表值结构）
        assert d1min <= drill, (d, p)
        top = h6 if h6 is not None else (h5 if h5 is not None else h7)
        assert drill <= top, (d, p)
