"""Tests for the embedded GB/T 1184-1996 untoleranced geometrical
tolerance tables (geo_tolerance_tables, nx_query_geo_tolerance's data
layer, shift 59).

Pins are the multi-source-arbitrated table values: the official GB/T
1184-1996 original scan (3-page PDF, antpedia archive - the arbiter,
表3 ruling lines pixel-verified at 600dpi) + an independent 15-page
scan (heatsink archive) + 164580 raw HTML (info_415480) + the ISO
2768-2:1989(E) official sample PDF (standards.iteh.ai CDN). Archives
in work/tmp_gbt1184/. All four sources agree cell-for-cell on 表1/表2/
表4; 表3's merged cells (H=0.5 across ALL four segments, K=0.6 across
≤100 and >100~300) are arbitrated by the official prints' ruling
lines - flattened HTML shows H as a lone [H,0.5] row and K as
[K,0.6,0.8,1] with no span attributes (blank ≠ missing data, shift-56
lesson recurrence).

Cross-family identity: GB/T 1184-1996 is a cell-exact eqv adoption of
ISO 2768-2:1989 - NO modification points (unlike GB/T 1804-2000 表2).
That identity is itself pinned below so a future "fix" cannot drift
the tables apart silently.

⚠ zone semantics: unlike GB/T 1804's symmetric deviations, a
geometrical tolerance value is the tolerance-ZONE width - upper/lower
limit pairs are intentionally absent and the tests pin their absence.

Unlike the nominal-lookup siblings (spline/keyway), this tool is
SEGMENT-indexed, so every in-coverage size resolves - no 1e-6 window
applies; boundaries belong to the segment they close ("≤10" includes
10, ">10~30" is >10..30, top segment >1000~3000 closes at 3000).
"""

import math

import pytest

from nx_mcp.geo_tolerance_tables import (
    _PERP_ROWS,
    _RUNOUT_ROWS,
    _STRAIGHT_ROWS,
    _SYM_ROWS,
    query_geo_tolerance,
)
from nx_mcp.fit_tables import FitQueryError


# ---- 表1 直线度和平面度全量钉值（6 段 x 3 级 = 18 格）----------------------

_STRAIGHT_SEG_SIZE = {
    "≤10": 5.0, ">10~30": 20.0, ">30~100": 60.0, ">100~300": 200.0,
    ">300~1000": 600.0, ">1000~3000": 2000.0,
}

_STRAIGHT_PIN = [
    (5.0, "H", 0.02), (5.0, "K", 0.05), (5.0, "L", 0.1),
    (20.0, "H", 0.05), (20.0, "K", 0.1), (20.0, "L", 0.2),
    (60.0, "H", 0.1), (60.0, "K", 0.2), (60.0, "L", 0.4),
    (200.0, "H", 0.2), (200.0, "K", 0.4), (200.0, "L", 0.8),
    (600.0, "H", 0.3), (600.0, "K", 0.6), (600.0, "L", 1.2),
    (2000.0, "H", 0.4), (2000.0, "K", 0.8), (2000.0, "L", 1.6),
]


@pytest.mark.parametrize("size,cls,val", _STRAIGHT_PIN)
def test_straight_all_cells(size, cls, val):
    res = query_geo_tolerance(size, 1, cls)
    assert res["table"] == 1 and res["table_cn"] == "直线度和平面度"
    assert res["segment"] in _STRAIGHT_SEG_SIZE
    assert _STRAIGHT_SEG_SIZE[res["segment"]] == size
    assert res["value_mm"] == val
    assert res["value_display"] == "%g" % val
    assert res["row_mm"][cls] == val
    assert res["query_size"] == size


def test_straight_segment_rows():
    # 每段整行三列一次对账（18 格的第二重钉法）
    expected_rows = {
        "≤10": {"H": 0.02, "K": 0.05, "L": 0.1},
        ">10~30": {"H": 0.05, "K": 0.1, "L": 0.2},
        ">30~100": {"H": 0.1, "K": 0.2, "L": 0.4},
        ">100~300": {"H": 0.2, "K": 0.4, "L": 0.8},
        ">300~1000": {"H": 0.3, "K": 0.6, "L": 1.2},
        ">1000~3000": {"H": 0.4, "K": 0.8, "L": 1.6},
    }
    for seg, size in _STRAIGHT_SEG_SIZE.items():
        res = query_geo_tolerance(size, 1, "K")
        assert res["segment"] == seg, size
        assert res["row_mm"] == expected_rows[seg], seg
        assert set(res["row_display"]) == {"H", "K", "L"}


