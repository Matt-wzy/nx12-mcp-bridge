"""Tests for the embedded GB/T 1095-2003 / 1096-2003 keyway tables
(keyway_tables, nx_query_keyway's data layer, shift 54).

Pins are the textbook 附表12/13 values (GB/T 1095-2003 / 1096-2003 摘编,
sources archived in work/tmp_keyway/ - textbook PDF pages eyeballed page
by page) plus web cross-checks (164580.com / mechtool.cn / 减速机样本).
The slot-width zones are DERIVED from GB/T 1800.1 at size b (reusing
fit_tables' double-sourced IT/p data) - the pins therefore also arbitrate
the derivation against the transcribed textbook columns; the two cells
where the textbook itself misprints (JS9 column shifted one segment up,
P9(8~10) EI -0.042) are pinned to the DERIVED values with comments.
Coverage misses must raise NX_KEYWAY_NOT_IN_TABLE - guessing is worse
than refusing.
"""

import pytest

from nx_mcp.keyway_tables import query_keyway
from nx_mcp.fit_tables import FitQueryError, it_grade_um


def _zone(res, part):
    return res["shaft_zone"] if part == "shaft" else res["hub_zone"]


# ---- Ø25 系列（最常用的一组） ------------------------------------------

def test_d25_normal():
    res = query_keyway(25.0)
    assert res["segment"] == ">22~30"
    assert (res["key_b"], res["key_h"]) == (8.0, 7.0)
    assert (res["t1_mm"], res["t2_mm"]) == (4.0, 3.3)
    assert res["t1_tol"] == "+0.2/0" and res["t2_tol"] == "+0.2/0"
    assert (res["dt1_mm"], res["dt2_mm"]) == (pytest.approx(21.0),
                                              pytest.approx(28.3))
    assert (res["r_min"], res["r_max"]) == (0.25, 0.40)
    assert res["conn_cn"] == "正常联结"
    # 槽宽公差带（GB/T 1800 在 b=8 处的区带）：N9 0/-36、JS9 ±18
    assert res["shaft_zone"]["code"] == "N9"
    assert (res["shaft_zone"]["upper_um"], res["shaft_zone"]["lower_um"]) == (0, -36)
    assert res["hub_zone"]["code"] == "JS9"
    assert (res["hub_zone"]["upper_um"], res["hub_zone"]["lower_um"]) == (18, -18)
    # 极限尺寸（槽宽 b=8 的公差带端点）
    assert res["shaft_zone"]["min_limit_mm"] == pytest.approx(7.964)
    assert res["hub_zone"]["max_limit_mm"] == pytest.approx(8.018)
    # 键坯标记 + 键公差（GB/T 1096：b h8 / h h11，IT 推导与 1096 表逐格同）
    assert res["key_mark"] == "GB/T 1096 键 8×7×L"
    assert res["key_b_tol"] == "h8 0/-0.022"   # IT8(6~10)=22
    assert res["key_h_tol"] == "h11 0/-0.090"  # IT11(6~10)=90
    # b>=8 长键起键螺孔（附录A）
    assert res["removal_thread"] == "M3"
    assert len(res["length_series"]) == 36
    assert res["length_series"][0] == 6.0 and res["length_series"][-1] == 500.0
    assert 32.0 in res["length_series"] and 280.0 in res["length_series"]


def test_d25_tight_and_loose():
    tight = query_keyway(25.0, "tight")
    assert tight["conn_cn"] == "紧密联结"
    assert tight["shaft_zone"]["code"] == "P9"
    assert tight["hub_zone"]["code"] == "P9"
    # P9 @ b=8：-15/-51（p=15、IT9=36；教材此处印 -0.042 系勘误，见下）
    assert (tight["shaft_zone"]["upper_um"], tight["shaft_zone"]["lower_um"]) == (-15, -51)
    loose = query_keyway(25.0, "loose")
    assert loose["conn_cn"] == "松联结"
    assert loose["shaft_zone"]["code"] == "H9"
    assert (loose["shaft_zone"]["upper_um"], loose["shaft_zone"]["lower_um"]) == (36, 0)
    assert loose["hub_zone"]["code"] == "D10"
    # D10 @ b=8：D=+40、IT10=58 -> +98/+40（教材 +0.098/+0.04 吻合）
    assert (loose["hub_zone"]["upper_um"], loose["hub_zone"]["lower_um"]) == (98, 40)


