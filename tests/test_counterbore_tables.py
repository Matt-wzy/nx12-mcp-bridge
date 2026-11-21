"""Tests for the embedded GB/T 152.3-1988 counterbore tables
(counterbores_tables, nx_query_counterbore's data layer, shift 59b).

Pins are the multi-source-arbitrated table values: the official GB/T
152.3-1988 original scan (2-page PDF, shguqiao aid=857 direct link -
the arbiter, both tables read page-by-page at 400dpi) + 164580
detail_193 raw HTML + jlcfa 5-1-43 (current FA handbook, titled
"GB/T152.3-1988"). Archives in work/tmp_gbt152/. All three sources
agree cell-for-cell; jlcfa's single d3 M30 slip ("6", officially 36 -
the 24/28/36/42 progression confirms it) is arbitrated by the
official original.

Currency: openstd's official page confirms GB/T 152.3-1988 is 现行
(the AI-summary claim of a "GB/T 152.3-2014" was checked against
openstd std_list and proven wrong; GB/T 152.2 IS current as 2014 -
which is why jlcfa's 152.2-1988 values are NOT used here).

d3 has NO verbal definition in the standard (figure-marked only) and
prints as "—" below M12 - those cells come back null with an explicit
note, never fabricated. nominal is exact (1e-6 window), unlike the
segment-indexed general/geo tolerance siblings.
"""

import pytest

from nx_mcp.counterbore_tables import (
    _CHEESE_ROWS,
    _CHEESE_SIZES,
    _SOCKET_ROWS,
    _SOCKET_SIZES,
    query_counterbore,
)
from nx_mcp.fit_tables import FitQueryError


# ---- 表1 GB 70 内六角圆柱头螺钉全量钉值（16 规格 x 4 列）--------------------

_SOCKET_PIN = [
    (1.6, 3.3, 1.8, None, 1.8),
    (2.0, 4.3, 2.3, None, 2.4),
    (2.5, 5.0, 2.9, None, 2.9),
    (3.0, 6.0, 3.4, None, 3.4),
    (4.0, 8.0, 4.6, None, 4.5),
    (5.0, 10.0, 5.7, None, 5.5),
    (6.0, 11.0, 6.8, None, 6.6),
    (8.0, 15.0, 9.0, None, 9.0),
    (10.0, 18.0, 11.0, None, 11.0),
    (12.0, 20.0, 13.0, 16.0, 13.5),
    (14.0, 24.0, 15.0, 18.0, 15.5),
    (16.0, 26.0, 17.5, 20.0, 17.5),
    (20.0, 33.0, 21.5, 24.0, 22.0),
    (24.0, 40.0, 25.5, 28.0, 26.0),
    (30.0, 48.0, 32.0, 36.0, 33.0),
    (36.0, 57.0, 38.0, 42.0, 39.0),
]


@pytest.mark.parametrize("nom,d2,t,d3,d1", _SOCKET_PIN)
def test_socket_all_rows(nom, d2, t, d3, d1):
    res = query_counterbore(nom, "socket")
    assert res["table"] == 1 and res["head"] == "socket"
    assert "GB 70" in res["head_cn"]
    assert res["nominal"] == nom
    assert res["d2_mm"] == d2
    assert res["t_mm"] == t
    assert res["d1_mm"] == d1
    if d3 is None:
        # 标准印"—"：置空点名，绝不编造
        assert res["d3_mm"] is None
        assert any("绝不编造" in n for n in res["notes"])
        assert "d3 该规格印" in res["message"]
    else:
        assert res["d3_mm"] == d3


def test_socket_d3_empty_below_m12_pinned():
    # d3 "—"边界钉死：M10 无值、M12 起有值（防"修"回编造）
    r10 = query_counterbore(10.0, "socket")
    assert r10["d3_mm"] is None
    r12 = query_counterbore(12.0, "socket")
    assert r12["d3_mm"] == 16.0


# ---- 表2 GB/T 6190/6191 及 GB 65 全量钉值（9 规格 x 4 列）------------------

_CHEESE_PIN = [
    (4.0, 8.0, 3.2, None, 4.5),
    (5.0, 10.0, 4.0, None, 5.5),
    (6.0, 11.0, 4.7, None, 6.6),
    (8.0, 15.0, 6.0, None, 9.0),
    (10.0, 18.0, 7.0, None, 11.0),
    (12.0, 20.0, 8.0, 16.0, 13.5),
    (14.0, 24.0, 9.0, 18.0, 15.5),
    (16.0, 26.0, 10.5, 20.0, 17.5),
    (20.0, 33.0, 12.5, 24.0, 22.0),
]


@pytest.mark.parametrize("nom,d2,t,d3,d1", _CHEESE_PIN)
def test_cheese_all_rows(nom, d2, t, d3, d1):
    res = query_counterbore(nom, "cheese")
    assert res["table"] == 2 and res["head"] == "cheese"
    assert "GB 65" in res["head_cn"] and "6190" in res["head_cn"]
    assert res["nominal"] == nom
    assert res["d2_mm"] == d2
    assert res["t_mm"] == t
    assert res["d3_mm"] == d3
    assert res["d1_mm"] == d1


def test_head_rows_differ_same_nominal():
    # 同规格两表不同值（头型不同 t/d3 不同——M6: 表1 t=6.8 vs 表2 t=4.7）
    r1 = query_counterbore(6.0, "socket")
    r2 = query_counterbore(6.0, "cheese")
    assert r1["d2_mm"] == r2["d2_mm"] == 11.0   # 沉孔直径同
    assert r1["t_mm"] == 6.8 and r2["t_mm"] == 4.7
    assert r1["d1_mm"] == r2["d1_mm"] == 6.6    # 通孔同
    assert r1["d3_mm"] is None and r2["d3_mm"] is None


