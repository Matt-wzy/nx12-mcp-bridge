"""GB/T 1184-1996 (Geometrical tolerancing - geometrical tolerance for
features without individual tolerance indications 形状和位置公差
未注公差值) - embedded tables.

nx_query_geo_tolerance 的数据层（纯 Python，零 NX 流量，NX 未启动
也可用）。回答的是工艺/检验员最常查的未注形位公差面："图上标
GB/T 1184-K，这个平面没标平面度，允许多少？垂直度没标，短边 80
允许多少？圆跳动没标，K 级多少？"（59 班落地，工艺向自选——
nx_query_general_tolerance 的姊妹件：图样标注 GB/T 1804-m 与
GB/T 1184-K 成对出现，58 班工具 notes 里"形位公差未注公差指路
GB/T 1184-1996"等的就是本表）。

标准结构（GB/T 1184-1996，1996-12-18 批准 1997-07-01 实施，
eqv ISO 2768-2:1989，代替 GB 1184-80）：未注形位公差分 H/K/L
三级，按四张表给出——表1 直线度和平面度（基本长度六分段）、
表2 垂直度（短边长度四分段）、表3 对称度（基本长度四分段）、
表4 圆跳动（径向/端面/斜向，与长度无关单值）。本工具按表索引 +
基本长度 + 公差等级查询，段内同级唯一值。

⚠ 语义与 GB/T 1804 不同：形位公差值是公差带宽度（两平面间距/
圆柱面直径差/指示计最大读数），不是 ±X 对称偏差——本模块回
value_mm 单值，绝不编造 upper/lower 极限尺寸对。

标准自身的规则面（无数值表，notes 随行指路）：圆度未注公差 =
直径公差值但不能大于表4 径向圆跳动值（5.1.2）；圆柱度未作规定
（5.1.3）；平行度 = 尺寸公差值或直线度/平面度未注公差值取较大者
（5.2.1）；同轴度未作规定，极限状况下与表4 径向圆跳动相等
（5.2.4）；线/面轮廓度、倾斜度、位置度、全跳动由各要素的注出
或未注形位公差、线性尺寸公差或角度公差控制（第4章）。

数据多源仲裁（59 班，证据存 work/tmp_gbt1184/）：
- 源1（仲裁者）：GB/T 1184-1996 官方原件 3 页扫描 PDF（antpedia
  存档，封面 1996-12-18 批准/1997-07-01 实施/eqv/代替 GB 1184-80
  印齐）——表1/表2/表3 600dpi 逐格目检 + 表3 分格线像素坐标逐行
  核验（H 数据行无任何内部分格线 = 0.5 单格跨全部四段；K 数据行
  缺 ≤100|>100~300 边界线 = 0.6 跨前两段；L 行三边界齐全）；
- 源2：heatsink.cn 15 页版独立扫描件——表1/表2/表3/表4 逐格全同，
  表3 合并格结构肉眼可见（H 一长格 0.5、K 前两段共格 0.6）；
- 源3：164580（info_415480 全文转录，raw HTML 19 行四表）——
  表1/表2/表4 逐格全同；表3 展平伪影（H 行只剩 [H,0.5] 两格、
  K 行 [K,0.6,0.8,1] 四格、无 span 属性）与官方合并格展开语义
  吻合（56 班"合并格展平空白≠缺数据"一课再现）；
- 源4：ISO 2768-2:1989(E) 官方原件样张（standards.iteh.ai CDN）——
  Table 1/2/3/4 逐格全同（0,5/0,6/0,8/1 小数逗号格式），Table 3
  合并结构与 GB 完全一致——GB/T 1184 对 ISO 2768-2 是逐格忠实
  采标，无 GB/T 1804 表2 式修改点（该恒等式钉进单测防"修"回）。
⚠ AI 摘要三次给错（webFetch 解读把表3 K 行错位成 [0.6,0.8,1,空]/
搜索摘要另编 ISO K/L 分档/首条摘要把表4 说成"不分等级 0.1"）——
摘要只当线索，数值一律回原件逐格抓（58 班一课三连钉死）。

覆盖边界如实：表1/表2/表3 基本长度 (0, 3000]（首段 ≤10/≤100 无
下界、顶段 >1000~3000 闭合于 3000），size>3000 →
NX_GEO_TOL_NOT_IN_TABLE 点名包络；size≤0/等级非法/表号非法 →
NX_BAD_TOOL_PARAMS；表4 与长度无关，size 显式传入显式拒绝
（绝不静默忽略）。标准未收录（如 L 行 >3000）不硬造。
"""

