"""GB/T 1804-2000 (General tolerances - tolerances for linear and angular
dimensions without individual tolerance indications 一般公差) - embedded
tables.

nx_query_general_tolerance 的数据层（纯 Python，零 NX 流量，NX 未启动
也可用）。回答的是工艺/检验员最常查的未注公差面："图上没标公差，按
GB/T 1804-m 执行——这个 Ø30 尺寸允许偏差多少？倒角 C2 允许多少？
角度没标公差，短边 25 mm 允许多少？"（58 班落地，工艺向自选——
57 班之二交接候选前三项（花键 v2 公差带需官方原件登录 / 配合扩
D-J-j-e 需基本偏差公式源 / 方钢系列缺 GB/T 702 数据）各有门槛挡住，
本表是查询面家族中最常查的公差面，与 nx_query_fit_tolerance（注出
公差的查询面）互补）。

标准结构（GB/T 1804-2000，2000-07-24 发布 2000-12-01 实施，
eqv ISO 2768-1:1989，代替 GB/T 1804-1992 与 GB/T 11335-1989，
std.samr.gov.cn 证实现行）：一般公差分精密 f/中等 m/粗糙 c/最粗 v
四级，按未注公差的线性尺寸（表1）、倒圆半径和倒角高度尺寸（表2）
与角度尺寸（表3）分别给出极限偏差数值。本工具按表索引 + 基本尺寸
（表3 = 角度短边长度）+ 公差等级查询，段内同级唯一值。

数据多源仲裁（58 班，证据存 work/tmp_gbt1804/）：
- 源1（仲裁者）：GB/T 1804-2000 官方原件 8 页 PDF（heatsink.cn 存档
  扫描件，封面/前言/ISO前言/正文/附录A 俱全，2000-07-24 发布/
  2000-12-01 实施印齐）——表1/表2/表3 逐表 600dpi 目检钉死；
- 源2：164580（易紧通 info_80308 全文转录）；
- 源3：ISO 2768-1:1989 英文转录链（Modulus Metal 全表 + DIN ISO
  2768 汇总多源）——表1 32 格全同、表3 20 格全同、表2 前三段同值；
- 源4：Scribd 中文转录链（表2 四级独立行印刷）。
表2/表3 的 f/m 与 c/v 是共值合并格（官方原件 rowspan 结构——600dpi
分格线目检）；164580/Modulus 的 HTML 扁平化把合并格值印在首行、次行
留空，展开后逐格吻合（56 班"扁平化解析丢合并格归属"一课再现：合并
格空白≠缺数据）。
GB 相对 ISO 的修改点：表2（倒圆/倒角）ISO 2768-1 只分 3 段（0.5~3、
>3~6、>6），GB/T 1804-2000 细分为 4 段（0.5~3、>3~6、>6~30、>30，
>30 段数值翻倍）——eqv 采标不等于逐格相同，>30 段只有 GB 官方原件
可仲裁（源2/源4 双证一致）。

覆盖边界如实：表1 f 级在 >2000~4000 分段、v 级在 0.5~3 分段标准印
"—"（无数值）——查到该格回置空点名绝不编造（57 班 thread_undercut
"退刀槽置空点名"同款纪律）；线性尺寸覆盖 0.5~4000 mm、倒圆/倒角
≥0.5（>30 开口段）、角度短边 >0（>400 开口段）。覆盖外
NX_GENERAL_TOL_NOT_IN_TABLE 点名包络；size≤0/等级非法/表号非法 →
NX_BAD_TOOL_PARAMS。
"""

from .fit_tables import FitQueryError

