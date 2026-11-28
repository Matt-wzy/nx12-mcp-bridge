"""Tests for the embedded GB/T 6078 centre-drill tables
(center_drill_tables, nx_query_center_drill's data layer, shift 64).

Pins are arbitrated against the THREE 1998 part originals (official
scans in work/tmp_cdrill/, 400dpi-readable): GB/T 6078.1-1998 表1
(A 型 14 rows), 6078.2-1998 表1 (B 型 11 rows), 6078.3-1998 表1 (R 型
11 rows). The current edition is GB/T 6078-2016 (openstd-confirmed
replacement of the 1998 four parts) but its full text is not publicly
readable (adopted-standard copyright wall on openstd), so continuity
is evidenced instead of assumed:
- DIN 333-1986-04 original (Form R/A/B; the GB parts state they are
  modelled on ISO 2541-1972 / ISO 866-1975 / ISO 2540-1973 which DIN
  reproduces): every shared R and A row matches cell-for-cell,
  including the ±2/±3 overall-length grouping and the l2 upper-tol
  groups. GB-only A rows 0.50/0.63/0.80 (bracketed) and the DIN-only
  d=12.5 row are series differences, kept as-is (GB wins).
- HMCT Group (哈量) current catalog sheet (MISUMI HLJ1_01_C p8,
  self-declared to ISO + GB): A/B 型 11 rows each match, including
  the non-R10 B shank jumps 11.2/14.0.
- mmsonline TITEX K1113TIN table: A 型 d/d1/L for 1.00~5.00 matches.

Structural identities locking the pins (against already-shipped,
double-sourced shift-55 data): B d2 == GB/T 145 A 型 D column row by
row; R r range == GB/T 145 R 型 r columns row by row; A l1 == B l1 on
shared d with identical tolerance groups; R r_min(n+1)==r_max(n)
chain. Cutting table (GB/T 6078.4-1998 表2): depth A==R row by row,
depth B > depth A on shared rows, and the R feed column's
non-monotonic dip 0.09 -> 0.08 at d=4.00 is pinned so a future
"monotonic fix" cannot corrupt the original.

nominal d is exact (1e-6 window, never fuzzy).
"""

import pytest

from nx_mcp.center_drill_tables import (
    _ALL_D,
    _CUTTING_ROWS,
    _TYPE_A_ROWS,
    _TYPE_B_ROWS,
    _TYPE_R_ROWS,
    query_center_drill,
)
from nx_mcp.center_hole_tables import _TYPE_A as HOLE_A
from nx_mcp.center_hole_tables import _TYPE_R as HOLE_R
from nx_mcp.fit_tables import FitQueryError


# ---- 全量钉值（A 14 + B 11 + R 11，官方原件三件逐格转录）----------------

_A_PIN = [
    # (d, d1, l, ±, l1, l1上偏, bracketed)
    (0.50, 3.15, 31.5, "±2", 0.8, "+0.2/0", True),
    (0.63, 3.15, 31.5, "±2", 0.9, "+0.3/0", True),
    (0.80, 3.15, 31.5, "±2", 1.1, "+0.4/0", True),
    (1.00, 3.15, 31.5, "±2", 1.3, "+0.6/0", False),
    (1.25, 3.15, 31.5, "±2", 1.6, "+0.6/0", True),
    (1.60, 4.0, 35.5, "±2", 2.0, "+0.8/0", False),
    (2.00, 5.0, 40.0, "±2", 2.5, "+0.8/0", False),
    (2.50, 6.3, 45.0, "±2", 3.1, "+1/0", False),
    (3.15, 8.0, 50.0, "±2", 3.9, "+1/0", False),
    (4.00, 10.0, 56.0, "±3", 5.0, "+1.2/0", False),
    (5.00, 12.5, 63.0, "±3", 6.3, "+1.2/0", True),
    (6.30, 16.0, 71.0, "±3", 8.0, "+1.2/0", False),
    (8.00, 20.0, 80.0, "±3", 10.1, "+1.4/0", True),
    (10.00, 25.0, 100.0, "±3", 12.8, "+1.4/0", False),
]

_B_PIN = [
    # (d, d1, d2, l, ±, l1, l1上偏, bracketed)
    (1.00, 4.0, 2.12, 35.5, "±2", 1.3, "+0.6/0", False),
    (1.25, 5.0, 2.65, 40.0, "±2", 1.6, "+0.6/0", True),
    (1.60, 6.3, 3.35, 45.0, "±2", 2.0, "+0.8/0", False),
    (2.00, 8.0, 4.25, 50.0, "±2", 2.5, "+0.8/0", False),
    (2.50, 10.0, 5.30, 56.0, "±3", 3.1, "+1/0", False),
    (3.15, 11.2, 6.70, 60.0, "±3", 3.9, "+1/0", False),
    (4.00, 14.0, 8.50, 67.0, "±3", 5.0, "+1.2/0", False),
    (5.00, 18.0, 10.60, 75.0, "±3", 6.3, "+1.2/0", True),
    (6.30, 20.0, 13.20, 80.0, "±3", 8.0, "+1.2/0", False),
    (8.00, 25.0, 17.00, 100.0, "±3", 10.1, "+1.4/0", True),
    (10.00, 31.5, 21.20, 125.0, "±3", 12.8, "+1.4/0", False),
]

