"""GB/T 152.4-1988 (Fasteners - counterbores for hexagon bolts and
nuts 紧固件 六角头螺栓和六角螺母用沉孔) - embedded tables.

nx_query_spotface 的数据层（纯 Python，零 NX 流量，NX 未启动也可
用）。回答的是钻/锪工序的六角头螺栓/螺母锪平面："M12 六角头螺栓/
螺母，锪平到多大、通孔钻多大？"（60 班落地，工艺向自选——沉孔三
部曲的锪平件；夹具板/型材连接最常用的 GB/T 5782/5783 六角头螺栓
与 GB/T 6170 螺母的过孔+锪平就在本标准）。

标准结构（GB/T 152.4-1988，1988-02-06 发布 1989-01-01 实施，
openstd 官方页面证实现行——AI 摘要"152.4-2020"经 std_list 直查
证伪，59 班之二同款版本课）：一张表 28 规格 M1.6~M64，三列——
d2（沉孔/锪平直径，H15 公差带）、d3（图面标注的介于 d2 沉孔与
d1 通孔之间的直径——标准无文字定义，M12 以下印"—"照录置空）、
d1（通孔直径，H13）。⚠ 本标准无数值 t 列：锪平深度由工艺保证
（转录表注："尺寸 t 只要保证能制出与通孔轴线垂直的圆平面即可"
——机械设计手册系转录，单源转录注），与 152.3 的圆柱头沉孔
（t 为数值列）不同。

数据多源仲裁（60 班，证据存 work/tmp_gbt152b/）：
- 源1：嘉立创FA机械设计手册 jlcfa 5-1-42（标题即 152.4-1988）；
- 源2：mechtool.cn 通孔与沉孔页（摘自 GB/T 152.4-1988，含表注）；
  两独立转录 28 规格 x 3 列 84 格逐格全同；AI 搜索摘要六格
  （M6/M8/M10/M12/M16/M20）逐格吻合——摘要只当线索不作源（58 班
  一课）；
- 结构恒等式（防错网）：d1 列 28 格 == GB/T 5277 中等装配系列逐位
  全同（164580 detail_16 + mechtool 同页 5277 表双源转录互证）；
  d3 与 152.3 官方原件仲裁值同规格重叠（M12=16/M14=18/M16=20/
  M20=24）逐位全同；d2 ≥ 六角对边 s（M6 13≥10、M12 26≥18、
  M20 40≥30、M64 125≥95）恒成立——锪平须容纳螺栓头/螺母。
官方原件状态：openstd 登录墙内（D5），本件以"双独立转录全同+
三重结构恒等式"按 55 班先例落地；后续若取到官方原件可补钉。

覆盖边界如实：nominal 出表 → NX_SPOTFACE_NOT_IN_TABLE 点名系列
（M1.6~M64）；nominal<=0 → NX_BAD_TOOL_PARAMS。
"""

from .fit_tables import FitQueryError

# 螺纹规格 -> (d2 锪平直径 H15, d3|None, d1 通孔直径 H13)
_SPOTFACE_ROWS = {
    1.6: (5.0, None, 1.8),
    2.0: (6.0, None, 2.4),
    2.5: (8.0, None, 2.9),
    3.0: (9.0, None, 3.4),
    4.0: (10.0, None, 4.5),
    5.0: (11.0, None, 5.5),
    6.0: (13.0, None, 6.6),
    8.0: (18.0, None, 9.0),
    10.0: (22.0, None, 11.0),
    12.0: (26.0, 16.0, 13.5),
    14.0: (30.0, 18.0, 15.5),
    16.0: (33.0, 20.0, 17.5),
    18.0: (36.0, 22.0, 20.0),
    20.0: (40.0, 24.0, 22.0),
    22.0: (43.0, 26.0, 24.0),
    24.0: (48.0, 28.0, 26.0),
    27.0: (53.0, 33.0, 30.0),
    30.0: (61.0, 36.0, 33.0),
    33.0: (66.0, 39.0, 36.0),
    36.0: (71.0, 42.0, 39.0),
    39.0: (76.0, 45.0, 42.0),
    42.0: (82.0, 48.0, 45.0),
    45.0: (89.0, 51.0, 48.0),
    48.0: (98.0, 56.0, 52.0),
    52.0: (107.0, 60.0, 56.0),
    56.0: (112.0, 68.0, 62.0),
    60.0: (118.0, 72.0, 66.0),
    64.0: (125.0, 76.0, 70.0),
}
_NOMINALS = tuple(_SPOTFACE_ROWS)

