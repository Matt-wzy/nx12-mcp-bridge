"""GB/T 6403.5-2008 (Grinding-wheel relief grooves 砂轮越程槽) reference
tables - embedded.

nx_query_relief_groove 的数据层（纯 Python，零 NX 流量，NX 未启动也可
用）。回答的是工艺员磨削工序前的查询："磨外圆的轴，轴径 Ø25，砂轮
越程槽开多宽、多深、槽底圆角多大；磨内圆/端面用哪个宽度；燕尾/矩形
导轨的越程槽怎么选"。轴工艺结构查询套装（配合/键槽/中心孔/越程槽）
的收口件（55 班交接候选，56 班落地）。

五张表（GB/T 6403.5-2008，代替 1986 版，std.samr.gov.cn/openstd 证实
现行；2008 相对 1986 为编辑性修改 + 图3 角度标记勘误，表值同）：
- 表1 回转面及端面（图1 a~f 六型式共用 9 列）：a)磨外圆 槽宽=b1；
  b)磨内圆 槽宽=b2；c)磨外端面/d)磨内端面 轴向槽宽=b1、径向槽深=h；
  e)磨外圆及端面 两腿均 b1；f)磨内圆及端面 圆柱腿=b2、端面腿=b1。
  d 行按直径分 4 段（≤10 / >10~50 / >50~100 / >100），段内 2~3 列可选
  （2.3 条：磨削数个直径的工件可用同一规格；2.4 条：大直径允许选
  小规格——段内任选不判错）。
- 表2 平面（图2）：b 2/3/4/5 → r；槽深 H=0.5~1.0（图注）。
- 表3 V形（图3）：b 2/3/4/5 → h、r。
- 表4 燕尾导轨（图4，α=30°~60°）：H 系列 ≤5|6|8|10|12|16|20|25|32|
  40|50|63|80 分 6 组 → b=h、r。
- 表5 矩形导轨（图5，45°）：H 系列 8|10|12|16|20|25|32|40|50|63|80|
  100 分 4 组 → b、h、r。

数据三源仲裁（56 班，证据存 work/tmp_relief/）：
- 官方标准 PDF 扫描件（faiusrd 存档 gb6403.5_2008.pdf，6 页逐页目检；
  表格跨列结构按 300dpi 像素分行/列线坐标逐格钉死——表1 b2/h/r/d 各
  行分格线 x 坐标与表注 r≤3h 自洽）；
- mechtool.cn GB/T 6403.5-1986 全文 HTML（colspan 结构逐行提取）；
- ml21.com 砂轮越程槽页（colspan 结构）。
三源值系列与跨列结构全同；两处转录分歧裁决：
① 重印本 PDF 表1 d 行漏印">"符号（600dpi 确认只有"～10/10~50/50~100/
  100"）——按 mechtool/ml21 的"＞10～50/＞50～100/＞100"+ 分段边界
  不重不漏逻辑钉回（54/55 班排印勘误同款纪律）；
② ml21 表1 d 行多出一个空格（～10 少含 b1=0.6 列）——官方扫描 d 行
  分格线（466-1031 跨 3 列）+ mechtool ～10 colspan=6/16 全宽钉死
  ～10 含 b1=0.6/1.0/1.6 三列；
③ 1986 版注2"r＜3h"与 2008 版"r≦3h"按现行 2008 取 ≤（mechtool 系
  1986 旧版文本）。
表4 首段官方 2008 印"≤5"（600dpi 目检；mechtool 1986 印"＜5"）——
按 2008 取 ≤5。

覆盖外绝不硬造：表2/表3 槽宽 b 非公称（2/3/4/5 之外）报
NX_RELIEF_GROOVE_NOT_IN_TABLE；表4 H 非系列值（0<H≤5 之外须为 6/8/
10/12/16/20/25/32/40/50/63/80 精确公称）同名报错；表5 H 非系列值
（8/10/12/16/20/25/32/40/50/63/80/100）同名报错；表1 直径分段全域
覆盖（任意 d>0 有段）无 NOT_IN_TABLE 面。
本工具是**查询面**：越程槽的实际加工以图面标注与工艺卡为准。
"""

from .fit_tables import FitQueryError

