"""GB/T 3-1997 (Thread run-outs, undercuts and chamfers 普通螺纹收尾、
肩距、退刀槽和倒角) reference tables - embedded.

nx_query_thread_undercut 的数据层（纯 Python，零 NX 流量，NX 未启动也
可用）。回答的是工艺员车螺纹工序前的查询："M30×2 的轴，车螺纹前退刀槽
开多宽、槽底直径多大（标什么公差带）、槽底圆角多大；螺纹收尾留多长、
肩距留多长；螺母 M20 孔的内螺纹退刀槽多宽、直径多大"。车螺纹/攻丝
工序规划与图纸验算的查询面（57 班落地，56 班交接候选）。

标准结构（GB/T 3-1997，代替 GB 3-79，修改采用 ISO 3508:1976 与
ISO 4755:1983；std.samr.gov.cn 证实现行，hcno=007F25E9058BABD32B772AE
20CC707C5）：外螺纹两张表（表1 收尾/肩距、表2 退刀槽）+ 内螺纹两张表
（表3 收尾/肩距、表4 退刀槽），全部按螺距 P 索引：
- 表1 外螺纹的收尾和肩距：收尾 x max（一般/短的）+ 肩距 a max
  （一般/长的/短的）——P 0.2~6 共 24 行；注：优先选用"一般"；"短"
  仅用于结构受限制的螺纹件；B/C 级紧固件可采用"长"肩距。
- 表2 外螺纹的退刀槽：g2 max（槽宽上限 ≈3P）/ g1 min（槽宽下限）/
  dg（退刀槽直径，表值 d−offset）/ r≈（槽底圆角）——P 0.25~6 共
  23 行；注2：dg 公差 h13（d>3mm）/ h12（d≤3mm）——按**螺纹公称
  直径** d 选档，公差带数值加在解出的 dg 上（IT 值按 fit_tables 同
  源推导，见下）。图2：过渡角 α 不应小于 30°。
- 表3 内螺纹的收尾和肩距：收尾 X max（一般/短的）+ 肩距 A max
  （一般/长的）——P 0.2~6 共 24 行；注：容屑需要较大空间时可选用
  "长"肩距，结构限制时可选用"短"收尾。
- 表4 内螺纹的退刀槽：G1（一般/短的，=4P/=2P）/ Dg（退刀槽直径，
  P≤0.8 → D+0.3、P≥1 → D+0.5）/ R≈（≈0.5P）——P 0.5~6 共 18 行；
  注1："短"退刀槽仅在结构受限制时采用；注2：Dg 公差 H13。
- 倒角条款（正文 2.3/3.3）：外螺纹始端倒角一般 45°（也可 60°/30°），
  倒角深度 ≥ 螺纹牙型高度；搓（滚）丝外螺纹始端不完整螺纹轴向长度
  ≤ 2P。内螺纹入口端面倒角一般 120°（也可 90°），端面倒角直径
  (1.05~1)D。

数据三源仲裁（57 班，证据存 work/tmp_threadrelief/）：
- 源1（主）：GB/T 3-1997 官方标准扫描件原件（shguqiao aid=1050 直出
  5 页 PDF：封面 1997-06-06 批准 1998-01-01 实施 + 图1~4 + 表1~表4，
  逐页目检；争议格按 600dpi 像素钉死）；
- 源2：164580.com detail_148 / info_369512（同一站两页，机器可读，
  rowspan/colspan 结构保留）；
- 源3：finesz.com/GB3.php（机器可读）。
三源表2/表3/表4 逐格全同；表1 唯一分歧 P=1.75 收尾 x 一般：两个
HTML 源均印 **1.3**（共享同一转录链），官方扫描 600dpi 钉死 **4.3**
（≈2.5P 恒等式 4.375 → 印刷值 4.3 双向自洽；周边行 1.5/2/2.5 三源
全同）——宣布"转录错"前先排除自己解析器的错（56 班一课），本次
争议格按官方原件裁决，教训：两个 HTML 源一致≠正确，它们可能同链。
表2 P=5.5 g2=17.5 三源一致（≈3P 恒等式在该行破例：3×5.5=16.5）——
标准自身 quirk 照录不"修"（54 班 MJ 表同款纪律）。表4 Dg 合并格
（D+0.3 跨 P=0.5~0.8、D+0.5 跨 P=1~6）按官方扫描跨行结构 + 164580
rowspan（rs5/rs13）双证钉死；finesz 的扁平化解析丢失该跨行归属——
56 班"扁平化解析错挂合并格"一课的又一实例。

dg/Dg 公差带数值是**推导值不是手录值**：GB/T 3 只给代号（h13/h12/
H13），数值=GB/T 1800.1 在解出直径处的区带——复用 fit_tables 的
IT 表（53 班双重仲裁数据，同包单一真源）。h13/h12 的选档按**螺纹
公称直径 d**（标准注2 原文），IT 值查段按解出的 dg/Dg 尺寸（GB/T
1800.1 分段按被检尺寸）。

覆盖外绝不硬造：螺距非公称（0.22、1.1、7）报
NX_THREAD_UNDERCUT_NOT_IN_TABLE 点名系列；P=0.2 在表2 无行、内螺纹
P 0.2~0.45 在表4 无行——runout 行照回、undercut 置空并点名"表2
退刀槽自 P=0.25 起 / 表4 自 P=0.5 起"，绝不编造退刀槽值。本工具是
**查询面**：退刀槽的实际加工以图面标注与工艺卡为准。
"""

