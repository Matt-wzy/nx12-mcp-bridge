"""Tests for the embedded GB/T 1098-2003 / 1099.1-2003 woodruff key
tables (woodruff_tables, nx_query_woodruff's data layer, shift 56).

Pins are the triple-arbitrated table values (archives in
work/tmp_semikey/): the official GB/T 1099.1-2003 standard PDF (key
specs 16/16 vs the keyway rows; b width tolerance one merged 0/-0.025
column; h/D h12 bands arbitrated against the IT12 identity - fixing
inkcad's h=13 -0.25 and D=28 -0.25 transcription slips) + 机械工程师设计
手册 inkcad new05233 (keyway rows with rowspan structure) + 164580
(keyway rows; its R min/max print transposition arbitrated to
min<max). Slot-width zones are DERIVED from GB/T 1800.1 at size b (the
shift-54 machinery) - the 15 printed band values must match the
derivation exactly. The assembly-clearance identity
t2 = (h - t1) + 0.2 (first 7 rows) / + 0.3 (last 9 rows) holds for all
16 rows and pins every t1/t2 pair against transcription typos.
Non-nominal b must raise NX_WOODRUFF_NOT_IN_TABLE - guessing is worse
than refusing.
"""

import pytest

from nx_mcp.woodruff_tables import _ROWS, query_woodruff
from nx_mcp.fit_tables import FitQueryError, it_grade_um


# ---- 16 行全量钉值（防错网）------------------------------------------

_ROWS_PIN = [
    # (b, h, d1, h_flat, d1_flat, t1, t1tol, t2, t2tol, rmin, rmax, smin, smax, htol, d1tol)
    (1.0, 1.4, 4.0, 1.1, 4.0, 1.0, "+0.1/0", 0.6, "+0.1/0", 0.08, 0.16, 0.16, 0.25, 0.10, 0.12),
    (1.5, 2.6, 7.0, 2.1, 7.0, 2.0, "+0.1/0", 0.8, "+0.1/0", 0.08, 0.16, 0.16, 0.25, 0.10, 0.15),
    (2.0, 2.6, 7.0, 2.1, 7.0, 1.8, "+0.1/0", 1.0, "+0.1/0", 0.08, 0.16, 0.16, 0.25, 0.10, 0.15),
    (2.0, 3.7, 10.0, 3.0, 10.0, 2.9, "+0.1/0", 1.0, "+0.1/0", 0.08, 0.16, 0.16, 0.25, 0.12, 0.15),
    (2.5, 3.7, 10.0, 3.0, 10.0, 2.7, "+0.1/0", 1.2, "+0.1/0", 0.08, 0.16, 0.16, 0.25, 0.12, 0.15),
    (3.0, 5.0, 13.0, 4.0, 13.0, 3.8, "+0.2/0", 1.4, "+0.1/0", 0.08, 0.16, 0.16, 0.25, 0.12, 0.18),
    (3.0, 6.5, 16.0, 5.2, 16.0, 5.3, "+0.2/0", 1.4, "+0.1/0", 0.08, 0.16, 0.25, 0.40, 0.15, 0.18),
    (4.0, 6.5, 16.0, 5.2, 16.0, 5.0, "+0.2/0", 1.8, "+0.1/0", 0.16, 0.25, 0.25, 0.40, 0.15, 0.18),
    (4.0, 7.5, 19.0, 6.0, 19.0, 6.0, "+0.2/0", 1.8, "+0.1/0", 0.16, 0.25, 0.25, 0.40, 0.15, 0.21),
    (5.0, 6.5, 16.0, 5.2, 19.0, 4.5, "+0.2/0", 2.3, "+0.1/0", 0.16, 0.25, 0.25, 0.40, 0.15, 0.18),
    (5.0, 7.5, 19.0, 6.0, 19.0, 5.5, "+0.2/0", 2.3, "+0.1/0", 0.16, 0.25, 0.25, 0.40, 0.15, 0.21),
    (5.0, 9.0, 22.0, 7.2, 22.0, 7.0, "+0.3/0", 2.3, "+0.1/0", 0.16, 0.25, 0.25, 0.40, 0.15, 0.21),
    (6.0, 9.0, 22.0, 7.2, 22.0, 6.5, "+0.3/0", 2.8, "+0.1/0", 0.16, 0.25, 0.25, 0.40, 0.15, 0.21),
    (6.0, 10.0, 25.0, 8.0, 25.0, 7.5, "+0.3/0", 2.8, "+0.2/0", 0.25, 0.40, 0.25, 0.40, 0.15, 0.21),
    (8.0, 11.0, 28.0, 8.8, 28.0, 8.0, "+0.3/0", 3.3, "+0.2/0", 0.25, 0.40, 0.40, 0.60, 0.18, 0.21),
    (10.0, 13.0, 32.0, 10.4, 32.0, 10.0, "+0.3/0", 3.3, "+0.2/0", 0.25, 0.40, 0.40, 0.60, 0.18, 0.25),
]


