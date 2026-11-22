"""Tests for the embedded GB/T 152.2-2014 countersink tables
(countersink_tables, nx_query_countersink's data layer, shift 60).

Pins are arbitrated: the official GB/T 152.2-2014 original scan (5-page
PDF, faiusrd CDN - the arbiter, 表1 read row-by-row at 400dpi) + 164580
info_72369 transcription (cell-for-cell) + structural identities:
dh min == GB/T 5277 medium-assembly series (double-sourced via 164580
detail_16 and mechtool's 5277 table), dh max == dh min + IT13 band
(53 班 fit_tables IT data - 1~3:0.14, 3~6:0.18, 6~10:0.22, 10~18:0.27).
Archives in work/tmp_gbt152b/.

The 2014 edition CANCELLED M12/M14/M16/M20 (official foreword) - sizes
outside 1.6~10 must raise NOT_IN_TABLE naming that fact; never a
fabricated 1988 value. nominal is exact (1e-6 window).
"""

import pytest

from nx_mcp.countersink_tables import _COUNTERSINK_ROWS, query_countersink
from nx_mcp.fit_tables import FitQueryError


# ---- 表1 全量钉值（11 行 x 7 字段）-----------------------------------------

# (nominal, M, ST, dh_min, dh_max, Dc_min, Dc_max, t≈)
_CS_PIN = [
    (1.6, "M1.6", None, 1.80, 1.94, 3.6, 3.7, 0.95),
    (2.0, "M2", "ST2.2", 2.40, 2.54, 4.4, 4.5, 1.05),
    (2.5, "M2.5", None, 2.90, 3.04, 5.5, 5.6, 1.35),
    (3.0, "M3", "ST2.9", 3.40, 3.58, 6.3, 6.5, 1.55),
    (3.5, "M3.5", "ST3.5", 3.90, 4.08, 8.2, 8.4, 2.25),
    (4.0, "M4", "ST4.2", 4.50, 4.68, 9.4, 9.6, 2.55),
    (5.0, "M5", "ST4.8", 5.50, 5.68, 10.40, 10.65, 2.58),
    (5.5, None, "ST5.5", 6.00, 6.18, 11.50, 11.75, 2.88),
    (6.0, "M6", "ST6.3", 6.60, 6.82, 12.60, 12.85, 3.13),
    (8.0, "M8", "ST8", 9.00, 9.22, 17.30, 17.55, 4.28),
    (10.0, "M10", "ST9.5", 11.00, 11.27, 20.0, 20.3, 4.65),
]


@pytest.mark.parametrize(
    "nom,m,st,dh_min,dh_max,dc_min,dc_max,t", _CS_PIN)
def test_all_rows(nom, m, st, dh_min, dh_max, dc_min, dc_max, t):
    res = query_countersink(nom)
    assert res["status"] == "success"
    assert res["nominal"] == nom
    assert res["thread_m"] == m
    assert res["thread_st"] == st
    assert res["dh_min_mm"] == dh_min
    assert res["dh_max_mm"] == dh_max
    assert res["dc_min_mm"] == dc_min
    assert res["dc_max_mm"] == dc_max
    assert res["t_approx_mm"] == t
    # 消息带双列区间与 t≈
    assert "~" in res["message"] and "t≈" in res["message"]


def test_thread_spec_sharing():
    # M/ST 同行共用：1.6/2.5 仅 M；5.5 仅 ST；其余 M+ST 双规格
    for nom, m_only, st_only in ((1.6, True, False), (2.5, True, False),
                                 (5.5, False, True)):
        res = query_countersink(nom)
        assert (res["thread_m"] is not None) is m_only, nom
        assert (res["thread_st"] is not None) is st_only, nom
    assert query_countersink(4.0)["thread_m"] == "M4"
    assert query_countersink(4.0)["thread_st"] == "ST4.2"


# ---- 恒等式防错网 -----------------------------------------------------------

def test_dh_max_equals_min_plus_it13():
    # dh max 列 = dh min + H13 IT 带逐位推导（53 班 IT 数据同源），
    # 带按 dh_min 值所在的 IT 主分段取（3.40 属 3~6 段而非公称 3 属
    # 1~3 段）：1~3mm: 0.14；3~6mm: 0.18（含 6.00）；6~10mm: 0.22；
    # 10~18mm: 0.27
    for nom, (_, _, dh_min, dh_max, *_ ) in _COUNTERSINK_ROWS.items():
        if dh_min <= 3.0:
            band = 0.14
        elif dh_min <= 6.0:
            band = 0.18
        elif dh_min <= 10.0:
            band = 0.22
        else:
            band = 0.27
        assert dh_max == pytest.approx(dh_min + band, abs=1e-9), nom


