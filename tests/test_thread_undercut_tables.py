"""Tests for the embedded GB/T 3-1997 thread run-out/undercut tables
(thread_undercut_tables, nx_query_thread_undercut's data layer,
shift 57).

Pins are the triple-arbitrated table values: the official GB/T 3-1997
standard scan (work/tmp_threadrelief/shguqiao_1050.pdf, 5 pages
page-by-page inspected; disputed cells pinned by 600dpi pixel crops)
+ 164580 detail_148/info_369512 HTML + finesz GB3.php HTML. Arbitrated
defects (pinned here so they don't get "fixed" back):
- 表1 P=1.75 收尾 x 一般: BOTH HTML sources print 1.3 (shared
  transcription chain) - the official scan pins **4.3** (600dpi +
  the ≈2.5P reference 4.375; neighbouring rows 1.5/2/2.5 agree in all
  three). Two HTML sources agreeing is NOT correctness.
- 表2 P=5.5 g2 max = 17.5 (all three sources agree) breaks the ≈3P
  identity (3*5.5=16.5) - the standard's own quirk, transcribed as
  printed (do NOT "fix" it to 16.5).
- 表4's Dg merged-cell spans (D+0.3 across P=0.5~0.8, D+0.5 across
  P=1~6) are pinned by the official scan's rowspan structure + 164580's
  rowspan attrs (rs5/rs13); finesz's flattened parse loses them.
Band values for dg/Dg are DERIVED from GB/T 1800.1 via fit_tables
(h13/h12 selection by the thread nominal, IT segment at the resolved
diameter) - never transcribed.
Coverage outside the nominal pitch series raises
NX_THREAD_UNDERCUT_NOT_IN_TABLE - guessing is worse than refusing.
"""

import pytest

from nx_mcp.thread_undercut_tables import (
    _T1_ROWS,
    _T2_ROWS,
    _T3_ROWS,
    _T4_ROWS,
    query_thread_undercut,
)
from nx_mcp.fit_tables import FitQueryError, it_grade_um


def _ext(pitch, nominal=0.0):
    return query_thread_undercut(pitch, "external", nominal)


def _int_(pitch, nominal=0.0):
    return query_thread_undercut(pitch, "internal", nominal)


# ---- 表1：外螺纹收尾/肩距 24 行全量钉值 ---------------------------------

_T1_PIN = [
    # (P, x一般, x短, a一般, a长, a短)
    (0.2, 0.5, 0.25, 0.6, 0.8, 0.4),
    (0.25, 0.6, 0.3, 0.75, 1.0, 0.5),
    (0.3, 0.75, 0.4, 0.9, 1.2, 0.6),
    (0.35, 0.9, 0.45, 1.05, 1.4, 0.7),
    (0.4, 1.0, 0.5, 1.2, 1.6, 0.8),
    (0.45, 1.1, 0.6, 1.35, 1.8, 0.9),
    (0.5, 1.25, 0.7, 1.5, 2.0, 1.0),
    (0.6, 1.5, 0.75, 1.8, 2.4, 1.2),
    (0.7, 1.75, 0.9, 2.1, 2.8, 1.4),
    (0.75, 1.9, 1.0, 2.25, 3.0, 1.5),
    (0.8, 2.0, 1.0, 2.4, 3.2, 1.6),
    (1.0, 2.5, 1.25, 3.0, 4.0, 2.0),
    (1.25, 3.2, 1.6, 4.0, 5.0, 2.5),
    (1.5, 3.8, 1.9, 4.5, 6.0, 3.0),
    (1.75, 4.3, 2.2, 5.3, 7.0, 3.5),   # ⚠ 勘误行：官方 4.3，两 HTML 印 1.3
    (2.0, 5.0, 2.5, 6.0, 8.0, 4.0),
    (2.5, 6.3, 3.2, 7.5, 10.0, 5.0),
    (3.0, 7.5, 3.8, 9.0, 12.0, 6.0),
    (3.5, 9.0, 4.5, 10.5, 14.0, 7.0),
    (4.0, 10.0, 5.0, 12.0, 16.0, 8.0),
    (4.5, 11.0, 5.5, 13.5, 18.0, 9.0),
    (5.0, 12.5, 6.3, 15.0, 20.0, 10.0),
    (5.5, 14.0, 7.0, 16.5, 22.0, 11.0),
    (6.0, 15.0, 7.5, 18.0, 24.0, 12.0),
]


