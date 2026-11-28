# -*- coding: utf-8 -*-
"""GB/T 699-2015 优质碳素结构钢查询面单测（65 班，nx_query_material）。

钉值段 _PINNED 由 work/tmp_gbt699/my_gbt699.json 程序化生成零手抄；
该 JSON 系官方 2015 扫描（benda/鞍钢双份对读）转录，并经
verify_gbt699.py 647 checks 机器对账（finesz 表1 独立转录逐格全同；
jlcfa 1999 手册页共享列逐格全同；1999 原件表3 冻结两处版本分歧：
55 钢淬回火 2015 取消、油淬脚注 70→75）。

恒等式防错网 + 覆盖外负例 + 08Al 变体 + 75/80 Rm 同值（原件如此）
见下；MCP 契约（零流量/信封）在 test_certified_server.py。
"""
import pytest

from nx_mcp.fit_tables import FitQueryError
from nx_mcp.material_tables import _ROWS, query_material

# ---- 28 牌号全量钉值（表1 化学成分 + 表2 力学性能，零手抄生成） ------
# (grade, uni, C, Mn, Cr_max, 正火, 淬火, 回火, blank, 淬冷介质,
#  Rm, ReL, A, Z, KU2, HBW未热处理, HBW退火)

_PINNED = [
    ('08', 'U20082', (0.05, 0.11), (0.35, 0.65), 0.1, 930, None, None, '25', None, 325, 195, 33, 60, None, 131, None),
    ('10', 'U20102', (0.07, 0.13), (0.35, 0.65), 0.15, 930, None, None, '25', None, 335, 205, 31, 55, None, 137, None),
    ('15', 'U20152', (0.12, 0.18), (0.35, 0.65), 0.25, 920, None, None, '25', None, 375, 225, 27, 55, None, 143, None),
    ('20', 'U20202', (0.17, 0.23), (0.35, 0.65), 0.25, 910, None, None, '25', None, 410, 245, 25, 55, None, 156, None),
    ('25', 'U20252', (0.22, 0.29), (0.5, 0.8), 0.25, 900, 870, 600, '25', '水淬', 450, 275, 23, 50, 71, 170, None),
    ('30', 'U20302', (0.27, 0.34), (0.5, 0.8), 0.25, 880, 860, 600, '25', '水淬', 490, 295, 21, 50, 63, 179, None),
    ('35', 'U20352', (0.32, 0.39), (0.5, 0.8), 0.25, 870, 850, 600, '25', '水淬', 530, 315, 20, 45, 55, 197, None),
    ('40', 'U20402', (0.37, 0.44), (0.5, 0.8), 0.25, 860, 840, 600, '25', '水淬', 570, 335, 19, 45, 47, 217, 187),
    ('45', 'U20452', (0.42, 0.5), (0.5, 0.8), 0.25, 850, 840, 600, '25', '水淬', 600, 355, 16, 40, 39, 229, 197),
    ('50', 'U20502', (0.47, 0.55), (0.5, 0.8), 0.25, 830, 830, 600, '25', '水淬', 630, 375, 14, 40, 31, 241, 207),
    ('55', 'U20552', (0.52, 0.6), (0.5, 0.8), 0.25, 820, None, None, '25', None, 645, 380, 13, 35, None, 255, 217),
    ('60', 'U20602', (0.57, 0.65), (0.5, 0.8), 0.25, 810, None, None, '25', None, 675, 400, 12, 35, None, 255, 229),
    ('65', 'U20652', (0.62, 0.7), (0.5, 0.8), 0.25, 810, None, None, '25', None, 695, 410, 10, 30, None, 255, 229),
    ('70', 'U20702', (0.67, 0.75), (0.5, 0.8), 0.25, 790, None, None, '25', None, 715, 420, 9, 30, None, 269, 229),
    ('75', 'U20702', (0.72, 0.8), (0.5, 0.8), 0.25, None, 820, 480, '试样', '油淬', 1080, 880, 7, 30, None, 285, 241),
    ('80', 'U20802', (0.77, 0.85), (0.5, 0.8), 0.25, None, 820, 480, '试样', '油淬', 1080, 930, 6, 30, None, 285, 241),
    ('85', 'U20852', (0.82, 0.9), (0.5, 0.8), 0.25, None, 820, 480, '试样', '油淬', 1130, 980, 6, 30, None, 302, 255),
    ('15Mn', 'U21152', (0.12, 0.18), (0.7, 1.0), 0.25, 920, None, None, '25', None, 410, 245, 26, 55, None, 163, None),
    ('20Mn', 'U21202', (0.17, 0.23), (0.7, 1.0), 0.25, 910, None, None, '25', None, 450, 275, 24, 50, None, 197, None),
    ('25Mn', 'U21252', (0.22, 0.29), (0.7, 1.0), 0.25, 900, 870, 600, '25', '水淬', 490, 295, 22, 50, 71, 207, None),
    ('30Mn', 'U21302', (0.27, 0.34), (0.7, 1.0), 0.25, 880, 860, 600, '25', '水淬', 540, 315, 20, 45, 63, 217, 187),
    ('35Mn', 'U21352', (0.32, 0.39), (0.7, 1.0), 0.25, 870, 850, 600, '25', '水淬', 560, 335, 18, 45, 55, 229, 197),
    ('40Mn', 'U21402', (0.37, 0.44), (0.7, 1.0), 0.25, 860, 840, 600, '25', '水淬', 590, 355, 17, 45, 47, 229, 207),
    ('45Mn', 'U21452', (0.42, 0.5), (0.7, 1.0), 0.25, 850, 840, 600, '25', '水淬', 620, 375, 15, 40, 39, 241, 217),
    ('50Mn', 'U21502', (0.48, 0.56), (0.7, 1.0), 0.25, 830, 830, 600, '25', '水淬', 645, 390, 13, 40, 31, 255, 217),
    ('60Mn', 'U21602', (0.57, 0.65), (0.7, 1.0), 0.25, 810, None, None, '25', None, 695, 410, 11, 35, None, 269, 229),
    ('65Mn', 'U21652', (0.62, 0.7), (0.9, 1.2), 0.25, 830, None, None, '25', None, 735, 430, 9, 30, None, 285, 229),
    ('70Mn', 'U21702', (0.67, 0.75), (0.9, 1.2), 0.25, 790, None, None, '25', None, 785, 450, 8, 30, None, 285, 229),
]

