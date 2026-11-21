"""Tests for the embedded GB/T 6403.5-2008 relief groove tables
(relief_groove_tables, nx_query_relief_groove's data layer, shift 56).

Pins are the triple-arbitrated table values: the official 2008 standard
PDF scan (work/tmp_relief/gb6403.5_2008.pdf; per-cell spans verified by
pixel row/column-line coordinates at 300dpi) + mechtool.cn GB/T
6403.5-1986 full-text HTML colspans + ml21.com colspans. Arbitrated
defects (pinned here so they don't get "fixed" back):
- the scanned reprint drops the ">" glyphs in 表1's d row - the ranges
  are ≤10 / >10~50 / >50~100 / >100 (mechtool/ml21 + tiling logic);
- ml21's d row spuriously excludes the b1=0.6 column from ≤10 - the
  official cell borders + mechtool colspan pin ≤10 to INCLUDE b1=0.6;
- 1986 note 2 said r＜3h, the current 2008 says r≤3h.
表1's d ranges tile every positive d (no NOT_IN_TABLE face); 表2~表5
non-nominal b/H must raise NX_RELIEF_GROOVE_NOT_IN_TABLE - guessing is
worse than refusing.
"""

import pytest

from nx_mcp.relief_groove_tables import (
    _T1_COLUMNS,
    _T4_GROUPS,
    _T5_GROUPS,
    query_relief_groove,
)
from nx_mcp.fit_tables import FitQueryError


def _cols(res):
    return res["columns"]


# ---- 表1：9 列全量钉值（含跨列展开后的 b2/h/r 归属）------------------

_T1_PIN = [
    # (列序, b1, b2, h, r, 段)
    (1, 0.6, 2.0, 0.1, 0.2, "≤10"),
    (2, 1.0, 3.0, 0.2, 0.5, "≤10"),
    (3, 1.6, 3.0, 0.2, 0.5, "≤10"),
    (4, 2.0, 4.0, 0.3, 0.8, ">10~50"),
    (5, 3.0, 4.0, 0.4, 1.0, ">10~50"),
    (6, 4.0, 5.0, 0.4, 1.0, ">50~100"),
    (7, 5.0, 5.0, 0.6, 1.6, ">50~100"),
    (8, 8.0, 8.0, 0.8, 2.0, ">100"),
    (9, 10.0, 10.0, 1.2, 3.0, ">100"),
]


@pytest.mark.parametrize("idx,b1,b2,h,r,seg", _T1_PIN)
def test_t1_all_columns(idx, b1, b2, h, r, seg):
    # 逐列查询：该列所在段的查询必含此列且钉值一致
    probe = {"≤10": 5.0, ">10~50": 25.0, ">50~100": 75.0, ">100": 120.0}[seg]
    res = query_relief_groove(1, probe, "A")
    assert res["d_segment"] == seg
    col = next(c for c in _cols(res) if c["index"] == idx)
    assert (col["b1_mm"], col["b2_mm"], col["h_mm"], col["r_mm"]) == (
        b1, b2, h, r)


def test_t1_9_columns_and_internal_consistency():
    assert len(_T1_COLUMNS) == 9
    b1s = [c[1] for c in _T1_COLUMNS]
    assert b1s == sorted(b1s)
    # 全列满足注 2：r ≤ 3h
    for _i, _b1, _b2, h, r, _seg in _T1_COLUMNS:
        assert r <= 3 * h


def test_t1_segment_column_membership():
    # 段内列归属（官方扫描 d 行分格线像素钉死）：
    # ≤10 跨 3 列（含 b1=0.6——ml21 空格转录误差按官方+mechtool 裁决）、
    # >10~50 与 >50~100、>100 各跨 2 列
    assert [c[1] for c in _T1_COLUMNS if c[5] == 0] == [0.6, 1.0, 1.6]
    assert [c[1] for c in _T1_COLUMNS if c[5] == 1] == [2.0, 3.0]
    assert [c[1] for c in _T1_COLUMNS if c[5] == 2] == [4.0, 5.0]
    assert [c[1] for c in _T1_COLUMNS if c[5] == 3] == [8.0, 10.0]


# ---- 表1：型式语义（图1 a~f）-----------------------------------------

def test_t1_kind_a_width_is_b1():
    res = query_relief_groove(1, 25.0, "A")
    assert res["query_kind"] == "A" and res["kind_cn"] == "磨外圆"
    col = _cols(res)[0]
    assert col["b1_mm"] == 2.0 and col["h_mm"] == 0.3 and col["r_mm"] == 0.8
    assert "槽宽=b1=2" in res["message"]


