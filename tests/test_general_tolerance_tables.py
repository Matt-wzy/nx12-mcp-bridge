"""Tests for the embedded GB/T 1804-2000 general tolerance tables
(general_tolerance_tables, nx_query_general_tolerance's data layer,
shift 58).

Pins are the multi-source-arbitrated table values: the official GB/T
1804-2000 original scan (8-page PDF, heatsink archive - 600dpi reads of
all three tables, the arbiter) + 164580 full transcription + the ISO
2768-1:1989 English chain (Modulus Metal / DIN ISO 2768) + a Scribd
Chinese chain. Archives in work/tmp_gbt1804/. The ISO chain agrees
cell-for-cell on 表1 (all 32 cells) and 表3 (all 20 cells) and on 表2's
first three segments; 表2's >30 segment is GB's own extension beyond
ISO's three-segment layout (eqv adoption is not cell-for-cell identity)
- official original + two Chinese chains arbitrate it.

表2 f/m and 表2/表3's c/v (表3 f/m) are printed MERGED cells (rowspan):
flattened HTML transcriptions show the value only in the first row and
leave the sibling row blank - blank ≠ missing data (shift-56 lesson
recurrence).

Empty printed cells: 表1 f in >2000~4000 and v in 0.5~3 come back null
with an explicit note - never a fabricated value.

Unlike the nominal-lookup siblings (spline/keyway), this tool is
SEGMENT-indexed, so every in-coverage size resolves - no 1e-6 window
applies; boundaries belong to the segment they close ("0.5~3" includes
both ends, ">3~6" is >3..6).
"""

import pytest

from nx_mcp.general_tolerance_tables import (
    _ANGLE_ROWS,
    _LINEAR_ROWS,
    _RADIUS_ROWS,
    query_general_tolerance,
)
from nx_mcp.fit_tables import FitQueryError


# ---- 表1 线性尺寸全量钉值（8 段 x 4 级 = 32 格）---------------------------

_LINEAR_SEG_SIZE = {
    "0.5~3": 2.0, ">3~6": 4.0, ">6~30": 10.0, ">30~120": 50.0,
    ">120~400": 200.0, ">400~1000": 500.0, ">1000~2000": 1500.0,
    ">2000~4000": 3000.0,
}

# (size, cls, expected ±dev; None = 标准印"—")
_LINEAR_PIN = [
    (2.0, "f", 0.05), (2.0, "m", 0.1), (2.0, "c", 0.2), (2.0, "v", None),
    (4.0, "f", 0.05), (4.0, "m", 0.1), (4.0, "c", 0.3), (4.0, "v", 0.5),
    (10.0, "f", 0.1), (10.0, "m", 0.2), (10.0, "c", 0.5), (10.0, "v", 1.0),
    (50.0, "f", 0.15), (50.0, "m", 0.3), (50.0, "c", 0.8), (50.0, "v", 1.5),
    (200.0, "f", 0.2), (200.0, "m", 0.5), (200.0, "c", 1.2),
    (200.0, "v", 2.5),
    (500.0, "f", 0.3), (500.0, "m", 0.8), (500.0, "c", 2.0),
    (500.0, "v", 4.0),
    (1500.0, "f", 0.5), (1500.0, "m", 1.2), (1500.0, "c", 3.0),
    (1500.0, "v", 6.0),
    (3000.0, "f", None), (3000.0, "m", 2.0), (3000.0, "c", 4.0),
    (3000.0, "v", 8.0),
]


@pytest.mark.parametrize("size,cls,dev", _LINEAR_PIN)
def test_linear_all_cells(size, cls, dev):
    res = query_general_tolerance(size, 1, cls)
    assert res["table"] == 1 and res["table_cn"] == "线性尺寸"
    assert res["segment"] in _LINEAR_SEG_SIZE
    assert _LINEAR_SEG_SIZE[res["segment"]] == size
    if dev is None:
        # 标准印"—"：置空点名，绝不编造
        assert res["deviation"] == "-"
        assert res["upper_mm"] is None and res["lower_mm"] is None
        assert res["tolerance_mm"] is None
        assert res["limit_upper_mm"] is None
        assert res["limit_lower_mm"] is None
        assert res["row_mm"][cls] is None
        assert any("无极限偏差数值" in n for n in res["notes"])
    else:
        assert res["deviation"] == "±%s" % ("%g" % dev)
        assert res["upper_mm"] == dev and res["lower_mm"] == -dev
        assert res["tolerance_mm"] == 2 * dev
        assert res["limit_upper_mm"] == size + dev
        assert res["limit_lower_mm"] == size - dev
        assert res["row_mm"][cls] == dev


