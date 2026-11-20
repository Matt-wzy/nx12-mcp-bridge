"""Tests for the embedded GB/T 145-2001 center hole tables
(center_hole_tables, nx_query_center_hole's data layer, shift 55).

Pins are the double/triple-arbitrated table values (164580.com +
机械工程师设计手册 merged matrix, archives in work/tmp_center/; the R
columns arbitrated against the R-type center drill GB/T 6078.3-1998
drill_r.html; column semantics eyeballed from the handbook's type
figures fig145.png). The 60 deg cone geometric identity
l2=(D-d)/2/tan30 and the B-type l2 = A-cone + guard-cone identity
arbitrate the transcription (and pin the inkcad A d=0.8 l2=0.73 print
erratum to the correct 0.78). The GB/T 4459.5-1999 marking pairs are
pinned to the three source-verified annotation examples (教材表7-11 +
mechtool). Coverage misses must raise NX_CENTER_HOLE_NOT_IN_TABLE -
guessing is worse than refusing.
"""

import math

import pytest

from nx_mcp.center_hole_tables import query_center_hole
from nx_mcp.fit_tables import FitQueryError

_TAN30 = math.tan(math.radians(30.0))
_TAN60 = math.tan(math.radians(60.0))


def _cols(res):
    return {c["name"]: c["value_mm"] for c in res["columns"]}


# ---- 最常用的一组：A 型 d=4 ------------------------------------------

def test_a4_full_row():
    res = query_center_hole("A", 4.0)
    assert res["query_kind"] == "A" and res["type_cn"] == "不带护锥"
    assert res["d_nominal"] == 4.0 and res["thread"] == ""
    assert res["bracketed"] is False
    cols = _cols(res)
    assert (cols["D"], cols["l2"], cols["t"]) == (8.5, 3.90, 3.5)
    # GB/T 4459.5-1999 标注示例（可以保留 -> A 型）：D=4/D1=8.5
    assert res["marking"] == "A4/8.5"
    assert len(res["d_list"]) == 14
    assert res["d_list"][0] == 0.5 and res["d_list"][-1] == 10.0
    assert 6.3 in res["d_list"]
    assert "要求保留" in "".join(res["notes"])
    assert "GB/T 145-2001" in res["message"]
    # 列名按型式图（A 型只有 D/l2/t 三列，无 D1/D2）
    assert set(cols) == {"D", "l2", "t"}


def test_a16_marking_not_allowed_example():
    # 不允许保留 -> A 型 1.6/3.35（教材表 7-11 第三例）
    res = query_center_hole("A", 1.6)
    assert res["marking"] == "A1.6/3.35"
    assert _cols(res)["D"] == 3.35


def test_a08_l2_erratum_pinned_to_geometry():
    # inkcad 手册页印 l2=0.73 系排印错：几何恒等式 (1.70-0.80)/2/tan30
    # = 0.7796 -> 0.78（164580 同），钉死推导值防"修"回去
    res = query_center_hole("A", 0.8)
    assert _cols(res)["l2"] == 0.78


def test_b25_full_row_and_marking():
    # GB/T 4459.5-1999 标注示例（要求保留 -> B 型）：D=2.5/D1=8
    res = query_center_hole("B", 2.5)
    assert res["query_kind"] == "B" and res["type_cn"] == "带护锥"
    cols = _cols(res)
    assert (cols["D1"], cols["D2"], cols["l2"], cols["t"]) == (
        5.30, 8.00, 3.20, 2.2)
    assert res["marking"] == "B2.5/8"
    assert set(cols) == {"D1", "D2", "l2", "t"}


def test_b_d1_equals_a_d_same_nominal():
    # B 型 60°锥大端 D1 与 A 型 D 同值同表（逐行对账）
    a_rows = {r["d_nominal"]: _cols(r)["D"]
              for r in (query_center_hole("A", d) for d in
                        [1.0, 1.25, 1.6, 2.0, 2.5, 3.15, 4.0, 5.0,
                         6.3, 8.0, 10.0])}
    b_rows = {r["d_nominal"]: _cols(r)["D1"]
              for r in (query_center_hole("B", d) for d in
                        [1.0, 1.25, 1.6, 2.0, 2.5, 3.15, 4.0, 5.0,
                         6.3, 8.0, 10.0])}
    assert a_rows == b_rows


def test_c8_full_row():
    res = query_center_hole("C", 8.0)
    assert res["query_kind"] == "C" and res["type_cn"] == "带螺纹"
    assert res["thread"] == "M8" and res["d_nominal"] == 8.0
    cols = _cols(res)
    assert (cols["D1"], cols["D2"], cols["D3"], cols["l"], cols["l1"]) == (
        8.4, 12.2, 13.2, 6.0, 3.3)
    # C 型标记格式无源不硬造（留空点名指路 4459.5）
    assert res["marking"] == ""
    assert "GB/T 4459.5" in res["message"]
    assert res["bracketed"] is False
    assert len(res["d_list"]) == 10


