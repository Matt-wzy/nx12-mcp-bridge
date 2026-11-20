"""GB/T 1095-2003 (Square and rectangular keyways) / GB/T 1096-2003
(Square and rectangular keys) 平键键槽 reference tables - embedded.

nx_query_keyway 的数据与计算层（纯 Python，零 NX 流量，NX 未启动也可
用）。回答的是工艺员开键槽工序前的查询："轴径 Ø25 的键槽该是多大、
槽深多少、槽宽公差带标什么、键坯怎么写"。

覆盖包络（刻意收窄，54 班）：
- 轴径 d 6~230 mm，20 段（自6~8 / >8~10 / ... / >200~230），键宽 b=2~50。
  **d 列映射是教科书惯例表**（GB/T 1095-2003 正文取消了"轴的公称直径
  d"列，改为按键宽 b 选键槽——但 d→b×h 映射仍是教材/手册通行的选键
  入口，本表照录教材附表 12 的 20 段）；d 超包络报 NX_KEYWAY_NOT_IN_TABLE
  绝不硬造（>230 的 56~100 宽键无权威 d 映射源）。
- 连接形式三种：正常联结（轴槽 N9 / 毂槽 JS9，缺省）、紧密联结（轴和
  毂 P9）、松联结（轴槽 H9 / 毂槽 D10，导向键/滑键）。
- 键长 L 系列 6~500（36 值，h14）；键宽 h8 / 键高 h11；b≥8 的长键附录 A
  起键螺孔。

**槽宽公差带数值是推导值不是手录表值**：GB/T 1095 只规定键槽宽用哪些
公差带字母（N9/JS9/P9/H9/D10），数值=GB/T 1800.1 在尺寸 b 处的区带。
推导链全部复用 fit_tables（53 班双重仲裁过的 IT 表与轴 p 值）+ 本模块
内嵌孔 D 基本偏差 6 值（D10=D+IT10）：
- H9 = +IT9/0；JS9 = ±IT9/2；N9：>3 段 ES=0/EI=-IT9、≤3 段 ES=-4；
  P9 = -ei(p)、≤3 段 p=+6；D10 = D_ei / D_ei+IT10。
推导值与教材附表 12 的 N9/P9/H9/D10 四列**逐格吻合**，并避开教材两处
排印勘误（见下）。

⚠ 教材附表 12 两处勘误（54 班比对发现，本工具按推导值规避）：
1. **JS9 列整体上移一档**：教材 b=12~18 印 ±0.026（>18~30 段 IT9=52
   之半），b=20~28 印 ±0.031、b=32~45 印 ±0.037——同一行内 N9 用
   -0.043/-0.052/-0.062（>10~18 / >18~30 / >30~50 段）而 JS9 却取下
   一段的 IT9/2，自相矛盾。正确值=JS9(±IT9/2) 在尺寸 b 处：b=12~18
   ±0.0215、b=20~28 ±0.026、b=32~50 ±0.031（与 mechtool.cn / 164580
   对照吻合，IT 定义强制）。
2. **b=8~10 的 P9 EI 印 -0.042**（上一段 >3~6 的值错位）——正确
   -0.015/-0.051（p=15、IT9=36；mechtool/164580 同证）。

数值来源（双源仲裁）：
- 教材《机械制图》附表 12/13（GB/T 1095-2003 / 1096-2003 摘编，本机存
  work/tmp_keyway/jxjc_gbt1095.pdf 逐页目检）；
- GB/T 1096-2003 表 1 全页 PDF（work/tmp_keyway/gbt1095_2003.pdf——键
  宽 h8 / 键高 h11 / 长度 L h14 / 倒角 s / 附录 A 起键螺孔）；
- 网页对照（164580.com / mechtool.cn 键槽全表、减速机样本 >200~230
  50×28 行）。h8/h11/h14 亦可用 IT8/IT11/IT14 推导复核——与 1096 表逐
  格吻合。
本工具是**查询面**：键槽的实际加工以图面标注与工艺卡为准；图面上的
键槽尺寸标注仍由 NX 绘图工具完成。
"""