# ---- 表2 垂直度全量钉值（4 段 x 3 级 = 12 格）------------------------------

_PERP_SEG_SIZE = {"≤100": 80.0, ">100~300": 200.0, ">300~1000": 600.0,
                  ">1000~3000": 2000.0}

_PERP_PIN = [
    (80.0, "H", 0.2), (80.0, "K", 0.4), (80.0, "L", 0.6),
    (200.0, "H", 0.3), (200.0, "K", 0.6), (200.0, "L", 1.0),
    (600.0, "H", 0.4), (600.0, "K", 0.8), (600.0, "L", 1.5),
    (2000.0, "H", 0.5), (2000.0, "K", 1.0), (2000.0, "L", 2.0),
]


@pytest.mark.parametrize("size,cls,val", _PERP_PIN)
def test_perp_all_cells(size, cls, val):
    res = query_geo_tolerance(size, 2, cls)
    assert res["table"] == 2 and res["table_cn"] == "垂直度"
    assert res["segment"] in _PERP_SEG_SIZE
    assert res["value_mm"] == val
    assert res["row_mm"][cls] == val


# ---- 表3 对称度全量钉值（4 段 x 3 级 = 12 格，含合并格）--------------------

_SYM_SEG_SIZE = {"≤100": 80.0, ">100~300": 200.0, ">300~1000": 600.0,
                 ">1000~3000": 2000.0}

_SYM_PIN = [
    (80.0, "H", 0.5), (80.0, "K", 0.6), (80.0, "L", 0.6),
    (200.0, "H", 0.5), (200.0, "K", 0.6), (200.0, "L", 1.0),
    (600.0, "H", 0.5), (600.0, "K", 0.8), (600.0, "L", 1.5),
    (2000.0, "H", 0.5), (2000.0, "K", 1.0), (2000.0, "L", 2.0),
]


@pytest.mark.parametrize("size,cls,val", _SYM_PIN)
def test_sym_all_cells(size, cls, val):
    res = query_geo_tolerance(size, 3, cls)
    assert res["table"] == 3 and res["table_cn"] == "对称度"
    assert res["segment"] in _SYM_SEG_SIZE
    assert res["value_mm"] == val
    assert res["row_mm"][cls] == val


def test_sym_merged_cells_pinned():
    # 官方原件分格线像素核验：H 行 0.5 单格跨全部四段、K 行 0.6 跨前
    # 两段（≤100 与 >100~300 共格）——防"修"回独立值/错位值
    for size in _SYM_SEG_SIZE.values():
        res = query_geo_tolerance(size, 3, "H")
        assert res["row_mm"]["H"] == 0.5, size
    assert query_geo_tolerance(80.0, 3, "K")["row_mm"]["K"] == \
        query_geo_tolerance(200.0, 3, "K")["row_mm"]["K"] == 0.6
    # 合并格说明随行
    res = query_geo_tolerance(80.0, 3, "K")
    joined = "\n".join(res["notes"])
    assert "合并格" in joined and "跨" in joined


# ---- 表4 圆跳动（单值三行，与长度无关）-------------------------------------

def test_runout_all_values():
    for cls, val in (("H", 0.1), ("K", 0.2), ("L", 0.5)):
        res = query_geo_tolerance(0.0, 4, cls)
        assert res["table"] == 4 and res["table_cn"] == "圆跳动"
        assert res["value_mm"] == val
        assert res["row_mm"] == {"H": 0.1, "K": 0.2, "L": 0.5}
        assert res["query_size"] is None and res["segment"] is None
        assert "与基本长度无关" in res["message"]


def test_runout_size_explicitly_rejected():
    # 表4 传 size= 显式拒绝（绝不静默忽略冗余参数）
    with pytest.raises(FitQueryError) as ei:
        query_geo_tolerance(50.0, 4, "K")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "与基本长度无关" in ei.value.message


