"""GB/T 145-2001 (Center holes 中心孔) reference tables - embedded.

nx_query_center_hole 的数据层（纯 Python，零 NX 流量，NX 未启动也可
用）。回答的是工艺员车削/磨削工序前的查询："轴端打中心孔，d=4 的
A 型中心孔锥孔多大、多深、标注怎么写、打中心孔工序该注意什么"。

四种型式（GB/T 145-2001，全部现行，std.samr.gov.cn 证实）：
- A 型 不带护锥：d | D | l2 | t(参考)，d 0.5~10（14 行）
- B 型 带护锥  ：d | D1 | D2 | l2 | t(参考)，d 1.0~10（11 行；D1=60°
  锥大端与 A 型同值同表，D2=120°护锥大端）
- C 型 带螺纹  ：d(M3~M24) | D1 | D2 | D3 | l | l1(参考)（10 行；电机
  转子/需吊挂的轴端用）
- R 型 弧形    ：d | D | l(min) | r(max/min)，d 1.0~10（11 行；高精度
  /重磨定位一致场景）

**列语义由 inkcad 型式图逐图核实**（work/tmp_center/fig145.png）：A 型
图示另有 l1（中心钻长度决定，不列表）；C 型末列是 l1(参考) 不是
t（164580 把它标成 t 系表头误标——两源数值全同仅列名分歧，按手册图
钉死 l1）；R 型末两列是 r max/min 不是 t（**中心钻 GB/T 6078.3-1998
r 范围逐位仲裁**：d=1→2.50~3.15、d=4→10.00~12.50、d=10→25.00~31.50
等 11 行与孔表 disputed 列全等，work/tmp_center/drill_r.html）。

数值来源（双源仲裁，证据存 work/tmp_center/）：
- 164580.com GB/T 145-2001 全表（detail_144.html 原页存档）；
- 《机械工程师设计手册》60°中心孔合并矩阵（inkcad new01368.htm 原页
  存档 + 型式图 image001.gif）；
- R 型中心钻 GB/T 6078.3-1998（r 范围仲裁 R 型列名，见上）；
- 几何恒等式复核（60° 锥 l2=(D−d)/2/tan30°，B 型 l2=A 锥+护锥
  (D2−D1)/2/tan60°）——全部 14+11 行在 ±0.01 内吻合，并据此仲裁
  inkcad A 型 d=0.8 l2=0.73 系排印错（正确 0.78，164580 同）。
- GB/T 4459.5-1999 标注语义（教材《机械制图》表 7-11 页 174 渲染件
  p180_textbook_7_11.png + mechtool 引文双源）：完工件**要求保留**→
  B 型（示例 D=2.5/D1=8）、**可以保留**→A 型（D=4/D1=8.5）、**不允许
  保留**→A 型（D=1.6/D1=3.35）。标记对 =（GB/T 145 的 d，特征大端：
  A/R 取 D、B 取 D2）——三个示例与本表行逐位吻合；**R/C 型标记格式
  无源不硬造**（marking 留空并点名指路 GB/T 4459.5）。

括号内尺寸尽量不用（标准原文注 1），bracketed=True 行如实回显。
本工具是**查询面**：中心孔的实际加工以图面标注与工艺卡为准。
"""

import math

from .fit_tables import FitQueryError

# ------------------------------------------------------- A 型（不带护锥） --
# (d, D, l2, t, bracketed)
_TYPE_A = [
    (0.50, 1.06, 0.48, 0.5, True),
    (0.63, 1.32, 0.60, 0.6, True),
    (0.80, 1.70, 0.78, 0.7, True),   # l2=0.78：164580 同值；inkcad 印
    (1.00, 2.12, 0.97, 0.9, False),  # 0.73 系排印错（几何恒等式仲裁）
    (1.25, 2.65, 1.21, 1.1, True),
    (1.60, 3.35, 1.52, 1.4, False),
    (2.00, 4.25, 1.95, 1.8, False),
    (2.50, 5.30, 2.42, 2.2, False),
    (3.15, 6.70, 3.07, 2.8, False),
    (4.00, 8.50, 3.90, 3.5, False),
    (5.00, 10.60, 4.85, 4.4, True),
    (6.30, 13.20, 5.98, 5.5, False),
    (8.00, 17.00, 7.79, 7.0, True),
    (10.00, 21.20, 9.70, 8.7, False),
]

