"""Tests for the embedded GB/T 1800.1 limit-deviation tables (fit_tables).

The pins are textbook-classic values (the most-printed numbers in GB/T
1800 worked examples) guarding the hand-entered table against typos;
the H hole side is additionally reconciled live against NX's own ISO
echo in work/test_shift52b_fit_live_20261121.py, and the hole K~S side
in work/test_fitks_probe_20261121.py (53 班：26/27 代号 calc= 逐位命中).
Coverage misses must raise NX_FIT_NOT_IN_TABLE - guessing is worse than
refusing.

⚠ 53 班勘误：本文件曾把 n6@25 钉成 +23/+10、n6@50 钉成 +28/+12——
钉错的是录入值本身（_SHAFT_POS n 列 10/12 是 >6~10/>10~18 段的值错位）。
GB/T 1800.3-1998 表 5-11 主段落 n：18~30=+15、30~50=+17，且 NX 回显
N7@25 calc=-7/-28、N7@40=-8/-33 反推 n 基 -15/-17 实锤。正确钉值
n6@25=+28/+15、n6@50=+33/+17。
"""

import pytest

from nx_mcp.fit_tables import FitQueryError, query_fit


def _row(res, code):
    return next(r for r in res["rows"] if r["code"] == code)


# ---- Ø25 系列（教科书最常印的一组） ------------------------------------

def test_h7_25_hole_basis_zero():
    res = query_fit(25.0, "H7")
    r = _row(res, "H7")
    assert r["role"] == "hole"
    assert r["upper_um"] == 21 and r["lower_um"] == 0
    assert r["upper_mm"] == 0.021 and r["lower_mm"] == 0.0
    assert r["max_limit_mm"] == 25.021 and r["min_limit_mm"] == 25.0
    assert r["segment"] == ">18~30" and r["it_um"] == 21


@pytest.mark.parametrize("code,up,lo", [
    ("H8", 33, 0), ("H9", 52, 0),
    ("h6", 0, -13),
    ("g6", -7, -20), ("f7", -20, -41), ("e7", -40, -61),
    ("d9", -60, -112), ("c11", -110, -240),
    ("k6", 15, 2), ("m6", 21, 8), ("n6", 28, 15),   # n: 53 班勘误（was 23/10）
    ("p6", 35, 22), ("r6", 41, 28), ("s6", 48, 35), ("u6", 67, 54),
])
def test_25_series_pins(code, up, lo):
    r = _row(query_fit(25.0, code), code)
    assert (r["upper_um"], r["lower_um"]) == (up, lo), (code, r)


def test_js7_25_symmetric():
    r = _row(query_fit(25.0, "js7"), "js7")
    assert r["role"] == "shaft"
    assert r["upper_um"] == 10.5 and r["lower_um"] == -10.5


def test_js7_hole_side():
    r = _row(query_fit(25.0, "JS7"), "JS7")
    assert r["role"] == "hole"
    assert r["upper_um"] == 10.5 and r["lower_um"] == -10.5


# ---- Ø50 系列（另一常用段） -------------------------------------------

@pytest.mark.parametrize("code,up,lo", [
    ("h6", 0, -16), ("g6", -9, -25), ("f7", -25, -50),
    ("k6", 18, 2), ("m6", 25, 9), ("n6", 33, 17),   # n: 53 班勘误（was 28/12）
    ("p6", 42, 26), ("s6", 59, 43),
])
def test_50_series_pins(code, up, lo):
    r = _row(query_fit(50.0, code), code)
    assert (r["upper_um"], r["lower_um"]) == (up, lo), (code, r)


def test_segment_label_source_matches_deviation_source():
    # h 的 ei 来自 IT 主分段（30-50 是一段），字母偏差来自细分段（40-50）
    assert _row(query_fit(50.0, "h6"), "h6")["segment"] == ">30~50"
    assert _row(query_fit(50.0, "g6"), "g6")["segment"] == ">40~50"
    assert _row(query_fit(25.0, "H7"), "H7")["segment"] == ">18~30"


# ---- 孔侧 K~S（53 班新增；Δ 特殊规则） ---------------------------------
# 钉值 = 教科书规则推导值，且已经 NX ISO 回显逐位对账
# （work/test_fitks_probe_20261121.py：calc= 全中）。Δ=ITn−ITn-1。

