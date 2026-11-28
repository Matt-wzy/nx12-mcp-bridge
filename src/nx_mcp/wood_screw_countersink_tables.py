"""GB/T 152.5-2014 (Fasteners - countersinks for countersunk head
wood screws 紧固件 沉头木螺钉用沉孔) - embedded tables.

nx_query_wood_screw_countersink 的数据层（纯 Python，零 NX 流量，NX 未启动
也可用）。回答的是钻/锪工序的木螺钉沉孔面："公称直径 d=5 的沉头木螺钉，
锥口锪多大、锪多深、底孔钻多大？"（62 班落地——沉孔家族最后一块，
152.2-2014 前言把木螺钉沉孔移出至本标准）。

标准结构（GB/T 152.5-2014，2014-06-24 发布 2015-03-01 实施，部分代替
GB/T 152.2-1988，2022 复审继续有效）：一张表 13 行，公称规格
1.6/2/2.5/3/3.5/4/4.5/5/5.5/6/7/8/10，覆盖沉头/半沉头木螺钉。
图1 锥角 90°±1° + 同轴度框格 ◎ φIT12|A；表1 六列：dh min(公称)/max
（通孔，公差带 H13——原文脚注）、Dc min(公称)/max（沉孔大端口径的
**公差区间**，不是 1988 的 d2(H13) 单值）、t≈（锪孔深度近似值）。
第3章标记"沉孔 GB/T 152.5-<公称规格>"，第4章图纸表示按图2。

数据多源仲裁（62 班，证据 work/tmp_gbt1525/，仓库外）：
- 源1（仲裁者）：国标电子书库官方原件 5 页试阅页的 pdf2htmlEX 文字层
  （official_page*.page + CSS 坐标）——parse_official_table.py 逐格
  程序化重建 13 行零手抄，official_bg3.jpg 400dpi 目检确认（含末行
  21.9/22.23/5.8 与唯一脚注"公差带为 H13"）；
- 源2：renrendoc WebFetch 转录（12 行，末行与其 t≈ 已在该转录中缺失
  ——留空不猜，逐格程序化对账全同）；antpedia PDF 副本封面/前言/
  图2 与官方一致（其 PDF 未含表1页，不作数值源）；
- 防错网：dh max−dh min == IT13 带（按 dh min 所在尺寸段）、
  Dc max−Dc min == IT13 带（按 Dc min 所在尺寸段，末行 0.33 亦命中）
  ——均取 src/nx_mcp/fit_tables.py 同源数据；dh min 列 12/13 行 ==
  GB/T 5277 中等装配（src/nx_mcp/clearance_hole_tables.py 同源），
  5.5 为木螺钉专用规格，5277 无 M5.5（本标准无注b，官方表照录）；
  90° 锥口软量级：以 Dc max 校验 ±0.3、以 Dc min 校验 ±0.4
  （t≈ 为近似值，8/10 行的 min 带差 0.35，照录官方值）。

覆盖边界如实：公称规格出表（1.8/12/非系列值）→
NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE 点名 13 档系列并声明绝不搬
1988 旧值、绝不插值；nominal<=0 → NX_BAD_TOOL_PARAMS。
"""

from .fit_tables import FitQueryError

# 公称规格 -> (dh min(=公称), dh max, Dc min(=公称), Dc max, t≈)
# 由 parse_official_table.py 解析官方原件文字层 + generate_table.py 生成，
# 零手抄；单位 mm。
_WOOD_SCREW_COUNTERSINK_ROWS = {
    1.6: (1.8, 1.94, 3.7, 3.88, 1.0),
    2.0: (2.4, 2.54, 4.5, 4.68, 1.2),
    2.5: (2.9, 3.04, 5.4, 5.58, 1.4),
    3.0: (3.4, 3.58, 6.6, 6.82, 1.7),
    3.5: (3.9, 4.08, 7.7, 7.92, 2.0),
    4.0: (4.5, 4.68, 8.6, 8.82, 2.2),
    4.5: (5.0, 5.18, 10.1, 10.37, 2.7),
    5.0: (5.5, 5.68, 11.2, 11.47, 3.0),
    5.5: (6.0, 6.18, 12.1, 12.37, 3.2),
    6.0: (6.6, 6.82, 13.2, 13.47, 3.5),
    7.0: (7.6, 7.82, 15.3, 15.57, 4.0),
    8.0: (9.0, 9.22, 17.3, 17.57, 4.5),
    10.0: (11.0, 11.27, 21.9, 22.23, 5.8),
}
_NOMINALS = tuple(_WOOD_SCREW_COUNTERSINK_ROWS)

