"""GB/T 1144-2001 (Straight-sided splines 矩形花键尺寸、公差和检验)
basic size series tables - embedded.

nx_query_spline 的数据层（纯 Python，零 NX 流量，NX 未启动也可用）。
回答的是工艺员花键加工工序前的查询："图面标 6×23×28×6 的矩形花键，
小径 23 属轻系列还是中系列？倒角/圆角多大？展成法加工的 d1/a 参考值
多少？"（v1 尺寸系列面，57 班之二落地，56/57 班交接候选）。

标准结构（GB/T 1144-2001，2001-12-17 发布 2002-06-01 实施，
std.samr.gov.cn 证实现行）：矩形花键**小径定心**（定心精度高、稳定
性好，可用磨削方法消除热处理变形——三源同印），基本尺寸系列分轻系列
（d 23~112 共 15 规格）与中系列（d 11~112 共 20 规格），标记
N×d×D×B（键数×小径×大径×键宽）。本表按小径 d 索引，行内：规格
N×d×D×B + 倒角 c + 圆角 r + 参考列 d1 min/α min（**d1 和 α 值仅适用
于展成法加工**——三源同印的表注，d1 为拉削/插削参考直径、α 为键槽
根部参考尺寸）。

数据三源仲裁（57 班之二，证据存 work/tmp_spline/）：
- 源1：laparvalve.cn 键和键连接标准页（平铺逐行）；
- 源2：机械工程师设计手册 GB/T 1144 页（inkcad new05252，rowspan
  结构保留——56 班 new05233 同手册系）；
- 源3：嘉立创 FA 机械设计手册 5-3-32（jlcfa，rowspan 结构保留）。
inkcad/jlcfa 的 rowspan 合并格展开后与 laparvalve 平铺逐格对账：
**轻/中系列 15+20 行规格与 c/r/d1/α 全同**；三处 laparvalve 转录错
按双源仲裁钉死：
① d=92 B：laparvalve 印 "10×92×98×11"（同错两处轻/中），inkcad +
  jlcfa 均印 **B=14**（B 系列递进 12(72/82)→14(92)→16(102) 佐证）；
② d=72 中系列 d1：laparvalve 印 67.7，inkcad + jlcfa 均印 **67.4**
  （中系列 d1−d 差值 −4.3~−5.0 波动带内 67.4 与邻行更一致）；
③ d=56 轻系列 B：laparvalve 印 "×l0"（字母 l 混入的 OCR 错），
  inkcad + jlcfa 均印 **10**。
c/r 列是合并格（rowspan 跨多行），HTML 渲染只在首行出现——展开归属
按 inkcad/jlcfa 双源 rowspan 结构逐格钉死（56 班"扁平化解析错挂合并
格"一课的应用面）。

覆盖边界与不硬造纪律：非公称小径（22、24、120）报
NX_SPLINE_NOT_IN_TABLE 点名系列；d≤0 → NX_BAD_TOOL_PARAMS。
**v1 刻意不收录公差带选用表与位置度/对称度公差表**——laparvalve 有
转载但公差带表的精密传动行分档语义两份二手转述口径不一致（H7 控间隙
vs 拉削工艺分档），单源数据错了比查不到更危险（54 班长度矩阵先例同
款）：notes 指路 GB/T 1144-2001 原文表，标注格式只给三源同印的规格
标记 N×d×D×B，公差带代号标记绝不拼凑。内花键长度系列另有 GB/T
10081-2005（现行），notes 指路。本工具是**查询面**：花键的实际加工
以图面标注与工艺卡为准。
"""

from .fit_tables import FitQueryError

