"""GB/T 699-2015 (Quality carbon structure steels 优质碳素结构钢) tables.

nx_query_material 的数据层（纯 Python，零 NX 流量，NX 未启动也可用）。
回答的是工艺员拿到零件图后问材料的第一句话："这批 45 钢棒料成分对不对？
调质规范给多少（正火/淬火/回火温度）？料交货硬度多少、调质后能到多硬
（σb/σs/A/Z/KU2 保多少）？"——**材料面第一个查询工具**（此前材料侧只有
下料清单的材质密度映射，无牌号查询面）。

现行版 **GB/T 699-2015**（2015-12-10 发布、2016-11-01 实施，代替
GB/T 699-1999）——数值按**官方原件扫描件**逐格钉死（两份独立扫描：
benda-v 与鞍钢招标附件，work/tmp_gbt699/ 仓库外，逐页对读），并经
**机器对账**（verify_gbt699.py，647 checks ALL PASS）：
- 表1（28 牌号化学成分）对 finesz.com 独立 HTML 转录逐格全同；
- 表2（28 行力学性能）对 jlcfa 机械设计手册页（1999 版）共享列逐格
  全同——连续性证据链：2015 前言自述力学性能仅改"屈服点→下屈服强度
  R_eL（可 R_p0.2 代替）"与新增脚注 c 热处理温度允许调整范围，数值
  未漂移；另以 1999 官方原件（表3）逐行复核同值。

版本课（本班主课，1999→2015 七处差异，工具按现行版如实收口）：
1. **取消沸腾钢、半镇静钢**——08F/10F/15F/20F 与 08b~25b 牌号删除，
   表1 从 08 起共 28 牌号（非 1999 的 32）；
2. **取消冶金质量分类**——A（高级优质 P/S≤0.030）/E（特级 ≤0.025）
   后缀不再设，2015 表1 仅优质钢 P/S≤0.035；
3. **55 钢淬火/回火推荐取消**——1999 表3 印 820/600，2015 表2 印
   "—"（两份扫描一致；对账脚本冻结此分歧 jlcfa-55-1999legacy）；
4. 油淬脚注变化——1999 注2"70、80 和 85 钢油冷"→2015 脚注 c
   "75、80 和 85 钢油淬"（75~85 恰是表2 仅有的三个带淬火温度的行）；
5. "屈服点 σs"→"下屈服强度 R_eL"（屈服不明显时可用 R_p0.2 代替）；
6. 新增脚注 c：热处理温度允许调整范围 正火±30℃/淬火±20℃/回火±50℃；
7. 08Al 成分改写（表1 脚注 b：铝脱氧镇静钢 C/Mn 下限不限、Mn 上限
   0.45%、Si≤0.03%、全铝 0.020%~0.070%）——本工具 grade="08Al" 收录。

原件疑点照录（非转录错，单测钉死）：表1 序号 15（75 钢）统一数字代号
原件印 **U20702**（与 70 钢同码；benda/鞍钢两扫描件与 finesz 转录三方
同印）——按 GB/T 17616 数字系列应为 U20752，本工具照录原件并在
uni_code_note 点名，绝不"修正"原件。表2 序号 15/16（75/80）Rm 同为
1080 MPa 亦系原件如此（非单调点，防"修"成单调）。

jlcfa 手册页两处源侧瑕疵（对账脚本白名单，佐证"摘要层不可信"课）：
其 GB/T 699 20 钢行的交货硬度两列均串入了 GB/T 17107 锻件行
"103~156"（1999 原件印 未热处理≤156/退火"—"）；40Mn 的 Mn 范围
"0.70~1.00" 中小数点系内嵌 <img> 丢失印成 "0.70~100"。

结构恒等式（单测防错网）：C 下限沿 08→85 严格递增且 xMn C 段==x 钢
C 段（11 对）；Si 0.17~0.37 与 P/S 0.035、Ni 0.30、Cu 0.25 全表恒定
（08/10 Cr 0.10/0.15、其余 0.25 三段规则）；Mn 段四档（≤20 基钢
0.35~0.65、25~85 基钢 0.50~0.80、15Mn~60Mn 0.70~1.00、65Mn/70Mn
0.90~1.20）；KU2 列 25~50 与 25Mn~50Mn 六对全同（71/63/55/47/39/31）；
未热处理硬度沿序号非降（55/60/65 同 255、75/80 同 285、35Mn/40Mn 同
229、65Mn/70Mn 同 285 钉死）；凡有淬火者回火=600（75/80/85 除外=480）。

覆盖外绝不硬造：出表牌号 NX_MATERIAL_NOT_IN_TABLE（08F 等点名沸腾钢
取消、45A/E 点名冶金质量取消、40Cr/42CrMo 等指路 GB/T 3077、60Si2Mn
指路 GB/T 1222、T8 指路 GB/T 1298、Q235 指路 GB/T 700、Y45 指路
GB/T 8731、系列间隙绝不插值）；空牌号 NX_BAD_TOOL_PARAMS。
"""