# ------------------------------------------------------- B 型（带护锥） ----
# (d, D1, D2, l2, t, bracketed)  D1=60°锥大端(与A型同值)、D2=120°护锥大端
_TYPE_B = [
    (1.00, 2.12, 3.15, 1.27, 0.9, False),
    (1.25, 2.65, 4.00, 1.60, 1.1, True),
    (1.60, 3.35, 5.00, 1.99, 1.4, False),
    (2.00, 4.25, 6.30, 2.54, 1.8, False),
    (2.50, 5.30, 8.00, 3.20, 2.2, False),
    (3.15, 6.70, 10.00, 4.03, 2.8, False),
    (4.00, 8.50, 12.50, 5.05, 3.5, False),
    (5.00, 10.60, 16.00, 6.41, 4.4, True),
    (6.30, 13.20, 18.00, 7.36, 5.5, False),
    (8.00, 17.00, 22.40, 9.36, 7.0, True),
    (10.00, 21.20, 28.00, 11.66, 8.7, False),
]

# ------------------------------------------------------- C 型（带螺纹） ----
# (螺纹公称, D1, D2, D3, l, l1参考)  C 型系列无括号行（两源一致）
_TYPE_C = [
    (3, 3.2, 5.3, 5.8, 2.6, 1.8),
    (4, 4.3, 6.7, 7.4, 3.2, 2.1),
    (5, 5.3, 8.1, 8.8, 4.0, 2.4),
    (6, 6.4, 9.6, 10.5, 5.0, 2.8),
    (8, 8.4, 12.2, 13.2, 6.0, 3.3),
    (10, 10.5, 14.9, 16.3, 7.5, 3.8),
    (12, 13.0, 18.1, 19.8, 9.5, 4.4),
    (16, 17.0, 23.0, 25.3, 12.0, 5.2),
    (20, 21.0, 28.4, 31.3, 15.0, 6.4),
    (24, 26.0, 34.2, 38.0, 18.0, 8.0),
]

# ------------------------------------------------------- R 型（弧形） ------
# (d, D, l_min, r_max, r_min, bracketed)  r 与 R 型中心钻 GB/T 6078.3 一致
_TYPE_R = [
    (1.00, 2.12, 2.3, 3.15, 2.50, False),
    (1.25, 2.65, 2.8, 4.00, 3.15, True),
    (1.60, 3.35, 3.5, 5.00, 4.00, False),
    (2.00, 4.25, 4.4, 6.30, 5.00, False),
    (2.50, 5.30, 5.5, 8.00, 6.30, False),
    (3.15, 6.70, 7.0, 10.00, 8.00, False),
    (4.00, 8.50, 8.9, 12.50, 10.00, False),
    (5.00, 10.60, 11.2, 16.00, 12.50, True),
    (6.30, 13.20, 14.0, 20.00, 16.00, False),
    (8.00, 17.00, 17.9, 25.00, 20.00, True),
    (10.00, 21.20, 22.5, 31.50, 25.00, False),
]

_TYPES = {
    "A": ("A", "不带护锥", _TYPE_A),
    "B": ("B", "带护锥", _TYPE_B),
    "C": ("C", "带螺纹", _TYPE_C),
    "R": ("R", "弧形", _TYPE_R),
}

_COVERAGE = ("GB/T 145-2001: A d 0.5~10 (14 rows) / B d 1~10 (11 rows) /"
             " C M3~M24 (10 rows) / R d 1~10 (11 rows); kind=A|B|C|R")