# ---- 跨族恒等式：GB/T 1184 == ISO 2768-2 逐格（无修改点）-------------------

def test_gb_is_iso2768_2_cell_exact():
    # ISO 2768-2:1989(E) Table 1/2/3/4 原件样张（iteh CDN）逐格值——
    # GB/T 1184-1996 是逐格忠实采标，恒等式钉死防两表漂移
    iso_straight = {
        "H": (0.02, 0.05, 0.1, 0.2, 0.3, 0.4),
        "K": (0.05, 0.1, 0.2, 0.4, 0.6, 0.8),
        "L": (0.1, 0.2, 0.4, 0.8, 1.2, 1.6),
    }
    iso_perp = {
        "H": (0.2, 0.3, 0.4, 0.5),
        "K": (0.4, 0.6, 0.8, 1.0),
        "L": (0.6, 1.0, 1.5, 2.0),
    }
    iso_sym = {
        "H": (0.5, 0.5, 0.5, 0.5),
        "K": (0.6, 0.6, 0.8, 1.0),
        "L": (0.6, 1.0, 1.5, 2.0),
    }
    assert _STRAIGHT_ROWS == iso_straight
    assert _PERP_ROWS == iso_perp
    assert _SYM_ROWS == iso_sym
    assert _RUNOUT_ROWS == {"H": 0.1, "K": 0.2, "L": 0.5}


def test_zone_semantics_no_pm_pairs():
    # 形位公差值是公差带宽度：value_mm 单值、无 ±极限尺寸对字段
    res = query_geo_tolerance(200.0, 1, "K")
    assert res["value_mm"] == 0.4
    assert "公差带宽度" in res["message"]
    assert "upper_mm" not in res and "limit_upper_mm" not in res


# ---- 恒等式防错网（单调性）-------------------------------------------------

def test_class_order_within_segment():
    # 段内 L >= K >= H（四表全段）
    for table, segs in ((1, _STRAIGHT_SEG_SIZE), (2, _PERP_SEG_SIZE),
                        (3, _SYM_SEG_SIZE)):
        for seg, size in segs.items():
            row = query_geo_tolerance(size, table, "K")["row_mm"]
            assert row["L"] >= row["K"] >= row["H"], (table, seg)


def test_monotonic_across_segments():
    # K 级跨段不降（表1/表2/表3）
    for table, segs in ((1, _STRAIGHT_SEG_SIZE), (2, _PERP_SEG_SIZE),
                        (3, _SYM_SEG_SIZE)):
        prev = 0.0
        for seg, size in segs.items():
            v = query_geo_tolerance(size, table, "K")["value_mm"]
            assert v >= prev, (table, seg)
            prev = v


# ---- 分段边界归属（边界归闭合它的分段）-------------------------------------

def test_straight_boundary_membership():
    cases = [
        (0.01, "≤10"), (10.0, "≤10"), (10.001, ">10~30"), (30.0, ">10~30"),
        (30.001, ">30~100"), (100.0, ">30~100"), (100.001, ">100~300"),
        (300.0, ">100~300"), (300.001, ">300~1000"), (1000.0, ">300~1000"),
        (1000.001, ">1000~3000"), (3000.0, ">1000~3000"),
    ]
    for size, seg in cases:
        res = query_geo_tolerance(size, 1, "K")
        assert res["segment"] == seg, (size, res["segment"])


def test_perp_sym_boundary_membership():
    cases = [
        (0.01, "≤100"), (100.0, "≤100"), (100.001, ">100~300"),
        (300.0, ">100~300"), (300.001, ">300~1000"), (1000.0, ">300~1000"),
        (1000.001, ">1000~3000"), (3000.0, ">1000~3000"),
    ]
    for size, seg in cases:
        assert query_geo_tolerance(size, 2, "K")["segment"] == seg, size
        assert query_geo_tolerance(size, 3, "K")["segment"] == seg, size


# ---- 覆盖外包络与负例 -------------------------------------------------------