from .fit_tables import (
    FitQueryError,
    _FINE_120,
    _SHAFT_POS,
    it_grade_um,
)

# ------------------------------------------------------- 键槽剖面尺寸表 --
# 20 段（GB/T 1095-2003 摘编教材附表 12 全量）：d 段 -> (b, h, t1, t2,
# r_min, r_max)。首段"自6~8"含 6 与 8 两端，其余 ">lo~hi" 上界含。
_SEGMENTS_D = [(6, 8), (8, 10), (10, 12), (12, 17), (17, 22), (22, 30),
               (30, 38), (38, 44), (44, 50), (50, 58), (58, 65), (65, 75),
               (75, 85), (85, 95), (95, 110), (110, 130), (130, 150),
               (150, 170), (170, 200), (200, 230)]
_KEYWAYS = {
    (6, 8):    (2, 2, 1.2, 1.0, 0.08, 0.16),
    (8, 10):   (3, 3, 1.8, 1.4, 0.08, 0.16),
    (10, 12):  (4, 4, 2.5, 1.8, 0.16, 0.25),
    (12, 17):  (5, 5, 3.0, 2.3, 0.16, 0.25),
    (17, 22):  (6, 6, 3.5, 2.8, 0.16, 0.25),
    (22, 30):  (8, 7, 4.0, 3.3, 0.25, 0.40),
    (30, 38):  (10, 8, 5.0, 3.3, 0.25, 0.40),
    (38, 44):  (12, 8, 5.0, 3.3, 0.25, 0.40),
    (44, 50):  (14, 9, 5.5, 3.8, 0.25, 0.40),
    (50, 58):  (16, 10, 6.0, 4.3, 0.25, 0.40),
    (58, 65):  (18, 11, 7.0, 4.4, 0.25, 0.40),
    (65, 75):  (20, 12, 7.5, 4.9, 0.40, 0.60),
    (75, 85):  (22, 14, 9.0, 5.4, 0.40, 0.60),
    (85, 95):  (25, 14, 9.0, 5.4, 0.40, 0.60),
    (95, 110): (28, 16, 10.0, 6.4, 0.40, 0.60),
    (110, 130): (32, 18, 11.0, 7.4, 0.40, 0.60),
    (130, 150): (36, 20, 12.0, 8.4, 0.70, 1.00),
    (150, 170): (40, 22, 13.0, 9.4, 0.70, 1.00),
    (170, 200): (45, 25, 15.0, 10.4, 0.70, 1.00),
    (200, 230): (50, 28, 17.0, 11.4, 0.70, 1.00),
}

# 槽深 t1/t2 极限偏差（+上/0）按键宽分档（教材附表 12 直列，164580 同证）
# b 2~6: +0.1 / b 8~32: +0.2 / b 36~50: +0.3
_T_TOL_BY_B = [(6, 0.1), (32, 0.2), (50, 0.3)]

# 孔 D 基本偏差 EI（μm，GB/T 1800.1 D 列，键宽 b≤50 只用到 6 段）——
# D10 = D / D+IT10；推导值与教材附表 12 D10 列逐格吻合（+0.06/+0.02、
# +0.078/+0.03、+0.098/+0.04、+0.12/+0.05、+0.149/+0.065、+0.18/+0.08）
_D_EI = [(3, 20.0), (6, 30.0), (10, 40.0), (18, 50.0), (30, 65.0), (50, 80.0)]

# 连接形式：轴槽/毂槽公差带字母（GB/T 1095-2003 三种联结）
_CONNS = {
    "normal": ("N9", "JS9", "正常联结"),
    "tight": ("P9", "P9", "紧密联结"),
    "loose": ("H9", "D10", "松联结"),
}

# 键长 L 系列（GB/T 1096-2003，36 值）+ h14 公差（推导 0/-IT14 复核过）
_LENGTH_SERIES = [6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40, 45,
                  50, 56, 63, 70, 80, 90, 100, 110, 125, 140, 160, 180, 200,
                  220, 250, 280, 320, 360, 400, 450, 500]