@pytest.mark.parametrize("code,up,lo", [
    # Ø25（>18~30 主段：k+2 m+8 n+15 p+22 r+28 s+35；Δ6=4 Δ7=8 Δ8=12）
    ("K6", 2, -11), ("K7", 6, -15), ("K8", 10, -23),
    ("K9", 0, -52),                       # K>IT8 特例 ES=0（NX 回显 none 边界）
    ("M6", -4, -17), ("M7", 0, -21), ("M8", 4, -29),
    ("M9", -8, -60),                      # M>IT8 一般规则 ES=-ei(m)
    ("N6", -11, -24), ("N7", -7, -28), ("N8", -3, -36),
    ("N9", 0, -52),                       # N>IT8 特例 ES=0
    ("P6", -18, -31), ("P7", -14, -35), ("P8", -22, -55),
    ("R6", -24, -37), ("R7", -20, -41), ("R8", -28, -61),
    ("S6", -31, -44), ("S7", -27, -48), ("S8", -35, -68),
])
def test_25_ks_hole_pins(code, up, lo):
    r = _row(query_fit(25.0, code), code)
    assert r["role"] == "hole"
    assert (r["upper_um"], r["lower_um"]) == (up, lo), (code, r)


@pytest.mark.parametrize("code,up,lo", [
    # Ø40（>30~40：k+2 m+9 n+17 p+26 r+34 s+43；Δ7=IT7-IT6=25-16=9）
    ("K7", 7, -18), ("M7", 0, -25), ("N7", -8, -33),
    ("P7", -17, -42), ("R7", -25, -50), ("S7", -34, -59),
])
def test_40_ks_hole_pins(code, up, lo):
    r = _row(query_fit(40.0, code), code)
    assert (r["upper_um"], r["lower_um"]) == (up, lo), (code, r)


def test_ks_fundamental_names_the_rule():
    f7 = _row(query_fit(25.0, "N7"), "N7")["fundamental"]
    assert "特殊规则" in f7 and "-ei(n=+15" in f7 and "IT7-IT6" in f7
    assert "ES=0" in _row(query_fit(25.0, "N9"), "N9")["fundamental"]
    assert "一般规则" in _row(query_fit(25.0, "M9"), "M9")["fundamental"]
    assert "s 表值" in _row(query_fit(25.0, "S8"), "S8")["fundamental"]


def test_ks_segment_labels_source_faithful():
    # K/M/N 基偏差走主段落（18~30 一段），P/R/S 走细分段（24~30）
    assert _row(query_fit(25.0, "K7"), "K7")["segment"] == ">18~30"
    assert _row(query_fit(25.0, "N7"), "N7")["segment"] == ">18~30"
    assert _row(query_fit(25.0, "S7"), "S7")["segment"] == ">24~30"
    assert _row(query_fit(25.0, "R7"), "R7")["segment"] == ">24~30"


# ---- n 列全段钉值（53 班勘误的回归防线） --------------------------------

@pytest.mark.parametrize("nominal,ei,it6", [
    (10.0, 10, 9),     # >6~10
    (18.0, 12, 11),    # >10~18
    (25.0, 15, 13),    # >18~30（勘误：was 10）
    (30.0, 15, 13),    # >24~30 上边界属 18~30 主段
    (50.0, 17, 16),    # >30~50（勘误：was 12）
    (80.0, 20, 19),    # >50~80
    (120.0, 23, 22),   # >80~120
])
def test_shaft_n_column_by_segment(nominal, ei, it6):
    r = _row(query_fit(float(nominal), "n6"), "n6")
    assert (r["lower_um"], r["upper_um"]) == (ei, ei + it6), (nominal, r)
    assert r["segment"].startswith(">")  # k/m/n 主段落标签


# ---- ≤3mm 段：K~S 等级无关（表 5-12 首行直列 = -ei；Δ 表 ≤3 全零） ------

@pytest.mark.parametrize("code,up,lo", [
    # ≤3 段等级无关的是基本偏差 ES（=−ei）；区宽仍随等级（EI=ES−ITn）
    ("K7", 0, -10), ("M7", -2, -12), ("N7", -4, -14),
    ("P7", -6, -16), ("R7", -10, -20), ("S7", -14, -24),
    ("N9", -4, -29),   # ES 仍 -4（等级无关），区宽 IT9=25
    ("K9", 0, -25), ("P8", -6, -20),
])
def test_le3_ks_grade_independent(code, up, lo):
    r = _row(query_fit(3.0, code), code)
    assert (r["upper_um"], r["lower_um"]) == (up, lo), (code, r)
    assert "等级无关" in r["fundamental"]


