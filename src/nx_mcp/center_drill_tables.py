"""GB/T 6078 (Centre drills 中心钻) reference tables - embedded.

nx_query_center_drill 的数据层（纯 Python，零 NX 流量，NX 未启动也可
用）。回答的是车削/磨削工序打中心孔前的**选刀面**："图面标 A2.5/8.5
中心孔，用哪支中心钻？柄多大、全长多少、标记怎么写、打孔切削用量
给多少？"——nx_query_center_hole（GB/T 145-2001 中心孔）的刀具侧
姊妹件：先 nx_query_center_hole 定孔型，再本工具选钻。

现行版与版本课（64 班）：**GB/T 6078-2016**（2016-02-24 发布、
2016-09-01 实施）代替 1998 年四部分（6078.1 A 型型式和尺寸 /
6078.2 B 型 / 6078.3 R 型 / 6078.4 技术条件）——openstd 官方页
证实现行；但 2016 版系采标件，openstd 明示"版权保护不提供在线阅
读"，2016 表格原文不可公开核得。本工具数值按 **1998 三部分官方原
件扫描件**逐格钉死（work/tmp_cdrill/，仓库外），**数值未随版本换
代漂移的证据链**：
- DIN 333-1986-04 原件（Zentrierbohrer 60° Form R/A/B；GB 三部分
  前言自述分别等效采用 ISO 2541-1972/ISO 866-1975/ISO 2540-1973，
  DIN 与该三件 ISO 同源）——R 型 11 共享行、A 型 11 共享行（含
  ±2/±3 分组与 l2 上偏分组）逐格全同；
- 哈量集团现行样本页（MISUMI 目录 HLJ1_01_C p8，自称"符合国际 ISO
  标准和国家 GB 标准"）——A/B 型 11 行 d/d1/L/刃长逐格全同（B 型
  d1=11.2/14.0 柄径跳档在样本同值）；
- mmsonline TITEX K1113TIN 表——A 型 d/d1/全长 1.00~5.00 八行全同。
- 人工复核项：如取得 6078-2016 原件可逐格再钉（登记人工操作待办）。

系列差异如实（绝不并表硬凑）：GB A 型系列含 **(0.50)/(0.63)/(0.80)
三括号行**（DIN 333 无 0.63，且 DIN 0.5/0.8 全长 25 而 GB 括号行全
长 31.5——GB 为准）；DIN 有 d=12.5 行 GB 无（三型 GB 均止于
10.00，6078.4 表2 试验规范亦只到 d=10）——不采。

公差带（表头原文）：d k12、柄部 d1 h9；B 型 d2 亦 k12。l 全长分
±2/±3 两段（A/R 分界在 3.15/4.00 行之间，B 在 2.00/2.50 行之间
——各型照录不摊平）；l1 刃长 +上偏分组（A/B 同构：0.8→+0.2、
0.9→+0.3、1.1→+0.4、1.3/1.6→+0.6、2.0/2.5→+0.8、3.1/3.9→+1.0、
5.0/6.3/8.0→+1.2、10.1/12.8→+1.4）；R 型 l1 仅基本尺寸无偏差列。
GB A 型 d 用 k12 而 DIN 333 同位用 k13（+0.14 等）——标准间差异，
以 GB 为准。

结构恒等式（单测防错网，见 test_center_drill_tables.py）：B 型 d2
列==GB/T 145 A 型中心孔 D 列逐行（55 班孔表双源数据的免费仲裁）；
R 型 r 范围==GB/T 145 R 型中心孔表 r 列逐行；A/B 两型 l1 列共享
d 逐行同值同偏组；R 型 r_min(n+1)==r_max(n) 首尾相接链。

切削规范（GB/T 6078.4-1998 表2，官方原件，**1998 版参考值**）：
切削速度 8~10 m/min 全档；进给量 d≤2.00 手动，其后 A/B 型
0.03/0.04/0.06/0.08 mm/r、R 型 0.09/0.08/0.10/0.12 mm/r（**R 列
4.00 档 0.08 低于前档 0.09 系原件如此，非转录错——单测钉死防"修"
成单调**）；钻削深度 A==R 列、B 列略深；试坯 45 钢 170~200HB、
乳化液≥5 L/min、样本 5 件、单头钻孔数 20；注：机床转速/进给量与
本标准不符时，每分钟进给量应不低于按本标准计算的数值。

标记（原文标记示例，1998 部分版）：中心钻 A2.5/6.3 GB/T 6078.1-1998
/ 中心钻 B2.5/10 GB/T 6078.2-1998 / 中心钻 R2.5/6.3 GB/T 6078.3-1998；
螺旋槽型前缀"螺旋槽中心钻"，左切加后缀"-L"（引用标准号按现行版写
GB/T 6078-2016）。本工具回 marking 仅"中心钻 A2.5/6.3"主体。
GB/T 6078 **无 C 型中心钻**（C 型带螺纹中心孔由钻孔+攻丝完成，见
nx_query_center_hole C 型）——kind 只收 A/B/R。
"""