# ---- 教材附表 12 全量钉值（20 段防错 nets）------------------------------

_TEXTBOOK = [
    # (d 段 lo, hi, b, h, t1, t2, r_min, r_max)
    (6, 8, 2, 2, 1.2, 1.0, 0.08, 0.16),
    (8, 10, 3, 3, 1.8, 1.4, 0.08, 0.16),
    (10, 12, 4, 4, 2.5, 1.8, 0.16, 0.25),
    (12, 17, 5, 5, 3.0, 2.3, 0.16, 0.25),
    (17, 22, 6, 6, 3.5, 2.8, 0.16, 0.25),
    (22, 30, 8, 7, 4.0, 3.3, 0.25, 0.40),
    (30, 38, 10, 8, 5.0, 3.3, 0.25, 0.40),
    (38, 44, 12, 8, 5.0, 3.3, 0.25, 0.40),
    (44, 50, 14, 9, 5.5, 3.8, 0.25, 0.40),
    (50, 58, 16, 10, 6.0, 4.3, 0.25, 0.40),
    (58, 65, 18, 11, 7.0, 4.4, 0.25, 0.40),
    (65, 75, 20, 12, 7.5, 4.9, 0.40, 0.60),
    (75, 85, 22, 14, 9.0, 5.4, 0.40, 0.60),
    (85, 95, 25, 14, 9.0, 5.4, 0.40, 0.60),
    (95, 110, 28, 16, 10.0, 6.4, 0.40, 0.60),
    (110, 130, 32, 18, 11.0, 7.4, 0.40, 0.60),
    (130, 150, 36, 20, 12.0, 8.4, 0.70, 1.00),
    (150, 170, 40, 22, 13.0, 9.4, 0.70, 1.00),
    (170, 200, 45, 25, 15.0, 10.4, 0.70, 1.00),
    (200, 230, 50, 28, 17.0, 11.4, 0.70, 1.00),
]


@pytest.mark.parametrize("lo,hi,b,h,t1,t2,rmin,rmax", _TEXTBOOK)
def test_textbook_segment_pins(lo, hi, b, h, t1, t2, rmin, rmax):
    # 段内探针值（避开边界：首段含 6，其余段取中点）；hi 端边界单测另钉
    probe = lo + (hi - lo) / 2.0 if lo != 6 else 7.0
    res = query_keyway(probe)
    assert (res["key_b"], res["key_h"]) == (float(b), float(h))
    assert (res["t1_mm"], res["t2_mm"]) == (t1, t2)
    assert (res["r_min"], res["r_max"]) == (rmin, rmax)


@pytest.mark.parametrize("d,b,h", [
    (6.0, 2, 2), (8.0, 2, 2),          # 首段"自6~8"两端都含
    (8.0001, 3, 3), (10.0, 3, 3),      # >8~10
    (12.0, 4, 4), (17.0, 5, 5),        # 上界含（>10~12 / >12~17）
    (22.0, 6, 6), (30.0, 8, 7),        # >17~22 / >22~30
    (38.0, 10, 8), (44.0, 12, 8),
    (65.0, 18, 11), (110.0, 28, 16),
    (200.0, 45, 25), (230.0, 50, 28),  # 包络两端
])
def test_segment_boundaries_upper_inclusive(d, b, h):
    res = query_keyway(d)
    assert (res["key_b"], res["key_h"]) == (float(b), float(h))


# ---- 槽深公差分档（+0.1 / +0.2 / +0.3，教材直列 + 164580 同证）---------