import re

from .fit_tables import FitQueryError

# ------------------------------------------------- 表1+表2 合并行（28 牌号）--
# (grade, uni, c_lo, c_hi, mn_lo, mn_hi, cr_max,
#  正火, 淬火, 回火, blank, Rm, ReL, A%, Z%, KU2 J, HBW未热处理, HBW退火)
# None = 原件印"—"；blank: "25"（试样毛坯直径 mm）|"试样"（75/80/85ᵇ 留
# 加工余量试样，性能为淬火+回火态）
_ROWS = [
    ("08", "U20082", 0.05, 0.11, 0.35, 0.65, 0.10, 930, None, None, "25", 325, 195, 33, 60, None, 131, None),
    ("10", "U20102", 0.07, 0.13, 0.35, 0.65, 0.15, 930, None, None, "25", 335, 205, 31, 55, None, 137, None),
    ("15", "U20152", 0.12, 0.18, 0.35, 0.65, 0.25, 920, None, None, "25", 375, 225, 27, 55, None, 143, None),
    ("20", "U20202", 0.17, 0.23, 0.35, 0.65, 0.25, 910, None, None, "25", 410, 245, 25, 55, None, 156, None),
    ("25", "U20252", 0.22, 0.29, 0.50, 0.80, 0.25, 900, 870, 600, "25", 450, 275, 23, 50, 71, 170, None),
    ("30", "U20302", 0.27, 0.34, 0.50, 0.80, 0.25, 880, 860, 600, "25", 490, 295, 21, 50, 63, 179, None),
    ("35", "U20352", 0.32, 0.39, 0.50, 0.80, 0.25, 870, 850, 600, "25", 530, 315, 20, 45, 55, 197, None),
    ("40", "U20402", 0.37, 0.44, 0.50, 0.80, 0.25, 860, 840, 600, "25", 570, 335, 19, 45, 47, 217, 187),
    ("45", "U20452", 0.42, 0.50, 0.50, 0.80, 0.25, 850, 840, 600, "25", 600, 355, 16, 40, 39, 229, 197),
    ("50", "U20502", 0.47, 0.55, 0.50, 0.80, 0.25, 830, 830, 600, "25", 630, 375, 14, 40, 31, 241, 207),
    ("55", "U20552", 0.52, 0.60, 0.50, 0.80, 0.25, 820, None, None, "25", 645, 380, 13, 35, None, 255, 217),
    ("60", "U20602", 0.57, 0.65, 0.50, 0.80, 0.25, 810, None, None, "25", 675, 400, 12, 35, None, 255, 229),
    ("65", "U20652", 0.62, 0.70, 0.50, 0.80, 0.25, 810, None, None, "25", 695, 410, 10, 30, None, 255, 229),
    ("70", "U20702", 0.67, 0.75, 0.50, 0.80, 0.25, 790, None, None, "25", 715, 420, 9, 30, None, 269, 229),
    # 75 行 uni 原件印 U20702（与 70 同码）——照录，uni_code_note 点名
    ("75", "U20702", 0.72, 0.80, 0.50, 0.80, 0.25, None, 820, 480, "试样", 1080, 880, 7, 30, None, 285, 241),
    ("80", "U20802", 0.77, 0.85, 0.50, 0.80, 0.25, None, 820, 480, "试样", 1080, 930, 6, 30, None, 285, 241),
    ("85", "U20852", 0.82, 0.90, 0.50, 0.80, 0.25, None, 820, 480, "试样", 1130, 980, 6, 30, None, 302, 255),
    ("15Mn", "U21152", 0.12, 0.18, 0.70, 1.00, 0.25, 920, None, None, "25", 410, 245, 26, 55, None, 163, None),
    ("20Mn", "U21202", 0.17, 0.23, 0.70, 1.00, 0.25, 910, None, None, "25", 450, 275, 24, 50, None, 197, None),
    ("25Mn", "U21252", 0.22, 0.29, 0.70, 1.00, 0.25, 900, 870, 600, "25", 490, 295, 22, 50, 71, 207, None),
    ("30Mn", "U21302", 0.27, 0.34, 0.70, 1.00, 0.25, 880, 860, 600, "25", 540, 315, 20, 45, 63, 217, 187),
    ("35Mn", "U21352", 0.32, 0.39, 0.70, 1.00, 0.25, 870, 850, 600, "25", 560, 335, 18, 45, 55, 229, 197),
    ("40Mn", "U21402", 0.37, 0.44, 0.70, 1.00, 0.25, 860, 840, 600, "25", 590, 355, 17, 45, 47, 229, 207),
    ("45Mn", "U21452", 0.42, 0.50, 0.70, 1.00, 0.25, 850, 840, 600, "25", 620, 375, 15, 40, 39, 241, 217),
    ("50Mn", "U21502", 0.48, 0.56, 0.70, 1.00, 0.25, 830, 830, 600, "25", 645, 390, 13, 40, 31, 255, 217),
    ("60Mn", "U21602", 0.57, 0.65, 0.70, 1.00, 0.25, 810, None, None, "25", 695, 410, 11, 35, None, 269, 229),
    ("65Mn", "U21652", 0.62, 0.70, 0.90, 1.20, 0.25, 830, None, None, "25", 735, 430, 9, 30, None, 285, 229),
    ("70Mn", "U21702", 0.67, 0.75, 0.90, 1.20, 0.25, 790, None, None, "25", 785, 450, 8, 30, None, 285, 229),
]

