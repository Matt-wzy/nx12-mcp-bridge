"""Tests for the embedded GB/T 152.5-2014 wood-screw countersink tables
(wood_screw_countersink_tables, nx_query_wood_screw_countersink's data
layer, shift 62).

Pins are generated from the official 国标电子书库 scan's text layer
(work/tmp_gbt1525/, OUTSIDE the repo): parse_official_table.py rebuilds
all 13 表1 rows mechanically and generate_table.py cross-checks them
against an independent transcription plus structural identities:

* dh max - dh min == IT13 band at dh min (fit_tables 同源);
* Dc max - Dc min == IT13 band at Dc min (the last row's 0.33 too);
* dh min == GB/T 5277 medium assembly at the 12 overlapping nominals
  (5.5 is wood-screw-specific: no M5.5 in 5277, official value kept);
* 90° cone magnitude: (Dc max - dh min)/2 ~= t within 0.3 and
  (Dc min - dh min)/2 ~= t within 0.4 (t is an APPROXIMATE value;
  nominal 8/10 differ from the min-based cone by 0.35, official print).

Out-of-table nominals raise NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE
naming the 13-size series with an explicit "never borrow 1988 / never
interpolate" statement; nominal<=0 raises NX_BAD_TOOL_PARAMS. Matching
is exact (1e-6 window), never fuzzy.
"""

import pytest

from nx_mcp.fit_tables import FitQueryError
from nx_mcp.wood_screw_countersink_tables import (
    _COMMON_NOTES,
    _NOMINALS,
    _WOOD_SCREW_COUNTERSINK_ROWS,
    query_wood_screw_countersink,
)

# (nominal, d1_min, d1_max, Dc_min, Dc_max, t≈) - all 13 official 表1 rows.
_WSC_PIN = [
    (1.6, 1.8, 1.94, 3.7, 3.88, 1.0),
    (2.0, 2.4, 2.54, 4.5, 4.68, 1.2),
    (2.5, 2.9, 3.04, 5.4, 5.58, 1.4),
    (3.0, 3.4, 3.58, 6.6, 6.82, 1.7),
    (3.5, 3.9, 4.08, 7.7, 7.92, 2.0),
    (4.0, 4.5, 4.68, 8.6, 8.82, 2.2),
    (4.5, 5.0, 5.18, 10.1, 10.37, 2.7),
    (5.0, 5.5, 5.68, 11.2, 11.47, 3.0),
    (5.5, 6.0, 6.18, 12.1, 12.37, 3.2),
    (6.0, 6.6, 6.82, 13.2, 13.47, 3.5),
    (7.0, 7.6, 7.82, 15.3, 15.57, 4.0),
    (8.0, 9.0, 9.22, 17.3, 17.57, 4.5),
    (10.0, 11.0, 11.27, 21.9, 22.23, 5.8),
]


def it13(size: float) -> float:
    """IT13 band in mm, GB/T 1800.1 main segments (fit_tables 同源)."""
    from nx_mcp.fit_tables import _IT_UM

    for upper, row in zip((3, 6, 10, 18, 30, 50), _IT_UM):
        if size <= upper:
            return row[12] / 1000.0
    raise AssertionError(f"size {size} outside the pinned IT segments")


# ---- 表1 全量钉值（13 行 x 6 字段）----------------------------------------

@pytest.mark.parametrize("nom,d1_min,d1_max,dc_min,dc_max,t", _WSC_PIN)
def test_all_rows(nom, d1_min, d1_max, dc_min, dc_max, t):
    res = query_wood_screw_countersink(nom)
    assert res["status"] == "success"
    assert res["nominal"] == nom
    assert res["d1_min_mm"] == d1_min
    assert res["d1_max_mm"] == d1_max
    assert res["dc_min_mm"] == dc_min
    assert res["dc_max_mm"] == dc_max
    assert res["t_approx_mm"] == t
    assert "GB/T 152.5-2014" in res["message"]
    assert "沉孔 GB/T 152.5-%g" % nom in res["message"]


def test_official_anchor_rows():
    # 官方原件表1 逐格目检锚点（含末行与易错的 8 行 Dc max）
    assert query_wood_screw_countersink(1.6)["d1_max_mm"] == 1.94
    assert query_wood_screw_countersink(5.5)["d1_min_mm"] == 6.0
    assert query_wood_screw_countersink(8.0)["dc_max_mm"] == 17.57
    row10 = query_wood_screw_countersink(10.0)
    assert (row10["d1_min_mm"], row10["d1_max_mm"]) == (11.0, 11.27)
    assert (row10["dc_min_mm"], row10["dc_max_mm"], row10["t_approx_mm"]) \
        == (21.9, 22.23, 5.8)


# ---- 恒等式防错网 ----------------------------------------------------------