# 起键螺孔（GB/T 1096-2003 附录 A，资料性；b≥8 的长键为取键而设）
_REMOVAL_THREAD = {8: "M3", 10: "M4", 12: "M5", 14: "M6", 16: "M6", 18: "M6",
                   20: "M8", 22: "M8", 25: "M10", 28: "M12", 32: "M12",
                   36: "M12", 40: "M12", 45: "M16", 50: "M16"}

_COVERAGE = ("shaft d 6-230 (20 segments -> key b 2-50, GB/T 1095-2003"
             " textbook mapping), conn=normal|tight|loose, key length"
             " series 6-500 (h14), removal thread (GB/T 1096 附录A) b>=8")


def _seg_of(d: float) -> tuple[int, float, float]:
    """Index + (lo, hi) of the keyway d segment (first segment 自6~8 has
    both ends inclusive, the rest are >lo~hi)."""
    for i, (lo, hi) in enumerate(_SEGMENTS_D):
        if i == 0:
            if lo <= d <= hi:
                return i, lo, hi
        elif lo < d <= hi:
            return i, lo, hi
    raise FitQueryError(
        "NX_KEYWAY_NOT_IN_TABLE",
        "shaft diameter %.3f mm is outside the embedded keyway table"
        " (d 6~230 -> key b 2~50, 20 segments) - the textbook d mapping"
        " ends at 230 and >230 keys (b 56~100) have no authoritative"
        " d->key mapping to embed, consult GB/T 1095-2003 / design"
        " requirement" % d)


def _t_tol(b: float) -> str:
    for hi, tol in _T_TOL_BY_B:
        if b <= hi:
            return "+%.1f/0" % tol
    raise FitQueryError("NX_KEYWAY_NOT_IN_TABLE", "b out of envelope")


def _d_ei(b: float) -> float:
    for hi, val in _D_EI:
        if b <= hi:
            return val
    raise FitQueryError("NX_KEYWAY_NOT_IN_TABLE", "b out of envelope")


def _p_ei(b: float) -> float:
    """Shaft p fundamental deviation at size b (μm) - reused verbatim from
    fit_tables' double-sourced table (same package, one source of truth)."""
    idx, _, _ = None, None, None
    for i, (lo, hi) in enumerate(_FINE_120):
        if lo < b <= hi:
            idx = i
            break
    if idx is None:
        raise FitQueryError("NX_KEYWAY_NOT_IN_TABLE", "b out of envelope")
    return float(_SHAFT_POS["p"][idx])


def _zone(b: float, code: str, part: str) -> dict:
    """One slot-width tolerance zone at size b (the GB/T 1800 zone of the
    letter applied to the key width - derivation, not transcription)."""
    it9 = it_grade_um(float(b), 9)
    if code == "H9":
        up, lo = it9, 0.0
        fund = "EI=0（H 基准），IT9=%gμm" % it9
    elif code == "N9":
        if b <= 3:
            up = -4.0
            fund = "≤3mm 等级无关 ES=-4μm（N 表值），IT9=%gμm" % it9
        else:
            up = 0.0
            fund = "ES=0（N>IT9 特例），IT9=%gμm" % it9
        lo = up - it9
    elif code == "P9":
        if b <= 3:
            up = -6.0
            fund = "≤3mm 等级无关 ES=-6μm（P 表值），IT9=%gμm" % it9
        else:
            pei = _p_ei(b)
            up = -pei
            fund = "ES=-ei(p=%+.0fμm)（≥IT8 一般规则），IT9=%gμm" % (pei, it9)
        lo = up - it9
    elif code == "JS9":
        half = it9 / 2.0
        up, lo = half, -half
        fund = "±IT9/2（JS 对称），IT9=%gμm" % it9
    elif code == "D10":
        ei = _d_ei(b)
        it10 = it_grade_um(float(b), 10)
        up, lo = ei + it10, ei
        fund = "EI=D=%+.0fμm，IT10=%gμm（D10=D+IT10）" % (ei, it10)
    else:  # pragma: no cover - codes fixed by _CONNS
        raise FitQueryError("NX_BAD_TOOL_PARAMS", "zone %r" % code)
    return {
        "code": code,
        "part": part,
        "upper_um": up,
        "lower_um": lo,
        "upper_mm": up / 1000.0,
        "lower_mm": lo / 1000.0,
        "max_limit_mm": b + up / 1000.0,
        "min_limit_mm": b + lo / 1000.0,
        "fundamental": fund,
    }