def test_ks_delta_rule_starts_above_3mm():
    # 3.5 落 >3~6 段：k 基 +1、Δ7=IT7-IT6=12-8=4 -> K7 ES=+3（≠≤3 的 0）
    r = _row(query_fit(3.5, "K7"), "K7")
    assert (r["upper_um"], r["lower_um"]) == (3, -9)
    r2 = _row(query_fit(3.5, "S7"), "S7")
    assert (r2["upper_um"], r2["lower_um"]) == (-15, -27)  # -ei(19)+Δ(4)


# ---- 同名配合不变式（H7/x6 与 X7/h6 配合特征相同——Δ 规则的意义） -------

def test_same_fit_invariant_h7_n6_vs_n7_h6():
    a = query_fit(25.0, "H7/n6")["pair"]
    b = query_fit(25.0, "N7/h6")["pair"]
    assert a["kind"] == "transition" and b["kind"] == "transition"
    assert (a["ymax_um"], a["ymin_um"]) == (6, -28)
    assert (b["ymax_um"], b["ymin_um"]) == (6, -28)  # 逐位相同


def test_same_fit_invariant_h7_p6_vs_p7_h6():
    a = query_fit(25.0, "H7/p6")["pair"]
    b = query_fit(25.0, "P7/h6")["pair"]
    assert a["kind"] == "interference" and b["kind"] == "interference"
    assert (a["ymax_um"], a["ymin_um"]) == (-1, -35)
    assert (b["ymax_um"], b["ymin_um"]) == (-1, -35)  # 逐位相同


# ---- 分段边界语义（">18~30" 含 30 不含 18，30.5 落下段） ----------------

def test_boundary_30_is_upper_edge_of_24_30():
    r = _row(query_fit(30.0, "g6"), "g6")
    assert r["segment"] == ">24~30"
    assert (r["upper_um"], r["lower_um"]) == (-7, -20)  # g@24-30 = -7


def test_boundary_30_5_falls_into_30_40():
    r = _row(query_fit(30.5, "g6"), "g6")
    assert r["segment"] == ">30~40"
    assert (r["upper_um"], r["lower_um"]) == (-9, -25)  # g@30-40 = -9


def test_boundary_3_is_in_le3_segment():
    r = _row(query_fit(3.0, "g6"), "g6")
    assert r["segment"] == "≤6" or r["segment"].startswith("≤")
    assert r["upper_um"] == -2  # g@0-3 = -2


# ---- IT 单项查询 --------------------------------------------------------

def test_it_only_query():
    res = query_fit(25.0, "IT7")
    assert res["query_kind"] == "it" and res["it_um"] == 21.0
    assert res["rows"] == [] and res["pair"] is None
    assert "21" in res["message"]


def test_it_grades_pins():
    assert query_fit(25.0, "IT1")["it_um"] == 1.5
    assert query_fit(25.0, "IT18")["it_um"] == 3300.0
    assert query_fit(200.0, "IT11")["it_um"] == 290.0
    assert query_fit(4.0, "IT6")["it_um"] == 8.0
    assert query_fit(3.0, "IT7")["it_um"] == 10.0  # ≤3 段


# ---- 成对配合判定 -------------------------------------------------------

def test_pair_h7_g6_clearance():
    res = query_fit(25.0, "H7/g6")
    p = res["pair"]
    assert p["kind"] == "clearance" and p["kind_cn"] == "间隙配合"
    assert p["ymax_um"] == 41 and p["ymin_um"] == 7  # ES-ei / EI-es


def test_pair_h7_k6_transition():
    p = query_fit(25.0, "H7/k6")["pair"]
    assert p["kind"] == "transition" and p["kind_cn"] == "过渡配合"
    assert p["ymax_um"] == 19 and p["ymin_um"] == -15
    assert "0.019" in p["note"] and "0.015" in p["note"]