_COMMON_NOTES = (
    "适用：六角头螺栓（GB/T 5782/5783 等）和六角螺母（GB/T 6170 等）"
    "用沉孔——d2 为头/螺母支承面的锪平直径（H15）",
    "本标准无数值 t 列：锪平深度由工艺保证，能制出与通孔轴线垂直的"
    "圆平面即可（机械设计手册系转录表注——单源转录注）",
    "d3 为图面标注的介于 d2 沉孔与 d1 通孔之间的直径，标准无文字"
    "定义——列值照录，M12 以下印“—”处置空点名绝不编造",
    "d1 与 GB/T 5277 中等装配系列逐位一致（H13）——过孔钻头按 d1 选",
    "GB/T 152.4-1988（1988-02-06 发布、1989-01-01 实施）——openstd "
    "官方页面证实现行",
    "GB/T 152 系列指路：152.2 沉头螺钉用沉孔 90° 锥口"
    "（nx_query_countersink，2014 现行）、152.3 圆柱头用沉孔"
    "（nx_query_counterbore）、5277 螺栓和螺钉通孔",
)


def _fmt(v) -> str:
    return "%g" % v


def query_spotface(nominal: float) -> dict:
    """One GB/T 152.4-1988 hex-bolt/nut spot-face row for an exact
    nominal (thread M size in mm - 1e-6 window, never fuzzy).
    Raises FitQueryError with NX_BAD_TOOL_PARAMS (nominal<=0) or
    NX_SPOTFACE_NOT_IN_TABLE (nominal outside M1.6~M64)."""
    nominal = float(nominal)
    if not (nominal > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the thread M size in mm (e.g. 12 for "
            "M12), got %r" % nominal)

    series = "/".join(_fmt(s) for s in _NOMINALS)
    hit = None
    for size in _NOMINALS:
        if abs(size - nominal) <= 1e-6:
            hit = size
            break
    if hit is None:
        raise FitQueryError(
            "NX_SPOTFACE_NOT_IN_TABLE",
            "nominal=M%s has no row in the embedded GB/T 152.4-1988 "
            "series (%s mm) - no guessing outside the standard"
            % (_fmt(nominal), series))

    d2, d3, d1 = _SPOTFACE_ROWS[hit]
    notes = list(_COMMON_NOTES)
    msg = ("GB/T 152.4-1988 六角头螺栓和六角螺母用沉孔：M%s —— 锪平 "
           "直径 d2=%s（H15）、通孔直径 d1=%s（H13）%s。锪平按 d2、"
           "过孔钻头按 d1 选，深度保证垂直圆平面。"
           % (_fmt(hit), _fmt(d2), _fmt(d1),
              ("、d3=%s" % _fmt(d3)) if d3 is not None
              else "、d3 该规格印“—”无值"))
    if d3 is None:
        notes.append(
            "d3 在 M%s 印“—”（该列小规格无值）——置空点名绝不编造"
            % _fmt(hit))
    return {
        "status": "success",
        "nominal": hit,
        "d2_mm": d2,
        "d3_mm": d3,
        "d1_mm": d1,
        "notes": notes,
        "coverage": ("GB/T 152.4-1988 表：M%s mm 共 %d 规格"
                     % (series, len(_NOMINALS))),
        "message": msg,
    }