_GRADES = {p[0]: p for p in _PINNED}
_BASE = [g for g in _GRADES if not g.endswith("Mn")]
_MN = [g for g in _GRADES if g.endswith("Mn")]


@pytest.mark.parametrize(
    "grade,uni,c,mn,cr,norm,quench,temper,blank,qm,rm,rel,a,z,ku2,hbw_raw,hbw_ann",
    _PINNED)
def test_row_pinned(grade, uni, c, mn, cr, norm, quench, temper, blank, qm,
                    rm, rel, a, z, ku2, hbw_raw, hbw_ann):
    res = query_material(grade)
    assert res["status"] == "success"
    assert res["grade"] == grade and res["uni_code"] == uni
    assert res["standard"] == "GB/T 699-2015"
    assert (res["c_min_pct"], res["c_max_pct"]) == c
    assert (res["mn_min_pct"], res["mn_max_pct"]) == mn
    assert res["cr_max_pct"] == cr
    assert (res["si_min_pct"], res["si_max_pct"]) == (0.17, 0.37)
    assert (res["p_max_pct"], res["s_max_pct"]) == (0.035, 0.035)
    assert res["ni_max_pct"] == 0.30 and res["cu_max_pct"] == 0.25
    assert res["al_variant"] is False
    assert (res["normalize_temp_c"], res["quench_temp_c"],
            res["temper_temp_c"]) == (norm, quench, temper)
    assert res["quench_medium"] == qm
    assert res["sample_blank"] == blank
    assert res["tensile_min_mpa"] == rm
    assert res["yield_min_mpa"] == rel
    assert res["elongation_min_pct"] == a
    assert res["reduction_min_pct"] == z
    assert res["impact_ku2_min_j"] == ku2
    assert res["hbw_untreated_max"] == hbw_raw
    assert res["hbw_annealed_max"] == hbw_ann
    assert "GB/T 699-2015 优质碳素结构钢 %s（%s）" % (grade, uni) \
        in res["message"]
    assert res["coverage"].startswith("GB/T 699-2015 表1/表2：28 牌号")
    # None 字段契约：原件印"—"处绝不编 0/插值
    if quench is None:
        assert res["quench_temp_c"] is None and res["quench_medium"] is None
    if ku2 is None:
        assert res["impact_ku2_min_j"] is None


# ---- 结构恒等式防错网 -------------------------------------------------

