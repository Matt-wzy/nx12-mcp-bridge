"""Tests for the embedded GB/T 1800.1 limit-deviation tables (fit_tables).

The pins are textbook-classic values (the most-printed numbers in GB/T
1800 worked examples) guarding the hand-entered table against typos;
the H hole side is additionally reconciled live against NX's own ISO
echo in work/test_shift52b_fit_live_20261121.py. Coverage misses must
raise NX_FIT_NOT_IN_TABLE - guessing is worse than refusing.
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
    ("k6", 15, 2), ("m6", 21, 8), ("n6", 23, 10),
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
    ("k6", 18, 2), ("m6", 25, 9), ("n6", 28, 12),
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
    with pytest.raises(FitQueryError) as ei:
        query_fit(25.0, "K6")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "H, JS" in ei.value.message  # 点名孔侧覆盖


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