_R_PIN = [
    # (d, d1, l, ±, l1, r_max, r_min, bracketed)
    (1.00, 3.15, 31.5, "±2", 3.0, 3.15, 2.5, False),
    (1.25, 3.15, 31.5, "±2", 3.35, 4.0, 3.15, True),
    (1.60, 4.0, 35.5, "±2", 4.25, 5.0, 4.0, False),
    (2.00, 5.0, 40.0, "±2", 5.3, 6.3, 5.0, False),
    (2.50, 6.3, 45.0, "±2", 6.7, 8.0, 6.3, False),
    (3.15, 8.0, 50.0, "±2", 8.5, 10.0, 8.0, False),
    (4.00, 10.0, 56.0, "±3", 10.6, 12.5, 10.0, False),
    (5.00, 12.5, 63.0, "±3", 13.2, 16.0, 12.5, True),
    (6.30, 16.0, 71.0, "±3", 17.0, 20.0, 16.0, False),
    (8.00, 20.0, 80.0, "±3", 21.2, 25.0, 20.0, True),
    (10.00, 25.0, 100.0, "±3", 26.5, 31.5, 25.0, False),
]


@pytest.mark.parametrize("d,d1,ln,ltol,l1,l1tol,br", _A_PIN)
def test_a_rows(d, d1, ln, ltol, l1, l1tol, br):
    res = query_center_drill(d, "A")
    assert res["kind"] == "A" and res["kind_cn"] == "不带护锥（A 型）"
    assert res["d_mm"] == d
    assert res["shank_dia_mm"] == d1
    assert res["overall_len_mm"] == ln and res["overall_len_tol"] == ltol
    assert res["point_len_mm"] == l1 and res["point_len_tol"] == l1tol
    assert res["bracketed"] is br
    assert res["d2_mm"] is None and res["r_max_mm"] is None
    assert res["marking"] == "中心钻 A%s/%s" % (
        ("%g" % d), ("%g" % d1))


@pytest.mark.parametrize("d,d1,d2,ln,ltol,l1,l1tol,br", _B_PIN)
def test_b_rows(d, d1, d2, ln, ltol, l1, l1tol, br):
    res = query_center_drill(d, "B")
    assert res["kind"] == "B"
    assert res["d_mm"] == d
    assert res["shank_dia_mm"] == d1
    assert res["d2_mm"] == d2
    assert res["overall_len_mm"] == ln and res["overall_len_tol"] == ltol
    assert res["point_len_mm"] == l1 and res["point_len_tol"] == l1tol
    assert res["bracketed"] is br
    assert res["r_max_mm"] is None
    assert res["marking"] == "中心钻 B%s/%s" % (
        ("%g" % d), ("%g" % d1))


@pytest.mark.parametrize("d,d1,ln,ltol,l1,rmax,rmin,br", _R_PIN)
def test_r_rows(d, d1, ln, ltol, l1, rmax, rmin, br):
    res = query_center_drill(d, "R")
    assert res["kind"] == "R" and res["kind_cn"] == "弧形（R 型）"
    assert res["d_mm"] == d
    assert res["shank_dia_mm"] == d1
    assert res["overall_len_mm"] == ln and res["overall_len_tol"] == ltol
    assert res["point_len_mm"] == l1
    assert res["point_len_tol"] is None   # R 型 l1 无偏差列
    assert res["r_max_mm"] == rmax and res["r_min_mm"] == rmin
    assert res["bracketed"] is br
    assert res["d2_mm"] is None


def test_default_kind_and_case():
    # 缺省 A 型；大小写/空格不敏感
    assert query_center_drill(2.5)["kind"] == "A"
    assert query_center_drill(2.5, "a")["shank_dia_mm"] == 6.3
    assert query_center_drill(2.5, " r ")["kind"] == "R"


# ---- 结构恒等式（防错网：跨标准互证 + 段结构钉死）------------------------

def test_b_d2_matches_hole_table_a_d():
    # B 型中心钻 d2 列 == GB/T 145 A 型中心孔 D 列逐行（55 班孔表双源
    # 数据的免费仲裁者——两标准任何漂移都会在此炸）
    hole_d2d = {row[0]: row[1] for row in HOLE_A}
    assert len(_TYPE_B_ROWS) == 11
    for d, _d1, d2, *_ in _TYPE_B_ROWS:
        assert hole_d2d[d] == d2, (d, d2)