from .fit_tables import FitQueryError, it_grade_um

# ------------------------------------------------- 表1 外螺纹收尾/肩距 ----
# (P, x_general_max, x_short_max, a_general_max, a_long_max, a_short_max)
# 参考值: x 一般≈2.5P / 短的≈1.25P；a 一般≈3P / 长的=4P / 短的=2P
_T1_ROWS = [
    (0.2, 0.5, 0.25, 0.6, 0.8, 0.4),
    (0.25, 0.6, 0.3, 0.75, 1.0, 0.5),
    (0.3, 0.75, 0.4, 0.9, 1.2, 0.6),
    (0.35, 0.9, 0.45, 1.05, 1.4, 0.7),
    (0.4, 1.0, 0.5, 1.2, 1.6, 0.8),
    (0.45, 1.1, 0.6, 1.35, 1.8, 0.9),
    (0.5, 1.25, 0.7, 1.5, 2.0, 1.0),
    (0.6, 1.5, 0.75, 1.8, 2.4, 1.2),
    (0.7, 1.75, 0.9, 2.1, 2.8, 1.4),
    (0.75, 1.9, 1.0, 2.25, 3.0, 1.5),
    (0.8, 2.0, 1.0, 2.4, 3.2, 1.6),
    (1.0, 2.5, 1.25, 3.0, 4.0, 2.0),
    (1.25, 3.2, 1.6, 4.0, 5.0, 2.5),
    (1.5, 3.8, 1.9, 4.5, 6.0, 3.0),
    # ⚠ 两个 HTML 源（164580/finesz）均印 1.3——官方扫描 600dpi 钉死
    # 4.3（≈2.5P=4.375 自洽；两 HTML 共享同一转录链，一致≠正确）
    (1.75, 4.3, 2.2, 5.3, 7.0, 3.5),
    (2.0, 5.0, 2.5, 6.0, 8.0, 4.0),
    (2.5, 6.3, 3.2, 7.5, 10.0, 5.0),
    (3.0, 7.5, 3.8, 9.0, 12.0, 6.0),
    (3.5, 9.0, 4.5, 10.5, 14.0, 7.0),
    (4.0, 10.0, 5.0, 12.0, 16.0, 8.0),
    (4.5, 11.0, 5.5, 13.5, 18.0, 9.0),
    (5.0, 12.5, 6.3, 15.0, 20.0, 10.0),
    (5.5, 14.0, 7.0, 16.5, 22.0, 11.0),
    (6.0, 15.0, 7.5, 18.0, 24.0, 12.0),
]