def test_not_in_table_envelope():
    for table in (1, 2, 3):
        with pytest.raises(FitQueryError) as ei:
            query_geo_tolerance(3000.01, table, "K")
        assert ei.value.code == "NX_GEO_TOL_NOT_IN_TABLE"
        assert "GB/T 1184-1996" in ei.value.message
        assert "3000" in ei.value.message   # 包络点名


def test_bad_params_negative():
    # size<=0（表1~3）；NaN 的 >0 比较恒 False 落 BAD_PARAMS（58 班同款）
    for size in (0.0, -5.0, float("nan")):
        for table in (1, 2, 3):
            with pytest.raises(FitQueryError) as ei:
                query_geo_tolerance(size, table, "K")
            assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    # 等级非法（点名三字母）
    for cls in ("x", "m", "H7", ""):
        with pytest.raises(FitQueryError) as ei:
            query_geo_tolerance(80.0, 1, cls)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "H（高级）" in ei.value.message
        assert "L（低级）" in ei.value.message
    # 表号非法（点名四表）
    for table in (0, 5, "2"):
        with pytest.raises(FitQueryError) as ei:
            query_geo_tolerance(80.0, table, "K")
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "圆跳动" in ei.value.message
    # 表4 + size → BAD_PARAMS（NaN 同样拒绝）
    with pytest.raises(FitQueryError) as ei:
        query_geo_tolerance(float("nan"), 4, "K")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_class_echo_and_default_k():
    # 缺省 K 级（图样标注 GB/T 1184-K 的 K——车间默认档）
    res = query_geo_tolerance(80.0, 2)
    assert res["tol_class"] == "K" and res["class_cn"] == "K 级"
    assert res["value_mm"] == 0.4
    # 大小写不敏感
    assert query_geo_tolerance(80.0, 2, "h")["value_mm"] == 0.2
    assert query_geo_tolerance(80.0, 2, "l")["value_mm"] == 0.6


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_geo_tolerance(80.0, 1, "K")
    joined = "\n".join(res["notes"])
    assert "GB/T 1184-K" in joined          # 图样标注（第6章）
    assert "不应当按惯例拒收" in joined       # 第8章
    assert "ISO 2768-2:1989" in joined      # 采标
    assert "GB 1184-80" in joined           # 代替标准
    assert "GB/T 1804" in joined            # 尺寸未注公差指路
    assert "去除材料" in joined              # 第1章适用范围
    assert "平行度" in joined and "5.2.1" in joined    # 规则面
    assert "圆度" in joined and "5.1.2" in joined      # 规则面
    assert "同轴度" in joined                # 5.2.4


def test_message_and_notes_per_table():
    r1 = query_geo_tolerance(600.0, 1, "K")
    assert "直线度" in r1["message"] and "较长一侧" in r1["message"]
    r2 = query_geo_tolerance(80.0, 2, "K")
    assert "较短边" in r2["message"] and "90°" in "\n".join(r2["notes"])
    r3 = query_geo_tolerance(80.0, 3, "K")
    assert "中心平面" in "\n".join(r3["notes"])
    r4 = query_geo_tolerance(0.0, 4, "K")
    assert "支承面" in r4["message"]


def test_coverage_text():
    for table in (1, 2, 3):
        res = query_geo_tolerance(80.0, table, "K")
        assert "GB/T 1184-1996" in res["coverage"], table
    res = query_geo_tolerance(0.0, 4, "K")
    assert "GB/T 1184-1996" in res["coverage"]


def test_tables_constant_shapes():
    # 常量结构自检：行宽与分段数一致、表3 合并格值钉死
    assert len(_STRAIGHT_ROWS) == 3
    assert all(len(v) == 6 for v in _STRAIGHT_ROWS.values())
    assert len(_PERP_ROWS) == 3
    assert all(len(v) == 4 for v in _PERP_ROWS.values())
    assert _SYM_ROWS["H"] == (0.5, 0.5, 0.5, 0.5)
    assert _SYM_ROWS["K"] == (0.6, 0.6, 0.8, 1.0)
    assert _SYM_ROWS["L"] == (0.6, 1.0, 1.5, 2.0)
    assert all(math.isfinite(x)
               for rows in (_STRAIGHT_ROWS, _PERP_ROWS, _SYM_ROWS)
               for v in rows.values() for x in v)