def test_r_range_matches_hole_table_r():
    # R 型中心钻 r 范围 == GB/T 145 R 型中心孔表 r 列逐行
    hole_r = {row[0]: (row[3], row[4]) for row in HOLE_R}
    assert len(_TYPE_R_ROWS) == 11
    for d, *_rest in _TYPE_R_ROWS:
        drill = query_center_drill(d, "R")
        assert hole_r[d] == (drill["r_max_mm"], drill["r_min_mm"]), d


def test_r_range_chain_linked():
    # r_min(n+1) == r_max(n) 首尾相接（弧半径连续系列）
    rows = _TYPE_R_ROWS
    for prev, cur in zip(rows, rows[1:]):
        assert cur[6] == prev[5], (prev[0], cur[0])


def test_a_b_point_len_share_values_and_groups():
    # A/B 两型 l1 列共享 d 逐行同值同上偏组（两型刃部同构）
    a = {r[0]: (r[4], r[5]) for r in _TYPE_A_ROWS}
    for d, _d1, _d2, _l, _lt, l1, l1up, _br in _TYPE_B_ROWS:
        assert a[d] == (l1, l1up), d


def test_overall_len_tol_boundaries():
    # ±2/±3 分段：A/R 分界在 3.15/4.00 行之间，B 在 2.00/2.50 行之间
    for rows, tol_idx, boundary in (
            (_TYPE_A_ROWS, 3, 3.15), (_TYPE_R_ROWS, 3, 3.15),
            (_TYPE_B_ROWS, 4, 2.00)):
        for r in rows:
            want = 2.0 if r[0] <= boundary else 3.0
            assert r[tol_idx] == want, (rows[0], r[0])
    # 段内一致、段间单调不减（全长随 d 增）
    for rows in (_TYPE_A_ROWS, _TYPE_B_ROWS, _TYPE_R_ROWS):
        ls = [r[2] for r in rows]
        assert all(a <= b for a, b in zip(ls, ls[1:]))


def test_l1_tol_groups_structure():
    # l1 上偏分组 A/B 同构且按值唯一（同 l1 值同偏差）
    from nx_mcp.center_drill_tables import _L1_TOL_GROUPS
    for rows, l1_idx, up_idx in ((_TYPE_A_ROWS, 4, 5),
                                 (_TYPE_B_ROWS, 5, 6)):
        for r in rows:
            assert _L1_TOL_GROUPS[r[l1_idx]] == r[up_idx], r[0]
    # 单调不减
    ups = [u for _, u in sorted(_L1_TOL_GROUPS.items())]
    assert all(a <= b for a, b in zip(ups, ups[1:]))


def test_gb_series_edges():
    # 系列边界：GB 三型止于 10.00（DIN 的 12.5 行不采）；A 型独有
    # 括号小规格行 0.50/0.63/0.80
    assert max(r[0] for r in _TYPE_A_ROWS) == 10.0
    assert max(r[0] for r in _TYPE_B_ROWS) == 10.0
    assert max(r[0] for r in _TYPE_R_ROWS) == 10.0
    assert [r[0] for r in _TYPE_A_ROWS[:3]] == [0.50, 0.63, 0.80]
    assert all(r[6] for r in _TYPE_A_ROWS[:3])
    assert min(r[0] for r in _TYPE_B_ROWS) == 1.0
    assert min(r[0] for r in _TYPE_R_ROWS) == 1.0
    assert len(_TYPE_A_ROWS) == 14


def test_b_shank_non_r10_jumps_pinned():
    # B 型柄径 3.15→11.2、4.00→14.0 系护锥结构跳档（非 R10 连续，
    # 防将来"修"成 12.5/16.0——哈量样本同值）
    d1 = {r[0]: r[1] for r in _TYPE_B_ROWS}
    assert d1[3.15] == 11.2 and d1[4.00] == 14.0
    assert d1[1.0] == 4.0 and d1[2.5] == 10.0 and d1[10.0] == 31.5


# ---- 切削规范（GB/T 6078.4-1998 表2，官方原件）---------------------------

def test_cutting_depth_a_equals_r():
    # 钻削深度 A==R 列逐行（共享行）；B 列共享行一律更深；
    # d<1 三行 R/B 印"—"（该型无此规格）
    for d, (_fab, _fr, da, db, dr) in _CUTTING_ROWS.items():
        if dr is None:
            assert d < 1.0 and db is None, d
            continue
        assert da == dr, d
        assert db > da, d