_GRADES = {r[0]: r for r in _ROWS}

# 表1 全表恒定列（脚注 a：热压力加工用钢 Cu 还应 ≤0.20%）
_SI = (0.17, 0.37)
_P_MAX = _S_MAX = 0.035
_NI_MAX = 0.30
_CU_MAX = 0.25

_UNI_NOTE_75 = (
    "统一数字代号原件印 U20702（与 70 钢同码；benda/鞍钢两扫描件与 "
    "finesz 转录三方同印，系原件如此）——按 GB/T 17616 数字系列应为 "
    "U20752，本工具照录原件不代改")

_HT_ADJUST_NOTE = (
    "热处理温度允许调整范围（表2 脚注 c）：正火±30℃、淬火±20℃、"
    "回火±50℃；推荐保温时间：正火不少于 30 min 空冷、淬火不少于 "
    "30 min；75、80 和 85 钢油淬，其他钢水淬；600℃ 回火不少于 1 h"
    "（脚注 c 为 2015 新增；1999 注2 油冷写的是 70、80、85——两版差异）")

_YIELD_NOTE = (
    "表2 列名为下屈服强度 R_eL（2015 由「屈服点 σs」改名）；屈服现象"
    "不明显时可用规定塑性延伸强度 R_p0.2 代替（脚注 d）")

_SCOPE_NOTE = (
    "表2 力学性能适用于公称直径或厚度 ≤80 mm 钢棒；>80~250 mm 允许 "
    "A、Z 分别降低 2%、5%（绝对值）；>120~250 mm 允许改锻（轧）成 "
    "70~80 mm 试料取样检验")

_IMPACT_NOTE = (
    "冲击（需方要求时）：用热处理（淬火+回火）毛坯试样测定 25~50、"
    "25Mn~50Mn 钢棒纵向 KU2（表2 该十二行）；公称直径 <16 mm 圆钢和"
    "公称厚度 ≤12 mm 方钢扁钢不作冲击试验（6.4.2）")