def test_pair_h7_s6_interference():
    p = query_fit(25.0, "H7/s6")["pair"]
    assert p["kind"] == "interference" and p["kind_cn"] == "过盈配合"
    assert p["ymax_um"] == -14 and p["ymin_um"] == -48
    assert "0.014" in p["note"] and "0.048" in p["note"]


def test_pair_h7_p6_30_light_press():
    p = query_fit(30.0, "H7/p6")["pair"]
    assert p["kind"] == "interference"
    assert p["ymax_um"] == -1 and p["ymin_um"] == -35


# ---- 负例：覆盖之外绝不硬造 ---------------------------------------------

def test_hole_letter_beyond_envelope():
    # K~S 已入表（53 班），仍未覆盖的孔字母如 J/T 照旧显式拒绝
    with pytest.raises(FitQueryError) as ei:
        query_fit(25.0, "J6")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "H, JS, K, M, N, P, R, S" in ei.value.message  # 点名孔侧覆盖


@pytest.mark.parametrize("fit", ["K1", "K2", "M1", "M2", "N2", "P2", "R2", "S1"])
def test_ks_grades_1_2_refused(fit):
    # Δ 特殊规则从 IT3 起（Δ=ITn−ITn-1 需 IT2），等级 1~2 不在表
    with pytest.raises(FitQueryError) as ei:
        query_fit(25.0, fit)
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "grade 3" in ei.value.message


def test_kmn_coverage_now_0_120():
    # 53 班扩段：k/m/n 主段落 0~120（旧仅 18~50）；p/r/s 细分段 0~120
    assert (_row(query_fit(10.0, "m6"), "m6")["lower_um"]) == 6    # >6~10 m=+6
    assert (_row(query_fit(18.0, "k6"), "k6")["lower_um"]) == 1    # >10~18 k=+1
    assert (_row(query_fit(120.0, "n6"), "n6")["lower_um"]) == 23  # >80~120
    assert (_row(query_fit(10.0, "r6"), "r6")["lower_um"]) == 19   # >6~10 r=+19
    assert (_row(query_fit(6.0, "s6"), "s6")["lower_um"]) == 19    # >3~6 s=+19
    # 120 以外照旧拒绝
    with pytest.raises(FitQueryError) as ei:
        query_fit(200.0, "n6")
    assert ei.value.code == "NX_FIT_NOT_IN_TABLE"


def test_shaft_letter_beyond_envelope():
    with pytest.raises(FitQueryError) as ei:
        query_fit(25.0, "j6")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "GB/T 1800.1" in ei.value.message


def test_nominal_outside_letter_segments():
    # g 覆盖 0-120；200 显式拒绝
    with pytest.raises(FitQueryError) as ei:
        query_fit(200.0, "g6")
    assert ei.value.code == "NX_FIT_NOT_IN_TABLE"
    assert "120" in ei.value.message


def test_t_u_start_at_24():
    for fit in ("t6", "u6"):
        with pytest.raises(FitQueryError) as ei:
            query_fit(20.0, fit)
        assert ei.value.code == "NX_FIT_NOT_IN_TABLE"
        assert "50" in ei.value.message
    # >24~30 段起可用（24.0 本身属 >18~24 段，仍拒绝——边界含上不含下）
    assert _row(query_fit(24.5, "u6"), "u6")["lower_um"] == 54.0


def test_k_is_grade_banded():
    with pytest.raises(FitQueryError) as ei:
        query_fit(25.0, "k8")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "k4~k7" in ei.value.message
    assert _row(query_fit(25.0, "k4"), "k4")["lower_um"] == 2  # k4 在表


def test_nominal_range():
    for nominal in (0.0, -1.0, 600.0):
        with pytest.raises(FitQueryError) as ei:
            query_fit(nominal, "H7")
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


@pytest.mark.parametrize("fit", ["H7/g", "H70", "g", "H7/g6/k6", "g6/H7",
                                 "IT7/g6", "H7/G6", "", "25H7"])
def test_fit_syntax_rejected(fit):
    with pytest.raises(FitQueryError) as ei:
        query_fit(25.0, fit)
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_message_carries_values_and_authority_note():
    msg = query_fit(25.0, "H7/g6")["message"]
    assert "0.041" in msg and "间隙配合" in msg
    assert "以 NX fit_code 为准" in msg  # 图面权威源显式声明