@pytest.mark.parametrize("p,xg,xs,ag,al,ast", _T1_PIN)
def test_t1_all_rows(p, xg, xs, ag, al, ast):
    res = _ext(p)
    run = res["runout"]
    assert (run["x_general_mm"], run["x_short_mm"],
            run["a_general_mm"], run["a_long_mm"],
            run["a_short_mm"]) == (xg, xs, ag, al, ast)


def test_t1_row_count_and_identities():
    # 24 行 + 参考值恒等式防错网：a 长的=4P 与 a 短的=2P 逐行精确（标准
    # 参考值行印 =4P/=2P）；x/a 的"≈"列按 ±0.3 容差——标准自身舍入最大
    # ±0.25（x 一般 P=3.5 印 9 vs 2.5P=8.75、a 一般 P=1.25 印 4 vs 3P=3.75），
    # 转录错（如 1.3 vs 4.3 差 3.0）仍远超容差会被抓
    assert len(_T1_ROWS) == 24
    for p, xg, xs, ag, al, ast in _T1_ROWS:
        assert al == pytest.approx(4 * p, abs=1e-9)
        assert ast == pytest.approx(2 * p, abs=1e-9)
        assert xg == pytest.approx(2.5 * p, abs=0.3)
        assert xs == pytest.approx(1.25 * p, abs=0.3)
        assert ag == pytest.approx(3 * p, abs=0.3)


def test_t1_p175_erratum_pinned():
    # 官方扫描 600dpi 钉死 4.3（≈2.5P=4.375 自洽）；两个 HTML 源共享
    # 同一转录链均印 1.3——一致≠正确，勘误行钉死防"修"回
    res = _ext(1.75)
    assert res["runout"]["x_general_mm"] == 4.3
    assert res["runout"]["x_short_mm"] == 2.2


# ---- 表2：外螺纹退刀槽 23 行全量钉值 ------------------------------------

_T2_PIN = [
    # (P, g2max, g1min, dg_offset, r)
    (0.25, 0.75, 0.4, 0.4, 0.12),
    (0.3, 0.9, 0.5, 0.5, 0.16),
    (0.35, 1.05, 0.6, 0.6, 0.16),
    (0.4, 1.2, 0.6, 0.7, 0.2),
    (0.45, 1.35, 0.7, 0.7, 0.2),
    (0.5, 1.5, 0.8, 0.8, 0.2),
    (0.6, 1.8, 0.9, 1.0, 0.4),
    (0.7, 2.1, 1.1, 1.1, 0.4),
    (0.75, 2.25, 1.2, 1.2, 0.4),
    (0.8, 2.4, 1.3, 1.3, 0.4),
    (1.0, 3.0, 1.6, 1.6, 0.6),
    (1.25, 3.75, 2.0, 2.0, 0.6),
    (1.5, 4.5, 2.5, 2.3, 0.8),
    (1.75, 5.25, 3.0, 2.6, 1.0),
    (2.0, 6.0, 3.4, 3.0, 1.0),
    (2.5, 7.5, 4.4, 3.6, 1.2),
    (3.0, 9.0, 5.2, 4.4, 1.6),
    (3.5, 10.5, 6.2, 5.0, 1.6),
    (4.0, 12.0, 7.0, 5.7, 2.0),
    (4.5, 13.5, 8.0, 6.4, 2.5),
    (5.0, 15.0, 9.0, 7.0, 2.5),
    (5.5, 17.5, 11.0, 7.7, 3.2),   # ⚠ quirk 行：g2 破 ≈3P（16.5），照录
    (6.0, 18.0, 11.0, 8.3, 3.2),
]


@pytest.mark.parametrize("p,g2,g1,dgo,r", _T2_PIN)
def test_t2_all_rows(p, g2, g1, dgo, r):
    res = _ext(p)
    u = res["undercut"]
    assert u is not None
    assert (u["g2_max_mm"], u["g1_min_mm"],
            u["dg_offset_mm"], u["r_mm"]) == (g2, g1, dgo, r)
    assert u["dg_expr"] == "d-%s" % ("%g" % dgo)