def test_r4_drill_arbitrated_columns():
    # R 型末两列 r max/min：中心钻 GB/T 6078.3 d=4 -> r 10.00~12.50
    # （164580 把 r_min 列误标 tmin，按中心钻逐位仲裁钉死）
    res = query_center_hole("R", 4.0)
    assert res["query_kind"] == "R" and res["type_cn"] == "弧形"
    cols = _cols(res)
    assert (cols["D"], cols["l_min"], cols["r_max"], cols["r_min"]) == (
        8.50, 8.9, 12.50, 10.00)
    assert res["marking"] == ""  # R 型标记格式无源不硬造
    assert set(cols) == {"D", "l_min", "r_max", "r_min"}


def test_r1_drill_arbitrated_columns():
    res = query_center_hole("R", 1.0)
    cols = _cols(res)
    assert (cols["r_max"], cols["r_min"], cols["l_min"]) == (3.15, 2.50, 2.3)


def test_kind_lowercase_accepted():
    res = query_center_hole("b", 2.5)
    assert res["query_kind"] == "B" and res["marking"] == "B2.5/8"


# ---- 全量钉值（防错 nets）--------------------------------------------

_TYPE_A_ROWS = [
    # (d, D, l2, t, bracketed)
    (0.50, 1.06, 0.48, 0.5, True),
    (0.63, 1.32, 0.60, 0.6, True),
    (0.80, 1.70, 0.78, 0.7, True),  # l2: inkcad 0.73 排印错，几何仲裁 0.78
    (1.00, 2.12, 0.97, 0.9, False),
    (1.25, 2.65, 1.21, 1.1, True),
    (1.60, 3.35, 1.52, 1.4, False),
    (2.00, 4.25, 1.95, 1.8, False),
    (2.50, 5.30, 2.42, 2.2, False),
    (3.15, 6.70, 3.07, 2.8, False),
    (4.00, 8.50, 3.90, 3.5, False),
    (5.00, 10.60, 4.85, 4.4, True),
    (6.30, 13.20, 5.98, 5.5, False),
    (8.00, 17.00, 7.79, 7.0, True),
    (10.00, 21.20, 9.70, 8.7, False),
]


@pytest.mark.parametrize("d,D,l2,t,br", _TYPE_A_ROWS)
def test_type_a_all_rows(d, D, l2, t, br):
    res = query_center_hole("A", d)
    cols = _cols(res)
    assert (cols["D"], cols["l2"], cols["t"]) == (D, l2, t)
    assert res["bracketed"] is br


_TYPE_B_ROWS = [
    # (d, D1, D2, l2, t, bracketed)
    (1.00, 2.12, 3.15, 1.27, 0.9, False),
    (1.25, 2.65, 4.00, 1.60, 1.1, True),
    (1.60, 3.35, 5.00, 1.99, 1.4, False),
    (2.00, 4.25, 6.30, 2.54, 1.8, False),
    (2.50, 5.30, 8.00, 3.20, 2.2, False),
    (3.15, 6.70, 10.00, 4.03, 2.8, False),
    (4.00, 8.50, 12.50, 5.05, 3.5, False),
    (5.00, 10.60, 16.00, 6.41, 4.4, True),
    (6.30, 13.20, 18.00, 7.36, 5.5, False),
    (8.00, 17.00, 22.40, 9.36, 7.0, True),
    (10.00, 21.20, 28.00, 11.66, 8.7, False),
]


@pytest.mark.parametrize("d,D1,D2,l2,t,br", _TYPE_B_ROWS)
def test_type_b_all_rows(d, D1, D2, l2, t, br):
    res = query_center_hole("B", d)
    cols = _cols(res)
    assert (cols["D1"], cols["D2"], cols["l2"], cols["t"]) == (D1, D2, l2, t)
    assert res["bracketed"] is br


_TYPE_C_ROWS = [
    # (M 公称, D1, D2, D3, l, l1)
    (3, 3.2, 5.3, 5.8, 2.6, 1.8),
    (4, 4.3, 6.7, 7.4, 3.2, 2.1),
    (5, 5.3, 8.1, 8.8, 4.0, 2.4),
    (6, 6.4, 9.6, 10.5, 5.0, 2.8),
    (8, 8.4, 12.2, 13.2, 6.0, 3.3),
    (10, 10.5, 14.9, 16.3, 7.5, 3.8),
    (12, 13.0, 18.1, 19.8, 9.5, 4.4),
    (16, 17.0, 23.0, 25.3, 12.0, 5.2),
    (20, 21.0, 28.4, 31.3, 15.0, 6.4),
    (24, 26.0, 34.2, 38.0, 18.0, 8.0),
]