def test_dh_min_matches_gbt5277_medium():
    # dh min 列 == GB/T 5277 中等装配系列（164580 detail_16 + mechtool
    # 双源转录）；5.5 行官方注b：5277 无此尺寸（dh=6.00 照录）
    medium = {1.6: 1.8, 2.0: 2.4, 2.5: 2.9, 3.0: 3.4, 3.5: 3.9,
              4.0: 4.5, 5.0: 5.5, 6.0: 6.6, 8.0: 9.0, 10.0: 11.0}
    for nom, dh in medium.items():
        assert _COUNTERSINK_ROWS[nom][2] == dh, nom
    assert _COUNTERSINK_ROWS[5.5][2] == 6.00   # 注b 规格照录


def test_dc_monotonic():
    # Dc 区间随公称不降；Dc > dh（沉孔口径必须大于通孔）
    prev = 0.0
    for nom in sorted(_COUNTERSINK_ROWS):
        _, _, dh_min, _, dc_min, dc_max, _ = _COUNTERSINK_ROWS[nom]
        assert dc_min > dh_min, nom
        assert dc_max > dc_min >= prev, nom
        prev = dc_min


# ---- 覆盖外包络与负例 -------------------------------------------------------

def test_2014_cancelled_sizes_not_in_table():
    # 2014 取消 M12/M14/M16/M20（前言官方陈述）——点名绝不搬 1988 旧值
    for nom in (12.0, 14.0, 16.0, 20.0):
        with pytest.raises(FitQueryError) as ei:
            query_countersink(nom)
        assert ei.value.code == "NX_COUNTERSINK_NOT_IN_TABLE"
        assert "GB/T 152.2-2014" in ei.value.message
        assert "cancelled" in ei.value.message
        assert "M12/M14/M16/M20" in ei.value.message


def test_not_in_table_envelope():
    # 出包络（1.4 / 0.9 / 11）同款点名
    for nom in (1.4, 0.9, 11.0):
        with pytest.raises(FitQueryError) as ei:
            query_countersink(nom)
        assert ei.value.code == "NX_COUNTERSINK_NOT_IN_TABLE"
        assert "no guessing" in ei.value.message


def test_bad_params_negative():
    # nominal<=0
    for nom in (0.0, -4.0):
        with pytest.raises(FitQueryError) as ei:
            query_countersink(nom)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


def test_exact_nominal_window():
    res = query_countersink(4.0 + 5e-7)
    assert res["nominal"] == 4.0
    with pytest.raises(FitQueryError):
        query_countersink(4.1)


# ---- notes / message / coverage 内容 ---------------------------------------

def test_notes_content():
    res = query_countersink(4.0)
    joined = "\n".join(res["notes"])
    assert "90°±1°" in joined                 # 锥角带公差
    assert "φIT12" in joined                  # 同轴度框格
    assert "GB/T 5277" in joined and "H13" in joined   # 注a
    assert "5.5" in joined and "无此尺寸" in joined     # 注b
    assert "沉孔 GB/T 152.2-4" in joined      # 标记（第4章）
    assert "部分代替" in joined and "GB/T 152.2-1988" in joined
    assert "ISO 15065:2005" in joined         # 采标
    assert "GB/T 152.5" in joined             # 木螺钉移出指路
    assert "nx_query_counterbore" in joined   # 系列指路


def test_message_content():
    res = query_countersink(6.0)
    assert "GB/T 152.2-2014" in res["message"]
    assert "6.6~6.82" in res["message"]
    assert "12.6~12.85" in res["message"]
    assert "t≈3.13" in res["message"]
    assert "沉孔 GB/T 152.2-6" in res["message"]
    assert "ST6.3" in res["message"]


def test_coverage_text():
    res = query_countersink(4.0)
    assert "GB/T 152.2-2014" in res["coverage"]
    assert "取消" in res["coverage"]


def test_tables_constant_shapes():
    assert len(_COUNTERSINK_ROWS) == 11
    assert sorted(_COUNTERSINK_ROWS)[:4] == [1.6, 2.0, 2.5, 3.0]
    assert max(_COUNTERSINK_ROWS) == 10.0
    for m, st, dh_min, dh_max, dc_min, dc_max, t in \
            _COUNTERSINK_ROWS.values():
        assert dh_min > 0 and dh_max > dh_min
        assert dc_max > dc_min > dh_min
        assert t > 0