_COMMON_NOTES = (
    "沉孔锥角 90°±1°（图1）——锪钻/钻孔角度按此执行",
    "图1 形位公差框格 ◎（同轴度符号）φIT12|A：沉孔对基准 A（通孔）"
    "的同轴度要求（照录框格，数值由设计按公称尺寸取带）",
    "表1 原文脚注：dh 公差带为 H13；dh min 即公称尺寸，dh max = "
    "dh min + IT13 带（按 dh min 所在尺寸段取）",
    "Dc 沉孔大端口径在 2014 版是 min(公称)~max 公差区间，不是 "
    "GB/T 152.2-1988 的 d2(H13) 单值；按 max 控制锥口上限",
    "t≈ 是表1 的锪孔深度近似值，不是自由尺寸：90° 锥口的 "
    "(Dc−dh)/2 可作量级校验（8/10 行与 Dc min 差 0.35，官方照录）",
    "dh min 列 12/13 行与 GB/T 5277 中等装配系列逐位一致；公称规格 "
    "5.5 为木螺钉专用系列、dh=6.0，5277 无 M5.5（本标准表1 无对应"
    "注b，官方值照录）",
    "标记：沉孔 GB/T 152.5-<公称规格>（第3章）；图纸表示方法按图2"
    "（第4章）",
    "GB/T 152.5-2014（2014-06-24 发布、2015-03-01 实施）部分代替 "
    "GB/T 152.2-1988，木螺钉沉孔从 152.2 分出；2022 复审继续有效。",
    "GB/T 152 系列指路：152.2 沉头螺钉用沉孔（nx_query_countersink）、"
    "152.3 圆柱头用沉孔（nx_query_counterbore）、152.4 六角头螺栓和"
    "六角螺母用沉孔（nx_query_spotface）、5277 螺栓和螺钉通孔"
    "（nx_query_clearance_hole）",
)


def _fmt(v) -> str:
    return "%g" % v


def query_wood_screw_countersink(nominal: float) -> dict:
    """One GB/T 152.5-2014 表1 row for an exact-nominal wood-screw size
    (公称规格 in mm - 1e-6 window, never fuzzy). Raises FitQueryError
    with NX_BAD_TOOL_PARAMS (nominal<=0) or
    NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE (outside the 13-size series -
    never a fabricated 1988 value and never an interpolated row)."""
    nominal = float(nominal)
    if not (nominal > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the 木螺钉公称规格 in mm (e.g. 5 for the "
            "GB/T 152.5-5 wood-screw countersink row), got %r" % nominal)

    series = "/".join(_fmt(size) for size in _NOMINALS)
    hit = None
    for size in _NOMINALS:
        if abs(size - nominal) <= 1e-6:
            hit = size
            break
    if hit is None:
        raise FitQueryError(
            "NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE",
            "nominal=%s has no row in the embedded GB/T 152.5-2014 表1 "
            "series (%s mm, 13 sizes) - never borrow GB/T 152.2-1988 "
            "values (152.5 partially replaces it) and never interpolate "
            "between nominals; follow the drawing / company spec"
            % (_fmt(nominal), series))

    dh_min, dh_max, dc_min, dc_max, t_appr = \
        _WOOD_SCREW_COUNTERSINK_ROWS[hit]
    msg = ("GB/T 152.5-2014 沉头木螺钉用沉孔：公称规格 d=%s —— 通孔 "
           "d1 %s~%s（min=公称，H13）、沉孔大端 Dc %s~%s、锥孔深度 "
           "t≈%s；锥角 90°±1°。锪锥口按 Dc 控制、深度参照 t≈。标记："
           "沉孔 GB/T 152.5-%s"
           % (_fmt(hit), _fmt(dh_min), _fmt(dh_max), _fmt(dc_min),
              _fmt(dc_max), _fmt(t_appr), _fmt(hit)))
    return {
        "status": "success",
        "nominal": hit,
        "d1_min_mm": dh_min,
        "d1_max_mm": dh_max,
        "dc_min_mm": dc_min,
        "dc_max_mm": dc_max,
        "t_approx_mm": t_appr,
        "notes": list(_COMMON_NOTES),
        "coverage": ("GB/T 152.5-2014 表1：木螺钉公称规格 %s mm 共 "
                     "%d 行（沉头/半沉头木螺钉用，90°锥口）"
                     % (series, len(_NOMINALS))),
        "message": msg,
    }