# ------------------------------------------------- 表2 外螺纹退刀槽 -------
# (P, g2_max, g1_min, dg_offset（dg = d - offset）, r)
# 参考值: g2 ≈3P；dg 公差 h13（d>3mm）/ h12（d≤3mm）
_T2_ROWS = [
    (0.25, 0.75, 0.4, 0.4, 0.12),
    (0.3, 0.9, 0.5, 0.5, 0.16),
    (0.35, 1.05, 0.6, 0.6, 0.16),
    (0.4, 1.2, 0.6, 0.7, 0.2),
    (0.45, 1.35, 0.7, 0.7, 0.2),
    (0.5, 1.5, 0.8, 0.8, 0.2),
    (0.6, 1.8, 0.9, 1.0, 0.4),
    (0.7, 2.1, 1.1, 1.1, 0.4),
    (0.75, 2.25, 1.2, 1.2, 0.4),
    (0.8, 2.4, 1.3, 1.3, 0.4),
    (1.0, 3.0, 1.6, 1.6, 0.6),
    (1.25, 3.75, 2.0, 2.0, 0.6),
    (1.5, 4.5, 2.5, 2.3, 0.8),
    (1.75, 5.25, 3.0, 2.6, 1.0),
    (2.0, 6.0, 3.4, 3.0, 1.0),
    (2.5, 7.5, 4.4, 3.6, 1.2),
    (3.0, 9.0, 5.2, 4.4, 1.6),
    (3.5, 10.5, 6.2, 5.0, 1.6),
    (4.0, 12.0, 7.0, 5.7, 2.0),
    (4.5, 13.5, 8.0, 6.4, 2.5),
    (5.0, 15.0, 9.0, 7.0, 2.5),
    # ⚠ g2=17.5 破 ≈3P 恒等式（3×5.5=16.5）——三源（官方扫描/164580/
    # finesz）一致，标准自身 quirk 照录（54 班 MJ 表同款纪律）
    (5.5, 17.5, 11.0, 7.7, 3.2),
    (6.0, 18.0, 11.0, 8.3, 3.2),
]

# ------------------------------------------------- 表3 内螺纹收尾/肩距 ----
# (P, X_general_max, X_short_max, A_general_max, A_long_max)
# 参考值: X 一般=4P / 短的=2P；A 一般≈6~5P / 长的≈8~6.5P
_T3_ROWS = [
    (0.2, 0.8, 0.4, 1.2, 1.6),
    (0.25, 1.0, 0.5, 1.5, 2.0),
    (0.3, 1.2, 0.6, 1.8, 2.4),
    (0.35, 1.4, 0.7, 2.2, 2.8),
    (0.4, 1.6, 0.8, 2.5, 3.2),
    (0.45, 1.8, 0.9, 2.8, 3.6),
    (0.5, 2.0, 1.0, 3.0, 4.0),
    (0.6, 2.4, 1.2, 3.2, 4.8),
    (0.7, 2.8, 1.4, 3.5, 5.6),
    (0.75, 3.0, 1.5, 3.8, 6.0),
    (0.8, 3.2, 1.6, 4.0, 6.4),
    (1.0, 4.0, 2.0, 5.0, 8.0),
    (1.25, 5.0, 2.5, 6.0, 10.0),
    (1.5, 6.0, 3.0, 7.0, 12.0),
    (1.75, 7.0, 3.5, 9.0, 14.0),
    (2.0, 8.0, 4.0, 10.0, 16.0),
    (2.5, 10.0, 5.0, 12.0, 18.0),
    (3.0, 12.0, 6.0, 14.0, 22.0),
    (3.5, 14.0, 7.0, 16.0, 24.0),
    (4.0, 16.0, 8.0, 18.0, 26.0),
    (4.5, 18.0, 9.0, 21.0, 29.0),
    (5.0, 20.0, 10.0, 23.0, 32.0),
    (5.5, 22.0, 11.0, 25.0, 35.0),
    (6.0, 24.0, 12.0, 28.0, 38.0),
]

# ------------------------------------------------- 表4 内螺纹退刀槽 -------
# (P, G1_general, G1_short, Dg_offset（Dg = D + offset；P≤0.8→0.3,
# P≥1→0.5，官方扫描跨行结构 D+0.3 跨 P=0.5~0.8 / D+0.5 跨 P=1~6）, R)
# 参考值: G1 一般=4P / 短的=2P；R≈0.5P；Dg 公差 H13
_T4_ROWS = [
    (0.5, 2.0, 1.0, 0.3, 0.2),
    (0.6, 2.4, 1.2, 0.3, 0.3),
    (0.7, 2.8, 1.4, 0.3, 0.4),
    (0.75, 3.0, 1.5, 0.3, 0.4),
    (0.8, 3.2, 1.6, 0.3, 0.4),
    (1.0, 4.0, 2.0, 0.5, 0.5),
    (1.25, 5.0, 2.5, 0.5, 0.6),
    (1.5, 6.0, 3.0, 0.5, 0.8),
    (1.75, 7.0, 3.5, 0.5, 0.9),
    (2.0, 8.0, 4.0, 0.5, 1.0),
    (2.5, 10.0, 5.0, 0.5, 1.2),
    (3.0, 12.0, 6.0, 0.5, 1.5),
    (3.5, 14.0, 7.0, 0.5, 1.8),
    (4.0, 16.0, 8.0, 0.5, 2.0),
    (4.5, 18.0, 9.0, 0.5, 2.2),
    (5.0, 20.0, 10.0, 0.5, 2.5),
    (5.5, 22.0, 11.0, 0.5, 2.8),
    (6.0, 24.0, 12.0, 0.5, 3.0),
]

