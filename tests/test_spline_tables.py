"""Tests for the embedded GB/T 1144-2001 rectangular-spline basic size
series (spline_tables, nx_query_spline's data layer, shift 57).

Pins are the triple-arbitrated table values: laparvalve (flat
transcription) + 机械工程师设计手册 inkcad new05252 (rowspan) + 嘉立创
FA 手册 jlcfa (rowspan); archives in work/tmp_spline/. Arbitrated
defects (pinned here so they don't get "fixed" back):
- d=92 B: laparvalve prints 11 (both series) - inkcad+jlcfa pin **14**
  (the B series steps 12(72/82)->14(92)->16(102));
- d=72 medium d1min: laparvalve prints 67.7 - inkcad+jlcfa pin **67.4**;
- d=56 light B: laparvalve prints "l0" (letter l OCR artifact) -
  inkcad+jlcfa pin **10**.
Merged-cell (c/r) spans are expanded per the two rowspan sources.
v1 deliberately embeds ONLY the size series - tolerance-zone selection
and position/symmetry tables stay in the standard (single-source
transcriptions disagree in the precision rows). Coverage outside the
nominal d series raises NX_SPLINE_NOT_IN_TABLE - guessing is worse
than refusing.
"""

import pytest

from nx_mcp.spline_tables import (
    _LIGHT_ROWS,
    _MEDIUM_ROWS,
    query_spline,
)
from nx_mcp.fit_tables import FitQueryError


# ---- 尺寸系列全量钉值（轻系列 15 行）-------------------------------------

_LIGHT_PIN = [
    # (d, N, D, B, c, r, d1, a)
    (23, 6, 26, 6, 0.2, 0.1, 22.0, 3.5),
    (26, 6, 30, 6, 0.3, 0.2, 24.5, 3.8),
    (28, 6, 32, 7, 0.3, 0.2, 26.6, 4.0),
    (32, 8, 36, 6, 0.3, 0.2, 30.3, 2.7),
    (36, 8, 40, 7, 0.3, 0.2, 34.4, 3.5),
    (42, 8, 46, 8, 0.3, 0.2, 40.5, 5.0),
    (46, 8, 50, 9, 0.3, 0.2, 44.6, 5.7),
    (52, 8, 58, 10, 0.4, 0.3, 49.6, 4.8),
    (56, 8, 62, 10, 0.4, 0.3, 53.5, 6.5),
    (62, 8, 68, 12, 0.4, 0.3, 59.7, 7.3),
    (72, 10, 78, 12, 0.4, 0.3, 69.6, 5.4),
    (82, 10, 88, 12, 0.4, 0.3, 79.3, 8.5),
    (92, 10, 98, 14, 0.4, 0.3, 89.6, 9.9),   # ⚠ 勘误行：官方系双证 B=14
    (102, 10, 108, 16, 0.4, 0.3, 99.6, 11.3),
    (112, 10, 120, 18, 0.5, 0.4, 108.8, 10.5),
]


@pytest.mark.parametrize("d,n,D,B,c,r,d1,a", _LIGHT_PIN)
def test_light_all_rows(d, n, D, B, c, r, d1, a):
    res = query_spline(float(d))
    row = res["light"]
    assert row is not None
    assert (row["n_keys"], row["d_mm"], row["D_mm"], row["B_mm"],
            row["c_mm"], row["r_mm"], row["d1_min_mm"],
            row["a_min_mm"]) == (n, float(d), float(D), float(B),
                                 float(c), float(r), d1, a)
    assert row["spec"] == "%dx%sx%sx%s" % (n, ("%g" % d), ("%g" % D),
                                           ("%g" % B))


# ---- 尺寸系列全量钉值（中系列 20 行）-------------------------------------

_MEDIUM_PIN = [
    (11, 6, 14, 3, 0.2, 0.1, None, None),
    (13, 6, 16, 3.5, 0.2, 0.1, None, None),
    (16, 6, 20, 4, 0.3, 0.2, 14.4, 1.0),
    (18, 6, 22, 5, 0.3, 0.2, 16.6, 1.0),
    (21, 6, 25, 5, 0.3, 0.2, 19.5, 2.0),
    (23, 6, 28, 6, 0.3, 0.2, 21.2, 1.2),
    (26, 6, 32, 6, 0.4, 0.3, 23.6, 1.2),
    (28, 6, 34, 7, 0.4, 0.3, 25.8, 1.4),
    (32, 8, 38, 6, 0.4, 0.3, 29.4, 1.0),
    (36, 8, 42, 7, 0.4, 0.3, 33.4, 1.0),
    (42, 8, 48, 8, 0.4, 0.3, 39.4, 2.5),
    (46, 8, 54, 9, 0.5, 0.4, 42.6, 1.4),
    (52, 8, 60, 10, 0.5, 0.4, 48.6, 2.5),
    (56, 8, 65, 10, 0.5, 0.4, 52.0, 2.5),
    (62, 8, 72, 12, 0.6, 0.5, 57.7, 2.4),
    (72, 10, 82, 12, 0.6, 0.5, 67.4, 1.0),   # ⚠ 勘误行：双证 d1=67.4
    (82, 10, 92, 12, 0.6, 0.5, 77.0, 2.9),
    (92, 10, 102, 14, 0.6, 0.5, 87.3, 4.5),
    (102, 10, 112, 16, 0.6, 0.5, 97.7, 6.2),
    (112, 10, 125, 18, 0.6, 0.5, 106.2, 4.1),
]