def test_linear_segment_rows():
    # 每段整行四列一次对账（32 格的第二重钉法）
    expected_rows = {
        "0.5~3": {"f": 0.05, "m": 0.1, "c": 0.2, "v": None},
        ">3~6": {"f": 0.05, "m": 0.1, "c": 0.3, "v": 0.5},
        ">6~30": {"f": 0.1, "m": 0.2, "c": 0.5, "v": 1.0},
        ">30~120": {"f": 0.15, "m": 0.3, "c": 0.8, "v": 1.5},
        ">120~400": {"f": 0.2, "m": 0.5, "c": 1.2, "v": 2.5},
        ">400~1000": {"f": 0.3, "m": 0.8, "c": 2.0, "v": 4.0},
        ">1000~2000": {"f": 0.5, "m": 1.2, "c": 3.0, "v": 6.0},
        ">2000~4000": {"f": None, "m": 2.0, "c": 4.0, "v": 8.0},
    }
    for seg, size in _LINEAR_SEG_SIZE.items():
        res = query_general_tolerance(size, 1, "m")
        assert res["segment"] == seg, size
        assert res["row_mm"] == expected_rows[seg], seg
        assert set(res["row_display"]) == {"f", "m", "c", "v"}


def test_linear_empty_cells_pinned():
    # f 级 >2000~4000 / v 级 0.5~3 印"—"——置空点名（防"修"回编造值）
    r_f = query_general_tolerance(3000.0, 1, "f")
    assert r_f["upper_mm"] is None and r_f["deviation"] == "-"
    assert r_f["row_mm"] == {"f": None, "m": 2.0, "c": 4.0, "v": 8.0}
    assert any("f" in n and ">2000~4000" in n and "绝不编造" in n
               for n in r_f["notes"])
    r_v = query_general_tolerance(2.0, 1, "v")
    assert r_v["upper_mm"] is None and r_v["deviation"] == "-"
    assert r_v["row_mm"] == {"f": 0.05, "m": 0.1, "c": 0.2, "v": None}
    assert any("v" in n and "0.5~3" in n for n in r_v["notes"])


def test_linear_monotonic_classes_and_segments():
    # 恒等式防错网：段内 v>=c>=m>=f（有值格）；m 级跨段严格不降
    segs = list(_LINEAR_SEG_SIZE)
    prev_m = 0.0
    for seg in segs:
        size = _LINEAR_SEG_SIZE[seg]
        row = query_general_tolerance(size, 1, "m")["row_mm"]
        for a, b in (("v", "c"), ("c", "m"), ("m", "f")):
            va, vb = row[a], row[b]
            if va is not None and vb is not None:
                assert va >= vb, (seg, a, b)
            if vb is None:
                assert va is None or va >= 0  # f/v 空格只在两端
        assert row["m"] >= prev_m, seg
        prev_m = row["m"]


# ---- 表2 倒圆半径和倒角高度全量钉值（4 段 x 4 级）-------------------------

_RADIUS_SEG_SIZE = {"0.5~3": 2.0, ">3~6": 4.0, ">6~30": 10.0, ">30": 40.0}

_RADIUS_PIN = [
    (2.0, "f", 0.2), (2.0, "m", 0.2), (2.0, "c", 0.4), (2.0, "v", 0.4),
    (4.0, "f", 0.5), (4.0, "m", 0.5), (4.0, "c", 1.0), (4.0, "v", 1.0),
    (10.0, "f", 1.0), (10.0, "m", 1.0), (10.0, "c", 2.0), (10.0, "v", 2.0),
    (40.0, "f", 2.0), (40.0, "m", 2.0), (40.0, "c", 4.0), (40.0, "v", 4.0),
]


@pytest.mark.parametrize("size,cls,dev", _RADIUS_PIN)
def test_radius_all_cells(size, cls, dev):
    res = query_general_tolerance(size, 2, cls)
    assert res["table"] == 2 and res["table_cn"] == "倒圆半径和倒角高度"
    assert res["segment"] in _RADIUS_SEG_SIZE
    assert res["upper_mm"] == dev and res["lower_mm"] == -dev
    assert res["limit_upper_mm"] == size + dev
    assert res["limit_lower_mm"] == size - dev


def test_radius_merged_cell_identity():
    # f/m 与 c/v 共值合并格（官方原件 rowspan 结构）——4 段恒等式
    for size in _RADIUS_SEG_SIZE.values():
        res = query_general_tolerance(size, 2, "f")
        assert res["row_mm"]["f"] == res["row_mm"]["m"], size
        assert res["row_mm"]["c"] == res["row_mm"]["v"], size
        assert res["row_mm"]["c"] == 2 * res["row_mm"]["f"], size


