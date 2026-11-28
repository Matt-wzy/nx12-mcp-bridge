"""Tests for the embedded GB/T 152.1-1988 rivet clearance-hole tables
(rivet_hole_tables, nx_query_rivet_hole's data layer, shift 63).

Pins are arbitrated: THREE independent transcriptions agreeing
cell-for-cell on all 30 cells (jlcfa handbook transposed-wide table
rebuilt through its rowspan/colspan grid + 164580 detail_255 +
mechtool rivet page - programmatic cross-check in
work/tmp_gbt1521/verify_gbt1521.py, zero hand transcription).
openstd confirms the 1988 edition is current (replacing GB
152-1976); there is no newer 152.1 - the 2014 revisions touched
152.2 only.

Structural identities locking the pins: the fine column's d0-d
increment is piecewise-constant and non-decreasing (+0.1 up to d4,
+0.2 at d5~d8, +0.3/+0.4/+0.5 from d10 up); the coarse column's
increment likewise (+1.0 at d10~d18, +1.5 at d20~d27, +2.0 at
d30~d36); every overlapping size (d=10~16) has coarse > fine.

The standard has exactly TWO columns - fine and coarse. There is NO
medium column (unlike GB/T 5277); fit='medium' is an explicit
NX_BAD_TOOL_PARAMS so a 5277 habit cannot silently pick a wrong
fit. The coverage split (fine d=0.6~16, coarse d=10~36) means the
chosen column can print empty for a series size - that raises
NOT_IN_TABLE naming the split, never a fabricated value.

nominal is exact (1e-6 window, never fuzzy).
"""

import pytest

from nx_mcp.rivet_hole_tables import (
    _ALL_NOMINALS,
    _RIVET_COARSE_ROWS,
    _RIVET_FINE_ROWS,
    query_rivet_hole,
)
from nx_mcp.fit_tables import FitQueryError


# ---- 全量钉值（精装配 19 行 + 粗装配 11 行，三源逐格全同）--------------------