@pytest.mark.parametrize("m,D1,D2,D3,l,l1", _TYPE_C_ROWS)
def test_type_c_all_rows(m, D1, D2, D3, l, l1):
    res = query_center_hole("C", float(m))
    assert res["thread"] == "M%d" % m
    cols = _cols(res)
    assert (cols["D1"], cols["D2"], cols["D3"], cols["l"], cols["l1"]) == (
        D1, D2, D3, l, l1)


_TYPE_R_ROWS = [
    # (d, D, l_min, r_max, r_min, bracketed)
    (1.00, 2.12, 2.3, 3.15, 2.50, False),
    (1.25, 2.65, 2.8, 4.00, 3.15, True),
    (1.60, 3.35, 3.5, 5.00, 4.00, False),
    (2.00, 4.25, 4.4, 6.30, 5.00, False),
    (2.50, 5.30, 5.5, 8.00, 6.30, False),
    (3.15, 6.70, 7.0, 10.00, 8.00, False),
    (4.00, 8.50, 8.9, 12.50, 10.00, False),
    (5.00, 10.60, 11.2, 16.00, 12.50, True),
    (6.30, 13.20, 14.0, 20.00, 16.00, False),
    (8.00, 17.00, 17.9, 25.00, 20.00, True),
    (10.00, 21.20, 22.5, 31.50, 25.00, False),
]


@pytest.mark.parametrize("d,D,lmin,rmax,rmin,br", _TYPE_R_ROWS)
def test_type_r_all_rows(d, D, lmin, rmax, rmin, br):
    res = query_center_hole("R", d)
    cols = _cols(res)
    assert (cols["D"], cols["l_min"], cols["r_max"], cols["r_min"]) == (
        D, lmin, rmax, rmin)
    assert res["bracketed"] is br
    assert rmin < rmax


# ---- 几何恒等式（推导值仲裁手录值，54 班同款纪律）---------------------

def test_a_cone_identity_all_rows():
    # 60° 锥：l2 = (D - d) / 2 / tan30°（全 14 行 ±0.01）
    for d, D, l2, _t, _br in _TYPE_A_ROWS:
        assert l2 == pytest.approx((D - d) / 2.0 / _TAN30, abs=0.01), (
            "A 型 d=%s l2 违背锥几何" % d)


def test_b_cone_plus_guard_identity_all_rows():
    # B 型 l2 = A 锥部分 + 120° 护锥部分（全 11 行 ±0.01）
    for d, D1, D2, l2, _t, _br in _TYPE_B_ROWS:
        cone = (D1 - d) / 2.0 / _TAN30
        guard = (D2 - D1) / 2.0 / _TAN60
        assert l2 == pytest.approx(cone + guard, abs=0.01), (
            "B 型 d=%s l2 违背锥+护锥几何" % d)


def test_r_cone_identity_sanity():
    # R 型 D 与 A 型同值（60° 锥大端逐行同表），r 覆盖 2.5d~3.15d 量级
    a_d = {row[0]: row[1] for row in _TYPE_A_ROWS}
    for d, D, _lmin, rmax, rmin, _br in _TYPE_R_ROWS:
        assert D == a_d[d]
        assert 2.4 * d <= rmin < rmax <= 3.2 * d


# ---- 负例（覆盖外绝不硬造）-------------------------------------------

def test_not_in_table_between_nominals():
    with pytest.raises(FitQueryError) as ei:
        query_center_hole("A", 4.1)
    assert ei.value.code == "NX_CENTER_HOLE_NOT_IN_TABLE"
    assert "0.5~10" in ei.value.message


def test_not_in_table_above_envelope():
    with pytest.raises(FitQueryError) as ei:
        query_center_hole("A", 15.0)
    assert ei.value.code == "NX_CENTER_HOLE_NOT_IN_TABLE"


def test_c_not_in_table():
    with pytest.raises(FitQueryError) as ei:
        query_center_hole("C", 7.0)
    assert ei.value.code == "NX_CENTER_HOLE_NOT_IN_TABLE"
    assert "M3~M24" in ei.value.message


def test_b_and_r_lower_bound():
    # B/R 系列 d>=1（0.5 只在 A 型）
    for kind in ("B", "R"):
        with pytest.raises(FitQueryError) as ei:
            query_center_hole(kind, 0.5)
        assert ei.value.code == "NX_CENTER_HOLE_NOT_IN_TABLE"


def test_bad_kind_names_four_legal():
    with pytest.raises(FitQueryError) as ei:
        query_center_hole("X", 4.0)
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    for letter in ("A", "B", "C", "R"):
        assert letter in ei.value.message


def test_bad_d():
    for bad in (0.0, -2.0):
        with pytest.raises(FitQueryError) as ei:
            query_center_hole("A", bad)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window_not_fuzzy():
    # 1e-6 窗口只吃浮点噪声，绝不 fuzzy（nx_query_thread_callouts 同款）
    assert query_center_hole("A", 4.0 + 5e-7)["d_nominal"] == 4.0
    with pytest.raises(FitQueryError):
        query_center_hole("A", 4.0 + 1e-4)
