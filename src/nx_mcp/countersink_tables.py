"""GB/T 152.2-2014 (Fasteners - countersinks for countersunk head
screws 紧固件 沉头螺钉用沉孔) - embedded tables.

nx_query_countersink 的数据层（纯 Python，零 NX 流量，NX 未启动
也可用）。回答的是钻/锪工序的 90° 沉头沉孔面："M4 沉头螺钉，锥口
锪多大、锪多深、底孔钻多大？"（60 班落地，工艺向自选——沉孔三部
曲的锥口件；152.3 圆柱头沉孔已在 59 班之二落地 nx_query_counterbore）。

标准结构（GB/T 152.2-2014，2014-06-24 发布 2015-03-01 实施，
部分代替 GB/T 152.2-1988，修改采用 ISO 15065:2005）：沉孔 90°±1°
锥口（图1），一张表 11 行按公称规格 1.6~10，同时覆盖沉头/半沉头
螺钉（M）与沉头/半沉头自攻螺钉（ST）——同一行双螺纹规格共用；
dh（通孔）与 Dc（沉孔口径）均给出 min(=公称)/max 双值，t≈ 为锪孔
深度近似值。⚠ 与 1988 版语义不同：2014 的 Dc 是公差区间
（min~max）而非 1988 的 d2(H13) 单值；2014 取消 M12/M14/M16/M20
规格、增加 5.5（自攻专用）——前言官方变化陈述，查 M12+ 沉头沉孔
本标准无行（NOT_IN_TABLE 点名，绝不搬 1988 旧值）。

数据多源仲裁（60 班，证据存 work/tmp_gbt152b/）：
- 源1（仲裁者）：GB/T 152.2-2014 官方原件 5 页扫描 PDF（faiusrd
  CDN 直出——57 班 shguqiao aid= 同一存档系，封面部分代替 1988/
  前言变化陈述/表1 逐行 400dpi 目检钉死）；
- 源2：164580 info_72369 全文转录——11 行逐格全同（含注a/注b）；
- 恒等式（防错网）：dh min 列 10 格 == GB/T 5277 中等装配系列
  （164580 detail_16 与 mechtool 双源转录全同；5.5 行 dh=6.00 官方
  注b 点名 5277 无此尺寸——照录）；dh max 列 11 格 == dh min +
  H13 IT 带逐位可推导（1~3:0.14、3~6:0.18、6~10:0.22、10~18:0.27
  ——53 班 fit IT 表同源）。
图1 随行：90°±1° 锥角（带公差）；形位公差框格 ◎（同轴度符号）
φIT12|A——沉孔对基准 A（通孔）的同轴度要求（照录框格不推算数值）；
第4/5章：标记 "沉孔 GB/T 152.2-<公称规格>" 与图纸标注方法。

覆盖边界如实：公称规格出表（1.6~10 之外含 M12+）→
NX_COUNTERSINK_NOT_IN_TABLE 点名系列并注名 2014 取消 M12~M20；
nominal<=0 → NX_BAD_TOOL_PARAMS。
"""

from .fit_tables import FitQueryError

# 公称规格 -> (M 螺纹规格, ST 螺纹规格|None, dh min, dh max,
#              Dc min, Dc max, t≈)
# dh min = 公称（GB/T 5277 中等装配系列，H13；5.5 行 6.00 官方注b
# 5277 无此尺寸）；ST 规格 = 同行共用的沉头自攻螺钉规格
_COUNTERSINK_ROWS = {
    1.6: ("M1.6", None, 1.80, 1.94, 3.6, 3.7, 0.95),
    2.0: ("M2", "ST2.2", 2.40, 2.54, 4.4, 4.5, 1.05),
    2.5: ("M2.5", None, 2.90, 3.04, 5.5, 5.6, 1.35),
    3.0: ("M3", "ST2.9", 3.40, 3.58, 6.3, 6.5, 1.55),
    3.5: ("M3.5", "ST3.5", 3.90, 4.08, 8.2, 8.4, 2.25),
    4.0: ("M4", "ST4.2", 4.50, 4.68, 9.4, 9.6, 2.55),
    5.0: ("M5", "ST4.8", 5.50, 5.68, 10.40, 10.65, 2.58),
    5.5: (None, "ST5.5", 6.00, 6.18, 11.50, 11.75, 2.88),
    6.0: ("M6", "ST6.3", 6.60, 6.82, 12.60, 12.85, 3.13),
    8.0: ("M8", "ST8", 9.00, 9.22, 17.30, 17.55, 4.28),
    10.0: ("M10", "ST9.5", 11.00, 11.27, 20.0, 20.3, 4.65),
}
_NOMINALS = tuple(_COUNTERSINK_ROWS)

