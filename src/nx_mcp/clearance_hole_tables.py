"""GB/T 5277-1985 (Fasteners - clearance holes for bolts and screws
紧固件 螺栓和螺钉通孔) - embedded tables.

nx_query_clearance_hole 的数据层（纯 Python，零 NX 流量，NX 未启动
也可用）。回答的是过孔钻头选择面："M6 螺栓过孔，精装配/中等装配/
粗装配分别钻多大？"（60 班落地，工艺向自选——紧固件沉孔三部曲的
地基件：沉孔查询（counterbore/countersink/spotface）的 d1 列全部
来自本表的中等装配系列，独立工具化后钻头选择不再依赖沉孔上下文）。

标准结构（GB/T 5277-1985，eqv ISO 273:1979——GB/T 152.2-2014 官方
原件第2章引用的就是本版，现行性有官方背书）：一张表 51 规格按
螺纹公称直径 M1~M150，三列三档装配——精装配（H12）、中等装配
（H13，最常用——沉孔标准的 d1 列即本列）、粗装配（H14）。

数据多源仲裁（60 班，证据存 work/tmp_gbt152b/）：源1=164580
detail_16 全表转录；源2=mechtool.cn 通孔与沉孔页 5277 表——两独立
转录 51 规格 x 3 列 153 格逐格全同（本班程序化对账，零手抄 dump
生成数据）；结构恒等式：中等装配列 == 152.3 官方原件仲裁 d1 列
（M1.6~M36，59 班之二）与 152.4 双转录 d1 列（M1.6~M64，60 班）
逐位全同——三标准互证。

覆盖边界如实：nominal 出表 → NX_CLEARANCE_HOLE_NOT_IN_TABLE 点名
系列（M1~M150，注意 6~10 段缺 M9——螺纹系列本身如此）；nominal<=0
→ NX_BAD_TOOL_PARAMS。
"""

from .fit_tables import FitQueryError

# 螺纹公称直径 -> (精装配 H12, 中等装配 H13, 粗装配 H14)
_CLEARANCE_ROWS = {
    1: (1.1, 1.2, 1.3),
    1.2: (1.3, 1.4, 1.5),
    1.4: (1.5, 1.6, 1.8),
    1.6: (1.7, 1.8, 2),
    1.8: (2, 2.1, 2.2),
    2: (2.2, 2.4, 2.6),
    2.5: (2.7, 2.9, 3.1),
    3: (3.2, 3.4, 3.6),
    3.5: (3.7, 3.9, 4.2),
    4: (4.3, 4.5, 4.8),
    4.5: (4.8, 5, 5.3),
    5: (5.3, 5.5, 5.8),
    6: (6.4, 6.6, 7),
    7: (7.4, 7.6, 8),
    8: (8.4, 9, 10),
    10: (10.5, 11, 12),
    12: (13, 13.5, 14.5),
    14: (15, 15.5, 16.5),
    16: (17, 17.5, 18.5),
    18: (19, 20, 21),
    20: (21, 22, 24),
    22: (23, 24, 26),
    24: (25, 26, 28),
    27: (28, 30, 32),
    30: (31, 33, 35),
    33: (34, 36, 38),
    36: (37, 39, 42),
    39: (40, 42, 45),
    42: (43, 45, 48),
    45: (46, 48, 52),
    48: (50, 52, 56),
    52: (54, 56, 62),
    56: (58, 62, 66),
    60: (62, 66, 70),
    64: (66, 70, 74),
    68: (70, 74, 78),
    72: (74, 78, 82),
    76: (78, 82, 86),
    80: (82, 86, 91),
    85: (87, 91, 96),
    90: (93, 96, 101),
    95: (98, 101, 107),
    100: (104, 107, 112),
    105: (109, 112, 117),
    110: (114, 117, 122),
    115: (119, 122, 127),
    120: (124, 127, 132),
    125: (129, 132, 137),
    130: (134, 137, 144),
    140: (144, 147, 155),
    150: (155, 158, 165),
}
_NOMINALS = tuple(_CLEARANCE_ROWS)