# ------------------------------------------------------- 表1 线性尺寸 --
# 基本尺寸分段（mm）；"0.5~3" 含两端、">lo~hi" 属 >lo~hi（边界归闭合
# 它的分段——fit_tables 分段语义同款：30 属 >24~30 不属 >30~40）
_LINEAR_SEGS = (
    (0.5, 3.0, "0.5~3"),
    (3.0, 6.0, ">3~6"),
    (6.0, 30.0, ">6~30"),
    (30.0, 120.0, ">30~120"),
    (120.0, 400.0, ">120~400"),
    (400.0, 1000.0, ">400~1000"),
    (1000.0, 2000.0, ">1000~2000"),
    (2000.0, 4000.0, ">2000~4000"),
)
# 每级一个 8 元组（对应 8 段）；None = 标准表1 印"—"（无数值，绝不编造）
_LINEAR_ROWS = {
    "f": (0.05, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, None),
    "m": (0.1, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2, 2.0),
    "c": (0.2, 0.3, 0.5, 0.8, 1.2, 2.0, 3.0, 4.0),
    "v": (None, 0.5, 1.0, 1.5, 2.5, 4.0, 6.0, 8.0),
}

# ------------------------------------------- 表2 倒圆半径和倒角高度 --
_RADIUS_SEGS = (
    (0.5, 3.0, "0.5~3"),
    (3.0, 6.0, ">3~6"),
    (6.0, 30.0, ">6~30"),
    (30.0, None, ">30"),       # 开口段（标准无上界）
)
# f/m 与 c/v 是共值合并格（官方原件 rowspan 结构），展开后每级独立成行；
# >30 段系 GB 相对 ISO 2768-1 的修改点（ISO 仅 0.5~3/>3~6/>6 三段）
_RADIUS_ROWS = {
    "f": (0.2, 0.5, 1.0, 2.0),
    "m": (0.2, 0.5, 1.0, 2.0),
    "c": (0.4, 1.0, 2.0, 4.0),
    "v": (0.4, 1.0, 2.0, 4.0),
}

# ------------------------------------------------------- 表3 角度尺寸 --
# 长度分段 = 角度短边长度（mm）；圆锥角按圆锥素线长度（5.2 条）
_ANGLE_SEGS = (
    (0.0, 10.0, "~10"),
    (10.0, 50.0, ">10~50"),
    (50.0, 120.0, ">50~120"),
    (120.0, 400.0, ">120~400"),
    (400.0, None, ">400"),     # 开口段
)
# (度, 分) 精确值；f/m 共值合并格。小数度 = deg + min/60 仅回显用，
# 钉值恒走 (deg, min) 整数对
_ANGLE_ROWS = {
    "f": ((1, 0), (0, 30), (0, 20), (0, 10), (0, 5)),
    "m": ((1, 0), (0, 30), (0, 20), (0, 10), (0, 5)),
    "c": ((1, 30), (1, 0), (0, 30), (0, 15), (0, 10)),
    "v": ((3, 0), (2, 0), (1, 0), (0, 30), (0, 20)),
}

_CLASSES_CN = {"f": "精密 f", "m": "中等 m", "c": "粗糙 c", "v": "最粗 v"}
_TABLES_CN = {1: "线性尺寸", 2: "倒圆半径和倒角高度", 3: "角度尺寸"}

_COVERAGE = {
    1: ("GB/T 1804-2000 表1 线性尺寸极限偏差：0.5~4000 mm 八分段；"
        "f/m/c/v 四级（f 在 >2000~4000、v 在 0.5~3 分段标准印“—”无值"
        "——照录置空不硬造）"),
    2: ("GB/T 1804-2000 表2 倒圆半径和倒角高度尺寸极限偏差：0.5 mm 起"
        "四分段（>30 开口段；系 GB 相对 ISO 2768-1 三分段的修改点）；"
        "f/m 与 c/v 共值"),
    3: ("GB/T 1804-2000 表3 角度尺寸极限偏差：按角度短边长度 >0 五分段"
        "（>400 开口段；圆锥角按圆锥素线长度）；f/m 共值"),
}