def test_t_tol_bands():
    assert query_keyway(7.0)["t1_tol"] == "+0.1/0"    # b=2 (自6~8)
    assert query_keyway(11.0)["t1_tol"] == "+0.1/0"   # b=4 (>10~12)
    assert query_keyway(20.0)["t1_tol"] == "+0.1/0"   # b=6 (>17~22)，2~6 一档
    assert query_keyway(25.0)["t1_tol"] == "+0.2/0"   # b=8（8 起跳 +0.2）
    assert query_keyway(120.0)["t1_tol"] == "+0.2/0"  # b=32 (>110~130)
    assert query_keyway(140.0)["t1_tol"] == "+0.3/0"  # b=36 (>130~150)
    assert query_keyway(220.0)["t2_tol"] == "+0.3/0"  # b=50 (>200~230)


# ---- 槽宽公差带推导仲裁（含教材两处勘误的正值钉死）---------------------

def test_b2_le3_group_grade_independent():
    # b=2（≤3mm 段）：N9 -4/-29、JS9 ±12.5、P9 -6/-31、H9 +25/0、
    # D10 +20/+60 —— 教材附表 12 首行直列，全部吻合
    res = query_keyway(7.0)
    assert (res["shaft_zone"]["upper_um"], res["shaft_zone"]["lower_um"]) == (-4, -29)
    assert (_zone(res, "hub")["upper_um"], _zone(res, "hub")["lower_um"]) == (12.5, -12.5)
    tight = query_keyway(7.0, "tight")
    assert (tight["shaft_zone"]["upper_um"], tight["shaft_zone"]["lower_um"]) == (-6, -31)
    loose = query_keyway(7.0, "loose")
    assert (loose["shaft_zone"]["upper_um"], loose["shaft_zone"]["lower_um"]) == (25, 0)
    assert (loose["hub_zone"]["upper_um"], loose["hub_zone"]["lower_um"]) == (60, 20)


def test_erratum_js9_b12_18():
    # ⚠ 教材附表 12 JS9 列整列上移一档：b=12~18 印 ±0.026（>18~30 段
    # IT9=52 之半），正确 = ±IT9(10~18)/2 = ±21.5（mechtool/164580 同证，
    # IT 定义强制——同表 N9 用 -0.043 即 >10~18 段，JS9 不可能取下一段）。
    # 本工具按推导值 ±21.5 钉死，防后人照教材"修"回去。
    res = query_keyway(40.0)  # >38~44 -> b=12
    assert res["shaft_zone"]["code"] == "N9"
    assert (res["shaft_zone"]["upper_um"], res["shaft_zone"]["lower_um"]) == (0, -43)
    assert (_zone(res, "hub")["upper_um"], _zone(res, "hub")["lower_um"]) == (21.5, -21.5)


def test_erratum_js9_b20_28():
    # 教材 b=20~28 印 ±0.031，正确 ±0.026（IT9(18~30)=52）；N9 0/-0.052
    # 与 P9 -0.022/-0.074、D10 +0.149/+0.065 教材值全部吻合。
    res = query_keyway(70.0)  # >65~75 -> b=20
    assert res["shaft_zone"]["code"] == "N9"
    assert (res["shaft_zone"]["upper_um"], res["shaft_zone"]["lower_um"]) == (0, -52)
    assert (_zone(res, "hub")["upper_um"], _zone(res, "hub")["lower_um"]) == (26, -26)


def test_erratum_p9_b8_10():
    # ⚠ 教材 b=8~10 的 P9 EI 印 -0.042（上一段 >3~6 的值错位）；正确
    # -15/-51（p=15、IT9=36；mechtool/164580 同证）。
    tight = query_keyway(25.0, "tight")
    assert (tight["shaft_zone"]["upper_um"], tight["shaft_zone"]["lower_um"]) == (-15, -51)


def test_js9_b32_50():
    # b=32~50 同落 IT9(30~50)=62 -> ±31；教材 b=32~45 印 ±0.037 亦系上移
    # 勘误（本行钉推导值）。
    res = query_keyway(120.0)  # >110~130 -> b=32
    assert (_zone(res, "hub")["upper_um"], _zone(res, "hub")["lower_um"]) == (31, -31)
    assert res["shaft_zone"]["code"] == "N9"
    assert (res["shaft_zone"]["upper_um"], res["shaft_zone"]["lower_um"]) == (0, -62)


