"""GB/T 1098-2003 (Woodruff keyways 半圆键键槽的剖面尺寸) / GB/T
1099.1-2003 (Normal woodruff keys 普通型半圆键) reference tables -
embedded.

nx_query_woodruff 的数据层（纯 Python，零 NX 流量，NX 未启动也可用）。
回答的是工艺员开半圆键槽（月牙键槽）工序/验算图纸前的查询："图面标
键 6×10×25，键槽多深、槽宽标什么公差带、键坯怎么写"。键槽宽 b 系列
1~10 mm（16 行键规格）。

两型键规格同行并印（两源一致）：普通型 b×h×d1（GB/T 1099.1）与平底型
b×h×d1（GB/T 1099.2，h 较小）——键槽（槽宽 b、槽深 t1/t2、圆角 r）
两型共用同一行。

**2003 版取消了"轴的公称直径 d"列**（1095 同款，54 班已注），本工具
按键宽 b 精确公称查询（1e-6 窗口绝不 fuzzy），同宽多行一次全回（b=2/3/
4/6 各 2 行、b=5 有 3 行——由图面键规格或设计手册 d 对照选行，绝不
按未收录的 d 映射猜行）。

数据三源仲裁（56 班，证据存 work/tmp_semikey/）：
- 官方 GB/T 1099.1-2003 标准全文 PDF（深大存档 gbt1099.1_2003.pdf，
  4 页逐页目检 + h/D 公差列分格线像素目检）——键尺寸 16 行 b×h×D 与
  两源键槽表行名 16/16 逐行吻合；键公差：**b 宽度公差整列合并
  0/−0.025（非 h9 分档——官方扫描无横线分格，b=8/10 若按 h9 推导会
  错成 −0.036）**、h 与 D 均 h12（16+16 格与 IT12 分档恒等式逐格
  吻合——h=5 归 −0.12 段（3~6 段 IT12=120）由官方分格线钉死，整页
  缩略图目检曾误读为 −0.15；扁平化解析也曾把 D 的 −0.25/h 的 −0.18
  错挂到邻列——列归属以官方分格线为准）；倒角 s 分档 0.16~0.25 /
  0.25~0.40 / 0.40~0.60；标记示例 GB/T 1099.1 键 6×10×25。
- 机械工程师设计手册 GB/T 1098-2003 页（inkcad new05233 原页存档，
  rowspan/colspan 结构逐行提取）——键槽 16 行全量（t1/t2 及其分档、
  r 分档、槽宽五公差带印刷值）；注：对称度公差按 GB/T 1184-1996
  7~9 级（公称尺寸=键宽 b）、(d−t1)/(d+t2) 组合尺寸偏差按 t1/t2 偏差
  选取且 (d−t1) 取负号。
- 164580.com GB/T 1098-2003 全表（info_416823 原页存档）——16 行
  数值与 inkcad 逐格全同；**其"半径 R"列 min/max 印反**（0.16/0.08
  等，min>max 不合逻辑），按 inkcad 印刷序（0.08~0.16 等）裁决。
- 槽宽五公差带数值是**推导值不是手录值**（54 班同款纪律）：GB/T
  1098 只定字母（正常联结 轴N9/毂JS9、紧密联结 轴和毂P9、松联结
  轴H9/毂D10——与 GB/T 1095 同字母集），数值=GB/T 1800.1 在键宽 b
  处的区带——推导链复用 keyway_tables._zone（同包单一真源），三个
  印刷带宽段（b≤3 / 3<b≤6 / 6<b≤10）×5 带共 15 格推导值与两源印刷
  值逐格吻合。
- 行内自洽恒等式（单测钉死防"修"回）：**t2 = (h − t1) + 0.2（前 7
  行）/ + 0.3（后 9 行）**全 16 行成立——键顶到毂槽底的装配间隙，
  16 个 t1/t2 对的联合防错网。

t1/t2 偏差分档按两源印刷结构逐行钉死（不做值域推断）：t1 +0.1/0
（b=1~2.5 五行）、+0.2/0（3×5/3×6.5/4×6.5/4×7.5/5×6.5/5×7.5 六行）、
+0.3/0（5×9/6×9/6×10/8×11/10×13 五行）；t2 +0.1/0（前 13 行）、
+0.2/0（后 3 行——6×10×25/8×11×28/10×13×32；t2=2.8 在两档均出现，
两源结构一致照录）。
本工具是**查询面**：半圆键槽的实际加工以图面标注与工艺卡为准。
"""