def test_c_ladder_strictly_increasing_base():
    # 08→85 基钢 C 下限严格递增（钉死序列）
    ladder = [_GRADES[g][2][0] for g in _BASE]
    assert ladder == [0.05, 0.07, 0.12, 0.17, 0.22, 0.27, 0.32, 0.37, 0.42,
                      0.47, 0.52, 0.57, 0.62, 0.67, 0.72, 0.77, 0.82]
    assert all(lo < hi for g in _BASE for lo, hi in [_GRADES[g][2]])
    assert all(lo < hi for g in _BASE for lo, hi in [_GRADES[g][3]])


def test_mn_grades_share_c_range():
    # xMn 的 C 段==x 钢 C 段（10 对）；孤点 50Mn：C 0.48~0.56 而 50 钢
    # 0.47~0.55，系原件如此非转录错——钉死防"修"成同段
    for g in _MN:
        base = g[:-2]
        if g == "50Mn":
            assert _GRADES[g][2] == (0.48, 0.56)
            assert _GRADES[base][2] == (0.47, 0.55)
        else:
            assert _GRADES[g][2] == _GRADES[base][2], g


def test_mn_segment_rule():
    # Mn 段四档：≤20 基钢 0.35~0.65；25~85 基钢 0.50~0.80；
    # 15Mn~60Mn 0.70~1.00；65Mn/70Mn 0.90~1.20
    for g in _BASE:
        mn = _GRADES[g][3]
        assert mn == ((0.35, 0.65) if g in ("08", "10", "15", "20")
                      else (0.50, 0.80)), g
    for g in _MN:
        mn = _GRADES[g][3]
        assert mn == ((0.90, 1.20) if g in ("65Mn", "70Mn")
                      else (0.70, 1.00)), g


def test_ku2_column_base_equals_mn():
    # KU2 列 25~50 与 25Mn~50Mn 六对全同（71/63/55/47/39/31）；
    # 其余行原件印"—"
    base_ku2 = [_GRADES[g][14] for g in ("25", "30", "35", "40", "45", "50")]
    mn_ku2 = [_GRADES[g][14] for g in
              ("25Mn", "30Mn", "35Mn", "40Mn", "45Mn", "50Mn")]
    assert base_ku2 == mn_ku2 == [71, 63, 55, 47, 39, 31]
    for g in _GRADES:
        if g not in ("25", "30", "35", "40", "45", "50",
                     "25Mn", "30Mn", "35Mn", "40Mn", "45Mn", "50Mn"):
            assert _GRADES[g][14] is None, g


def test_rm_ladder_and_75_80_equality():
    # Rm 沿基钢阶梯非降；75/80 同为 1080 系原件如此（防"修"成单调）
    rms = {g: _GRADES[g][10] for g in _BASE}
    seq = [rms[g] for g in _BASE]
    assert all(x <= y for x, y in zip(seq, seq[1:]))
    assert rms["75"] == rms["80"] == 1080
    assert rms["85"] == 1130
    # σs 沿 08→70 严格递增，75~85 跳升
    rels = [_GRADES[g][11] for g in _BASE[:14]]
    assert all(x < y for x, y in zip(rels, rels[1:]))
    assert _GRADES["75"][11] == 880 and _GRADES["80"][11] == 930 \
        and _GRADES["85"][11] == 980


def test_hbw_raw_ladder_nondecreasing():
    # 未热处理硬度沿序号非降；平台点钉死（55/60/65=255、75/80=285、
    # 35Mn/40Mn=229、65Mn/70Mn=285）
    for fam in (_BASE, _MN):
        seq = [_GRADES[g][15] for g in fam]
        assert all(x <= y for x, y in zip(seq, seq[1:])), fam
    assert _GRADES["55"][15] == _GRADES["60"][15] == _GRADES["65"][15] == 255
    assert _GRADES["75"][15] == _GRADES["80"][15] == 285
    assert _GRADES["35Mn"][15] == _GRADES["40Mn"][15] == 229
    assert _GRADES["65Mn"][15] == _GRADES["70Mn"][15] == 285
    assert _GRADES["85"][15] == 302


def test_hbw_annealed_coverage():
    # 退火硬度恰 18 行（40~85、30Mn~70Mn）；两族内非降；平台点钉死
    present = {g for g in _GRADES if _GRADES[g][16] is not None}
    assert present == {"40", "45", "50", "55", "60", "65", "70", "75",
                       "80", "85", "30Mn", "35Mn", "40Mn", "45Mn", "50Mn",
                       "60Mn", "65Mn", "70Mn"}
    for fam in (("40", "45", "50", "55", "60", "65", "70", "75", "80", "85"),
                ("30Mn", "35Mn", "40Mn", "45Mn", "50Mn", "60Mn", "65Mn",
                 "70Mn")):
        seq = [_GRADES[g][16] for g in fam]
        assert all(x <= y for x, y in zip(seq, seq[1:])), fam
    assert _GRADES["60"][16] == _GRADES["65"][16] == 229
    assert _GRADES["45Mn"][16] == _GRADES["50Mn"][16] == 217