def test_t1_kind_b_width_is_b2():
    # 磨内圆槽宽=b2（图1b）：d=25 段内两列 b2 均 4.0
    res = query_relief_groove(1, 25.0, "B")
    assert res["kind_cn"] == "磨内圆"
    assert all(c["b2_mm"] == 4.0 for c in _cols(res))
    assert "槽宽=b2=4" in res["message"]


def test_t1_kind_c_face_axial_b1_radial_h():
    # 磨外端面（图1c）：轴向槽宽=b1、径向槽深=h
    res = query_relief_groove(1, 120.0, "C")
    assert res["kind_cn"] == "磨外端面"
    assert "轴向槽宽=b1=8" in res["message"]
    assert "径向槽深=h=0.8" in res["message"]


def test_t1_kind_e_both_legs_b1():
    # 磨外圆及端面（图1e）：两腿均 b1
    res = query_relief_groove(1, 75.0, "E")
    assert res["kind_cn"] == "磨外圆及端面"
    assert "圆柱腿宽=b1=4" in res["message"]
    assert "端面腿宽=b1=4" in res["message"]


def test_t1_kind_f_cyl_b2_face_b1():
    # 磨内圆及端面（图1f）：圆柱腿=b2、端面腿=b1
    res = query_relief_groove(1, 75.0, "F")
    assert res["kind_cn"] == "磨内圆及端面"
    assert "圆柱腿宽=b2=5" in res["message"]
    assert "端面腿宽=b1=4" in res["message"]


def test_t1_kind_lowercase_accepted():
    res = query_relief_groove(1, 25.0, "a")
    assert res["query_kind"] == "A"


def test_t1_segment_boundaries():
    # 段边界：10/50/100 的归属（≤ 与 > 语义，不重不漏）
    assert query_relief_groove(1, 10.0, "A")["d_segment"] == "≤10"
    assert query_relief_groove(1, 10.5, "A")["d_segment"] == ">10~50"
    assert query_relief_groove(1, 50.0, "A")["d_segment"] == ">10~50"
    assert query_relief_groove(1, 50.5, "A")["d_segment"] == ">50~100"
    assert query_relief_groove(1, 100.0, "A")["d_segment"] == ">50~100"
    assert query_relief_groove(1, 100.5, "A")["d_segment"] == ">100"


def test_t1_tiny_and_huge_diameters_resolve():
    # 分段全域覆盖：任意 d>0 都有段（表1 无 NOT_IN_TABLE 面）
    assert len(_cols(query_relief_groove(1, 0.01, "A"))) == 3
    assert len(_cols(query_relief_groove(1, 5000.0, "A"))) == 2


# ---- 表2/表3（b 精确公称）--------------------------------------------

def test_t2_full_series():
    pin = [(2.0, 0.5), (3.0, 1.0), (4.0, 1.2), (5.0, 1.6)]
    for b, r in pin:
        res = query_relief_groove(2, b, "")
        assert res["table_cn"] == "平面"
        col = _cols(res)[0]
        assert col["b_mm"] == b and col["r_mm"] == r and col["h_mm"] == 0.0
        assert "H=0.5~1.0" in res["message"]


def test_t3_full_series():
    pin = [(2.0, 1.6, 0.5), (3.0, 2.0, 1.0), (4.0, 2.5, 1.2),
           (5.0, 3.0, 1.6)]
    for b, h, r in pin:
        res = query_relief_groove(3, b, "")
        assert res["table_cn"] == "V形"
        col = _cols(res)[0]
        assert (col["b_mm"], col["h_mm"], col["r_mm"]) == (b, h, r)


def test_t2_t3_not_in_table():
    for table, bad in ((2, 3.5), (2, 1.0), (3, 6.0)):
        with pytest.raises(FitQueryError) as ei:
            query_relief_groove(table, bad, "")
        assert ei.value.code == "NX_RELIEF_GROOVE_NOT_IN_TABLE"
        assert "b=2|3|4|5" in ei.value.message


# ---- 表4 燕尾导轨（H 系列）-------------------------------------------

def test_t4_all_groups():
    # (H, 段文本, b=h, r)——系列精确值逐个查
    pin = [
        (4.2, "≤5", 1.0, 0.5),      # ≤5 区间组（2008 版印 ≤5，非 1986 的 ＜5）
        (6.0, "6~8", 2.0, 0.5),
        (8.0, "6~8", 2.0, 0.5),
        (10.0, "10~16", 3.0, 1.0),
        (12.0, "10~16", 3.0, 1.0),
        (16.0, "10~16", 3.0, 1.0),
        (20.0, "20~32", 4.0, 1.6),
        (25.0, "20~32", 4.0, 1.6),
        (32.0, "20~32", 4.0, 1.6),
        (40.0, "40~63", 5.0, 1.6),
        (50.0, "40~63", 5.0, 1.6),
        (63.0, "40~63", 5.0, 1.6),
        (80.0, "80", 6.0, 2.0),
    ]
    for h, seg, b, r in pin:
        res = query_relief_groove(4, h, "")
        assert res["d_segment"] == seg
        col = _cols(res)[0]
        # b=h（表4 b/h 两行同值同跨——官方扫描+mechtool colspan 双证）
        assert col["b_mm"] == b and col["h_mm"] == b and col["r_mm"] == r
        assert "α=30°~60°" in res["message"]