_TAN30 = math.tan(math.radians(30.0))
_TAN60 = math.tan(math.radians(60.0))


def _fmt(v: float) -> str:
    # 4 -> "4"、4.25 -> "4.25"（标记与消息里的紧凑数）
    return ("%g" % v)


def _row_of(kind: str, d: float):
    """The exact-nominal table row (1e-6 mm window, no fuzzy - same
    discipline as nx_query_thread_callouts); raises
    NX_CENTER_HOLE_NOT_IN_TABLE otherwise."""
    letter, type_cn, rows = _TYPES[kind]
    for row in rows:
        nominal = float(row[0])
        if abs(nominal - d) <= 1e-6:
            return row
    raise FitQueryError(
        "NX_CENTER_HOLE_NOT_IN_TABLE",
        "center hole %s d=%s mm is not a nominal row of the embedded"
        " GB/T 145-2001 table (%s) - no guessing outside the standard;"
        " consult GB/T 145-2001 / design requirement"
        % (letter, _fmt(d), _series_label(kind)))


def _series_label(kind: str) -> str:
    if kind == "A":
        return "A 型 d 0.5~10 (14 行，括号 0.5/0.63/0.8/1.25/5/8 尽量不用)"
    if kind == "B":
        return "B 型 d 1~10 (11 行，括号 1.25/5/8 尽量不用)"
    if kind == "C":
        return "C 型 M3~M24 (10 行)"
    return "R 型 d 1~10 (11 行，括号 1.25/5/8 尽量不用)"


def _d_list(kind: str) -> list[float]:
    return [float(r[0]) for r in _TYPES[kind][2]]


def _notes(kind: str) -> list[str]:
    notes = [
        "GB/T 4459.5-1999 保留要求（标注示例已核）：完工件要求保留中心孔"
        "→采用 B 型；可以保留→采用 A 型；不允许保留→采用 A 型（完工后"
        "切除）",
        "l1 由中心钻长度决定（图示尺寸不列表）；即使中心孔重磨后再使用，"
        "l1 也不应小于 t 值（标准注 2）",
        "括号内尺寸尽量不用（标准注 1）",
    ]
    if kind in ("A", "B"):
        notes.append(
            "A/B 型同列 D 与 l2 两种尺寸，制造厂可任选其一（标准注 3）")
    if kind == "B":
        notes.append("B 型 60°锥大端 D1 与 A 型同值同表；D2=120°护锥大端")
    if kind == "R":
        notes.append(
            "R 型圆弧半径 r 与 R 型中心钻 GB/T 6078.3-1998 一致"
            "（max/min 双值）")
    if kind == "C":
        notes.append(
            "C 型带螺纹中心孔（DIN 332-2 同源）：轴端需吊挂或电机转子用；"
            "60°锥大端 D2、120°护锥大端 D3")
    return notes