_FITS = {
    "fine": {"cn": "精装配（H12）", "idx": 0},
    "medium": {"cn": "中等装配（H13）", "idx": 1},
    "coarse": {"cn": "粗装配（H14）", "idx": 2},
}

_COMMON_NOTES = (
    "GB/T 5277-1985（eqv ISO 273:1979）——GB/T 152.2-2014 官方原件"
    "第2章规范性引用的本版，现行性有官方背书",
    "三档装配公差带：精装配 H12、中等装配 H13、粗装配 H14——沉孔/"
    "锪平类标准的 d1 列即本表中等装配系列",
    "中等装配为最常用档（一般连接），精装配用于精密定位/需铰孔场合，"
    "粗装配用于粗糙铸锻件孔或利用废料冲孔（选用随装配精度要求）",
    "GB/T 152 系列指路：152.2 沉头螺钉用沉孔（nx_query_countersink）、"
    "152.3 圆柱头用沉孔（nx_query_counterbore）、152.4 六角头螺栓和"
    "六角螺母用沉孔（nx_query_spotface）——其 d1 列均与本表中档一致",
)


def _fmt(v) -> str:
    return "%g" % v


def _norm_fit(fit) -> str:
    f = str(fit or "").strip().lower()
    if f not in _FITS:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "fit=%r: must be one of fine（精装配 H12）| medium（中等"
            "装配 H13，最常用）| coarse（粗装配 H14）" % fit)
    return f


def query_clearance_hole(nominal: float, fit: str = "medium") -> dict:
    """One GB/T 5277-1985 clearance-hole row: nominal (thread M size
    in mm, exact-nominal 1e-6 window, never fuzzy) + fit (fine
    精装配 H12 / medium 中等装配 H13, default - the series every
    counterbore standard's d1 column uses / coarse 粗装配 H14).
    Raises FitQueryError with NX_BAD_TOOL_PARAMS (bad fit, nominal<=0)
    or NX_CLEARANCE_HOLE_NOT_IN_TABLE (nominal outside M1~M150; note
    M9 is not a thread size in the series)."""
    fit_key = _norm_fit(fit)
    nominal = float(nominal)
    if not (nominal > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the thread M size in mm (e.g. 6 for M6), "
            "got %r" % nominal)

    series = "/".join(_fmt(s) for s in _NOMINALS)
    hit = None
    for size in _NOMINALS:
        if abs(size - nominal) <= 1e-6:
            hit = size
            break
    if hit is None:
        raise FitQueryError(
            "NX_CLEARANCE_HOLE_NOT_IN_TABLE",
            "nominal=M%s has no row in the embedded GB/T 5277-1985 "
            "series (%s mm) - no guessing outside the standard"
            % (_fmt(nominal), series))

    fine, medium, coarse = _CLEARANCE_ROWS[hit]
    spec = _FITS[fit_key]
    dh = (fine, medium, coarse)[spec["idx"]]
    msg = ("GB/T 5277-1985 螺栓和螺钉通孔：M%s —— 精装配 %s（H12）、"
           "中等装配 %s（H13）、粗装配 %s（H14）；%s 钻头按 %s 选。"
           "沉孔/锪平类标准的 d1 列即本表中等装配系列。"
           % (_fmt(hit), _fmt(fine), _fmt(medium), _fmt(coarse),
              spec["cn"], _fmt(dh)))
    row_mm = {"fine": fine, "medium": medium, "coarse": coarse}
    return {
        "status": "success",
        "nominal": hit,
        "fit": fit_key,
        "fit_cn": spec["cn"],
        "dh_mm": dh,
        "row_mm": row_mm,
        "notes": list(_COMMON_NOTES),
        "coverage": ("GB/T 5277-1985 表：M%s mm 共 %d 规格（三档装配 "
                     "H12/H13/H14）" % (series, len(_NOMINALS))),
        "message": msg,
    }