def query_keyway(d: float, conn: str = "normal") -> dict:
    """Compute the GB/T 1095 keyway spec for one shaft diameter; raises
    FitQueryError with NX_BAD_TOOL_PARAMS (bad conn / d<=0) or
    NX_KEYWAY_NOT_IN_TABLE (d outside 6~230)."""
    d = float(d)
    if not (d > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "d= must be a positive shaft diameter in mm, got %r" % d)
    conn_v = str(conn or "").strip().lower()
    if conn_v not in _CONNS:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "conn=%r: must be one of normal（正常联结, 轴N9/毂JS9）|"
            " tight（紧密联结, 轴毂均P9）| loose（松联结, 轴H9/毂D10）"
            % conn)
    idx, lo, hi = _seg_of(d)
    b, h, t1, t2, rmin, rmax = _KEYWAYS[_SEGMENTS_D[idx]]
    shaft_code, hub_code, conn_cn = _CONNS[conn_v]
    seg_lbl = ("自%.0f~%.0f" % (lo, hi)) if idx == 0 else (
        ">%.0f~%.0f" % (lo, hi))
    shaft_zone = _zone(b, shaft_code, "shaft")
    hub_zone = _zone(b, hub_code, "hub")
    removal = _REMOVAL_THREAD.get(int(b), "")

    def _fmt(z):
        # 五个公差带字母全是孔侧（ES/EI）——键槽宽是槽 feature of size
        return "%s (ES%+.3f/EI%+.3f -> %.3f~%.3f)" % (
            z["code"], z["upper_mm"], z["lower_mm"],
            z["min_limit_mm"], z["max_limit_mm"])

    msg = ("轴径 Ø%g（段 %s）：键 %g×%g（标记 GB/T 1096 键 %g×%g×L，L 按"
           "轮毂宽自系列选、L≤10×b）" % (d, seg_lbl, b, h, b, h))
    msg += ("；轴槽深 t1=%g（%s）图面标 d−t1=%g，毂槽深 t2=%g（%s）图面标"
            " d+t2=%g" % (t1, _t_tol(b), d - t1, t2, _t_tol(b), d + t2))
    msg += "；%s：轴槽宽 %s、毂槽宽 %s" % (
        conn_cn, _fmt(shaft_zone), _fmt(hub_zone))
    msg += "；槽底圆角 r %g~%g" % (rmin, rmax)
    if removal:
        msg += "；长键起键螺孔 %s（GB/T 1096 附录A）" % removal
    msg += "（GB/T 1095-2003/1096-2003 参考表；键槽加工以图面与工艺卡为准）"
    return {
        "status": "success",
        "query_d": d,
        "query_conn": conn_v,
        "segment": seg_lbl,
        "key_b": float(b),
        "key_h": float(h),
        "t1_mm": t1,
        "t2_mm": t2,
        "t1_tol": _t_tol(b),
        "t2_tol": _t_tol(b),
        "dt1_mm": d - t1,
        "dt2_mm": d + t2,
        "r_min": rmin,
        "r_max": rmax,
        "shaft_zone": shaft_zone,
        "hub_zone": hub_zone,
        "conn_cn": conn_cn,
        "key_mark": "GB/T 1096 键 %g×%g×L" % (b, h),
        "key_b_tol": "h8 0/-%.3f" % (it_grade_um(float(b), 8) / 1000.0),
        "key_h_tol": "h11 0/-%.3f" % (it_grade_um(float(h), 11) / 1000.0),
        "length_series": [float(v) for v in _LENGTH_SERIES],
        "removal_thread": removal,
        "coverage": _COVERAGE,
        "message": msg,
    }