@pytest.mark.parametrize("d,n,D,B,c,r,d1,a", _MEDIUM_PIN)
def test_medium_all_rows(d, n, D, B, c, r, d1, a):
    res = query_spline(float(d))
    row = res["medium"]
    assert (row["n_keys"], row["d_mm"], row["D_mm"], row["B_mm"],
            row["c_mm"], row["r_mm"], row["d1_min_mm"],
            row["a_min_mm"]) == (n, float(d), float(D), float(B),
                                 float(c), float(r), d1, a)


# ---- 结构与勘误行防"修"回 -------------------------------------------------

def test_series_sizes_and_key_counts():
    # 轻 15 行（d 23~112）/ 中 20 行（d 11~112）；键数按小径分档
    # d<=21->无轻系列 / 23~28->6 / 32~62->8 / 72~112->10（中系列同界）
    assert len(_LIGHT_ROWS) == 15
    assert len(_MEDIUM_ROWS) == 20
    for d, n, *_ in _LIGHT_ROWS:
        assert n == (6 if d <= 28 else 8 if d <= 62 else 10), d
    for d, n, *_ in _MEDIUM_ROWS:
        assert n == (6 if d <= 28 else 8 if d <= 62 else 10), d
    assert [r[0] for r in _LIGHT_ROWS] == sorted(r[0] for r in _LIGHT_ROWS)
    assert [r[0] for r in _MEDIUM_ROWS] == sorted(r[0] for r in _MEDIUM_ROWS)


def test_erratum_d92_b14_pinned():
    # laparvalve 印 11（两系列同错），inkcad+jlcfa 双证 14；B 系列递进
    # 12(72/82)->14(92)->16(102) 佐证——钉死防"修"回 11
    res = query_spline(92.0)
    assert res["light"]["B_mm"] == 14
    assert res["medium"]["B_mm"] == 14


def test_erratum_d72_d1_pinned():
    # laparvalve 印 67.7，inkcad+jlcfa 双证 67.4——钉死防"修"回
    res = query_spline(72.0)
    assert res["medium"]["d1_min_mm"] == 67.4


def test_erratum_d56_b10_pinned():
    # laparvalve 印 "×l0"（字母 l OCR 错），双证 10
    res = query_spline(56.0)
    assert res["light"]["B_mm"] == 10
    assert res["light"]["spec"] == "8x56x62x10"


def test_light_none_below_d23():
    # 轻系列自 d=23 起：d=11/13/16/18/21 light=None + note 点名（不硬造）
    for d in (11, 13, 16, 18, 21):
        res = query_spline(float(d))
        assert res["light"] is None, d
        assert res["medium"] is not None
        assert any("轻系列自 d=23 起" in n for n in res["notes"]), d


def test_d1_none_only_medium_1113():
    # d1/α 空格（表注：仅展成法参考）——中系列仅 d=11/13 无值，轻系列
    # 全行有值
    for d, n, *_ in _MEDIUM_ROWS:
        row = query_spline(float(d))["medium"]
        if d in (11, 13):
            assert row["d1_min_mm"] is None and row["a_min_mm"] is None
        else:
            assert row["d1_min_mm"] is not None
    for row in _LIGHT_ROWS:
        assert row[6] is not None and row[7] is not None


# ---- 恒等式防错网 ---------------------------------------------------------

def test_D_greater_than_d_and_B_consistency():
    # 大径 D > 小径 d 恒成立；同一小径下轻系列 D < 中系列 D（中系列
    # 键更高/更大径——40 行全量）
    for d, n, D, B, *_ in _LIGHT_ROWS:
        assert D > d and B > 0
    for d, n, D, B, *_ in _MEDIUM_ROWS:
        assert D > d and B > 0
    light_by_d = {r[0]: r[2] for r in _LIGHT_ROWS}
    for d, _n, D, *_ in _MEDIUM_ROWS:
        if d in light_by_d:
            assert light_by_d[d] < D, d


# ---- 窗口纪律与负例 ------------------------------------------------------

def test_1e6_window_not_fuzzy():
    assert query_spline(23.0000001)["query_d"] == pytest.approx(23.0)
    with pytest.raises(FitQueryError) as ei:
        query_spline(23.001)
    assert ei.value.code == "NX_SPLINE_NOT_IN_TABLE"


def test_not_in_table_names_series():
    with pytest.raises(FitQueryError) as ei:
        query_spline(22.0)
    assert ei.value.code == "NX_SPLINE_NOT_IN_TABLE"
    assert "11" in ei.value.message and "112" in ei.value.message

    with pytest.raises(FitQueryError) as ei2:
        query_spline(120.0)
    assert ei2.value.code == "NX_SPLINE_NOT_IN_TABLE"


def test_bad_params_negative():
    with pytest.raises(FitQueryError) as e1:
        query_spline(0.0)
    assert e1.value.code == "NX_BAD_TOOL_PARAMS"
    with pytest.raises(FitQueryError) as e2:
        query_spline(-5.0)
    assert e2.value.code == "NX_BAD_TOOL_PARAMS"


def test_notes_and_message_content():
    res = query_spline(23.0)
    assert "小径定心" in "".join(res["notes"])
    assert "展成法" in "".join(res["notes"])
    assert "GB/T 1144-2001 原文表" in "".join(res["notes"])   # 公差带指路
    assert "GB/T 10081-2005" in "".join(res["notes"])
    assert "GB/T 1144-2001" in res["message"]
    assert "轻系列 6x23x26x6" in res["message"]
    assert "中系列 6x23x28x6" in res["message"]
    # 消息不得携带公差带代号（v1 不硬造标记）
    assert "H7" not in res["message"] and "f7" not in res["message"]
    assert "GB/T 1144-2001" in res["coverage"]


def test_coverage_text():
    res = query_spline(32.0)
    assert res["coverage"]