def test_radius_gb_extension_beyond_iso():
    # >30 段系 GB 相对 ISO 2768-1 三分段的修改点（ISO 只到 >6）——
    # 官方原件 600dpi + 164580 + Scribd 链三证钉死防"修"回
    res = query_general_tolerance(40.0, 2, "f")
    assert res["segment"] == ">30"
    assert res["row_mm"] == {"f": 2.0, "m": 2.0, "c": 4.0, "v": 4.0}


# ---- 表3 角度尺寸全量钉值（5 段 x 4 级，(度,分) 精确）----------------------

_ANGLE_SEG_SIZE = {"~10": 5.0, ">10~50": 30.0, ">50~120": 80.0,
                   ">120~400": 200.0, ">400": 500.0}

# (size, cls, (deg, min))
_ANGLE_PIN = [
    (5.0, "f", (1, 0)), (5.0, "m", (1, 0)), (5.0, "c", (1, 30)),
    (5.0, "v", (3, 0)),
    (30.0, "f", (0, 30)), (30.0, "m", (0, 30)), (30.0, "c", (1, 0)),
    (30.0, "v", (2, 0)),
    (80.0, "f", (0, 20)), (80.0, "m", (0, 20)), (80.0, "c", (0, 30)),
    (80.0, "v", (1, 0)),
    (200.0, "f", (0, 10)), (200.0, "m", (0, 10)), (200.0, "c", (0, 15)),
    (200.0, "v", (0, 30)),
    (500.0, "f", (0, 5)), (500.0, "m", (0, 5)), (500.0, "c", (0, 10)),
    (500.0, "v", (0, 20)),
]


@pytest.mark.parametrize("size,cls,dev", _ANGLE_PIN)
def test_angle_all_cells(size, cls, dev):
    res = query_general_tolerance(size, 3, cls)
    assert res["table"] == 3 and res["table_cn"] == "角度尺寸"
    assert res["segment"] in _ANGLE_SEG_SIZE
    assert _ANGLE_SEG_SIZE[res["segment"]] == size
    assert (res["dev_deg"], res["dev_min"]) == dev
    deg, mnt = dev
    expect = deg + mnt / 60.0
    assert res["upper_deg"] == pytest.approx(expect, rel=1e-9)
    assert res["lower_deg"] == pytest.approx(-expect, rel=1e-9)
    assert res["tolerance_deg"] == pytest.approx(2 * expect, rel=1e-9)
    assert res["row_deg"][cls] == pytest.approx(expect, rel=1e-9)
    # mm 侧字段恒空（表3 不用）
    assert res["upper_mm"] is None and res["limit_upper_mm"] is None
    assert res["row_mm"] is None


def test_angle_display_strings():
    # 显示串：仅度 / 仅分 / 度+分 三形态（官方原件印刷形态）
    cases = [
        (5.0, "c", "±1°30′"), (30.0, "m", "±30′"), (30.0, "c", "±1°"),
        (80.0, "m", "±20′"), (200.0, "c", "±15′"), (500.0, "m", "±5′"),
    ]
    for size, cls, disp in cases:
        res = query_general_tolerance(size, 3, cls)
        assert res["deviation"] == disp, (size, cls, res["deviation"])
        assert res["row_display"][cls] == disp


def test_angle_merged_cell_identity():
    # 表3 f/m 共值合并格——5 段恒等式；ISO 2768-1 英文链同值（源3 全同）
    for size in _ANGLE_SEG_SIZE.values():
        res = query_general_tolerance(size, 3, "f")
        assert res["row_deg"]["f"] == res["row_deg"]["m"], size
        assert res["row_deg"]["c"] > res["row_deg"]["m"], size
        assert res["row_deg"]["v"] > res["row_deg"]["c"], size


def test_angle_decimal_minutes():
    # 20′=1/3°、10′=1/6°、5′=1/12°、15′=0.25°——小数回显与分数恒等
    r = query_general_tolerance(80.0, 3, "m")
    assert r["upper_deg"] == pytest.approx(1.0 / 3.0, rel=1e-9)
    r2 = query_general_tolerance(200.0, 3, "f")
    assert r2["upper_deg"] == pytest.approx(1.0 / 6.0, rel=1e-9)
    r3 = query_general_tolerance(500.0, 3, "m")
    assert r3["upper_deg"] == pytest.approx(1.0 / 12.0, rel=1e-9)
    r4 = query_general_tolerance(200.0, 3, "c")
    assert r4["upper_deg"] == pytest.approx(0.25, rel=1e-9)


# ---- 分段边界归属（边界归闭合它的分段）-------------------------------------