def test_dh_max_equals_min_plus_it13():
    for nom, d1_min, d1_max, *_ in _WSC_PIN:
        assert d1_max == pytest.approx(d1_min + it13(d1_min), abs=1e-9), nom


def test_dc_max_equals_min_plus_it13():
    # 2014 Dc 是公差区间：max-min 同样命中 IT13（按 Dc min 分段）。
    # 末行 21.9 落 18~30 段 -> 0.33。
    for nom, _, _, dc_min, dc_max, _ in _WSC_PIN:
        assert dc_max - dc_min == pytest.approx(
            it13(dc_min), abs=1e-9), nom
    assert 22.23 - 21.9 == pytest.approx(0.33, abs=1e-9)


def test_dh_min_matches_gbt5277_medium():
    from nx_mcp.clearance_hole_tables import _CLEARANCE_ROWS

    checked = 0
    for nom, d1_min, *_ in _WSC_PIN:
        if nom in _CLEARANCE_ROWS:
            assert d1_min == _CLEARANCE_ROWS[nom][1], nom
            checked += 1
        else:
            assert nom == 5.5  # 木螺钉专用规格，5277 无 M5.5
    assert checked == 12


def test_cone_magnitude_soft_check():
    for nom, d1_min, _, dc_min, dc_max, t in _WSC_PIN:
        assert abs((dc_max - d1_min) / 2.0 - t) <= 0.3 + 1e-9, nom
        assert abs((dc_min - d1_min) / 2.0 - t) <= 0.4 + 1e-9, nom
    # 官方 t≈ 近似性的两处边界：0.35（8/10 行的 min 带）照录不修。
    assert abs((17.3 - 9.0) / 2.0 - 4.5) == pytest.approx(0.35)
    assert abs((21.9 - 11.0) / 2.0 - 5.8) == pytest.approx(0.35)


# ---- 查询形态与错误边界 ------------------------------------------------------

def test_query_shape_and_notes():
    res = query_wood_screw_countersink(5)
    assert set(res) == {
        "status", "nominal", "d1_min_mm", "d1_max_mm", "dc_min_mm",
        "dc_max_mm", "t_approx_mm", "notes", "coverage", "message",
    }
    assert isinstance(res["notes"], list)
    joined = "\n".join(res["notes"])
    assert "90°±1°" in joined and "φIT12|A" in joined
    assert "沉孔 GB/T 152.5-<公称规格>" in joined
    assert "H13" in joined and "5277" in joined
    assert "13" in res["coverage"] and "152.5-2014" in res["coverage"]
    assert "5.5~5.68" in res["message"] and "11.2~11.47" in res["message"]
    assert "t≈3" in res["message"]


def test_exact_nominal_window():
    # 1e-6 窗口命中并返回标准公称值；超过窗口即出表，绝不 fuzzy。
    assert query_wood_screw_countersink(5.0 + 1e-7)["nominal"] == 5.0
    assert query_wood_screw_countersink(5.0 - 1e-7)["nominal"] == 5.0
    for bad in (5.00001, 4.99999, 5.0001):
        with pytest.raises(FitQueryError) as exc:
            query_wood_screw_countersink(bad)
        assert exc.value.code == "NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE"


@pytest.mark.parametrize("bad", [0.0, -1.0, -0.001])
def test_non_positive_nominal(bad):
    with pytest.raises(FitQueryError) as exc:
        query_wood_screw_countersink(bad)
    assert exc.value.code == "NX_BAD_TOOL_PARAMS"
    assert "nominal=" in exc.value.message


@pytest.mark.parametrize("bad", [1.8, 12.0, 9.0, 4.2, 0.1, 100.0])
def test_out_of_table_nominals(bad):
    with pytest.raises(FitQueryError) as exc:
        query_wood_screw_countersink(bad)
    assert exc.value.code == "NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE"
    text = exc.value.message
    for size in ("1.6", "2", "2.5", "3", "3.5", "4", "4.5", "5",
                 "5.5", "6", "7", "8", "10"):
        assert size in text
    assert "1988" in text and "interpolate" in text


# ---- 内容/结构自检 ----------------------------------------------------------

def test_table_structure():
    assert tuple(_WOOD_SCREW_COUNTERSINK_ROWS) == _NOMINALS
    assert len(_NOMINALS) == 13
    assert _NOMINALS == tuple(nom for nom, *_ in _WSC_PIN)
    for row in _WOOD_SCREW_COUNTERSINK_ROWS.values():
        assert len(row) == 5
        assert all(isinstance(value, float) for value in row)
        assert row[1] > row[0] and row[3] > row[2] and row[4] > 0


def test_common_notes_are_self_contained():
    assert len(_COMMON_NOTES) >= 8
    assert all(isinstance(note, str) and note for note in _COMMON_NOTES)
    assert "152.2" in "\n".join(_COMMON_NOTES)
    assert "5.5" in "\n".join(_COMMON_NOTES)
