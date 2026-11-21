"""GB/T 152.3-1988 (Fasteners - counterbores for hexagon socket head
screws and slotted cheese head screws 紧固件 圆柱头用沉孔) - embedded
tables.

nx_query_counterbore 的数据层（纯 Python，零 NX 流量，NX 未启动
也可用）。回答的是钻/锪工序最常查的沉孔面："M6 内六角圆柱头螺钉，
过孔钻多大？沉孔多大、多深？表面上要锪平到多大？"（59 班之二落地，
工艺向自选——紧固件沉孔三部曲的圆柱头件，CNC/夹具板最常用的
GB/T 70 内六角圆柱头螺钉就在本标准）。

标准结构（GB/T 152.3-1988，1988-02-06 发布 1989-01-01 实施，
代替 GB 152-76 有关部分，openstd 官方页面证实现行——AI 摘要
"152.3-2014" 经 openstd std_list 核查证伪，152.2 现行版本才是
2014）：两张表按螺钉头型分——表1 适用 GB 70 内六角圆柱头螺钉
（16 规格 M1.6~M36）、表2 适用 GB/T 6190、GB/T 6191（内六角花形
圆柱头螺钉）及 GB 65（开槽圆柱头螺钉）（9 规格 M4~M20）。每规格
四列：d2 沉孔直径、t 沉孔深度、d3（图1 中 d2 沉孔与 d1 通孔之间
标注的直径——标准无文字定义，小规格印"—"照录置空）、d1 通孔
直径；注：尺寸 d1、d2 和 t 的公差带均为 H13。

覆盖边界如实：d3 在 M12 以下（表1）/M12 以下（表2）印"—"——
置空 + note 点名绝不编造；nominal 出表（如表2 无 M1.6~M3、两表
皆无 M42+）NX_COUNTERBORE_NOT_IN_TABLE 点名系列；nominal<=0/
head 非法 → NX_BAD_TOOL_PARAMS。

数据三源仲裁（59 班之二，证据存 work/tmp_gbt152/）：
- 源1（仲裁者）：GB/T 152.3-1988 官方原件 2 页扫描 PDF（shguqiao
  aid=857 直出——57 班 aid= 直链课复用，UDC/代替 GB 152-76 有关
  部分/1988-01-26 批准（封面页脚）/1989-01-01 实施俱全）——表1/
  表2 逐页目检钉死；
- 源2：164580 detail_193 全文转录（raw HTML 30 行）——两表逐格
  全同（含两处 H13 注）；
- 源3：嘉立创FA机械设计手册 jlcfa 5-1-43（现行 FA 手册，标题即
  "GB/T152.3—1988"）——逐格全同，唯一分歧 d3 M30 印 "6"（官方
  原件钉 36——孤例 OCR 丢字，且 d3 序列 24/28/36/42 递进自洽）。
本班同时核实的三部曲现状（v2 候选留档）：152.2 现行版本为
GB/T 152.2-2014（openstd std_list 官方确认，jlcfa 5-1-44 的
152.2-1988 表值已过时不采用）；152.4 版本（1988 vs AI 摘要
自称 2020）未核实，不落地。
"""

from .fit_tables import FitQueryError

# 表1：GB 70 内六角圆柱头螺钉（16 规格）
_SOCKET_SIZES = (1.6, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0,
                 12.0, 14.0, 16.0, 20.0, 24.0, 30.0, 36.0)
# 每规格 (d2 沉孔直径, t 沉孔深度, d3 过渡直径|None, d1 通孔直径)
_SOCKET_ROWS = {
    1.6: (3.3, 1.8, None, 1.8),
    2.0: (4.3, 2.3, None, 2.4),
    2.5: (5.0, 2.9, None, 2.9),
    3.0: (6.0, 3.4, None, 3.4),
    4.0: (8.0, 4.6, None, 4.5),
    5.0: (10.0, 5.7, None, 5.5),
    6.0: (11.0, 6.8, None, 6.6),
    8.0: (15.0, 9.0, None, 9.0),
    10.0: (18.0, 11.0, None, 11.0),
    12.0: (20.0, 13.0, 16.0, 13.5),
    14.0: (24.0, 15.0, 18.0, 15.5),
    16.0: (26.0, 17.5, 20.0, 17.5),
    20.0: (33.0, 21.5, 24.0, 22.0),
    24.0: (40.0, 25.5, 28.0, 26.0),
    30.0: (48.0, 32.0, 36.0, 33.0),
    36.0: (57.0, 38.0, 42.0, 39.0),
}

# 表2：GB/T 6190、GB/T 6191 及 GB 65（9 规格）
_CHEESE_SIZES = (4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 20.0)
_CHEESE_ROWS = {
    4.0: (8.0, 3.2, None, 4.5),
    5.0: (10.0, 4.0, None, 5.5),
    6.0: (11.0, 4.7, None, 6.6),
    8.0: (15.0, 6.0, None, 9.0),
    10.0: (18.0, 7.0, None, 11.0),
    12.0: (20.0, 8.0, 16.0, 13.5),
    14.0: (24.0, 9.0, 18.0, 15.5),
    16.0: (26.0, 10.5, 20.0, 17.5),
    20.0: (33.0, 12.5, 24.0, 22.0),
}