def test_t2_row_count_and_identities():
    # 23 行 + g2≈3P 恒等式：全行精确，唯 P=5.5 quirk 行印 17.5（三源
    # 一致的标准自身 quirk，防"修"回 16.5）
    assert len(_T2_ROWS) == 23
    for p, g2, g1, dgo, r in _T2_ROWS:
        if p == 5.5:
            assert g2 == 17.5
        else:
            assert g2 == pytest.approx(3 * p, abs=1e-9), p
        assert g1 > 0 and dgo > 0 and r > 0


def test_t2_p55_quirk_pinned():
    res = _ext(5.5)
    assert res["undercut"]["g2_max_mm"] == 17.5
    assert res["undercut"]["dg_expr"] == "d-7.7"


def test_t2_starts_at_p025():
    # 表2 自 P=0.25 起：P=0.2 收尾/肩距照回、退刀槽置空点名（不硬造）
    res = _ext(0.2)
    assert res["runout"]["x_general_mm"] == 0.5
    assert res["undercut"] is None
    assert any("表2" in n and "0.25" in n for n in res["notes"])
    assert "无表2 行" in res["message"]


# ---- 表3：内螺纹收尾/肩距 24 行全量钉值 ---------------------------------

_T3_PIN = [
    # (P, X一般, X短, A一般, A长)
    (0.2, 0.8, 0.4, 1.2, 1.6),
    (0.25, 1.0, 0.5, 1.5, 2.0),
    (0.3, 1.2, 0.6, 1.8, 2.4),
    (0.35, 1.4, 0.7, 2.2, 2.8),
    (0.4, 1.6, 0.8, 2.5, 3.2),
    (0.45, 1.8, 0.9, 2.8, 3.6),
    (0.5, 2.0, 1.0, 3.0, 4.0),
    (0.6, 2.4, 1.2, 3.2, 4.8),
    (0.7, 2.8, 1.4, 3.5, 5.6),
    (0.75, 3.0, 1.5, 3.8, 6.0),
    (0.8, 3.2, 1.6, 4.0, 6.4),
    (1.0, 4.0, 2.0, 5.0, 8.0),
    (1.25, 5.0, 2.5, 6.0, 10.0),
    (1.5, 6.0, 3.0, 7.0, 12.0),
    (1.75, 7.0, 3.5, 9.0, 14.0),
    (2.0, 8.0, 4.0, 10.0, 16.0),
    (2.5, 10.0, 5.0, 12.0, 18.0),
    (3.0, 12.0, 6.0, 14.0, 22.0),
    (3.5, 14.0, 7.0, 16.0, 24.0),
    (4.0, 16.0, 8.0, 18.0, 26.0),
    (4.5, 18.0, 9.0, 21.0, 29.0),
    (5.0, 20.0, 10.0, 23.0, 32.0),
    (5.5, 22.0, 11.0, 25.0, 35.0),
    (6.0, 24.0, 12.0, 28.0, 38.0),
]


@pytest.mark.parametrize("p,xg,xs,ag,al", _T3_PIN)
def test_t3_all_rows(p, xg, xs, ag, al):
    res = _int_(p)
    run = res["runout"]
    assert (run["x_general_mm"], run["x_short_mm"],
            run["a_general_mm"], run["a_long_mm"]) == (xg, xs, ag, al)
    # 内螺纹表3 无"短的"肩距列——恒 0（center_hole 列名不摊平同款纪律）
    assert run["a_short_mm"] == 0.0


def test_t3_row_count_and_identities():
    # 24 行 + 参考值恒等式：X 一般=4P / 短的=2P 逐行精确（参考值行印
    # =4P/=2P）。肩距 A 的参考值"≈6~5P/≈8~6.5P"只在小螺距段成立（P=6
    # 印 28 vs 5P=30 偏 −2——参考行是松指引不是恒等式），改用结构性
    # 恒等式：两列均严格递增且 长的 > 一般 > 0
    assert len(_T3_ROWS) == 24
    prev_a = prev_al = 0.0
    for p, xg, xs, ag, al in _T3_ROWS:
        assert xg == pytest.approx(4 * p, abs=1e-9)
        assert xs == pytest.approx(2 * p, abs=1e-9)
        assert ag > prev_a and al > prev_al
        assert al > ag > 0
        prev_a, prev_al = ag, al


# ---- 表4：内螺纹退刀槽 18 行全量钉值 ------------------------------------