# ------------------------------------------------- 表1 回转面及端面 --------
# 9 列，每列 (b1, b2, h, r, 直径段)。跨列关系按官方扫描像素分格钉死：
# b2 3.0/4.0/5.0 各跨 2 列；h/r 0.2/0.5、0.4/1.0 各跨 2 列、0.3/0.8 单列；
# d ≤10 跨前 3 列、>10~50 与 >50~100、>100 各跨 2 列。
_T1_SEGMENTS = ("≤10", ">10~50", ">50~100", ">100")

_T1_COLUMNS = [
    # (列序, b1, b2, h, r, 段序号 0~3)
    (1, 0.6, 2.0, 0.1, 0.2, 0),
    (2, 1.0, 3.0, 0.2, 0.5, 0),
    (3, 1.6, 3.0, 0.2, 0.5, 0),
    (4, 2.0, 4.0, 0.3, 0.8, 1),
    (5, 3.0, 4.0, 0.4, 1.0, 1),
    (6, 4.0, 5.0, 0.4, 1.0, 2),
    (7, 5.0, 5.0, 0.6, 1.6, 2),
    (8, 8.0, 8.0, 0.8, 2.0, 3),
    (9, 10.0, 10.0, 1.2, 3.0, 3),
]

# 图1 a~f 六型式（kind= 单字母，与标准图号一一对应）
_T1_KINDS = {
    "A": "磨外圆",
    "B": "磨内圆",
    "C": "磨外端面",
    "D": "磨内端面",
    "E": "磨外圆及端面",
    "F": "磨内圆及端面",
}

# ------------------------------------------------- 表2 平面 ----------------
# (行序, b, r)  槽深 H=0.5~1.0（图2 注）
_T2_ROWS = [
    (1, 2.0, 0.5),
    (2, 3.0, 1.0),
    (3, 4.0, 1.2),
    (4, 5.0, 1.6),
]

# ------------------------------------------------- 表3 V形 -----------------
# (行序, b, h, r)
_T3_ROWS = [
    (1, 2.0, 1.6, 0.5),
    (2, 3.0, 2.0, 1.0),
    (3, 4.0, 2.5, 1.2),
    (4, 5.0, 3.0, 1.6),
]

# ------------------------------------------------- 表4 燕尾导轨 ------------
# (组序, H 段文本, b=h, r, 组内精确系列值；首组 0<H≤5 为区间)
# α=30°~60°（图4；2008 版修正 1986 图3 角度标记错误）
_T4_GROUPS = [
    (1, "≤5", 1.0, 0.5, None),   # 区间组：0<H≤5 全覆盖
    (2, "6~8", 2.0, 0.5, (6.0, 8.0)),
    (3, "10~16", 3.0, 1.0, (10.0, 12.0, 16.0)),
    (4, "20~32", 4.0, 1.6, (20.0, 25.0, 32.0)),
    (5, "40~63", 5.0, 1.6, (40.0, 50.0, 63.0)),
    (6, "80", 6.0, 2.0, (80.0,)),
]

# ------------------------------------------------- 表5 矩形导轨 ------------
# (组序, H 段文本, b, h, r, 组内精确系列值)
_T5_GROUPS = [
    (1, "8~16", 2.0, 1.6, 0.5, (8.0, 10.0, 12.0, 16.0)),
    (2, "20~40", 3.0, 2.0, 1.0, (20.0, 25.0, 32.0, 40.0)),
    (3, "50~63", 5.0, 3.0, 1.6, (50.0, 63.0)),
    (4, "80~100", 8.0, 5.0, 2.0, (80.0, 100.0)),
]

_TABLES_CN = {
    1: "回转面及端面",
    2: "平面",
    3: "V形",
    4: "燕尾导轨",
    5: "矩形导轨",
}

_COVERAGE = (
    "GB/T 6403.5-2008: 表1 回转面及端面 d 分段 ≤10/>10~50/>50~100/>100"
    "（kind=A磨外圆|B磨内圆|C磨外端面|D磨内端面|E磨外圆及端面|F磨内圆及"
    "端面）; 表2 平面 b=2|3|4|5; 表3 V形 b=2|3|4|5; 表4 燕尾导轨 H=≤5|"
    "6|8|10|12|16|20|25|32|40|50|63|80; 表5 矩形导轨 H=8|10|12|16|20|"
    "25|32|40|50|63|80|100")


def _fmt(v: float) -> str:
    # 4 -> "4"、4.25 -> "4.25"（标记与消息里的紧凑数）
    return ("%g" % v)