_HEADS = {
    "socket": {
        "cn": "内六角圆柱头螺钉（GB 70）",
        "table": 1,
        "sizes": _SOCKET_SIZES,
        "rows": _SOCKET_ROWS,
        "note": "表1 适用于 GB 70 用的圆柱头沉孔尺寸（3.1 条）",
    },
    "cheese": {
        "cn": "开槽圆柱头螺钉（GB 65）与内六角花形圆柱头螺钉"
              "（GB/T 6190 4.8 级 / GB/T 6191 8.8 级）",
        "table": 2,
        "sizes": _CHEESE_SIZES,
        "rows": _CHEESE_ROWS,
        "note": "表2 适用于 GB 6190、GB 6191 及 GB 65 用的圆柱头"
                "沉孔尺寸（3.2 条）",
    },
}

_COMMON_NOTES = (
    "尺寸 d1、d2 和 t 的公差带均为 H13（表注）",
    "d1=通孔直径、d2=沉孔直径、t=沉孔深度（图1）；d3 为图1 中 d2 "
    "沉孔与 d1 通孔之间标注的直径，标准无文字定义——列值照录，"
    "小规格印“—”处置空点名绝不编造",
    "GB/T 152.3-1988（1988-02-06 发布、1989-01-01 实施，代替 "
    "GB 152-76 有关部分）——openstd 官方页面证实现行",
    "沉头螺钉（90° 沉孔）用沉孔另见 GB/T 152.2-2014、六角头螺栓和"
    "六角螺母用沉孔另见 GB/T 152.4（本工具 v1 只收录圆柱头件）",
)


def _fmt(v) -> str:
    return "%g" % v


def _norm_head(head) -> str:
    h = str(head or "").strip().lower()
    if h not in _HEADS:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "head=%r: must be one of socket（GB 70 内六角圆柱头螺钉，"
            "表1）| cheese（GB 65 开槽圆柱头螺钉与 GB/T 6190/6191 "
            "内六角花形圆柱头螺钉，表2）" % head)
    return h


def query_counterbore(nominal: float, head: str = "socket") -> dict:
    """One GB/T 152.3-1988 cylindrical-head counterbore row: nominal
    (thread M size in mm, exact-nominal - 1e-6 window, never fuzzy) +
    head (socket = GB 70 内六角圆柱头螺钉 表1 16 sizes, default;
    cheese = GB 65 开槽圆柱头 / GB/T 6190/6191 内六角花形圆柱头 表2
    9 sizes). Raises FitQueryError with NX_BAD_TOOL_PARAMS (bad head,
    nominal<=0) or NX_COUNTERBORE_NOT_IN_TABLE (nominal not in the
    chosen table's series). d3 cells the standard prints as "—" come
    back null with an explicit note - never a fabricated value."""
    head_key = _norm_head(head)
    spec = _HEADS[head_key]
    rows = spec["rows"]
    nominal = float(nominal)
    if not (nominal > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the thread M size in mm (e.g. 6 for M6), "
            "got %r" % nominal)

    hit = None
    for size in spec["sizes"]:
        if abs(size - nominal) <= 1e-6:
            hit = size
            break
    if hit is None:
        series = "/".join(_fmt(s) for s in spec["sizes"])
        raise FitQueryError(
            "NX_COUNTERBORE_NOT_IN_TABLE",
            "nominal=M%s has no row in the embedded GB/T 152.3-1988 表%d"
            " %s series (%s mm) - no guessing outside the standard; "
            "M-size not made? try head= or check the drawing's screw "
            "standard" % (_fmt(nominal), spec["table"], spec["cn"],
                          series))

    d2, t, d3, d1 = rows[hit]
    notes = list(_COMMON_NOTES) + [spec["note"]]
    msg = ("GB/T 152.3-1988 圆柱头用沉孔：表%d %s，M%s —— 沉孔直径 "
           "d2=%s、沉孔深度 t=%s、通孔直径 d1=%s（均 H13）%s。过孔按 "
           "d1 选钻头、沉孔按 d2/t 加工。"
           % (spec["table"], spec["cn"], _fmt(hit), _fmt(d2), _fmt(t),
              _fmt(d1),
              ("、d3=%s" % _fmt(d3)) if d3 is not None
              else "、d3 该规格印“—”无值"))
    if d3 is None:
        notes.append(
            "d3 在 M%s 印“—”（表%d 该列小规格无值）——置空点名绝不"
            "编造；需要该部位尺寸时按图1 部位自行决定工艺过渡"
            % (_fmt(hit), spec["table"]))
    return {
        "status": "success",
        "head": head_key,
        "head_cn": spec["cn"],
        "table": spec["table"],
        "nominal": hit,
        "d2_mm": d2,
        "t_mm": t,
        "d3_mm": d3,
        "d1_mm": d1,
        "notes": notes,
        "coverage": ("GB/T 152.3-1988 表%d %s：%s mm 共 %d 规格"
                     % (spec["table"], spec["cn"], series_of(spec),
                        len(spec["sizes"]))),
        "message": msg,
    }


def series_of(spec) -> str:
    return "/".join(_fmt(s) for s in spec["sizes"])