def _row_of(b, d1):
    res = query_woodruff(b)
    return next(e for e in res["rows"] if e["d1_mm"] == d1)


@pytest.mark.parametrize(
    "b,h,d1,hf,df,t1,t1t,t2,t2t,rmin,rmax,smin,smax,htol,d1tol", _ROWS_PIN)
def test_all_16_rows(b, h, d1, hf, df, t1, t1t, t2, t2t, rmin, rmax,
                     smin, smax, htol, d1tol):
    e = _row_of(b, d1)
    assert e["spec_normal"] == "%g×%g×%g" % (b, h, d1)
    assert e["spec_flat"] == "%g×%g×%g" % (b, hf, df)
    assert (e["t1_mm"], e["t1_tol"], e["t2_mm"], e["t2_tol"]) == (
        t1, t1t, t2, t2t)
    assert (e["r_min"], e["r_max"]) == (rmin, rmax)
    assert rmin < rmax  # 164580 印反的 min/max 按逻辑裁决
    assert (e["chamfer_min"], e["chamfer_max"]) == (smin, smax)
    # 键公差（官方 1099.1：b 整列合并 0/-0.025；h/D h12 分档）
    assert e["key_b_tol"] == "0/-0.025"
    assert e["key_h_tol"] == "h12 0/-%.2f" % htol
    assert e["key_d1_tol"] == "h12 0/-%.2f" % d1tol
    assert e["key_mark"] == "GB/T 1099.1 键 %g×%g×%g" % (b, h, d1)


def test_h12_d12_identity_all_rows():
    # 官方扫描 h/D 公差带与 IT12 分档恒等式逐格复核（16+16 格）
    for r in _ROWS_PIN:
        b, h, d1, _hf, _df, *_rest = r[:5]
        htol, d1tol = r[13], r[14]
        assert htol * 1000 == it_grade_um(h, 12), (b, h, htol)
        assert d1tol * 1000 == it_grade_um(d1, 12), (b, d1, d1tol)


def test_assembly_clearance_identity_all_rows():
    # t2 = (h − t1) + 0.2（前 7 行）/ +0.3（后 9 行）全 16 行——
    # 键顶到毂槽底装配间隙，16 个 t1/t2 对的联合防错网
    for i, r in enumerate(_ROWS_PIN):
        b, h, _d1, _hf, _df, t1, _t1t, t2, _t2t = r[:9]
        margin = t2 - (h - t1)
        expect = 0.2 if i < 7 else 0.3
        assert margin == pytest.approx(expect), (
            "row %d (b=%g d1=%g) margin %s != %s" % (i, b, r[2], margin, expect))