_SIDES = {
    "external": "外螺纹",
    "internal": "内螺纹",
}

_COVERAGE = ("GB/T 3-1997: external 表1 收尾/肩距 P=0.2~6 (24 values),"
             " 表2 退刀槽 P=0.25~6 (23 values); internal 表3 收尾/肩距"
             " P=0.2~6 (24 values), 表4 退刀槽 P=0.5~6 (18 values);"
             " dg tolerance h13 (d>3) / h12 (d<=3), Dg tolerance H13"
             " (band values derived from GB/T 1800.1 via fit_tables)")


def _fmt(v: float) -> str:
    return ("%g" % v)


def _series(rows) -> str:
    seen = []
    for row in rows:
        p = row[0]
        if p not in seen:
            seen.append(p)
    return "|".join(_fmt(p) for p in seen)


def _row_of_pitch(rows, pitch: float, table_no: int, table_cn: str):
    """Exact-nominal pitch lookup (1e-6 window eats float noise only)."""
    for row in rows:
        if abs(row[0] - pitch) <= 1e-6:
            return row
    raise FitQueryError(
        "NX_THREAD_UNDERCUT_NOT_IN_TABLE",
        "pitch P=%s mm is not a nominal of the embedded GB/T 3-1997 %s"
        " series (P=%s) - no guessing outside the standard"
        % (_fmt(pitch), table_cn, _series(rows)))


def _resolve_dg_band(diameter: float, tol_code: str, selector: float,
                     selector_cn: str) -> dict:
    """Band values for h13/h12 (external, es=0/ei=-IT) or H13 (internal,
    ES=+IT/EI=0) at the resolved undercut diameter - DERIVED from
    GB/T 1800.1 via fit_tables (53 班双重仲裁 IT 表，同包单一真源).
    tol_code selection rides on the thread nominal (标准注2 原文分档),
    the IT value segment follows the resolved diameter itself."""
    grade = int(tol_code[1:])
    it_um = it_grade_um(diameter, grade)
    if tol_code[0] == "H":   # internal: hole side, EI=0 / ES=+IT
        es_um = it_um
        ei_um = 0.0
    else:                    # external: shaft h side, ES=0 / EI=-IT
        es_um = 0.0
        ei_um = -it_um
    seg = ("≤3" if diameter <= 3.0 else ">3~6" if diameter <= 6.0 else
           ">6~10" if diameter <= 10.0 else
           ">10~18" if diameter <= 18.0 else
           ">18~30" if diameter <= 30.0 else
           ">30~50" if diameter <= 50.0 else
           ">50~80" if diameter <= 80.0 else
           ">80~120" if diameter <= 120.0 else
           ">120~180" if diameter <= 180.0 else
           ">180~250" if diameter <= 250.0 else
           ">250~315" if diameter <= 315.0 else
           ">315~400" if diameter <= 400.0 else ">400~500")
    return {
        "diameter_mm": float(diameter),
        "tol_code": tol_code,
        "es_um": float(es_um),
        "ei_um": float(ei_um),
        "upper_mm": round(diameter + es_um / 1000.0, 6),
        "lower_mm": round(diameter + ei_um / 1000.0, 6),
        "segment": seg,
        "source": ("公差带代号 %s 按螺纹公称直径 %s=%s mm 选档（GB/T 3"
                   " 注2）；带宽 IT%d=%s μm 按解出直径 %s mm 在 GB/T"
                   " 1800.1 %s 段推导（fit_tables 同源）"
                   % (tol_code, selector_cn, _fmt(selector), grade,
                      _fmt(it_um), _fmt(diameter), seg)),
    }