from .fit_tables import FitQueryError
from .keyway_tables import _zone

# --------------------------------------------------- 键槽剖面尺寸表 --------
# 16 行（GB/T 1098-2003 两源全同）：(b, h, d1, 平底型 h, 平底型 d1, t1,
# t1_tol, t2, t2_tol, r_min, r_max, s_min, s_max, h_tol, d1_tol)
# h_tol/d1_tol 为官方 1099.1 印刷值（h12 分档裁决 inkcad 后），s 为键
# 倒角或倒圆（GB/T 1099.1）。
_ROWS = [
    # b    h    d1   h_flat d1_flat t1   t1tol    t2   t2tol    rmin  rmax  smin  smax  htol   d1tol
    (1.0, 1.4, 4.0, 1.1, 4.0, 1.0, "+0.1/0", 0.6, "+0.1/0", 0.08, 0.16, 0.16, 0.25, "0/-0.10", "0/-0.12"),
    (1.5, 2.6, 7.0, 2.1, 7.0, 2.0, "+0.1/0", 0.8, "+0.1/0", 0.08, 0.16, 0.16, 0.25, "0/-0.10", "0/-0.15"),
    (2.0, 2.6, 7.0, 2.1, 7.0, 1.8, "+0.1/0", 1.0, "+0.1/0", 0.08, 0.16, 0.16, 0.25, "0/-0.10", "0/-0.15"),
    (2.0, 3.7, 10.0, 3.0, 10.0, 2.9, "+0.1/0", 1.0, "+0.1/0", 0.08, 0.16, 0.16, 0.25, "0/-0.12", "0/-0.15"),
    (2.5, 3.7, 10.0, 3.0, 10.0, 2.7, "+0.1/0", 1.2, "+0.1/0", 0.08, 0.16, 0.16, 0.25, "0/-0.12", "0/-0.15"),
    (3.0, 5.0, 13.0, 4.0, 13.0, 3.8, "+0.2/0", 1.4, "+0.1/0", 0.08, 0.16, 0.16, 0.25, "0/-0.12", "0/-0.18"),
    (3.0, 6.5, 16.0, 5.2, 16.0, 5.3, "+0.2/0", 1.4, "+0.1/0", 0.08, 0.16, 0.25, 0.40, "0/-0.15", "0/-0.18"),
    (4.0, 6.5, 16.0, 5.2, 16.0, 5.0, "+0.2/0", 1.8, "+0.1/0", 0.16, 0.25, 0.25, 0.40, "0/-0.15", "0/-0.18"),
    (4.0, 7.5, 19.0, 6.0, 19.0, 6.0, "+0.2/0", 1.8, "+0.1/0", 0.16, 0.25, 0.25, 0.40, "0/-0.15", "0/-0.21"),
    (5.0, 6.5, 16.0, 5.2, 19.0, 4.5, "+0.2/0", 2.3, "+0.1/0", 0.16, 0.25, 0.25, 0.40, "0/-0.15", "0/-0.18"),
    (5.0, 7.5, 19.0, 6.0, 19.0, 5.5, "+0.2/0", 2.3, "+0.1/0", 0.16, 0.25, 0.25, 0.40, "0/-0.15", "0/-0.21"),
    (5.0, 9.0, 22.0, 7.2, 22.0, 7.0, "+0.3/0", 2.3, "+0.1/0", 0.16, 0.25, 0.25, 0.40, "0/-0.15", "0/-0.21"),
    (6.0, 9.0, 22.0, 7.2, 22.0, 6.5, "+0.3/0", 2.8, "+0.1/0", 0.16, 0.25, 0.25, 0.40, "0/-0.15", "0/-0.21"),
    (6.0, 10.0, 25.0, 8.0, 25.0, 7.5, "+0.3/0", 2.8, "+0.2/0", 0.25, 0.40, 0.25, 0.40, "0/-0.15", "0/-0.21"),
    (8.0, 11.0, 28.0, 8.8, 28.0, 8.0, "+0.3/0", 3.3, "+0.2/0", 0.25, 0.40, 0.40, 0.60, "0/-0.18", "0/-0.21"),
    (10.0, 13.0, 32.0, 10.4, 32.0, 10.0, "+0.3/0", 3.3, "+0.2/0", 0.25, 0.40, 0.40, 0.60, "0/-0.18", "0/-0.25"),
]

