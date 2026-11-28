"""GB/T 152.1-1988 (Fasteners - clearance holes for rivets 紧固件
铆钉用通孔) - embedded tables.

nx_query_rivet_hole 的数据层（纯 Python，零 NX 流量，NX 未启动也可
用）。回答的是铆接工序的钉孔钻头选择面："d=6 铆钉，钉孔钻多大？
粗装配呢？"（63 班落地——GB/T 152 系列 152.1/152.2/152.3/152.4/
152.5 五件的最后一块，openstd 官方确认 1988 版现行、代替 GB
152-1976）。

标准结构（GB/T 152.1-1988，1988-02-06 发布 1989-01-01 实施，覆盖
铆钉公称直径 0.6~36mm）：一张表，**两列两档装配**——精装配、粗装
配。⚠ 与 GB/T 5277 螺栓通孔的三档（H12/H13/H14）不同：本标准**无
中等装配列**；孔径亦**无公差带标注**（转录原件未见，区别于 5277，
不硬造）。表头说明：为使铆合时铆钉容易穿过钉孔，应使钉孔直径 d0
大于铆钉公称直径 d。两列覆盖错开：精装配列 d=0.6~16（19 行）、粗
装配列 d=10~36（11 行）——d<8 只精装配（原文注2），d=6/8 粗装配
列印空（三源一致），d≥18 只有粗装配。

数据多源仲裁（63 班，证据 work/tmp_gbt1521/，仓库外）：源1=
jlcfa 机械设计手册整本页（GB/T 152.1—1988 横排表，rowspan/colspan
网格程序化重建 30 格零手抄，parse_jlcfa_grid.py）；源2=164580
detail_255（30 格）；源3=mechtool 铆钉通孔页（30 格）——**三独立
转录逐格全同**（此前某 AI 摘要层报 jlcfa"10~16 粗装配缺失"系摘要
误读：原始 HTML 三源 11/13/15/17 俱在，裁决采原件文字层）。防错
网：精装配增量分段恒等式（d≤4 段 +0.1、5~8 段 +0.2、10~16 段
+0.3/+0.4/+0.5，段内一致段间单调不减）；粗装配增量分段恒等式
（10~18 段 +1.0、20~27 段 +1.5、30~36 段 +2.0）；重叠区 d=10~16
粗装配 > 精装配 4/4。

覆盖边界如实：nominal 出两档系列（1.8/9/40）→
NX_RIVET_HOLE_NOT_IN_TABLE 点名两档覆盖段并声明绝不借 5277、绝不
插值；nominal 在系列但所选档无值（精装配 d≥18 / 粗装配 d<10）→
同码点名该档覆盖段（该档印空不是 0 也不是插值）；fit=medium →
NX_BAD_TOOL_PARAMS 显式点名"本标准无中等装配列"（防 5277 三档习
惯串档）；nominal<=0 → NX_BAD_TOOL_PARAMS。
"""

from .fit_tables import FitQueryError

# 铆钉公称直径 -> d0 精装配（GB/T 152.1-1988 表，精装配列 d=0.6~16
# 共 19 行；由三源对账钉值，单位 mm）
_RIVET_FINE_ROWS = {
    0.6: 0.7,
    0.7: 0.8,
    0.8: 0.9,
    1.0: 1.1,
    1.2: 1.3,
    1.4: 1.5,
    1.6: 1.7,
    2.0: 2.1,
    2.5: 2.6,
    3.0: 3.1,
    3.5: 3.6,
    4.0: 4.1,
    5.0: 5.2,
    6.0: 6.2,
    8.0: 8.2,
    10.0: 10.3,
    12.0: 12.4,
    14.0: 14.5,
    16.0: 16.5,
}

# 铆钉公称直径 -> d0 粗装配（粗装配列 d=10~36 共 11 行）
_RIVET_COARSE_ROWS = {
    10.0: 11.0,
    12.0: 13.0,
    14.0: 15.0,
    16.0: 17.0,
    18.0: 19.0,
    20.0: 21.5,
    22.0: 23.5,
    24.0: 25.5,
    27.0: 28.5,
    30.0: 32.0,
    36.0: 38.0,
}

_FITS = {
    "fine": {"cn": "精装配", "rows": _RIVET_FINE_ROWS,
             "cover": "d=0.6~16（19 行）"},
    "coarse": {"cn": "粗装配", "rows": _RIVET_COARSE_ROWS,
               "cover": "d=10~36（11 行）"},
}

_ALL_NOMINALS = sorted(set(_RIVET_FINE_ROWS) | set(_RIVET_COARSE_ROWS))