def test_ht_structure():
    # 凡有淬火者回火=600（75/80/85 除外=480）；75/80/85 无正火、
    # 试样毛坯印「试样」、油淬
    for g in _GRADES:
        norm, quench, temper, blank, qm = _GRADES[g][5:10]
        if quench is None:
            assert temper is None, g
        elif g in ("75", "80", "85"):
            assert (norm, temper, blank, qm) == (None, 480, "试样", "油淬"), g
        else:
            assert temper == 600 and blank == "25" and qm == "水淬", g
    quenched = {g for g in _GRADES if _GRADES[g][6] is not None}
    assert quenched == {"25", "30", "35", "40", "45", "50", "25Mn",
                        "30Mn", "35Mn", "40Mn", "45Mn", "50Mn", "75",
                        "80", "85"}


def test_uni_sequence_and_75_quirk():
    # 统一数字代号沿基钢递增；75 行原件印 U20702（与 70 同码）——
    # 照录并在 uni_code_note 点名 GB/T 17616 应为 U20752，绝不代改
    unis = [_GRADES[g][1] for g in _BASE]
    assert unis == ["U20082", "U20102", "U20152", "U20202", "U20252",
                    "U20302", "U20352", "U20402", "U20452", "U20502",
                    "U20552", "U20602", "U20652", "U20702", "U20702",
                    "U20802", "U20852"]
    res = query_material("75")
    assert res["uni_code"] == "U20702"
    assert res["uni_code_note"] is not None
    assert "U20752" in res["uni_code_note"] and "原件印" in res["uni_code_note"]
    for g in _GRADES:
        if g != "75":
            assert query_material(g)["uni_code_note"] is None


def test_cr_segment_rule():
    # Cr 三段规则：08≤0.10、10≤0.15、其余≤0.25
    assert _GRADES["08"][4] == 0.10
    assert _GRADES["10"][4] == 0.15
    for g in _GRADES:
        if g not in ("08", "10"):
            assert _GRADES[g][4] == 0.25, g


# ---- 08Al 变体（表1 脚注 b） -----------------------------------------

def test_08al_variant():
    res = query_material("08Al")
    assert res["grade"] == "08Al" and res["al_variant"] is True
    assert res["uni_code"] == "U20082"
    # 脚注 b：C/Mn 下限不限、Mn 上限 0.45、Si≤0.03、全铝 0.020~0.070
    assert res["c_min_pct"] is None and res["c_max_pct"] == 0.11
    assert res["mn_min_pct"] is None and res["mn_max_pct"] == 0.45
    assert res["si_min_pct"] is None and res["si_max_pct"] == 0.03
    assert (res["al_min_pct"], res["al_max_pct"]) == (0.020, 0.070)
    # 表2 无独立行——力学性能按 08 行回显并点名
    base = query_material("08")
    for k in ("tensile_min_mpa", "yield_min_mpa", "elongation_min_pct",
              "reduction_min_pct", "impact_ku2_min_j",
              "hbw_untreated_max", "hbw_annealed_max",
              "normalize_temp_c", "sample_blank"):
        assert res[k] == base[k], k
    assert "按 08 行" in "\n".join(res["notes"])
    assert "全铝" in res["message"] or "0.020" in "\n".join(res["notes"])


def test_al_variant_only_08():
    with pytest.raises(FitQueryError) as ei:
        query_material("15Al")
    assert ei.value.code == "NX_MATERIAL_NOT_IN_TABLE"
    assert "仅 08Al" in ei.value.message


# ---- 归一化（大小写/空白） -------------------------------------------

def test_normalization():
    assert query_material("45mn")["grade"] == "45Mn"
    assert query_material(" 65MN ")["grade"] == "65Mn"
    assert query_material("08al")["grade"] == "08Al"
    assert query_material(" 45 ")["grade"] == "45"
    assert query_material("45mn")["mn_max_pct"] == 1.00


def test_bad_params():
    for bad in ("", "   "):
        with pytest.raises(FitQueryError) as ei:
            query_material(bad)
        assert ei.value.code == "NX_BAD_TOOL_PARAMS"