def test_cutting_feed_groups_pinned():
    # 进给量：d≤2.00 手动（None）；A/B 列 0.03x2 / 0.04 / 0.06 / 0.08x3
    # ——非单调 R 列 0.09→0.08 钉死（原件如此，防"修"成单调）
    feed_ab = {d: v[0] for d, v in _CUTTING_ROWS.items()}
    feed_r = {d: v[1] for d, v in _CUTTING_ROWS.items()}
    assert [feed_ab[d] for d in sorted(feed_ab)[:7]] == [None] * 7
    assert [feed_ab[d] for d in (2.5, 3.15)] == [0.03, 0.03]
    assert feed_ab[4.0] == 0.04 and feed_ab[5.0] == 0.06
    assert [feed_ab[d] for d in (6.3, 8.0, 10.0)] == [0.08] * 3
    assert feed_r[2.5] == 0.09
    assert feed_r[4.0] == 0.08          # 非单调点，照录原件
    assert feed_r[5.0] == 0.10 and feed_r[10.0] == 0.12
    assert len(_CUTTING_ROWS) == 14 and len(_ALL_D) == 14


def test_cutting_fields_ride_rows():
    # 行内切削字段按型取列；手动档 feed_manual=True
    a25 = query_center_drill(2.5, "A")
    assert a25["feed_mm_per_rev"] == 0.03
    assert a25["feed_manual"] is False
    assert a25["test_drill_depth_mm"] == 5.5
    r25 = query_center_drill(2.5, "R")
    assert r25["feed_mm_per_rev"] == 0.09
    assert r25["test_drill_depth_mm"] == 5.5
    a1 = query_center_drill(1.0, "A")
    assert a1["feed_mm_per_rev"] is None and a1["feed_manual"] is True
    assert a1["test_drill_depth_mm"] == 2.3
    assert "8~10 m/min" in a1["cutting_note"]
    assert "1998 版" in a1["cutting_note"]
    b1 = query_center_drill(1.0, "B")
    assert b1["test_drill_depth_mm"] == 2.6


# ---- 负例与窗口 ----------------------------------------------------------

def test_not_in_table_with_kind_hint():
    # B 型无 0.80 行（A 型括号行独有）——报错点名 kind=A 可查
    with pytest.raises(FitQueryError) as ei:
        query_center_drill(0.8, "B")
    assert ei.value.code == "NX_CENTER_DRILL_NOT_IN_TABLE"
    assert "kind=A" in ei.value.message
    # 出系列（DIN 的 12.5 不采）
    with pytest.raises(FitQueryError) as ei:
        query_center_drill(12.5, "A")
    assert ei.value.code == "NX_CENTER_DRILL_NOT_IN_TABLE"
    assert "12.5" in ei.value.message and "DIN" in ei.value.message
    # 系列间隙绝不插值
    with pytest.raises(FitQueryError) as ei:
        query_center_drill(2.51, "A")
    assert ei.value.code == "NX_CENTER_DRILL_NOT_IN_TABLE"


def test_bad_params():
    # kind 非法（无 C 型中心钻——错误文本点名三型并指路 C 型孔）
    with pytest.raises(FitQueryError) as ei:
        query_center_drill(2.5, "C")
    assert ei.value.code == "NX_BAD_TOOL_PARAMS"
    assert "C" in ei.value.message and "center_hole" in ei.value.message
    # d<=0
    for bad in (0, -2.5):
        with pytest.raises(FitQueryError) as ei:
            query_center_drill(bad)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_window_not_fuzzy():
    # 1e-6 窗口只吃浮点噪声，2.500001≠2.5
    with pytest.raises(FitQueryError):
        query_center_drill(2.5 + 1e-3, "A")
    assert query_center_drill(2.5 + 1e-9, "A")["d_mm"] == 2.5


def test_notes_and_coverage_content():
    res = query_center_drill(2.5, "A")
    joined = "\n".join(res["notes"])
    assert "GB/T 6078-2016" in joined and "1998" in joined
    assert "DIN 333-1986" in joined and "哈量" in joined
    assert "括号" in joined and "右切削" in joined
    assert "k12" in joined and "h9" in joined
    assert "center_hole" in joined          # 姊妹工具指路
    assert "36 行" in res["coverage"]
    assert "6078.4-1998" in res["cutting_note"]
    rb = query_center_drill(2.5, "B")
    jn = "\n".join(rb["notes"])
    assert "60°锥大端" in jn and "GB/T 145" in jn
    rr = query_center_drill(2.5, "R")
    jr = "\n".join(rr["notes"])
    assert "弧形刃半径" in jr and "r 列" in jr
    assert "GB/T 6078 A 中心钻" in res["message"]
    assert "标记 中心钻 A2.5/6.3" in res["message"]