def test_table2_no_small_sizes():
    # 表2 无 M1.6~M3（GB 65 最小 M4）——点名系列不硬造
    for nom in (1.6, 2.0, 3.0):
        with pytest.raises(FitQueryError) as ei:
            query_counterbore(nom, "cheese")
        assert ei.value.code == "NX_COUNTERBORE_NOT_IN_TABLE"
        assert "4/5/6" in ei.value.message   # 系列点名
        assert "GB/T 152.3-1988" in ei.value.message


# ---- 恒等式防错网（结构单调性）---------------------------------------------

def test_monotonic_columns():
    # d2/t/d1 随规格不降；d2 > d1 恒成立（沉孔必须容纳头/杆）
    for sizes, rows in ((_SOCKET_SIZES, _SOCKET_ROWS),
                        (_CHEESE_SIZES, _CHEESE_ROWS)):
        prev = (0.0, 0.0, 0.0)
        for s in sizes:
            d2, t, d3, d1 = rows[s]
            assert d2 > d1, s
            assert (d2, t, d1) >= prev, s
            prev = (d2, t, d1)


def test_d3_between_d2_and_d1():
    # d3 有值格：d2 > d3 > d1（图1 部位在沉孔与通孔之间）
    for rows in (_SOCKET_ROWS, _CHEESE_ROWS):
        for s, (d2, t, d3, d1) in rows.items():
            if d3 is not None:
                assert d2 > d3 > d1, s


def test_m30_d3_arbitrated_36():
    # jlcfa OCR 丢字（印 "6"）官方原件钉 36——防"修"回孤例
    assert _SOCKET_ROWS[30.0][2] == 36.0


def test_h13_note_pinned():
    # 表注"d1、d2 和 t 的公差带均为 H13"随行（三源一致）
    res = query_counterbore(6.0, "socket")
    assert any("H13" in n and "d1" in n and "d2" in n and "t" in n
               for n in res["notes"])


# ---- 精确命中（1e-6 窗口绝不 fuzzy）----------------------------------------

def test_exact_nominal_window():
    res = query_counterbore(6.0 + 5e-7, "socket")
    assert res["nominal"] == 6.0
    with pytest.raises(FitQueryError) as ei:
        query_counterbore(6.1, "socket")
    assert ei.value.code == "NX_COUNTERBORE_NOT_IN_TABLE"


# ---- 覆盖外包络与负例 -------------------------------------------------------

def test_not_in_table_envelope():
    # 两表皆无 M42；表1 无 M3.5
    for head, nom in (("socket", 42.0), ("socket", 3.5),
                      ("cheese", 24.0)):
        with pytest.raises(FitQueryError) as ei:
            query_counterbore(nom, head)
        assert ei.value.code == "NX_COUNTERBORE_NOT_IN_TABLE"
        assert "GB/T 152.3-1988" in ei.value.message
        assert "no guessing" in ei.value.message


def test_bad_params_negative():
    # nominal<=0
    for nom in (0.0, -6.0):
        with pytest.raises(FitQueryError) as ei:
            query_counterbore(nom, "socket")
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    # head 非法（点名两合法值）
    for head in ("x", "hex", "countersunk", ""):
        with pytest.raises(FitQueryError) as ei:
            query_counterbore(6.0, head)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"
        assert "socket" in ei.value.message
        assert "cheese" in ei.value.message


def test_head_echo_and_default_socket():
    res = query_counterbore(8.0)
    assert res["head"] == "socket" and res["table"] == 1
    assert "内六角" in res["head_cn"]


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_counterbore(6.0, "socket")
    joined = "\n".join(res["notes"])
    assert "H13" in joined                      # 表注
    assert "GB/T 152.3-1988" in joined          # 标准号+现行
    assert "GB 152-76" in joined                # 代替标准
    assert "GB/T 152.2-2014" in joined          # 姊妹件指路
    assert "GB/T 152.4" in joined
    assert "3.1 条" in "\n".join(res["notes"])  # 表1 适用条款


def test_message_content():
    res = query_counterbore(6.0, "socket")
    assert "GB/T 152.3-1988" in res["message"]
    assert "d2=11" in res["message"]
    assert "t=6.8" in res["message"]
    assert "d1=6.6" in res["message"]
    assert "H13" in res["message"]
    assert "过孔按 d1 选钻头" in res["message"]


def test_coverage_text():
    for head in ("socket", "cheese"):
        res = query_counterbore(6.0, head)
        assert "GB/T 152.3-1988" in res["coverage"]
        assert "表" in res["coverage"]


def test_tables_constant_shapes():
    # 常量结构自检：表1 16 规格、表2 9 规格、规格序列钉死
    assert len(_SOCKET_SIZES) == 16 and len(_SOCKET_ROWS) == 16
    assert len(_CHEESE_SIZES) == 9 and len(_CHEESE_ROWS) == 9
    assert _SOCKET_SIZES[:4] == (1.6, 2.0, 2.5, 3.0)
    assert _SOCKET_SIZES[-1] == 36.0
    assert _CHEESE_SIZES[0] == 4.0 and _CHEESE_SIZES[-1] == 20.0
    for rows in (_SOCKET_ROWS, _CHEESE_ROWS):
        for d2, t, d3, d1 in rows.values():
            assert d2 > 0 and t > 0 and d1 > 0