_FINE_PIN = [
    (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (1, 1.1), (1.2, 1.3),
    (1.4, 1.5), (1.6, 1.7), (2, 2.1), (2.5, 2.6), (3, 3.1),
    (3.5, 3.6), (4, 4.1), (5, 5.2), (6, 6.2), (8, 8.2),
    (10, 10.3), (12, 12.4), (14, 14.5), (16, 16.5),
]

_COARSE_PIN = [
    (10, 11), (12, 13), (14, 15), (16, 17), (18, 19), (20, 21.5),
    (22, 23.5), (24, 25.5), (27, 28.5), (30, 32), (36, 38),
]


@pytest.mark.parametrize("nom,d0", _FINE_PIN)
def test_fine_rows(nom, d0):
    res = query_rivet_hole(nom, "fine")
    assert res["nominal"] == nom
    assert res["fit"] == "fine" and res["fit_cn"] == "精装配"
    assert res["d0_mm"] == d0
    assert res["d0_mm"] > nom          # 表头说明：d0 必须大于 d


@pytest.mark.parametrize("nom,d0", _COARSE_PIN)
def test_coarse_rows(nom, d0):
    res = query_rivet_hole(nom, "coarse")
    assert res["nominal"] == nom
    assert res["fit"] == "coarse"
    assert res["d0_mm"] == d0
    assert res["d0_mm"] > nom


def test_fine_default_fit():
    # 缺省精装配（工艺最常用档）
    assert query_rivet_hole(6.0)["fit"] == "fine"
    assert query_rivet_hole(6.0)["d0_mm"] == 6.2
    assert query_rivet_hole("6.0", " FINE ")["d0_mm"] == 6.2  # 大小写/空格


# ---- 结构恒等式（防错网）-----------------------------------------------------

def test_fine_increment_piecewise_non_decreasing():
    # 精装配增量：d≤4 段 +0.1、5~8 段 +0.2、10~16 段 +0.3/+0.4/+0.5
    # ——段内一致、段间单调不减
    sizes = sorted(_RIVET_FINE_ROWS)
    incs = [round(_RIVET_FINE_ROWS[s] - s, 6) for s in sizes]
    assert incs == [0.1] * 12 + [0.2] * 3 + [0.3, 0.4, 0.5, 0.5]
    assert all(a <= b for a, b in zip(incs, incs[1:]))


def test_coarse_increment_piecewise_non_decreasing():
    # 粗装配增量：10~18 段 +1.0、20~27 段 +1.5、30~36 段 +2.0
    sizes = sorted(_RIVET_COARSE_ROWS)
    incs = [round(_RIVET_COARSE_ROWS[s] - s, 6) for s in sizes]
    assert incs == [1.0] * 5 + [1.5] * 4 + [2.0] * 2
    assert all(a <= b for a, b in zip(incs, incs[1:]))


def test_overlap_coarse_gt_fine():
    # 重叠区 d=10~16：粗装配 4/4 严格大于精装配
    for nom in (10, 12, 14, 16):
        assert _RIVET_COARSE_ROWS[nom] > _RIVET_FINE_ROWS[nom], nom


def test_series_sizes_and_counts():
    # 系列 26 个规格 = 精装配 19 ∪ 粗装配 11，重叠 4 个（10/12/14/16）
    assert len(_ALL_NOMINALS) == 26
    assert len(_RIVET_FINE_ROWS) == 19 and len(_RIVET_COARSE_ROWS) == 11
    assert len(set(_RIVET_FINE_ROWS) & set(_RIVET_COARSE_ROWS)) == 4
    # 精装配列到 16 为止、粗装配列从 10 起
    assert max(_RIVET_FINE_ROWS) == 16
    assert min(_RIVET_COARSE_ROWS) == 10
    # 6/8 粗装配列无值（三源一致印空）——注2 d<8 只精装配的延伸格
    assert 6 not in _RIVET_COARSE_ROWS and 8 not in _RIVET_COARSE_ROWS


def test_cross_check_against_5277_fine():
    # 铆钉精装配孔 vs 螺栓细装配孔（5277 fine H12 列）：小规格
    # d=1~1.6 两表同值，d≥2 起 152.1 一律更紧（<）——钉孔不是螺栓孔，
    # 绝不允许两表漂移串用
    from nx_mcp.clearance_hole_tables import _CLEARANCE_ROWS
    shared = sorted(set(_RIVET_FINE_ROWS) & set(_CLEARANCE_ROWS))
    assert shared, "sizes should overlap for the contrast test"
    same = [s for s in shared
            if _RIVET_FINE_ROWS[s] == _CLEARANCE_ROWS[s][0]]
    tighter = [s for s in shared
               if _RIVET_FINE_ROWS[s] < _CLEARANCE_ROWS[s][0]]
    looser = [s for s in shared
              if _RIVET_FINE_ROWS[s] > _CLEARANCE_ROWS[s][0]]
    assert same == [1, 1.2, 1.4, 1.6]     # 仅小规格同值
    assert not looser                      # 钉孔绝不比螺栓孔松
    assert min(tighter) == 2 and max(tighter) == 16


# ---- 档位无值 / 出表 / 负例 ---------------------------------------------------

def test_fit_column_empty_not_fabricated():
    # 系列内规格但所选档印空：精装配 d≥18、粗装配 d<10
    for nom, fit in ((18, "fine"), (36, "fine"), (6, "coarse"),
                     (8, "coarse")):
        with pytest.raises(FitQueryError) as ei:
            query_rivet_hole(nom, fit)
        assert ei.value.code == "NX_RIVET_HOLE_NOT_IN_TABLE"
        # 消息点名覆盖段与另一档
        assert "covers" in ei.value.message
        assert "not a 0" in ei.value.message


def test_medium_fit_explicitly_rejected():
    # 152.1 无中等装配列——medium 显式拒绝并点名两档（防 5277 串档）
    with pytest.raises(FitQueryError) as ei:
        query_rivet_hole(6.0, "medium")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "NO" in ei.value.message and "medium" in ei.value.message
    assert "fine" in ei.value.message and "coarse" in ei.value.message


def test_not_in_table_envelope():
    # 出两档系列：1.8/9/40 全拒，点名绝不借 5277/绝不插值
    for nom in (1.8, 9.0, 40.0, 0.5):
        with pytest.raises(FitQueryError) as ei:
            query_rivet_hole(nom)
        assert ei.value.code == "NX_RIVET_HOLE_NOT_IN_TABLE"
        assert "GB/T 5277" in ei.value.message
        assert "interpolate" in ei.value.message
    # 9 是高频误传规格（8 与 12 之间）——消息点名全系列
    with pytest.raises(FitQueryError) as ei:
        query_rivet_hole(9.0)
    assert "0.6/0.7/0.8" in ei.value.message


def test_bad_params_negative():
    # fit 非法（非 medium 也点名两档）+ nominal<=0
    for fit in ("x", "h13", "精装配", "", None):
        with pytest.raises(FitQueryError) as ei:
            query_rivet_hole(6.0, fit)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "fine" in ei.value.message
    for nom in (0.0, -6.0):
        with pytest.raises(FitQueryError) as ei:
            query_rivet_hole(nom)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window():
    res = query_rivet_hole(6.0 + 5e-7)
    assert res["nominal"] == 6.0
    with pytest.raises(FitQueryError):
        query_rivet_hole(6.1)


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_rivet_hole(6.0)
    joined = "\n".join(res["notes"])
    assert "大于铆钉公称直径" in joined          # 表头说明
    assert "先冲" in joined and "3~5mm" in joined  # 注1
    assert "小于 8mm" in joined                   # 注2
    assert "无公差带标注" in joined               # 不硬造公差带
    assert "代替 GB 152-1976" in joined          # openstd 现行背书
    assert "nx_query_clearance_hole" in joined   # 系列指路


def test_message_content():
    res = query_rivet_hole(6.0)
    assert "GB/T 152.1-1988" in res["message"]
    assert "d0=6.2" in res["message"]
    # 6 的粗装配无值——消息点名另一档覆盖
    assert "粗装配列本规格无值" in res["message"]
    # 12 两档都有——消息带另一档值
    res2 = query_rivet_hole(12.0, "coarse")
    assert "精装配列 d0=12.4" in res2["message"]


def test_coverage_content():
    res = query_rivet_hole(6.0)
    assert "GB/T 152.1-1988" in res["coverage"]
    assert "26" in res["coverage"] and "19" in res["coverage"]
    assert "11" in res["coverage"]
    assert "无中等装配" in res["coverage"]