from .fit_tables import FitQueryError

# ------------------------------------------------------- A 型（不带护锥） --
# (d, d1 柄径, l 全长, l±, l1 刃长, l1 上偏, bracketed)
_TYPE_A_ROWS = [
    (0.50, 3.15, 31.5, 2.0, 0.8, 0.2, True),
    (0.63, 3.15, 31.5, 2.0, 0.9, 0.3, True),
    (0.80, 3.15, 31.5, 2.0, 1.1, 0.4, True),
    (1.00, 3.15, 31.5, 2.0, 1.3, 0.6, False),
    (1.25, 3.15, 31.5, 2.0, 1.6, 0.6, True),
    (1.60, 4.0, 35.5, 2.0, 2.0, 0.8, False),
    (2.00, 5.0, 40.0, 2.0, 2.5, 0.8, False),
    (2.50, 6.3, 45.0, 2.0, 3.1, 1.0, False),
    (3.15, 8.0, 50.0, 2.0, 3.9, 1.0, False),
    (4.00, 10.0, 56.0, 3.0, 5.0, 1.2, False),
    (5.00, 12.5, 63.0, 3.0, 6.3, 1.2, True),
    (6.30, 16.0, 71.0, 3.0, 8.0, 1.2, False),
    (8.00, 20.0, 80.0, 3.0, 10.1, 1.4, True),
    (10.00, 25.0, 100.0, 3.0, 12.8, 1.4, False),
]

# --------------------------------------------- B 型（带护锥 120°） --------
# (d, d1 柄径, d2 60°锥大端, l 全长, l±, l1 刃长, l1 上偏, bracketed)
_TYPE_B_ROWS = [
    (1.00, 4.0, 2.12, 35.5, 2.0, 1.3, 0.6, False),
    (1.25, 5.0, 2.65, 40.0, 2.0, 1.6, 0.6, True),
    (1.60, 6.3, 3.35, 45.0, 2.0, 2.0, 0.8, False),
    (2.00, 8.0, 4.25, 50.0, 2.0, 2.5, 0.8, False),
    (2.50, 10.0, 5.30, 56.0, 3.0, 3.1, 1.0, False),
    (3.15, 11.2, 6.70, 60.0, 3.0, 3.9, 1.0, False),
    (4.00, 14.0, 8.50, 67.0, 3.0, 5.0, 1.2, False),
    (5.00, 18.0, 10.60, 75.0, 3.0, 6.3, 1.2, True),
    (6.30, 20.0, 13.20, 80.0, 3.0, 8.0, 1.2, False),
    (8.00, 25.0, 17.00, 100.0, 3.0, 10.1, 1.4, True),
    (10.00, 31.5, 21.20, 125.0, 3.0, 12.8, 1.4, False),
]

# ------------------------------------------------------- R 型（弧形） ------
# (d, d1 柄径, l 全长, l±, l1 刃长(无偏差列), r max, r min, bracketed)
_TYPE_R_ROWS = [
    (1.00, 3.15, 31.5, 2.0, 3.0, 3.15, 2.5, False),
    (1.25, 3.15, 31.5, 2.0, 3.35, 4.0, 3.15, True),
    (1.60, 4.0, 35.5, 2.0, 4.25, 5.0, 4.0, False),
    (2.00, 5.0, 40.0, 2.0, 5.3, 6.3, 5.0, False),
    (2.50, 6.3, 45.0, 2.0, 6.7, 8.0, 6.3, False),
    (3.15, 8.0, 50.0, 2.0, 8.5, 10.0, 8.0, False),
    (4.00, 10.0, 56.0, 3.0, 10.6, 12.5, 10.0, False),
    (5.00, 12.5, 63.0, 3.0, 13.2, 16.0, 12.5, True),
    (6.30, 16.0, 71.0, 3.0, 17.0, 20.0, 16.0, False),
    (8.00, 20.0, 80.0, 3.0, 21.2, 25.0, 20.0, True),
    (10.00, 25.0, 100.0, 3.0, 26.5, 31.5, 25.0, False),
]