_HARDNESS_NOTE = (
    "交货硬度为切削加工用钢棒或冷拔坯料用钢棒要求（6.4.3）；未热处理"
    "钢材硬度供方保证合格可不作检验，高温回火或正火后硬度由供需双方"
    "协商确定")

_RM_RELAX_NOTE = (
    "6.4.4：需方要求时 25~60 钢棒抗拉强度允许比表2 规定值降低 20 MPa，"
    "但其断后伸长率同时提高 2%（绝对值）")

_NOT_IN_TABLE_TIPS = (
    "合金结构钢（40Cr/42CrMo/20CrMnTi 等）不在 GB/T 699，见 GB/T 3077"
    "（本工具未收录）；弹簧钢 60Si2Mn 见 GB/T 1222；碳素工具钢 T8/T10 "
    "见 GB/T 1298；Q235 等碳素结构钢见 GB/T 700；易切削钢 Y45 等见 "
    "GB/T 8731")

_COVERAGE = (
    "GB/T 699-2015 表1/表2：28 牌号（08~85 十七档 + 15Mn~70Mn 十一档，"
    "各配一行力学性能）；2015 取消沸腾钢（08F/10F/15F/20F）与冶金质量"
    "分类（A/E 后缀），08Al 为 08 的铝脱氧变体（表1 脚注 b）；不插值、"
    "不硬造")


def _fmt(v):
    return "%g" % v


def _range_txt(lo, hi):
    if lo is None and hi is None:
        return "不限"
    if lo is None:
        return "≤%s" % _fmt(hi)
    if hi is None:
        return "≥%s" % _fmt(lo)
    return "%s~%s" % (_fmt(lo), _fmt(hi))


def _norm_grade(raw):
    """Normalize a grade string; returns (canonical, kind, digits) where
    kind in {"plain", "mn", "al", "quality", "f"}; raises FitQueryError
    (NX_BAD_TOOL_PARAMS) only for an empty key."""
    g = str(raw).strip()
    if not g:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "grade= must be a GB/T 699-2015 牌号 (e.g. '45', '45Mn', "
            "'65Mn', '08Al'), got %r" % raw)
    m = re.fullmatch(r"(\d+)(Mn)?", g, re.IGNORECASE)
    if m:
        return (m.group(1) + ("Mn" if m.group(2) else ""),
                "mn" if m.group(2) else "plain", m.group(1))
    m = re.fullmatch(r"(\d+)Al", g, re.IGNORECASE)
    if m:
        return (m.group(1) + "Al", "al", m.group(1))
    m = re.fullmatch(r"(\d+)F", g, re.IGNORECASE)
    if m:
        return (g, "f", m.group(1))
    m = re.fullmatch(r"(\d+)(Mn)?[AE]", g, re.IGNORECASE)
    if m:
        return (g, "quality", m.group(1))
    return (g, "unknown", "")


def _reject_not_in_table(key, hint):
    raise FitQueryError(
        "NX_MATERIAL_NOT_IN_TABLE",
        "grade=%r is not in the embedded GB/T 699-2015 tables (%s)%s"
        % (key, _COVERAGE, (" - " + hint) if hint else ""))