# ------------------------------------------------------- 轻系列（d 23~112）--
# (d, N, D, B, c, r, d1_min, a_min)——d1/α 仅展成法加工（参考列）
_LIGHT_ROWS = [
    (23, 6, 26, 6, 0.2, 0.1, 22.0, 3.5),
    (26, 6, 30, 6, 0.3, 0.2, 24.5, 3.8),
    (28, 6, 32, 7, 0.3, 0.2, 26.6, 4.0),
    (32, 8, 36, 6, 0.3, 0.2, 30.3, 2.7),
    (36, 8, 40, 7, 0.3, 0.2, 34.4, 3.5),
    (42, 8, 46, 8, 0.3, 0.2, 40.5, 5.0),
    (46, 8, 50, 9, 0.3, 0.2, 44.6, 5.7),
    (52, 8, 58, 10, 0.4, 0.3, 49.6, 4.8),
    (56, 8, 62, 10, 0.4, 0.3, 53.5, 6.5),
    (62, 8, 68, 12, 0.4, 0.3, 59.7, 7.3),
    (72, 10, 78, 12, 0.4, 0.3, 69.6, 5.4),
    (82, 10, 88, 12, 0.4, 0.3, 79.3, 8.5),
    # ⚠ laparvalve 印 B=11（同错两处），inkcad+jlcfa 双证 B=14（B 系列
    # 递进 12→14→16 佐证）——勘误行钉死防"修"回
    (92, 10, 98, 14, 0.4, 0.3, 89.6, 9.9),
    (102, 10, 108, 16, 0.4, 0.3, 99.6, 11.3),
    (112, 10, 120, 18, 0.5, 0.4, 108.8, 10.5),
]

# ------------------------------------------------------- 中系列（d 11~112）--
_MEDIUM_ROWS = [
    (11, 6, 14, 3, 0.2, 0.1, None, None),
    (13, 6, 16, 3.5, 0.2, 0.1, None, None),
    (16, 6, 20, 4, 0.3, 0.2, 14.4, 1.0),
    (18, 6, 22, 5, 0.3, 0.2, 16.6, 1.0),
    (21, 6, 25, 5, 0.3, 0.2, 19.5, 2.0),
    (23, 6, 28, 6, 0.3, 0.2, 21.2, 1.2),
    (26, 6, 32, 6, 0.4, 0.3, 23.6, 1.2),
    (28, 6, 34, 7, 0.4, 0.3, 25.8, 1.4),
    (32, 8, 38, 6, 0.4, 0.3, 29.4, 1.0),
    (36, 8, 42, 7, 0.4, 0.3, 33.4, 1.0),
    (42, 8, 48, 8, 0.4, 0.3, 39.4, 2.5),
    (46, 8, 54, 9, 0.5, 0.4, 42.6, 1.4),
    (52, 8, 60, 10, 0.5, 0.4, 48.6, 2.5),
    (56, 8, 65, 10, 0.5, 0.4, 52.0, 2.5),
    (62, 8, 72, 12, 0.6, 0.5, 57.7, 2.4),
    # ⚠ laparvalve 印 d1=67.7，inkcad+jlcfa 双证 67.4——勘误行钉死
    (72, 10, 82, 12, 0.6, 0.5, 67.4, 1.0),
    (82, 10, 92, 12, 0.6, 0.5, 77.0, 2.9),
    (92, 10, 102, 14, 0.6, 0.5, 87.3, 4.5),
    (102, 10, 112, 16, 0.6, 0.5, 97.7, 6.2),
    (112, 10, 125, 18, 0.6, 0.5, 106.2, 4.1),
]

_COVERAGE = ("GB/T 1144-2001 basic size series (N x d x D x B, minor-"
             "diameter centered): light series d 23-112 (15 sizes,"
             " N=6/8/10), medium series d 11-112 (20 sizes, N=6/8/10);"
             " c/r chamfer-corner, d1min/amin reference values for"
             " generating-method machining only. Tolerance-zone"
             " selection / position-symmetry tables NOT embedded (v1:"
             " see the standard).")


def _fmt(v) -> str:
    if v is None:
        return "-"
    return ("%g" % v)


