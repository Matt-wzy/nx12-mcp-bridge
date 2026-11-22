"""Tests for the embedded GB/T 152.4-1988 spot-face tables
(spotface_tables, nx_query_spotface's data layer, shift 60).

Pins are arbitrated: two independent handbook transcriptions agreeing
cell-for-cell (jlcfa 5-1-42 titled GB/T152.4-1988 + mechtool.cn
through-hole/counterbore page excerpted from GB/T 152.4-1988) plus
structural identities: d1 == GB/T 5277 medium-assembly series
(28/28, double-sourced), d3 == the shift-59b official-arbitrated
GB/T 152.3 values at shared sizes (M12=16/M14=18/M16=20/M20=24),
d2 strictly above d1 everywhere. openstd's official page confirms
GB/T 152.4-1988 is CURRENT (the AI-summary "152.4-2020" was proven
wrong; the AI-summary t-column values were hallucinated - the real
standard has no numeric t column, matching both transcriptions'
column structure). Archives in work/tmp_gbt152b/.

nominal is exact (1e-6 window); d3 is "—" below M12 (null + note).
"""

import pytest

from nx_mcp.spotface_tables import _SPOTFACE_ROWS, query_spotface
from nx_mcp.fit_tables import FitQueryError


# ---- 全量钉值（28 规格 x 3 列）----------------------------------------------

_SF_PIN = [
    (1.6, 5, None, 1.8), (2.0, 6, None, 2.4), (2.5, 8, None, 2.9),
    (3.0, 9, None, 3.4), (4.0, 10, None, 4.5), (5.0, 11, None, 5.5),
    (6.0, 13, None, 6.6), (8.0, 18, None, 9.0), (10.0, 22, None, 11.0),
    (12.0, 26, 16, 13.5), (14.0, 30, 18, 15.5), (16.0, 33, 20, 17.5),
    (18.0, 36, 22, 20.0), (20.0, 40, 24, 22.0), (22.0, 43, 26, 24.0),
    (24.0, 48, 28, 26.0), (27.0, 53, 33, 30.0), (30.0, 61, 36, 33.0),
    (33.0, 66, 39, 36.0), (36.0, 71, 42, 39.0), (39.0, 76, 45, 42.0),
    (42.0, 82, 48, 45.0), (45.0, 89, 51, 48.0), (48.0, 98, 56, 52.0),
    (52.0, 107, 60, 56.0), (56.0, 112, 68, 62.0),
    (60.0, 118, 72, 66.0), (64.0, 125, 76, 70.0),
]


@pytest.mark.parametrize("nom,d2,d3,d1", _SF_PIN)
def test_all_rows(nom, d2, d3, d1):
    res = query_spotface(nom)
    assert res["status"] == "success"
    assert res["nominal"] == nom
    assert res["d2_mm"] == d2
    assert res["d3_mm"] == d3
    assert res["d1_mm"] == d1
    if d3 is None:
        assert any("绝不编造" in n for n in res["notes"])
        assert "d3 该规格印" in res["message"]
    else:
        assert "d3=%s" % ("%g" % d3) in res["message"]


def test_d3_boundary_m10_m12_pinned():
    # d3 "—"边界钉死：M10 无值、M12 起有值（防"修"回编造）
    assert query_spotface(10.0)["d3_mm"] is None
    assert query_spotface(12.0)["d3_mm"] == 16.0


# ---- 恒等式防错网 -----------------------------------------------------------

def test_d1_matches_gbt5277_medium():
    # d1 列 28 格 == GB/T 5277 中等装配系列逐位全同（164580 detail_16
    # + mechtool 双源转录互证）
    medium = {1.6: 1.8, 2.0: 2.4, 2.5: 2.9, 3.0: 3.4, 4.0: 4.5,
              5.0: 5.5, 6.0: 6.6, 8.0: 9.0, 10.0: 11.0, 12.0: 13.5,
              14.0: 15.5, 16.0: 17.5, 18.0: 20.0, 20.0: 22.0,
              22.0: 24.0, 24.0: 26.0, 27.0: 30.0, 30.0: 33.0,
              33.0: 36.0, 36.0: 39.0, 39.0: 42.0, 42.0: 45.0,
              45.0: 48.0, 48.0: 52.0, 52.0: 56.0, 56.0: 62.0,
              60.0: 66.0, 64.0: 70.0}
    for nom, dh in medium.items():
        assert _SPOTFACE_ROWS[nom][2] == dh, nom