_T4_PIN = [
    # (P, G1一般, G1短, Dg_offset, R)
    (0.5, 2.0, 1.0, 0.3, 0.2),
    (0.6, 2.4, 1.2, 0.3, 0.3),
    (0.7, 2.8, 1.4, 0.3, 0.4),
    (0.75, 3.0, 1.5, 0.3, 0.4),
    (0.8, 3.2, 1.6, 0.3, 0.4),
    (1.0, 4.0, 2.0, 0.5, 0.5),
    (1.25, 5.0, 2.5, 0.5, 0.6),
    (1.5, 6.0, 3.0, 0.5, 0.8),
    (1.75, 7.0, 3.5, 0.5, 0.9),
    (2.0, 8.0, 4.0, 0.5, 1.0),
    (2.5, 10.0, 5.0, 0.5, 1.2),
    (3.0, 12.0, 6.0, 0.5, 1.5),
    (3.5, 14.0, 7.0, 0.5, 1.8),
    (4.0, 16.0, 8.0, 0.5, 2.0),
    (4.5, 18.0, 9.0, 0.5, 2.2),
    (5.0, 20.0, 10.0, 0.5, 2.5),
    (5.5, 22.0, 11.0, 0.5, 2.8),
    (6.0, 24.0, 12.0, 0.5, 3.0),
]


@pytest.mark.parametrize("p,g1g,g1s,dgo,r", _T4_PIN)
def test_t4_all_rows(p, g1g, g1s, dgo, r):
    res = _int_(p)
    u = res["undercut"]
    assert u is not None
    assert (u["G1_general_mm"], u["G1_short_mm"],
            u["Dg_offset_mm"], u["R_mm"]) == (g1g, g1s, dgo, r)
    assert u["Dg_expr"] == "D+%s" % ("%g" % dgo)


def test_t4_row_count_and_identities():
    # 18 行 + 恒等式：G1 一般=4P / 短的=2P 逐行精确（参考值行印 =4P/=2P）；
    # R≈0.5P（标准自身舍入最大 ±0.05，容差 ±0.06）；Dg 跨行结构钉死——
    # P≤0.8 段全 0.3、P≥1 段全 0.5（官方扫描跨行结构 + 164580 rs5/rs13
    # rowspan 双证，finesz 扁平化解析丢跨行归属不采信）
    assert len(_T4_ROWS) == 18
    for p, g1g, g1s, dgo, r in _T4_ROWS:
        assert g1g == pytest.approx(4 * p, abs=1e-9)
        assert g1s == pytest.approx(2 * p, abs=1e-9)
        assert r == pytest.approx(0.5 * p, abs=0.06)
        assert dgo == (0.3 if p <= 0.8 else 0.5), p


def test_t4_starts_at_p05():
    # 表4 自 P=0.5 起：P=0.4（含 0.2~0.45 全段）收尾/肩距照回、退刀槽
    # 置空点名
    res = _int_(0.4)
    assert res["runout"]["x_general_mm"] == 1.6
    assert res["undercut"] is None
    assert any("表4" in n and "0.5" in n for n in res["notes"])


# ---- resolved：dg/Dg 公差带（推导值，fit_tables 同源）--------------------

def test_resolved_external_h13():
    # M30×2：dg=27，d>3 → h13，IT13@27(>18~30 段)=330μm → 0/-330
    res = _ext(2.0, 30.0)
    rv = res["resolved"]
    assert rv["diameter_mm"] == 27.0
    assert rv["tol_code"] == "h13"
    assert (rv["es_um"], rv["ei_um"]) == (0.0, -330.0)
    assert (rv["upper_mm"], rv["lower_mm"]) == (27.0, 26.67)
    assert rv["segment"] == ">18~30"
    # 推导值与 it_grade_um 直查一致（同包单一真源自检）
    assert rv["ei_um"] == -it_grade_um(27.0, 13)


def test_resolved_external_h12_boundary():
    # h12/h13 选档按螺纹公称直径 d（标准注2）：d≤3 → h12（含 3 本身）
    res = _ext(0.5, 3.0)
    rv = res["resolved"]
    assert rv["diameter_mm"] == 2.2
    assert rv["tol_code"] == "h12"
    assert rv["ei_um"] == -it_grade_um(2.2, 12)   # (0,3] 段 IT12=100μm
    assert rv["lower_mm"] == pytest.approx(2.1, abs=1e-9)
    # d=3.5 → h13
    res2 = _ext(0.5, 3.5)
    assert res2["resolved"]["tol_code"] == "h13"