_COMMON_NOTES = (
    "一般公差指车间普通加工条件下可保证的公差，采用一般公差的尺寸在"
    "该尺寸后不需注出其极限偏差数值（GB/T 1804-2000 3.2 定义/附录A）",
    "采用一般公差的尺寸通常可不检验；有争议时按本标准限制判定——超出"
    "一般公差但未损害功能的工件通常不应拒收（GB/T 1804-2000 第7章/A5）",
    "图样表示法：应在标题栏附近或技术要求、技术文件中注明标准号及公差"
    "等级代号，如 GB/T 1804-m（第6章）",
    "适用范围：金属切削加工的尺寸，也适用一般冲压加工的尺寸；不适用于"
    "括号内的参考尺寸、矩形框格内的理论正确尺寸及其他一般公差标准涉及"
    "的尺寸；非金属材料和其他工艺方法加工的尺寸可参照采用（第1章）",
    "GB/T 1804-2000 eqv ISO 2768-1:1989，代替 GB/T 1804-1992 与 "
    "GB/T 11335-1989；形位公差（形状/方向/位置）未注公差另有 "
    "GB/T 1184-1996",
)

_TABLE_NOTES = {
    1: ("线性尺寸含外尺寸、内尺寸、阶梯尺寸、直径、半径、距离等；"
        "倒圆半径和倒角高度的未注公差按表2（5.1 条）",),
    2: ("倒圆半径和倒角高度的含义参见 GB/T 6403.4（表2 注）；"
        "f/m 与 c/v 为共值合并格",),
    3: ("角度偏差按角度短边长度确定，对圆锥角按圆锥素线长度确定"
        "（5.2 条）；f/m 为共值合并格",),
}


def _fmt(v) -> str:
    if v is None:
        return "-"
    return "%g" % v


def _fmt_pm(v) -> str:
    return "-" if v is None else "±%s" % ("%g" % v)


def _fmt_angle(dev) -> str:
    deg, mnt = dev
    if mnt == 0:
        return "±%d°" % deg
    if deg == 0:
        return "±%d′" % mnt
    return "±%d°%d′" % (deg, mnt)


def _norm_class(tol_class) -> str:
    c = str(tol_class or "").strip().lower()
    if c not in _CLASSES_CN:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "tol_class=%r: must be one of f（精密）| m（中等）| "
            "c（粗糙）| v（最粗）" % tol_class)
    return c


def _norm_table(table) -> int:
    if table not in _TABLES_CN:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "table=%r: must be one of 1（线性尺寸）| 2（倒圆半径和倒角"
            "高度）| 3（角度尺寸）" % table)
    return table


def _seg_of(segs, size):
    """One (lo, hi, label) of the segment closing `size`, or None when
    outside coverage. "0.5~3" includes both ends, ">lo~hi" is >lo..hi
    (boundary belongs to the segment it closes - fit_tables semantics),
    hi=None marks the standard's open-ended tail segment."""
    for i, (lo, hi, label) in enumerate(segs):
        if hi is None:
            if size > lo:
                return (lo, hi, label)
            continue
        if size <= hi and (size > lo or (i == 0 and size >= lo)):
            return (lo, hi, label)
    return None


def _not_in_table(table, size) -> FitQueryError:
    lo_hi = {1: "0.5~4000", 2: "0.5~（>30 开口）", 3: ">0（>400 开口）"}[table]
    return FitQueryError(
        "NX_GENERAL_TOL_NOT_IN_TABLE",
        "size=%s mm has no segment in the embedded GB/T 1804-2000 表%d "
        "%s table (coverage %s mm) - no guessing outside the standard"
        % (_fmt(size), table, _TABLES_CN[table], lo_hi))


def _empty_note(cls, seg_label) -> str:
    return ("表1 %s 级在 %s 分段无极限偏差数值（标准印“—”，ISO 2768-1 "
            "同）——绝不编造；如需该段请选用本段有值的等级（见 row_mm）"
            % (cls, seg_label))