def _row_of_d(rows, d: float, series_cn: str):
    for row in rows:
        if abs(row[0] - d) <= 1e-6:
            return row
    ds = "|".join(_fmt(r[0]) for r in rows)
    raise FitQueryError(
        "NX_SPLINE_NOT_IN_TABLE",
        "minor diameter d=%s mm has no row in the embedded GB/T 1144-"
        "2001 %s series (d=%s) - no guessing outside the standard"
        % (_fmt(d), series_cn, ds))


def _row_dict(row) -> dict:
    d, n, big_d, b, c, r, d1, a = row
    return {
        "spec": "%dx%sx%sx%s" % (n, _fmt(d), _fmt(big_d), _fmt(b)),
        "n_keys": n,
        "d_mm": float(d),
        "D_mm": float(big_d),
        "B_mm": float(b),
        "c_mm": float(c),
        "r_mm": float(r),
        "d1_min_mm": float(d1) if d1 is not None else None,
        "a_min_mm": float(a) if a is not None else None,
    }


def query_spline(d: float) -> dict:
    """One GB/T 1144-2001 basic-size-series lookup by minor diameter;
    raises FitQueryError with NX_BAD_TOOL_PARAMS (d<=0) or
    NX_SPLINE_NOT_IN_TABLE (non-nominal d). Both series rows come back
    (the light series has no row below d=23 - returned as None with an
    explicit note, never a guessed row)."""
    d = float(d)
    if not (d > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "d= must be the spline minor diameter in mm (exact nominal"
            " of GB/T 1144-2001), got %r" % d)
    light = None
    medium = None
    light_miss = None
    try:
        light = _row_dict(_row_of_d(_LIGHT_ROWS, d, "轻系列"))
    except FitQueryError as exc:
        if abs(d - 11.0) <= 1e-6 or abs(d - 13.0) <= 1e-6 or \
                abs(d - 16.0) <= 1e-6 or abs(d - 18.0) <= 1e-6 or \
                abs(d - 21.0) <= 1e-6:
            light_miss = ("轻系列自 d=23 起：d=%s mm 无轻系列规格行"
                          "（中系列行见 medium）——不硬造" % _fmt(d))
        else:
            raise
    medium = _row_dict(_row_of_d(_MEDIUM_ROWS, d, "中系列"))

    notes = [
        "矩形花键采用小径定心：定心精度高、稳定性好，可用磨削方法消除"
        "热处理变形（GB/T 1144-2001）",
        "d1（最小）与 α（最小）为参考值，仅适用于展成法加工（表注）",
        "花键标记：规格 N×d×D×B（键数×小径×大径×键宽，GB/T 1144-2001）",
        "公差带选用（内花键 d/D/B、外花键滑动/紧滑动/固定联结）与位置"
        "度/对称度公差见 GB/T 1144-2001 原文表——本工具 v1 未收录，"
        "请勿按二手转述拼凑公差带代号",
        "内花键长度系列另有 GB/T 10081-2005（现行）",
    ]
    if light_miss:
        notes.append(light_miss)

    spec_parts = []
    if light is not None:
        spec_parts.append("轻系列 %s" % light["spec"])
    spec_parts.append("中系列 %s" % medium["spec"])
    msg = ("GB/T 1144-2001 矩形花键基本尺寸系列：小径 d=%s mm → %s；"
           "倒角 c/圆角 r 按行回显；d1/α 为展成法参考值（中系列见行内）"
           "。标注：花键 %s"
           % (_fmt(d), "、".join(spec_parts),
              medium["spec"] if medium else "-"))
    if medium and medium["d1_min_mm"] is None:
        msg = msg.replace("，d1/α 为展成法参考值（中系列见行内）", "")
    msg += "（GB/T 1144-2001；花键加工以图面标注与工艺卡为准）"

    return {
        "status": "success",
        "query_d": d,
        "light": light,
        "medium": medium,
        "notes": notes,
        "coverage": _COVERAGE,
        "message": msg,
    }