def test_resolved_internal_h13():
    # M20×2 螺母：Dg=20.5，H13 → +330/0（EI=0）
    res = _int_(2.0, 20.0)
    rv = res["resolved"]
    assert rv["diameter_mm"] == 20.5
    assert rv["tol_code"] == "H13"
    assert (rv["es_um"], rv["ei_um"]) == (330.0, 0.0)
    assert (rv["upper_mm"], rv["lower_mm"]) == (20.83, 20.5)
    assert rv["ei_um"] == 0.0


def test_resolved_internal_dg_offset_band():
    # Dg 跨行结构经 resolved 通路再证：P=0.75 → D+0.3；P=1 → D+0.5
    r1 = _int_(0.75, 10.0)["resolved"]
    assert r1["diameter_mm"] == 10.3
    r2 = _int_(1.0, 10.0)["resolved"]
    assert r2["diameter_mm"] == 10.5


def test_pitch_only_query_skips_resolution():
    # nominal 缺省 0 → 不解析直径（resolved None），消息无 nominal 段
    res = _ext(2.0)
    assert res["resolved"] is None
    assert res["nominal"] == 0.0
    assert "nominal=" not in res["message"]


# ---- 窗口纪律与负例 ------------------------------------------------------

def test_1e6_window_not_fuzzy():
    # 1e-6 窗口只吃浮点噪声：2.0000001 命中，2.001 拒绝
    assert _ext(2.0000001)["query_pitch"] == pytest.approx(2.0)
    with pytest.raises(FitQueryError) as ei:
        _ext(2.001)
    assert ei.value.code == "NX_THREAD_UNDERCUT_NOT_IN_TABLE"


def test_not_in_table_names_series():
    with pytest.raises(FitQueryError) as ei:
        _ext(1.1)
    assert ei.value.code == "NX_THREAD_UNDERCUT_NOT_IN_TABLE"
    # 消息点名系列（含边界值与螺距全系列）
    assert "0.2" in ei.value.message and "6" in ei.value.message

    with pytest.raises(FitQueryError) as ei2:
        _int_(7.0)
    assert ei2.value.code == "NX_THREAD_UNDERCUT_NOT_IN_TABLE"


def test_bad_params_negative():
    # side 非法：点名 external/internal 两合法值
    with pytest.raises(FitQueryError) as e1:
        query_thread_undercut(2.0, "foo")
    assert e1.value.code == "NX_BAD_TOOL_PARAMS"
    assert "external" in e1.value.message and "internal" in e1.value.message
    # pitch<=0
    with pytest.raises(FitQueryError) as e2:
        _ext(0.0)
    assert e2.value.code == "NX_BAD_TOOL_PARAMS"
    with pytest.raises(FitQueryError) as e3:
        _ext(-1.0)
    assert e3.value.code == "NX_BAD_TOOL_PARAMS"
    # nominal 超出 IT 表 0~500 包络（显式拒绝不硬造）
    with pytest.raises(FitQueryError) as e4:
        _ext(2.0, 600.0)
    assert e4.value.code == "NX_BAD_TOOL_PARAMS"
    assert "0~500" in e4.value.message
    # nominal<0
    with pytest.raises(FitQueryError) as e5:
        _ext(2.0, -5.0)
    assert e5.value.code == "NX_BAD_TOOL_PARAMS"


def test_message_and_notes_content():
    res = _ext(2.0, 30.0)
    assert res["side"] == "external" and res["side_cn"] == "外螺纹"
    assert "GB/T 3-1997" in res["message"]
    assert "g2 max=6" in res["message"] and "g1 min=3.4" in res["message"]
    assert "α 不应小于 30°" in "".join(res["notes"])
    assert "h13" in "".join(res["notes"])
    # 内螺纹消息与倒角条款
    res2 = _int_(2.0, 20.0)
    assert res2["side_cn"] == "内螺纹"
    assert "D+0.5" in res2["message"]
    assert "120°" in "".join(res2["notes"])
    assert "H13" in "".join(res2["notes"])


def test_coverage_text():
    for res in (_ext(1.0), _int_(1.0)):
        assert "GB/T 3-1997" in res["coverage"]
        assert "h13" in res["coverage"] and "H13" in res["coverage"]