_COMMON_NOTES = (
    "表头说明（原文）：为使铆合时铆钉容易穿过钉孔，应使钉孔直径 d0 "
    "大于铆钉公称直径 d",
    "原文注1：钉孔尽量采用钻孔，尤其是受变载荷的铆缝；也可先冲"
    "（留 3~5mm 余量）后钻，既经济又能保证孔的质量；冲孔孔壁有冲剪"
    "痕迹及硬化裂纹，只用于不重要的铆接",
    "原文注2：铆钉直径 d 小于 8mm 时，一般只选用精装配通孔尺寸",
    "两列覆盖错开：精装配列 d=0.6~16，粗装配列 d=10~36（d=6/8 粗"
    "装配列印空、d≥18 精装配列印空——三源一致，不插值）",
    "本标准仅精/粗两档且孔径无公差带标注（转录原件未见——区别于 "
    "GB/T 5277 螺栓通孔的三档 H12/H13/H14，不硬造公差带）",
    "GB/T 152.1-1988（1988-02-06 发布、1989-01-01 实施，代替 GB "
    "152-1976）——openstd 官方确认现行",
    "GB/T 152 系列指路（本件为系列最后一块）：152.2 沉头螺钉用沉孔"
    "（nx_query_countersink）、152.3 圆柱头用沉孔（nx_query_"
    "counterbore）、152.4 六角头螺栓和六角螺母用沉孔（nx_query_"
    "spotface）、152.5 沉头木螺钉用沉孔（nx_query_wood_screw_"
    "countersink）、5277 螺栓和螺钉通孔（nx_query_clearance_hole）",
)


def _fmt(v) -> str:
    return "%g" % v


def _norm_fit(fit) -> str:
    f = str(fit or "").strip().lower()
    if f in _FITS:
        return f
    if f == "medium":
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit='medium': GB/T 152.1-1988 has NO 中等装配 column "
            "(unlike GB/T 5277's three-fit row) - only fine（精装配）"
            "| coarse（粗装配）; default is fine")
    raise FitQueryError(
        "NX_BAD_TOOL_PARAMS",
        "fit=%r: must be one of fine（精装配，缺省）| coarse（粗装"
        "配）- GB/T 152.1-1988 carries exactly these two columns" % fit)


def query_rivet_hole(nominal: float, fit: str = "fine") -> dict:
    """One GB/T 152.1-1988 rivet-hole row for an exact-nominal rivet
    size + assembly column (d0 in mm - 1e-6 window, never fuzzy).
    Raises FitQueryError with NX_BAD_TOOL_PARAMS (bad fit - note the
    standard has NO medium column; nominal<=0) or
    NX_RIVET_HOLE_NOT_IN_TABLE (nominal outside both columns, or in
    the series but the chosen column prints empty - fine covers
    d=0.6~16, coarse covers d=10~36; never an interpolation and never
    a borrowed GB/T 5277 value)."""
    fit_key = _norm_fit(fit)
    nominal = float(nominal)
    if not (nominal > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the 铆钉公称直径 in mm (e.g. 6 for a "
            "d6 rivet hole row), got %r" % nominal)

    spec = _FITS[fit_key]
    series = "/".join(_fmt(s) for s in _ALL_NOMINALS)
    hit = None
    for size in _ALL_NOMINALS:
        if abs(size - nominal) <= 1e-6:
            hit = size
            break
    if hit is None:
        raise FitQueryError(
            "NX_RIVET_HOLE_NOT_IN_TABLE",
            "nominal=d%s has no row in the embedded GB/T 152.1-1988 "
            "series (%s mm; 精装配列 covers d=0.6~16, 粗装配列 covers "
            "d=10~36) - no guessing outside the standard, never borrow "
            "GB/T 5277 bolt-hole values and never interpolate between "
            "nominals" % (_fmt(nominal), series))

    d0 = spec["rows"].get(hit)
    if d0 is None:
        raise FitQueryError(
            "NX_RIVET_HOLE_NOT_IN_TABLE",
            "nominal=d%s is a series size but the %s column prints "
            "EMPTY in GB/T 152.1-1988 (%s covers %s; the other column "
            "is the one carrying d%s) - the empty cell is not a 0 and "
            "not an interpolation; follow the drawing / company spec"
            % (_fmt(hit), spec["cn"], fit_key, spec["cover"],
               _fmt(hit)))

    msg = ("GB/T 152.1-1988 铆钉用通孔：铆钉 d=%s —— %s 钉孔 d0=%s"
           "（钻孔优先；本标准孔径无公差带标注）。"
           % (_fmt(hit), spec["cn"], _fmt(d0)))
    other = [k for k in _FITS if k != fit_key][0]
    if hit in _FITS[other]["rows"]:
        msg += "同规格%s列 d0=%s。" % (
            _FITS[other]["cn"], _fmt(_FITS[other]["rows"][hit]))
    else:
        msg += "%s列本规格无值（列覆盖 %s）。" % (
            _FITS[other]["cn"], _FITS[other]["cover"])
    return {
        "status": "success",
        "nominal": hit,
        "fit": fit_key,
        "fit_cn": spec["cn"],
        "d0_mm": d0,
        "notes": list(_COMMON_NOTES),
        "coverage": ("GB/T 152.1-1988 表：铆钉公称直径 %s mm 共 %d 个"
                     "系列规格（精装配列 19 行 d=0.6~16、粗装配列 11 "
                     "行 d=10~36，仅两档无中等装配）"
                     % (series, len(_ALL_NOMINALS))),
        "message": msg,
    }