from .fit_tables import FitQueryError

# ------------------------------------------------- 表1 直线度和平面度 --
# 基本长度分段（mm）；"≤10" 含 10、">lo~hi" 属 >lo~hi（边界归闭合
# 它的分段——fit_tables/general_tolerance 分段语义同款）；首段无
# 标准下界（>0 即覆盖），顶段闭合于 3000（标准印 ">1000~3000"）
_STRAIGHT_SEGS = (
    (0.0, 10.0, "≤10"),
    (10.0, 30.0, ">10~30"),
    (30.0, 100.0, ">30~100"),
    (100.0, 300.0, ">100~300"),
    (300.0, 1000.0, ">300~1000"),
    (1000.0, 3000.0, ">1000~3000"),
)
_STRAIGHT_ROWS = {
    "H": (0.02, 0.05, 0.1, 0.2, 0.3, 0.4),
    "K": (0.05, 0.1, 0.2, 0.4, 0.6, 0.8),
    "L": (0.1, 0.2, 0.4, 0.8, 1.2, 1.6),
}

# --------------------------------------------------------- 表2 垂直度 --
# 基本长度 = 形成直角两边中较短边（较短边为被测要素、较长边为基准
# ——5.2.2；ISO 表头 "nominal lengths of the shorter side" 同）
_PERP_SEGS = (
    (0.0, 100.0, "≤100"),
    (100.0, 300.0, ">100~300"),
    (300.0, 1000.0, ">300~1000"),
    (1000.0, 3000.0, ">1000~3000"),
)
_PERP_ROWS = {
    "H": (0.2, 0.3, 0.4, 0.5),
    "K": (0.4, 0.6, 0.8, 1.0),
    "L": (0.6, 1.0, 1.5, 2.0),
}

# --------------------------------------------------------- 表3 对称度 --
# 基本长度 = 被测要素（两要素中较短者）长度（5.2.3）。合并格按官方
# 原件分格线像素核验钉死：H 行 0.5 单格跨全部四段、K 行 0.6 跨前
# 两段（≤100 与 >100~300 共格）——ISO 2768-2 Table 3 印刷结构相同
_SYM_SEGS = _PERP_SEGS
_SYM_ROWS = {
    "H": (0.5, 0.5, 0.5, 0.5),
    "K": (0.6, 0.6, 0.8, 1.0),
    "L": (0.6, 1.0, 1.5, 2.0),
}
# 合并格说明（官方原件 rowspan 结构；展开后每级独立成行如上）
_SYM_MERGE_NOTES = (
    "表3 H 级 0.5 为共值合并格：官方原件单格跨全部四个分段"
    "（ISO 2768-2 Table 3 印刷结构相同）",
    "表3 K 级 0.6 为共值合并格：官方原件跨 ≤100 与 >100~300 两个"
    "分段（分格线像素核验）；0.8/1 为 >300~1000/>1000~3000 独立格",
)

# --------------------------------------------------------- 表4 圆跳动 --
# 径向、端面和斜向圆跳动共用一行单值，与基本长度无关（5.2.5）
_RUNOUT_ROWS = {"H": 0.1, "K": 0.2, "L": 0.5}

_CLASSES_CN = {"H": "H 级", "K": "K 级", "L": "L 级"}
_TABLES_CN = {
    1: "直线度和平面度",
    2: "垂直度",
    3: "对称度",
    4: "圆跳动",
}
# size= 语义按表分（表4 无 size）
_SIZE_SEMANTICS = {
    1: "直线度按其相应线的长度、平面度按其表面的较长一侧或圆表面的"
       "直径确定基本长度（5.1.1）",
    2: "基本长度=形成直角两边中较短边的长度（较长边作基准、较短边"
       "作被测要素——5.2.2）",
    3: "基本长度=被测要素（两要素中较短者）的长度（较长者作基准"
       "——5.2.3）",
}