# --------------------------------------- 切削规范（6078.4-1998 表2） ------
# d -> (feed_AB mm/r(None=手动), feed_R mm/r, depth_A, depth_B, depth_R)
# depth None = 原件印"—"（该型无此规格——B/R 型 d<1 不存在）
_CUTTING_ROWS = {
    0.50: (None, None, 1.3, None, None),
    0.63: (None, None, 1.5, None, None),
    0.80: (None, None, 1.9, None, None),
    1.00: (None, None, 2.3, 2.6, 2.3),
    1.25: (None, None, 2.8, 3.2, 2.8),
    1.60: (None, None, 3.5, 4.0, 3.5),
    2.00: (None, None, 4.4, 5.0, 4.4),
    2.50: (0.03, 0.09, 5.5, 6.3, 5.5),
    3.15: (0.03, 0.09, 7.0, 8.0, 7.0),
    4.00: (0.04, 0.08, 8.9, 10.1, 8.9),
    5.00: (0.06, 0.10, 11.2, 12.7, 11.2),
    6.30: (0.08, 0.12, 14.0, 15.4, 14.0),
    8.00: (0.08, 0.12, 17.9, 19.5, 17.9),
    10.00: (0.08, 0.12, 22.5, 24.5, 22.5),
}

_KINDS = {
    "A": {"cn": "不带护锥（A 型）", "rows": _TYPE_A_ROWS,
          "series": "d=0.50~10.00（14 行，含 0.50/0.63/0.80 括号行）"},
    "B": {"cn": "带护锥（B 型）", "rows": _TYPE_B_ROWS,
          "series": "d=1.00~10.00（11 行）"},
    "R": {"cn": "弧形（R 型）", "rows": _TYPE_R_ROWS,
          "series": "d=1.00~10.00（11 行）"},
}

_ALL_D = sorted(set(_CUTTING_ROWS))

_L1_TOL_GROUPS = {
    0.8: 0.2, 0.9: 0.3, 1.1: 0.4, 1.3: 0.6, 1.6: 0.6, 2.0: 0.8,
    2.5: 0.8, 3.1: 1.0, 3.9: 1.0, 5.0: 1.2, 6.3: 1.2, 8.0: 1.2,
    10.1: 1.4, 12.8: 1.4,
}


def _fmt(v) -> str:
    return "%g" % v


def _norm_kind(kind) -> str:
    k = str(kind or "").strip().upper()
    if k in _KINDS:
        return k
    raise FitQueryError(
        "NX_BAD_TOOL_PARAMS",
        "kind=%r: must be one of A（不带护锥，缺省）| B（带护锥）| "
        "R（弧形）- GB/T 6078 has no C-type centre drill (C 型带螺纹"
        "中心孔由钻孔+攻丝完成, see nx_query_center_hole C 型)" % kind)


def _tol_text(up: float) -> str:
    return "+%s/0" % _fmt(up)