def test_t4_internal_consistency():
    # 6 组、b 递增、组内系列值与段文本一致
    assert len(_T4_GROUPS) == 6
    bs = [g[2] for g in _T4_GROUPS]
    assert bs == sorted(bs)


def test_t4_not_in_table():
    # 系列间隙（7/9/11/24…）绝不硬造（0.0/负值归 test_bad_d 的 BAD_PARAMS 面）
    for bad in (5.5, 7.0, 9.0, 11.0, 24.0, 45.0, 100.0):
        with pytest.raises(FitQueryError) as ei:
            query_relief_groove(4, bad, "")
        assert ei.value.code == "NX_RELIEF_GROOVE_NOT_IN_TABLE"
        assert "6, 8, 10" in ei.value.message


# ---- 表5 矩形导轨（H 系列）-------------------------------------------

def test_t5_all_groups():
    pin = [
        (8.0, "8~16", 2.0, 1.6, 0.5),
        (10.0, "8~16", 2.0, 1.6, 0.5),
        (16.0, "8~16", 2.0, 1.6, 0.5),
        (20.0, "20~40", 3.0, 2.0, 1.0),
        (40.0, "20~40", 3.0, 2.0, 1.0),
        (50.0, "50~63", 5.0, 3.0, 1.6),
        (63.0, "50~63", 5.0, 3.0, 1.6),
        (80.0, "80~100", 8.0, 5.0, 2.0),
        (100.0, "80~100", 8.0, 5.0, 2.0),
    ]
    for h, seg, b, hh, r in pin:
        res = query_relief_groove(5, h, "")
        assert res["d_segment"] == seg
        col = _cols(res)[0]
        assert (col["b_mm"], col["h_mm"], col["r_mm"]) == (b, hh, r)


def test_t5_series_matches_priority_numbers():
    # 表5 H 系列全 12 值（8~100 优先数系）
    series = [v for _i, _s, _b, _h, _r, vals in _T5_GROUPS for v in vals]
    assert series == [8.0, 10.0, 12.0, 16.0, 20.0, 25.0, 32.0, 40.0,
                      50.0, 63.0, 80.0, 100.0]


def test_t5_not_in_table():
    for bad in (5.0, 9.0, 15.0, 18.0, 45.0, 200.0):
        with pytest.raises(FitQueryError) as ei:
            query_relief_groove(5, bad, "")
        assert ei.value.code == "NX_RELIEF_GROOVE_NOT_IN_TABLE"
        assert "8, 10, 12" in ei.value.message


# ---- 负例（参数面）----------------------------------------------------

def test_bad_table():
    with pytest.raises(FitQueryError) as ei:
        query_relief_groove(6, 25.0, "A")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    for name in ("回转面及端面", "平面", "V形", "燕尾导轨", "矩形导轨"):
        assert name in ei.value.message


def test_bad_kind_names_six_letters():
    with pytest.raises(FitQueryError) as ei:
        query_relief_groove(1, 25.0, "X")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    for letter in ("A", "B", "C", "D", "E", "F"):
        assert letter in ei.value.message


def test_kind_rejected_on_tables_2_to_5():
    # kind= 只属于表1（a~f 型式之分）；表2~5 传 kind 显式拒绝
    for table in (2, 3, 4, 5):
        with pytest.raises(FitQueryError) as ei:
            query_relief_groove(table, 3.0, "B")
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "kind" in ei.value.message


def test_bad_d():
    # 表1 直径、表2~5 选择子都必须为正
    for table in (1, 2, 3, 4, 5):
        with pytest.raises(FitQueryError) as ei:
            query_relief_groove(table, 0.0, "A")
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        with pytest.raises(FitQueryError):
            query_relief_groove(table, -5.0, "A")


def test_exact_nominal_window_not_fuzzy():
    # 1e-6 窗口只吃浮点噪声，绝不 fuzzy（家族同款纪律）
    assert query_relief_groove(2, 3.0 + 5e-7, "")["columns"][0]["b_mm"] == 3.0
    with pytest.raises(FitQueryError):
        query_relief_groove(2, 3.0 + 1e-4, "")
    assert query_relief_groove(5, 80.0 + 5e-7, "")["d_segment"] == "80~100"
