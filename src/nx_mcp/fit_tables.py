"""GB/T 1800.1 (ISO 286-1) limit-deviation reference tables - embedded.

nx_query_fit_tolerance 的数据与计算层（纯 Python，零 NX 流量，NX 未启动
也可用）。覆盖边界是**刻意收窄**的：覆盖之外的代号/公称分段一律显式报
NX_FIT_NOT_IN_TABLE 并点名覆盖包络，绝不硬造（与 51 班"答案集必须可
解释"同款纪律——配合数值错了比查不到更危险）。

覆盖包络（v2，53 班）：
- IT 标准公差 IT1~IT18：公称 0 < D ≤ 500 mm（13 个主分段，标准值）。
- 孔侧：H（EI=0 基准）、JS（±IT/2）0~500；K/M/N/P/R/S 0~120——
  K/M/N 等级 3~8、P/R/S 等级 3~7 走**特殊规则** ES=-ei(同名轴)+Δ
  （Δ=ITn−IT(n−1)，由内嵌 IT 表直接推导，非独立数据）；K/N ≥9 特例
  ES=0、M ≥9 =−ei(m)、P/R/S ≥8 =−ei（一般规则，标准表直列值）；
  等级 1~2 不在表（Δ 未列），显式拒绝。
- 轴侧：h（es=0 基准）、js（±IT/2）0~500；c/d/e/f/g（间隙系列）0~120；
  k/m/n 0~120（**主段落**，与 IT 分段同界——中间段落仅 a~c 与 r~zc 使用，
  k/m/n 不用）；k 的基本偏差分级（IT4~IT7 一组）——本表仅收 k4~k7；
  p/r/s 0~120（细分段落，r/s 逐中间段落变值、p 恰与主段落同值）；
  t/u 24~50。

数值来源：GB/T 1800.1-2009（ISO 286-1）标准表值（GB/T 1800.3-1998
表 5-11/5-12 逐字核对）。**H/JS 与孔侧 K/M/N/P/R/S 已与 NX 自己的 ISO
表回显逐位对账**（NX12 对孔侧单代号计算真实表偏差；53 班前置探针
work/test_fitks_probe_20261121.py：Ø25×21 代号 + Ø40×6 代号，
26/27 calc= 逐位命中，1 处 MISMATCH 系探针期望表笔误非 NX 值错；
K9 回显 calc=none 属 NX 能力边界，标准值 ES=0 由表 5-12 >IT8 列钉死）。
轴侧为标准表值，由教科书经典值单测钉死。
**图面标注永远以 NX 为准**（nx_create_*_dimension fit_code= /
nx_set_dimension_fit）——本工具回答的是"这个配合会标成什么数/间隙还是
过盈"，不是绘图。

⚠ 53 班勘误（P0 数据修复）：45/52 班的 n 列错录为 [10,10,12,12]（即
>6~10=+10 与 >10~18=+12 的值错位套到 18~50 段）——标准轴 n 主段落为
10~18=+12、18~30=+15、30~50=+17、50~80=+20、80~120=+23。错值期间
n6@25 误报 +23/+10（真值 +28/+15）、n6@50 误报 +28/+12（真值 +33/+17）。
双重仲裁：教材 表 5-11 逐字核对 + NX 回显（N7@25 calc=-7/-28、
N7@40=-8/-33 反推 n 基 -15/-17 实锤）。已部署使用面只有
nx_query_fit_tolerance（52 班），无其它消费者。

分段语义：GB/T 1800 用 ">18~30"（D>18 且 D≤30）——边界值落在上段
（30 属于 >24~30 段，不属于 >30~40 段）。
"""

import re