def test_d3_matches_gbt152_3_shared_sizes():
    # d3 与 152.3 官方原件仲裁值（59 班之二落地）同规格重叠逐位全同
    from nx_mcp.counterbore_tables import _SOCKET_ROWS
    for nom in (12.0, 14.0, 16.0, 20.0):
        sf_d3 = _SPOTFACE_ROWS[nom][1]
        cb_d3 = _SOCKET_ROWS[nom][2]
        assert sf_d3 == cb_d3, nom


def test_d2_above_d1_and_monotonic():
    # d2 > d1 恒成立；d2 随规格不降；d3 有值格 d2 > d3 > d1
    prev = 0.0
    for nom in sorted(_SPOTFACE_ROWS):
        d2, d3, d1 = _SPOTFACE_ROWS[nom]
        assert d2 > d1, nom
        assert d2 >= prev, nom
        prev = d2
        if d3 is not None:
            assert d2 > d3 > d1, nom


def test_m30_d2_61_pinned():
    # 大规格锚点：M30 d2=61（双转录一致；六角对边 s=46 留足锪平面）
    assert _SPOTFACE_ROWS[30.0][0] == 61.0


# ---- 覆盖外包络与负例 -------------------------------------------------------

def test_not_in_table_envelope():
    # 表内无 M3.5（3 与 4 之间的非系列规格）；上界外 66
    for nom in (3.5, 66.0, 0.9):
        with pytest.raises(FitQueryError) as ei:
            query_spotface(nom)
        assert ei.value.code == "NX_SPOTFACE_NOT_IN_TABLE"
        assert "GB/T 152.4-1988" in ei.value.message
        assert "no guessing" in ei.value.message
        assert "1.6/2/2.5" in ei.value.message    # 系列点名


def test_bad_params_negative():
    for nom in (0.0, -12.0):
        with pytest.raises(FitQueryError) as ei:
            query_spotface(nom)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window():
    res = query_spotface(12.0 + 5e-7)
    assert res["nominal"] == 12.0
    with pytest.raises(FitQueryError):
        query_spotface(12.1)


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_spotface(12.0)
    joined = "\n".join(res["notes"])
    assert "H15" in joined                    # d2 公差带
    assert "H13" in joined                    # d1 公差带
    assert "无数值 t 列" in joined            # 锪平深度工艺保证
    assert "垂直" in joined                   # 表注转录
    assert "GB/T 5277" in joined              # 通孔系列
    assert "GB/T 152.4-1988" in joined        # 现行确认
    assert "nx_query_countersink" in joined   # 系列指路
    assert "nx_query_counterbore" in joined


def test_message_content():
    res = query_spotface(12.0)
    assert "GB/T 152.4-1988" in res["message"]
    assert "d2=26" in res["message"]
    assert "d1=13.5" in res["message"]
    assert "d3=16" in res["message"]
    assert "锪平按 d2" in res["message"]
    res6 = query_spotface(6.0)
    assert "d3 该规格印“—”无值" in res6["message"]


def test_coverage_text():
    res = query_spotface(6.0)
    assert "GB/T 152.4-1988" in res["coverage"]
    assert "28" in res["coverage"]


def test_tables_constant_shapes():
    assert len(_SPOTFACE_ROWS) == 28
    assert min(_SPOTFACE_ROWS) == 1.6 and max(_SPOTFACE_ROWS) == 64.0
    for d2, d3, d1 in _SPOTFACE_ROWS.values():
        assert d2 > 0 and d1 > 0