def _columns(kind: str, row) -> list[dict]:
    """Per-type dimension columns, named exactly per the standard figure
    (inkcad fig145.png) - A: D/l2/t, B: D1/D2/l2/t, C: D1/D2/D3/l/l1,
    R: D/l_min/r_max/r_min."""
    if kind == "A":
        _, D, l2, t, _br = row
        return [
            {"name": "D", "value_mm": float(D),
             "note": "60°锥大端（端面口部）"},
            {"name": "l2", "value_mm": float(l2),
             "note": "锥形部分轴向长度=(D−d)/2/tan30°"},
            {"name": "t", "value_mm": float(t), "note": "参考"},
        ]
    if kind == "B":
        _, D1, D2, l2, t, _br = row
        return [
            {"name": "D1", "value_mm": float(D1),
             "note": "60°锥大端（与 A 型 D 同值）"},
            {"name": "D2", "value_mm": float(D2), "note": "120°护锥大端"},
            {"name": "l2", "value_mm": float(l2),
             "note": "锥+护锥轴向长度=(D1−d)/2/tan30°+(D2−D1)/2/tan60°"},
            {"name": "t", "value_mm": float(t), "note": "参考"},
        ]
    if kind == "C":
        m, D1, D2, D3, l, l1 = row
        return [
            {"name": "D1", "value_mm": float(D1), "note": "螺纹孔口"},
            {"name": "D2", "value_mm": float(D2), "note": "60°锥大端"},
            {"name": "D3", "value_mm": float(D3), "note": "120°护锥大端"},
            {"name": "l", "value_mm": float(l), "note": "螺纹长度"},
            {"name": "l1", "value_mm": float(l1),
             "note": "参考（164580 页表头误标 t，inkcad 型式图钉死 l1）"},
        ]
    # R
    _, D, lmin, rmax, rmin, _br = row
    return [
        {"name": "D", "value_mm": float(D), "note": "60°锥大端（端面口部）"},
        {"name": "l_min", "value_mm": float(lmin), "note": "孔深最小"},
        {"name": "r_max", "value_mm": float(rmax),
         "note": "圆弧半径上限（与 R 型中心钻 GB/T 6078.3 一致）"},
        {"name": "r_min", "value_mm": float(rmin),
         "note": "圆弧半径下限"},
    ]


def _marking(kind: str, d: float, row) -> str:
    """GB/T 4459.5-1999 marking pair = (d, characteristic large end):
    A/R -> D, B -> D2. Only A/B examples are source-verified (教材表
    7-11 + mechtool: A4/8.5、A1.6/3.35、B2.5/8); C/R format not
    guessed."""
    if kind == "A":
        return "%s%s/%s" % (kind, _fmt(d), _fmt(row[1]))
    if kind == "B":
        return "%s%s/%s" % (kind, _fmt(d), _fmt(row[2]))
    return ""


def query_center_hole(kind: str, d: float) -> dict:
    """One GB/T 145-2001 center hole row; raises FitQueryError with
    NX_BAD_TOOL_PARAMS (bad kind / d<=0) or NX_CENTER_HOLE_NOT_IN_TABLE
    (d not a nominal row)."""
    kind_v = str(kind or "").strip().upper()
    if kind_v not in _TYPES:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "kind=%r: must be one of A（不带护锥）| B（带护锥）|"
            " C（带螺纹）| R（弧形）" % kind)
    d = float(d)
    if not (d > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "d= must be a positive nominal (bore d for A/B/R, thread"
            " nominal for C) in mm, got %r" % d)
    letter, type_cn, _rows = _TYPES[kind_v]
    row = _row_of(kind_v, d)
    nominal = float(row[0])
    bracketed = bool(row[-1]) if kind_v != "C" else False
    cols = _columns(kind_v, row)
    marking = _marking(kind_v, nominal, row)

    col_txt = "、".join(
        "%s=%s" % (c["name"], _fmt(c["value_mm"])) for c in cols)
    msg = "%s 型中心孔 d=%s（%s型，%s）：%s" % (
        letter, _fmt(nominal), type_cn, _fmt(d), col_txt)
    if marking:
        msg += "；GB/T 4459.5-1999 标记对 %s（特征大端：A/R 取 D、B 取 D2）" % (
            marking)
    else:
        msg += "；标记格式见 GB/T 4459.5-1999 图例（本表仅核 A/B 示例）"
    if bracketed:
        msg += "；括号内尺寸尽量不用"
    msg += "（GB/T 145-2001 参考表；中心孔加工以图面与工艺卡为准）"

    return {
        "status": "success",
        "query_kind": letter,
        "type_cn": type_cn,
        "query_d": d,
        "d_nominal": nominal,
        "thread": ("M%s" % _fmt(nominal)) if kind_v == "C" else "",
        "bracketed": bracketed,
        "columns": cols,
        "marking": marking,
        "notes": _notes(kind_v),
        "d_list": _d_list(kind_v),
        "coverage": _COVERAGE,
        "message": msg,
    }