def test_d10_b50():
    # b=50：D10 = +80/+180（D=80、IT10(30~50)=100；教材 +0.18/+0.08 吻合）
    loose = query_keyway(220.0, "loose")
    assert loose["hub_zone"]["code"] == "D10"
    assert (loose["hub_zone"]["upper_um"], loose["hub_zone"]["lower_um"]) == (180, 80)


# ---- 起键螺孔（GB/T 1096 附录A，b≥8）-----------------------------------

def test_removal_thread_spans():
    assert query_keyway(7.0)["removal_thread"] == ""       # b=2 无
    assert query_keyway(11.0)["removal_thread"] == ""      # b=4（<8 无起键孔）
    assert query_keyway(17.5)["removal_thread"] == ""      # b=6 无
    assert query_keyway(25.0)["removal_thread"] == "M3"    # b=8 -> M3
    assert query_keyway(35.0)["removal_thread"] == "M4"    # b=10 -> M4
    assert query_keyway(230.0)["removal_thread"] == "M16"  # b=50 -> M16


# ---- 键坯公差（h8/h11，IT 推导 = 1096 表）------------------------------

def test_key_tolerances():
    # b=50：IT8(30~50)=39 -> h8 0/-0.039（1096 续表 32~50 组）
    assert query_keyway(220.0)["key_b_tol"] == "h8 0/-0.039"
    # h=28：IT11(18~30)=130 -> h11 0/-0.130——1096 续表高度行分组按 IT 段
    # （14~18:-110 / 20~28:-130 / 32~50:-160，IT 一致性唯一解；包络内
    # 最大键高 28，-0.160 组从 h=32 起、b=56 出包络不可达）
    assert query_keyway(220.0)["key_h_tol"] == "h11 0/-0.130"
    # b=20：IT8(18~30)=33；h=12：IT11(10~18)=110
    res = query_keyway(70.0)
    assert res["key_b_tol"] == "h8 0/-0.033"
    assert res["key_h_tol"] == "h11 0/-0.110"


def test_it_derivation_matches_1096_widths():
    # 交叉复核：IT8 在键宽序列上的值与 GB/T 1096 表 1 的 h8 组逐档一致
    # （2,3:-14 / 4~6:-18 / 8,10:-22 / 12~18:-27 / 20~28:-33 / 32~50:-39）
    for b, it8 in [(2, 14), (3, 14), (4, 18), (6, 18), (8, 22), (10, 22),
                   (12, 27), (18, 27), (20, 33), (28, 33), (32, 39), (50, 39)]:
        assert it_grade_um(float(b), 8) == it8


# ---- 负例（覆盖外绝不硬造）----------------------------------------------

def test_d_too_small():
    with pytest.raises(FitQueryError) as ei:
        query_keyway(5.9)
    assert ei.value.code == "NX_KEYWAY_NOT_IN_TABLE"
    assert "6~230" in ei.value.message


def test_d_too_large():
    with pytest.raises(FitQueryError) as ei:
        query_keyway(232.0)
    assert ei.value.code == "NX_KEYWAY_NOT_IN_TABLE"
    # >230 的 56~100 宽键无权威 d 映射——消息点名
    assert "230" in ei.value.message


@pytest.mark.parametrize("bad_d", [0.0, -1.0, -25.0])
def test_d_non_positive(bad_d):
    with pytest.raises(FitQueryError) as ei:
        query_keyway(bad_d)
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"


@pytest.mark.parametrize("bad_conn", ["", "xxx", "N9", "紧密"])
def test_bad_conn(bad_conn):
    with pytest.raises(FitQueryError) as ei:
        query_keyway(25.0, bad_conn)
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    # 错误文本即操作指引：三种合法值随行
    assert "normal" in ei.value.message and "tight" in ei.value.message \
        and "loose" in ei.value.message


def test_conn_case_insensitive():
    # conn 大小写/首尾空格不敏感（线程 form= 同惯例）
    assert query_keyway(25.0, "Normal")["conn_cn"] == "正常联结"
    assert query_keyway(25.0, " TIGHT ")["conn_cn"] == "紧密联结"


def test_coverage_carried():
    res = query_keyway(25.0)
    assert res["coverage"]
    assert "6-230" in res["coverage"]
    assert "GB/T 1095-2003" in res["message"]