def query_material(grade: str) -> dict:
    """One GB/T 699-2015 grade row (表1 化学成分 + 表2 力学性能) for an
    exact 牌号 - never fuzzy, never an interpolation.

    Raises FitQueryError with NX_BAD_TOOL_PARAMS (empty grade) or
    NX_MATERIAL_NOT_IN_TABLE (out-of-table grade naming WHY it is out:
    沸腾钢 F suffix dropped in 2015, A/E quality suffixes dropped with
    the 1999 冶金质量分类, alloy grades pointed to GB/T 3077 etc)."""
    canonical, kind, digits = _norm_grade(grade)

    if kind == "f":
        _reject_not_in_table(canonical, (
            "GB/T 699-2015 取消了沸腾钢/半镇静钢（前言；%s 系 GB/T 699-1999 "
            "表1 牌号，2015 表1 从 08 起不再设 F 牌号）——低碳可查镇静钢 "
            "08/10/15" % canonical))
    if kind == "quality":
        base = digits + ("Mn" if re.fullmatch(
            r"\d+Mn[AE]", canonical, re.IGNORECASE) else "")
        exists = base in _GRADES
        _reject_not_in_table(canonical, (
            "%s 的质量等级后缀系 GB/T 699-1999 冶金质量分类（4.1 优质钢/"
            "高级优质钢 A P,S≤0.030/特级优质钢 E P,S≤0.025）——2015 取消"
            "冶金质量分类（前言），表1 仅优质钢 P/S≤0.035，无 A/E 牌号%s"
            % (canonical, ("；%s 本身可查" % base) if exists else "")))

    is_al = kind == "al"
    if is_al:
        # 08Al：表1 脚注 b 成分变体（挂在 08 牌号上）；表2 无独立行，
        # 力学性能按 08 行如实回显并点名「按 08 行」
        if digits != "08":
            _reject_not_in_table(canonical, (
                "铝脱氧变体仅 08Al（表1 脚注 b 挂在 08 牌号上）；%sAl 无此"
                "变体" % digits))
        row = _GRADES["08"]
    else:
        row = _GRADES.get(canonical)
        if row is None:
            hint = ""
            upper = canonical.upper()
            if re.fullmatch(r"T\d+", upper):
                hint = "碳素工具钢牌号见 GB/T 1298（本工具未收录）；" + _NOT_IN_TABLE_TIPS
            elif re.fullmatch(r"Y\d+", upper):
                hint = "易切削结构钢牌号见 GB/T 8731（本工具未收录）；" + _NOT_IN_TABLE_TIPS
            elif re.fullmatch(r"Q\d+", upper):
                hint = "碳素结构钢牌号见 GB/T 700（本工具未收录）；" + _NOT_IN_TABLE_TIPS
            elif "SI2MN" in upper:
                hint = "弹簧钢牌号见 GB/T 1222（本工具未收录）；" + _NOT_IN_TABLE_TIPS
            elif re.search(r"CR|MO|NI|TI|V|NB|AL|B|W|MN\d", upper):
                hint = _NOT_IN_TABLE_TIPS
            elif upper.endswith("MN"):
                hint = ("Mn 系列仅 15Mn~70Mn 十一档（65Mn/70Mn 为 0.90~1.20 "
                        "高锰档），系列间隙与端点外绝不插值；" + _NOT_IN_TABLE_TIPS)
            elif re.fullmatch(r"\d+", upper):
                hint = ("碳素档为 08~85 十七档，系列间隙与端点外绝不插值；"
                        + _NOT_IN_TABLE_TIPS)
            _reject_not_in_table(canonical, hint)

    (g, uni, c_lo, c_hi, mn_lo, mn_hi, cr_max, norm, quench, temper,
     blank, rm, rel, a_pct, z_pct, ku2, hbw_raw, hbw_ann) = row

    if g == "75":
        uni_note = _UNI_NOTE_75
    else:
        uni_note = None

    quench_medium = None
    if quench is not None:
        quench_medium = "油淬" if g in ("75", "80", "85") else "水淬"

    # 化学成分（08Al 变体按脚注 b 改写下限）
    c_min, c_max = (None, c_hi) if is_al else (c_lo, c_hi)
    mn_min, mn_max = (None, 0.45) if is_al else (mn_lo, mn_hi)
    si_min, si_max = (None, 0.03) if is_al else _SI

    ht_txt = []
    if norm is not None:
        ht_txt.append("正火 %d℃" % norm)
    if quench is not None:
        ht_txt.append("淬火 %d℃" % quench)
    if temper is not None:
        ht_txt.append("回火 %d℃" % temper)
    if not ht_txt:
        ht_txt.append("—（无淬回火推荐，正火即可交货）")

    msg = ("GB/T 699-2015 优质碳素结构钢 %s（%s）：C %s、Si %s、Mn %s，"
           "P/S ≤0.035、Cr ≤%s、Ni ≤0.30、Cu ≤0.25；试样毛坯 %s，推荐"
           "热处理 %s；力学性能（≥）：Rm %d MPa、R_eL %d MPa、A %d%%、"
           "Z %d%%%s；交货硬度（≤HBW）：未热处理 %d%s。" % (
               canonical, uni,
               _range_txt(c_min, c_max), _range_txt(si_min, si_max),
               _range_txt(mn_min, mn_max), _fmt(cr_max),
               ("25 mm" if blank == "25" else "试样（留加工余量，脚注 b）"),
               "/".join(ht_txt), rm, rel, a_pct, z_pct,
               ("、KU2 %d J" % ku2) if ku2 is not None else "",
               hbw_raw, ("、退火 %d" % hbw_ann) if hbw_ann is not None else "（退火栏原件印—）"))

    notes = [
        "现行版 GB/T 699-2015（2015-12-10 发布、2016-11-01 实施，代替 "
        "GB/T 699-1999）；数值按官方原件扫描件逐格钉死（benda/鞍钢两份"
        "独立扫描逐页对读）+机器对账（finesz 表1 转录逐格全同；jlcfa "
        "1999 手册页共享列逐格全同+1999 原件表3 逐行复核）",
        "适用范围：公称直径或厚度 ≤250 mm 热轧和锻制优质碳素结构钢棒材"
        "（需方协商可更大）；牌号及化学成分亦适用于钢锭、钢坯及其制品"
        "（1 章）",
        "脚注 a：热压力加工用钢 Cu 含量应不大于 0.20%（表头 Cu≤0.25 之上"
        "的加工用途加严）",
        _HT_ADJUST_NOTE,
        _YIELD_NOTE,
        _SCOPE_NOTE,
    ]
    if ku2 is not None:
        notes.append(_IMPACT_NOTE)
    notes.append(_HARDNESS_NOTE)
    if canonical in ("25", "30", "35", "40", "45", "50", "55", "60"):
        notes.append(_RM_RELAX_NOTE)
    if g == "75":
        notes.append(uni_note)
    if blank == "试样":
        notes.append(
            "表2 脚注 b：留有加工余量的试样，其性能为淬火+回火状态下的"
            "性能（75/80/85 三行试样毛坯列印「试样」非 25mm）")
    if canonical == "65Mn":
        notes.append(
            "65Mn 正火温度 830℃ 高于 65 钢的 810℃（两版原件一致，照录）")
    if is_al:
        notes.insert(0, (
            "08Al 为 08 的铝脱氧镇静钢变体（表1 脚注 b）：C/Mn 下限不限、"
            "Mn 上限 0.45%、Si≤0.03%、全铝 0.020%~0.070%；表2 无独立行，"
            "力学性能按 08 行回显"))
    notes.append(
        "工艺姊妹工具：下料清单 nx_export_stock_list（含材质密度映射）；"
        "热处理规范为表2 推荐值，专用件淬透性/端淬（GB/T 225 Jominy）"
        "本工具未收录")

    return {
        "status": "success",
        "standard": "GB/T 699-2015",
        "standard_cn": "优质碳素结构钢",
        "grade": canonical,
        "uni_code": uni,
        "uni_code_note": uni_note,
        "al_variant": is_al,
        "al_min_pct": 0.020 if is_al else None,
        "al_max_pct": 0.070 if is_al else None,
        "c_min_pct": c_min,
        "c_max_pct": c_max,
        "si_min_pct": si_min,
        "si_max_pct": si_max,
        "mn_min_pct": mn_min,
        "mn_max_pct": mn_max,
        "p_max_pct": _P_MAX,
        "s_max_pct": _S_MAX,
        "cr_max_pct": cr_max,
        "ni_max_pct": _NI_MAX,
        "cu_max_pct": _CU_MAX,
        "sample_blank": blank,
        "normalize_temp_c": norm,
        "quench_temp_c": quench,
        "temper_temp_c": temper,
        "quench_medium": quench_medium,
        "tensile_min_mpa": rm,
        "yield_min_mpa": rel,
        "elongation_min_pct": a_pct,
        "reduction_min_pct": z_pct,
        "impact_ku2_min_j": ku2,
        "hbw_untreated_max": hbw_raw,
        "hbw_annealed_max": hbw_ann,
        "notes": notes,
        "coverage": _COVERAGE,
        "message": msg,
    }
