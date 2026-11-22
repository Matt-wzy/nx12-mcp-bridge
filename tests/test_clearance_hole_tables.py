"""Tests for the embedded GB/T 5277-1985 clearance-hole tables
(clearance_hole_tables, nx_query_clearance_hole's data layer,
shift 60).

Pins are arbitrated: two independent transcriptions agreeing
cell-for-cell on all 51 sizes x 3 fit columns (164580 detail_16 +
mechtool.cn, programmatic cross-check - zero hand transcription, the
data layer was dumped from the parsed sources) plus structural
identities: the medium column == the d1 columns of GB/T 152.3
(official-arbitrated, shift 59b) at M1.6~M36 and GB/T 152.4
(double-transcribed, shift 60) at M1.6~M64 - three standards
cross-checking one series. Currency is backed by GB/T 152.2-2014's
own normative-references clause citing GB/T 5277-1985.
Archives in work/tmp_gbt152b/.

nominal is exact (1e-6 window); M9 is not a thread size (absent from
the series - NOT_IN_TABLE, never interpolated).
"""

import pytest

from nx_mcp.clearance_hole_tables import _CLEARANCE_ROWS, query_clearance_hole
from nx_mcp.fit_tables import FitQueryError


# ---- 全量钉值（51 规格 x 3 档装配）------------------------------------------

_CLS_PIN = [
    (1, 1.1, 1.2, 1.3), (1.2, 1.3, 1.4, 1.5), (1.4, 1.5, 1.6, 1.8),
    (1.6, 1.7, 1.8, 2), (1.8, 2, 2.1, 2.2), (2, 2.2, 2.4, 2.6),
    (2.5, 2.7, 2.9, 3.1), (3, 3.2, 3.4, 3.6), (3.5, 3.7, 3.9, 4.2),
    (4, 4.3, 4.5, 4.8), (4.5, 4.8, 5, 5.3), (5, 5.3, 5.5, 5.8),
    (6, 6.4, 6.6, 7), (7, 7.4, 7.6, 8), (8, 8.4, 9, 10),
    (10, 10.5, 11, 12), (12, 13, 13.5, 14.5), (14, 15, 15.5, 16.5),
    (16, 17, 17.5, 18.5), (18, 19, 20, 21), (20, 21, 22, 24),
    (22, 23, 24, 26), (24, 25, 26, 28), (27, 28, 30, 32),
    (30, 31, 33, 35), (33, 34, 36, 38), (36, 37, 39, 42),
    (39, 40, 42, 45), (42, 43, 45, 48), (45, 46, 48, 52),
    (48, 50, 52, 56), (52, 54, 56, 62), (56, 58, 62, 66),
    (60, 62, 66, 70), (64, 66, 70, 74), (68, 70, 74, 78),
    (72, 74, 78, 82), (76, 78, 82, 86), (80, 82, 86, 91),
    (85, 87, 91, 96), (90, 93, 96, 101), (95, 98, 101, 107),
    (100, 104, 107, 112), (105, 109, 112, 117),
    (110, 114, 117, 122), (115, 119, 122, 127),
    (120, 124, 127, 132), (125, 129, 132, 137),
    (130, 134, 137, 144), (140, 144, 147, 155),
    (150, 155, 158, 165),
]


@pytest.mark.parametrize("nom,fine,medium,coarse", _CLS_PIN)
def test_all_rows(nom, fine, medium, coarse):
    res = query_clearance_hole(nom, "medium")
    assert res["nominal"] == nom
    assert res["dh_mm"] == medium
    assert res["row_mm"] == {"fine": fine, "medium": medium,
                             "coarse": coarse}
    # 三档单调
    assert fine < medium < coarse, nom


def test_medium_column_matches_152_3_and_152_4():
    # 中等装配列 == 152.3 官方仲裁 d1（M1.6~M36）与 152.4 双转录 d1
    # （M1.6~M64）逐位全同——三标准互证
    from nx_mcp.counterbore_tables import _SOCKET_ROWS
    from nx_mcp.spotface_tables import _SPOTFACE_ROWS
    for nom, (_, _, _, d1) in _SOCKET_ROWS.items():
        assert _CLEARANCE_ROWS[nom][1] == d1, nom
    for nom, (_, _, d1) in _SPOTFACE_ROWS.items():
        assert _CLEARANCE_ROWS[nom][1] == d1, nom


def test_fit_selection_and_echo():
    res = query_clearance_hole(6.0, "fine")
    assert res["fit"] == "fine" and res["fit_cn"] == "精装配（H12）"
    assert res["dh_mm"] == 6.4
    res2 = query_clearance_hole(6.0, "COARSE")
    assert res2["fit"] == "coarse" and res2["dh_mm"] == 7
    assert query_clearance_hole(6.0)["fit"] == "medium"   # 缺省中档


# ---- 覆盖外包络与负例 -------------------------------------------------------

def test_m9_absent_not_interpolated():
    # M9 不是系列螺纹规格（8 后直接 10）——点名绝不插值
    with pytest.raises(FitQueryError) as ei:
        query_clearance_hole(9.0)
    assert ei.value.code == "NX_CLEARANCE_HOLE_NOT_IN_TABLE"
    assert "GB/T 5277-1985" in ei.value.message
    assert "no guessing" in ei.value.message


def test_not_in_table_envelope():
    for nom in (1.1, 155.0, 0.9):
        with pytest.raises(FitQueryError) as ei:
            query_clearance_hole(nom)
        assert ei.value.code == "NX_CLEARANCE_HOLE_NOT_IN_TABLE"
        assert "1/1.2/1.4" in ei.value.message   # 系列点名


def test_bad_params_negative():
    # fit 非法（点名三档）
    for fit in ("x", "h13", "精装配", ""):
        with pytest.raises(FitQueryError) as ei:
            query_clearance_hole(6.0, fit)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "fine" in ei.value.message
        assert "coarse" in ei.value.message
    # nominal<=0
    for nom in (0.0, -6.0):
        with pytest.raises(FitQueryError) as ei:
            query_clearance_hole(nom)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window():
    res = query_clearance_hole(6.0 + 5e-7)
    assert res["nominal"] == 6.0
    with pytest.raises(FitQueryError):
        query_clearance_hole(6.1)


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_clearance_hole(6.0)
    joined = "\n".join(res["notes"])
    assert "GB/T 5277-1985" in joined
    assert "ISO 273:1979" in joined             # 采标
    assert "GB/T 152.2-2014" in joined          # 官方原件引用背书
    assert "H12" in joined and "H13" in joined and "H14" in joined
    assert "中等装配" in joined
    assert "nx_query_counterbore" in joined     # 系列指路


def test_message_content():
    res = query_clearance_hole(6.0)
    assert "GB/T 5277-1985" in res["message"]
    assert "精装配 6.4" in res["message"]
    assert "中等装配 6.6" in res["message"]
    assert "粗装配 7" in res["message"]
    assert "钻头按 6.6 选" in res["message"]


def test_coverage_text():
    res = query_clearance_hole(6.0)
    assert "GB/T 5277-1985" in res["coverage"]
    assert "51" in res["coverage"]


def test_tables_constant_shapes():
    assert len(_CLEARANCE_ROWS) == 51
    assert min(_CLEARANCE_ROWS) == 1 and max(_CLEARANCE_ROWS) == 150
    assert 9 not in _CLEARANCE_ROWS             # M9 不是系列规格
    for fine, medium, coarse in _CLEARANCE_ROWS.values():
        assert fine < medium < coarse