def query_thread_undercut(pitch: float, side: str,
                          nominal: float = 0.0) -> dict:
    """One GB/T 3-1997 run-out + undercut row pair; raises FitQueryError
    with NX_BAD_TOOL_PARAMS (bad side / pitch<=0 / nominal<0 or outside
    the 0-500 IT envelope) or NX_THREAD_UNDERCUT_NOT_IN_TABLE (non-
    nominal pitch)."""
    side_v = str(side or "").strip().lower()
    if side_v not in _SIDES:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "side=%r: must be one of external（外螺纹）| internal"
            "（内螺纹）" % side)
    pitch = float(pitch)
    if not (pitch > 0):
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "pitch= must be the thread pitch P in mm (exact nominal of"
            " GB/T 3-1997), got %r" % pitch)
    nominal = float(nominal)
    if nominal < 0:
        raise FitQueryError(
            "NX_BAD_TOOL_PARAMS",
            "nominal= must be the thread nominal diameter (d for"
            " external / D for internal) in mm, >= 0 to skip resolving,"
            " got %r" % nominal)

    is_ext = side_v == "external"
    if is_ext:
        runout_row = _row_of_pitch(
            _T1_ROWS, pitch, 1, "表1 外螺纹的收尾和肩距")
        undercut_row = None
        undercut_miss = None
        try:
            undercut_row = _row_of_pitch(
                _T2_ROWS, pitch, 2, "表2 外螺纹的退刀槽")
        except FitQueryError:
            undercut_miss = ("表2 外螺纹的退刀槽自 P=0.25 起，P=%s mm"
                             " 无退刀槽行（收尾/肩距见表1 行）——不硬造"
                             % _fmt(pitch))
    else:
        runout_row = _row_of_pitch(
            _T3_ROWS, pitch, 3, "表3 内螺纹的收尾和肩距")
        undercut_row = None
        undercut_miss = None
        try:
            undercut_row = _row_of_pitch(
                _T4_ROWS, pitch, 4, "表4 内螺纹的退刀槽")
        except FitQueryError:
            undercut_miss = ("表4 内螺纹的退刀槽自 P=0.5 起，P=%s mm"
                             " 无退刀槽行（收尾/肩距见表3 行）——不硬造"
                             % _fmt(pitch))

    runout = {
        "x_general_mm": float(runout_row[1]),
        "x_short_mm": float(runout_row[2]),
        "a_general_mm": float(runout_row[3]),
        "a_long_mm": float(runout_row[4]),
        "a_short_mm": float(runout_row[5]) if is_ext else 0.0,
    }

    undercut = None
    resolved = None
    notes = []
    if is_ext:
        notes = [
            "表1 注：应优先选用\"一般\"长度的收尾和肩距；\"短\"收尾和"
            "\"短\"肩距仅用于结构受限制的螺纹件上；产品等级为 B 或 C 级"
            "的螺纹紧固件可采用\"长\"肩距",
            "2.2 条：外螺纹退刀槽过渡角 α 不应小于 30°（图2）",
            "2.3 条：外螺纹始端端面的倒角一般为 45°，也可采用 60° 或"
            " 30° 倒角；倒角深度应大于或等于螺纹牙型高度。对搓（滚）丝"
            "加工的外螺纹，其始端不完整螺纹的轴向长度不能大于 2P",
            "dg 公差（表2 注2）：h13（d>3mm）/ h12（d≤3mm）——按螺纹"
            "公称直径 d 选档，带宽由 GB/T 1800.1 推导",
        ]
        if undercut_row is not None:
            _p, g2, g1, dg_off, r = undercut_row
            undercut = {
                "g2_max_mm": float(g2),
                "g1_min_mm": float(g1),
                "dg_expr": "d-%s" % _fmt(dg_off),
                "dg_offset_mm": float(dg_off),
                "r_mm": float(r),
            }
            if nominal > 0:
                if not (0 < nominal <= 500):
                    raise FitQueryError(
                        "NX_BAD_TOOL_PARAMS",
                        "nominal=%s mm is outside the 0~500 IT envelope"
                        " of the embedded GB/T 1800.1 table - give"
                        " nominal<=500 or omit it (pitch-only query)"
                        % _fmt(nominal))
                dg = nominal - dg_off
                tol_code = "h13" if nominal > 3.0 else "h12"
                resolved = _resolve_dg_band(
                    dg, tol_code, nominal, "d")
            notes.append(
                "dg 差值 %s mm 为槽底直径与螺纹公称直径之差（表值 d-%s）"
                "；实际去除量与图纸标注以工艺卡为准"
                % (_fmt(dg_off), _fmt(dg_off)))
    else:
        notes = [
            "表3 注：应优先选用\"一般\"长度的收尾和肩距；容屑需要较大"
            "空间时可选用\"长\"肩距，结构限制时可选用\"短\"收尾",
            "3.3 条：内螺纹入口端面的倒角一般为 120°，也可采用 90° 倒"
            "角；端面倒角直径为 (1.05~1)D",
            "表4 注1：\"短\"退刀槽仅在结构受限制时采用；注2：Dg 公差为"
            " H13；注3：D 为螺纹公称直径代号",
        ]
        if undercut_row is not None:
            _p, g1_gen, g1_short, dg_off, r = undercut_row
            undercut = {
                "G1_general_mm": float(g1_gen),
                "G1_short_mm": float(g1_short),
                "Dg_expr": "D+%s" % _fmt(dg_off),
                "Dg_offset_mm": float(dg_off),
                "R_mm": float(r),
            }
            if nominal > 0:
                if not (0 < nominal <= 500):
                    raise FitQueryError(
                        "NX_BAD_TOOL_PARAMS",
                        "nominal=%s mm is outside the 0~500 IT envelope"
                        " of the embedded GB/T 1800.1 table - give"
                        " nominal<=500 or omit it (pitch-only query)"
                        % _fmt(nominal))
                dg = nominal + dg_off
                resolved = _resolve_dg_band(dg, "H13", nominal, "D")
            notes.append(
                "Dg = D+%s mm（P≤0.8 段取 +0.3、P≥1 段取 +0.5，官方扫描"
                "跨行结构）；退刀槽底径供钻孔/车削备刀参考，以工艺卡为准"
                % _fmt(dg_off))
    if undercut_miss:
        notes.append(undercut_miss)

    # ------------------------------------------------------------- message --
    side_cn = _SIDES[side_v]
    if is_ext:
        parts = [
            "外螺纹 GB/T 3-1997：螺距 P=%s mm" % _fmt(pitch),
            "收尾 x max 一般=%s / 短的=%s mm；肩距 a max 一般=%s / "
            "长的=%s / 短的=%s mm"
            % (runout["x_general_mm"], runout["x_short_mm"],
               runout["a_general_mm"], runout["a_long_mm"],
               runout["a_short_mm"]),
        ]
        if undercut is not None:
            parts.append(
                "退刀槽：槽宽 g2 max=%s、g1 min=%s mm，槽底直径 dg=%s"
                "，槽底圆角 r≈%s mm"
                % (_fmt(undercut["g2_max_mm"]),
                   _fmt(undercut["g1_min_mm"]),
                   undercut["dg_expr"], _fmt(undercut["r_mm"])))
            if resolved is not None:
                parts.append(
                    "nominal=%s → dg=%s %s（%s/%s，上限 %s / 下限 %s mm）"
                    % (_fmt(nominal), _fmt(resolved["diameter_mm"]),
                       resolved["tol_code"], _fmt(resolved["es_um"]),
                       _fmt(resolved["ei_um"]),
                       _fmt(resolved["upper_mm"]),
                       _fmt(resolved["lower_mm"])))
        else:
            parts.append("退刀槽：本螺距无表2 行（%s）"
                         % undercut_miss.split("——")[0])
    else:
        parts = [
            "内螺纹 GB/T 3-1997：螺距 P=%s mm" % _fmt(pitch),
            "收尾 X max 一般=%s / 短的=%s mm；肩距 A max 一般=%s / "
            "长的=%s mm"
            % (runout["x_general_mm"], runout["x_short_mm"],
               runout["a_general_mm"], runout["a_long_mm"]),
        ]
        if undercut is not None:
            parts.append(
                "退刀槽：槽宽 G1 一般=%s、短的=%s mm，退刀槽直径 Dg=%s"
                "，槽底圆角 R≈%s mm"
                % (_fmt(undercut["G1_general_mm"]),
                   _fmt(undercut["G1_short_mm"]),
                   undercut["Dg_expr"], _fmt(undercut["R_mm"])))
            if resolved is not None:
                parts.append(
                    "nominal=%s → Dg=%s %s（%s/%s，上限 %s / 下限 %s mm）"
                    % (_fmt(nominal), _fmt(resolved["diameter_mm"]),
                       resolved["tol_code"], _fmt(resolved["es_um"]),
                       _fmt(resolved["ei_um"]),
                       _fmt(resolved["upper_mm"]),
                       _fmt(resolved["lower_mm"])))
        else:
            parts.append("退刀槽：本螺距无表4 行（%s）"
                         % undercut_miss.split("——")[0])
    msg = "；".join(parts)
    msg += "（GB/T 3-1997；退刀槽加工以图面标注与工艺卡为准）"

    return {
        "status": "success",
        "side": side_v,
        "side_cn": side_cn,
        "query_pitch": pitch,
        "nominal": nominal if nominal > 0 else 0.0,
        "runout": runout,
        "undercut": undercut,
        "resolved": resolved,
        "notes": notes,
        "coverage": _COVERAGE,
        "message": msg,
    }