# ---- 覆盖外绝不硬造（点名原因/指路姊妹标准） -------------------------

def test_not_in_table_f_boiling_steel():
    # 2015 取消沸腾钢/半镇静钢——08F/10F/15F/20F 点名并指路镇静钢
    for g in ("08F", "10F", "15F", "20F"):
        with pytest.raises(FitQueryError) as ei:
            query_material(g)
        assert ei.value.code == "NX_MATERIAL_NOT_IN_TABLE"
        assert "沸腾钢" in ei.value.message and "1999" in ei.value.message
    assert "08/10/15" in str(_pin_f_hint("08F"))


def _pin_f_hint(g):
    try:
        query_material(g)
    except FitQueryError as e:
        return e.message
    return ""


def test_not_in_table_quality_suffix():
    # A/E 质量等级系 1999 冶金质量分类——2015 取消；点名"本身可查"
    for g, base in (("45A", "45"), ("45E", "45"), ("65MnA", "65Mn")):
        with pytest.raises(FitQueryError) as ei:
            query_material(g)
        assert ei.value.code == "NX_MATERIAL_NOT_IN_TABLE"
        assert "冶金质量" in ei.value.message
        assert "%s 本身可查" % base in ei.value.message


def test_not_in_table_family_pointers():
    # 合金钢/弹簧钢/工具钢/Q/Y 牌号——绝不硬造，指路对应标准
    cases = {
        "40Cr": "GB/T 3077", "42CrMo": "GB/T 3077",
        "20CrMnTi": "GB/T 3077", "38CrMoAl": "GB/T 3077",
        "60Si2Mn": "GB/T 1222", "T8": "GB/T 1298",
        "Q235": "GB/T 700", "Y45": "GB/T 8731",
    }
    for g, std in cases.items():
        with pytest.raises(FitQueryError) as ei:
            query_material(g)
        assert ei.value.code == "NX_MATERIAL_NOT_IN_TABLE"
        assert std in ei.value.message, g


def test_not_in_table_gaps_never_interpolate():
    # 系列间隙（44）/端点外（90、90Mn、12Mn）——NOT_IN_TABLE 且不插值
    for g in ("44", "90", "90Mn", "12Mn", "05"):
        with pytest.raises(FitQueryError) as ei:
            query_material(g)
        assert ei.value.code == "NX_MATERIAL_NOT_IN_TABLE"
        assert "插值" in ei.value.message


# ---- notes/message 内容 ----------------------------------------------

def test_notes_and_coverage_content():
    res = query_material("45")
    joined = "\n".join(res["notes"])
    assert "GB/T 699-2015" in joined and "2016-11-01" in joined
    assert "±30℃" in joined and "R_p0.2" in joined   # 脚注 c/d
    assert "≤80 mm" in joined                        # 表2 适用范围
    assert "6.4.4" in joined and "20 MPa" in joined  # 25~60 让步条款
    assert "0.20%" in joined                         # 脚注 a 热加工 Cu
    assert "stock_list" in joined                    # 姊妹工具指路
    assert "28 牌号" in res["coverage"] and "沸腾钢" in res["coverage"]
    assert "A/E" in res["coverage"]

    r25 = query_material("25")
    j25 = "\n".join(r25["notes"])
    assert "KU2" in j25 and "16 mm" in j25           # 6.4.2 冲击条款
    assert r25["impact_ku2_min_j"] == 71

    r20 = query_material("20")
    assert "6.4.4" not in "\n".join(r20["notes"])    # 让步条款限 25~60
    assert r20["hbw_annealed_max"] is None
    assert "退火栏原件印—" in r20["message"]

    r65mn = query_material("65Mn")
    assert "830℃" in "\n".join(r65mn["notes"])       # 高于 65 的 810℃

    r75 = query_material("75")
    j75 = "\n".join(r75["notes"])
    assert "加工余量" in j75 and "脚注 b" in j75      # 试样ᵇ 行
    assert "试样（留加工余量，脚注 b）" in r75["message"]


def test_rows_structure():
    # 28 行结构自检：牌号唯一、四 Mn 档边界（50Mn C 段 0.48~0.56 为
    # 非 +0.05 阶梯的孤点——原件如此）
    assert len(_ROWS) == 28 and len({r[0] for r in _ROWS}) == 28
    assert _GRADES["50Mn"][2] == (0.48, 0.56)
    assert _GRADES["45Mn"][2] == (0.42, 0.50)