def query_general_tolerance(size: float, table: int = 1,
                            tol_class: str = "m") -> dict:
    """One GB/T 1804-2000 general-tolerance lookup: table (1 linear /
    2 radius-chamfer / 3 angle) + size (linear nominal, chamfer/radius
    value, or the angle's shorter leg) + tolerance class f/m/c/v
    (default m - the common drawing policy). Raises FitQueryError with
    NX_BAD_TOOL_PARAMS (bad table/class, size<=0) or
    NX_GENERAL_TOL_NOT_IN_TABLE (size outside the table's coverage).
    Empty printed cells (表1 f>2000, v 0.5~3) come back as nulls with
    an explicit note - never a fabricated value."""
    table = _norm_table(table)
    cls = _norm_class(tol_class)
    size = float(size)
    if not (size > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "size= must be the nominal size in mm (linear dimension, "
            "chamfer/radius value, or the angle's shorter leg), got %r"
            % size)

    seg = _seg_of(_LINEAR_SEGS if table == 1 else
                  _RADIUS_SEGS if table == 2 else _ANGLE_SEGS, size)
    if seg is None:
        raise _not_in_table(table, size)
    seg_label = seg[2]

    notes = list(_COMMON_NOTES) + list(_TABLE_NOTES[table])
    row_display = {}
    row_mm = None
    row_deg = None
    dev = None

    if table == 3:
        seg_idx = _ANGLE_SEGS.index(seg)
        row_deg = {}
        for c, devs in _ANGLE_ROWS.items():
            d, m = devs[seg_idx]
            row_display[c] = _fmt_angle((d, m))
            row_deg[c] = d + m / 60.0
            if c == cls:
                dev = (d, m)
        upper = dev[0] + dev[1] / 60.0
        msg = ("GB/T 1804-2000 一般公差：表3 角度尺寸，短边长度 %s mm "
               "属 %s 分段，%s 级角度极限偏差 %s（≈%g°）。圆锥角按圆"
               "锥素线长度确定。图样标注：GB/T 1804-%s"
               % (_fmt(size), seg_label, _CLASSES_CN[cls],
                  _fmt_angle(dev), upper, cls))
        result = {
            "status": "success",
            "table": 3,
            "table_cn": _TABLES_CN[3],
            "query_size": size,
            "tol_class": cls,
            "class_cn": _CLASSES_CN[cls],
            "segment": seg_label,
            "deviation": _fmt_angle(dev),
            "upper_mm": None, "lower_mm": None, "tolerance_mm": None,
            "limit_upper_mm": None, "limit_lower_mm": None,
            "upper_deg": upper, "lower_deg": -upper,
            "tolerance_deg": 2.0 * upper,
            "dev_deg": dev[0], "dev_min": dev[1],
        }
    else:
        segs = _LINEAR_SEGS if table == 1 else _RADIUS_SEGS
        seg_idx = segs.index(seg)
        rows = _LINEAR_ROWS if table == 1 else _RADIUS_ROWS
        row_mm = {}
        for c, devs in rows.items():
            row_display[c] = _fmt_pm(devs[seg_idx])
            row_mm[c] = devs[seg_idx]
            if c == cls:
                dev = devs[seg_idx]
        limits = None
        if dev is not None:
            limits = (size + dev, size - dev)
        msg = ("GB/T 1804-2000 一般公差：表%d %s，基本尺寸 %s mm 属 %s "
               "分段，%s 级极限偏差 %s mm%s。图样标注：GB/T 1804-%s"
               % (table, _TABLES_CN[table], _fmt(size), seg_label,
                  _CLASSES_CN[cls], _fmt_pm(dev),
                  ("（%s/%s mm）" % (_fmt(limits[0]), _fmt(limits[1])))
                  if limits else "——该格标准印“—”无值，绝不编造",
                  cls))
        if dev is None:
            notes.append(_empty_note(cls, seg_label))
        result = {
            "status": "success",
            "table": table,
            "table_cn": _TABLES_CN[table],
            "query_size": size,
            "tol_class": cls,
            "class_cn": _CLASSES_CN[cls],
            "segment": seg_label,
            "deviation": _fmt_pm(dev),
            "upper_mm": dev, "lower_mm": None if dev is None else -dev,
            "tolerance_mm": None if dev is None else 2.0 * dev,
            "limit_upper_mm": None if limits is None else limits[0],
            "limit_lower_mm": None if limits is None else limits[1],
            "upper_deg": None, "lower_deg": None, "tolerance_deg": None,
            "dev_deg": None, "dev_min": None,
        }

    result.update({
        "row_display": row_display,
        "row_mm": row_mm,
        "row_deg": row_deg,
        "notes": notes,
        "coverage": _COVERAGE[table],
        "message": msg,
    })
    return result