# dh max - dh min 的 H13 IT 带（53 班 fit_tables IT 数据同源，用于
# 单测恒等式：1~3mm IT13=0.14、3~6=0.18、6~10=0.22、10~18=0.27）

_COMMON_NOTES = (
    "沉孔锥角 90°±1°（图1）——锪钻/钻孔角度按此执行",
    "图1 形位公差框格 ◎（同轴度符号）φIT12|A：沉孔对基准 A（通孔）"
    "的同轴度要求，公差按 IT12（框格照录，数值由设计按公称尺寸取带）",
    "dh 按 GB/T 5277 中等装配系列的规定，公差带为 H13（表1 注a）；"
    "公称规格 5.5 的 dh=6.0 GB/T 5277 中无此尺寸（表1 注b）",
    "标记：头部形状符合 GB/T 5279 沉头螺钉用沉孔的标记由本部分编号"
    "和公称规格组成，如螺纹规格 M4（或自攻 ST4.2）用沉孔标记为 "
    "沉孔 GB/T 152.2-4（第4章）；图纸表示方法按图 2（第5章）",
    "GB/T 152.2-2014（2014-06-24 发布、2015-03-01 实施）部分代替 "
    "GB/T 152.2-1988，修改采用 ISO 15065:2005；与 1988 相比取消 "
    "M12/M14/M16/M20 规格、增加 5.5 规格，木螺钉沉孔移出至 "
    "GB/T 152.5（前言）",
    "GB/T 152 系列指路：152.3 圆柱头用沉孔（nx_query_counterbore）、"
    "152.4 六角头螺栓和六角螺母用沉孔（nx_query_spotface）、"
    "5277 螺栓和螺钉通孔",
)


def _fmt(v) -> str:
    return "%g" % v


def query_countersink(nominal: float) -> dict:
    """One GB/T 152.2-2014 countersink row for an exact-nominal size
    (公称规格 in mm - 1e-6 window, never fuzzy; the row covers both
    the M screw and the ST self-tapping thread sharing that size).
    Raises FitQueryError with NX_BAD_TOOL_PARAMS (nominal<=0) or
    NX_COUNTERSINK_NOT_IN_TABLE (nominal outside 1.6~10 - the 2014
    edition cancelled M12/M14/M16/M20, never fabricate the 1988
    values)."""
    nominal = float(nominal)
    if not (nominal > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the 公称规格 in mm (e.g. 4 for the M4 "
            "countersink row), got %r" % nominal)

    series = "/".join(_fmt(s) for s in _NOMINALS)
    hit = None
    for size in _NOMINALS:
        if abs(size - nominal) <= 1e-6:
            hit = size
            break
    if hit is None:
        raise FitQueryError(
            "NX_COUNTERSINK_NOT_IN_TABLE",
            "nominal=%s has no row in the embedded GB/T 152.2-2014 表1 "
            "series (%s mm) - no guessing outside the standard; the "
            "2014 edition cancelled M12/M14/M16/M20 (前言), so larger "
            "countersunk sizes carry no current-standard row - follow "
            "the drawing / company spec"
            % (_fmt(nominal), series))

    m_spec, st_spec, dh_min, dh_max, dc_min, dc_max, t_appr = \
        _COUNTERSINK_ROWS[hit]
    threads = "、".join(s for s in (m_spec, st_spec) if s)
    msg = ("GB/T 152.2-2014 沉头螺钉用沉孔：公称规格 %s（%s）—— 通孔 "
           "dh %s~%s（min=公称，H13）、沉孔口径 Dc %s~%s、锥孔深度 "
           "t≈%s；锥角 90°±1°。锪锥口按 Dc 控制、深度参照 t≈。标记："
           "沉孔 GB/T 152.2-%s"
           % (_fmt(hit), threads, _fmt(dh_min), _fmt(dh_max),
              _fmt(dc_min), _fmt(dc_max), _fmt(t_appr), _fmt(hit)))
    notes = list(_COMMON_NOTES)
    return {
        "status": "success",
        "nominal": hit,
        "thread_m": m_spec,
        "thread_st": st_spec,
        "dh_min_mm": dh_min,
        "dh_max_mm": dh_max,
        "dc_min_mm": dc_min,
        "dc_max_mm": dc_max,
        "t_approx_mm": t_appr,
        "notes": notes,
        "coverage": ("GB/T 152.2-2014 表1：公称规格 %s mm 共 %d 行"
                     "（M 沉头螺钉与 ST 自攻螺钉同行共用；2014 取消 "
                     "M12~M20）" % (series, len(_NOMINALS))),
        "message": msg,
    }