def query_center_drill(d: float, kind: str = "A") -> dict:
    """One GB/T 6078 centre-drill row (A/B/R) for an exact-nominal
    center-hole diameter d (1e-6 window, never fuzzy).
    Raises FitQueryError with NX_BAD_TOOL_PARAMS (bad kind - note the
    standard has no C-type drill; d<=0) or NX_CENTER_DRILL_NOT_IN_TABLE
    (d outside the kind's series - never an interpolation; per-kind
    coverage named, e.g. B/R start at d=1.00 while A carries the
    bracketed 0.50/0.63/0.80 rows)."""
    kind_key = _norm_kind(kind)
    d = float(d)
    if not (d > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "d= must be the 中心孔直径 in mm (the value the drawing "
            "marks before the slash, e.g. 2.5 for A2.5/8.5), got %r" % d)

    spec = _KINDS[kind_key]
    hit = None
    for row in spec["rows"]:
        if abs(row[0] - d) <= 1e-6:
            hit = row
            break
    if hit is None:
        hint = ""
        if kind_key in ("B", "R") and any(
                abs(r[0] - d) <= 1e-6 for r in _TYPE_A_ROWS):
            hint = (" (A 型系列含 d=%s 括号行——若工件是 A 型孔请 "
                    "kind=A)" % _fmt(d))
        raise FitQueryError(
            "NX_CENTER_DRILL_NOT_IN_TABLE",
            "d=%s has no %s row in the embedded GB/T 6078 series (%s; "
            "A 型 covers d=0.50~10.00 incl. bracketed 0.50/0.63/0.80, "
            "B/R cover d=1.00~10.00; GB has no d=12.5 row that DIN 333 "
            "carries - no guessing outside the standard and never an "
            "interpolation)%s" % (_fmt(d), kind_key, spec["series"],
                                  hint))

    feed_ab, feed_r, depth_a, depth_b, depth_r = _CUTTING_ROWS[hit[0]]
    feed = feed_r if kind_key == "R" else feed_ab
    depth = {"A": depth_a, "B": depth_b, "R": depth_r}[kind_key]

    if kind_key == "B":
        (_, d1, d2, ln, ltol, l1, l1up, bracketed) = hit
    else:
        d1, d2 = hit[1], None
        ln, ltol, l1, l1up = hit[2], hit[3], hit[4], hit[5]
        bracketed = hit[-1]

    marking = "中心钻 %s%s/%s" % (kind_key, _fmt(hit[0]), _fmt(d1))
    ltol_txt = "±%s" % _fmt(ltol)
    msg = ("GB/T 6078 %s 中心钻：中心孔 d=%s —— 柄径 d1=%s (h9)、"
           "全长 l=%s (%s)、刃长 l1=%s" % (
               kind_key, _fmt(hit[0]), _fmt(d1), _fmt(ln),
               ltol_txt, _fmt(l1)))
    if kind_key == "B":
        msg += "、60°锥大端 d2=%s (k12)" % _fmt(d2)
    elif kind_key == "R":
        msg += "（无偏差列）、弧形刃半径 r %s~%s" % (
            _fmt(hit[6]), _fmt(hit[5]))
    else:
        msg += " (%s)" % _tol_text(l1up)
    msg += "；标记 %s（引用标准号按现行版 GB/T 6078-2016）。" % marking

    notes = [
        "现行版 GB/T 6078-2016（2016-09-01 实施，代替 6078.1~.4-1998 "
        "四部分，openstd 官方页证实）；采标版权墙致 2016 全文不可公"
        "开在线核读，本工具数值按 1998 三部分官方原件扫描件逐格钉死",
        "数值连续性证据链：DIN 333-1986（GB 三部分分别等效采用 ISO "
        "2541/866/2540，DIN 同源）共享行逐格全同；哈量集团现行样本"
        "（自称符合 ISO 与 GB）A/B 型 11 行逐格全同；mmsonline "
        "TITEX 表 A 型八行全同——版本未漂移",
        "原文注：括号内的尺寸尽量不采用（bracketed=true 行如实回显）",
        "原文 3.2：容屑槽可为直槽或螺旋槽，由制造厂自行确定；除另有"
        "说明外均制成右切削（左切标记加 -L，螺旋槽型前缀"
        "「螺旋槽中心钻」）",
        "公差带（表头原文）：d k12、柄部 d1 h9（B 型 d2 亦 k12）——"
        "GB 与 DIN 333 同位 d 用 k13 系标准间差异，以 GB 为准",
    ]
    if kind_key == "B":
        notes.append(
            "B 型 d2=60°锥大端（=GB/T 145 A 型中心孔 D 列同值；120° "
            "护锥自 d2 向外张开，护锥大端本表不列）")
    if kind_key == "R":
        notes.append(
            "R 型 r=弧形刃半径范围（max/min），与 GB/T 145 R 型中心孔"
            "表的 r 列同值（双标准互证）；l1 仅基本尺寸无偏差列")
    if kind_key == "A":
        notes.append(
            "GB A 型系列比 DIN 333 多 d=0.50/0.63/0.80 三括号行；DIN "
            "有 d=12.5 行 GB 无——本工具只按 GB 系列")
    if feed is None and depth is not None:
        notes.append(
            "切削规范（GB/T 6078.4-1998 表2，1998 版参考）：进给量"
            "手动（d≤2.00 档）")
    notes.append(
        "姊妹工具指路：nx_query_center_hole（GB/T 145-2001 中心孔 "
        "A/B/C/R 型尺寸与标注——先定孔再选钻）；GB/T 6078 无 C 型"
        "中心钻（C 型带螺纹中心孔由钻孔+攻丝完成）")

    cutting_note = (
        "GB/T 6078.4-1998 表2（1998 版切削规范，试坯 45 钢 "
        "170~200HB、乳化液≥5L/min、切削速度 8~10 m/min；机床转速/"
        "进给量与本标准不符时，每分钟进给量应不低于按本标准计算的"
        "数值）")

    return {
        "status": "success",
        "kind": kind_key,
        "kind_cn": spec["cn"],
        "d_mm": hit[0],
        "shank_dia_mm": d1,
        "d2_mm": d2,
        "overall_len_mm": ln,
        "overall_len_tol": ltol_txt,
        "point_len_mm": l1,
        "point_len_tol": None if kind_key == "R" else _tol_text(l1up),
        "r_max_mm": hit[5] if kind_key == "R" else None,
        "r_min_mm": hit[6] if kind_key == "R" else None,
        "bracketed": bracketed,
        "marking": marking,
        "feed_mm_per_rev": feed,
        "feed_manual": feed is None,
        "test_drill_depth_mm": depth,
        "cutting_note": cutting_note,
        "notes": notes,
        "coverage": (
            "GB/T 6078 中心钻（1998 三部分官方原件表1）：A 型 14 行 "
            "d=0.50~10.00（含 0.50/0.63/0.80 括号行）、B 型 11 行 "
            "d=1.00~10.00、R 型 11 行 d=1.00~10.00，共 36 行"),
        "message": msg,
    }