# 10×13×32 行的平底型 d1=32（164580/inkcad 行名一致）；5×6.5×16 行平底
# 型 d1=19（两源行名同为 5×5.2×19——平底型直径与普通型可不同）。

_B_LIST = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]

# 键宽 b 公差（GB/T 1099.1 表 1 整列合并——官方扫描无分格线，两源同）
_B_TOL = "0/-0.025"

_COVERAGE = ("key width b 1~10 exact nominal (GB/T 1098-2003, 16 rows:"
             " b=1/1.5/2.5 single, b=2/3/4/6 two rows, b=5 three rows);"
             " normal-type key GB/T 1099.1, flat-type GB/T 1099.2")


def _fmt(v: float) -> str:
    return ("%g" % v)


def _rows_of(b: float) -> list:
    """All GB/T 1098-2003 rows whose key width equals b (exact nominal,
    1e-6 mm window, no fuzzy); raises NX_WOODRUFF_NOT_IN_TABLE naming
    the series otherwise."""
    hits = [r for r in _ROWS if abs(r[0] - b) <= 1e-6]
    if not hits:
        raise FitQueryError(
            "NX_WOODRUFF_NOT_IN_TABLE",
            "woodruff key width b=%s mm is not a nominal of the embedded"
            " GB/T 1098-2003 table (b=1|1.5|2|2.5|3|4|5|6|8|10) - no"
            " guessing outside the standard; the 2003 revision dropped"
            " the shaft-diameter column, pick the row by the drawing's"
            " key spec (or a design-handbook d mapping)" % _fmt(b))
    return hits


def _zones(b: float) -> list[dict]:
    """The five slot-width zones (normal 轴N9/毂JS9 + tight 轴毂P9 +
    loose 轴H9/毂D10) DERIVED from GB/T 1800.1 at size b - 54 班同款
    推导链（同包单一真源），非手录。"""
    return [
        _zone(b, "N9", "shaft"),
        _zone(b, "JS9", "hub"),
        _zone(b, "P9", "shaft"),
        _zone(b, "P9", "hub"),
        _zone(b, "H9", "shaft"),
        _zone(b, "D10", "hub"),
    ]


def _notes() -> list[str]:
    return [
        "键槽（轴槽及轮毂槽）对称度公差：按 GB/T 1184-1996 附表 7~9 级"
        "选取，公称尺寸=键宽 b（标准注 1）",
        "(d−t1) 与 (d+t2) 组合尺寸的极限偏差按相应 t1/t2 的极限偏差"
        "选取，但 (d−t1) 的偏差值应取负号（标准注 2）",
        "GB/T 1098-2003 取消了 1979 版的轴径 d 列：选行按图面键规格或"
        "设计手册 d 对照，本工具按键宽 b 精确公称查询、同宽多行全回",
        "普通型半圆键标记（GB/T 1099.1 示例源）：GB/T 1099.1 键 b×h×d1；"
        "平底型键为 GB/T 1099.2（规格见行内 spec_flat，标记格式未单独"
        "取证不硬造）",
        "键宽 b 公差整列 0/−0.025（GB/T 1099.1 表 1 合并格，非 h9 分档）",
    ]