def test_width_band_zone_derivation_matches_print():
    # 槽宽五公差带 15 格推导值 == 两源印刷值（b≤3 / 3<b≤6 / 6<b≤10 三段）
    # b≤3 段印刷值（164580/inkcad 行 1 印刷）：N9 -0.004/-0.029、
    # JS9 ±0.0125、P9 -0.006/-0.031、H9 +0.025/0、D10 +0.060/+0.020
    e = _row_of(1.0, 4.0)
    z = e["zone_n9_shaft"]
    assert (z["upper_mm"], z["lower_mm"]) == (-0.004, -0.029)
    z = e["zone_js9_hub"]
    assert (z["upper_mm"], z["lower_mm"]) == (0.0125, -0.0125)
    z = e["zone_p9_shaft"]
    assert (z["upper_mm"], z["lower_mm"]) == (-0.006, -0.031)
    z = e["zone_h9_shaft"]
    assert (z["upper_mm"], z["lower_mm"]) == (0.025, 0.0)
    z = e["zone_d10_hub"]
    assert (z["upper_mm"], z["lower_mm"]) == (0.060, 0.020)
    # 3<b≤6 段印刷值：N9 -0.030、JS9 ±0.015、P9 -0.012/-0.042、
    # H9 +0.030、D10 +0.078/+0.030
    e = _row_of(4.0, 16.0)
    assert (e["zone_n9_shaft"]["lower_mm"],) == (-0.030,)
    assert (e["zone_js9_hub"]["upper_mm"],) == (0.015,)
    assert (e["zone_p9_shaft"]["upper_mm"], e["zone_p9_shaft"]["lower_mm"]) == (
        -0.012, -0.042)
    assert (e["zone_h9_shaft"]["upper_mm"],) == (0.030,)
    assert (e["zone_d10_hub"]["upper_mm"], e["zone_d10_hub"]["lower_mm"]) == (
        0.078, 0.030)
    # 6<b≤10 段印刷值：N9 -0.036、JS9 ±0.018、P9 -0.015/-0.051、
    # H9 +0.036、D10 +0.098/+0.040
    e = _row_of(8.0, 28.0)
    assert (e["zone_n9_shaft"]["lower_mm"],) == (-0.036,)
    assert (e["zone_js9_hub"]["upper_mm"],) == (0.018,)
    assert (e["zone_p9_shaft"]["upper_mm"], e["zone_p9_shaft"]["lower_mm"]) == (
        -0.015, -0.051)
    assert (e["zone_h9_shaft"]["upper_mm"],) == (0.036,)
    assert (e["zone_d10_hub"]["upper_mm"], e["zone_d10_hub"]["lower_mm"]) == (
        0.098, 0.040)


def test_same_width_rows_all_returned():
    # 同宽多行一次全回：b=2/3/4/6 各 2 行、b=5 三行、b=1/1.5/2.5/8/10 单行
    expect = {1.0: 1, 1.5: 1, 2.0: 2, 2.5: 1, 3.0: 2, 4.0: 2, 5.0: 3,
              6.0: 2, 8.0: 1, 10.0: 1}
    assert len(_ROWS) == 16
    for b, n in expect.items():
        res = query_woodruff(b)
        assert len(res["rows"]) == n, (b, n)
        assert all(e["b_mm"] == b for e in res["rows"])
    assert res["b_list"][0] == 1.0 and res["b_list"][-1] == 10.0


def test_5x65x16_flat_d1_is_19():
    # 平底型直径可与普通型不同（5×6.5×16 普通型 vs 5×5.2×19 平底型，
    # 两源行名一致）
    e = _row_of(5.0, 16.0)
    assert e["spec_flat"] == "5×5.2×19"
    assert e["d1_flat_mm"] == 19.0


def test_t2_band_structure_pinned():
    # t2 分档按两源印刷结构钉死：前 13 行 +0.1、后 3 行 +0.2
    # （t2=2.8 两档均出现——照录不"修"）
    bands = [("6×9×22", "+0.1/0"), ("6×10×25", "+0.2/0"),
             ("8×11×28", "+0.2/0"), ("10×13×32", "+0.2/0")]
    for spec, tol in bands:
        b = float(spec.split("×")[0])
        d1 = float(spec.split("×")[2])
        e = _row_of(b, d1)
        assert e["t2_tol"] == tol, (spec, e["t2_tol"])


# ---- 负例（覆盖外绝不硬造）-------------------------------------------

def test_not_in_table_between_nominals():
    with pytest.raises(FitQueryError) as ei:
        query_woodruff(3.5)
    assert ei.value.code == "NX_WOODRUFF_NOT_IN_TABLE"
    assert "1|1.5|2|2.5|3|4|5|6|8|10" in ei.value.message
    assert "shaft-diameter column" in ei.value.message  # 2003 版已取消轴径列


def test_not_in_table_above_envelope():
    with pytest.raises(FitQueryError) as ei:
        query_woodruff(12.0)
    assert ei.value.code == "NX_WOODRUFF_NOT_IN_TABLE"


def test_bad_b():
    for bad in (0.0, -2.0):
        with pytest.raises(FitQueryError) as ei:
            query_woodruff(bad)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window_not_fuzzy():
    # 1e-6 窗口只吃浮点噪声，绝不 fuzzy（家族同款纪律）
    res = query_woodruff(1.5 + 5e-7)
    assert [e["b_mm"] for e in res["rows"]] == [1.5]  # 命中 1.5 行
    with pytest.raises(FitQueryError):
        query_woodruff(1.5 + 1e-4)