def _t1_columns_of_segment(seg_idx: int) -> list:
    return [c for c in _T1_COLUMNS if c[5] == seg_idx]


def _segment_index(d: float) -> int:
    if d <= 10.0:
        return 0
    if d <= 50.0:
        return 1
    if d <= 100.0:
        return 2
    return 3


def _t1_width_note(kind_v: str, col) -> str:
    """Per-kind interpretation of the column's width fields (图1a~f)."""
    _i, b1, b2, h, r, _seg = col
    if kind_v == "A":
        return "槽宽=b1=%s、槽深=h=%s、槽底圆角=r=%s" % (
            _fmt(b1), _fmt(h), _fmt(r))
    if kind_v == "B":
        return "槽宽=b2=%s、槽深=h=%s、槽底圆角=r=%s" % (
            _fmt(b2), _fmt(h), _fmt(r))
    if kind_v in ("C", "D"):
        return "轴向槽宽=b1=%s、径向槽深=h=%s、槽底圆角=r=%s" % (
            _fmt(b1), _fmt(h), _fmt(r))
    if kind_v == "E":
        return "圆柱腿宽=b1=%s、端面腿宽=b1=%s、槽深=h=%s、圆角=r=%s" % (
            _fmt(b1), _fmt(b1), _fmt(h), _fmt(r))
    # F
    return "圆柱腿宽=b2=%s、端面腿宽=b1=%s、槽深=h=%s、圆角=r=%s" % (
        _fmt(b2), _fmt(b1), _fmt(h), _fmt(r))


def _notes(table: int) -> list[str]:
    if table == 1:
        return [
            "注1：越程槽内二直线相交处，不允许产生尖角",
            "注2：越程槽深度 h 与圆弧半径 r，要满足 r≤3h（2008 版；1986 版"
            "印 r＜3h）",
            "2.3 条：磨削具有数个直径的工件时，可使用同一规格的越程槽",
            "2.4 条：直径 d 值大的零件，允许选择小规格的砂轮越程槽",
            "2.5 条：砂轮越程槽的尺寸公差和表面粗糙度根据该零件的结构、"
            "性能确定",
        ]
    if table == 2:
        return [
            "槽深 H=0.5~1.0（图2 注）",
            "注1：越程槽内二直线相交处，不允许产生尖角（表1 注1 同源）",
        ]
    if table == 3:
        return [
            "V 形槽斜角由刀具/导轨设计确定（图3；2008 版修正了 1986 版图3"
            "的角度标记错误）",
            "注1：越程槽内二直线相交处，不允许产生尖角（表1 注1 同源）",
        ]
    if table == 4:
        return [
            "燕尾导轨斜角 α=30°~60°（图4）",
            "H 为燕尾导轨高度系列（优先数系）；0<H≤5 整段同一规格，其余"
            "按系列精确值分组",
            "注1：越程槽内二直线相交处，不允许产生尖角（表1 注1 同源）",
        ]
    return [
        "矩形导轨砂轮越程槽（图5，越程槽斜面 45°）",
        "H 为矩形导轨高度系列（优先数系），按系列精确值分组",
        "注1：越程槽内二直线相交处，不允许产生尖角（表1 注1 同源）",
    ]


def _t1_row_of_segment(d: float) -> tuple[int, list]:
    """表1 直径分段查询：任意 d>0 都落在某段（分段全域覆盖），返回
    (段序号, 段内全部列)。段内各列都合法（2.3/2.4 条），由工艺员按
    砂轮宽度与结构选。"""
    seg = _segment_index(d)
    return seg, _t1_columns_of_segment(seg)


def _t2_row_of(b: float) -> tuple:
    for row in _T2_ROWS:
        if abs(row[1] - b) <= 1e-6:
            return row
    raise FitQueryError(
        "NX_RELIEF_GROOVE_NOT_IN_TABLE",
        "平面砂轮越程槽 b=%s mm is not a nominal of the embedded"
        " GB/T 6403.5-2008 表2 series (b=2|3|4|5) - no guessing outside"
        " the standard" % _fmt(b))


def _t3_row_of(b: float) -> tuple:
    for row in _T3_ROWS:
        if abs(row[1] - b) <= 1e-6:
            return row
    raise FitQueryError(
        "NX_RELIEF_GROOVE_NOT_IN_TABLE",
        "V形砂轮越程槽 b=%s mm is not a nominal of the embedded"
        " GB/T 6403.5-2008 表3 series (b=2|3|4|5) - no guessing outside"
        " the standard" % _fmt(b))