_COVERAGE = {
    1: ("GB/T 1184-1996 表1 直线度和平面度未注公差值：基本长度 "
        ">0~3000 mm 六分段；H/K/L 三级"),
    2: ("GB/T 1184-1996 表2 垂直度未注公差值：短边长度 >0~3000 mm "
        "四分段；H/K/L 三级"),
    3: ("GB/T 1184-1996 表3 对称度未注公差值：被测要素长度 >0~3000"
        " mm 四分段；H/K/L 三级（H 全段共值合并格、K 前两段共值"
        "合并格——官方原件分格线钉死）"),
    4: ("GB/T 1184-1996 表4 圆跳动（径向/端面/斜向）未注公差值："
        "H 0.1 / K 0.2 / L 0.5 mm 单值，与基本长度无关"),
}

_COMMON_NOTES = (
    "适用范围：主要适用于用去除材料方法形成的要素，也可用于其他方法"
    "形成的要素，但使用时应确定本部门的制造精度是否在本标准规定的"
    "未注公差值之内（第1章）",
    "图样表示法：采用本标准规定的未注公差值，应在标题栏附近或在技术"
    "要求、技术文件（如企业标准）中注出标准号及公差等级代号，如 "
    "GB/T 1184-K（第6章）",
    "拒收：除另有规定，当零件要素的形位误差超出未注公差值而零件的"
    "功能没有受到损害时，不应当按惯例拒收（第8章）",
    "GB/T 1184-1996 eqv ISO 2768-2:1989，代替 GB 1184-80；线性尺寸"
    "的未注公差另见 GB/T 1804（nx_query_general_tolerance）",
    "其余项目（无数值表，按规则执行）：圆度未注公差=直径公差值，但"
    "不能大于表4 径向圆跳动值（5.1.2）；圆柱度未作规定（5.1.3）；"
    "平行度=给出的尺寸公差值，或直线度和平面度未注公差值中的相应"
    "公差值取较大者（5.2.1）；同轴度未作规定，极限状况下可与表4 "
    "径向圆跳动未注公差值相等（5.2.4）；线/面轮廓度、倾斜度、"
    "位置度和全跳动均应由各要素的注出或未注形位公差、线性尺寸公差"
    "或角度公差控制（第4章）",
)

_TABLE_NOTES = {
    1: ("直线度和平面度共用表1：公差值是公差带宽度（两平面间距），"
        "不是 ±X 对称偏差",),
    2: ("垂直度未注公差用于互相垂直（90°）的要素；公差值是公差带"
        "宽度，不是 ±X 对称偏差",),
    3: ("对称度未注公差用于至少两个要素中的一个是中心平面，或两个"
        "要素的轴线相互垂直（5.2.3 注）；公差值是公差带宽度，"
        "不是 ±X 对称偏差",),
    4: ("圆跳动（径向、端面和斜向）未注公差：应以设计或工艺给出的"
        "支承面作为基准，否则应取两要素中较长的一个作为基准，"
        "若两要素长度相等则可选任一要素为基准（5.2.5）；数值是"
        "指示计最大允许读数",),
}


def _fmt(v) -> str:
    return "%g" % v


def _norm_class(tol_class) -> str:
    c = str(tol_class or "").strip().upper()
    if c not in _CLASSES_CN:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "tol_class=%r: must be one of H（高级）| K（常用，图样标注 "
            "GB/T 1184-K 的 K）| L（低级）" % tol_class)
    return c


def _norm_table(table) -> int:
    if table not in _TABLES_CN:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "table=%r: must be one of 1（直线度和平面度）| 2（垂直度）| "
            "3（对称度）| 4（圆跳动）" % table)
    return table


def _seg_of(segs, size):
    """One (lo, hi, label) of the segment closing `size`, or None when
    outside coverage. "≤10" includes its upper bound, ">lo~hi" is
    >lo..hi with the boundary belonging to the segment it closes
    (fit_tables semantics); every segment here is closed at its top
    (the standard prints >1000~3000 as the last segment)."""
    for i, (lo, hi, label) in enumerate(segs):
        if size <= hi and (size > lo or (i == 0 and size > 0)):
            return (lo, hi, label)
    return None


def _not_in_table(table, size) -> FitQueryError:
    return FitQueryError(
        "NX_GEO_TOL_NOT_IN_TABLE",
        "size=%s mm has no segment in the embedded GB/T 1184-1996 表%d "
        "%s table (coverage >0~3000 mm, top segment >1000~3000) - no "
        "guessing outside the standard" % (_fmt(size), table,
                                           _TABLES_CN[table]))