def query_woodruff(b: float) -> dict:
    """All GB/T 1098-2003 woodruff keyway rows for one key width b;
    raises FitQueryError with NX_BAD_TOOL_PARAMS (b<=0) or
    NX_WOODRUFF_NOT_IN_TABLE (b not a nominal)."""
    b = float(b)
    if not (b > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "b= must be a positive nominal key width in mm (1|1.5|2|2.5|"
            "3|4|5|6|8|10), got %r" % b)
    rows = _rows_of(b)
    entries = []
    for r in rows:
        (bw, h, d1, h_flat, d1_flat, t1, t1_tol, t2, t2_tol,
         rmin, rmax, smin, smax, h_tol, d1_tol) = r
        zones = _zones(bw)
        z = {x["code"] + "/" + x["part"]: x for x in zones}
        entries.append({
            "spec_normal": "%s×%s×%s" % (_fmt(bw), _fmt(h), _fmt(d1)),
            "spec_flat": "%s×%s×%s" % (_fmt(bw), _fmt(h_flat), _fmt(d1_flat)),
            "b_mm": float(bw),
            "h_mm": float(h),
            "d1_mm": float(d1),
            "h_flat_mm": float(h_flat),
            "d1_flat_mm": float(d1_flat),
            "t1_mm": float(t1),
            "t1_tol": t1_tol,
            "t2_mm": float(t2),
            "t2_tol": t2_tol,
            "r_min": float(rmin),
            "r_max": float(rmax),
            "zone_n9_shaft": z["N9/shaft"],
            "zone_js9_hub": z["JS9/hub"],
            "zone_p9_shaft": z["P9/shaft"],
            "zone_p9_hub": z["P9/hub"],
            "zone_h9_shaft": z["H9/shaft"],
            "zone_d10_hub": z["D10/hub"],
            "key_mark": "GB/T 1099.1 键 %s×%s×%s" % (
                _fmt(bw), _fmt(h), _fmt(d1)),
            "key_b_tol": _B_TOL,
            "key_h_tol": "h12 %s" % h_tol,
            "key_d1_tol": "h12 %s" % d1_tol,
            "chamfer_min": float(smin),
            "chamfer_max": float(smax),
        })

    def _zone_txt(zd):
        return "%s(ES%+.3f/EI%+.3f)" % (
            zd["code"], zd["upper_mm"], zd["lower_mm"])

    e0 = entries[0]
    msg = ("半圆键槽键宽 b=%s（GB/T 1098-2003，%d 行）：%s。行内：轴槽深 "
           "t1=%s（%s）、毂槽深 t2=%s（%s）、槽底圆角 r %s~%s；槽宽公差带"
           "（GB/T 1800.1 在 b 处推导）正常联结 轴%s/毂%s、紧密联结 轴毂"
           "均 %s、松联结 轴%s/毂%s；普通型键坯标记 %s（键宽 %s、键高 "
           "h12 %s、直径 h12 %s、倒角 %s~%s）" % (
               _fmt(b), len(entries),
               "；".join(e["spec_normal"] + "（平底型 " + e["spec_flat"]
                         + "）" for e in entries),
               _fmt(e0["t1_mm"]), e0["t1_tol"], _fmt(e0["t2_mm"]),
               e0["t2_tol"], _fmt(e0["r_min"]), _fmt(e0["r_max"]),
               _zone_txt(e0["zone_n9_shaft"]), _zone_txt(e0["zone_js9_hub"]),
               _zone_txt(e0["zone_p9_shaft"]), _zone_txt(e0["zone_h9_shaft"]),
               _zone_txt(e0["zone_d10_hub"]), e0["key_mark"], _B_TOL,
               e0["key_h_tol"].replace("h12 ", ""),
               e0["key_d1_tol"].replace("h12 ", ""),
               _fmt(e0["chamfer_min"]), _fmt(e0["chamfer_max"])))
    if len(entries) > 1:
        msg += "；同宽 %d 行由图面键规格或设计手册 d 对照选行（2003 版已取消轴径列）" % len(entries)
    msg += "（GB/T 1098-2003/1099.1-2003 参考表；半圆键槽加工以图面与工艺卡为准）"

    return {
        "status": "success",
        "query_b": b,
        "b_list": list(_B_LIST),
        "rows": entries,
        "notes": _notes(),
        "coverage": _COVERAGE,
        "message": msg,
    }