def _t4_group_of(h: float) -> tuple:
    if 0 < h <= 5.0:
        return _T4_GROUPS[0]
    for group in _T4_GROUPS[1:]:
        for nominal in group[4]:
            if abs(nominal - h) <= 1e-6:
                return group
    raise FitQueryError(
        "NX_RELIEF_GROOVE_NOT_IN_TABLE",
        "燕尾导轨砂轮越程槽 H=%s mm is not a nominal of the embedded"
        " GB/T 6403.5-2008 表4 series (≤5, 6, 8, 10, 12, 16, 20, 25, 32,"
        " 40, 50, 63, 80) - no guessing outside the standard" % _fmt(h))


def _t5_group_of(h: float) -> tuple:
    for group in _T5_GROUPS:
        for nominal in group[5]:
            if abs(nominal - h) <= 1e-6:
                return group
    raise FitQueryError(
        "NX_RELIEF_GROOVE_NOT_IN_TABLE",
        "矩形导轨砂轮越程槽 H=%s mm is not a nominal of the embedded"
        " GB/T 6403.5-2008 表5 series (8, 10, 12, 16, 20, 25, 32, 40,"
        " 50, 63, 80, 100) - no guessing outside the standard" % _fmt(h))


def query_relief_groove(table: int, d: float, kind: str) -> dict:
    """One GB/T 6403.5-2008 relief-groove selection; raises FitQueryError
    with NX_BAD_TOOL_PARAMS (bad table / bad kind / d<=0 where required /
    kind set on tables 2~5) or NX_RELIEF_GROOVE_NOT_IN_TABLE (b/H not a
    nominal of the embedded series)."""
    if table not in _TABLES_CN:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "table=%r: must be one of 1（回转面及端面）| 2（平面）|"
            " 3（V形）| 4（燕尾导轨）| 5（矩形导轨）" % table)
    kind_v = str(kind or "").strip().upper()
    d = float(d)

    if table == 1:
        if kind_v not in _T1_KINDS:
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "kind=%r: must be one of A（磨外圆）| B（磨内圆）|"
                " C（磨外端面）| D（磨内端面）| E（磨外圆及端面）|"
                " F（磨内圆及端面）——与图1 a~f 一一对应" % kind)
        if not (d > 0):
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "d= must be the workpiece diameter (shaft for A/C/E, bore"
                " for B/D/F) in mm, got %r" % d)
        seg_idx, cols = _t1_row_of_segment(d)
        seg_text = _T1_SEGMENTS[seg_idx]
        entries = []
        for col in cols:
            _i, b1, b2, h, r, _seg = col
            entries.append({
                "index": _i,
                "seg_text": seg_text,
                "b1_mm": float(b1),
                "b2_mm": float(b2),
                "h_mm": float(h),
                "r_mm": float(r),
                "b_mm": 0.0,
            })
        col_txt = "；".join(
            "列%d b1=%s/b2=%s/h=%s/r=%s" % (
                e["index"], _fmt(e["b1_mm"]), _fmt(e["b2_mm"]),
                _fmt(e["h_mm"]), _fmt(e["r_mm"]))
            for e in entries)
        width_txt = "、".join(
            _t1_width_note(kind_v, col) for col in cols)
        msg = ("表1 %s型（图1%s）砂轮越程槽：工件直径 d=%s 落在 %s 段，"
               "可选 %d 列——%s。%s型各列尺寸含义：%s"
               % (kind_v, kind_v.lower(), _fmt(d), seg_text, len(entries),
                  col_txt, kind_v, width_txt))
        msg += "（GB/T 6403.5-2008 表1；越程槽加工以图面与工艺卡为准）"
        return {
            "status": "success",
            "table": 1,
            "table_cn": _TABLES_CN[1],
            "query_kind": kind_v,
            "kind_cn": _T1_KINDS[kind_v],
            "query_d": d,
            "d_segment": seg_text,
            "columns": entries,
            "notes": _notes(1),
            "coverage": _COVERAGE,
            "message": msg,
        }

    # 表2~表5：kind 必须留缺省（这些表没有 a~f 型式之分）
    if kind_v and kind_v != "A":
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "kind= only applies to table=1（回转面及端面 图1 a~f 六型式）；"
            "table=%d 无型式之分，请勿传 kind" % table)
    if not (d > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "d= must be a positive selector in mm (表2/表3: 槽宽 b 公称；"
            "表4/表5: 导轨高度 H 公称), got %r" % d)

    if table == 2:
        row = _t2_row_of(d)
        _i, b, r = row
        entries = [{
            "index": _i, "seg_text": "", "b1_mm": 0.0, "b2_mm": 0.0,
            "h_mm": 0.0, "r_mm": float(r), "b_mm": float(b),
        }]
        msg = ("表2 平面砂轮越程槽：槽宽 b=%s → 槽底圆角 r=%s；槽深 "
               "H=0.5~1.0（图2 注）" % (_fmt(b), _fmt(r)))
        msg += "（GB/T 6403.5-2008 表2；越程槽加工以图面与工艺卡为准）"
        return {
            "status": "success",
            "table": 2,
            "table_cn": _TABLES_CN[2],
            "query_kind": "",
            "kind_cn": "",
            "query_d": d,
            "d_segment": "",
            "columns": entries,
            "notes": _notes(2),
            "coverage": _COVERAGE,
            "message": msg,
        }

    if table == 3:
        row = _t3_row_of(d)
        _i, b, h, r = row
        entries = [{
            "index": _i, "seg_text": "", "b1_mm": 0.0, "b2_mm": 0.0,
            "h_mm": float(h), "r_mm": float(r), "b_mm": float(b),
        }]
        msg = ("表3 V形砂轮越程槽：槽宽 b=%s → 槽深 h=%s、槽底圆角 r=%s"
               % (_fmt(b), _fmt(h), _fmt(r)))
        msg += "（GB/T 6403.5-2008 表3；越程槽加工以图面与工艺卡为准）"
        return {
            "status": "success",
            "table": 3,
            "table_cn": _TABLES_CN[3],
            "query_kind": "",
            "kind_cn": "",
            "query_d": d,
            "d_segment": "",
            "columns": entries,
            "notes": _notes(3),
            "coverage": _COVERAGE,
            "message": msg,
        }

    if table == 4:
        group = _t4_group_of(d)
        _i, seg_text, b, r, _series = group
        entries = [{
            "index": _i, "seg_text": seg_text, "b1_mm": 0.0, "b2_mm": 0.0,
            "h_mm": float(b), "r_mm": float(r), "b_mm": float(b),
        }]
        msg = ("表4 燕尾导轨砂轮越程槽：导轨高度 H=%s 落在 %s 组 → "
               "槽宽 b=%s（槽深 h=b=%s）、槽底圆角 r=%s；燕尾斜角 "
               "α=30°~60°（图4）" % (
                   _fmt(d), seg_text, _fmt(b), _fmt(b), _fmt(r)))
        msg += "（GB/T 6403.5-2008 表4；越程槽加工以图面与工艺卡为准）"
        return {
            "status": "success",
            "table": 4,
            "table_cn": _TABLES_CN[4],
            "query_kind": "",
            "kind_cn": "",
            "query_d": d,
            "d_segment": seg_text,
            "columns": entries,
            "notes": _notes(4),
            "coverage": _COVERAGE,
            "message": msg,
        }

    # table == 5
    group = _t5_group_of(d)
    _i, seg_text, b, h, r, _series = group
    entries = [{
        "index": _i, "seg_text": seg_text, "b1_mm": 0.0, "b2_mm": 0.0,
        "h_mm": float(h), "r_mm": float(r), "b_mm": float(b),
    }]
    msg = ("表5 矩形导轨砂轮越程槽：导轨高度 H=%s 落在 %s 组 → "
           "槽宽 b=%s、槽深 h=%s、槽底圆角 r=%s（图5，越程槽斜面 45°）"
           % (_fmt(d), seg_text, _fmt(b), _fmt(h), _fmt(r)))
    msg += "（GB/T 6403.5-2008 表5；越程槽加工以图面与工艺卡为准）"
    return {
        "status": "success",
        "table": 5,
        "table_cn": _TABLES_CN[5],
        "query_kind": "",
        "kind_cn": "",
        "query_d": d,
        "d_segment": seg_text,
        "columns": entries,
        "notes": _notes(5),
        "coverage": _COVERAGE,
        "message": msg,
    }