def query_geo_tolerance(size: float = 0.0, table: int = 1,
                        tol_class: str = "K") -> dict:
    """One GB/T 1184-1996 untoleranced-geometrical-tolerance lookup:
    table (1 straightness+flatness / 2 perpendicularity / 3 symmetry /
    4 circular runout) + size (the basic length the standard's table
    headers call 基本长度 - semantics per table, see _SIZE_SEMANTICS;
    table 4 needs no size) + tolerance class H/K/L (default K - the
    class the common drawing marking GB/T 1184-K states). Raises
    FitQueryError with NX_BAD_TOOL_PARAMS (bad table/class, size<=0
    for tables 1-3, size explicitly given for table 4) or
    NX_GEO_TOL_NOT_IN_TABLE (size > 3000). The value is a tolerance
    ZONE width - never returned as a ±X deviation pair."""
    table = _norm_table(table)
    cls = _norm_class(tol_class)
    size = float(size)

    if table == 4:
        if size != 0.0:
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "size=%s given for table=4 圆跳动: 表4 的未注公差值与"
                "基本长度无关（H 0.1/K 0.2/L 0.5 单值，5.2.5）——省略"
                " size= 再查，绝不静默忽略冗余参数" % _fmt(size))
        row_mm = {c: _RUNOUT_ROWS[c] for c in ("H", "K", "L")}
        row_display = {c: _fmt(_RUNOUT_ROWS[c]) for c in ("H", "K", "L")}
        val = _RUNOUT_ROWS[cls]
        msg = ("GB/T 1184-1996 未注形位公差：表4 圆跳动（径向/端面/"
               "斜向），%s 圆跳动公差值 %s mm（与基本长度无关）。"
               "基准：设计或工艺给出的支承面，否则取两要素中较长者。"
               "图样标注：GB/T 1184-%s"
               % (_CLASSES_CN[cls], _fmt(val), cls))
        result = {
            "status": "success",
            "table": 4,
            "table_cn": _TABLES_CN[4],
            "query_size": None,
            "tol_class": cls,
            "class_cn": _CLASSES_CN[cls],
            "segment": None,
            "value_mm": val,
            "value_display": _fmt(val),
        }
    else:
        if not (size > 0):
            raise FitQueryError(
                "NX_BAD_TOOL_PARAMS",
                "size= must be the basic length in mm (%s), got %r"
                % (_SIZE_SEMANTICS[table], size))
        segs = (_STRAIGHT_SEGS if table == 1 else _PERP_SEGS
                if table == 2 else _SYM_SEGS)
        seg = _seg_of(segs, size)
        if seg is None:
            raise _not_in_table(table, size)
        seg_label = seg[2]
        seg_idx = segs.index(seg)
        rows = (_STRAIGHT_ROWS if table == 1 else _PERP_ROWS
                if table == 2 else _SYM_ROWS)
        row_mm = {c: rows[c][seg_idx] for c in ("H", "K", "L")}
        row_display = {c: _fmt(rows[c][seg_idx]) for c in ("H", "K", "L")}
        val = rows[cls][seg_idx]
        msg = ("GB/T 1184-1996 未注形位公差：表%d %s，基本长度 %s mm "
               "属 %s 分段，%s 未注公差值 %s mm（公差带宽度）。%s。"
               "图样标注：GB/T 1184-%s"
               % (table, _TABLES_CN[table], _fmt(size), seg_label,
                  _CLASSES_CN[cls], _fmt(val), _SIZE_SEMANTICS[table],
                  cls))
        result = {
            "status": "success",
            "table": table,
            "table_cn": _TABLES_CN[table],
            "query_size": size,
            "tol_class": cls,
            "class_cn": _CLASSES_CN[cls],
            "segment": seg_label,
            "value_mm": val,
            "value_display": _fmt(val),
        }

    notes = list(_COMMON_NOTES) + list(_TABLE_NOTES[table])
    if table == 3:
        notes.extend(_SYM_MERGE_NOTES)
    result.update({
        "row_display": row_display,
        "row_mm": row_mm,
        "notes": notes,
        "coverage": _COVERAGE[table],
        "message": msg,
    })
    return result