class FitQueryError(Exception):
    """Carries an NX error code (NX_BAD_TOOL_PARAMS / NX_FIT_NOT_IN_TABLE)
    plus the human message; the MCP tool layer converts it to the
    MCPToolError envelope before any traffic."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- IT 表 --
# 13 主分段 × IT1..IT18，单位 μm（GB/T 1800.1 标准值）
_SEGMENTS_IT = [(0, 3), (3, 6), (6, 10), (10, 18), (18, 30), (30, 50),
                (50, 80), (80, 120), (120, 180), (180, 250), (250, 315),
                (315, 400), (400, 500)]
_IT_UM = [
    [0.8, 1.2, 2, 3, 4, 6, 10, 14, 25, 40, 60, 100, 140, 250, 400, 600, 1000, 1400],
    [1, 1.5, 2.5, 4, 5, 8, 12, 18, 30, 48, 75, 120, 180, 300, 480, 750, 1200, 1800],
    [1, 1.5, 2.5, 4, 6, 9, 15, 22, 36, 58, 90, 150, 220, 360, 580, 900, 1500, 2200],
    [1.2, 2, 3, 5, 8, 11, 18, 27, 43, 70, 110, 180, 270, 430, 700, 1100, 1800, 2700],
    [1.5, 2.5, 4, 6, 9, 13, 21, 33, 52, 84, 130, 210, 330, 520, 840, 1300, 2100, 3300],
    [1.5, 2.5, 4, 7, 11, 16, 25, 39, 62, 100, 160, 250, 390, 620, 1000, 1600, 2500, 3900],
    [2, 3, 5, 8, 13, 19, 30, 46, 74, 120, 190, 300, 460, 740, 1200, 1900, 3000, 4600],
    [2.5, 4, 6, 10, 15, 22, 35, 54, 87, 140, 220, 350, 540, 870, 1400, 2200, 3500, 5400],
    [3.5, 5, 8, 12, 18, 25, 40, 63, 100, 160, 250, 400, 630, 1000, 1600, 2500, 4000, 6300],
    [4.5, 7, 10, 14, 20, 29, 46, 72, 115, 185, 290, 460, 720, 1150, 1850, 2900, 4600, 7200],
    [6, 8, 12, 16, 23, 32, 52, 81, 130, 210, 320, 520, 810, 1300, 2100, 3200, 5200, 8100],
    [7, 9, 13, 18, 25, 36, 57, 89, 140, 230, 360, 570, 890, 1400, 2300, 3600, 5700, 8900],
    [8, 10, 15, 20, 27, 40, 63, 97, 155, 250, 400, 630, 970, 1550, 2500, 4000, 6300, 9700],
]

# ------------------------------------------------------- 基本偏差细分段 --
# 间隙系列轴字母的 es（负值，μm）——对齐 _FINE_120 的 13 个细分段
_FINE_120 = [(0, 3), (3, 6), (6, 10), (10, 14), (14, 18), (18, 24), (24, 30),
             (30, 40), (40, 50), (50, 65), (65, 80), (80, 100), (100, 120)]
_SHAFT_NEG = {
    "c": [-60, -70, -80, -95, -95, -110, -110, -120, -130, -140, -150, -170, -180],
    "d": [-20, -30, -40, -50, -50, -60, -60, -80, -80, -100, -100, -120, -120],
    "e": [-14, -20, -25, -32, -32, -40, -40, -50, -50, -60, -60, -72, -72],
    "f": [-6, -10, -13, -16, -16, -20, -20, -25, -25, -30, -30, -36, -36],
    "g": [-2, -4, -5, -6, -6, -7, -7, -9, -9, -10, -10, -12, -12],
}
# 过渡/过盈系列轴字母 k/m/n：主段落值（中间段落仅 a~c 与 r~zc 使用，
# k/m/n 与 IT 主分段同界）——0~120 前 8 个 IT 主分段
_MAIN_120 = _SEGMENTS_IT[:8]
_SHAFT_POS_MAIN = {
    # ⚠ 53 班勘误：旧表 n 的 18~50 错录 [10,10,12,12]（>6~10/+10 与
    # >10~18/+12 错位）；正确主段落值见下，双重仲裁见模块 docstring。
    "k": [0, 1, 1, 1, 2, 2, 2, 3],   # 仅 k4~k7（k 的基本偏差分级，k≥8 不在本表）
    "m": [2, 4, 6, 7, 8, 9, 11, 13],
    "n": [4, 8, 10, 12, 15, 17, 20, 23],
}
# 过盈系列 p/r/s：细分段落（r/s 逐中间段落变值；p 恰与主段落同值）0~120
_SHAFT_POS = {
    "p": [6, 12, 15, 18, 18, 22, 22, 26, 26, 32, 32, 37, 37],
    "r": [10, 15, 19, 23, 23, 28, 28, 34, 34, 41, 43, 51, 54],
    "s": [14, 19, 23, 28, 28, 35, 35, 43, 43, 53, 59, 71, 79],
}
# t/u 从 24 起（18~24 段不在本表，显式不覆盖）
_FINE_TU = [(24, 30), (30, 40), (40, 50)]
_SHAFT_TU = {
    "t": [41, 48, 54],
    "u": [54, 60, 70],
}

# 孔侧 K~S 的 Δ 特殊规则等级上限（GB/T 1800.1：K/M/N ≤IT8、P~ZC ≤IT7；
# Δ=ITn−IT(n−1) 由内嵌 IT 表直接推导，无需独立数据表）
_HOLE_DELTA_BAND = {"K": 8, "M": 8, "N": 8, "P": 7, "R": 7, "S": 7}

_COVERAGE = ("hole H, JS (0-500), K/M/N, P/R/S (0-120: grades 3-8 (K/M/N)"
             " / 3-7 (P/R/S) special rule ES=-ei+Δ, K/N >=IT9 ES=0,"
             " M >=IT9 =-ei(m), P/R/S >=IT8 =-ei); shaft h, js (0-500),"
             " c/d/e/f/g (0-120), k/m/n (0-120, k IT4-IT7 only), p/r/s"
             " (0-120), t/u (24-50); IT1-IT18 (0-500)")


def _segment_of(nominal: float, segments) -> tuple[int, float, float]:
    """Index + (lo, hi) of the ">lo~hi" segment holding nominal (hi 含)."""
    for i, (lo, hi) in enumerate(segments):
        if nominal > lo and nominal <= hi:
            return i, lo, hi
    raise FitQueryError(
        "NX_FIT_NOT_IN_TABLE",
        "nominal %.3f mm is outside the embedded table's segments (0 < D"
        " <= %.0f) - values outside the envelope are not guessed, consult"
        " GB/T 1800.1" % (nominal, segments[-1][1]))


def _segment_label(lo: float, hi: float) -> str:
    return "≤%.0f" % hi if lo == 0 else ">%.0f~%.0f" % (lo, hi)


def it_grade_um(nominal: float, grade: int) -> float:
    """Standard tolerance IT<grade> at nominal (μm)."""
    if not (0 < nominal <= 500):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be 0 < D <= 500 mm, got %r" % nominal)
    if not (1 <= grade <= 18):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "IT grade must be 1..18, got %r" % grade)
    seg, _, _ = _segment_of(nominal, _SEGMENTS_IT)
    return float(_IT_UM[seg][grade - 1])


_FIT_PART_RE = re.compile(r"^([A-Za-z]{1,2})(\d{1,2})$")


def _parse_part(part: str, side_hint: str) -> tuple[str, int]:
    """"H7" -> ("H", 7); "g6" -> ("g", 6). Case is significant (H hole vs
    h shaft, GB convention)."""
    m = _FIT_PART_RE.match(part.strip())
    if not m:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit=%r: each part must be <letter><grade 1-18> like H7 / g6 /"
            " JS9 / IT7, or a hole-basis pair H7/g6" % part)
    letters, grade = m.group(1), int(m.group(2))
    if letters.upper() == "IT":
        return "IT", grade
    if side_hint == "hole" and not letters[0].isupper():
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit=%r: the hole side of a pair uses an UPPERCASE letter (H7,"
            " JS9) - lowercase is the shaft side" % part)
    if side_hint == "shaft" and letters[0].isupper():
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit=%r: the shaft side of a pair uses a lowercase letter (g6,"
            " k6) - uppercase is the hole side" % part)
    return letters, grade


def _hole_ks_dev(nominal: float, letters: str, grade: int) -> tuple[float, float, str, float, str]:
    """Hole-side K/M/N/P/R/S: the Δ special rule (grades 3~IT8 for K/M/N,
    3~IT7 for P/R/S: ES = -ei(same-letter shaft) + Δ, Δ = ITn - ITn-1)
    above the band the general rule / standard special cases apply:
    K/N >=IT9: ES=0; M >=IT9: ES=-ei(m); P/R/S >=IT8: ES=-ei (direct).
    Grades 1~2 are not carried (Δ starts at IT3 in the standard)."""
    band = _HOLE_DELTA_BAND[letters]
    base_letter = letters.lower()
    if base_letter in _SHAFT_POS_MAIN:
        segs, vals = _MAIN_120, _SHAFT_POS_MAIN[base_letter]
    else:
        segs, vals = _FINE_120, _SHAFT_POS[base_letter]
    seg, _, _ = _segment_of(nominal, segs)
    seg_lbl = _segment_label(*segs[seg])
    base = float(vals[seg])
    it = it_grade_um(nominal, grade)
    if grade <= 2:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "%s%d: the hole deviation for grades 1~2 is not in the embedded"
            " table (the Δ special rule starts at grade 3, Δ=ITn-ITn-1;"
            " grades 3~%d use the special rule) - not guessed, consult"
            " GB/T 1800.1" % (letters, grade, band))
    if nominal <= 3:
        # ≤3mm：K/M/N/P/R/S 的基本偏差与公差等级无关（GB/T 1800.3-1998
        # 表 5-12 首行直列＝-ei(同名轴)：K 0 / M -2 / N -4 / P -6 /
        # R -10 / S -14；Δ 表在该段全零，同名配合等价在此段不成立，
        # "N>IT8 ES=0" 特例也仅限 >3~500mm——一律 -ei 全段正确）。
        # 区宽仍随等级（EI=ES-ITn）；0.0-base 避免 K 的 -0.0 渲染。
        return (0.0 - base, 0.0 - base - it, seg_lbl, it,
                "ES=-%.0fμm（%s 表值，≤3mm 等级无关）" % (base, base_letter))
    if grade <= band:
        delta = it - it_grade_um(nominal, grade - 1)
        es = -base + delta
        return (es, es - it, seg_lbl, it,
                "ES=-ei(%s=%+.0fμm)+Δ=IT%d-IT%d=%gμm（特殊规则）"
                % (base_letter, base, grade, grade - 1, delta))
    if letters in ("K", "N"):
        return (0.0, -it, seg_lbl, it,
                "ES=0（%s>IT%d 特例，标准表直列）" % (letters, band))
    if letters == "M":
        return (-base, -base - it, seg_lbl, it,
                "ES=-ei(m=%+.0fμm)（一般规则）" % base)
    return (-base, -base - it, seg_lbl, it,
            "ES=-%.0fμm（%s 表值）" % (base, base_letter))


def _letter_dev(nominal: float, letters: str, grade: int) -> tuple[float, float, str, float, str]:
    """(upper_dev_um, lower_dev_um, segment_label, it_um, fundamental_source)
    for one letter+grade.

    Hole rows: upper=ES, lower=EI. Shaft rows: upper=es, lower=ei."""
    it = it_grade_um(nominal, grade)
    if letters == "IT":
        raise FitQueryError("NX_BAD_TOOL_PARAMS", "IT is handled by the IT query path")
    # ---- hole side ----
    if letters == "H":
        return (it, 0.0, _segment_label(*_segment_of(nominal, _SEGMENTS_IT)[1:]), it,
                "EI=0（H 基准）")
    if letters == "JS":
        half = it / 2.0
        return (half, -half, _segment_label(*_segment_of(nominal, _SEGMENTS_IT)[1:]), it,
                "EI=ES 对称（JS ±IT/2）")
    if letters in _HOLE_DELTA_BAND:
        return _hole_ks_dev(nominal, letters, grade)
    if letters[0].isupper():
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "hole letter %r is not in the embedded table (hole side covers"
            " H, JS, K, M, N, P, R, S only); coverage: %s" % (letters, _COVERAGE))
    # ---- shaft side ----
    if letters == "h":
        return (0.0, -it, _segment_label(*_segment_of(nominal, _SEGMENTS_IT)[1:]), it,
                "es=0（h 基准）")
    if letters == "js":
        half = it / 2.0
        return (half, -half, _segment_label(*_segment_of(nominal, _SEGMENTS_IT)[1:]), it,
                "es=-ei 对称（js ±IT/2）")
    if letters in _SHAFT_NEG:
        seg, _, _ = _segment_of(nominal, _FINE_120)
        es = float(_SHAFT_NEG[letters][seg])
        return (es, es - it, _segment_label(*_FINE_120[seg]), it,
                "es=-%.0fμm（%s 表值）" % (abs(es), letters))
    if letters in _SHAFT_POS_MAIN:
        if letters == "k" and not (4 <= grade <= 7):
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "k's fundamental deviation is grade-banded (IT4-IT7 group)"
                " - this table carries k4~k7 only, higher grades are not"
                " guessed")
        seg, _, _ = _segment_of(nominal, _MAIN_120)
        ei = float(_SHAFT_POS_MAIN[letters][seg])
        return (ei + it, ei, _segment_label(*_MAIN_120[seg]), it,
                "ei=+%.0fμm（%s 表值，主段落）" % (ei, letters))
    if letters in _SHAFT_POS or letters in _SHAFT_TU:
        if letters in _SHAFT_POS:
            vals, fine_segs = _SHAFT_POS, _FINE_120
        else:
            vals, fine_segs = _SHAFT_TU, _FINE_TU
        seg, _, _ = _segment_of(nominal, fine_segs)
        ei = float(vals[letters][seg])
        return (ei + it, ei, _segment_label(*fine_segs[seg]), it,
                "ei=+%.0fμm（%s 表值）" % (ei, letters))
    raise FitQueryError(
        "NX_BAD_TOOL_PARAMS",
        "shaft letter %r is not in the embedded table; coverage: %s"
        " - values outside the envelope are not guessed, consult"
        " GB/T 1800.1" % (letters, _COVERAGE))


def _limits(nominal: float, upper_um: float, lower_um: float) -> tuple[float, float]:
    return nominal + upper_um / 1000.0, nominal + lower_um / 1000.0


def query_fit(nominal: float, fit: str) -> dict:
    """Compute limit rows (and the pair summary for hole-basis pairs).

    Returns a dict shaped for contracts.FitQueryResult; raises FitQueryError
    with NX_BAD_TOOL_PARAMS (syntax / range) or NX_FIT_NOT_IN_TABLE
    (outside the deliberate coverage envelope)."""
    if not (0 < nominal <= 500):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be 0 < D <= 500 mm, got %r" % nominal)
    fit_v = str(fit or "").strip()
    if not fit_v:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit= is required - H7 | g6 | JS9 | IT7 | H7/g6 (hole-basis pair)")
    parts = [p.strip() for p in fit_v.split("/") if p.strip()]
    if len(parts) > 2:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit=%r: at most two parts (hole/shaft), use H7/g6" % fit_v)

    # ---- pure IT-grade query ----
    letters0, grade0 = _parse_part(parts[0], "any")
    if letters0 == "IT":
        if len(parts) != 1:
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "IT query takes a single part (fit=IT7), not a pair")
        it = it_grade_um(nominal, grade0)
        seg, lo, hi = _segment_of(nominal, _SEGMENTS_IT)
        return {
            "status": "success",
            "query_nominal": nominal,
            "query_fit": fit_v,
            "query_kind": "it",
            "it_um": it,
            "rows": [],
            "pair": None,
            "coverage": _COVERAGE,
            "message": "IT%d @ %.3g mm (segment %s): %.4g μm (%.4g mm)"
                       % (grade0, nominal, _segment_label(lo, hi), it, it / 1000.0),
        }

    if len(parts) == 2:
        hole_l, hole_g = _parse_part(parts[0], "hole")
        shaft_l, shaft_g = _parse_part(parts[1], "shaft")
        if hole_l == "IT" or shaft_l == "IT":
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "IT queries take a single part - pair form is H7/g6")
    else:
        hole_l, hole_g = _parse_part(parts[0], "any")
        shaft_l, shaft_g = None, None

    def _row(letters, grade, role):
        up_um, lo_um, seg_lbl, it, fund = _letter_dev(nominal, letters, grade)
        up_mm, lo_mm = up_um / 1000.0, lo_um / 1000.0
        mx, mn = _limits(nominal, up_um, lo_um)
        return {
            "code": "%s%d" % (letters, grade),
            "role": role,
            "segment": seg_lbl,
            "it_um": it,
            "upper_um": up_um,
            "lower_um": lo_um,
            "upper_mm": up_mm,
            "lower_mm": lo_mm,
            "max_limit_mm": mx,
            "min_limit_mm": mn,
            "fundamental": fund,
        }

    rows = [_row(hole_l, hole_g, "hole" if hole_l[0:1].isupper() else "shaft")]
    if shaft_l is not None:
        rows.append(_row(shaft_l, shaft_g, "shaft"))

    pair = None
    if len(rows) == 2 and rows[0]["role"] == "hole" and rows[1]["role"] == "shaft":
        hole, shaft = rows
        ymax = hole["upper_um"] - shaft["lower_um"]   # ES - ei
        ymin = hole["lower_um"] - shaft["upper_um"]   # EI - es
        if ymin >= 0:
            kind, kind_cn = "clearance", "间隙配合"
            note = "最大间隙 %.4g mm / 最小间隙 %.4g mm" % (ymax / 1000.0, ymin / 1000.0)
        elif ymax <= 0:
            kind, kind_cn = "interference", "过盈配合"
            note = "最大过盈 %.4g mm / 最小过盈 %.4g mm" % (-ymin / 1000.0, -ymax / 1000.0)
        else:
            kind, kind_cn = "transition", "过渡配合"
            note = "最大间隙 %.4g mm / 最大过盈 %.4g mm" % (ymax / 1000.0, -ymin / 1000.0)
        pair = {
            "kind": kind,
            "kind_cn": kind_cn,
            "ymax_um": ymax,
            "ymin_um": ymin,
            "ymax_mm": ymax / 1000.0,
            "ymin_mm": ymin / 1000.0,
            "note": note,
        }

    def _fmt_row(r):
        return ("%s %s=%s%+.3f/%s%+.3f ( %.3f~%.3f )"
                % ("孔" if r["role"] == "hole" else "轴", r["code"],
                   "ES" if r["role"] == "hole" else "es", r["upper_mm"],
                   "EI" if r["role"] == "hole" else "ei", r["lower_mm"],
                   r["min_limit_mm"], r["max_limit_mm"]))

    msg = "Ø%g %s: %s" % (nominal, fit_v, " ; ".join(_fmt_row(r) for r in rows))
    if pair:
        msg += " -> %s（%s）" % (pair["kind_cn"], pair["note"])
    msg += "（GB/T 1800.1 参考表；图面标注以 NX fit_code 为准）"
    return {
        "status": "success",
        "query_nominal": nominal,
        "query_fit": fit_v,
        "query_kind": "limits",
        "it_um": None,
        "rows": rows,
        "pair": pair,
        "coverage": _COVERAGE,
        "message": msg,
    }