def test_linear_boundary_membership():
    cases = [
        (0.5, "0.5~3"), (3.0, "0.5~3"), (3.001, ">3~6"), (6.0, ">3~6"),
        (6.001, ">6~30"), (30.0, ">6~30"), (30.001, ">30~120"),
        (120.0, ">30~120"), (400.0, ">120~400"), (1000.0, ">400~1000"),
        (2000.0, ">1000~2000"), (4000.0, ">2000~4000"),
    ]
    for size, seg in cases:
        res = query_general_tolerance(float(size), 1, "m")
        assert res["segment"] == seg, (size, res["segment"])


def test_radius_boundary_membership():
    for size, seg in ((0.5, "0.5~3"), (3.0, "0.5~3"), (6.0, ">3~6"),
                      (30.0, ">6~30"), (31.0, ">30"), (500.0, ">30")):
        res = query_general_tolerance(float(size), 2, "m")
        assert res["segment"] == seg, (size, res["segment"])


def test_angle_boundary_membership():
    for size, seg in ((0.1, "~10"), (10.0, "~10"), (50.0, ">10~50"),
                      (120.0, ">50~120"), (400.0, ">120~400"),
                      (401.0, ">400")):
        res = query_general_tolerance(float(size), 3, "m")
        assert res["segment"] == seg, (size, res["segment"])


# ---- 覆盖外包络与负例 ------------------------------------------------------

def test_not_in_table_envelope():
    for table, size in ((1, 0.4), (1, 4500.0), (1, 6000.0), (2, 0.3)):
        with pytest.raises(FitQueryError) as ei:
            query_general_tolerance(size, table, "m")
        assert ei.value.code == "NX_GENERAL_TOL_NOT_IN_TABLE"
        assert "GB/T 1804-2000" in ei.value.message
        assert "0.5" in ei.value.message   # 包络点名


def test_bad_params_negative():
    # size<=0（含 NaN——NaN 比较恒 False 落 BAD_PARAMS）
    for size in (0.0, -5.0, float("nan")):
        for table in (1, 2, 3):
            with pytest.raises(FitQueryError) as ei:
                query_general_tolerance(size, table, "m")
            assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    # 等级非法（点名四字母）
    for cls in ("x", "H7", "IT8", ""):
        with pytest.raises(FitQueryError) as ei:
            query_general_tolerance(25.0, 1, cls)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "f（精密）" in ei.value.message
        assert "v（最粗）" in ei.value.message
    # 表号非法（点名三表）
    for table in (0, 4, "2"):
        with pytest.raises(FitQueryError) as ei:
            query_general_tolerance(25.0, table, "m")
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "线性尺寸" in ei.value.message


def test_table_names_and_class_echo():
    for table, cn in ((1, "线性尺寸"), (2, "倒圆半径和倒角高度"),
                      (3, "角度尺寸")):
        res = query_general_tolerance(25.0, table, "c")
        assert res["table"] == table and res["table_cn"] == cn
        assert res["tol_class"] == "c"
        assert res["class_cn"] == "粗糙 c"


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_general_tolerance(25.0, 1, "m")
    joined = "\n".join(res["notes"])
    assert "GB/T 1804-m" in joined          # 图样标注（第6章）
    assert "GB/T 1184-1996" in joined       # 形位公差指路
    assert "ISO 2768-1:1989" in joined      # 采标
    assert "GB/T 11335-1989" in joined      # 代替标准
    assert "通常可不检验" in joined          # A2
    assert "不应拒收" in joined              # A5/第7章
    assert "参考尺寸" in joined              # 第1章不适用面


def test_message_content():
    res = query_general_tolerance(25.0, 1, "m")
    assert "GB/T 1804-2000" in res["message"]
    assert ">6~30" in res["message"]
    assert "±0.2" in res["message"] and "25.2" in res["message"]
    assert "24.8" in res["message"]
    r2 = query_general_tolerance(30.0, 3, "m")
    assert "短边长度" in r2["message"] and "±30′" in r2["message"]
    r3 = query_general_tolerance(2.0, 2, "f")
    assert "GB/T 6403.4" in "\n".join(r3["notes"])   # 表2 注


def test_coverage_text():
    for table in (1, 2, 3):
        res = query_general_tolerance(25.0, table, "m")
        assert "GB/T 1804-2000" in res["coverage"], table


def test_tables_constant_shapes():
    # 常量结构自检：行宽与分段数一致、角度行是 (度,分) 整数对
    assert len(_LINEAR_ROWS) == 4
    assert all(len(v) == 8 for v in _LINEAR_ROWS.values())
    assert len(_RADIUS_ROWS) == 4
    assert all(len(v) == 4 for v in _RADIUS_ROWS.values())
    assert len(_ANGLE_ROWS) == 4
    for devs in _ANGLE_ROWS.values():
        assert all(
            isinstance(d, int) and isinstance(m, int) and m >= 0
            and m < 60 and d >= 0 for d, m in devs)
