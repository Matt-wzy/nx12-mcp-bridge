"""The explicitly certified v0.2 MCP tool surface."""

from __future__ import annotations

import asyncio
import csv
import json
import math
import os
import re
import zipfile
from pathlib import Path, PureWindowsPath
from typing import Annotated, Any, Literal, Protocol

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as MCPToolError
from pydantic import BaseModel, Field

from nx_mcp import __version__
from nx_mcp.contracts import (
    AssemblyListResult,
    AttributeListResult,
    ComponentAddResult,
    ComponentAttrResult,
    ComponentEdgeListResult,
    ComponentFaceListResult,
    DrawingViewResult,
    ComponentMoveResult,
    AnnotationListResult,
    CurveResult,
    ImportAttrsResult,
    InspectionTableResult,
    LayoutCheckResult,
    MoveAnnotationResult,
    MoveViewResult,
    ViewBordersResult,
    DatumAxisResult,
    DatumPlaneResult,
    ExplosionListResult,
    ExplosionResult,
    ExportResult,
    ExtrudeResult,
    FaceProvenanceResult,
    FeatureDeleteResult,
    FeatureSuppressResult,
    HoleListResult,
    ConstraintListResult,
    ConstraintResult,
    InterferenceResult,
    ListLayersResult,
    MapPointResult,
    MarkHolesOpResult,
    MassPropertiesResult,
    MeasureAngleResult,
    NXToolError,
    ObjectListResult,
    ObjectResult,
    OperationResult,
    DimensionResult,
    HoleTableResult,
    HoleTableHole,
    DrawThreadResult,
    FeatureExpItem,
    FeatureExpListResult,
    FeatureExpSetResult,
    PartResult,
    Point2D,
    ProcessSummaryResult,
    SymbThreadResult,
    SaveAsResult,
    SelectionResult,
    SetColorResult,
    SetLayerResult,
    SetLayerStatusResult,
    StatusResult,
    BodyBoxListResult,
    BodyBoxRow,
    BodyCylinderInfo,
    ThreadCalloutListResult,
    ThreadCalloutRow,
    ThreadFormInfo,
    ThreadSpecQueryResult,
    ThreadSpecQueryRow,
    ThreadListResult,
    ThreadRow,
    TapHoleMapResult,
    TapHoleRow,
    AssemblyStockListResult,
    AssemblyStockRow,
    StockListResult,
    StockListRow,
    StockResult,
    TableResult,
    OpBodyColorRow,
    OpFaceInfo,
    OpFaceListResult,
    OpImageRow,
    OpImagesResult,
    ViewCurveListResult,
    FitLimitRow,
    FitPairSummary,
    FitQueryResult,
    CenterHoleColumn,
    CenterHoleQueryResult,
    ReliefGrooveColumn,
    ReliefGrooveQueryResult,
    WoodruffRow,
    WoodruffQueryResult,
    SplineRow,
    SplineQueryResult,
    ThreadRunoutRow,
    ThreadUndercutRow,
    ThreadUndercutResolved,
    ThreadUndercutQueryResult,
    GeneralToleranceResult,
    GeoToleranceResult,
    CounterboreResult,
    CountersinkResult,
    WoodScrewCountersinkResult,
    SpotfaceResult,
    ClearanceHoleResult,
    RivetHoleResult,
    CenterDrillResult,
    MaterialResult,
    AlloyMaterialResult,
    HardnessConvertResult,
    RoughnessResult,
    TapDrillResult,
    KeywayQueryResult,
    KeywayZone,
    WcsFrameResult,
)
from nx_mcp.fit_tables import FitQueryError, query_fit
from nx_mcp.keyway_tables import query_keyway
from nx_mcp.center_hole_tables import query_center_hole
from nx_mcp.relief_groove_tables import query_relief_groove
from nx_mcp.woodruff_tables import query_woodruff
from nx_mcp.thread_undercut_tables import query_thread_undercut
from nx_mcp.spline_tables import query_spline
from nx_mcp.general_tolerance_tables import query_general_tolerance
from nx_mcp.geo_tolerance_tables import query_geo_tolerance
from nx_mcp.counterbore_tables import query_counterbore
from nx_mcp.countersink_tables import query_countersink
from nx_mcp.wood_screw_countersink_tables import query_wood_screw_countersink
from nx_mcp.spotface_tables import query_spotface
from nx_mcp.clearance_hole_tables import query_clearance_hole
from nx_mcp.tap_drill_tables import query_tap_drill
from nx_mcp.rivet_hole_tables import query_rivet_hole
from nx_mcp.center_drill_tables import query_center_drill
from nx_mcp.material_tables import query_material
from nx_mcp.alloy_tables import query_alloy_material
from nx_mcp.hardness_tables import query_hardness_convert
from nx_mcp.roughness_tables import query_roughness
from nx_mcp.workspace import Workspace, WorkspaceViolation


class Point3D(BaseModel):
    """A 3D point in model space (mm)."""

    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)
    z: float = Field(allow_inf_nan=False)


class Vector3D(BaseModel):
    """A 3D direction vector (normalized by the loader when required)."""

    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)
    z: float = Field(allow_inf_nan=False)


class BridgeCaller(Protocol):
    async def call(self, method: str, params: dict[str, Any]) -> dict[str, Any]: ...


# 颜色名中英对照（证据实测 2026-11-09 zh NX12 色表：仅核心色被本地化——
# 白色1/黄色6/青色31/绿色36/橙色78/褐色125/紫色164/红色186/蓝色211/黑色216，
# 其余颜色保留英文名如 'Pale Lemon'。键值双向，Python 侧拼 "名|别名" 传给
# Loader，中英任一命中即可——zh 构建中文命中，en 构建英文命中。
# 中文字面量只能放这边（Loader 按 ANSI 代码页编译）。
_COLOR_NAME_ALIASES = {
    "red": "红色", "红色": "red",
    "green": "绿色", "绿色": "green",
    "blue": "蓝色", "蓝色": "blue",
    "yellow": "黄色", "黄色": "yellow",
    "cyan": "青色", "青色": "cyan",
    "white": "白色", "白色": "white",
    "black": "黑色", "黑色": "black",
    "orange": "橙色", "橙色": "orange",
    "brown": "褐色", "褐色": "brown",
    "purple": "紫色", "紫色": "purple",
}

def _color_spec(color: str) -> str:
    """Build the loader color spec: names get their bilingual alias appended
    as a '|'-candidate (zh NX builds localize only the core palette); numeric
    indices pass through untouched."""
    spec = str(color).strip()
    alias = _COLOR_NAME_ALIASES.get(spec.lower())
    if alias and alias.lower() not in spec.lower().split("|"):
        return spec + "|" + alias
    return spec


# 图层状态中英别名 -> UF_LAYER 状态整数（Loader 源码按 ANSI 代码页编译，
# 中文字面量只能放这边）。NX 界面用词：1=工作的 2=可选 3=仅可见 4=不可见。
_LAYER_STATUS_ALIASES = {
    "work": 1, "工作": 1, "工作层": 1,
    "selectable": 2, "active": 2, "可选": 2, "可选层": 2,
    "reference": 3, "visible_only": 3, "仅可见": 3, "仅可见层": 3,
    "hidden": 4, "blank": 4, "不可见": 4, "不可见层": 4,
}


def _layer_status_int(status: str) -> int:
    """Layer status name (EN/zh alias) or raw integer 1..4 -> UF status int."""
    s = str(status).strip().lower()
    if s in _LAYER_STATUS_ALIASES:
        return _LAYER_STATUS_ALIASES[s]
    try:
        n = int(s)
    except ValueError:
        n = -1
    if 1 <= n <= 4:
        return n
    raise NXToolError(
        "NX_BAD_LAYER_STATUS",
        "unknown layer status: %r (accepted: work/工作, selectable/可选, "
        "reference/仅可见, hidden/不可见, or 1..4)" % status,
    )


# GB/T 1182 中文名 -> Loader 英文枚举名（Loader 源码按 ANSI 代码页编译，
# 中文字面量只能放这边）。键不含空格，值小写英文枚举名。
_FCF_CHARACTERISTIC_ALIASES = {
    "直线度": "straightness",
    "平面度": "flatness",
    "圆度": "circularity",
    "圆柱度": "cylindricity",
    "线轮廓度": "profileofaline",
    "面轮廓度": "profileofasurface",
    "倾斜度": "angularity",
    "垂直度": "perpendicularity",
    "平行度": "parallelism",
    "位置度": "position",
    "同轴度": "concentricity",
    "对称度": "symmetry",
    "圆跳动": "circularrunout",
    "全跳动": "totalrunout",
}


# GB/T 324 中文名 -> Loader WeldSymbolType 英文枚举名（Loader 源码按 ANSI 代码
# 页编译，中文字面量只能放这边）。X 形坡口 = 双 V，用 side="both" + vbutt 表达。
_WELD_TYPE_ALIASES = {
    "角焊缝": "fillet",
    "角焊": "fillet",
    "i形": "squarebutt",
    "i形坡口": "squarebutt",
    "v形": "vbutt",
    "v形坡口": "vbutt",
    "单边v形": "bevelbutt",
    "单边v形坡口": "bevelbutt",
    "k形": "kgroove",
    "k形坡口": "kgroove",
    "u形": "ubutt",
    "u形坡口": "ubutt",
    "单边u形": "jbutt",
    "单边u形坡口": "jbutt",
    "塞焊": "plugslot",
    "槽焊": "plugslot",
    "点焊": "spot",
    "缝焊": "seam",
    "卷边": "flarev",
    "喇叭形": "flarebevel",
    "封底焊": "backing",
}

# 焊缝表面形状（ContourSymbolType）与加工方法（FinishSymbolType）中文名
_WELD_CONTOUR_ALIASES = {"凸面": "convex", "凹面": "concave", "平面": "flat", "平齐": "flush"}
_WELD_FINISH_ALIASES = {
    "去毛刺": "chipping",
    "打磨": "grinding",
    "锤击": "hammering",
    "机加工": "machining",
    "滚压": "rolling",
    "敲击": "peening",
}


def _pick_attr(attrs: dict[str, Any], keys: tuple[str, ...]) -> str:
    """Return the first attribute value matching any key (case-insensitive)."""
    lowered = {str(k).strip().lower(): str(v) for k, v in (attrs or {}).items()}
    for key in keys:
        val = lowered.get(key.lower())
        if val:
            return val
    return ""


_BOM_HEADER = ["level", "name", "display_name", "part_path", "children",
               "qty", "material", "drawing_no"]
_BOM_WIDTHS = [6, 24, 24, 40, 9, 6, 14, 16]


def _bom_row_values(row: dict[str, Any]) -> list[object]:
    """Flatten one nx_list_assembly row into the BOM column values.

    material / drawing_no come from the prototype part's user attributes
    (MATERIAL/材料, DB_PART_NO/图号/PART_NO/DWG_NO/名称); shared by the
    CSV and xlsx writers so both stay column-identical.
    """
    attrs = row.get("attributes") or {}
    # NX renames a user "MATERIAL" attribute to "NX_Material" on save,
    # so both spellings (and the Chinese 材料/材质) are looked up.
    material = _pick_attr(
        attrs, ("MATERIAL", "NX_MATERIAL", "材料", "MATERIAL_SPEC", "材质")
    )
    drawing_no = _pick_attr(
        attrs, ("DB_PART_NO", "图号", "PART_NO", "DWG_NO", "DRAWING_NO", "件号")
    )
    return [
        int(row.get("level", 1)),
        str(row.get("name", "")),
        str(row.get("display_name", "")),
        str(row.get("part_path", "")),
        int(row.get("children", 0)),
        int(row.get("qty", 1)),
        material,
        drawing_no,
    ]


def _write_bom_csv(path: str, rows: list[dict[str, Any]]) -> str:
    """Write flattened assembly rows as a CSV bill of materials.

    utf-8-sig so Excel opens Chinese part names correctly; one row per
    component instance. qty totals the instances of the same prototype part.
    """
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(_BOM_HEADER)
        for row in rows:
            writer.writerow(_bom_row_values(row))
    return "exported %d BOM row(s) to %s" % (len(rows), out_abs)


def _write_bom_xlsx(path: str, rows: list[dict[str, Any]]) -> str:
    """Write the BOM as a real .xlsx via the shared OOXML writer (shift 32).

    One flat frozen-header sheet 明细表 - the purchasing / planning
    spreadsheet, same columns as the CSV.
    """
    out_abs = _write_table_xlsx(
        path, "明细表", _BOM_HEADER,
        [_bom_row_values(row) for row in rows],
        widths=_BOM_WIDTHS,
    )
    return "exported %d BOM row(s) to %s (xlsx)" % (len(rows), out_abs)


_HOLE_HEADER = ["hole_no", "dia_mm", "x_mm", "y_mm", "z_mm", "depth_mm",
                "op", "face_index"]
_HOLE_WIDTHS = [8, 9, 10, 10, 10, 10, 8, 11]


def _hole_row_values(i: int, h: dict[str, Any]) -> list[object]:
    """Flatten one nx_list_holes row into the hole-table column values.

    z is the wall mid-height (a blind hole reads z = start + depth/2);
    op is the operation tag stamped on the wall face with
    nx_set_attribute OP <n> face=... (2026-11-17 shift 33); shared by the
    CSV and xlsx writers so both stay column-identical.
    """
    return [
        i,
        round(float(h.get("diameter", 0.0)), 3),
        round(float(h.get("x", 0.0)), 3),
        round(float(h.get("y", 0.0)), 3),
        round(float(h.get("z", 0.0)), 3),
        round(float(h.get("depth", 0.0)), 3),
        str(h.get("op", "") or ""),
        int(h.get("face_index", 0)),
    ]


def _hole_summary(rows: list[dict[str, Any]]) -> str:
    """Per-diameter totals + partial-wall warning for hole-table messages."""
    by_dia: dict[float, int] = {}
    partial = 0
    for h in rows:
        dia = round(float(h.get("diameter", 0.0)), 1)
        by_dia[dia] = by_dia.get(dia, 0) + 1
        if not h.get("full_wall", False):
            partial += 1
    summary = " ".join(
        "d%sx%d" % (("%g" % dia), n) for dia, n in sorted(by_dia.items())
    )
    message = "by dia: %s" % summary
    if partial:
        message += "; %d partial wall row(s) - verify positions manually" % partial
    return message


def _hole_group_message(rows: list[dict[str, Any]], group_by: str) -> str:
    """The group_by=op tail for the hole-table messages (dimension-sheet
    wording mirrored for the drill sheet)."""
    if group_by != "op":
        return ""
    n_op = sum(1 for r in rows if r.get("op"))
    groups = _group_dimension_rows(rows, "op")
    msg = "; grouped by op: %d tagged in %d group(s)" % (
        n_op, len(groups) - (1 if n_op < len(rows) else 0))
    if n_op == 0:
        msg += (" (no hole carries an op attribute yet - tag with "
                "nx_set_attribute OP <n> face=BODY_n:f<i>; all rows under "
                "unassigned)")
    return msg


def _write_hole_csv(path: str, rows: list[dict[str, Any]],
                    group_by: str = "") -> str:
    """Write hole rows (nx_list_holes kind=hole) as a CSV hole table.

    utf-8-sig so Excel opens it correctly; one row per hole instance with
    the model-space axis position and the area-derived depth. The message
    carries the per-diameter totals a process sheet needs (e.g. d8x4 d10x1)
    and a warning count for partial walls (cross-drilled / milled).
    ``group_by="op"`` (2026-11-17 shift 33) reorders the rows by the
    operation tag - the CSV stays one flat filterable table, the op column
    carries the group and hole_no renumbers inside it.
    """
    if group_by == "op":
        rows = [r for _, grp in _group_dimension_rows(rows, "op") for r in grp]
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(_HOLE_HEADER)
        for i, h in enumerate(rows, start=1):
            writer.writerow(_hole_row_values(i, h))
    message = "exported %d hole(s) to %s; %s" % (
        len(rows), out_abs, _hole_summary(rows))
    message += _hole_group_message(rows, group_by)
    return message


def _write_hole_xlsx(path: str, rows: list[dict[str, Any]],
                     group_by: str = "") -> str:
    """Write the hole table as a real .xlsx via the shared writer (shift 32).

    One flat frozen-header sheet 孔表 - same columns as the CSV; the drill
    operator reads coordinates straight off the spreadsheet. With
    ``group_by="op"`` (shift 33) one bold section row per operation group
    instead - the per-op drilling card, unassigned holes last.
    """
    if group_by == "op":
        out_rows: list[list[object]] = []
        bold_rows: set[int] = set()
        for key, grp in _group_dimension_rows(rows, "op"):
            label = "op=%s - %d hole(s)" % (key if key else "unassigned",
                                            len(grp))
            bold_rows.add(len(out_rows))
            out_rows.append([label])
            out_rows.extend(
                _hole_row_values(i, h) for i, h in enumerate(grp, start=1))
        out_abs = _write_table_xlsx(
            path, "孔表", _HOLE_HEADER, out_rows,
            widths=_HOLE_WIDTHS, freeze_header=False, bold_rows=bold_rows,
        )
    else:
        out_abs = _write_table_xlsx(
            path, "孔表", _HOLE_HEADER,
            [_hole_row_values(i, h) for i, h in enumerate(rows, start=1)],
            widths=_HOLE_WIDTHS,
        )
    message = "exported %d hole(s) to %s (xlsx); %s" % (
        len(rows), out_abs, _hole_summary(rows))
    message += _hole_group_message(rows, group_by)
    return message


def _parse_dimension_item(item: str) -> dict[str, Any] | None:
    """Parse one nx_list_dimensions row (2026-11-15 shift 29).

    Loader wire format: "<jid>|<name>|size=<v>|tol=<up>/<lo>|<ToleranceType>"
    with an optional trailing "|fit=<code>" for limits-and-fits dimensions
    and "|op=<n>" (shift 31) for dimensions carrying the operation tag
    stamped with nx_set_attribute OP <n> dim=<addr>.
    The jid may contain spaces (NX12 "ENTITY 26 1 1") but never pipes; the
    tail tokens are keyed, so a name containing '|' only shifts the jid/name
    split, not the keyed fields. Returns None when the row is unparseable.
    """
    parts = str(item).split("|")
    if len(parts) < 3:
        return None
    out: dict[str, Any] = {
        "journal_id": parts[0].strip(),
        "name": parts[1].strip(),
        "fit_code": "",
        "op": "",
    }
    tol_type = ""
    for tok in parts[2:]:
        if tok.startswith("size="):
            try:
                out["value_mm"] = float(tok[5:])
            except ValueError:
                out["value_mm"] = 0.0
        elif tok.startswith("tol="):
            uv, _, lv = tok[4:].partition("/")
            try:
                out["upper_tol_mm"] = float(uv)
            except ValueError:
                out["upper_tol_mm"] = 0.0
            try:
                out["lower_tol_mm"] = float(lv)
            except ValueError:
                out["lower_tol_mm"] = 0.0
        elif tok.startswith("fit="):
            out["fit_code"] = tok[4:].strip()
        elif tok.startswith("op="):
            out["op"] = tok[3:].strip()
        else:
            tol_type = tok.strip()
    out["tolerance_type"] = tol_type
    return out


def _filter_dimension_rows(
    rows: list[dict[str, Any]],
    fit_only: bool = False,
    fit_code: str = "",
    max_tol_band_mm: float | None = None,
    name_contains: str = "",
) -> list[dict[str, Any]]:
    """Keep only the key dimensions of an inspection sheet (2026-11-15 shift 30).

    The quality clerk rarely gauges every row: the fit dimensions (配合尺寸)
    and the tight-tolerance rows are the ones that get inspected, the rest of
    the drawing usually rides on the general tolerance. fit_code matching
    keeps the GB/T 1800 case (H7 hole-basis vs h7 shaft-basis are different
    codes, so the match is case-sensitive); name_contains is a case-insensitive
    substring match on the dimension name; max_tol_band_mm keeps rows whose
    tolerance band (upper - lower, mm) is within the value - a practical
    tightness proxy that avoids reimplementing the GB/T 1800 IT tables.
    """
    code = str(fit_code).strip()
    name = str(name_contains).strip().lower()
    kept: list[dict[str, Any]] = []
    for r in rows:
        if fit_only and not r.get("fit_code"):
            continue
        if code and code not in str(r.get("fit_code", "")):
            continue
        if name and name not in str(r.get("name", "")).lower():
            continue
        if max_tol_band_mm is not None:
            band = (float(r.get("upper_tol_mm", 0.0))
                    - float(r.get("lower_tol_mm", 0.0)))
            if band > max_tol_band_mm:
                continue
        kept.append(r)
    return kept


def _op_sort_key(k: str) -> tuple[int, float, str]:
    """Op-tag sort order shared by the sheet groupers and nx_export_op_images
    (2026-11-18 shift 35, extracted from _group_dimension_rows): numeric ops
    ascending (5 < 10 < 100), non-numeric tags after the numeric ones, empty
    (untagged) last."""

    if not k:
        return (1, 0.0, "")  # untagged last
    try:
        return (0, float(k), k)  # numeric ops ascending
    except ValueError:
        return (0, float("inf"), k)  # non-numeric tags after numeric


def _body_id_sort_key(bid: str) -> tuple[int, int, str]:
    """Registered body ids are BODY_<n>: order them numerically so BODY_2
    paints before BODY_10 (lexicographic would put BODY_10 first). The
    fallback bucket sorts non-conforming ids first, lexically, keeping the
    paint order deterministic whatever the registry returns."""
    m = re.fullmatch(r"BODY_(\d+)", str(bid))
    if m:
        return (1, int(m.group(1)), "")
    return (0, -1, str(bid))


def _group_dimension_rows(
    rows: list[dict[str, Any]], group_by: str
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Group inspection rows for the 工序-organised sheet (2026-11-15 shift 31).

    group_by="op" sorts the rows by the dimension's op tag (stamped with
    nx_set_attribute OP <n> dim=<addr>): tagged rows come first in numeric op
    order (OP5 < OP10 < OP100, non-numeric tags after the numeric ones),
    untagged rows last keeping the drawing order - the clerk works through
    one operation at a time and the unassigned leftovers are the review
    queue. Returns [(group_key, rows_in_group)]; group_by="" is a single
    ungrouped pass-through so the callers share one code path.
    """
    if group_by != "op":
        return [("", rows)]
    groups: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for r in rows:
        key = str(r.get("op", "") or "")
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)

    return [(k, groups[k]) for k in sorted(order, key=_op_sort_key)]


_DIM_CSV_HEADER = ["no", "name", "value_mm", "upper_tol_mm", "lower_tol_mm",
                   "tolerance_type", "fit_code", "op", "journal_id"]


def _fmt_tol_cell(v: float) -> str:
    """Signed tolerance cell for the drawing-side inspection table.

    Zero prints "0" (not "+0" / "-0"); everything else carries the explicit
    sign the clerk reads on the shop floor, compact %g (0.021 -> +0.021).
    """
    if abs(v) < 5e-13:
        return "0"
    return "%+g" % v


def _write_dimension_csv(path: str, rows: list[dict[str, Any]],
                         total: int | None = None,
                         group_by: str = "") -> str:
    """Write parsed nx_list_dimensions rows as an inspection-sheet CSV.

    utf-8-sig so Excel opens it correctly; one row per dimension with the
    nominal, the signed upper/lower deviations and the limits-and-fits code
    when present - the 检验 (inspection) column set a quality clerk ticks
    off against the measured part. ``total`` (shift 30) is the pre-filter
    row count, so a key-dimension export reads "exported 3 of 12".
    ``group_by="op"`` (shift 31) reorders the rows by the operation tag -
    the CSV stays one flat table (filterable in Excel), the op column
    carries the group and no column renumbers the journal_id trace.
    """
    if group_by == "op":
        rows = [r for _, grp in _group_dimension_rows(rows, "op") for r in grp]
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(_DIM_CSV_HEADER)
        for i, r in enumerate(rows, start=1):
            writer.writerow(
                [
                    i,
                    r.get("name", ""),
                    r.get("value_mm", 0.0),
                    r.get("upper_tol_mm", 0.0),
                    r.get("lower_tol_mm", 0.0),
                    r.get("tolerance_type", ""),
                    r.get("fit_code", ""),
                    r.get("op", ""),
                    r.get("journal_id", ""),
                ]
            )
    n_fit = sum(1 for r in rows if r.get("fit_code"))
    head = ("exported %d of %d dimension(s)" % (len(rows), total)
            if total is not None else "exported %d dimension(s)" % len(rows))
    message = head + " to %s" % out_abs
    if n_fit:
        message += "; %d with fit code" % n_fit
    if group_by == "op":
        n_op = sum(1 for r in rows if r.get("op"))
        groups = _group_dimension_rows(rows, "op")
        message += "; grouped by op: %d tagged in %d group(s)" % (
            n_op, len(groups) - (1 if n_op < len(rows) else 0))
        if n_op == 0:
            message += (" (no dimension carries an op attribute yet - tag "
                        "with nx_set_attribute OP <n> dim=<addr>; all rows "
                        "under unassigned)")
    return message


def _xlsx_col_ref(idx: int) -> str:
    """1-based column index -> spreadsheet cell column letters (1->A, 27->AA)."""
    out = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out = chr(ord("A") + rem) + out
    return out


# Image extent for xlsx-embedded sketches (shift 39): 6cm x 4cm in EMU
# (1 cm = 360000 EMU), with the anchor row raised to 114 pt so the card
# prints with the 简图 fully inside its operation row.
_XLSX_IMG_CX = 2160000
_XLSX_IMG_CY = 1440000
_XLSX_IMG_ROW_PT = 114
_XLSX_IMG_TYPES = {"png": "image/png", "jpg": "image/jpeg",
                   "jpeg": "image/jpeg", "gif": "image/gif",
                   "bmp": "image/bmp"}


def _write_table_xlsx(
    path: str,
    sheet_name: str,
    header: list[str],
    rows: list[list[object]],
    widths: list[int],
    freeze_header: bool = True,
    bold_rows: set[int] | None = None,
    images: dict[int, tuple[str, bytes]] | None = None,
    image_col: int = -1,
) -> str:
    """Emit a one-worksheet .xlsx with the stdlib zipfile (2026-11-15 shift 32).

    The venv carries zero spreadsheet dependencies (mcp + pydantic only),
    so the workbook is emitted by hand: [Content_Types].xml + workbook +
    one worksheet + a minimal style sheet, inline strings (no sharedStrings
    table), UTF-8 everywhere - Excel opens it like any other workbook.
    Shared by every xlsx export: the dimension inspection sheet (section
    rows via bold_rows), the BOM and the hole table. ``rows`` holds plain
    value lists - numbers become numeric cells, everything else an inline
    string; a row whose index is in ``bold_rows`` is written with the bold
    style (and may carry fewer cells, e.g. just the section label in col A).

    ``images`` (shift 39, process-card 简图 embedding) maps a 0-based index
    into ``rows`` to (media filename with extension, image bytes); each
    image is stored under xl/media/ and anchored one-cell over
    ``image_col`` (0-based) on its row, which is raised to
    _XLSX_IMG_ROW_PT so the sketch prints inside the operation row. No
    images -> no drawing parts, byte-identical output to the shift-32
    writer. Returns the absolute path the workbook landed at.
    """
    from xml.sax.saxutils import escape

    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)

    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    bold_rows = bold_rows or set()
    image_rows = set(images or {})

    sheet_rows: list[str] = [
        '<row r="1">'
        + "".join(
            '<c r="%s1" t="inlineStr" s="1"><is><t>%s</t></is></c>'
            % (_xlsx_col_ref(c + 1), escape(h)) for c, h in enumerate(header))
        + "</row>"
    ]
    for i, vals in enumerate(rows):
        ref_row = i + 2
        bold = i in bold_rows
        ht = (' ht="%d" customHeight="1"' % _XLSX_IMG_ROW_PT
              if i in image_rows else "")
        xml_cells = []
        for c, v in enumerate(vals):
            ref = "%s%d" % (_xlsx_col_ref(c + 1), ref_row)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                xml_cells.append('<c r="%s" s="%d"><v>%s</v></c>'
                                 % (ref, 1 if bold else 0, v))
            else:
                xml_cells.append(
                    '<c r="%s" t="inlineStr" s="%d"><is><t>%s</t></is></c>'
                    % (ref, 1 if bold else 0, escape(str(v))))
        sheet_rows.append('<row r="%d"%s>%s</row>'
                          % (ref_row, ht, "".join(xml_cells)))

    # The title-row layouts (process card) carry the column headers inside
    # ``rows``, so the true sheet width is the widest row, not len(header).
    max_cols = max([len(header)] + [len(r) for r in rows]
                   + ([image_col + 1] if images else []))
    last_ref = "%s%d" % (_xlsx_col_ref(max_cols), len(rows) + 1)
    cols_xml = "".join(
        '<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, w)
        for i, w in enumerate(widths, start=1))
    # Freeze the header row for the flat layouts only - sectioned sheets read
    # better scrolling free (every section carries its own bold title row).
    if freeze_header:
        sheet_view = ('<sheetViews><sheetView workbookViewId="0"><pane '
                      'ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
                      'state="frozen"/></sheetView></sheetViews>')
    else:
        sheet_view = ('<sheetViews><sheetView workbookViewId="0"/>'
                      '</sheetViews>')
    drawing_tag = '<drawing r:id="rId1"/>' if images else ""
    ws_r_ns = (' xmlns:r="%s"' % r_ns) if images else ""
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="%s"%s><dimension ref="A1:%s"/>%s<cols>%s</cols>'
        '<sheetData>%s</sheetData>%s</worksheet>'
        % (ns, ws_r_ns, last_ref, sheet_view, cols_xml, "".join(sheet_rows),
           drawing_tag))

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types">'
        '<Default Extension="rels" ContentType="application/'
        'vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType='
        '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
        'worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + ('<Override PartName="/xl/drawings/drawing1.xml" ContentType='
           '"application/vnd.openxmlformats-officedocument.drawing+xml"/>'
           if images else "")
        + "".join('<Default Extension="%s" ContentType="%s"/>'
                  % (ext, _XLSX_IMG_TYPES[ext])
                  for ext in sorted({(f.rsplit(".", 1)[-1].lower())
                                     for f, _ in (images or {}).values()})
                  if ext in _XLSX_IMG_TYPES)
        + '</Types>')
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships"><Relationship Id="rId1" Type="http://'
        'schemas.openxmlformats.org/officeDocument/2006/relationships/'
        'officeDocument" Target="xl/workbook.xml"/></Relationships>')
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="%s" xmlns:r="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships"><sheets><sheet name="%s" '
        'sheetId="1" r:id="rId1"/></sheets></workbook>'
        % (ns, escape(sheet_name)))
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships"><Relationship Id="rId1" Type="http://schemas.'
        'openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type='
        '"http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/styles" Target="styles.xml"/></Relationships>')
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="%s"><fonts count="2"><font><sz val="11"/>'
        '<name val="Calibri"/></font><font><b/><sz val="11"/>'
        '<name val="Calibri"/></font></fonts><fills count="2">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" '
        'borderId="0"/></cellStyleXfs><cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" '
        'applyFont="1"/></cellXfs></styleSheet>' % ns)

    # Drawing parts exist only when images are embedded (shift 39): the
    # worksheet gains a sheet-level rels pointing at drawing1, the drawing
    # carries one oneCellAnchor per image over its operation row, and the
    # picture fills reference the media parts through the drawing rels.
    drawing_parts: list[tuple[str, str]] = []
    if images:
        anchors: list[str] = []
        pic_rels: list[str] = []
        for n, (row_i, (fname, _data)) in enumerate(
                sorted(images.items()), start=1):
            ext = fname.rsplit(".", 1)[-1].lower()
            pic_rels.append(
                '<Relationship Id="rId%d" Type="http://schemas.'
                'openxmlformats.org/officeDocument/2006/relationships/'
                'image" Target="../media/%s"/>' % (n, fname))
            anchors.append(
                '<xdr:oneCellAnchor><xdr:from>'
                '<xdr:col>%d</xdr:col><xdr:colOff>50800</xdr:colOff>'
                '<xdr:row>%d</xdr:row><xdr:rowOff>19050</xdr:rowOff>'
                '</xdr:from><xdr:ext cx="%d" cy="%d"/>'
                '<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="%d" name="%s"/>'
                '<xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr>'
                '</xdr:nvPicPr><xdr:blipFill>'
                '<a:blip xmlns:r="%s" r:embed="rId%d"/>'
                '<a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
                '<xdr:spPr><a:xfrm><a:off x="0" y="0"/>'
                '<a:ext cx="%d" cy="%d"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr>'
                '</xdr:pic><xdr:clientData/></xdr:oneCellAnchor>'
                % (image_col, row_i + 1, _XLSX_IMG_CX, _XLSX_IMG_CY, n,
                   escape(fname), r_ns, n, _XLSX_IMG_CX, _XLSX_IMG_CY))
        drawing_parts.append((
            "xl/drawings/drawing1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/'
            'drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.'
            'openxmlformats.org/drawingml/2006/main">%s</xdr:wsDr>'
            % "".join(anchors)))
        drawing_parts.append((
            "xl/drawings/_rels/drawing1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">%s</Relationships>'
            % "".join(pic_rels)))
        drawing_parts.append((
            "xl/worksheets/_rels/sheet1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/drawing" Target="../drawings/drawing1.xml"/>'
            '</Relationships>'))
        for n, (row_i, (fname, data)) in enumerate(
                sorted(images.items()), start=1):
            drawing_parts.append(("xl/media/%s" % fname, data))

    with zipfile.ZipFile(out_abs, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        zf.writestr("xl/styles.xml", styles)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        for part, data in drawing_parts:
            zf.writestr(part, data)
    return out_abs


def _normalize_xlsx_path(path: str) -> str:
    """Normalize an export path for xlsx bytes (2026-11-15 shift 32).

    A byte-stream xlsx named .csv would look corrupt to the clerk's Excel:
    a .csv suffix is swapped to .xlsx, a missing suffix gets .xlsx appended,
    so the message's path is where the file actually went.
    """
    low = path.lower()
    if low.endswith(".csv"):
        return path[:-4] + ".xlsx"
    if not low.endswith(".xlsx"):
        return path + ".xlsx"
    return path


def _write_dimension_xlsx(path: str, rows: list[dict[str, Any]],
                          total: int | None = None,
                          group_by: str = "") -> str:
    """Write the inspection sheet as a real .xlsx (shared OOXML writer).

    Flat layout (header row frozen) without group_by; with group_by=op one
    bold section row per operation group, the per-operation inspection-card
    layout the clerk prints. The workbook assembly lives in
    _write_table_xlsx; this wrapper only lays out the rows.
    """
    groups = _group_dimension_rows(rows, group_by) if group_by == "op" \
        else [("", rows)]

    out_rows: list[list[object]] = []
    bold_rows: set[int] = set()
    for key, grp in groups:
        if group_by == "op":
            label = "op=%s - %d item(s)" % (key if key else "unassigned",
                                            len(grp))
            bold_rows.add(len(out_rows))
            out_rows.append([label])
        for i, r in enumerate(grp, start=1):
            out_rows.append([
                i,
                r.get("name", ""),
                r.get("value_mm", 0.0),
                r.get("upper_tol_mm", 0.0),
                r.get("lower_tol_mm", 0.0),
                r.get("tolerance_type", ""),
                r.get("fit_code", ""),
                r.get("op", ""),
                r.get("journal_id", ""),
            ])

    out_abs = _write_table_xlsx(
        path,
        "检验清单",
        ["no", "name", "value_mm", "upper_tol_mm", "lower_tol_mm",
         "tolerance_type", "fit_code", "op", "journal_id"],
        out_rows,
        widths=[6, 18, 10, 12, 12, 16, 10, 8, 22],
        freeze_header=group_by != "op",
        bold_rows=bold_rows,
    )

    n_fit = sum(1 for r in rows if r.get("fit_code"))
    head = ("exported %d of %d dimension(s)" % (len(rows), total)
            if total is not None else "exported %d dimension(s)" % len(rows))
    message = head + " to %s (xlsx)" % out_abs
    if n_fit:
        message += "; %d with fit code" % n_fit
    if group_by == "op":
        n_op = sum(1 for r in rows if r.get("op"))
        n_groups = len(groups) - (1 if n_op < len(rows) else 0)
        message += "; %d section(s)" % max(n_groups, 1)
        if n_op == 0:
            message += (" (no dimension carries an op attribute yet - tag "
                        "with nx_set_attribute OP <n> dim=<addr>; all rows "
                        "under unassigned)")
    return message


# ---- 工序卡（process card）模板 --------------------------------------------
# Data model: the part's user attributes ARE the process card. Per-operation
# entries follow OP<序号>_<字段> (e.g. OP10_NAME / OP10_设备), set via
# nx_set_attribute; part-level 名称/图号/材料 come from the same attribute pool
# as the title block. One regex extracts the ops, so the field vocabulary can
# grow without a schema change.
_OP_FIELDS_ORDER = ("name", "content", "machine", "fixture", "tool", "cutting", "time")

_OP_FIELD_KEYS: dict[str, tuple[str, ...]] = {
    "name": ("name", "工序名", "工序名称", "名称"),
    "content": ("content", "工序内容", "内容"),
    "machine": ("machine", "设备", "机床"),
    "fixture": ("fixture", "clamp", "装夹", "装夹方式"),
    "tool": ("tool", "刀具"),
    "cutting": ("cutting", "切削参数", "切削用量", "切削"),
    "time": ("time", "工时", "单件工时"),
}

_OP_FIELD_LABELS = {
    "name": "工序名称",
    "content": "工序内容",
    "machine": "设备",
    "fixture": "装夹",
    "tool": "刀具",
    "cutting": "切削参数",
    "time": "单件工时",
}

_HEADER_KEYS: dict[str, tuple[str, ...]] = {
    "name": ("名称", "name", "part_name", "零件名称"),
    "drawing_no": ("图号", "db_part_no", "part_no", "dwg_no", "drawing_no", "件号"),
    "material": ("material", "nx_material", "材料", "材质"),
    "scale": ("比例", "scale"),
}

_HEADER_LABELS = {
    "name": "零件名称",
    "drawing_no": "图号",
    "material": "材料",
    "scale": "比例",
}


def _parse_process_ops(
    attributes: dict[str, str],
) -> tuple[list[tuple[int, dict[str, str]]], list[str]]:
    """Group OP<nn>_<field> attributes into sorted ops; return (ops, unknown).

    ops = [(op_number, {canonical_field: value, ...})] sorted numerically
    (OP5 < OP10 < OP100, plain string sort would give OP10 < OP100 < OP5).
    Bare OP<nn> keys hold an op title (no field). Unknown field tokens are
    reported so typos like OP10_MACHNE surface instead of silently vanishing.
    """
    import re

    ops: dict[int, dict[str, str]] = {}
    unknown: set[str] = set()
    lookup = {k: canon for canon, keys in _OP_FIELD_KEYS.items() for k in keys}
    for key, value in (attributes or {}).items():
        m = re.match(r"^OP\s*(\d+)(?:[._\-\s]+(.+))?$", str(key).strip(), re.IGNORECASE)
        if not m:
            continue
        entry = ops.setdefault(int(m.group(1)), {})
        field = (m.group(2) or "").strip()
        if not field:
            entry.setdefault("title", str(value))
            continue
        canon = lookup.get(field.lower())
        if canon is None:
            unknown.add(field)
        elif str(value).strip():
            entry[canon] = str(value).strip()
    return sorted(ops.items()), sorted(unknown)


def _render_process_card_text(
    header: dict[str, str], ops: list[tuple[int, dict[str, str]]]
) -> str:
    lines = ["机械加工工艺卡片", "=" * 36]
    lines.append(_process_card_info_line(header))
    lines.append("-" * 36)
    for num, fields in ops:
        title = fields.get("name") or fields.get("title") or ("工序 %d" % num)
        lines.append("工序 %d  %s" % (num, title))
        for field in _OP_FIELDS_ORDER:
            if field == "name":
                continue
            value = fields.get(field)
            if value:
                lines.append("  %s: %s" % (_OP_FIELD_LABELS[field], value))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _process_card_info_line(header: dict[str, str]) -> str:
    """The part-level title line (零件名称/图号/材料/比例), text + xlsx shared."""
    pairs = [
        "%s: %s" % (_HEADER_LABELS[k], header[k])
        for k in ("name", "drawing_no", "material", "scale")
        if header.get(k)
    ]
    return " | ".join(pairs) if pairs else "(零件头信息未设)"


def _process_card_row_values(num: int, fields: dict[str, str]) -> list[object]:
    """Flatten one operation into the process-card column values (工序号 +
    the field columns); shared by the CSV and xlsx writers so both stay
    column-identical."""
    return [num] + [fields.get(f, "") for f in _OP_FIELDS_ORDER]


def _write_process_card_xlsx(
    path: str,
    header: dict[str, str],
    ops: list[tuple[int, dict[str, str]]],
    images: dict[int, tuple[str, bytes]] | None = None,
) -> str:
    """Write the process card as a real .xlsx via the shared OOXML writer.

    A printable card, not just the op table: bold title row, bold part-info
    row (same line the text card renders), then the CSV-identical column
    header and one row per operation. Shared layout with _write_table_xlsx;
    the column headers live inside ``rows`` here, hence bold_rows={0,1}.
    ``images`` (shift 39) maps an op number to (media filename, bytes): a
    trailing 简图 column is added and each image floats over its operation
    row, the row raised to the sketch height - the card ships self-contained
    instead of stapling the nx_export_op_images PNGs by hand.
    """
    with_images = bool(images)
    col_header = (["工序号"] + [_OP_FIELD_LABELS[f] for f in _OP_FIELDS_ORDER]
                  + (["简图"] if with_images else []))
    out_rows: list[list[object]] = [
        [_process_card_info_line(header)],
        col_header,
    ]
    for num, fields in ops:
        vals = _process_card_row_values(num, fields)
        if with_images:
            vals = vals + [""]
        out_rows.append(vals)
    writer_images: dict[int, tuple[str, bytes]] | None = None
    if with_images:
        # ops live at out_rows index 2+i (0 = part-info, 1 = column header)
        writer_images = {
            2 + i: images[num]
            for i, (num, _fields) in enumerate(ops)
            if num in images
        }
    return _write_table_xlsx(
        path,
        "工序卡",
        ["机械加工工艺卡片"],
        out_rows,
        widths=[8, 14, 36, 12, 14, 16, 20, 10] + ([26] if with_images else []),
        freeze_header=False,
        bold_rows={0, 1},
        images=writer_images,
        # 简图 is the trailing column: 工序号 (0) + the field columns
        image_col=len(_OP_FIELDS_ORDER) + 1 if with_images else -1,
    )


def _write_process_card(
    path: str,
    attributes: dict[str, str],
    fmt: str,
    images: dict[str, tuple[str, bytes]] | None = None,
) -> tuple[str, list[str]]:
    """Write the process card as text, CSV or xlsx; return (message, warnings).

    ``images`` (shift 39) keys sketch images by op number string - a key
    with no OP<n> row on the card is reported as a warning, never silently
    dropped."""
    import re

    header = {
        canon: str(value)
        for canon, keys in _HEADER_KEYS.items()
        for key, value in (attributes or {}).items()
        if str(key).strip().lower() in keys and str(value).strip()
    }
    ops, unknown = _parse_process_ops(attributes)
    if not ops:
        raise NXToolError(
            "NX_NO_PROCESS_OPS",
            "no OP<n>_<field> attributes on the part; set them with "
            "nx_set_attribute first (e.g. OP10_NAME, OP20_CONTENT, OP20_设备)",
        )
    warnings = [
        "unknown field 'OP<n>_%s' (typo? accepted: %s)"
        % (f, ",".join(_OP_FIELD_LABELS.values()))
        for f in unknown
    ]
    missing = [
        "OP%d missing %s" % (num, _OP_FIELD_LABELS[f])
        for num, fields in ops
        for f in ("name", "content", "machine")
        if not fields.get(f)
    ]
    warnings.extend(missing)

    writer_images: dict[int, tuple[str, bytes]] = {}
    if images:
        writer_images = {
            num: images[str(num)]
            for num, _fields in ops
            if str(num) in images
        }
        attached_keys = {str(num) for num, _fields in ops}
        warnings.extend(
            "image for op %s not attached - no OP%s row on the card" % (k, k)
            for k in sorted(set(images) - attached_keys)
        )

    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    if fmt == "csv":
        with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ["工序号"] + [_OP_FIELD_LABELS[f] for f in _OP_FIELDS_ORDER]
            )
            for num, fields in ops:
                writer.writerow(_process_card_row_values(num, fields))
    elif fmt == "xlsx":
        out_abs = _write_process_card_xlsx(out_abs, header, ops,
                                           writer_images or None)
    else:
        with open(out_abs, "w", encoding="utf-8") as fh:
            fh.write(_render_process_card_text(header, ops))
    message = "exported %d operation(s) to %s (%s)" % (len(ops), out_abs, fmt)
    if writer_images:
        message += " +%d embedded image(s)" % len(writer_images)
    if warnings:
        message += "; " + "; ".join(warnings)
    return message, warnings


# ---- 工序汇总表 (nx_export_process_summary, 2026-11-18 shift 41) -----------

# 单件工时 value grammar: number + optional unit (h|小时|时 = hours,
# min|mins|分钟|分|m = minutes, s|秒 = seconds). A bare number is ASSUMED
# to be minutes - the assumption is surfaced as a named warning, never
# hidden ("0.5" could legitimately mean hours on some shops' cards).
_TIME_UNIT_RE = re.compile(
    r"^([\d.]+)\s*(h|hr|小时|时|min|mins|分钟|分|m|s|秒)?$", re.IGNORECASE)


def _parse_time_min(raw: str) -> tuple[float | None, bool]:
    """Parse one 单件工时 value into minutes; return (minutes, bare_assumed).

    minutes=None when the value is not <number>[unit] at all - the caller
    turns that into a named warning and leaves it out of the total."""
    s = str(raw).strip()
    m = _TIME_UNIT_RE.match(s)
    if not m:
        return None, False
    try:
        val = float(m.group(1))
    except ValueError:
        return None, False
    unit = (m.group(2) or "").lower()
    if unit in ("h", "hr", "小时", "时"):
        return val * 60.0, False
    if unit in ("s", "秒"):
        return val / 60.0, False
    # min/mins/分钟/分/m and the bare form are all minutes; the bare form
    # carries assumed=True so the caller can say so
    return val, unit == ""


def _build_process_summary(
    attributes: dict[str, str],
) -> tuple[list[dict[str, Any]], int, float, list[str]]:
    """Aggregate OP<n>_<field> attributes into 汇总表 rows.

    Aggregations (调刀/排产 read the same summary every revision - the
    rules stay deterministic instead of being re-derived per chat):
    - 工时: OP<n>_TIME parsed by _parse_time_min, summed to minutes;
      unparseable values are named warnings, bare numbers carry the
      "assumed minutes" note;
    - 刀具: OP<n>_TOOL grouped by exact tool string, each with its op
      numbers (a tool reused across ops collapses into one row);
    - 设备: OP<n>_MACHINE grouped the same way.
    Returns (rows, time_parsed, time_total_min, warnings); rows carry
    kind/name/op_count/detail for the flat 类别|名称|工序数|工序清单 table.
    """
    ops, _unknown = _parse_process_ops(attributes)
    warnings: list[str] = []
    tools: dict[str, list[int]] = {}
    machines: dict[str, list[int]] = {}
    total_min = 0.0
    time_parsed = 0
    for num, fields in ops:
        raw_time = (fields.get("time") or "").strip()
        if raw_time:
            mins, bare = _parse_time_min(raw_time)
            if mins is None:
                warnings.append(
                    "OP%d 单件工时 %r 不是 数字[单位] 形式（认 h|小时|时|"
                    "min|mins|分钟|分|m|s|秒），未计入合计" % (num, raw_time))
            else:
                total_min += mins
                time_parsed += 1
                if bare:
                    warnings.append(
                        "OP%d 单件工时 %r 未带单位，已按分钟计入合计" % (num, raw_time))
        raw_tool = (fields.get("tool") or "").strip()
        if raw_tool:
            tools.setdefault(raw_tool, []).append(num)
        raw_machine = (fields.get("machine") or "").strip()
        if raw_machine:
            machines.setdefault(raw_machine, []).append(num)

    def _op_csv(nums: list[int]) -> str:
        return ",".join(str(n) for n in sorted(nums))

    rows: list[dict[str, Any]] = []
    hours = total_min / 60.0
    rows.append({
        "kind": "工时",
        "name": "单件合计",
        "op_count": time_parsed,
        "detail": "%.1f 分（%.2f h）/ %d 道工序计入"
                  % (total_min, hours, time_parsed),
    })
    for tool in sorted(tools):
        rows.append({
            "kind": "刀具",
            "name": tool,
            "op_count": len(tools[tool]),
            "detail": _op_csv(tools[tool]),
        })
    for machine in sorted(machines):
        rows.append({
            "kind": "设备",
            "name": machine,
            "op_count": len(machines[machine]),
            "detail": _op_csv(machines[machine]),
        })
    return rows, time_parsed, total_min, warnings


def _export_process_summary(
    path: str, attributes: dict[str, str], fmt: str
) -> dict[str, Any]:
    """Write the process summary as text, CSV or xlsx; return the result
    dict for ProcessSummaryResult (status/ops_total/... filled by caller's
    shared keys)."""
    ops, _unknown = _parse_process_ops(attributes)
    if not ops:
        raise NXToolError(
            "NX_NO_PROCESS_OPS",
            "no OP<n>_<field> attributes on the part; set them with "
            "nx_set_attribute first (e.g. OP10_NAME, OP20_TOOL, OP20_TIME)",
        )
    rows, time_parsed, total_min, warnings = _build_process_summary(attributes)

    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    header = ["类别", "名称", "工序数", "工序清单 / 合计"]
    table_rows = [[r["kind"], r["name"], r["op_count"], r["detail"]]
                  for r in rows]
    if fmt == "csv":
        with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(table_rows)
    elif fmt == "xlsx":
        out_abs = _write_table_xlsx(
            out_abs,
            "工序汇总",
            header,
            table_rows,
            widths=[10, 26, 10, 32],
            freeze_header=True,
        )
    else:
        lines = ["机械加工工艺汇总", "=" * 32]
        for r in rows:
            lines.append("%s | %s | %d | %s"
                         % (r["kind"], r["name"], r["op_count"], r["detail"]))
        with open(out_abs, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines).rstrip() + "\n")
    message = "exported summary of %d operation(s) to %s (%s)" % (
        len(ops), out_abs, fmt)
    if warnings:
        message += "; " + "; ".join(warnings)
    return {
        "status": "success",
        "ops_total": len(ops),
        "time_parsed": time_parsed,
        "time_total_min": round(total_min, 2),
        "rows": rows,
        "path": out_abs,
        "message": message,
    }


# Principal plane name or a PLANE_<n> id returned by nx_create_datum_plane
# (sketches on / mirrors about registered datum planes).
_PLANE_ARG_RE = re.compile(r"^(XY|XZ|YZ|PLANE_\d+)$")

# Tool spec for trim/split body: a registered datum plane id. Solid tool
# bodies are rejected (NX12 UF trim errors on them and UF split runs in
# carve mode - live 2026-11-11).
_TRIM_TOOL_RE = re.compile(r"^PLANE_\d+$")


def _resolve_trim_tool(tool: str) -> str:
    """Normalize a trim/split tool argument to upper case and validate shape.

    Raises MCPToolError (NX_BAD_TOOL_PARAMS envelope) for anything that is
    not a PLANE_<n> datum plane id - solid tool bodies are not supported
    (NX12 UF trim rejects them outright; UF split with a solid cutter runs
    in carve mode and silently loses the intersection material, live
    2026-11-11). A malformed spec must fail fast here (same philosophy as
    _resolve_plane)."""
    key = str(tool).strip().upper()
    if not _TRIM_TOOL_RE.match(key):
        err = NXToolError(
            "NX_BAD_TOOL_PARAMS",
            "tool must be a PLANE_<n> id returned by nx_create_datum_plane,"
            f" got {tool!r} (solid tool bodies are not supported - use"
            " nx_subtract to remove a solid's overlap)",
        )
        raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
    return key


# ---- 工序简图批量出图 (nx_export_op_images, 2026-11-18 shift 35) -----------

# Loader nx_set_color per-call face cap ("too many faces ... cap is 256") -
# the op-image painter chunks each body's face list so one big op group
# cannot dead-end the batch.
_OP_FACE_CHUNK = 256

# Default paint order: red first (加工面), then the other saturated core
# colors. WARNING probed by live 目检 (shift 35): NX's color table is NOT
# the 1..7 RGB primaries - 1=White, 6=Yellow, 31=Cyan, 36=Green, 78=Orange,
# 186=Red, 211=Blue (the bilingual alias table in this file records the
# same) - a palette of small indices paints pale pastel tints that vanish
# into a white background. Each response row echoes the read-back name, so
# the choice stays auditable rather than trusted.
_DEFAULT_OP_PALETTE_COLORS = [186, 36, 211, 6, 31, 78]
_DEFAULT_OP_PALETTE = ",".join(str(c) for c in _DEFAULT_OP_PALETTE_COLORS)


def _parse_op_palette(palette: str) -> tuple[dict[str, int], list[int]]:
    """Parse the nx_export_op_images palette: a comma list whose tokens are
    either plain NX color indices 1..216 (the counter pool, order kept) or
    <op>=<idx> fixed assignments (shift 38: op number -> color direct
    lookup - a fixed op paints exactly its mapped color on every body, so
    the 工序简图 legend stays stable across calls and part revisions instead
    of drifting with the (op, body) counter whenever ops are added). Raises
    MCPToolError (NX_BAD_TOOL_PARAMS envelope) before any NX traffic so a
    typo cannot paint half the model. Pure plain tokens (the shift-35 form)
    return ({}, colors) - byte-identical legacy behavior."""
    fixed: dict[str, int] = {}
    pool: list[int] = []
    for tok in str(palette).split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "=" in tok:
            key, _, val = tok.partition("=")
            key = key.strip()
            if not key:
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    "fixed palette entry needs an op value before '=', got "
                    f"{tok!r} in palette {palette!r}",
                )
                raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
            try:
                v = int(val.strip())
            except ValueError:
                v = -1
            if v < 1 or v > 216:
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    f"fixed palette entry {key!r} must map to an NX color "
                    f"index 1..216, got {val.strip()!r} in palette {palette!r}",
                )
                raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
            if key in fixed:
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    f"op {key!r} assigned twice in palette {palette!r} - "
                    "one op one color, drop the duplicate entry",
                )
                raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
            fixed[key] = v
        else:
            try:
                v = int(tok)
            except ValueError:
                v = -1
            if v < 1 or v > 216:
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    "palette entries must be NX color indices 1..216 or "
                    f"<op>=<idx> pairs, got {tok!r} in palette {palette!r}",
                )
                raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
            pool.append(v)
    if not fixed and not pool:
        err = NXToolError(
            "NX_BAD_TOOL_PARAMS",
            "palette must name at least one NX color index 1..216 or "
            f"<op>=<idx> pair, got {palette!r}",
        )
        raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
    return fixed, pool


def _chunk_ints(values: list[int], size: int) -> list[list[int]]:
    return [values[i : i + size] for i in range(0, len(values), size)]


def _bytes_from_export_message(message: str) -> int:
    """Pull the byte count the loader's nx_export_image message carries
    ("exported N bytes"); 0 when the wording ever changes (the row still
    carries the path - the live check opens the file)."""
    m = re.search(r"exported (\d+) bytes", message)
    return int(m.group(1)) if m else 0


def _resolve_plane(plane: str) -> str:
    """Normalize a plane argument to upper case and validate its shape.

    Raises MCPToolError (NX_BAD_PLANE_PARAMS envelope) for anything that is
    not XY/XZ/YZ or PLANE_<n> - a malformed plane must fail fast here instead
    of becoming a confusing loader-side "unknown plane" (or worse, a silently
    wrong wire command)."""
    key = str(plane).strip().upper()
    if not _PLANE_ARG_RE.match(key):
        err = NXToolError(
            "NX_BAD_PLANE_PARAMS",
            "plane must be XY, XZ, YZ or a PLANE_<n> id returned by"
            f" nx_create_datum_plane, got {plane!r}",
        )
        raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
    return key


def _bad_datum_axis(message: str) -> MCPToolError:
    err = NXToolError("NX_BAD_DATUM_AXIS_PARAMS", message)
    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err


_SLOT_TYPES = ("rect", "ball", "u", "t", "dovetail")


def _resolve_slot_type(slot_type: str) -> str:
    """Normalize a slot_type argument and validate its shape.

    Raises MCPToolError (NX_BAD_SLOT_PARAMS envelope) for anything outside
    rect/ball/u/t/dovetail - the loader would reject it anyway, but failing
    here keeps the error envelope consistent with the other bad-param paths."""
    key = str(slot_type).strip().lower()
    if key not in _SLOT_TYPES:
        err = NXToolError(
            "NX_BAD_SLOT_PARAMS",
            "slot_type must be one of " + "|".join(_SLOT_TYPES)
            + f", got {slot_type!r}",
        )
        raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
    return key


def _bad_slot(message: str) -> MCPToolError:
    err = NXToolError("NX_BAD_SLOT_PARAMS", message)
    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err


def _bad_constraint(message: str) -> MCPToolError:
    err = NXToolError("NX_BAD_CONSTRAINT_PARAMS", message)
    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err


# Constraint type aliases -> canonical loader tokens (NX12 .NET enum names;
# the GUI's "touch align" is Type.Touch here - there is NO TouchAlign member).
# Chinese literals live on the Python side (loader source is ANSI-compiled).
_CONSTRAINT_TYPE_ALIASES = {
    "touch": "touch",
    "touch_align": "touch",
    "touchalign": "touch",
    "接触": "touch",
    "贴合": "touch",
    "对齐": "touch",
    "concentric": "concentric",
    "同心": "concentric",
    "同轴": "concentric",
    "fix": "fix",
    "固定": "fix",
    "distance": "distance",
    "距离": "distance",
    "parallel": "parallel",
    "平行": "parallel",
    "perpendicular": "perpendicular",
    "垂直": "perpendicular",
    "center12": "center12",
    "center22": "center22",
    "center": "center12",
    "角度": "angle",
    "angle": "angle",
    "orient_angle": "orient_angle",
    "orientangle": "orient_angle",
    "fit": "fit",
    "fitting": "fit",
    "bond": "bond",
    "绑定": "bond",
    "粘接": "bond",
}

_CONSTRAINT_REF_RE = re.compile(r"^[^:\s]+(:[fe]\d+)?$", re.IGNORECASE)


def _resolve_constraint_type(ctype: str) -> str:
    """Canonicalize a constraint type token (aliases incl. Chinese) and
    reject unknown ones before the bridge call (clear error, no NX roundtrip)."""
    key = str(ctype).strip().lower()
    canon = _CONSTRAINT_TYPE_ALIASES.get(key)
    if canon is None:
        _bad_constraint(
            "unknown constraint type"
            f" {ctype!r} (known: touch/concentric/fix/distance/parallel/"
            "perpendicular/center12/center22/angle/fit/orient_angle/bond"
            " - Chinese aliases accepted)"
        )
    return canon


def _resolve_constraint_ref(ref: str) -> str:
    """Shape-check a constraint reference: ``<owner>``, ``<owner>:f<i>`` or
    ``<owner>:e<i>`` (owner = component instance name, BODY_<n>, PLANE_<n>,
    AXIS_<n>)."""
    r = str(ref).strip()
    if not r or not _CONSTRAINT_REF_RE.match(r):
        _bad_constraint(
            "constraint reference must be <owner>, <owner>:f<i> or"
            f" <owner>:e<i> (owner = component / BODY_<n> / PLANE_<n> /"
            f" AXIS_<n>), got {ref!r}"
        )
    return r


def _bad_wcs(message: str) -> MCPToolError:
    err = NXToolError("NX_BAD_WCS_PARAMS", message)
    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err


def _check_xyz(point: dict[str, float] | None, what: str) -> None:
    for key in ("x", "y", "z"):
        if not isinstance(point, dict) or key not in point:
            _bad_wcs(f"{what} must be a dict with x/y/z keys (missing {key!r})")


# ---- NX 螺纹表 callout 清单 (nx_list_thread_callouts, 2026-11-19 shift 44) --
#
# The NX thread dialog and UF_MODL_create_symb_thread read their values from
# plain-text thread table files under %UGII_BASE_DIR%/ugii/ - thd_metric.dat
# (mm families) and thd_english.dat (inch families). A "family" is one
# "Name,0|1" section header inside the file; the callout strings are the
# entry names, matched CHARACTER-EXACT within the family (live 43rd shift:
# form=GB193 + "M30_X_1.0" succeeds, form=Metric with the same string misses
# - the Metric family spells it "M6_X_1", GB193 spells it "M6_X_1.0").

_THREAD_DAT_FILES = ("thd_metric.dat", "thd_english.dat")
_THREAD_UNIT_BY_FILE = {"thd_metric.dat": "mm", "thd_english.dat": "in"}
_THREAD_SECTION_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_. ]*),([01])\s*$")
# entry row: callout + 6 numeric columns (major minor pitch tap_drill shaft
# depth) - exactly the header the table files document above each family
_THREAD_ENTRY_RE = re.compile(
    r"^(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*$")


def _thread_table_base_dir(base_dir: str | None = None) -> str:
    base = str(base_dir or os.environ.get("UGII_BASE_DIR") or "").strip()
    if not base:
        raise NXToolError(
            "NX_NO_THREAD_TABLE",
            "UGII_BASE_DIR is not set and no base_dir was given - cannot "
            "locate the NX thread table files (thd_metric.dat / "
            "thd_english.dat live in <UGII_BASE_DIR>/ugii)",
        )
    return base.rstrip("\\/")


def _load_thread_tables(base_dir: str | None = None) -> dict[str, dict]:
    """Parse both NX thread table files into {family: {unit,file,entries}}.

    Section headers start a family; entry rows carry 7 whitespace columns
    (callout, major, minor, pitch, tap_drill, shaft, depth). Comments and
    blank lines are skipped. Family names are unique across the two files on
    NX12; values keep the file's raw strings (unit per file: mm / in)."""
    base = _thread_table_base_dir(base_dir)
    tables: dict[str, dict] = {}
    looked = []
    for fname in _THREAD_DAT_FILES:
        path = os.path.join(base, "ugii", fname)
        looked.append(path)
        if not os.path.isfile(path):
            continue
        unit = _THREAD_UNIT_BY_FILE[fname]
        current: str | None = None
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.rstrip("\r\n").strip()
                if not line or line.startswith("#"):
                    continue
                sect = _THREAD_SECTION_RE.match(line)
                if sect:
                    current = sect.group(1)
                    tables.setdefault(
                        current, {"unit": unit, "file": fname, "entries": []})
                    continue
                if current is None:
                    continue
                m = _THREAD_ENTRY_RE.match(line)
                if m:
                    tables[current]["entries"].append({
                        "callout": m.group(1),
                        "major": m.group(2),
                        "minor": m.group(3),
                        "pitch": m.group(4),
                        "tap_drill": m.group(5),
                        "shaft": m.group(6),
                        "depth": m.group(7),
                    })
    if not tables:
        raise NXToolError(
            "NX_NO_THREAD_TABLE",
            "no thread table entries parsed from %s - is %s an NX install "
            "root?" % (", ".join(looked), base),
        )
    return tables


# ---- 模型侧螺纹清单 (nx_list_threads / nx_export_thread_list, shift 45) ----
#
# The model-side scan (C# nx_list_threads, UF_MODL_ask_symb_thread_parms on
# every feature) already carries the NX-stored thread parameters; the missing
# piece for a machining list (螺纹加工清单) is the thread-table row - tap
# drill (攻丝底孔) for internal threads, blank shaft dia (杆径) for external
# ones - which joins on the character-exact (form, callout) pair the ask-back
# echoes (shift-42/43 semantics: callouts match CHARACTER-EXACT within their
# form family, so the join is exact too).

_THREAD_HAND_BY_ROTATION = {1: "right", 2: "left"}

# NX12 stores thread parameters as sketch expressions ("p11=30 // Used By
# ...", the 42 班 GUI ask-back showed the same form); a plain number also
# appears on manual threads. Used for the internal-thread derivation below.
_THREAD_EXPR_NUM_RE = re.compile(r"^[pP]\d+\s*=\s*(-?\d+(?:\.\d+)?)")


def _slot_num(raw: str) -> float | None:
    """Numeric value of one NX-stored thread slot (tapped_dia/major_dia/...).

    Expression form "pNN=<number> // ..." yields the number; a plain numeric
    string parses directly. None when the slot is empty or unparseable."""
    s = str(raw or "").strip()
    if not s:
        return None
    m = _THREAD_EXPR_NUM_RE.match(s)
    if m:
        return float(m.group(1))
    try:
        return float(s)
    except ValueError:
        return None


def _derive_thread_internal(row: dict[str, Any]) -> bool:
    """Hole-vs-rod classification of one thread row (2026-11-19 shift 45,
    live-proven 4-sample matrix).

    The ask-back logical-internal flag at layout offset 0x80 is UNUSABLE:
    every UF- or GUI-created thread in this NX12 build reads back 1 there,
    regardless of what create wrote (rod thread created with internal=0
    reads 1; bore thread created with internal=1 reads 1). NX instead
    records the REAL classification in the tapped_dia slot - derived from
    the geometry at create time:
      tapped == major -> EXTERNAL thread (bolt; tap drill meaningless,
                         NX stores the major)
      tapped == minor (or < major) -> INTERNAL thread (hole; tapped is the
                         tap-drill/minor)
    Unparseable slots fall back to the raw ask flag (manual threads)."""
    n_tap = _slot_num(row.get("tapped_dia"))
    n_maj = _slot_num(row.get("major_dia"))
    n_min = _slot_num(row.get("minor_dia"))
    if n_tap is not None and n_maj is not None:
        if abs(n_tap - n_maj) <= 1e-6:
            return False
        if n_min is not None and abs(n_tap - n_min) <= 1e-6:
            return True
        if n_tap < n_maj:
            return True
    return bool(row.get("internal"))


def _thread_table_join(tables: dict[str, dict], form: str, callout: str):
    """Look one (form, callout) pair up in the parsed thread tables.

    Returns (entry, unit) when the family AND the callout hit, else None.
    The join is character-exact - the same rule NX's own thread-table match
    uses (shift-44 live semantics), so a manual thread whose callout never
    came from a table family simply misses."""
    fam = tables.get(str(form or "").strip())
    if not fam:
        return None
    target = str(callout or "").strip()
    for e in fam.get("entries") or []:
        if str(e.get("callout", "")) == target:
            return e, str(fam.get("unit", ""))
    return None


# Families whose callout rows are TAPERED pipe threads - callout= auto-fills
# the canonical 1:16 taper for these (shift 49 牙型公称联动); every other
# family resolves a parallel thread. GB1415 = 米制锥螺纹 ZM, NPT = American
# Standard Taper. The taper RATIO is unit-free (1:16 in/in == 1:16 mm/mm),
# so one constant serves both table units.
_TAPERED_THREAD_FAMILIES = ("GB1415", "NPT")
_THREAD_TAPER_CANONICAL = 1.0 / 16.0
_INCH_TO_MM = 25.4


def _resolve_thread_callout(callout: str,
                            base_dir: str | None = None,
                            family: str = "") -> dict[str, Any]:
    """Resolve one thread designation against the NX thread tables (shift 49
    牙型公称联动): the designation is matched CHARACTER-EXACT — with no
    ``family`` given, across ALL families (the 工艺工程师 thinks "M30_X_3.5",
    not "a Metric-family member").

    Returns {"callout", "family", "table_unit", "major", "minor", "taper",
    "converted_in"} with major/minor in MODEL mm: inch-table entries
    (thd_english.dat, e.g. NPT) convert x25.4 and ``table_unit`` names the
    source unit (inch-modeled parts pass explicit major=/minor= instead).
    Tapered families (GB1415 ZM / NPT) carry the canonical 1:16 in
    ``taper``; parallel families None.

    Ambiguity is never resolved silently: the same callout spelled in
    several families must agree on the diameters or the lookup errors
    naming every candidate AND pointing at ``family=`` — live 49 班 pinned
    the real case on the NX12 zh install (Metric major=30.000 minor=26.158
    vs GB193 major=30.000 minor=26.211 for M30_X_3.5: the Machinery's-
    Handbook-derived column vs the GB column genuinely differ, both are
    legitimate table values, and picking one silently would draw the wrong
    line). An explicit ``family=`` scopes the lookup to one family and
    always resolves. The agreement check compares parsed floats, not raw
    strings (families format the same value differently)."""
    tables = _load_thread_tables(base_dir or None)
    target = str(callout or "").strip()
    wanted_family = str(family or "").strip()
    if wanted_family and wanted_family not in tables:
        avail = ", ".join("%s(%d)" % (f, len(i.get("entries") or []))
                          for f, i in tables.items())
        raise NXToolError(
            "NX_BAD_THREAD_PARAMS",
            "unknown thread-table family %r - available families: %s"
            % (wanted_family, avail))
    hits: list[tuple[str, dict, dict]] = []
    for fam, info in tables.items():
        if wanted_family and fam != wanted_family:
            continue
        for e in info.get("entries") or []:
            if str(e.get("callout", "")) == target:
                hits.append((fam, info, e))
    if not hits:
        if wanted_family:
            raise NXToolError(
                "NX_BAD_THREAD_PARAMS",
                "callout %r is not in thread-table family %r"
                " (character-exact match required) - enumerate the valid"
                " designations with nx_list_thread_callouts"
                % (target, wanted_family))
        raise NXToolError(
            "NX_BAD_THREAD_PARAMS",
            "callout %r is not in the NX thread table (character-exact"
            " match required) - enumerate the valid designations with"
            " nx_list_thread_callouts" % target)

    def _diam(e: dict) -> tuple[float, float] | None:
        try:
            return (float(e["major"]), float(e["minor"]))
        except (KeyError, TypeError, ValueError):
            return None

    fam, info, entry = hits[0]
    d0 = _diam(entry)
    for fam2, _info, e2 in hits[1:]:
        d2 = _diam(e2)
        if d0 is None or d2 is None or \
                abs(d2[0] - d0[0]) > 1e-9 or abs(d2[1] - d0[1]) > 1e-9:
            names = ", ".join(
                "%s(major=%s minor=%s)" % (f, x.get("major"), x.get("minor"))
                for f, _i, x in hits)
            raise NXToolError(
                "NX_BAD_THREAD_PARAMS",
                "callout %r is spelled in several thread-table families"
                " with DIFFERING diameters - %s; pass family=<name> to pin"
                " the family you mean (or explicit major=/minor=)"
                % (target, names))
    if d0 is None:
        raise NXToolError(
            "NX_BAD_THREAD_PARAMS",
            "thread-table entry %r carries non-numeric diameters"
            " (major=%r minor=%r) - pass explicit major=/minor="
            % (target, entry.get("major"), entry.get("minor")))
    major, minor = d0
    converted = False
    if str(info.get("unit", "")) == "in":
        major *= _INCH_TO_MM
        minor *= _INCH_TO_MM
        converted = True
    taper = (_THREAD_TAPER_CANONICAL
             if fam in _TAPERED_THREAD_FAMILIES else None)
    return {
        "callout": target,
        "family": fam,
        "table_unit": str(info.get("unit", "")),
        "major": major,
        "minor": minor,
        "taper": taper,
        "converted_in": converted,
    }


def _check_symb_thread_callout(callout: str, form: str,
                               base_dir: str = "") -> dict[str, Any] | None:
    """Shift 50 callout 表值预校验 for nx_create_symb_thread: the create
    previously hit NX blind and NX answered a terse "Invalid thread table
    entry." with no hint WHICH family spells the designation how - the 44
    班 live fact (GB193 spells M6_X_1.0 while Metric spells M6_X_1, same
    nominal) makes blind guessing expensive. This pre-check fails fast on
    the SAME data NX reads (the parsed thd_*.dat tables, character-exact
    within the family) so a wrong callout never becomes NX write traffic:

    - thread tables unreadable (no UGII_BASE_DIR / nothing parsed) ->
      returns None, the create proceeds and NX validates as before (a
      missing reference table must never block the create);
    - unknown ``form`` family -> NX_BAD_THREAD_PARAMS naming the family
      inventory, create NOT sent;
    - callout not in ``form`` but spelled in other families ->
      NX_BAD_THREAD_PARAMS listing each spelling with its table values
      (fix the spelling or pass that family as form=), create NOT sent;
    - callout spelled nowhere -> NX_BAD_THREAD_PARAMS pointing at
      nx_list_thread_callouts, create NOT sent;
    - callout resolved in ``form`` -> dict with the RAW table strings
      (major/minor stay in the family's own unit - NX reads its own table
      natively at create time, nothing converts here) plus a ``caution``
      line when OTHER families spell the same callout with DIFFERING
      parsed diameters (the 49 班 live case: M30_X_3.5 = Metric minor
      26.158 vs GB193 26.211, both legitimate - NX will silently use
      form='s values, so the caution names the alternatives instead of
      letting the choice stay invisible).

    Non-numeric diameters never gate the create (the values echo raw;
    NX is the authority on its own table)."""
    try:
        tables = _load_thread_tables(base_dir or None)
    except NXToolError:
        return None
    target = str(callout or "").strip()
    wanted = str(form or "").strip()
    if wanted not in tables:
        avail = ", ".join("%s(%d)" % (f, len(i.get("entries") or []))
                          for f, i in tables.items())
        raise NXToolError(
            "NX_BAD_THREAD_PARAMS",
            "unknown thread-table family %r (form=) - available families:"
            " %s - the create was NOT sent to NX" % (wanted, avail))

    def _entry(fam: str) -> dict | None:
        for e in tables[fam].get("entries") or []:
            if str(e.get("callout", "")) == target:
                return e
        return None

    entry = _entry(wanted)
    others: list[tuple[str, dict]] = []
    for fam in tables:
        if fam != wanted:
            e = _entry(fam)
            if e is not None:
                others.append((fam, e))
    if entry is None:
        if others:
            det = "; ".join(
                "%s(major=%s minor=%s)" % (f, e.get("major"), e.get("minor"))
                for f, e in others)
            raise NXToolError(
                "NX_BAD_THREAD_PARAMS",
                "callout %r is not in thread-table family %r"
                " (character-exact match required) but IS spelled in %s -"
                " fix the spelling (nx_list_thread_callouts form=%s) or"
                " pass that family as form= - the create was NOT sent to"
                " NX" % (target, wanted, det, wanted))
        raise NXToolError(
            "NX_BAD_THREAD_PARAMS",
            "callout %r is in no thread-table family (character-exact"
            " match required) - enumerate the valid designations with"
            " nx_list_thread_callouts - the create was NOT sent to NX"
            % target)

    def _diam(e: dict) -> tuple[float, float] | None:
        try:
            return (float(e["major"]), float(e["minor"]))
        except (KeyError, TypeError, ValueError):
            return None

    d0 = _diam(entry)
    diff = []
    for f, e in others:
        d = _diam(e)
        if d0 is None or d is None or \
                abs(d[0] - d0[0]) > 1e-9 or abs(d[1] - d0[1]) > 1e-9:
            diff.append("%s(major=%s minor=%s)" % (f, e.get("major"),
                                                   e.get("minor")))
    caution = ""
    if diff:
        caution = ("note: callout %r is also spelled in %s with DIFFERING"
                   " table values - NX will use form=%s (major=%s minor=%s)"
                   % (target, ", ".join(diff), wanted,
                      entry.get("major"), entry.get("minor")))
    return {
        "callout": target,
        "family": wanted,
        "table_unit": str(tables[wanted].get("unit", "")),
        "major": entry.get("major"),
        "minor": entry.get("minor"),
        "caution": caution,
    }


def _query_thread_specs(tables: dict[str, dict], major: float,
                        pitch: float = 0.0, q: str = "") -> dict[str, Any]:
    """Shift 51 规格反向查询: all thread-table callouts whose parsed major
    diameter - and optionally pitch - matches the query, across EVERY family
    (the reverse of nx_list_thread_callouts' per-family enumeration). The
    工艺工程师 thinks "M30×1.5"; which family spells that how is the answer,
    not the input.

    Matching happens in MODEL mm: inch-table entries (thd_english.dat)
    convert x25.4 before comparing, the same convention
    _resolve_thread_callout applies for nx_draw_thread's callout=. The
    comparison is parsed-float based with a 1e-6 mm window (table values
    are exact decimals; the window only absorbs float noise from the
    inch conversion). An off-nominal table major legitimately does NOT
    match (live table: GB193 M30_X_6 stores major=30.500, M300_X_24
    stores 301.000) - spellings for those are found via q= or
    nx_list_thread_callouts instead. Entries whose major does not parse
    are skipped and COUNTED (never silently mixed into the result).

    Returns {"rows", "total", "families_matched", "skipped"} with rows in
    file order (thd_metric.dat families first, thd_english.dat after;
    entries in table order): each row keeps the RAW table strings (the
    values NX reads) plus parsed model-mm major/minor/pitch and the
    family's canonical taper (1:16 for GB1415/NPT, None otherwise)."""
    target_major = float(major)
    target_pitch = float(pitch or 0.0)
    needle = str(q or "").strip().lower()
    rows: list[dict[str, Any]] = []
    families_matched: list[str] = []
    skipped = 0
    for fam, info in tables.items():
        unit = str(info.get("unit", ""))
        to_mm = _INCH_TO_MM if unit == "in" else 1.0
        tapered = fam in _TAPERED_THREAD_FAMILIES
        fam_hit = False
        for e in info.get("entries") or []:
            if needle and needle not in str(e.get("callout", "")).lower():
                continue
            try:
                e_major = float(e["major"])
            except (KeyError, TypeError, ValueError):
                # non-numeric major: can never answer a numeric query -
                # counted in the message, never silently dropped
                skipped += 1
                continue
            e_mm = e_major * to_mm
            if abs(e_mm - target_major) > 1e-6:
                continue
            minor_mm: float | None = None
            try:
                minor_mm = float(e["minor"]) * to_mm
            except (KeyError, TypeError, ValueError):
                pass
            pitch_mm: float | None = None
            try:
                pitch_mm = float(e["pitch"]) * to_mm
            except (KeyError, TypeError, ValueError):
                pass
            if target_pitch > 0.0:
                if pitch_mm is None or abs(pitch_mm - target_pitch) > 1e-6:
                    continue
            fam_hit = True
            rows.append({
                "callout": str(e.get("callout", "")),
                "family": fam,
                "unit": unit,
                "major": str(e.get("major", "")),
                "minor": str(e.get("minor", "")),
                "pitch": str(e.get("pitch", "")),
                "tap_drill": str(e.get("tap_drill", "")),
                "shaft": str(e.get("shaft", "")),
                "depth": str(e.get("depth", "")),
                "major_mm": e_mm,
                "minor_mm": minor_mm,
                "pitch_mm": pitch_mm,
                "taper": _THREAD_TAPER_CANONICAL if tapered else None,
                "converted_in": to_mm != 1.0,
            })
        if fam_hit:
            families_matched.append(fam)
    return {
        "rows": rows,
        "total": len(rows),
        "families_matched": len(families_matched),
        "skipped": skipped,
    }


def _join_thread_rows(rows: list[dict[str, Any]],
                      tables: dict[str, dict]) -> tuple[list[dict[str, Any]], int]:
    """Add hand/full_thread/tap_drill/shaft_dia/table_unit/matched to raw
    scan rows. Returns (joined_rows, unmatched_count) - unmatched rows are
    KEPT (never silently dropped) with matched=False and empty table cells.
    The table columns are type-filtered: tap_drill (攻丝底孔) is the
    internal-thread column, shaft_dia (杆径) the external one - the other
    column stays empty so the machining list never shows a meaningless
    value (a tap drill on a bolt blank is not a thing)."""
    joined: list[dict[str, Any]] = []
    unmatched = 0
    for r in rows:
        tr = dict(r)
        tr["hand"] = _THREAD_HAND_BY_ROTATION.get(
            int(r.get("rotation", 0) or 0), "")
        tr["full_thread"] = int(r.get("length_flag", 0) or 0) == 1
        # NX12 ask@0x80 恒 1（45 班 4 样本实证）——internal 改由 tapped vs
        # major/minor 推导（见 _derive_thread_internal），原始标志入
        # internal_uf 供取证
        tr["internal"] = _derive_thread_internal(r)
        tr["internal_uf"] = bool(r.get("internal"))
        tr["matched"] = False
        tr["tap_drill"] = ""
        tr["shaft_dia"] = ""
        tr["table_unit"] = ""
        hit = _thread_table_join(tables, r.get("form", ""), r.get("callout", ""))
        if hit:
            entry, unit = hit
            tr["matched"] = True
            if tr["internal"]:
                tr["tap_drill"] = str(entry.get("tap_drill", ""))
            else:
                tr["shaft_dia"] = str(entry.get("shaft", ""))
            tr["table_unit"] = unit
        else:
            unmatched += 1
        joined.append(tr)
    return joined, unmatched


def _thread_num(raw: str) -> float | str:
    """Numeric cell for the thread list when the value parses, else the raw
    string. NX12 UF/GUI threads store sketch expressions ("p73=30 // Used
    By ...") - the pNN= prefix is stripped via _slot_num so the machining
    list carries clean numbers (45 班); an empty cell stays empty so Excel
    filters treat it as not-applicable."""
    s = str(raw or "").strip()
    if not s:
        return ""
    n = _slot_num(s)
    if n is not None:
        return n
    return s


def _thread_row_values(i: int, t: dict[str, Any]) -> list[object]:
    """One 螺纹加工清单 row (CSV and xlsx share the exact column set)."""
    return [
        i,
        str(t.get("body_id", "")),
        int(t.get("face_index", -1)),
        "内螺纹" if t.get("internal") else "外螺纹",
        str(t.get("callout", "")),
        str(t.get("form", "")),
        _thread_num(t.get("pitch")),
        _thread_num(t.get("major_dia")),
        _thread_num(t.get("minor_dia")),
        _thread_num(t.get("tap_drill")),
        _thread_num(t.get("shaft_dia")),
        str(t.get("table_unit", "")),
        "全长" if t.get("full_thread") else _thread_num(t.get("length")),
        {"right": "右旋", "left": "左旋"}.get(str(t.get("hand", "")), ""),
        int(t.get("num_starts", 1) or 1),
        str(t.get("method", "")),
        str(t.get("feature_name", "")),
        "是" if t.get("matched") else "否",
    ]


_THREAD_LIST_HEADER = [
    "no", "体", "面", "类型", "规格代号", "标准族", "螺距", "大径", "小径",
    "攻丝底孔", "杆径", "单位", "螺纹长度", "旋向", "线数", "加工方式",
    "特征名", "表匹配",
]
_THREAD_LIST_WIDTHS = [5, 9, 6, 8, 12, 10, 7, 8, 8, 9, 8, 6, 10, 6, 6, 9, 14, 7]


def _thread_summary(rows: list[dict[str, Any]]) -> str:
    """Per-callout totals + internal/external split for the export message
    (the hole-table d8x4 style)."""
    counts: dict[str, int] = {}
    nInt = nExt = 0
    for t in rows:
        key = "%s|%s" % (t.get("form", ""), t.get("callout", ""))
        counts[key] = counts.get(key, 0) + 1
        if t.get("internal"):
            nInt += 1
        else:
            nExt += 1
    parts = ["%s x%d" % (k, v) for k, v in sorted(counts.items())]
    return "内螺纹 %d / 外螺纹 %d; %s" % (
        nInt, nExt, " ".join(parts) if parts else "no threads")


def _write_thread_csv(path: str, rows: list[dict[str, Any]]) -> str:
    """Write the thread machining list as CSV (utf-8-sig so Excel opens it)."""
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(_THREAD_LIST_HEADER)
        for i, t in enumerate(rows, start=1):
            writer.writerow(_thread_row_values(i, t))
    unmatched = sum(1 for t in rows if not t.get("matched"))
    return "exported %d thread(s) to %s; %s%s" % (
        len(rows), out_abs, _thread_summary(rows),
        "; %d row(s) missed the thread table (表匹配=否)" % unmatched
        if unmatched else "")


def _write_thread_xlsx(path: str, rows: list[dict[str, Any]]) -> str:
    """Write the thread machining list as a real .xlsx via the shared
    writer - one flat frozen-header sheet 螺纹清单, same columns as the CSV."""
    out_abs = _write_table_xlsx(
        path, "螺纹清单", _THREAD_LIST_HEADER,
        [_thread_row_values(i, t) for i, t in enumerate(rows, start=1)],
        widths=_THREAD_LIST_WIDTHS,
    )
    unmatched = sum(1 for t in rows if not t.get("matched"))
    return "exported %d thread(s) to %s (xlsx); %s%s" % (
        len(rows), out_abs, _thread_summary(rows),
        "; %d row(s) missed the thread table (表匹配=否)" % unmatched
        if unmatched else "")


async def _scan_model_threads(call) -> dict[str, Any]:
    """One nx_list_threads scan through the bridge, rows adapted (the
    bridge ``call`` is passed in - the tool closures own it)."""
    resp = await call("nx_list_threads", {})
    return {
        "rows": resp.get("rows") or [],
        "features_scanned": int(resp.get("features_scanned", 0)),
        "message": resp.get("message") or "ok",
    }


# ---- 攻丝孔位清单 (nx_list_tap_holes / nx_export_tap_hole_map, shift 46) ----
#
# The 45 班 candidate "螺纹清单挂 nx_list_holes 联动": internal threads get
# their DRILLING data from the thread table (tap drill, shift-44/45 join)
# and their POSITION from the hole-wall scan. The join key is the face
# address (body_id, face_index) - ListThreads and ListHoles both index the
# registered body's GetFaces() in order (the BODY_n:f<i> convention), so a
# tapped hole's thread host face and its wall row are the SAME face and the
# join is exact, no tolerance games. Pure Python over two read-only scans;
# zero NX writes.

_TAP_HAND_CN = {"right": "右旋", "left": "左旋"}


async def _scan_hole_walls(call) -> tuple[dict[tuple[str, int], dict], int, list[str]]:
    """Hole-wall index over EVERY registered solid body, keyed
    (body_id, face_index).

    Bodies come from one nx_list_body_bboxes scan (the registered-ids-only
    list; unregistered bodies cannot be hole-scanned at all). One
    nx_list_holes call per body; every cylindrical wall row is indexed
    regardless of kind (hole/boss/unknown - a thread host misclassified by
    the containment probe still joins, the row echoes what the scan saw).
    Returns (index, bodies_scanned, failed) - a per-body scan failure is
    caught and NAMED in ``failed`` (never silently dropped); the remaining
    bodies still join."""
    resp = await call("nx_list_body_bboxes", {})
    ids = [str(r.get("id") or "") for r in resp.get("rows") or []]
    ids = [b for b in ids if b]
    index: dict[tuple[str, int], dict] = {}
    failed: list[str] = []
    for bid in ids:
        try:
            hresp = await call("nx_list_holes", {"body_id": bid})
        except Exception as exc:  # one bad body must not kill the join
            failed.append("%s (%s)" % (bid, exc))
            continue
        for h in hresp.get("holes") or []:
            try:
                fi = int(h.get("face_index", -1))
            except (TypeError, ValueError):
                continue
            index[(bid, fi)] = h
    return index, len(ids), failed


def _join_tap_row(thread: dict[str, Any],
                  hole_index: dict[tuple[str, int], dict]) -> dict[str, Any]:
    """One internal-thread row + its host wall's position fields.

    No wall row for the (body_id, face_index) address -> hole_matched=False
    and the position/dia/depth cells stay None (the row is kept - the tap
    sheet never silently drops a thread it cannot locate)."""
    r = dict(thread)
    key = (str(thread.get("body_id") or ""), int(thread.get("face_index", -1)))
    h = hole_index.get(key)
    r["hole_matched"] = h is not None
    if h is not None:
        r["x"] = float(h.get("x") or 0.0)
        r["y"] = float(h.get("y") or 0.0)
        r["z"] = float(h.get("z") or 0.0)
        r["hole_dia"] = float(h.get("diameter") or 0.0)
        r["hole_depth"] = float(h.get("depth") or 0.0)
        r["full_wall"] = bool(h.get("full_wall", False))
        r["op"] = str(h.get("op") or "")
    else:
        r["x"] = r["y"] = r["z"] = None
        r["hole_dia"] = r["hole_depth"] = None
        r["full_wall"] = False
        r["op"] = ""
    return r


_TAP_MAP_HEADER = [
    "no", "体", "面", "规格代号", "标准族", "螺距", "攻丝底孔", "孔径",
    "X", "Y", "Z", "孔深", "螺纹长度", "旋向", "完整壁", "工序", "特征名",
    "孔匹配", "表匹配",
]
_TAP_MAP_WIDTHS = [5, 9, 6, 12, 10, 7, 9, 8, 10, 10, 10, 8, 10, 6, 7, 8, 14, 8, 8]


def _tap_row_values(i: int, t: dict[str, Any]) -> list[object]:
    """One 攻丝孔位清单 row (CSV and xlsx share the exact column set).

    Position/depth cells are numbers when the wall joined, empty otherwise;
    完整壁 is only answerable for joined rows (是/否), unmatched rows leave
    it empty instead of asserting a wall quality they never saw."""
    num = lambda k: (round(float(t[k]), 3)
                     if t.get(k) is not None else "")
    return [
        i,
        str(t.get("body_id", "")),
        int(t.get("face_index", -1)),
        str(t.get("callout", "")),
        str(t.get("form", "")),
        _thread_num(t.get("pitch")),
        _thread_num(t.get("tap_drill")),
        num("hole_dia"),
        num("x"),
        num("y"),
        num("z"),
        num("hole_depth"),
        "全长" if t.get("full_thread") else _thread_num(t.get("length")),
        _TAP_HAND_CN.get(str(t.get("hand", "")), ""),
        ("是" if t.get("full_wall") else "否") if t.get("hole_matched") else "",
        str(t.get("op", "") or ""),
        str(t.get("feature_name", "")),
        "是" if t.get("hole_matched") else "否",
        "是" if t.get("matched") else "否",
    ]


def _tap_row_contract(t: dict[str, Any]) -> dict[str, Any]:
    """Reduce one joined internal-thread row to TapHoleRow's fields.

    The joined row carries the whole ThreadRow raw scan (cyl_face/axis/
    major_dia/...); the tap sheet keeps the machining subset - the raw
    thread slots stay addressable through nx_list_threads."""
    keys = (
        "feature_name", "feature_tag", "body_id", "face_index",
        "callout", "form", "pitch", "tap_drill", "table_unit", "hand",
        "length", "full_thread", "matched",
        "hole_matched", "x", "y", "z", "hole_dia", "hole_depth",
        "full_wall", "op",
    )
    return {k: t.get(k) for k in keys}


def _tap_map_summary(rows: list[dict[str, Any]]) -> str:
    """Per-callout totals + table/hole match counts for the tap sheet
    message (thread-list d-style summary, hole side added)."""
    counts: dict[str, int] = {}
    unmatched_table = unmatched_hole = 0
    for t in rows:
        key = "%s|%s" % (t.get("form", ""), t.get("callout", ""))
        counts[key] = counts.get(key, 0) + 1
        if not t.get("matched"):
            unmatched_table += 1
        if not t.get("hole_matched"):
            unmatched_hole += 1
    parts = ["%s x%d" % (k, v) for k, v in sorted(counts.items())]
    msg = "%s" % (" ".join(parts) if parts else "no internal threads")
    if unmatched_table:
        msg += "; %d row(s) missed the thread table (表匹配=否)" % unmatched_table
    if unmatched_hole:
        msg += ("; %d row(s) had no hole-wall match (孔匹配=否, position "
                "empty)" % unmatched_hole)
    return msg


def _tap_group_message(rows: list[dict[str, Any]], group_by: str) -> str:
    """The group_by=op tail for the tap-sheet messages (hole-table wording
    mirrored for the tapped-hole sheet, shift 47)."""
    if group_by != "op":
        return ""
    n_op = sum(1 for r in rows if r.get("op"))
    groups = _group_dimension_rows(rows, "op")
    msg = "; grouped by op: %d tagged in %d group(s)" % (
        n_op, len(groups) - (1 if n_op < len(rows) else 0))
    if n_op == 0:
        msg += (" (no hole wall carries an op attribute yet - tag with "
                "nx_set_attribute OP <n> face=BODY_n:f<i>; all rows under "
                "unassigned)")
    return msg


def _write_tap_csv(path: str, rows: list[dict[str, Any]],
                   group_by: str = "", subtotal: bool = False) -> str:
    """Write the 攻丝孔位清单 as CSV (utf-8-sig so Excel opens it).

    ``group_by="op"`` (shift 47) reorders the rows by the hole-wall op tag -
    the CSV stays one flat filterable table, the 工序 column carries the
    group and no renumbers inside it. Shift 50 adds the opt-in
    ``subtotal=True``: one plain 小计 row after each group's data rows
    (same _tap_subtotal_row cells as the xlsx section rows) for the
    print-and-read drilling card - data-row numbering skips the subtotal
    rows, and the default stays off because the flat filterable table IS
    the CSV's reason to exist (the 49 班 trade-off, resolved as opt-in)."""
    if group_by == "op":
        groups = _group_dimension_rows(rows, "op")
    else:
        groups = [("", rows)]
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(_TAP_MAP_HEADER)
        i = 0
        for key, grp in groups:
            for t in grp:
                i += 1
                writer.writerow(_tap_row_values(i, t))
            if subtotal and group_by == "op":
                writer.writerow(_tap_subtotal_row(key, grp))
    msg = "exported %d tapped-hole row(s) to %s; %s%s" % (
        len(rows), out_abs, _tap_map_summary(rows),
        _tap_group_message(rows, group_by))
    if subtotal and group_by == "op":
        msg += "; 小计 row after each group (count + spec mix)"
    return msg


def _tap_subtotal_row(key: str, grp: list[dict[str, Any]]) -> list[object]:
    """One 攻丝孔位 xlsx subtotal row after a group's data rows (shift 49).

    no=小计, 规格代号="N 孔: M20_X_2.5 x2 / M6_X_1 x1" (per-callout
    distribution), 工序=the group key - the per-op drilling card reads the
    hole count and the spec mix without counting rows. Plain styling (the
    bold section row above stays the only structural row); the CSV stays
    one flat filterable table, so subtotals are xlsx-only."""
    counts: dict[str, int] = {}
    for t in grp:
        c = str(t.get("callout", "") or "").strip() or "(无规格)"
        counts[c] = counts.get(c, 0) + 1
    dist = " / ".join("%s x%d" % (c, n) for c, n in sorted(counts.items()))
    row: list[object] = [""] * len(_TAP_MAP_HEADER)
    row[0] = "小计"
    row[3] = "%d 孔: %s" % (len(grp), dist)
    row[15] = "op=%s" % (key if key else "unassigned")
    return row


def _write_tap_xlsx(path: str, rows: list[dict[str, Any]],
                    group_by: str = "") -> str:
    """Write the 攻丝孔位清单 as a real .xlsx via the shared writer - one
    flat frozen-header sheet 攻丝孔位, same columns as the CSV.

    With ``group_by="op"`` (shift 47) one bold section row per 工序 group
    instead - the per-op drilling card, unassigned rows last (孔匹配=否 rows
    have no wall to carry a tag, so they always land there). Shift 49 adds
    a plain 小计 row after each group's data rows (hole count + per-callout
    spec mix in 规格代号) so the card is readable without counting."""
    subtotal_note = ""
    if group_by == "op":
        out_rows: list[list[object]] = []
        bold_rows: set[int] = set()
        for key, grp in _group_dimension_rows(rows, "op"):
            label = "op=%s - %d row(s)" % (key if key else "unassigned",
                                           len(grp))
            bold_rows.add(len(out_rows))
            out_rows.append([label])
            out_rows.extend(
                _tap_row_values(i, t) for i, t in enumerate(grp, start=1))
            out_rows.append(_tap_subtotal_row(key, grp))
        out_abs = _write_table_xlsx(
            path, "攻丝孔位", _TAP_MAP_HEADER, out_rows,
            widths=_TAP_MAP_WIDTHS, freeze_header=False, bold_rows=bold_rows,
        )
        subtotal_note = "; 小计 row after each group (count + spec mix)"
    else:
        out_abs = _write_table_xlsx(
            path, "攻丝孔位", _TAP_MAP_HEADER,
            [_tap_row_values(i, t) for i, t in enumerate(rows, start=1)],
            widths=_TAP_MAP_WIDTHS,
        )
    return "exported %d tapped-hole row(s) to %s (xlsx); %s%s%s" % (
        len(rows), out_abs, _tap_map_summary(rows),
        _tap_group_message(rows, group_by), subtotal_note)


async def _build_tap_rows(call, base_dir: str = "") -> dict[str, Any]:
    """Shared data path of nx_list_tap_holes / nx_export_tap_hole_map:
    thread scan + table join + hole-wall index + internal-row join.

    A missing thread table downgrades to all-unmatched (the scan is the
    primary job, shift-45 semantics); a failed per-body wall scan is caught
    in _scan_hole_walls and named in the message."""
    scan = await _scan_model_threads(call)
    joined_rows = scan["rows"]
    note = ""
    try:
        tables = _load_thread_tables(base_dir or None)
        joined_rows, _unmatched = _join_thread_rows(joined_rows, tables)
    except NXToolError as error:
        joined_rows = _join_thread_rows(joined_rows, {})[0]
        note = "thread table unavailable (%s: %s)" % (
            error.code, error.message)
    internal = [t for t in joined_rows if t.get("internal")]
    external = len(joined_rows) - len(internal)
    hole_index, bodies_scanned, failed = await _scan_hole_walls(call)
    rows = [_join_tap_row(t, hole_index) for t in internal]
    unmatched_table = sum(1 for t in rows if not t.get("matched"))
    unmatched_hole = sum(1 for t in rows if not t.get("hole_matched"))
    message = "%s; internal %d / external %d (external rows stay in the " \
        "thread list); hole walls from %d registered body(ies)" % (
            scan["message"], len(internal), external, bodies_scanned)
    if failed:
        message += "; wall scan FAILED on %s" % ", ".join(failed)
    if note:
        message += "; %s" % note
    return {
        "rows": rows,
        "features_scanned": scan["features_scanned"],
        "internal": len(internal),
        "external": external,
        "unmatched_table": unmatched_table,
        "unmatched_hole": unmatched_hole,
        "bodies_scanned": bodies_scanned,
        "message": message,
    }


# ---- 下料规格清单 (nx_export_stock_list, 2026-11-19 shift 44) ---------------
#
# Read-only blank-stock planning (下料规格/材料定额): per registered solid
# body derive the blank spec ANALYTICALLY from nx_list_body_bboxes data and
# write the quota table - the model is never mutated (nx_create_stock is
# the sibling that actually CREATES the blank body). Sizing mirrors
# create_stock exactly: allowance adds 2×allow to every non-explicit
# dimension (default allow=2.0), cyl length = axis extent + 2×axial, and
# the utilization figure is part_volume / stock_volume.

# GB/T 702-2017 常用热轧圆钢直径系列 (mm) - the snap reference for 棒料
# blanks. Closest-listed >= required wins; the standard text wins over this
# list (approximate transcription), standard=False / explicit sizing
# bypasses it.
_GB_ROUND_BAR_SERIES = (
    5.5, 6, 6.5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
    22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 38, 40, 42,
    45, 48, 50, 53, 55, 56, 58, 60, 63, 65, 68, 70, 72, 75, 78, 80, 82, 85,
    88, 90, 92, 95, 98, 100, 105, 110, 115, 120, 125, 130, 135, 140, 145,
    150, 155, 160, 165, 170, 175, 180, 185, 190, 195, 200, 210, 220, 230,
    240, 250,
)
_AXIS_INDEX = {"x": 0, "y": 1, "z": 2}
_STOCK_TYPES = ("auto", "box", "cyl")


def _snap_round_bar(dia: float) -> float | None:
    """Smallest GB/T 702 series diameter >= dia; None when dia exceeds it."""
    for s in _GB_ROUND_BAR_SERIES:
        if s + 1e-9 >= dia:
            return float(s)
    return None


def _choose_stock_axis(dims: list[float], axis: str) -> str:
    """Stock axis pick, mirroring nx_create_stock auto: the longest bbox
    dimension, ties prefer z (turning axis) then x. Explicit axis= wins."""
    a = str(axis or "").strip().lower()
    if a:
        if a not in _AXIS_INDEX:
            raise NXToolError(
                "NX_BAD_TOOL_PARAMS",
                "axis must be one of x/y/z, got %r" % axis)
        return a
    ex, ey, ez = dims
    m = max(ex, ey, ez)
    if ez >= m - 1e-9:
        return "z"
    if ex >= m - 1e-9:
        return "x"
    return "y"


def _stock_spec(
    bbox_min: list[float],
    bbox_max: list[float],
    volume_mm3: float,
    cylinders: list[dict[str, Any]],
    stock_type: str,
    axis: str,
    allow: float,
    standard: bool,
) -> dict[str, Any]:
    """Derive one body's blank spec from its bbox + analytic cylinders.

    Mirrors nx_create_stock sizing: cyl dia covers the section bbox
    diagonal + 2×radial (auto), unless parallel analytic cylinders give the
    true outer diameter (2×max radius, the coaxial-turning case the
    diagonal over-covers - create_stock's own doc calls the diagonal
    "square-section safe, round shafts conservative"); cyl length = axis
    extent + 2×axial; box adds 2×allow to all three sides. stock_type=auto
    picks cyl only when a parallel analytic cylinder survives the
    plausibility guard (2×max_r must fit the section bbox), else box.
    Returns StockListRow fields minus body_id."""
    dims = [bbox_max[i] - bbox_min[i] for i in range(3)]
    ax = _choose_stock_axis(dims, axis)
    ai = _AXIS_INDEX[ax]
    st = str(stock_type or "auto").strip().lower()
    if st not in _STOCK_TYPES:
        raise NXToolError(
            "NX_BAD_TOOL_PARAMS",
            "stock_type must be one of %s, got %r"
            % ("/".join(_STOCK_TYPES), stock_type))
    notes: list[str] = []
    u = [0.0, 0.0, 0.0]
    u[ai] = 1.0
    # analytic cylinders parallel (either way) to the stock axis
    max_r: float | None = None
    for cy in cylinders or []:
        a = [float(v) for v in cy.get("axis") or (0.0, 0.0, 0.0)]
        n = math.sqrt(sum(v * v for v in a))
        if n < 1e-12:
            continue
        a = [v / n for v in a]
        if abs(abs(sum(a[i] * u[i] for i in range(3))) - 1.0) > 1e-6:
            continue
        r = float(cy.get("radius") or 0.0)
        max_r = r if max_r is None else max(max_r, r)
    coaxial_ok = max_r is not None
    if st == "auto":
        st = "cyl" if coaxial_ok else "box"
    if st == "cyl":
        section = [dims[i] for i in range(3) if i != ai]
        if coaxial_ok:
            od = 2.0 * max_r
            notes.append("OD=2x max coaxial cylinder Ø%g" % (od,))
            # plausibility guard: the round section must fit the bbox
            if min(section) + 1e-6 < od:
                od = math.hypot(section[0], section[1])
                notes.append("cylinder Ø%g exceeds section bbox - fell back "
                             "to diagonal cover" % (2.0 * (max_r or 0.0),))
        else:
            od = math.hypot(section[0], section[1])
            notes.append("OD covers bbox diagonal %.3g (create_stock auto "
                         "convention)" % od)
        dia = od + 2.0 * allow
        notes.append("dia=OD+2x%g" % allow)
        if standard:
            s = _snap_round_bar(dia)
            if s is not None:
                if s > dia + 1e-9:
                    notes.append("snapped up to GB/T 702 series %g" % s)
                dia = s
        length = dims[ai] + 2.0 * allow
        spec = "Ø%g×%g 棒料 (轴 %s)" % (
            round(dia, 3), round(length, 3), ax)
        stock_vol = math.pi * (dia / 2.0) ** 2 * length
        return {
            "stock_type": "cyl", "axis": ax,
            "dia_mm": round(dia, 3), "len_mm": round(length, 3),
            "box_L_mm": 0.0, "box_W_mm": 0.0, "box_H_mm": 0.0,
            "spec": spec, "stock_volume_mm3": stock_vol,
            "note": "; ".join(notes),
        }
    L = dims[0] + 2.0 * allow
    W = dims[1] + 2.0 * allow
    H = dims[2] + 2.0 * allow
    notes.append("box = bbox + 2x%g per side (create_stock convention)" % allow)
    spec = "%g×%g×%g 方料" % (round(L, 3), round(W, 3), round(H, 3))
    return {
        "stock_type": "box", "axis": "",
        "dia_mm": 0.0, "len_mm": 0.0,
        "box_L_mm": round(L, 3), "box_W_mm": round(W, 3),
        "box_H_mm": round(H, 3),
        "spec": spec, "stock_volume_mm3": L * W * H,
        "note": "; ".join(notes),
    }


def _export_stock_list(
    path: str,
    rows: list[StockListRow],
    fmt: str,
) -> tuple[str, list[str]]:
    """Write the 下料清单 as text/csv/xlsx; return (message, warnings)."""
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    header = ["体", "材料", "毛坯形式", "规格", "轴向", "毛坯体积mm³",
              "零件体积mm³", "利用率%", "毛坯质量kg", "备注"]
    values: list[list[object]] = []
    total_mass = 0.0
    for r in rows:
        values.append([
            r.body_id, r.material, r.stock_type, r.spec, r.axis,
            round(r.stock_volume_mm3, 2), round(r.part_volume_mm3, 2),
            round(r.utilization_pct, 1), round(r.stock_mass_kg, 3),
            r.note,
        ])
        total_mass += r.stock_mass_kg
    if fmt == "csv":
        with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(values)
    elif fmt == "xlsx":
        _write_table_xlsx(out_abs, "下料清单", header, values,
                          widths=[10, 12, 10, 22, 6, 16, 16, 10, 12, 44])
    else:
        with open(out_abs, "w", encoding="utf-8") as fh:
            fh.write("\t".join(header) + "\n")
            for v in values:
                fh.write("\t".join(str(x) for x in v) + "\n")
    util_avg = (sum(r.utilization_pct for r in rows) / len(rows)) if rows else 0.0
    message = ("planned %d blank(s) to %s (%s); avg utilization %.1f%%, "
               "total blank mass %.3f kg"
               % (len(rows), out_abs, fmt, util_avg, total_mass))
    return message, []


# ---- 分件材质密度 (装配下料材料定额, shift 47) -----------------------------
#
# Procurement-grade material → density reference (g/cm³, handbook
# approximations - the spec-sheet figure wins on dispute; every applied
# value is echoed in the row's 备注 so the number is never opaque).
# Keyed by the normalized (upper-case, whitespace-stripped) grade name;
# _material_density matches EXACT first, then longest-key prefix ("45钢"
# → "45", "6061-T6" → "6061", "Q235-B" → "Q235"), then longest-key
# containment ("不锈钢304" → "304"), then the generic family prefixes.
# Unknown grades return None and the caller falls back to the density=
# parameter - never guessed.

# density (g/cm³) per GB grade family; keep a grade OUT of the table when
# unsure - the explicit default fallback beats a wrong mapping
_MATERIAL_DENSITY: dict[str, float] = {
    # 碳钢/合金钢（GB/T 699/1591/3077，统一 7.85）
    "Q195": 7.85, "Q235": 7.85, "Q255": 7.85, "Q275": 7.85,
    "Q345": 7.85, "Q355": 7.85, "A3": 7.85,
    "08": 7.85, "08F": 7.85, "10": 7.85, "15": 7.85, "20": 7.85,
    "25": 7.85, "30": 7.85, "35": 7.85, "40": 7.85, "45": 7.85,
    "50": 7.85, "55": 7.85, "60": 7.85, "65": 7.85, "70": 7.85,
    "15MN": 7.85, "16MN": 7.85, "20CR": 7.85, "20CRMNTI": 7.85,
    "40CR": 7.85, "35CRMO": 7.85, "42CRMO": 7.85, "38CRMNAL": 7.85,
    "60SI2MN": 7.85, "65MN": 7.85, "GCR15": 7.81,
    "T8": 7.85, "T10": 7.85, "T12": 7.85, "H13": 7.8,
    "钢": 7.85, "碳钢": 7.85, "合金钢": 7.85, "STEEL": 7.85,
    # 不锈钢（奥氏体 7.93/7.98、马氏体 7.75、铁素体 7.7、沉淀硬化 7.8）
    "304": 7.93, "06CR19NI10": 7.93, "0CR18NI9": 7.93, "SUS304": 7.93,
    "301": 7.93,
    "316": 7.98, "316L": 7.98, "06CR17NI12MO2": 7.98,
    "321": 7.9, "1CR18NI9TI": 7.9, "0CR18NI10TI": 7.9,
    "410": 7.75, "1CR13": 7.75, "420": 7.75, "2CR13": 7.75, "3CR13": 7.75,
    "430": 7.7, "1CR17": 7.7,
    "17-4PH": 7.8, "0CR17NI4CU4NB": 7.8,
    "不锈钢": 7.9, "STAINLESS": 7.9,
    # 铸铁（灰 7.2、球墨 7.3）
    "HT150": 7.2, "HT200": 7.2, "HT250": 7.2, "HT300": 7.2, "HT350": 7.2,
    "QT400": 7.3, "QT450": 7.3, "QT500": 7.3, "QT600": 7.3,
    "QT700": 7.3, "QT800": 7.3,
    "灰铸铁": 7.2, "球墨铸铁": 7.3, "铸铁": 7.2,
    # 铝及铝合金（1xxx 2.71、5xxx 2.68、2xxx 2.78、7xxx 2.81、6xxx 2.70）
    "1060": 2.71, "1050": 2.71, "1070": 2.71, "1100": 2.71, "纯铝": 2.71,
    "3A21": 2.73, "LF21": 2.73, "3003": 2.73,
    "5A02": 2.68, "5052": 2.68, "5A06": 2.68, "5083": 2.66, "5754": 2.68,
    "2A12": 2.78, "LY12": 2.78, "2024": 2.78, "2A11": 2.79, "LY11": 2.79,
    "7A04": 2.82, "LC4": 2.82, "7A09": 2.82, "7075": 2.81,
    "6061": 2.70, "6063": 2.70, "6082": 2.70, "6060": 2.70, "6A02": 2.70,
    "ZL101": 2.68, "ZL101A": 2.68, "ZL104": 2.65, "ZL105": 2.68,
    "铸铝": 2.68,
    "铝": 2.70, "AL": 2.70, "ALUMINUM": 2.70,
    # 铜及铜合金（紫铜 8.9、黄铜 8.5、锡/铍青铜）
    "T2": 8.9, "T3": 8.9, "TU1": 8.9, "TU2": 8.9, "C1100": 8.9,
    "紫铜": 8.9, "纯铜": 8.9, "铜": 8.9, "COPPER": 8.9,
    "H59": 8.5, "H62": 8.5, "H65": 8.5, "H68": 8.5, "H70": 8.5,
    "H80": 8.5, "H90": 8.5, "H96": 8.5, "HPB59-1": 8.5,
    "黄铜": 8.5, "BRASS": 8.5,
    "QSN6.5-0.1": 8.8, "QSN4-3": 8.8, "锡青铜": 8.8, "青铜": 8.8,
    "QBE2": 8.3, "铍青铜": 8.3,
    # 钛/镁
    "TA1": 4.51, "TA2": 4.51, "TC1": 4.55, "TC4": 4.43,
    "钛": 4.5, "钛合金": 4.5,
    "AZ31": 1.77, "AZ91": 1.82, "AZ91D": 1.82, "MB2": 1.78,
    "镁": 1.8, "镁合金": 1.8,
    # 常用非金属（工艺夹具/垫片常用）
    "PA": 1.15, "PA6": 1.15, "PA66": 1.15, "PA12": 1.02, "尼龙": 1.15,
    "POM": 1.41, "聚甲醛": 1.41,
    "ABS": 1.05, "PC": 1.2, "聚碳酸酯": 1.2,
    "PMMA": 1.19, "亚克力": 1.19, "有机玻璃": 1.19,
    "PTFE": 2.2, "聚四氟乙烯": 2.2, "四氟": 2.2,
    "PVC": 1.4, "PP": 0.91, "聚丙烯": 0.91,
    "PE": 0.95, "聚乙烯": 0.95, "PET": 1.38,
    "PEEK": 1.3, "PPS": 1.35, "聚氨酯": 1.2,
}
# generic family prefixes tried last (grade not in the table but the
# family is unambiguous: HT* gray iron, QT* ductile iron, ZL* cast al)
_MATERIAL_PREFIX_DENSITY: tuple[tuple[str, float], ...] = (
    ("HT", 7.2), ("QT", 7.3), ("ZL", 2.68),
)
# normalized key set (upper, all whitespace stripped) precomputed once -
# keys are authored normalized, this just guards future edits
_MATERIAL_DENSITY_NORM: dict[str, float] = {
    "".join(k.split()).upper(): v for k, v in _MATERIAL_DENSITY.items()
}


def _material_density(mat: str) -> float | None:
    """One material grade's density (g/cm³) from the reference table;
    None when the grade is unknown (caller falls back to density=).

    Matching: exact → longest-key hit (prefix for any key, containment
    only for keys ≥3 chars - "不锈钢304" resolves to the more specific
    304, "45钢" prefixes 45, but "ZAlSi9…" does NOT contain-match the
    2-char alias AL) → generic family prefix; the query is normalized
    (upper, all whitespace stripped) so "45 钢" and "6061 -T6" match too."""
    m = "".join(str(mat).split()).upper()
    if not m:
        return None
    if m in _MATERIAL_DENSITY_NORM:
        return _MATERIAL_DENSITY_NORM[m]
    for k in sorted(_MATERIAL_DENSITY_NORM, key=len, reverse=True):
        if m.startswith(k) or (len(k) >= 3 and k in m):
            return _MATERIAL_DENSITY_NORM[k]
    for prefix, d in _MATERIAL_PREFIX_DENSITY:
        if m.startswith(prefix):
            return d
    return None


def _part_material(attrs: dict[str, str]) -> str:
    """The part's material attribute value ("" when absent), reusing the
    BOM's _pick_attr spelling set (NX renames a user MATERIAL attribute to
    NX_Material on save)."""
    return _pick_attr(
        attrs or {},
        ("MATERIAL", "NX_MATERIAL", "材料", "MATERIAL_SPEC", "材质"),
    )


# ---- 装配下料清单 (nx_export_assembly_stock_list, 2026-11-19 shift 46) ------
#
# Assembly rollup of the shift-44 per-part stock plan: one row per DISTINCT
# prototype part × solid body, spec derived by the SAME _stock_spec rules
# (blank sizing is placement-independent - scanned in prototype space by
# nx_list_assembly_stock), quantity multiplied into 合计毛坯质量kg - the
# procurement figure for the whole machine. body_count=0 prototypes (not
# loaded / featureless) export as empty-spec rows with the note so the
# sheet never silently drops a part.
# shift 47: the prototype's 材料 attribute (attrs, the BOM column) picks
# the density per part from the _MATERIAL_DENSITY reference when it maps;
# unmapped / absent materials keep the density= parameter, and the note
# records which value was applied.

_ASM_STOCK_HEADER = [
    "零件", "路径", "数量", "体", "材料", "毛坯形式", "规格", "轴向",
    "毛坯体积mm³", "零件体积mm³", "利用率%", "单件毛坯质量kg",
    "合计毛坯质量kg", "备注",
]
_ASM_STOCK_WIDTHS = [16, 30, 6, 6, 12, 10, 22, 6, 16, 16, 10, 14, 14, 40]


def _asm_stock_row_values(r: dict[str, Any]) -> list[object]:
    """One 装配下料清单 row (CSV and xlsx share the exact column set).

    体 is the body ORDINAL inside the prototype part (0-based, one row per
    body); a body_count=0 prototype keeps an empty cell - there is no body
    to number."""
    return [
        os.path.basename(str(r.get("part", ""))),
        str(r.get("part", "")),
        int(r.get("qty", 0) or 0),
        (int(r["body_no"]) if r.get("body_no", "") != "" else ""),
        str(r.get("material", "") or ""),
        str(r.get("stock_type", "") or ""),
        str(r.get("spec", "") or ""),
        str(r.get("axis", "") or ""),
        r.get("volume_mm3", 0.0),
        r.get("part_volume_mm3", 0.0),
        r.get("utilization_pct", 0.0),
        r.get("mass_one_kg", 0.0),
        r.get("mass_total_kg", 0.0),
        str(r.get("note", "") or ""),
    ]


def _export_asm_stock_csv(path: str, rows: list[dict[str, Any]]) -> str:
    """Write the 装配下料清单 as CSV (utf-8-sig so Excel opens it)."""
    out_abs = os.path.abspath(path)
    outdir = os.path.dirname(out_abs)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(out_abs, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(_ASM_STOCK_HEADER)
        for r in rows:
            writer.writerow(_asm_stock_row_values(r))
    total = sum(float(r.get("mass_total_kg", 0.0) or 0.0) for r in rows)
    return ("exported %d assembly stock row(s) to %s; total blank mass %.3f kg"
            % (len(rows), out_abs, total))


def _export_asm_stock_xlsx(path: str, rows: list[dict[str, Any]]) -> str:
    """Write the 装配下料清单 as a real .xlsx via the shared writer - one
    flat frozen-header sheet 装配下料清单, same columns as the CSV."""
    out_abs = _write_table_xlsx(
        path, "装配下料清单", _ASM_STOCK_HEADER,
        [_asm_stock_row_values(r) for r in rows],
        widths=_ASM_STOCK_WIDTHS,
    )
    total = sum(float(r.get("mass_total_kg", 0.0) or 0.0) for r in rows)
    return ("exported %d assembly stock row(s) to %s (xlsx); total blank "
            "mass %.3f kg" % (len(rows), out_abs, total))


CERTIFIED_TOOL_NAMES = {
    "nx_status",
    "nx_create_part",
    "nx_open_part",
    "nx_save_part",
    "nx_close_part",
    "nx_export_step",
    "nx_list_sketches",
    "nx_list_bodies",
    "nx_list_features",
    "nx_list_edges",
    "nx_list_faces",
    "nx_create_sketch",
    "nx_sketch_line",
    "nx_sketch_rectangle",
    "nx_sketch_circle",
    "nx_sketch_arc",
    "nx_finish_sketch",
    "nx_extrude",
    "nx_hole",
    "nx_counterbore_hole",
    "nx_countersink_hole",
    "nx_shell",
    "nx_edge_blend",
    "nx_chamfer",
    "nx_unite",
    "nx_subtract",
    "nx_trim_body",
    "nx_split_body",
    "nx_create_slot",
    "nx_create_hole_table",
    "nx_draw_thread",
    # 模型侧符号螺纹（43 班破译：type16 解析圆柱宿主 + callout 精确命中
    # NX 螺纹表 + UF 常量语义；native P/Invoke 路线，ask 回读自校验）
    "nx_create_symb_thread",
    # NX 螺纹表 callout 清单（44 班：解析 UGII_BASE_DIR/ugii/thd_*.dat，
    # form=即表段名；零 NX 流量纯 Python——callout 合法值可编程枚举，
    # 配套 docs/螺纹表callout清单.md）
    "nx_list_thread_callouts",
    # 螺纹规格反向查询（51 班：按公称大径[+螺距]跨全族反查拼写与表值，
    # 同一数据源零 NX 流量——工艺员问"M30×1.5"不是"Metric 族成员"）
    "nx_query_thread_callouts",
    # 模型侧螺纹清单（45 班：C# nx_list_threads 对每个特征 ask
    # UF_MODL_ask_symb_thread_parms——43 班 ask-back 路线的扫描面；Python
    # 侧按 (form, callout) 精确联接 44 班螺纹表出攻丝底孔/杆径，未命中
    # 保留并点名不静默丢）
    "nx_list_threads",
    # 螺纹加工清单导出（45 班：nx_list_threads 数据 + 螺纹清单 csv/xlsx——
    # 类型/规格/攻丝底孔/杆径/旋向/线数，工艺攻丝前钻孔与刀具准备清单）
    "nx_export_thread_list",
    # 攻丝孔位联动（46 班：45 班候选"螺纹清单挂 nx_list_holes 联动"——
    # 内螺纹行按 (body_id, face_index) 精确联接孔壁扫描行出 X/Y/Z/孔径/
    # 孔深，攻丝底孔+孔位一张表；孔匹配/表匹配双列，未命中保留点名）
    "nx_list_tap_holes",
    "nx_export_tap_hole_map",
    # 下料规格/材料定额清单（44 班：nx_list_body_bboxes 只读数据 + 纯 Python
    # 解析出每体毛坯规格/利用率/毛坯质量——与 nx_create_stock 落体互补，
    # 规划不落模型；棒料自动径=平行解析圆柱 2xmax(r)，标准系列圆整）
    "nx_list_body_bboxes",
    "nx_export_stock_list",
    # 装配下料清单（46 班：C# nx_list_assembly_stock 逐 distinct 原型件
    # 原型空间扫描（放置无关，qty 由装配树累计）+ 纯 Python 复用 44 班
    # _stock_spec × qty 出整机材料定额——采购口径）
    "nx_list_assembly_stock",
    "nx_export_assembly_stock_list",
    "nx_list_feature_exps",
    "nx_set_feature_exp",
    "nx_create_sweep",
    "nx_create_loft",
    "nx_revolve",
    "nx_mirror",
    "nx_linear_pattern",
    "nx_circular_pattern",
    "nx_undo",
    "nx_fit_view",
    "nx_release",
    # drafting (2D drawing) - backed by the C# Loader on NX 12
    "nx_create_drawing_sheet",
    "nx_create_projected_view",
    "nx_create_detail_view",
    "nx_list_drawing_sheets",
    "nx_list_drafting_views",
    "nx_update_views",
    "nx_create_dimension",
    "nx_create_angle_dimension",
    "nx_list_dimensions",
    "nx_list_annotations",
    "nx_create_note",
    "nx_create_diameter_dimension",
    # 圆柱式直径标注（截面图 GB/ISO 画法：两素线线性间距 + Ø 前缀）
    "nx_create_cylindrical_dimension",
    # 视图直线曲线清单（上面 lines= 的寻址空间 + 自动配对拒绝时的调试面）
    "nx_list_view_curves",
    # 配合公差查询（GB/T 1800.1 内嵌参考表，纯 Python 零 NX 流量）
    "nx_query_fit_tolerance",
    # 平键键槽查询（GB/T 1095-2003/1096-2003 内嵌参考表，槽宽公差带由
    # GB/T 1800 在键宽处推导——54 班，纯 Python 零 NX 流量）
    "nx_query_keyway",
    # 中心孔查询（GB/T 145-2001 内嵌参考表 A/B/C/R 四型，GB/T 4459.5
    # 标注对——55 班，纯 Python 零 NX 流量）
    "nx_query_center_hole",
    # 砂轮越程槽查询（GB/T 6403.5-2008 内嵌参考表五张，图1 a~f 六型式
    # ——56 班，轴工艺结构查询套装收口件，纯 Python 零 NX 流量）
    "nx_query_relief_groove",
    # 半圆键（月牙键）键槽查询（GB/T 1098-2003/1099.1-2003 内嵌参考表
    # 16 行——56 班，键槽查询姊妹面，纯 Python 零 NX 流量）
    "nx_query_woodruff",
    # 螺纹收尾/肩距/退刀槽查询（GB/T 3-1997 内嵌参考表四张——57 班，
    # 越程槽姊妹件/车螺纹工序查询面，纯 Python 零 NX 流量）
    "nx_query_thread_undercut",
    # 矩形花键尺寸系列查询（GB/T 1144-2001 内嵌轻/中系列 15+20 行——
    # 57 班之二，v1 尺寸系列面/公差带单源不硬造，纯 Python 零 NX 流量）
    "nx_query_spline",
    # 一般公差查询（GB/T 1804-2000 内嵌表1线性/表2倒圆倒角/表3角度
    # ——58 班，未注公差查询面（与 fit_tolerance 注出公差面互补），
    # 纯 Python 零 NX 流量）
    "nx_query_general_tolerance",
    # 未注形位公差查询（GB/T 1184-1996 内嵌表1直线度平面度/表2垂直
    # 度/表3对称度/表4圆跳动——59 班，general_tolerance 的形位姊妹
    # 面（GB/T 1804 管未注尺寸公差、GB/T 1184 管未注形位公差，图样
    # 标注成对出现），纯 Python 零 NX 流量）
    "nx_query_geo_tolerance",
    # 圆柱头用沉孔查询（GB/T 152.3-1988 内嵌表1 GB70 内六角 16 规格
    # +表2 GB65/6190/6191 9 规格——59 班之二，钻/锪工序查询面
    # （openstd 官方确认现行；152.2 现行为 2014 版留 v2），纯
    # Python 零 NX 流量）
    "nx_query_counterbore",
    # 沉头螺钉用沉孔查询（GB/T 152.2-2014 官方原件内嵌表1 11 行，
    # dh/Dc 双列 min~max+t≈，M/ST 同行共用——60 班，90° 锥口钻/锪
    # 查询面，纯 Python 零 NX 流量）
    "nx_query_countersink",
    # 沉头木螺钉用沉孔查询（GB/T 152.5-2014 官方原件内嵌表1 13 行，
    # d1/Dc 双列 min~max+t≈——62 班沉孔家族最后一块，152.2-2014
    # 前言分出的木螺钉件，纯 Python 零 NX 流量）
    "nx_query_wood_screw_countersink",
    # 六角头螺栓和六角螺母用沉孔查询（GB/T 152.4-1988 内嵌 28 规格
    # d2(H15)/d3/d1(H13)——60 班，锪平+过孔查询面，openstd 确认
    # 88 现行，双转录+三重结构恒等式仲裁，纯 Python 零 NX 流量）
    "nx_query_spotface",
    # 通孔查询（GB/T 5277-1985 内嵌 51 规格三档装配 H12/H13/H14——
    # 60 班，过孔钻头选择面（152 系列各 d1 列的地基），纯 Python
    # 零 NX 流量）
    "nx_query_clearance_hole",
    # 攻丝前钻孔用麻花钻查询（GB/T 20330-2006 内嵌表1 粗牙 37 行+
    # 表2 细牙 91 行，5H/6H/7H 小径带+推荐钻径——61 班，攻丝底孔
    # 查询面（nx_list_threads tap_drill 的国标对账面），纯 Python
    # 零 NX 流量）
    "nx_query_tap_drill",
    # 铆钉用通孔查询（GB/T 152.1-1988 内嵌精装配 19 行+粗装配 11 行
    # ——63 班，铆接钉孔钻头选择面（152 系列五件收口，openstd 官方
    # 确认现行；仅精/粗两档无中等装配——medium 显式拒绝防串档），
    # 纯 Python 零 NX 流量）
    "nx_query_rivet_hole",
    # 中心钻查询（GB/T 6078 内嵌 A 型 14 行+B 型 11 行+R 型 11 行
    # ——64 班，打中心孔工序的选刀面（nx_query_center_hole 的刀具
    # 侧姊妹件；现行版 6078-2016 采标版权墙不可公开核读，数值按
    # 1998 三部分官方原件钉死+DIN 333/哈量/TITEX 连续性证据链），
    # 纯 Python 零 NX 流量）
    "nx_query_center_drill",
    # 材料牌号查询（GB/T 699-2015 内嵌表1 28 牌号化学成分+表2 28 行
    # 力学性能——65 班，材料面第一个查询工具（此前材料侧只有下料清单
    # 的材质密度映射，无牌号查询面）：'45 钢调质规范多少、交货/调质
    # 硬度多少、成分对不对？'。现行版官方扫描双份对读+机器对账
    # （finesz 表1+jlcfa 1999 连续性+1999 原件表3，647 checks），纯
    # Python 零 NX 流量）
    "nx_query_material",
    # 合金结构钢查询（GB/T 3077-2015 内嵌表1 86 基础牌号化学成分+表2 三档
    # 质量等级限值+表3 力学性能 89 行——66 班，合金钢查询面（65 班 699
    # nx_query_material 的合金姊妹件）：'40Cr 调质保多少？42CrMo 淬回火
    # 规范？20CrMnTi 心部强度？A/E 级 P/S 多少？'。官方扫描逐页目检+三源
    # 机器对账（材数库 103 页独立转录+jlcfa 1999 连续性，11 处版本变化
    # 钉住），纯 Python 零 NX 流量）
    "nx_query_alloy_material",
    # 硬度及强度换算查询（GB/T 1172-1999 内嵌表1 碳钢及合金钢 97 行
    # HRC 20~68×硬度 8 列+σb 9 族列 + 表2 低碳钢 81 行 HRB 60~100——
    # 67 班，热处理/检验工序卡第一查询面（材料面管"这牌号该多硬"，
    # 本工具管"测出来这个值折算是什么"）：'图纸标 220~250HB 车间该打
    # 多少 HRC？HRC 45.5 折 HV/σb 多少？'。openstd 确认 1999 现行
    # （摘要讹传的 2017 不存在），三源 2297 格对账 5 处工件 2:1+单调
    # 性裁决（work_evidence/gbt1172/），吸附印出值绝不插值，纯
    # Python 零 NX 流量）
    "nx_query_hardness_convert",
    # 表面粗糙度参数系列查询（68 班）：Ra/Rz/Rsm 第一系列+补充系列
    # /Rmr(c)/取样长度/截面高度百分数 + 表6/表7 取样长度对应，纯
    # Python 零 NX 流量，两份独立官方扫描逐格对账
    "nx_query_roughness",
    "nx_create_radius_dimension",
    "nx_delete_annotation",
    "nx_export_pdf",
    # 当前图形窗口截图（着色→截图入工序卡链路的出图一环；白底缺省，
    # 格式随扩展名 png/jpg/tiff/gif/bmp）
    "nx_export_image",
    # DXF/DWG：NX 内 Commit() 从不 spawn translator（实测），由 Python 侧
    # 进程外官方 translator 实现（loader_bridge._export_dwg_external）
    "nx_export_dwg",
    # IGES 导出（老 CAM/CMM 对接；DexManager.IgesCreator 路线，实体 only）
    "nx_export_iges",
    "nx_measure_distance",
    # 两直线边夹角（装夹/工序定位常用）
    "nx_measure_angle",
    # 质量属性查询（体积/表面积/重心/质量）——工艺材料定额/毛坯选用常用
    "nx_mass_properties",
    # 用户点选回流（读取图形区当前选择，用户点面→AI 拿到 body/face 索引）；
    # 常驻 Loader 反射路由，需 NX 在线（text-to-cad 选择回流思想的落地）
    "nx_get_selection",
    # 面溯源 made_by（face_index 与 nx_list_faces 同索引空间 → 特征名/类型；
    # 用户点选面后 AI 直接定位生成它的特征）
    "nx_face_provenance",
    # 显示着色（颜色索引/颜色名；体级/面级 before/after 回读自校验；
    # 工艺可视化：加工面/夹持面着色 + 截图入工序卡，与溯源/点选组合）
    "nx_set_color",
    # 图层管理（毛坯层/成品层显示切换：体挪层 SetLayerAllowHidden + 整层
    # 显示控制 UF_LAYER_set_status 1..4；无 SetWorkLayer 包装，工作层切换
    # 走 SetStatus 的 UF 语义；写工具 before/after 回读自校验）
    "nx_set_layer",
    "nx_list_layers",
    "nx_set_layer_status",
    # 基准面（装夹/对刀基准、划线基准；Part.Datums.CreateFixedDatumPlane
    # 直接工厂路，正交规范形内置构造；Origin/Normal 回读自校验）
    "nx_create_datum_plane",
    # 固定基准轴（两点 / 点+方向，找正/装夹基准——车削轴线、孔轴线）
    "nx_create_datum_axis",
    # 工作坐标系（工序坐标系/对刀点：读、设、绝对<->WCS 点换算；车削/四轴
    # 工序找正常用。NXOpen Part.WCS 路线 + UF_CSYS_map_point（往返自校验）；
    # UF CSYS 包装已反射探针，Double[] 干净无 SymbThreadData 式 marshal 破损）
    "nx_get_wcs",
    "nx_set_wcs",
    "nx_map_point",
    # 简单剖视图（UFUN CreateSimpleSxview 路线，工艺图纸核心刚需）
    "nx_create_section_view",
    # 图纸原生曲线（UF_CURVE 直线/圆弧落激活图纸——工艺符号/夹紧示意/简图地基；
    # UFCurve Line/Arc 结构体带 MarshalAs，探针实证无 SymbThreadData 式破损）
    "nx_draw_line",
    "nx_draw_arc",
    "nx_delete_drawing_object",
    # 标注质量闭环（读回原点+精确文本包围盒 AskAnnotationTextBox+视图边界；
    # Python 侧重叠/出图框检测；nx_move_annotation 修正非关联标注——
    # "标注→读回→自检→修正"循环）
    "nx_read_annotations",
    "nx_read_view_borders",
    "nx_move_annotation",
    # 视图移动（布局修复闭环的视图侧执行器，2026-11-14 第二十五班）：
    # nx_read_view_borders 发现视图重叠/出图框 → nx_move_view 挪视图
    # → 复检清零 → nx_export_pdf；边框中心落位读回自校验
    "nx_move_view",
    "nx_check_drawing_layout",
    # 阶梯剖（向剖切线追加割段，NX 自动转折更新；多孔零件工艺图常用）
    "nx_add_section_segment",
    # 旋转剖/半剖（轮盘类零件工艺图核心；SectionViewBuilder.Revolved 路线——
    # UF 升级 Revolved 死锁已绕开，live 钉死腿点=父视图参考点相对坐标）
    "nx_create_revolved_section",
    # 辅助视图（ProjectedViewBuilder + HingeLine.Defined；face=斜面引用出铰链，
    # hinge=图纸方向；NX 压平铰链出展开向视图，斜面实形待 GUI journal——§5）
    "nx_create_auxiliary_view",
    # 删图纸视图（改图前必用）
    "nx_delete_view",
    # 装配树拍平 + BOM CSV 导出（工艺路线表基础）
    "nx_list_assembly",
    "nx_export_bom_csv",
    "nx_list_holes",
    "nx_export_hole_table_csv",
    # 尺寸检验清单导出（检验卡/质检用；29 班纯 Python 聚合
    # nx_list_dimensions 行 → utf-8-sig CSV；31 班 fmt=xlsx（stdlib
    # zipfile 手写 OOXML，零表格依赖）+ group_by=op 按工序分组——
    # 配 nx_set_attribute dim= 批量打工序标签）
    "nx_export_dimension_csv",
    # 图纸侧检验表（32 班纯 Python 组合：nx_list_dimensions + 三十班关键尺寸
    # 过滤 + 三十一班 op 分组 → 一枚 nx_create_table 出 ASCII 检验卡格；
    # CJK 名占位/净化透明计数，50 行上限宁报错不截断）
    "nx_create_inspection_table",
    # 毛坯生成（box/cyl 包络+余量+材料利用率，UF_MODL_create_block1/cylinder 路线；
    # 工艺材料定额/毛坯图第一步）
    "nx_create_stock",
    # 表格注解（UF_TABNOT 路线：孔表/工艺参数表/齿轮参数表上图纸；
    # 制图侧 HoleTableBuilder 受阻的替代呈现层，cells 行'|'列','）
    "nx_create_table",
    # 特征抑制/取消抑制（工序模型核心操作：抑制后道工序特征得中间工序件；
    # Feature.Suppress()/Unsuppress()，状态回读+计数验证，无效果显式报错）
    "nx_set_feature_suppressed",
    # 删除单个特征（AI 建模自修复：建错删除重做，不动无关工作；
    # UpdateManager.AddObjectsToDeleteList + DoUpdate，计数验证不静默）
    "nx_delete_feature",
    # 装配干涉/间隙检查（Assemblies.ClearanceAnalysisBuilder 路线，
    # Analysis > Assembly Clearance；bodies/组件/双集合三模式 + zone 软干涉）
    "nx_check_interference",
    # 另存工序件（BasePart.SaveAs，工作部件切到新文件；OP10/OP20 工序模型管理）
    "nx_save_part_as",
    "nx_create_explosion",
    "nx_explode_component",
    "nx_unexplode_component",
    "nx_list_explosions",
    "nx_refset_add_bodies",
    # 装配添加组件（工序装配/合件建模；装配工艺路线第一步）
    "nx_add_component",
    # 焊接符号（GB/T 324 焊缝标注，WeldCollection.CreateLineWeldBuilder 路线）
    "nx_create_weld_symbol",
    # NOTE: nx_create_symb_thread IS exposed since shift 43 (2026-11-19, see
    # above in this set) - the old "marshal broken / NOT exposed" note here
    # was stale after the 15-day wall was cracked.
    # 工序卡导出（OP<nn>_<字段> 属性模板 → 结构化工艺卡片，纯 Python 侧）
    "nx_export_process_card",
    # 工序汇总表（刀具/设备/工时聚合 → 调刀/排产清单，纯 Python 侧）
    "nx_export_process_summary",
    # 球标/ID 符号（装配工艺零件序号气泡，与 BOM 导出配套）
    "nx_create_id_symbol",
    # 基准符号（GD&T 基准字母框，GB/T 17851；与形状公差框格配套）
    "nx_create_datum_symbol",
    # 形位公差框（GD&T 特征控制框，GB/T 1182；与基准符号配套，工艺图刚需）
    "nx_create_gdt_frame",
    # 对称中心线（轴类零件轴线，SymmetricalCenterlineBuilder，管道实测通过）
    "nx_create_centerline",
    "nx_create_roughness",
    "nx_create_title_block",
    "nx_set_attribute",
    "nx_list_attributes",
    # 子件属性（BOM/明细表数据上游：属性写子件原型部件，list_assembly 直接可读；
    # CSV 批量导入 Excel 属性表——材料/图号从表格批量进装配，纯 Python 侧循环）
    "nx_set_component_attribute",
    "nx_import_attributes_csv",
    # 装配组件重定位（夹具/合件装配放置；平移+可选增量旋转，读回自校验）
    "nx_move_component",
    # 装配约束（组件定位闭环：fix/touch/distance/... 11 类；参考寻址
    # <组件>:f<i>/BODY_n:f<i>/PLANE_n/AXIS_n/裸组件(fix)；NX12 枚举是 Touch
    # 非 TouchAlign；求解状态非 Solved 即报错并回删；约束参考面清单配套）
    "nx_list_component_faces",
    "nx_list_component_edges",
    "nx_create_constraint",
    "nx_list_constraints",
    "nx_delete_constraint",
    # WAVE 链接 / 草图读取 / 尺寸改值（NX12 适配，2026-11 已在管道实测）
    "nx_create_wave_link",
    "nx_read_sketch",
    "nx_set_dimension_value",
    # 既有尺寸配合代号改型（27 班 create 侧 fit= 的编辑侧；jid/名称精确
    # 寻址 + 不破关联性，区别于 nx_set_dimension_value 的按值寻址+断联改值；
    # 复用 ApplyFitTolerance 双层字段，代码先验失败不动原尺寸）
    "nx_set_dimension_fit",
    # ---- 工序简图批量出图 (2026-11-18 shift 35) ----------------------------
    "nx_list_op_faces",
    "nx_export_op_images",
    # 孔壁自动 OP 打标（36 班：工序简图打标从手工 face= 地址进化为一条
    # 命令——扫孔→直径带过滤→复用 nx_set_attribute face 路由全有或全无）
    "nx_mark_holes_op",
    # NOTE: nx_create_sheet_border is implemented but NOT exposed. Commit() always
    # fails with "宽度必须大于零或小于水平或竖直区域大小..." (invalid zone width).
    # Likely cause: NXOpen.Diagramming is NX's *diagramming* (schematic) app, not
    # the drafting app, so it does not apply to drafting sheets. Zone sizes were
    # set (no warnings in log) and it still failed, so the route is wrong.
    # NOTE: nx_create_detail_view is implemented (UFDraw.AddDetailView route) but
    # NOT exposed yet: the view/boundary/label are created, but the enlarged
    # geometry does not render, and the pending refPt double[2] fix is unbuilt/
    # untested (deploy ran out of time 2026-11-04). See 受阻项调研档案
    # section 4 for the full matrix and the exact next steps. A tool that
    # silently produces an empty view is worse than no tool.
}


def create_certified_server(
    bridge: BridgeCaller,
    workspace: Workspace | None = None,
    *,
    enable_experimental: bool = False,
    enable_journal: bool = False,
) -> MCPServer:
    mcp = MCPServer(
        "nx-mcp",
        instructions="Certified Siemens NX tools for a local NX session.",
        version=__version__,
    )

    async def call(method: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            return await bridge.call(method, params)
        except NXToolError as error:
            raise MCPToolError(json.dumps(error.as_dict(), ensure_ascii=False)) from error

    def resolve_path(path: str) -> str:
        if workspace is None:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_WORKSPACE_NOT_CONFIGURED",
                        "NX_MCP_WORKSPACE must be configured before file operations are used.",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        try:
            return str(workspace.resolve(path))
        except WorkspaceViolation as error:
            tool_error = NXToolError("NX_PATH_OUTSIDE_WORKSPACE", str(error))
            raise MCPToolError(json.dumps(tool_error.as_dict(), ensure_ascii=False)) from error

    @mcp.tool()
    async def nx_status() -> StatusResult:
        """Report bridge, NX version, and active-part status."""
        return StatusResult(**await call("nx_status", {}))

    @mcp.tool()
    async def nx_create_part(path: str, units: Literal["mm", "inch"] = "mm") -> PartResult:
        """Create a part inside the configured workspace."""
        return PartResult(
            **await call("nx_create_part", {"path": resolve_path(path), "units": units})
        )

    @mcp.tool()
    async def nx_open_part(path: str) -> PartResult:
        """Open a part from the configured workspace."""
        return PartResult(**await call("nx_open_part", {"path": resolve_path(path)}))

    @mcp.tool()
    async def nx_save_part() -> OperationResult:
        """Save the active work part."""
        return OperationResult(**await call("nx_save_part", {}))

    @mcp.tool()
    async def nx_close_part(save: bool = True) -> OperationResult:
        """Close the active work part, optionally saving it first."""
        return OperationResult(**await call("nx_close_part", {"save": save}))

    @mcp.tool()
    async def nx_export_step(path: str) -> ExportResult:
        """Export the active work part as STEP inside the configured workspace."""
        return ExportResult(**await call("nx_export_step", {"path": resolve_path(path)}))

    @mcp.tool()
    async def nx_export_iges(path: str) -> ExportResult:
        """Export the active work part as IGES inside the configured workspace.

        Solids only; for legacy CAM/CMM systems that still require IGES -
        prefer nx_export_step (AP214) when the receiving system accepts it.
        The message reports the exported file size when the translator has
        finished in time."""
        return ExportResult(**await call("nx_export_iges", {"path": resolve_path(path)}))

    @mcp.tool()
    async def nx_list_sketches() -> ObjectListResult:
        """List sketches in the active work part."""
        return ObjectListResult(**await call("nx_list_sketches", {}))

    @mcp.tool()
    async def nx_list_bodies() -> ObjectListResult:
        """List bodies in the active work part."""
        return ObjectListResult(**await call("nx_list_bodies", {}))

    @mcp.tool()
    async def nx_list_features() -> ObjectListResult:
        """List features in the active work part."""
        return ObjectListResult(**await call("nx_list_features", {}))

    @mcp.tool()
    async def nx_list_edges(body_id: str) -> dict[str, Any]:
        """Inspect every edge of a body: index, curve type, endpoints, midpoint,
        length, bounding box, direction and adjacent face count. Read-only."""
        return await call("nx_list_edges", {"body_id": body_id})

    @mcp.tool()
    async def nx_list_faces(body_id: str) -> dict[str, Any]:
        """Inspect every face of a body: index, tag, face type, centroid, area,
        normal (planar only) and adjacent edge count. Read-only."""
        return await call("nx_list_faces", {"body_id": body_id})

    @mcp.tool()
    async def nx_create_sketch(
        plane: str = "XY", name: str | None = None
    ) -> ObjectResult:
        """Create and activate a sketch on a principal or datum plane.

        plane is "XY" / "XZ" / "YZ" (principal planes through the part
        origin) or a "PLANE_<n>" id returned by nx_create_datum_plane - the
        sketch then lives on that datum plane and its local (u,v) axes are
        the plane's own frame as echoed at creation; nx_extrude after
        nx_finish_sketch defaults along the plane's normal. Datum-plane
        sketches echo origin+normal in the message for placement checks."""
        key = _resolve_plane(plane)
        return ObjectResult(**await call("nx_create_sketch", {"plane": key, "name": name}))

    @mcp.tool()
    async def nx_sketch_line(sketch_id: str, start: Point2D, end: Point2D) -> ObjectResult:
        """Add a line to an explicit sketch reference."""
        return ObjectResult(
            **await call(
                "nx_sketch_line",
                {"sketch_id": sketch_id, "start": start.model_dump(), "end": end.model_dump()},
            )
        )

    @mcp.tool()
    async def nx_sketch_rectangle(
        sketch_id: str, corner1: Point2D, corner2: Point2D
    ) -> ObjectListResult:
        """Add a rectangle to an explicit sketch reference.

        corner1/corner2 are OPPOSITE CORNERS of the rectangle (any diagonal;
        the wire layer converts them to the loader's center+width/height
        form - 45 班修复: they used to pass through raw and the loader read
        them as cx/cy/w/h, silently drawing a misplaced rectangle for every
        doc-following caller). Direct-pipe callers keep the cx cy w h order.
        """
        return ObjectListResult(
            **await call(
                "nx_sketch_rectangle",
                {
                    "sketch_id": sketch_id,
                    "corner1": corner1.model_dump(),
                    "corner2": corner2.model_dump(),
                },
            )
        )

    @mcp.tool()
    async def nx_sketch_circle(
        sketch_id: str,
        center: Point2D,
        diameter: Annotated[float, Field(gt=0, allow_inf_nan=False)],
    ) -> ObjectResult:
        """Add a circle (center + diameter) to an explicit sketch reference."""
        return ObjectResult(
            **await call(
                "nx_sketch_circle",
                {"sketch_id": sketch_id, "center": center.model_dump(), "diameter": diameter},
            )
        )

    @mcp.tool()
    async def nx_sketch_arc(
        sketch_id: str,
        center: Point2D,
        radius: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        start_angle: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
        end_angle: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 90.0,
    ) -> ObjectResult:
        """Add an arc (center, radius, start/end degrees) to an explicit sketch reference."""
        return ObjectResult(
            **await call(
                "nx_sketch_arc",
                {
                    "sketch_id": sketch_id,
                    "center": center.model_dump(),
                    "radius": radius,
                    "start_angle": start_angle,
                    "end_angle": end_angle,
                },
            )
        )

    @mcp.tool()
    async def nx_finish_sketch(sketch_id: str) -> ObjectResult:
        """Deactivate and finish an explicit sketch reference."""
        return ObjectResult(**await call("nx_finish_sketch", {"sketch_id": sketch_id}))

    @mcp.tool()
    async def nx_extrude(
        sketch_id: str,
        distance: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        reverse: bool = False,
        start_offset: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
        operation: Literal["create", "subtract"] = "create",
        target_body_id: str | None = None,
    ) -> ExtrudeResult:
        """Extrude a sketch into a new body, or subtract it from an existing target body."""
        return ExtrudeResult(
            **await call(
                "nx_extrude",
                {
                    "sketch_id": sketch_id,
                    "distance": distance,
                    "reverse": reverse,
                    "start_offset": start_offset,
                    "operation": operation,
                    "target_body_id": target_body_id,
                },
            )
        )

    @mcp.tool()
    async def nx_hole(
        body_id: str,
        center: Point2D,
        diameter: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        depth: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        start_offset: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
    ) -> ObjectResult:
        """Create a hole on a target body (circle sketch + boolean subtract)."""
        return ObjectResult(
            **await call(
                "nx_hole",
                {
                    "body_id": body_id,
                    "center": center.model_dump(),
                    "diameter": diameter,
                    "depth": depth,
                    "start_offset": start_offset,
                },
            )
        )

    @mcp.tool()
    async def nx_counterbore_hole(
        body_id: str,
        center: Point2D,
        hole_diameter: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        hole_depth: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        counterbore_diameter: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        counterbore_depth: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        start_offset: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
    ) -> ObjectResult:
        """Create a coaxial counterbore hole: a smaller deep through hole plus a
        larger shallow counterbore from the top face. Independent from nx_hole."""
        if counterbore_diameter <= hole_diameter:
            raise ValueError("counterbore_diameter must be > hole_diameter")
        if counterbore_depth >= hole_depth:
            raise ValueError("counterbore_depth must be < hole_depth")
        return ObjectResult(
            **await call(
                "nx_counterbore_hole",
                {
                    "body_id": body_id,
                    "center": center.model_dump(),
                    "hole_diameter": hole_diameter,
                    "hole_depth": hole_depth,
                    "counterbore_diameter": counterbore_diameter,
                    "counterbore_depth": counterbore_depth,
                    "start_offset": start_offset,
                },
            )
        )

    @mcp.tool()
    async def nx_countersink_hole(
        body_id: str,
        center: Point2D,
        hole_diameter: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        hole_depth: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        countersink_diameter: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        countersink_angle: Annotated[float, Field(gt=0, lt=180, allow_inf_nan=False)] = 90.0,
        start_offset: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
    ) -> ObjectResult:
        """Create a coaxial countersink (conical) hole: a smaller deep through
        cylinder plus a conical countersink from the top face. Independent of
        nx_hole / nx_counterbore_hole."""
        if countersink_diameter <= hole_diameter:
            raise ValueError("countersink_diameter must be > hole_diameter")
        return ObjectResult(
            **await call(
                "nx_countersink_hole",
                {
                    "body_id": body_id,
                    "center": center.model_dump(),
                    "hole_diameter": hole_diameter,
                    "hole_depth": hole_depth,
                    "countersink_diameter": countersink_diameter,
                    "countersink_angle": countersink_angle,
                    "start_offset": start_offset,
                },
            )
        )

    @mcp.tool()
    async def nx_shell(
        body_id: str,
        thickness: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        remove_face_index: int,
        inward: bool = True,
    ) -> ObjectResult:
        """Shell (hollow) a body: remove one face as an opening and keep a
        constant wall thickness. First version removes a single face; inward=True
        keeps the outer dimensions."""
        return ObjectResult(
            **await call(
                "nx_shell",
                {
                    "body_id": body_id,
                    "thickness": thickness,
                    "remove_face_index": remove_face_index,
                    "inward": inward,
                },
            )
        )

    @mcp.tool()
    async def nx_edge_blend(
        body_id: str,
        radius: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        edge_indices: list[int] | None = None,
    ) -> ObjectResult:
        """Create an edge blend (fillet) on edges of a body; default all edges."""
        return ObjectResult(
            **await call(
                "nx_edge_blend",
                {"body_id": body_id, "radius": radius, "edge_indices": edge_indices},
            )
        )

    @mcp.tool()
    async def nx_chamfer(
        body_id: str,
        offset: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        edge_indices: list[int] | None = None,
    ) -> ObjectResult:
        """Create a symmetric chamfer on edges of a body; default all edges."""
        return ObjectResult(
            **await call(
                "nx_chamfer",
                {"body_id": body_id, "offset": offset, "edge_indices": edge_indices},
            )
        )

    @mcp.tool()
    async def nx_unite(
        target_body_id: str,
        tool_body_ids: list[str],
    ) -> ObjectResult:
        """Boolean-unite one or more tool bodies into the target body.

        The target body keeps its id; the tool bodies are consumed and
        disappear from ``nx_list_bodies`` after the boolean. The response
        message carries a face-count readback ("faces 6->11"); a zero-face
        result is an explicit error. Unknown or stale body ids (registered
        before a part switch / reopen) are rejected - run
        ``nx_list_bodies`` for current ids. Body ids persist across
        save/reopen.
        """
        return ObjectResult(
            **await call(
                "nx_unite",
                {"target_body_id": target_body_id, "tool_body_ids": tool_body_ids},
            )
        )

    @mcp.tool()
    async def nx_subtract(
        target_body_id: str,
        tool_body_ids: list[str],
        keep_tools: bool = True,
        keep_target: bool = False,
    ) -> ObjectResult:
        """Boolean-subtract tool bodies from the target body (余量体).

        The process-engineering allowance workflow: target = the stock
        (毛坯), tools = the part body(ies) — the result is the material to
        be machined away. ``keep_tools=True`` (default) keeps every tool
        body alive (the plain subtract consumes BOTH sides — losing the
        part body would be a nasty surprise); ``keep_target=False``
        (default) consumes the stock, which becomes the result body. The
        result piece is registered as a fresh body id returned in
        ``body_id``; the response message carries a volume readback.
        Unknown or stale body ids are rejected - run ``nx_list_bodies``
        for current ids.
        """
        return ObjectResult(
            **await call(
                "nx_subtract",
                {
                    "target_body_id": target_body_id,
                    "tool_body_ids": tool_body_ids,
                    "keep_tools": keep_tools,
                    "keep_target": keep_target,
                },
            )
        )

    @mcp.tool()
    async def nx_trim_body(
        body_id: str,
        tool: str,
        dir: bool = False,
    ) -> ObjectResult:
        """Trim away the material of the body on ONE side of a plane (切料头).

        ``tool`` is a "PLANE_<n>" datum plane id from nx_create_datum_plane
        (solid tool bodies are rejected by NX12's UF trim - to remove a
        solid's overlap use ``nx_subtract``). ``dir`` selects which side of
        the plane's normal disappears: False removes the positive side,
        True the negative side (live-pinned 2026-11-11). The trimmed body
        keeps its id; the response message carries bbox before/after and a
        volume readback. A trim that changes nothing (wrong side or plane
        not intersecting the body) is an explicit error, never a silent
        success. Unknown or stale body ids are rejected - run
        ``nx_list_bodies`` for current ids.
        """
        key = _resolve_trim_tool(tool)
        return ObjectResult(
            **await call(
                "nx_trim_body",
                {"body_id": body_id, "tool": key, "dir": dir},
            )
        )

    @mcp.tool()
    async def nx_split_body(
        body_id: str,
        tool: str,
    ) -> ObjectListResult:
        """Split the body into the pieces on both sides of a plane (拆件).

        ``tool`` is a "PLANE_<n>" datum plane id from nx_create_datum_plane.
        The split keeps ALL material (GUI 拆分体 semantics, no loss); every
        result piece is registered as a fresh body id returned in
        ``objects`` and the original id is retired so it can never alias
        one half. Solid cutting bodies are rejected (NX12's UF split runs
        in carve mode and silently loses the intersection material, live
        2026-11-11) - removal work belongs to ``nx_subtract``. The response
        message carries each piece's volume readback. A plane that does not
        cross the body is an explicit error. Unknown or stale body ids are
        rejected - run ``nx_list_bodies`` for current ids.
        """
        key = _resolve_trim_tool(tool)
        return ObjectListResult(
            **await call(
                "nx_split_body",
                {"body_id": body_id, "tool": key},
            )
        )

    @mcp.tool()
    async def nx_create_slot(
        face: str,
        location: Point3D,
        tool_axis: Vector3D,
        direction: Vector3D,
        width: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        depth: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        length: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        slot_type: str = "rect",
        corner_radius: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
        bottom_width: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
        bottom_depth: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0,
        dovetail_angle: Annotated[float, Field(ge=0, le=180, allow_inf_nan=False)] = 0.0,
        body: str = "",
    ) -> ObjectResult:
        """Cut a keyway/slot (键槽) into a placement face.

        ``face`` is a registered datum plane ("PLANE_<n>") or a body face
        ("BODY_<n>:f<i>"). For the classic shaft keyway: create a datum
        plane tangent to the cylinder first (nx_create_datum_plane pn),
        then cut with tool_axis pointing AWAY from the shaft (radially
        outward).

        ``location`` = slot centre point ON the placement face (the slot
        middle; must lie in the face's plane); ``tool_axis`` points AWAY
        from the material (live-pinned 2026-11-12: the slot is cut on the
        side OPPOSITE tool_axis - pointing it into the body errors with
        "tool body outside target"); ``direction`` = slot length direction
        lying IN the placement face (e.g. along the shaft axis). Plan
        shape is a STADIUM (full-round ends, radius = width/2) and
        ``length`` is the TOTAL plan length INCLUDING the round ends
        (tool-center path = length - width; live-pinned volume
        ((L-W)*W + pi*(W/2)^2)*depth).
        ``width``/``depth``/``length`` in mm.

        ``slot_type``: "rect" (矩形键槽), "ball" (圆头键槽 - width is the
        ball diameter and depth must exceed the ball radius), "u" (U型
        键槽 - give ``corner_radius`` 0 < r < width/2 STRICTLY, the
        bottom corner fillets; NX rejects r = width/2), "t" (T型槽 -
        give ``bottom_width``/``bottom_depth`` for the wider bottom slot
        under the neck; both levels share the tool path length -
        bottom_width, so the neck opening is shorter than the bottom
        cavity), or "dovetail" (燕尾槽 - give ``dovetail_angle`` as the
        flank-vs-placement-face angle in degrees, 0 < a < 90; the slot
        WIDENS going down - female dovetail undercut, ``width`` is the
        opening at the placement face).
        ``body`` names the target when the part has multiple solids. The
        response carries a volume readback plus the UF Ask*SlotParms
        readback of what NX recorded; a slot that removes nothing is an
        explicit error.
        """
        st = _resolve_slot_type(slot_type)
        if st == "u":
            if corner_radius <= 0:
                _bad_slot("slot_type=u requires corner_radius > 0"
                          " (bottom corner fillet radius)")
            if corner_radius >= width / 2:
                _bad_slot(f"corner_radius {corner_radius} must be strictly less"
                          f" than width/2 ({width / 2}) - NX rejects"
                          " cr = width/2 (live-pinned 2026-11-12)")
        if st == "t":
            if bottom_width <= 0 or bottom_depth <= 0:
                _bad_slot("slot_type=t requires bottom_width > 0 and"
                          " bottom_depth > 0 for the wider bottom slot")
            if bottom_width < width:
                _bad_slot(f"bottom_width {bottom_width} < width {width} -"
                          " a T-slot is wider at the bottom than the neck")
        if st == "dovetail":
            if dovetail_angle <= 0 or dovetail_angle >= 90:
                _bad_slot("slot_type=dovetail requires dovetail_angle strictly"
                          " between 0 and 90 degrees (flank vs placement face;"
                          " the slot widens going down)")
        return ObjectResult(
            **await call(
                "nx_create_slot",
                {
                    "face": face,
                    "location": location.model_dump(),
                    "tool_axis": tool_axis.model_dump(),
                    "direction": direction.model_dump(),
                    "width": width,
                    "depth": depth,
                    "length": length,
                    "type": st,
                    "corner_radius": corner_radius,
                    "bottom_width": bottom_width,
                    "bottom_depth": bottom_depth,
                    "dovetail_angle": dovetail_angle,
                    "body": body,
                },
            )
        )

    # nx_create_groove: 暂不暴露（2026-11-12 live 钉死两条 NX12 UF 墙：
    # ① location 的轴向分量不参与定位（z=30/z=50 同位、锚点跨调用漂移）；
    # ② 后续特征更新会把槽整体重锚（建键槽后槽壁从 z≈3 漂到键槽处）——
    # 位置不稳定，对工艺模型危险。RPO 定位 API（UF_MODL_create_rpo_constraints）
    # 是 UGOPENINT 内部专用，编程态不可达。精确位置走 sketch+extrude+subtract。
    # Loader 命令保留（几何精确），见 受阻项调研记录。
    # 2026-11-12 第十九班补刀：AskExpsOfFeature/EditExp 全链路 live 验证，
    # 但退刀槽特征只有直径/宽度两个表达式、轴向锚点不在表达式体系里——
    # RPO 表达式定位判死（见受阻项 §14）；表达式读写转正为参数化编辑工具。

    @mcp.tool()
    async def nx_create_hole_table(
        view: str,
        x: Annotated[float, Field(allow_inf_nan=False)],
        y: Annotated[float, Field(allow_inf_nan=False)],
        origin_x: Annotated[float | None, Field(allow_inf_nan=False)] = None,
        origin_y: Annotated[float | None, Field(allow_inf_nan=False)] = None,
        origin_z: Annotated[float | None, Field(allow_inf_nan=False)] = None,
    ) -> HoleTableResult:
        """Create a hole table (孔表) from a drafting view's holes.

        ``view`` is a drafting view id (nx_list_drafting_views); every
        circular hole visible in the view is picked up automatically and
        tabled with tag labels on the view. ``x``/``y`` place the table
        in sheet coordinates - keep it inside the sheet (an A4 is
        210x297; a wide table placed too far right gets clipped in the
        PDF). The response lists the detected holes (r/cx/cy, model
        coordinates) so the caller can sanity-check the classification.

        ``origin_x/origin_y/origin_z`` (2026-11-13): the ordinate datum in
        MODEL coordinates - the X/Y table columns are measured from this
        point (typically a hole centre or the design datum). Omit them for
        the legacy default: the first straight member curve's sample point
        (usually a plate corner). The response echoes the datum used in
        ``origin``. A view with no straight edge REQUIRES origin= (the
        legacy default has nothing to fall back on).

        2026-11-12 live-pinned (§8 收口): the route reads the view's
        member curves (DraftingBodies -> DraftingCurves) and classifies
        circles by a 3-point fit of the sample coordinates embedded in
        each curve's jid. Hole labels render on the view; expect CJK boxes
        in the table headers (known §12 limitation, the X/Y columns render
        fine). CALL nx_update_views AFTER creating the table - the value
        cells only render in the exported PDF once the sheet is updated
        (live-pinned 2026-11-13; without it the table shows empty cells).
        """
        return HoleTableResult(
            **await call(
                "nx_create_hole_table",
                {"view": view.strip(), "x": x, "y": y,
                 "origin_x": origin_x, "origin_y": origin_y,
                 "origin_z": origin_z},
            )
        )

    @mcp.tool()
    async def nx_draw_thread(
        view: str,
        len: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        from_x: Annotated[float, Field(allow_inf_nan=False)],
        from_y: Annotated[float, Field(allow_inf_nan=False)],
        from_z: Annotated[float, Field(allow_inf_nan=False)],
        major: Annotated[float | None, Field(gt=0, allow_inf_nan=False)] = None,
        minor: Annotated[float | None, Field(gt=0, allow_inf_nan=False)] = None,
        internal: bool = False,
        gap: Literal["ne", "nw", "sw", "se"] = "ne",
        chamfer: Annotated[float | None, Field(ge=0, allow_inf_nan=False)] = None,
        taper: Annotated[float | None, Field(gt=0, allow_inf_nan=False)] = None,
        blind: bool = False,
        drill: Annotated[float | None, Field(gt=0, allow_inf_nan=False)] = None,
        label: Annotated[str | None, Field(min_length=1, max_length=120)] = None,
        lx: Annotated[float | None, Field(allow_inf_nan=False)] = None,
        ly: Annotated[float | None, Field(allow_inf_nan=False)] = None,
        lfont: Annotated[str | None, Field(min_length=1, max_length=60)] = None,
        llead: bool = False,
        callout: Annotated[str | None, Field(min_length=1, max_length=80)] = None,
        family: Annotated[str | None, Field(min_length=1, max_length=60)] = None,
        base_dir: Annotated[str | None, Field(min_length=1, max_length=500)] = None,
    ) -> DrawThreadResult:
        """Draw a GB/T 4459.1 thread representation (符号螺纹图纸侧伪表示).

        Draws the conventional thread representation onto a drafting view
        WITHOUT any thread feature on the model - the NX12 model-side
        symbolic thread is dead twice over (UF SymbThreadData marshal
        broken, GUI dialog writes no journal; 受阻项 §9), so the drawing
        side is the only route.

        External threads (default): the view must show the thread cylinder
        EDGE-ON (a side/section view). The tool draws two thin lines at the
        minor diameter (牙底细实线) plus one thick thread-end line at the
        far end (螺纹终止线粗实线). Internal threads (``internal``): the
        match diameter flips (silhouettes at the drilled minor), use a
        section view.

        End views (cylinder seen face-on) get a 3/4 thin arc at the OTHER
        diameter instead (小径圆 3/4 细实线圆弧 for external); ``gap``
        picks the missing quadrant (ne default).

        ``major``/``minor`` are the thread diameters in model units
        (external: silhouettes at major, lines at minor; internal: the
        reverse) - pass them explicitly, or name the thread with
        ``callout=`` (thread-table designation, next paragraph).
        ``len`` is the thread length (model units). ``from_x/y/z``
        is the thread START point - a point ON the cylinder axis at the
        free end face (model coordinates); the thread extends INTO the
        cylinder from there. ``chamfer`` insets the thin lines by that
        model length (倒角区不画小径线 per GB/T).

        Thread-table designation (牙型公称联动, 2026-11-20 第四十九班):
        ``callout=`` names a thread-table designation - the same strings
        nx_list_thread_callouts enumerates, e.g. "M30_X_3.5" (Metric/
        GB193), "Tr40_X_7" (GB5796 梯形), "ZM10" (GB1415 米制锥), "1/8-NPT"
        - and the tool resolves major/minor from the NX thread table
        itself. With no ``family=`` the designation is matched
        character-exact across ALL families and they must agree on the
        diameters - when they differ the lookup errors naming every
        candidate and pointing at ``family=`` (live 49 班 pinned the real
        case: M30_X_3.5 is Metric minor=26.158 vs GB193 minor=26.211 - the
        Machinery's-Handbook column vs the GB column, both legitimate;
        NEVER a silent pick). ``family=`` scopes the lookup to one family
        and always resolves. ``callout=`` and explicit ``major=``/
        ``minor=`` are mutually exclusive (either one names the
        diameters). Tapered families (GB1415 ZM, NPT) auto-fill
        ``taper=`` = the canonical 1:16 - a different explicit taper= is
        rejected, and blind= is therefore unavailable for them (same
        settled-convention rule as before). Entries from the inch table
        (NPT) convert x25.4 to model mm - the ``callout_table_unit``
        response echo names the source unit; inch-modeled parts should
        pass explicit major=/minor= instead. The response echoes
        ``callout``/``callout_family``/``callout_table_unit`` and the
        message spells the resolved diameters. ``base_dir`` overrides the
        NX install root for the table lookup (defaults to UGII_BASE_DIR,
        same hook as nx_list_thread_callouts).

        Blind internal threads (盲孔内螺纹, 2026-11-13 第二十二班):
        ``blind=True`` (internal only) draws the untapped drill-hole
        continuation below the thread-end line plus the 120° drill-point
        cone (thick lines - real surfaces), ending at ``drill`` = total
        drill depth measured from ``from`` along the axis (default
        len + 0.5*major, the tapping-allowance rule of thumb); the cone
        tip lands minor/2/tan(60°) beyond drill. Requires the SIDE
        representation (section view) - the end view shows no drill
        bottom. Best when the modeled hole matches drill=; deeper drill
        lines crossing hatched material are the caller's choice.

        Tapered pipe threads (锥管螺纹 R/Rc, 2026-11-13 第二十三班):
        ``taper`` = diameter shrink per unit length along the axis - for
        R/Rc sealing pipe threads pass 1/16 (0.0625; GB/T 7306 taper 1:16).
        ``major``/``minor`` are the diameters AT ``from`` (the LARGE end for
        standard R/Rc usage); the thin root lines converge along the thread
        (parallel to the cone generator, GB/T 4459.1 锥画法) and the
        thread-end line spans the crest cross-section at the end station.
        The response echoes ``taper`` plus ``od_end``/``md_end`` (side rep)
        - the thin-line/crest diameters at the thread end. The end view is
        unchanged (GB: the 3/4 arc goes at the large end = od at from).
        The model may keep a cylindrical blank where the R thread goes (the
        common simplification) - cylinder matching is unaffected. A TRUE
        conical blank (cone frustum, the faithful R/Rc modeling) matches
        too (2026-11-13 第二十四班): the silhouette anchors are validated
        against the cone radius profile r(t) = md/2 - taper*t/2 with the
        anchor station inverted from the radius and cross-checked against
        the axis projection. The side response echoes ``match_route`` -
        cyl-pair / cyl-sil (cylindrical blank) or cone-sil (true cone) -
        so callers can pin which route fired.
        ``blind`` + ``taper`` is rejected (no settled drill-bottom
        convention for tapered tap holes).

        Thread designation label (螺纹规格标注): ``label`` + ``lx``/``ly``
        (sheet coords) creates a plain note at that point once the
        representation succeeds (single token, '|' = line break;
        ``lfont=`` for CJK, e.g. chinesef - the same font machinery as
        nx_create_note). ``llead=True`` (2026-11-13 第二十四班) pins the
        note's leader to a curve the rep just drew: the side
        representation pins to the thread-END line, the end
        representation to the 3/4 arc at its mid-span point (2026-11-14
        第二十五班, AskArcData anchoring). The response carries
        ``leader_mid``, the sheet point the arrow landed on. The leader
        semantics were live-probed (nx_probe_leader): a sheet curve
        leader needs SetValue(curve, NULL view, sheet-coords point) -
        passing the parent view makes NX reinterpret the point as model
        coordinates and the arrow flies off (re-probed for arcs, same
        result). The note comes back as ``note_tag``/``note_jid`` in the
        response (not deletable via nx_delete_drawing_object - same as
        nx_create_note notes).

        2026-11-13 live-pinned (§9 J2 结论落地): the cylinder is
        auto-identified among the view's member curves - the two end
        circle edges (fitted from jid sample points) define the axis
        (pair route); a single end circle plus a silhouette anchor point
        (distance = major/2 from the axis) covers stacked shafts whose
        shoulder circle extracts point-less (single route). Face-on
        circles never trigger the side representation and vice versa.
        The model->sheet mapping is verified at runtime against the view
        border; the response echoes ``mapping`` and ``scale`` (the TRUE
        view scale from UF_DRAW_ask_view_scale - the .NET view.Scale
        property lies on NX12 builder views). The drawn curves are plain
        sheet curves: ``tags`` lists them for nx_delete_drawing_object,
        and they survive save/reopen. The thread does NOT move with the
        view (same limitation as nx_draw_line)."""
        resolved: dict[str, Any] | None = None
        if callout is not None:
            if major is not None or minor is not None:
                raise MCPToolError(json.dumps(
                    NXToolError(
                        "NX_BAD_THREAD_PARAMS",
                        "pass EITHER callout= OR explicit major=/minor= -"
                        " callout= resolves the diameters from the NX"
                        " thread table and they must not be double-specified",
                    ).as_dict(), ensure_ascii=False))
            try:
                resolved = _resolve_thread_callout(callout, base_dir,
                                                   family or "")
            except NXToolError as error:
                raise MCPToolError(
                    json.dumps(error.as_dict(), ensure_ascii=False)) from error
            major = resolved["major"]
            minor = resolved["minor"]
            if resolved["taper"] is not None:
                if taper is not None and \
                        abs(taper - resolved["taper"]) > 1e-9:
                    raise MCPToolError(json.dumps(
                        NXToolError(
                            "NX_BAD_THREAD_PARAMS",
                            "callout %r is a tapered thread family (%s,"
                            " canonical taper 1:16) - drop taper= (it"
                            " auto-fills %g)"
                            % (resolved["callout"], resolved["family"],
                               resolved["taper"]),
                        ).as_dict(), ensure_ascii=False))
                taper = resolved["taper"]
        elif major is None or minor is None:
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "major= and minor= are required - or name the thread"
                    " with callout= (a thread-table designation such as"
                    " M30_X_3.5 / ZM10 / 1/8-NPT, resolved via"
                    " nx_list_thread_callouts)",
                ).as_dict(), ensure_ascii=False))
        if blind and not internal:
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "blind= is for internal threads only (the drill bottom"
                    " sits behind the thread) - drop blind= for external"
                    " threads",
                ).as_dict(), ensure_ascii=False))
        if drill is not None and not blind:
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "drill= requires blind=True (it is the total drill depth"
                    " of the blind hole)",
                ).as_dict(), ensure_ascii=False))
        if drill is not None and drill <= len:
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    f"drill= must be > len (got {drill} <= {len}) - the"
                    " tapped depth cannot reach the hole bottom",
                ).as_dict(), ensure_ascii=False))
        if taper is not None and blind:
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "blind= with taper= (blind tapered pipe thread, e.g. Rc"
                    " blind) is not supported yet - the drill extension for a"
                    " tapered tap hole has no settled convention here; draw"
                    " the tapered thread without blind= and add the drill"
                    " bottom with nx_draw_line",
                ).as_dict(), ensure_ascii=False))
        if taper is not None and taper * len >= (major if internal else minor):
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    f"taper= consumes the thread diameter within len= (od at"
                    f" the thread end = {major if internal else minor} -"
                    f" {taper}*{len} <= 0) - lower taper= or shorten len=",
                ).as_dict(), ensure_ascii=False))
        if label is not None and (lx is None or ly is None):
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "label= requires lx= and ly= (sheet coordinates where"
                    " the label note lands)",
                ).as_dict(), ensure_ascii=False))
        if label is None and (lx is not None or ly is not None):
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "lx=/ly= require label= (they place the label note)",
                ).as_dict(), ensure_ascii=False))
        if llead and label is None:
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_THREAD_PARAMS",
                    "llead= requires label= (it pins the label note's"
                    " leader to the thread-end line drawn by this rep)",
                ).as_dict(), ensure_ascii=False))
        data = await call(
            "nx_draw_thread",
            {"view": view.strip(), "major": major, "minor": minor,
             "len": len, "from_x": from_x, "from_y": from_y,
             "from_z": from_z, "internal": internal, "gap": gap,
             "chamfer": chamfer if chamfer is not None else 0.0,
             "taper": taper,
             "blind": blind, "drill": drill, "label": label,
             "lx": lx, "ly": ly, "lfont": lfont, "llead": llead},
        )
        if resolved is not None:
            # 牙型公称联动回显（shift 49）：解析来源与解出的直径进
            # 响应与消息，应用的值永远可见（绝不静默换算）
            data["callout"] = resolved["callout"]
            data["callout_family"] = resolved["family"]
            data["callout_table_unit"] = resolved["table_unit"]
            unit_note = ("%s table x25.4 -> mm" % resolved["table_unit"]
                         if resolved["converted_in"]
                         else "%s table" % resolved["table_unit"])
            note = "; callout %s -> family %s (%s): major %g / minor %g" % (
                resolved["callout"], resolved["family"], unit_note,
                major, minor)
            if resolved["taper"] is not None:
                note += " + taper 1:16 auto-filled"
            data["message"] = (data.get("message") or "") + note
        return DrawThreadResult(**data)

    @mcp.tool()
    async def nx_list_feature_exps(
        feature: Annotated[str, Field(min_length=1)],
    ) -> FeatureExpListResult:
        """List the expressions of a UF form feature (特征表达式清单).

        ``feature`` addresses the feature (single token): the raw session
        ``feature_tag`` number from a feature-creating response
        (nx_create_slot / nx_create_sweep / nx_create_loft ...), a 1-based
        ``nx_list_features`` index, or the feature's JournalIdentifier /
        localized name (exact, then unique substring). Raw tags are
        SESSION-SCOPED (live-pinned: a save/reopen invalidates them) -
        after a reopen use the ``feature_jid`` echoed by the creation
        response or the list index.

        Each item carries the p<n> token (pass it to nx_set_feature_exp),
        NX's English description ("Width"/"Depth"/"Length"/"Groove
        Diameter"...), the numeric value, and the raw right-hand-side
        text. 2026-11-12 live-pinned: a rect slot reports the width/
        depth/length trio, a groove reports "Groove Diameter" + "Width".
        NOTE: form features carry NO position expressions - the groove
        axial anchor is not expression-driven (受阻项 §14), so this tool
        edits dimensions only, never positions.
        """
        spec = feature.strip()
        if not spec or " " in spec:
            err = NXToolError(
                "NX_BAD_FEATURE_PARAMS",
                "feature must be a single token: a numeric feature_tag, a"
                f" 1-based nx_list_features index, or a jid/name, got"
                f" {feature!r}",
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        return FeatureExpListResult(
            **await call("nx_list_feature_exps", {"feature": spec})
        )

    @mcp.tool()
    async def nx_set_feature_exp(
        exp_name: Annotated[str, Field(pattern=r"^p\d+$")],
        value: Annotated[float, Field(allow_inf_nan=False)],
    ) -> FeatureExpSetResult:
        """Edit one expression of a UF form feature (特征表达式参数化编辑).

        ``exp_name`` is a p<n> token from nx_list_feature_exps;
        ``value`` is the new numeric value. NX rebuilds the feature on
        the spot (journal-style DoUpdate); the response echoes the
        before/after values. A failed rebuild is rolled back (undo mark)
        and reported as an explicit error - the model stays untouched.

        Live-pinned 2026-11-12: groove "Groove Diameter" p2 36->46
        rebuilds the groove immediately. Use for process tweaks
        (keyway width, stock diameter...) instead of deleting and
        re-creating the feature. Position expressions do not exist on
        UF form features (受阻项 §14) - this tool cannot reposition.
        """
        return FeatureExpSetResult(
            **await call(
                "nx_set_feature_exp",
                {"exp_name": exp_name.strip(), "value": value},
            )
        )

    @mcp.tool()
    async def nx_create_sweep(
        section_sketch_id: str,
        guide_sketch_id: str,
        sign: str = "create",
        target: str = "",
    ) -> ObjectResult:
        """Sweep (扫掠) a closed section sketch along a guide sketch.

        Both operands are sketch ids from nx_create_sketch (e.g. a circle
        on the YZ plane swept along a line sketch on the XY plane gives a
        tube). sign "create" makes a new body; "unite"/"subtract" merge
        into / cut from ``target`` (required for non-create signs). The
        new body registers as BODY_<n> in the response object.
        """
        return ObjectResult(
            **await call(
                "nx_create_sweep",
                {
                    "section_sketch_id": section_sketch_id,
                    "guide_sketch_id": guide_sketch_id,
                    "sign": sign,
                    "target": target,
                },
            )
        )

    @mcp.tool()
    async def nx_create_loft(
        sketch_ids: list[str],
        sheet: bool = False,
        closed_v: bool = False,
    ) -> ObjectResult:
        """Loft (放样, Through Curves) two or more section sketches.

        ``sketch_ids`` are blended in the order given - the order defines
        the loft direction (e.g. a 40x40 rectangle at z=0 and a 20x20
        rectangle on a z=40 datum plane gives a frustum). sheet=True makes
        a sheet body instead of a solid; closed_v=True closes the section
        loop direction. The new body registers as BODY_<n>.
        """
        return ObjectResult(
            **await call(
                "nx_create_loft",
                {
                    "sketch_ids": [str(s) for s in sketch_ids],
                    "sheet": sheet,
                    "closed_v": closed_v,
                },
            )
        )

    @mcp.tool()
    async def nx_revolve(
        sketch_id: str,
        axis_start: Point2D,
        axis_end: Point2D,
        angle: Annotated[float, Field(gt=0, le=360, allow_inf_nan=False)] = 360.0,
        reverse: bool = False,
    ) -> ObjectResult:
        """Revolve a closed sketch section around an in-sketch 2D axis.

        Creates a new solid only (no unite/subtract). ``axis_start`` and
        ``axis_end`` are sketch XY coordinates defining the revolution axis;
        ``angle`` is the sweep angle in degrees (0 < angle <= 360).
        """
        return ObjectResult(
            **await call(
                "nx_revolve",
                {
                    "sketch_id": sketch_id,
                    "axis_start": axis_start.model_dump(),
                    "axis_end": axis_end.model_dump(),
                    "angle": angle,
                    "reverse": reverse,
                },
            )
        )

    @mcp.tool()
    async def nx_mirror(
        body_id: str,
        plane: str,
        offset: Annotated[float, Field(allow_inf_nan=False)] = 0.0,
    ) -> ObjectResult:
        """Mirror a body about a plane.

        ``plane`` selects the mirror plane: "XY" / "XZ" / "YZ" (``offset``
        shifts that plane along its global axis, default 0) or a
        "PLANE_<n>" id returned by nx_create_datum_plane (mirrored about the
        plane's own frame; ``offset`` shifts along the plane's normal). The
        mirrored body is created as an independent body and is NOT united
        with the source; use ``nx_unite`` if merging is required.
        """
        key = _resolve_plane(plane)
        return ObjectResult(
            **await call(
                "nx_mirror",
                {"body_id": body_id, "plane": key, "offset": offset},
            )
        )

    @mcp.tool()
    async def nx_linear_pattern(
        body_id: str,
        direction: Literal["X", "Y", "Z"],
        count: Annotated[int, Field(ge=2, le=1000)],
        spacing: Annotated[float, Field(gt=0, allow_inf_nan=False)],
        reverse: bool = False,
    ) -> ObjectListResult:
        """Pattern a body linearly along X/Y/Z.

        ``count`` is the total number of instances including the original
        (count=4 yields 4 bodies); ``spacing`` is the per-instance delta in mm.
        The original body is kept and new instances are independent bodies
        (NOT united); use ``nx_unite`` if merging is required.
        """
        return ObjectListResult(
            **await call(
                "nx_linear_pattern",
                {
                    "body_id": body_id,
                    "direction": direction,
                    "count": count,
                    "spacing": spacing,
                    "reverse": reverse,
                },
            )
        )

    @mcp.tool()
    async def nx_circular_pattern(
        body_id: str,
        axis: Literal["X", "Y", "Z"],
        center: Point3D,
        count: Annotated[int, Field(ge=2, le=1000)],
        angle: Annotated[float, Field(gt=0, le=360, allow_inf_nan=False)],
        reverse: bool = False,
    ) -> ObjectListResult:
        """Pattern a body circularly about an axis through ``center``.

        ``count`` is the total number of instances including the original
        (count=4 yields 4 bodies); ``angle`` is the total sweep in degrees
        (360.0 distributes evenly around a full circle). The original body is
        kept and new instances are independent bodies (NOT united); use
        ``nx_unite`` if merging is required.
        """
        return ObjectListResult(
            **await call(
                "nx_circular_pattern",
                {
                    "body_id": body_id,
                    "axis": axis,
                    "center": {"x": center.x, "y": center.y, "z": center.z},
                    "count": count,
                    "angle": angle,
                    "reverse": reverse,
                },
            )
        )

    @mcp.tool()
    async def nx_undo() -> OperationResult:
        """Undo the last visible NX MCP operation."""
        return OperationResult(**await call("nx_undo", {}))

    @mcp.tool()
    async def nx_fit_view() -> OperationResult:
        """Fit the active modeling view."""
        return OperationResult(**await call("nx_fit_view", {}))

    @mcp.tool()
    async def nx_release() -> OperationResult:
        """Clear the current task state and return NX to normal interaction.

        With the resident C# Loader backend, the Loader and named pipe remain
        alive for the entire NX session; nx_release does not unload the plugin
        or require Alt+F8 to start it again.
        """
        return OperationResult(**await call("nx_release", {}))

    # ---- drafting (2D drawing) -------------------------------------------
    # Executed by the resident C# Loader. Sheet and view names are tokenised in
    # the pipe protocol, so they must not contain spaces.

    @mcp.tool()
    async def nx_create_drawing_sheet(
        name: str = "MCP_SHEET_1",
        size: Literal["A0", "A1", "A2", "A3", "A4"] = "A4",
        projection: Literal["first", "third"] = "first",
        scale: float = 1.0,
        model_view: str = "Top",
    ) -> OperationResult:
        """Create a drawing sheet and place a base view of the given model view.

        The part must already contain geometry for the base view to be meaningful.
        """
        return OperationResult(
            **await call(
                "nx_create_drawing_sheet",
                {
                    "name": name,
                    "size": size,
                    "projection": projection,
                    "scale": scale,
                    "model_view": model_view,
                },
            )
        )

    @mcp.tool()
    async def nx_create_projected_view(
        x: float,
        y: float,
        parent_view_id: str = "",
        name: str = "",
        explosion: str = "",
    ) -> OperationResult:
        """Project a view from an existing drafting view at sheet position (x, y).

        Leave parent_view_id empty to use the first drafting view on the sheet.
        2026-11-11: rewritten to the GUI-verified ProjectedViewBuilder route -
        the view now renders its content and survives save/reopen (was a
        single-line ghost before, see 受阻项调研档案 §4b). In-plane view
        orientation follows NX's ProjectedViewBuilder convention, identical to
        interactive projected views (verified against GUI journals).
        explosion optionally names an assembly explosion (created with
        nx_create_explosion + nx_explode_component) to attach to this view;
        the message reports attachment success or the reason it failed.
        NOTE (NX12, probed 2026-11-06): the attach succeeds and the modeling
        explosion state is stored in the part, but the exploded OFFSETS do
        not render in the drafting view - the view shows assembled positions
        (see 受阻项调研档案 section 11). The assembly components
        themselves render fine once the child parts carry a MODEL refset
        (nx_refset_add_bodies) and are fully loaded.
        """
        return OperationResult(
            **await call(
                "nx_create_projected_view",
                {
                    "x": x,
                    "y": y,
                    "parent_view_id": parent_view_id,
                    "name": name,
                    "explosion": explosion,
                },
            )
        )

    @mcp.tool()
    async def nx_list_drawing_sheets() -> OperationResult:
        """List the drawing sheets in the active part."""
        return OperationResult(**await call("nx_list_drawing_sheets", {}))

    @mcp.tool()
    async def nx_list_drafting_views() -> OperationResult:
        """List the drafting views on the current drawing sheet."""
        return OperationResult(**await call("nx_list_drafting_views", {}))

    @mcp.tool()
    async def nx_list_dimensions() -> OperationResult:
        """Read back every dimension in the part: measured size and tolerance.

        Returns one entry per dimension, formatted as
        "<journal_id>|<name>|size=<value>|tol=<upper>/<lower>|<tolerance_type>"
        (a limits-and-fits dimension appends "|fit=<code>"). Use this to verify
        dimensions you just created, or to READ an existing NX 2D drawing:
        sizes and tolerances are recovered from the model, so an agent can
        understand what a drawing specifies without opening the UI. The row
        order IS the dim:<row> addressing order of nx_set_dimension_fit.
        nx_export_dimension_csv writes these rows out as an inspection sheet.
        """
        # The adapt layer adds structured "dimensions" rows for
        # nx_export_dimension_csv; this MCP surface stays status/message-only
        # (OperationResult is extra=forbid).
        resp = await call("nx_list_dimensions", {})
        return OperationResult(status="success", message=str(resp.get("message", "")))

    @mcp.tool()
    async def nx_list_annotations() -> OperationResult:
        """Read the non-dimension annotations of a drawing: notes, GD&T, roughness.

        Each entry is prefixed by kind:
          "NOTE|<journal_id>|<text>"            drafting / technical-requirement text
          "GDT|<journal_id>|<characteristic>|tol=<value>|datum=<d1>,<d2>,<d3>"
          "ROUGH|<journal_id>"                  surface finish symbol
        Use this together with nx_list_dimensions to fully understand an existing
        NX 2D process drawing.
        """
        return OperationResult(**await call("nx_list_annotations", {}))

    @mcp.tool()
    async def nx_create_radius_dimension(
        view_id: str = "",
        body_id: str = "",
        edge_index: int = 0,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        dim_name: str = "MCP_RADIUS",
    ) -> OperationResult:
        """Create a RADIUS dimension on one edge (fillets, arcs, rounds).

        edge_index is the 0-based index from nx_list_edges on the given body.
        """
        return OperationResult(
            **await call(
                "nx_create_radius_dimension",
                {
                    "view_id": view_id,
                    "body_id": body_id,
                    "edge_index": edge_index,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "dim_name": dim_name,
                },
            )
        )

    @mcp.tool()
    async def nx_delete_annotation(annotation_id: str) -> OperationResult:
        """Delete a note / dimension / GDT / roughness annotation.

        Pass either its journal id or name (e.g. "LEN_120", "HANDLE R-5132"), or a
        "kind:index" selector: note:0, dim:1, gdt:0, rough:0 (0-based, in the order
        returned by nx_list_dimensions / nx_list_annotations).
        Useful for cleaning up test annotations that nx_undo cannot reach.
        """
        return OperationResult(
            **await call("nx_delete_annotation", {"annotation_id": annotation_id})
        )

    @mcp.tool()
    async def nx_export_pdf(path: str, sheet_name: str = "") -> OperationResult:
        """Export drawings to a PDF file.

        Pass sheet_name to export that one sheet; pass "ALL" to export EVERY
        sheet of the part into ONE multi-page PDF (a full drawing package in a
        single call); leave empty for the current sheet. Use
        nx_list_drawing_sheets to see available sheet names.

        The path resolves against the workspace like every other export
        (2026-11-15 shift 32: it previously passed the raw string through,
        so a relative path landed in the NX process's working directory
        instead of the workspace - the message said success, the file was
        elsewhere).
        """
        return OperationResult(
            **await call("nx_export_pdf",
                         {"path": resolve_path(path), "sheet_name": sheet_name})
        )

    @mcp.tool()
    async def nx_export_image(path: str, background: str = "white") -> ExportResult:
        """Capture the CURRENT graphics window to an image file (工序卡截图).

        The whole graphics window is captured, so position the view first
        (nx_fit_view, or rotate/zoom then fit). Format follows the file
        extension: png / jpg / jpeg / tif / tiff / gif / bmp / ctif / xwd.
        background: "white" (default - drops into a process card without
        recoloring) or "original" (keep the session's view background).
        Pair with nx_set_color to highlight machined/clamped faces before
        the shot: colorize -> fit -> capture -> embed in the process card.
        """
        if background not in ("white", "original"):
            raise ValueError("background must be 'white' or 'original', got %r" % background)
        return ExportResult(
            **await call("nx_export_image",
                         {"path": resolve_path(path), "background": background})
        )

    @mcp.tool()
    async def nx_export_dwg(path: str, sheet_name: str = "") -> ExportResult:
        """Export the active part's drawing to a DXF or DWG file.

        Runs the official NX DXFDWG translator out-of-process: the in-NX
        DxfdwgCreator.Commit() silently does nothing in a headless session
        (verified 2026-11-04). The part is saved to disk first, so the export
        reflects the current session state. Pass sheet_name to pin the drawing
        list; omit it to translate everything. Use .dxf or .dwg as the
        extension - laser/nesting workflows usually want .dxf.
        """
        return ExportResult(
            **await call(
                "nx_export_dwg",
                {"path": resolve_path(path), "sheet_name": sheet_name},
            )
        )

    @mcp.tool()
    async def nx_create_roughness(
        pos_x: float = 20.0,
        pos_y: float = 20.0,
        value: str = "1.6",
        leader_view_id: str = "",
        leader_body_id: str = "",
        leader_edge_index: int = -1,
        leader_side: Literal["", "left", "right"] = "",
    ) -> OperationResult:
        """Create a surface finish (roughness) symbol on the current drawing sheet.

        value goes into the symbol's a1 slot - e.g. "1.6" for Ra 1.6, "3.2" for Ra 3.2.
        Position is in sheet coordinates (mm).

        Optional leader line (GB/T 131 加工面指向): pass leader_view_id +
        leader_body_id + leader_edge_index together (edge from nx_list_edges
        on the body) and the symbol points at that surface edge inside the
        view; leader_side nudges which side the stub leaves from.
        """
        params: dict[str, Any] = {"pos_x": pos_x, "pos_y": pos_y, "value": value}
        if leader_view_id:
            params["leader_view_id"] = leader_view_id
        if leader_body_id:
            params["leader_body_id"] = leader_body_id
        if leader_edge_index >= 0:
            params["leader_edge_index"] = leader_edge_index
        if leader_side:
            params["leader_side"] = leader_side
        return OperationResult(**await call("nx_create_roughness", params))

    @mcp.tool()
    async def nx_create_title_block(
        pos_x: float = 0.0,
        pos_y: float = 0.0,
    ) -> OperationResult:
        """Place a title block on the current drawing sheet.

        Position is in sheet coordinates (mm); typically bottom-right, e.g.
        pos_x=340, pos_y=5 for an A3 landscape sheet.
        """
        return OperationResult(
            **await call(
                "nx_create_title_block", {"pos_x": pos_x, "pos_y": pos_y}
            )
        )

    @mcp.tool()
    async def nx_set_attribute(
        name: str,
        value: str,
        dimension_id: str = "",
        face_id: str = "",
    ) -> OperationResult:
        """Set a string attribute on the part, a drawing dimension, or a face.

        This is how a title block gets its CONTENT: title-block cells usually
        reference part attributes. Typical names: 名称 / 图号 / 材料 / 设计 /
        审核 / 比例 / 单位. Value may contain spaces.

        Dimension route (2026-11-15 shift 31): pass dimension_id to stamp the
        attribute on drawing DIMENSIONS instead of the part - the operation
        tag nx_export_dimension_csv group_by=op sorts the inspection sheet
        by, e.g. nx_set_attribute("OP", "10", dimension_id="dim:0,2-3").
        dimension_id follows the nx_set_dimension_fit batch addressing
        (dim:<row> from nx_list_dimensions, 0-based | dim:<a>-<b> inclusive
        range | dimension name, comma-separated for a batch) and is
        all-or-nothing: every address resolves before anything is applied,
        one undo mark covers the batch, and a per-dimension read-back
        compare rolls everything back on a silent miss. Use the title "OP"
        with a plain number value (10 / 20 / 30) - that is the tag the
        grouped export reads.

        Face route (2026-11-17 shift 33): pass face_id to stamp the attribute
        on model FACES - the same OP tag for holes
        (nx_export_hole_table_csv group_by=op sorts the drill sheet by it:
        nx_set_attribute("OP", "20", face_id="BODY_1:f3,BODY_1:f5")) and the
        夹持面/加工面 labeling next to nx_set_color. Addresses are
        BODY_n:f<i> (0-based nx_list_faces order; nx_list_holes rows carry
        face_index), comma-separated for a batch, same all-or-nothing +
        undo + read-back discipline as the dimension route. dimension_id and
        face_id are mutually exclusive (one target per call).
        """
        return OperationResult(
            **await call("nx_set_attribute", {
                "name": name,
                "value": value,
                "dimension_id": str(dimension_id or "").strip(),
                "face_id": str(face_id or "").strip(),
            })
        )

    @mcp.tool()
    async def nx_list_attributes() -> AttributeListResult:
        """Read back all user attributes set on the part (title-block content).

        Returns the structured ``attributes`` dict plus count. This is both the
        title-block readback and the data source for nx_export_process_card:
        set per-operation entries like OP10_NAME / OP20_CONTENT via
        nx_set_attribute, then export the card.
        """
        return AttributeListResult(**await call("nx_list_attributes", {}))

    @mcp.tool()
    async def nx_set_component_attribute(
        component: str, name: str, value: str, save: bool = False
    ) -> ComponentAttrResult:
        """Set a string attribute on a CHILD PART of the assembly (BOM/明细表
        data upstream).

        ``component`` matches the instance name from nx_list_assembly (or the
        part file basename); ambiguous matches are rejected. The attribute is
        written to the child PART (prototype) - exactly what nx_list_assembly
        and nx_export_bom_csv read - with read-back verification. save=True
        also saves the child .prt file (session edits do not persist
        otherwise). The write affects every instance of that part (qty>1
        shares the prototype). Typical names: 材料 / 图号 / 名称.
        """
        return ComponentAttrResult(
            **await call(
                "nx_set_component_attribute",
                {
                    "component": component,
                    "name": name,
                    "value": value,
                    "save": bool(save),
                },
            )
        )

    @mcp.tool()
    async def nx_import_attributes_csv(
        path: str, save: bool = False
    ) -> ImportAttrsResult:
        """Batch-import part attributes from a CSV file (Excel 属性表批量进
        装配 - the data upstream of nx_export_bom_csv / title blocks).

        First column (or one named component/name/instance/零件/组件) is the
        component id (instance name or part file basename from
        nx_list_assembly); every remaining column becomes one string attribute
        (header = attribute title, e.g. 材料/图号; empty cells are skipped).
        utf-8-sig is read so Excel-exported Chinese files work. Unknown
        components are warnings, not failures - the rest still imports.
        save=True passes through to nx_set_component_attribute (writes child
        .prt files to disk).
        """
        # pure-Python file tool convention (same as nx_export_bom_csv /
        # nx_export_process_card): os.path.abspath, not workspace-resolved
        csv_path = os.path.abspath(path)

        def _bad_csv(message: str) -> MCPToolError:
            err = NXToolError("NX_BAD_CSV_FORMAT", message)
            return MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))

        try:
            with open(csv_path, "r", newline="", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                if not reader.fieldnames:
                    raise _bad_csv("CSV file has no header row")
                fieldnames = list(reader.fieldnames)
                key_col = None
                for cand in ("component", "name", "instance", "零件", "组件"):
                    if cand in fieldnames:
                        key_col = cand
                        break
                if key_col is None:
                    raise _bad_csv(
                        "CSV needs a component column (component/name/"
                        "instance/零件/组件), got headers: " + ", ".join(fieldnames)
                    )
                attr_cols = [c for c in fieldnames if c != key_col and c]
                if not attr_cols:
                    raise _bad_csv(
                        "CSV needs at least one attribute column besides " + key_col
                    )
                records: list[dict[str, str]] = []
                for i, row in enumerate(reader, start=2):  # line 1 is the header
                    comp = (row.get(key_col) or "").strip()
                    if not comp:
                        continue  # blank separator line
                    attrs = {}
                    for col in attr_cols:
                        val = (row.get(col) or "").strip()
                        if val:
                            attrs[col] = val
                    if not attrs:
                        continue
                    records.append({"component": comp, "attrs": attrs,
                                    "line": i})
        except OSError as ose:
            err = NXToolError("NX_CSV_IO_ERROR", f"cannot read {csv_path}: {ose}")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err

        imported = 0
        failed = 0
        rows: list[dict[str, Any]] = []
        for rec in records:
            entry: dict[str, Any] = {
                "component": rec["component"],
                "attrs": rec["attrs"],
                "ok": False,
                "error": "",
            }
            try:
                for attr_name, attr_value in rec["attrs"].items():
                    await call(
                        "nx_set_component_attribute",
                        {
                            "component": rec["component"],
                            "name": attr_name,
                            "value": attr_value,
                            "save": bool(save),
                        },
                    )
                entry["ok"] = True
                imported += 1
            except MCPToolError as err:
                # call() wraps NXToolError into MCPToolError with a JSON
                # envelope in args[0] ({status/code/message/...})
                failed += 1
                try:
                    entry["error"] = json.loads(err.args[0]).get("message", "")
                except Exception:
                    entry["error"] = str(err)
            rows.append(entry)

        message = (
            "imported %d attribute row(s) from %s" % (imported, csv_path)
        )
        if failed:
            message += "; %d row(s) failed" % failed
        return ImportAttrsResult(
            status="success", imported=imported, failed=failed,
            rows=rows, message=message,
        )

    @mcp.tool()
    async def nx_move_component(
        component: str,
        dx: float,
        dy: float,
        dz: float,
        rot: dict[str, float] | None = None,
        save: bool = False,
    ) -> ComponentMoveResult:
        """Reposition a component in the assembly (夹具/合件装配放置).

        ``component`` matches the instance name (nx_list_assembly) or the part
        file basename; dx/dy/dz is the DISPLACEMENT vector in assembly
        coordinates. rot={xx,xy,xz,yx,yy,yz,zx,zy,zz} optionally applies an
        incremental rotation as a row-major right-handed orthonormal matrix
        (rounded input tolerated to 1e-4). The read-back origin must have
        moved by exactly the asked delta - a component that did not land
        where asked is an error. save=True saves the parent assembly. The
        response echoes the post-move origin/orientation."""
        params: dict[str, Any] = {
            "component": component, "dx": dx, "dy": dy, "dz": dz,
            "save": bool(save),
        }
        if rot is not None:
            for key in ("xx", "xy", "xz", "yx", "yy", "yz", "zx", "zy", "zz"):
                if not isinstance(rot, dict) or key not in rot:
                    _bad_wcs(
                        f"rot must be a dict with 9 keys"
                        f" xx/xy/xz/yx/yy/yz/zx/zy/zz (missing {key!r})"
                    )
            params["rot"] = rot
        return ComponentMoveResult(**await call("nx_move_component", params))

    @mcp.tool()
    async def nx_list_component_faces(component: str) -> ComponentFaceListResult:
        """List the faces of a component's prototype part (constraint
        reference addressing, 约束参考面清单).

        Faces are indexed f0..fN flat over the prototype's solid bodies - the
        SAME index space nx_create_constraint's ``<component>:f<i>``
        references use. Per face: solid face type + UF type + param-span
        center point/normal (model space, mm) + edge count, so an agent can
        pick "top of plate B" vs "bottom of plate B" by center/normal instead
        of guessing. The component part must be loaded (nx_add_component
        loads fully; manually assembled parts need nx_open_part on the child
        first)."""
        return ComponentFaceListResult(
            **await call("nx_list_component_faces", {"component": component})
        )

    @mcp.tool()
    async def nx_list_component_edges(component: str) -> ComponentEdgeListResult:
        """List the edges of a component's prototype part (circular-edge
        constraint addressing, 圆弧边参考).

        Edges are indexed e0..eN flat over the prototype's solid bodies - the
        SAME index space nx_create_constraint's ``<component>:e<i>``
        references use. Concentric between two CIRCULAR EDGES is the
        GUI-equivalent route for pin-into-hole: face->face concentric fails
        with CannotSolve even between two analytic cylinders (live-probed),
        edge->edge solves. Per edge: type (Linear/Circle/...), both
        vertices, length; closed circles report arc center + radius when NX
        accepts the UF query."""
        return ComponentEdgeListResult(
            **await call("nx_list_component_edges", {"component": component})
        )

    @mcp.tool()
    async def nx_create_constraint(
        ctype: str,
        ref1: str,
        ref2: str = "",
        offset: float | None = None,
        angle: float | None = None,
        save: bool = False,
    ) -> ConstraintResult:
        """Create and SOLVE one assembly positioning constraint (装配约束).

        ``ctype``: touch(贴合/对齐)|concentric(同轴)|fix(固定)|distance(距离)|
        parallel(平行)|perpendicular(垂直)|center12|center22|angle(角度)|fit|
        orient_angle|bond - NX12's .NET enum has no TouchAlign, "touch" IS
        the GUI touch-align. ``fix`` takes ONE reference (the component to
        pin, bare ``<component>``); every other type takes two.

        Reference syntax: ``<component>:f<i>`` (prototype face, indices from
        nx_list_component_faces), ``<component>`` (bare, fix only),
        ``BODY_<n>:f<i>`` (work part body face), ``PLANE_<n>`` /
        ``AXIS_<n>`` (registered datums - the recommended way to constrain
        against fixture datum faces without AI face picking). ``offset`` is
        the distance value in mm (distance only), ``angle`` the value in
        degrees (angle/orient_angle only).

        The loader solves on EndAssemblyConstraints and READS BACK the solver
        status: success only on Solved, anything else is an error (and the
        failed constraint is deleted again). origins_before/origins_after
        echo each referenced component's placement origin so you can see
        whether the solver moved the component. save=True saves the
        assembly. Re-run nx_list_constraints to see the created constraint
        (c<i> index / journal id feed nx_delete_constraint)."""
        canon = _resolve_constraint_type(ctype)
        r1 = _resolve_constraint_ref(ref1)
        params: dict[str, Any] = {"type": canon, "ref1": r1, "save": bool(save)}
        if canon == "fix":
            if ref2:
                _bad_constraint("fix takes exactly one reference (the bare component)")
        else:
            if not ref2:
                _bad_constraint(f"constraint type {canon} needs two references ref1+ref2")
            params["ref2"] = _resolve_constraint_ref(ref2)
        if offset is not None:
            if canon != "distance":
                _bad_constraint("offset= only applies to distance constraints")
            params["offset"] = float(offset)
        if angle is not None:
            if canon not in ("angle", "orient_angle"):
                _bad_constraint("angle= only applies to angle/orient_angle constraints")
            params["angle"] = float(angle)
        return ConstraintResult(**await call("nx_create_constraint", params))

    @mcp.tool()
    async def nx_list_constraints() -> ConstraintListResult:
        """List all assembly positioning constraints of the active part
        (约束清单).

        Each row: c<i> index (this listing's order - feeds
        nx_delete_constraint), journal id (stable address), type, NX solver
        status, offset value when set, and the references as NX read them
        back (movable object + geometry). Use this to verify what was
        created and what state the solver reports."""
        return ConstraintListResult(**await call("nx_list_constraints", {}))

    @mcp.tool()
    async def nx_delete_constraint(
        constraint: str, save: bool = False
    ) -> OperationResult:
        """Delete one assembly positioning constraint.

        ``constraint`` is the c<i> index from nx_list_constraints or the
        constraint's JournalIdentifier. Deletion goes through the NX update
        manager delete list (NX12 has no direct constraint Delete) and the
        read-back verifies the constraint is really gone from the positioner
        collection. save=True saves the assembly."""
        params: dict[str, Any] = {"constraint": constraint, "save": bool(save)}
        return OperationResult(**await call("nx_delete_constraint", params))

    @mcp.tool()
    async def nx_measure_distance(
        body_id: str = "",
        edge_index_1: int = 0,
        edge_index_2: int = 0,
        object1: str = "",
        object2: str = "",
    ) -> OperationResult:
        """Measure the minimum 3D distance between two objects.

        This is a QUERY: no annotation is created. It returns the numeric
        distance (mm) plus the two closest points, so an agent can verify
        geometry instead of guessing.

        Preferred form: ``object1``/``object2`` specifiers - ``"BODY_1"``
        (whole solid, e.g. part-to-fixture clearance), ``"BODY_1:f3"``
        (face, 0-based from nx_list_faces - wall thickness / opening
        width), ``"BODY_1:e5"`` (edge, 0-based from nx_list_edges). The
        legacy ``body_id`` + two edge indices still works.
        """
        return OperationResult(
            **await call(
                "nx_measure_distance",
                {
                    "body_id": body_id,
                    "edge_index_1": edge_index_1,
                    "edge_index_2": edge_index_2,
                    "object1": object1,
                    "object2": object2,
                },
            )
        )

    @mcp.tool()
    async def nx_measure_angle(
        body_id: str = "",
        edge_index_1: int = 0,
        edge_index_2: int = 0,
    ) -> MeasureAngleResult:
        """Measure the angle between two STRAIGHT edges of a body.

        Query only - nothing is created. Returns the angle in degrees in [0,180]
        plus its acute complement in [0,90] (fixture/setup work usually wants the
        acute one). Both indices are 0-based from nx_list_edges; edges must be
        linear (the error names the types when they are not).
        """
        return MeasureAngleResult(
            **await call(
                "nx_measure_angle",
                {
                    "body_id": body_id,
                    "edge_index_1": edge_index_1,
                    "edge_index_2": edge_index_2,
                },
            )
        )

    @mcp.tool()
    async def nx_set_feature_suppressed(feature: str, suppress: bool) -> FeatureSuppressResult:
        """Suppress or unsuppress a feature (intermediate operation models).

        The OP-model workflow: suppress the features added by LATER operations
        to get the intermediate operation-state solid, or unsuppress to bring
        them back. ``feature`` is a 1-based index in the nx_list_features
        order, or a feature name / JournalIdentifier (exact match first, then
        unique case-insensitive substring; ambiguous names are rejected).
        NOTE: feature NAMES are locale-dependent (zh NX reports 拉伸(1) not
        Extrude(1)) - prefer the index or the JournalIdentifier. Idempotent;
        the read-back echoes before/after state and the part-wide suppressed
        count, and a call that leaves the state unchanged is an explicit error
        (some features, e.g. the datum csys, do not support suppression).
        """
        return FeatureSuppressResult(
            **await call(
                "nx_set_feature_suppressed",
                {"feature": feature, "suppress": suppress},
            )
        )

    @mcp.tool()
    async def nx_delete_feature(
        feature: str, cascade: bool = False
    ) -> FeatureDeleteResult:
        """Delete one feature from the work part (AI self-repair: 删错特征重做).

        The modeling counterpart of nx_undo: undo rolls back a visible mark
        (often everything since the last checkpoint), delete removes exactly
        ONE feature and lets the rest of the build stand. ``feature`` is a
        1-based index in the nx_list_features order, or a feature name /
        JournalIdentifier (exact match first, then unique case-insensitive
        substring; ambiguous names are rejected). Deletion goes through the
        Session.UpdateManager (AddObjectsToDeleteList + DoUpdate) - the same
        route as nx_delete_annotation.

        LIVE 2026-11-18: a headless NX delete CASCADES through dependent
        features silently (the GUI asks "delete dependents?", the pipe route
        takes the default) - deleting the base extrude wiped every dependent
        boolean and the whole body. So a feature that reports children is
        REFUSED by default with the children named: delete the children
        first, pass cascade=True to explicitly accept the cascade (a
        multi-feature cascade echoes cascade=True plus the real
        features_before/after so the damage is visible), or
        nx_set_feature_suppressed to hide geometry without deleting.
        Verified by counting - a delete that leaves the feature in the tree
        is an error, never a silent success.
        """
        return FeatureDeleteResult(
            **await call(
                "nx_delete_feature",
                {"feature": feature, "cascade": cascade},
            )
        )

    @mcp.tool()
    async def nx_check_interference(
        asm: bool = False,
        collection_one: str = "",
        collection_two: str = "",
        zone_mm: float = 0.0,
        keep_set: bool = False,
    ) -> InterferenceResult:
        """Check interference / clearance between bodies or assembly parts.

        装配干涉检查 - a QUERY: reports interference pairs and cleans the
        analysis set up afterwards (keep_set=True leaves it for inspection).
        Default (bodies mode): all solid bodies of the work part.
        collection_one / collection_two: comma-separated BODY ids to restrict
        the check; both given -> cross-set pairs only
        (e.g. workpiece vs fixture). asm=True: pairs among the LEAF components
        of the work part assembly (component names are reported). zone_mm > 0
        additionally flags pairs closer than the zone as SOFT clearance
        violations; 0 (default) reports only HARD/TOUCH/containment. items
        lines look like "HARD BODY_1 BODY_2 depth=12.5" or "SOFT A B
        clearance<2". Max 60 objects per call - subset with collections first
        for large assemblies.
        """
        return InterferenceResult(
            **await call(
                "nx_check_interference",
                {
                    "asm": asm,
                    "collection_one": collection_one,
                    "collection_two": collection_two,
                    "zone_mm": zone_mm,
                    "keep_set": keep_set,
                },
            )
        )

    @mcp.tool()
    async def nx_save_part_as(path: str) -> SaveAsResult:
        """Save the active part to a new file (另存工序件).

        The work part switches to the new file (same as interactive File >
        Save As) - subsequent tools operate on the copy, the original file
        stays as it was. Use it to cut intermediate operation-state parts from
        one master model (OP10 blank / OP20 semi-finished / ...), typically
        together with nx_set_feature_suppressed. Path is workspace-resolved
        and must not contain spaces (same wire restriction as nx_open_part).
        """
        return SaveAsResult(**await call("nx_save_part_as", {"path": resolve_path(path)}))

    @mcp.tool()
    async def nx_mass_properties(
        density_kg_m3: float = 7830.0,
        accuracy: float = 0.99,
        per_body: bool = False,
    ) -> MassPropertiesResult:
        """Compute mass properties of all solid bodies in the active part.

        Returns volume (mm^3), surface area (mm^2), centre of gravity (mm) and
        mass (kg) = volume x density. The default density 7830 kg/m^3 is steel;
        override for the actual material (e.g. 2700 aluminium, 7190 cast iron,
        8940 copper, 1150 nylon). Useful for material quoting, blank (毛坯)
        selection and fixture/hoisting planning.

        With per_body=True the ``bodies`` list additionally reports each solid
        separately (multi-cavity dies / multi-operation parts need per-part
        values, not just the sum).
        """
        return MassPropertiesResult(
            **await call(
                "nx_mass_properties",
                {
                    "density_kg_m3": density_kg_m3,
                    "accuracy": accuracy,
                    "per_body": per_body,
                },
            )
        )

    @mcp.tool()
    async def nx_create_section_view(
        parent_view_id: str,
        cut_x1: float,
        cut_y1: float,
        cut_x2: float,
        cut_y2: float,
        pos_x: float,
        pos_y: float,
        scale: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 1.0,
        arrow_dx: float | None = None,
        arrow_dy: float | None = None,
        step_dx: float | None = None,
        step_dy: float | None = None,
        view_name: str = "",
    ) -> OperationResult:
        """Create a simple (straight) SECTION view of a parent view (剖视图).

        The cut segment runs from (cut_x1, cut_y1) to (cut_x2, cut_y2) in SHEET
        coordinates (mm, origin bottom-left) across the parent view - it is
        drawn as a member-view line, then UF_DRAW_create_simple_sxview builds
        the section line + view. The section view is placed at (pos_x, pos_y)
        on the sheet. Defaults (verified live): step direction = the cut-line
        direction, arrow direction = the perpendicular viewing direction
        (pointing left of the x1,y1 -> x2,y2 run). Override arrow_dx/dy (or
        step_dx/dy) to flip the viewing side; NX rejects parallel step/arrow
        vectors, so never set both to the cut-line direction. scale is
        relative to the parent view (1.0 = same).
        """
        params: dict[str, Any] = {
            "parent_view_id": parent_view_id,
            "cut_x1": cut_x1,
            "cut_y1": cut_y1,
            "cut_x2": cut_x2,
            "cut_y2": cut_y2,
            "pos_x": pos_x,
            "pos_y": pos_y,
        }
        if scale != 1.0:
            params["scale"] = scale
        if arrow_dx is not None and arrow_dy is not None:
            params["arrow_dx"], params["arrow_dy"] = arrow_dx, arrow_dy
        if step_dx is not None and step_dy is not None:
            params["step_dx"], params["step_dy"] = step_dx, step_dy
        if view_name:
            params["view_name"] = view_name
        return OperationResult(**await call("nx_create_section_view", params))

    @mcp.tool()
    async def nx_add_section_segment(
        view_id: str,
        cut_x1: float,
        cut_y1: float,
        cut_x2: float,
        cut_y2: float,
    ) -> OperationResult:
        """Add one more cut segment to a section view's section line (阶梯剖).

        Turns an existing simple section view (from nx_create_section_view)
        into a stepped section: the new cut runs from (cut_x1, cut_y1) to
        (cut_x2, cut_y2) in SHEET coordinates across the parent view, and NX
        auto-inserts the bend and updates the section view. Add segments in
        the order the plate is cut through; arrows follow the original view.
        """
        return OperationResult(
            **await call(
                "nx_add_section_segment",
                {
                    "view_id": view_id,
                    "cut_x1": cut_x1,
                    "cut_y1": cut_y1,
                    "cut_x2": cut_x2,
                    "cut_y2": cut_y2,
                },
            )
        )

    @mcp.tool()
    async def nx_create_revolved_section(
        parent_view_id: str,
        rot_x: float,
        rot_y: float,
        leg1_x: float,
        leg1_y: float,
        leg2_x: float,
        leg2_y: float,
        pos_x: float,
        pos_y: float,
        section_type: Literal["revolved", "half"] = "revolved",
        scale: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 1.0,
        view_name: str = "",
    ) -> DrawingViewResult:
        """Create a REVOLVED (or half) SECTION view of a parent view (旋转剖/半剖).

        For disc/plate parts whose holes or pockets sit on different rays of a
        common centre: the section line is two legs from the rotation point
        (rot_x, rot_y) - leg 1 through (leg1_x, leg1_y), leg 2 through
        (leg2_x, leg2_y), all in SHEET coordinates across the parent view.
        NX rotates leg 2 into leg 1's cutting plane (展开), so both cuts land
        in ONE section view placed at (pos_x, pos_y). section_type "half"
        gives 半剖 (SectionLineType.Half, same builder property). The two leg
        rays must not be collinear. The response carries the NX section-line
        type readback - RevolvedSxline / HalfSxline is the acceptance
        fingerprint (the UF route could never upgrade a section line past
        Stepped, 受阻项 §7). Route: GUI-verified SectionViewBuilder
        (work/journal_capture/revolved_section.cs).

        Implementation note (live-pinned 2026-11-12): the builder stores leg
        points RELATIVE to the parent view's drawing reference point while the
        rotation point is absolute - this tool converts sheet coordinates for
        you, so give everything in absolute sheet coordinates. Plain smart
        points are used (the section line does not follow model geometry
        edits; rebuild the view after model changes).
        """
        return DrawingViewResult(
            **await call(
                "nx_create_revolved_section",
                {
                    "parent_view_id": parent_view_id,
                    "rot_x": rot_x,
                    "rot_y": rot_y,
                    "leg1_x": leg1_x,
                    "leg1_y": leg1_y,
                    "leg2_x": leg2_x,
                    "leg2_y": leg2_y,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "section_type": section_type,
                    "scale": scale,
                    "view_name": view_name,
                },
            )
        )

    @mcp.tool()
    async def nx_create_auxiliary_view(
        parent_view_id: str,
        face_ref: str = "",
        hinge_dx: float | None = None,
        hinge_dy: float | None = None,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        scale: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 1.0,
        view_name: str = "",
        flip: bool = False,
    ) -> DrawingViewResult:
        """Create an AUXILIARY view of a parent view (辅助视图/斜视图).

        Exactly one hinge source: ``face_ref`` = "BODY_<n>:f<i>" (a model
        face, e.g. an inclined/chamfer face - the hinge/fold line is that
        face's in-plane horizontal direction n x z), or ``hinge_dx``/``hinge_dy``
        = an explicit fold direction in SHEET coordinates. The view is placed
        at (pos_x, pos_y) on the far side of the fold (NX aligns along the
        fold's perpendicular; give the placement point roughly there).
        scale is relative to the parent view (1.0 = same); flip=1 reverses
        the fold direction.

        SEMANTICS (live-pinned 2026-11-12): NX flattens the hinge line to its
        sheet projection, so the view shows the part seen perpendicular to
        that sheet direction (an unfolded elevation-family view at the fold's
        yaw). For a TILTED face this is NOT the true shape (斜面实形) - the
        NX12 projected-view builders ignore every 3D orientation route
        (six variants probed, 受阻项 §5); a GUI journal capture (人工操作待办
        J8) is the recorded way to crack that. For true cross-section
        dimensions of an inclined face, prefer nx_create_revolved_section or
        sketch+extrude section geometry. Route: GUI-verified
        ProjectedViewBuilder + HingeLine.Defined (work/journal_capture/
        aux_view.cs); the old UFDraw.AddAuxiliaryView route ("点必须是一个
        智能点") is retired.
        """
        params: dict[str, Any] = {
            "parent_view_id": parent_view_id,
            "pos_x": pos_x,
            "pos_y": pos_y,
            "scale": scale,
            "view_name": view_name,
            "flip": flip,
        }
        if face_ref:
            params["face_ref"] = face_ref
        elif hinge_dx is not None and hinge_dy is not None:
            params["hinge_dx"], params["hinge_dy"] = hinge_dx, hinge_dy
        else:
            raise ValueError("nx_create_auxiliary_view needs face_ref or hinge_dx/hinge_dy")
        return DrawingViewResult(**await call("nx_create_auxiliary_view", params))

    @mcp.tool()
    async def nx_create_id_symbol(
        symbol_type: Literal[
            "circle",
            "divcir",
            "tri",
            "triup",
            "square",
            "divsqr",
            "hexagon",
            "divhex",
            "quadrant",
            "roundbox",
            "underline",
        ] = "circle",
        pos_x: float = 20.0,
        pos_y: float = 20.0,
        size: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 10.0,
        upper_text: str = "",
        lower_text: str = "",
    ) -> OperationResult:
        """Create an ID symbol (球标/零件序号气泡) on the current drawing sheet.

        ``circle`` (divided=divcir), triangles (tri/triup), squares, hexagons,
        rounded box... - the part-callout balloon of assembly process drawings;
        pair it with nx_list_assembly / nx_export_bom_csv so the balloon number
        and the BOM row agree. Position is sheet coordinates (mm), size is the
        symbol diameter/width (mm, default 10). upper_text goes into the upper
        slot (spaces allowed), lower_text into the lower slot (single token).
        """
        params: dict[str, Any] = {
            "symbol_type": symbol_type,
            "pos_x": pos_x,
            "pos_y": pos_y,
        }
        if size != 10.0:
            params["size"] = size
        if upper_text:
            params["upper_text"] = upper_text
        if lower_text:
            params["lower_text"] = lower_text
        return OperationResult(**await call("nx_create_id_symbol", params))

    @mcp.tool()
    async def nx_create_datum_symbol(
        letter: Annotated[str, Field(min_length=1, max_length=2)],
        pos_x: float,
        pos_y: float,
        leader_view_id: str = "",
        leader_body_id: str = "",
        leader_edge_index: int = -1,
        leader_side: Literal["", "left", "right"] = "",
    ) -> OperationResult:
        """Create a datum feature symbol (基准符号) on the current drawing sheet.

        The GD&T datum-letter frame (GB/T 17851 / ISO 5459): a square box with
        the datum letter, e.g. [A]. Pair it with form/position tolerance
        annotations - a datum is meaningless without a tolerance frame that
        references it. letter is uppercased (1-2 characters), pos_x/pos_y are
        sheet coordinates (mm).

        Optional leader line: pass leader_view_id + leader_body_id +
        leader_edge_index together (edge from nx_list_edges) and the frame
        attaches with a Gb-style leader to that edge inside the view; without
        them the symbol is standalone - put it on the extension line of a
        dimension or next to the surface edge.
        """
        params: dict[str, Any] = {"letter": letter, "pos_x": pos_x, "pos_y": pos_y}
        if leader_view_id:
            params["leader_view_id"] = leader_view_id
        if leader_body_id:
            params["leader_body_id"] = leader_body_id
        if leader_edge_index >= 0:
            params["leader_edge_index"] = leader_edge_index
        if leader_side:
            params["leader_side"] = leader_side
        return OperationResult(**await call("nx_create_datum_symbol", params))

    @mcp.tool()
    async def nx_create_gdt_frame(
        characteristic: str,
        tolerance: str,
        pos_x: float,
        pos_y: float,
        datum_primary: str = "",
        datum_secondary: str = "",
        datum_tertiary: str = "",
        zone_shape: Literal["none", "diameter", "spherical", "square"] = "none",
        material_modifier: Literal["none", "mmc", "lmc", "rfs"] = "none",
        leader_view_id: str = "",
        leader_body_id: str = "",
        leader_edge_index: int = -1,
        leader_side: Literal["", "left", "right"] = "",
    ) -> OperationResult:
        """Create a feature control frame (形位公差框, GD&T) on the drawing sheet.

        The geometric-tolerance frame of process drawings (GB/T 1182 /
        ISO 1101): characteristic symbol + tolerance value + up to three datum
        letters, e.g. |⏀|Ø0.05|A|B(C)|. characteristic accepts the 14 GB/T
        names in Chinese (直线度/平面度/圆度/圆柱度/线轮廓度/面轮廓度/倾斜度/
        垂直度/平行度/位置度/同轴度/对称度/圆跳动/全跳动) or English enum
        names (case-insensitive, e.g. flatness, position, totalrunout).
        tolerance is the value text, e.g. "0.02". zone_shape=diameter puts the
        Ø symbol in front of the value (axial holes/axis zones); material
        modifier applies to the tolerance ( mmc/lmc ). Datum letters are
        uppercased single characters, e.g. datum_primary="A". pos_x/pos_y are
        sheet coordinates (mm).

        Optional leader line pointing at the toleranced feature: pass
        leader_view_id + leader_body_id + leader_edge_index together (edge
        from nx_list_edges) - the frame connects to that edge with a filled
        arrow; without them placement is standalone - put it under the
        dimension line it controls, then pair it with
        nx_create_datum_symbol for referenced datums.
        """
        key = _FCF_CHARACTERISTIC_ALIASES.get(characteristic.strip())
        if key is None:
            key = characteristic.strip().lower().replace(" ", "")
        params: dict[str, Any] = {
            "characteristic": key,
            "tolerance": tolerance.strip(),
            "pos_x": pos_x,
            "pos_y": pos_y,
            "datum_primary": datum_primary.strip().upper(),
            "datum_secondary": datum_secondary.strip().upper(),
            "datum_tertiary": datum_tertiary.strip().upper(),
            "zone_shape": zone_shape,
            "material_modifier": material_modifier,
        }
        if leader_view_id:
            params["leader_view_id"] = leader_view_id
        if leader_body_id:
            params["leader_body_id"] = leader_body_id
        if leader_edge_index >= 0:
            params["leader_edge_index"] = leader_edge_index
        if leader_side:
            params["leader_side"] = leader_side
        return OperationResult(**await call("nx_create_gdt_frame", params))

    @mcp.tool()
    async def nx_create_weld_symbol(
        weld_type: str,
        pos_x: float,
        pos_y: float,
        weld_size: str = "",
        side: Literal["arrow", "other", "both"] = "arrow",
        length_pitch: str = "",
        tail: Literal["none", "tail", "box"] = "none",
        contour: str = "",
        finish: str = "",
        standard: Literal["gb", "iso", "ansi", "din", "jis", "eskd"] = "gb",
    ) -> OperationResult:
        """Create a welding symbol (焊接符号, GB/T 324 / ISO 2553) on the sheet.

        weld_type accepts Chinese GB names (角焊缝 / I形 / V形 / 单边V形 /
        K形 / U形 / 单边U形 / 塞焊 / 槽焊 / 点焊 / 缝焊 / 卷边 / 封底焊) or
        English enum names (fillet, squarebutt, vbutt, bevelbutt, kgroove,
        ubutt, jbutt, plugslot, spot, seam, flarev, flarebevel, backing, ...).
        weld_size is the fillet/groove size text, e.g. "5" (⌒5 in the symbol).
        side selects which leg of the reference line carries the symbol:
        arrow (箭头侧) / other (非箭头侧) / both - an X-groove (X形坡口) is
        side="both" with weld_type="vbutt". length_pitch adds the intermittent
        weld data, e.g. "3x50" (3 段 x 每段 50). tail=tail adds the reference
        tail for notes; contour 凸面/凹面/平面 and finish 打磨/机加工/锤击
        accept Chinese or English names. standard defaults to gb (GB/T 324);
        pos_x/pos_y are sheet coordinates (mm), standalone placement like the
        GD&T frame (no leader). weld_size / length_pitch must not contain
        spaces (tokenised pipe protocol).
        """
        wtype = _WELD_TYPE_ALIASES.get(weld_type.strip())
        if wtype is None:
            wtype = weld_type.strip().lower().replace(" ", "")
        contour_key = _WELD_CONTOUR_ALIASES.get(contour.strip()) or contour.strip().lower()
        finish_key = _WELD_FINISH_ALIASES.get(finish.strip()) or finish.strip().lower()
        return OperationResult(
            **await call(
                "nx_create_weld_symbol",
                {
                    "weld_type": wtype,
                    "weld_size": weld_size.strip(),
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "side": side,
                    "length_pitch": length_pitch.strip(),
                    "tail": tail,
                    "contour": contour_key,
                    "finish": finish_key,
                    "standard": standard,
                },
            )
        )



    @mcp.tool()
    async def nx_delete_view(view_id: str) -> OperationResult:
        """Delete a drafting view from its sheet (removes the view itself).

        view_id follows nx_list_drafting_views conventions (index, name or
        journal id). Section views also lose their section line. Use before
        re-placing or re-annotating a drawing - NX keeps no recycle bin, so
        verify the view_id first.
        """
        return OperationResult(**await call("nx_delete_view", {"view_id": view_id}))

    @mcp.tool()
    async def nx_list_assembly() -> AssemblyListResult:
        """List the active part's component assembly tree, flattened.

        One row per component INSTANCE: level (1 = top), instance name,
        display name, child part file path (when loaded), number of own
        children, qty (total instances of the same prototype part in the
        whole assembly) and attributes (the prototype part's string user
        attributes - set 材料/MATERIAL or 图号/DB_PART_NO via nx_set_attribute
        on each child part first). This is the raw BOM / 明细表 data a
        process routing table (工艺路线表) is built from; use
        nx_export_bom_csv to write it out.
        """
        return AssemblyListResult(**await call("nx_list_assembly", {}))

    @mcp.tool()
    async def nx_add_component(
        child_part: str,
        instance_name: str = "",
        refset: str = "MODEL",
        position: Point3D | None = None,
        layer: int = 0,
    ) -> ComponentAddResult:
        """Add an existing part file as a component of the active assembly.

        The active part (nx_open_part on the assembly root first) gains one
        component instance of ``child_part``. position is an optional
        {"x","y","z"} placement origin in mm (default 0,0,0); layer follows NX
        convention (0 = keep the child's original layers, -1 = work layer, >0
        a fixed layer); refset defaults to "MODEL". instance_name defaults to
        the child file name without extension. Verification: the result reports
        the assembly's direct child count after the add, so a silent no-op is
        detectable by comparing calls.

        After adding components run nx_save_part on the assembly root, then
        nx_list_assembly / nx_export_bom_csv to verify the tree and BOM.
        Paths must not contain spaces (tokenised pipe protocol, same as
        nx_open_part). Positioning is by placement origin only - constrain
        the placed components with nx_create_constraint afterwards (faces:
        nx_list_component_faces, datums: PLANE_<n>/AXIS_<n>).
        """
        params: dict[str, Any] = {
            "child_part": child_part,
            "refset": refset,
            "layer": layer,
        }
        if instance_name:
            params["instance_name"] = instance_name
        if position is not None:
            params["position"] = {"x": position.x, "y": position.y, "z": position.z}
        return ComponentAddResult(**await call("nx_add_component", params))

    @mcp.tool()
    async def nx_create_explosion(name: str = "") -> ExplosionResult:
        """Create a named assembly explosion state (爆炸视图).

        The active part must be an assembly (add components with
        nx_add_component first); name must be unique in the part and defaults
        to EXPLOSION_<n>. The explosion starts with every component in its
        assembled position - move components with nx_explode_component, list
        states with nx_list_explosions, and attach one to a drafting view via
        nx_create_projected_view(explosion=...) to render it on the sheet.
        """
        params: dict[str, Any] = {}
        if name:
            params["name"] = name
        return ExplosionResult(**await call("nx_create_explosion", params))

    @mcp.tool()
    async def nx_explode_component(
        explosion: str,
        component: str,
        dx: float,
        dy: float,
        dz: float,
    ) -> ExplosionResult:
        """Explode one assembly component by a translation (dx, dy, dz) in mm.

        component is the instance name as shown by nx_list_assembly
        (case-insensitive). The translation accumulates with the component's
        parents' explosion offsets. The message echoes the transform NX
        actually stored (status + translation), so a convention mismatch
        surfaces immediately instead of at PDF time. Undo one component with
        nx_unexplode_component; the explosion only affects views that
        reference it (nx_create_projected_view explosion=...).
        """
        return ExplosionResult(
            **await call(
                "nx_explode_component",
                {"explosion": explosion, "component": component,
                 "dx": dx, "dy": dy, "dz": dz},
            )
        )

    @mcp.tool()
    async def nx_unexplode_component(explosion: str, component: str) -> ExplosionResult:
        """Move one component back to its assembled position in an explosion."""
        return ExplosionResult(
            **await call(
                "nx_unexplode_component",
                {"explosion": explosion, "component": component},
            )
        )

    @mcp.tool()
    async def nx_list_explosions() -> ExplosionListResult:
        """List the named explosion states of the active part."""
        return ExplosionListResult(**await call("nx_list_explosions", {}))

    @mcp.tool()
    async def nx_refset_add_bodies(name: str = "MODEL") -> OperationResult:
        """Put every solid body of the work part into a named reference set.

        Assembly components display their child part through the referenced
        refset (nx_add_component defaults to MODEL). A child part whose
        bodies are in no refset shows up as an EMPTY component: the assembly
        drawing renders blank. Run this on the CHILD part before
        nx_add_component (then nx_save_part). Creates the refset when missing
        or adds the bodies to the existing one.
        """
        params: dict[str, Any] = {"name": name} if name else {}
        return OperationResult(**await call("nx_refset_add_bodies", params))

    @mcp.tool()
    async def nx_create_stock(
        mode: Literal["box", "cyl"],
        body_id: str = "",
        allowance: float = 2.0,
        axis: str = "auto",
        dia: float = 0.0,
        length: float = 0.0,
    ) -> StockResult:
        """Create a machining blank (毛坯) around a body's bounding box.

        mode=box wraps the body in a block grown by ``allowance`` on every
        side. mode=cyl wraps it in a cylinder along ``axis`` (x/y/z, default
        auto = longest bbox dimension, z preferred on ties for turned parts):
        the diameter covers the cross-section BBOX DIAGONAL (safe for square
        sections, generous on round shafts - pass ``dia=`` for exact standard
        bar stock, then no radial allowance is added) and ``length`` overrides
        the extent (no axial allowance added either). Both volumes come back
        plus the material utilization pct (part/stock) for stock allowance
        checks. The blank is a new solid body registered as BODY_<n>; model
        coordinates in mm. Returns utilization null when a volume is
        unavailable. Read nx_mass_properties / nx_list_holes for the part data
        first if you need it.
        """
        params: dict[str, Any] = {"mode": mode, "allowance": allowance}
        if body_id:
            params["body_id"] = body_id
        if axis and axis != "auto":
            params["axis"] = axis
        if dia > 0.0:
            params["dia"] = dia
        if length > 0.0:
            params["length"] = length
        return StockResult(**await call("nx_create_stock", params))

    @mcp.tool()
    async def nx_create_table(
        pos_x: float,
        pos_y: float,
        cells: str,
        col_width: float = 0.0,
        row_height: float = 0.0,
        header: bool = False,
        head_loc: Literal["top", "bottom", "none"] = "bottom",
        font: str = "",
        allow_cjk: bool = False,
    ) -> TableResult:
        """Create a tabular note (表格注解) on the current drawing sheet.

        ``cells`` is rows separated by ``|`` and columns by ``,`` - e.g.
        "NO,DIA,DEPTH|1,8,15|2,10,20"; cell text may contain spaces but NOT
        newlines or leading cw=/rh=/font=/header= (they would be eaten as
        options). All rows must have the same column count (1..50 rows,
        **1..5 cols** - NX12 UF_TABNOT fatal-errors the whole NX session
        (e0434352) on >=6 column grids: probed 2026-11-15 shift 32, any
        width/position/header; the loader rejects 6+ columns, split wide
        data into two tables). Sheet coordinates in mm; defaults
        col_width=20, row_height=6 when 0. ``header`` marks the first row as
        header row; it renders at the BOTTOM of the table (NX default).
        head_loc="top"/"none" are rejected by the loader - tables with
        HeaderLocation Above/None do NOT render in NX12 drafting (probed
        2026-11-07; see 受阻项调研档案).

        LIMITATION (NX12, probed 2026-11-06): only ASCII cell text renders -
        CJK cells are stored byte-correctly but render as boxes because no
        working cell-font API exists in NX12 (.NET CellPrefs marshal is
        broken, TableEditSettingsBuilder crashes, part preferences do not
        cascade). Non-ASCII cells are rejected unless allow_cjk=True; for
        Chinese labels overlay nx_create_note at cell positions instead.
        ``font`` (e.g. chinesef) sets the part's annotation default lettering
        font BEFORE the table is created - it does not change cell rendering,
        but affects annotations created later in this session.

        The response echoes the first cell text read back from NX (encoding
        self-check). Pair with nx_list_holes / nx_export_bom_csv data to put
        hole tables / parameter tables on the drawing.
        """
        if not allow_cjk and any(ord(ch) > 127 for ch in cells):
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_CJK_CELL_TEXT",
                        "non-ASCII cell text renders as boxes in NX12 tabular "
                        "notes (no working cell-font API; see 受阻项调研档案 "
                        "section 12). Keep cells ASCII - e.g. NO,DIA,DEPTH - or "
                        "pass allow_cjk=True to force it; overlay Chinese labels "
                        "with nx_create_note at cell positions instead.",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        params: dict[str, Any] = {
            "pos_x": pos_x,
            "pos_y": pos_y,
            "cells": cells,
        }
        if allow_cjk:
            params["allow_cjk"] = True
        if col_width > 0.0:
            params["col_width"] = col_width
        if row_height > 0.0:
            params["row_height"] = row_height
        if header:
            params["header"] = True
        if head_loc and head_loc != "bottom":
            params["head_loc"] = head_loc
        if font:
            params["font"] = font
        return TableResult(**await call("nx_create_table", params))

    @mcp.tool()
    async def nx_export_bom_csv(
        path: str,
        fmt: Literal["csv", "xlsx"] = "csv",
    ) -> ExportResult:
        """Export the active part's assembly as a bill of materials (CSV or
        Excel).

        Writes one row per component instance (level, name, display_name,
        part_path, children, qty, material, drawing_no) into the workspace
        file ``path`` (UTF-8 BOM for the CSV, so Excel opens Chinese part
        names correctly). material/drawing_no come from the prototype part's
        user attributes (MATERIAL/材料, DB_PART_NO/图号) when those parts are
        loaded; empty otherwise. The part must be an assembly; plain parts
        export an empty table and error out - check with nx_list_assembly
        first.

        fmt="xlsx" (2026-11-15 shift 32) writes a real .xlsx via the shared
        stdlib-zipfile writer (no spreadsheet dependency): bold frozen
        header, sized columns, worksheet 明细表. The path is normalized for
        xlsx - a .csv suffix is swapped to .xlsx, a missing suffix gets
        .xlsx appended, so the message's path is where the file actually
        went.
        """
        resolved = resolve_path(path)
        if fmt == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        resp = await call("nx_list_assembly", {})
        rows = resp.get("rows") or []
        if not rows:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_EMPTY_ASSEMBLY",
                        "the active part has no components; BOM export needs an assembly",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        writer = _write_bom_xlsx if fmt == "xlsx" else _write_bom_csv
        message = await asyncio.to_thread(writer, resolved, rows)
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_list_holes(body_id: str = "") -> HoleListResult:
        """Scan the model for cylindrical walls: hole vs boss table data.

        One row per cylindrical wall: kind (hole = void on the axis, boss =
        material on the axis), diameter, depth and axis position x/y/z in
        model space (mm). Both analytic cylinder faces (UF type 16) and the
        parametric swept walls this project's nx_hole / sketch-extrude
        booleans produce (UF type 20) are covered via a sampled cylinder fit;
        cones/drill points, fillets, spheres and planar faces are excluded
        (counted in the skipped-by-type message). kind comes from a point
        containment probe at the axis mid-point. full_wall=False flags
        partial walls (cross-drilled or milled flats) - geometry is still
        exact, but verify those positions before use. body_id defaults to
        the first solid body, and the response body_id echoes the body
        that was ACTUALLY scanned (registered BODY_n id, shift 36 - so the
        rows' face_index converts to BODY_n:f<i> addresses without
        guessing; nx_mark_holes_op rides this). Read-only companion of
        nx_export_hole_table_csv; the drafting-side HoleTableBuilder route
        stays blocked (see 交接清单档案).
        """
        params: dict[str, Any] = {}
        if body_id:
            params["body_id"] = body_id
        return HoleListResult(**await call("nx_list_holes", params))

    @mcp.tool()
    async def nx_export_hole_table_csv(
        path: str,
        body_id: str = "",
        group_by: Literal["", "op"] = "",
        fmt: Literal["csv", "xlsx"] = "csv",
    ) -> ExportResult:
        """Export the model's hole table (孔表) as CSV or Excel for process
        sheets.

        Runs nx_list_holes, keeps the kind=hole rows and writes
        hole_no,dia_mm,x_mm,y_mm,z_mm,depth_mm,op,face_index into the
        workspace file ``path`` (UTF-8 BOM for the CSV, so Excel opens it
        correctly). z is the wall mid-height, so a blind hole reads z = hole
        start + depth/2. The message summarizes per-diameter totals (e.g.
        d8x4 d10x1) and counts partial-wall rows that need manual
        verification. Errors out when no hole wall exists - run
        nx_list_holes first to see what the scan classified (bosses are
        excluded).

        Operation grouping (2026-11-17 shift 33): tag the hole walls with
        nx_set_attribute OP <n> face=BODY_n:f<i> (addresses from
        nx_list_holes face_index; all-or-nothing batch), then group_by="op"
        sorts the sheet by that tag - the CSV stays one flat filterable
        table with the op column filled, the xlsx gets one bold section row
        per 工序 (tagged ops ascending, untagged rows last under
        unassigned, hole_no renumbered inside each group). Exporting with
        group_by="op" before any hole is tagged still works - every row
        lands in the unassigned section and the message says so.

        fmt="xlsx" (2026-11-15 shift 32) writes a real .xlsx via the shared
        stdlib-zipfile writer: bold frozen header, sized columns, worksheet
        孔表. The path is normalized for xlsx - a .csv suffix is swapped to
        .xlsx, a missing suffix gets .xlsx appended.
        """
        resolved = resolve_path(path)
        if fmt == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        resp = await call("nx_list_holes", {"body_id": body_id} if body_id else {})
        holes = resp.get("holes") or []
        rows = [h for h in holes if h.get("kind") == "hole"]
        if not rows:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_EMPTY_HOLE_TABLE",
                        "no cylindrical hole wall found (bosses, cones, fillets "
                        "and planar faces are excluded); run nx_list_holes to see "
                        "what the scan classified",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        writer = _write_hole_xlsx if fmt == "xlsx" else _write_hole_csv
        message = await asyncio.to_thread(writer, resolved, rows, group_by)
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_export_dimension_csv(
        path: str,
        fit_only: bool = False,
        fit_code: str = "",
        max_tol_band_mm: float | None = None,
        name_contains: str = "",
        group_by: Literal["", "op"] = "",
        fmt: Literal["csv", "xlsx"] = "csv",
    ) -> ExportResult:
        """Export drawing dimensions as an inspection sheet (检验清单) - CSV
        or Excel - optionally filtered down to the key dimensions (关键尺寸)
        and grouped by operation (工序).

        Runs nx_list_dimensions and writes one row per dimension (columns
        no,name,value_mm,upper_tol_mm,lower_tol_mm,tolerance_type,fit_code,
        op,journal_id; UTF-8 BOM for the CSV, so Excel opens it correctly).
        Signed deviations come straight from the dimension (limits-and-fits
        dimensions carry the deviations NX computed from its ISO tables, e.g.
        H7 -> +0.021/0); the fit_code column repeats the GB/T 1800 code when
        the dimension is in limits-and-fits mode. Pair with
        nx_set_dimension_fit: swap fits on the drawing, re-export, and the
        inspection clerk ticks the new columns. Errors out when the part has
        no dimensions at all.

        Key-dimension filters (2026-11-15 shift 30, combinable; the "no"
        column renumbers the kept rows, journal_id keeps the trace back to
        the drawing):
        - fit_only: only dimensions carrying a limits-and-fits code (配合尺寸);
        - fit_code: case-sensitive substring on the fit code ("H7" keeps H7
          and H7/g6, and does NOT match h7 - the case IS the hole/shaft basis
          distinction in GB/T 1800);
        - max_tol_band_mm: only rows whose tolerance band (upper - lower, mm)
          is within the value - the tight rows a clerk gauges, e.g. 0.05;
        - name_contains: case-insensitive substring on the dimension name.
        When filters are set and nothing matches, the call errors with
        NX_NO_DIMENSIONS_MATCH (an empty sheet would look like a finished
        checklist) and the message carries the pre-filter row count.

        Operation grouping (2026-11-15 shift 31): tag the key dimensions with
        nx_set_attribute OP <n> dim=<addr> (the shift-30 batch addressing,
        e.g. dim:0,2-3 - all-or-nothing), then group_by="op" sorts the sheet
        by that tag: the CSV stays one flat filterable table with the op
        column filled, the xlsx gets one bold section row per 工序 (tagged
        ops ascending, untagged rows last under unassigned). Op values sort
        numerically (5 < 10 < 100). Exporting with group_by="op" before any
        dimension is tagged still works - every row lands in the unassigned
        section and the message says so.

        fmt="xlsx" (shift 31) writes a real .xlsx built with the stdlib
        zipfile (no spreadsheet dependency): bold frozen header, sized
        columns, one worksheet 检验清单. The path is normalized for xlsx -
        a .csv suffix is swapped to .xlsx, a missing suffix gets .xlsx
        appended, so the message's path is where the file actually went.
        """
        resolved = resolve_path(path)
        if fmt == "xlsx":
            # Normalize the extension: a byte-stream xlsx named .csv would
            # look corrupt to the clerk's Excel; keep the message path
            # truthful about where the workbook landed.
            resolved = _normalize_xlsx_path(resolved)
        resp = await call("nx_list_dimensions", {})
        items = resp.get("dimensions") or []
        rows = [r for r in (_parse_dimension_item(i) for i in items) if r]
        if not rows:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_NO_DIMENSIONS",
                        "the active part has no dimensions to export; create "
                        "dimensions first (nx_create_dimension / "
                        "nx_create_diameter_dimension / ...)",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        filtered = (bool(fit_only) or str(fit_code).strip()
                    or max_tol_band_mm is not None
                    or str(name_contains).strip())
        total = None
        if filtered:
            total = len(rows)
            rows = _filter_dimension_rows(
                rows,
                fit_only=bool(fit_only),
                fit_code=str(fit_code),
                max_tol_band_mm=max_tol_band_mm,
                name_contains=str(name_contains),
            )
            if not rows:
                raise MCPToolError(
                    json.dumps(
                        NXToolError(
                            "NX_NO_DIMENSIONS_MATCH",
                            "no dimension matches the key-dimension filter "
                            "(fit_only=%s fit_code='%s' max_tol_band_mm=%s "
                            "name_contains='%s'); the drawing has %d "
                            "dimension(s) - relax the filter."
                            % (bool(fit_only), str(fit_code),
                               max_tol_band_mm, str(name_contains), total),
                        ).as_dict(),
                        ensure_ascii=False,
                    )
                )
        writer = _write_dimension_xlsx if fmt == "xlsx" else _write_dimension_csv
        message = await asyncio.to_thread(
            writer, resolved, rows, total, str(group_by))
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_create_inspection_table(
        pos_x: float,
        pos_y: float,
        fit_only: bool = False,
        fit_code: str = "",
        max_tol_band_mm: float | None = None,
        name_contains: str = "",
        group_by: Literal["", "op"] = "",
        include_name: bool = True,
        col_width: float = 0.0,
        row_height: float = 0.0,
        allow_cjk: bool = False,
    ) -> InspectionTableResult:
        """Put a drawing-side inspection table (检验表) on the current sheet.

        Pure-Python composition: nx_list_dimensions -> the shift-30
        key-dimension filters -> the shift-31 op ordering -> one
        nx_create_table call with ASCII cells, so the检验 clerk reads the
        gauging list straight off the drawing instead of a separate
        spreadsheet. Columns NO,NAME,SIZE_TOL,FIT,OP where SIZE_TOL merges
        nominal and signed deviations into one cell the way the drawing
        annotates it ("25 +0.021/0", zero prints "0"); include_name=False
        drops the NAME column for a 4-column table. Empty fit/op stay blank
        cells. Five columns is the HARD ceiling: NX12 UF_TABNOT
        fatal-errors the whole NX session (e0434352) on >=6 column grids -
        probed 2026-11-15 (shift 32), any width/position/header; the loader
        now rejects 6+ columns outright.

        Filters and grouping mean the same as nx_export_dimension_csv:
        fit_only / fit_code / max_tol_band_mm / name_contains narrow to the
        key dimensions, group_by="op" orders the rows by the op tag stamped
        with nx_set_attribute OP <n> dim=<addr> (tagged ops ascending,
        untagged last - the op column carries the group).

        NX12 cell rules (see nx_create_table): cell text is split on ',' and
        '|', so names containing them are rewritten (',' -> ';') and counted
        in names_sanitized. NX12 renders only ASCII cell text - a CJK name
        is replaced by a DIM<n> placeholder and counted in names_replaced
        unless allow_cjk=True forwards the raw text (stored byte-correctly,
        rendered as boxes; overlay nx_create_note instead). The header row
        renders at the BOTTOM of the table (NX12 HeaderLocationBelow is the
        only working location - probed 2026-11-06).

        Grid caps at 50 rows total (header + data) per the loader - more
        matches error out with NX_TABLE_TOO_MANY_ROWS instead of silently
        truncating an inspection list; narrow with the filters or split by
        op. Errors with NX_NO_DIMENSIONS / NX_NO_DIMENSIONS_MATCH on empty
        or fully-filtered-out dimension sets (same semantics as the CSV
        export).
        """
        resp = await call("nx_list_dimensions", {})
        items = resp.get("dimensions") or []
        rows = [r for r in (_parse_dimension_item(i) for i in items) if r]
        if not rows:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_NO_DIMENSIONS",
                        "the active part has no dimensions to place; create "
                        "dimensions first (nx_create_dimension / "
                        "nx_create_diameter_dimension / ...)",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        filtered = (bool(fit_only) or str(fit_code).strip()
                    or max_tol_band_mm is not None
                    or str(name_contains).strip())
        total = None
        if filtered:
            total = len(rows)
            rows = _filter_dimension_rows(
                rows,
                fit_only=bool(fit_only),
                fit_code=str(fit_code),
                max_tol_band_mm=max_tol_band_mm,
                name_contains=str(name_contains),
            )
            if not rows:
                raise MCPToolError(
                    json.dumps(
                        NXToolError(
                            "NX_NO_DIMENSIONS_MATCH",
                            "no dimension matches the key-dimension filter "
                            "(fit_only=%s fit_code='%s' max_tol_band_mm=%s "
                            "name_contains='%s'); the drawing has %d "
                            "dimension(s) - relax the filter."
                            % (bool(fit_only), str(fit_code),
                               max_tol_band_mm, str(name_contains), total),
                        ).as_dict(),
                        ensure_ascii=False,
                    )
                )
        op_groups: list[tuple[str, list[dict[str, Any]]]] = [("", rows)]
        if group_by == "op":
            op_groups = _group_dimension_rows(rows, "op")
            rows = [r for _, grp in op_groups for r in grp]

        if 1 + len(rows) > 50:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_TABLE_TOO_MANY_ROWS",
                        "%d data row(s) + header exceed the 50-row tabular "
                        "note cap - an inspection list must never be "
                        "truncated to fit. Narrow with fit_only / fit_code / "
                        "max_tol_band_mm / name_contains, or place one table "
                        "per op group." % len(rows),
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )

        header_cells = ["NO"] + (["NAME"] if include_name else []) + [
            "SIZE_TOL", "FIT", "OP"]
        data_rows: list[list[str]] = []
        names_replaced = 0
        names_sanitized = 0
        for i, r in enumerate(rows, start=1):
            name = str(r.get("name", ""))
            if any(ord(ch) > 127 for ch in name) and not allow_cjk:
                name = "DIM%d" % i
                names_replaced += 1
            if "," in name or "|" in name:
                name = name.replace(",", ";").replace("|", "/")
                names_sanitized += 1
            size_tol = "%s %s/%s" % (
                "%g" % float(r.get("value_mm", 0.0)),
                _fmt_tol_cell(float(r.get("upper_tol_mm", 0.0))),
                _fmt_tol_cell(float(r.get("lower_tol_mm", 0.0))),
            )
            vals = [str(i)]
            if include_name:
                vals.append(name)
            vals += [
                size_tol,
                str(r.get("fit_code", "")),
                str(r.get("op", "")),
            ]
            data_rows.append(vals)

        cells = "|".join(
            ",".join(row_cells) for row_cells in [header_cells] + data_rows)
        params: dict[str, Any] = {
            "pos_x": pos_x,
            "pos_y": pos_y,
            "cells": cells,
            "header": True,
        }
        if allow_cjk:
            params["allow_cjk"] = True
        if col_width > 0.0:
            params["col_width"] = col_width
        if row_height > 0.0:
            params["row_height"] = row_height
        table = TableResult(**await call("nx_create_table", params))

        n_op = sum(1 for r in rows if r.get("op"))
        head = ("placed %d of %d dimension(s)" % (len(rows), total)
                if total is not None else "placed %d dimension(s)" % len(rows))
        message = head + " as a %d-row inspection table" % (1 + len(rows))
        if names_replaced:
            message += ("; %d CJK name(s) shown as DIM<no> placeholders "
                        "(pass allow_cjk=True to keep the original text; "
                        "NX12 renders CJK cells as boxes)"
                        % names_replaced)
        if names_sanitized:
            message += ("; %d name(s) sanitized (',' -> ';' and '|' -> '/')"
                        % names_sanitized)
        if group_by == "op":
            message += "; ordered by op: %d tagged in %d group(s)" % (
                n_op, len(op_groups) - (1 if n_op < len(rows) else 0))
            if n_op == 0:
                message += (" (no dimension carries an op attribute yet - "
                            "tag with nx_set_attribute OP <n> dim=<addr>)")
        return InspectionTableResult(
            status="success",
            dims_total=total if total is not None else len(rows),
            rows_exported=len(rows),
            cols=len(header_cells),
            op_groups=len(op_groups) if group_by == "op" else 0,
            names_replaced=names_replaced,
            names_sanitized=names_sanitized,
            note_tag=table.note_tag,
            tables_after=table.tables_after,
            cell_echo=table.cell_echo,
            message=message,
        )

    @mcp.tool()
    async def nx_export_process_card(
        path: str,
        format: Literal["text", "csv", "xlsx"] = "text",
        images: str = "",
    ) -> ExportResult:
        """Export a structured process card (工序卡/工艺卡片) from part attributes.

        The template lives in the part's attributes - set them with
        nx_set_attribute, then export. Schema: ``OP<序号>_<字段>``, e.g.
        OP10_NAME / OP10_工序名, OP10_CONTENT / OP10_内容, OP10_MACHINE / 设备,
        OP10_FIXTURE / 装夹, OP10_TOOL / 刀具, OP10_CUTTING / 切削参数,
        OP10_TIME / 工时; bare OP10 holds the op title. Part-level header
        comes from 名称 / 图号 / 材料 / 比例 (same pool as the title block).
        Ops sort numerically (OP5 < OP10 < OP100). format=text writes a
        readable card, csv writes a UTF-8-BOM table for Excel. The message
        lists typos (unknown fields) and ops missing name/content/machine.

        format="xlsx" (2026-11-17 shift 33) writes a real .xlsx via the shared
        stdlib-zipfile writer (no spreadsheet dependency): a printable card -
        bold title row, bold part-info line, then the CSV-identical columns
        (工序号 + the field columns), worksheet 工序卡. The path is normalized
        for xlsx - a .csv suffix is swapped to .xlsx, a missing suffix gets
        .xlsx appended, so the message's path is where the file actually went.

        images= (shift 39, xlsx only) embeds the 工序简图 PNGs from
        nx_export_op_images straight into the card: a comma list of
        <op number>=<image path> pairs (exactly the paths the
        nx_export_op_images rows echoed). The card grows a trailing 简图
        column and each image floats over its operation row (row raised to
        sketch height) - self-contained card, correct op-to-image pairing
        even when the CJK op value degraded the PNG filename to an ordinal.
        Keys must be the numeric OP numbers of the card rows; a key with no
        OP<n> row is a named warning (image skipped, export continues).
        png/jpg/jpeg/gif/bmp only (tif re-export as png), missing/empty
        files and duplicate keys are NX_BAD_TOOL_PARAMS before any NX
        traffic; images= with format!=xlsx is rejected. Byte-identical
        output when images= is empty.
        """
        resolved = resolve_path(path)
        if format == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        image_files: dict[str, tuple[str, bytes]] = {}
        if images:
            if format != "xlsx":
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    "images= embeds sketches into the .xlsx card only - "
                    f"re-run with format='xlsx' (got format={format!r})",
                )
                raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
            for tok in str(images).split(","):
                tok = tok.strip()
                if not tok:
                    continue
                key, sep, val = tok.partition("=")
                key = key.strip()
                img_path = val.strip()
                if not sep or not key or not img_path:
                    err = NXToolError(
                        "NX_BAD_TOOL_PARAMS",
                        "images entries must be <op number>=<image path>, "
                        f"got {tok!r} in images {images!r}",
                    )
                    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
                if not key.isdigit():
                    err = NXToolError(
                        "NX_BAD_TOOL_PARAMS",
                        f"images key must be the numeric OP number of a card "
                        f"row, got {key!r}",
                    )
                    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
                if key in image_files:
                    err = NXToolError(
                        "NX_BAD_TOOL_PARAMS",
                        f"op {key} given twice in images {images!r} - one "
                        "op one sketch, drop the duplicate entry",
                    )
                    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
                # nx_export_op_images echoes ABSOLUTE paths; resolve_path
                # rejects absolutes outright (relative-only discipline), so
                # the echoed form takes the ensure_inside containment check
                # while workspace-relative entries keep the resolve_path join
                requested = Path(img_path)
                if (
                    requested.is_absolute()
                    or PureWindowsPath(img_path).anchor
                ):
                    try:
                        img_resolved = str(workspace.ensure_inside(requested))
                    except WorkspaceViolation as error:
                        tool_error = NXToolError(
                            "NX_PATH_OUTSIDE_WORKSPACE", str(error))
                        raise MCPToolError(
                            json.dumps(tool_error.as_dict(), ensure_ascii=False)
                        ) from error
                else:
                    img_resolved = resolve_path(img_path)
                ext = os.path.splitext(img_resolved)[1].lower().lstrip(".")
                if ext not in _XLSX_IMG_TYPES:
                    err = NXToolError(
                        "NX_BAD_TOOL_PARAMS",
                        f"embedded sketches must be png/jpg/jpeg/gif/bmp, "
                        f"got {ext or '(no extension)'!r} ({img_resolved}) - "
                        "re-export the op image with ext=png",
                    )
                    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
                if (
                    not os.path.isfile(img_resolved)
                    or os.path.getsize(img_resolved) <= 0
                ):
                    err = NXToolError(
                        "NX_BAD_TOOL_PARAMS",
                        f"op {key} sketch not found or empty: {img_resolved} "
                        "(nx_export_op_images echoes the paths its rows "
                        "landed at)",
                    )
                    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
                with open(img_resolved, "rb") as fh:
                    data = fh.read()
                # media part name: normalized (jpeg -> jpg), occurrence-ordered
                image_files[key] = (
                    "image%d.%s" % (len(image_files) + 1,
                                    "jpg" if ext == "jpeg" else ext),
                    data,
                )
        resp = await call("nx_list_attributes", {})
        attributes: dict[str, str] = resp.get("attributes") or {}

        def _write() -> str:
            message, _ = _write_process_card(
                resolved, attributes, format, image_files or None)
            return message

        try:
            message = await asyncio.to_thread(_write)
        except NXToolError as error:
            # Same envelope as the other exporters - a bare NXToolError from
            # the worker thread would surface as a generic tool error and
            # lose the NX_NO_PROCESS_OPS code the caller matches on.
            raise MCPToolError(
                json.dumps(error.as_dict(), ensure_ascii=False)
            ) from error
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_export_process_summary(
        path: str,
        format: Literal["text", "csv", "xlsx"] = "text",
    ) -> ProcessSummaryResult:
        """Export the aggregated 工序汇总表 (刀具/设备/工时) from part attributes.

        The read-side companion of nx_export_process_card: same OP<n>_<field>
        attribute template, but instead of the per-op card this aggregates -
        刀具/设备 grouped by exact string with the op numbers that use them
        (the 调刀/排产 checklist), and the 单件工时 total. Aggregation rules
        are deterministic so the summary is identical every revision.

        单件工时 grammar: <数字>[<单位>] with h|小时|时 = hours,
        min|mins|分钟|分|m = minutes, s|秒 = seconds ("1.5h", "30min", "20分",
        "45"). A bare number is counted as MINUTES with a named warning (the
        assumption is surfaced, never hidden); a value that is not
        数字[单位] at all is a named warning and stays out of the total -
        nothing is silently dropped. rows echo every aggregation row (kind
        工时/刀具/设备 + name + op_count + detail), time_total_min is the
        parsed sum. Zero OP attributes -> NX_NO_PROCESS_OPS (same recipe as
        the card). format=xlsx writes a flat filterable table
        (类别|名称|工序数|工序清单, frozen bold header); the path is
        normalized for xlsx like the card's (.csv swapped, bare appended).
        """
        resolved = resolve_path(path)
        if format == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        resp = await call("nx_list_attributes", {})
        attributes: dict[str, str] = resp.get("attributes") or {}

        def _write() -> dict[str, Any]:
            return _export_process_summary(resolved, attributes, format)

        try:
            result = await asyncio.to_thread(_write)
        except NXToolError as error:
            # Same envelope as the card - keep NX_NO_PROCESS_OPS intact
            raise MCPToolError(
                json.dumps(error.as_dict(), ensure_ascii=False)
            ) from error
        return ProcessSummaryResult(**result)

    @mcp.tool()
    async def nx_list_op_faces(body_id: str | None = None) -> OpFaceListResult:
        """List the model faces carrying a canonical "OP" attribute (工序面盘点).

        The read-only inventory behind nx_export_op_images: every face tagged
        with nx_set_attribute(name="OP", value=..., face_id="BODY_n:f<i>")
        (shift 33) is reported as one row - body_id + face_index feed the
        nx_set_color faces= route directly, and op is the same group key
        nx_export_hole_table_csv group_by=op sorts the drill sheet by.
        body_id restricts the scan to one registered body; without it every
        registered body is scanned in BODY_<n> order. Unregistered solid
        bodies cannot be painted by nx_set_color (registered-ids-only
        discipline) - they are counted into unregistered with a hint to run
        nx_list_bodies first. Alone it answers "which faces carry which
        operation" for review; pair with nx_export_op_images for the
        per-OP screenshots, and with nx_export_process_card for the card the
        images staple to.
        """
        return OpFaceListResult(
            **await call("nx_list_op_faces", {"body_id": str(body_id or "")})
        )

    @mcp.tool()
    async def nx_export_op_images(
        dir_path: str,
        prefix: str = "op_",
        ext: Literal["png", "jpg", "tif", "gif", "bmp"] = "png",
        bg: Literal["white", "original"] = "white",
        palette: str = _DEFAULT_OP_PALETTE,
        body_id: str | None = None,
    ) -> OpImagesResult:
        """Export one 工序简图 (operation sketch) image per OP tag, faces highlighted.

        Batch screenshot automation for the 工序卡: scans the model faces for
        the canonical "OP" attribute (nx_set_attribute OP <n> face=...),
        sorts the ops numerically (5 < 10 < 100, non-numeric tags after), and
        for each op paints ALL its faces one palette color, captures the
        fitted graphics window to <dir>/<prefix><op>.<ext>, then resets the
        faces - the whole loop in one call instead of hand-driving
        nx_set_color + nx_export_image per operation. Frame the view first
        (nx_fit_view); one fit at the start covers every op (coloring does
        not change extents). White background drops straight into the process
        card next to the nx_export_process_card rows.

        palette is a comma list whose tokens are plain NX color indices
        1..216 or <op>=<idx> fixed assignments, default "186,36,211,6,31,78"
        (NX table: red, green, blue, yellow, cyan, orange - the small
        indices are pale pastels that vanish into a white background,
        live-目检 2026-11-18). Plain tokens form the counter pool: colors
        are handed out by a running counter over (op, body) pairs, cycling
        at the pool length. <op>=<idx> pins that op to exactly that color
        on EVERY body (shift 38) - the 工序简图 legend stays stable across
        calls and part revisions instead of drifting when ops are added;
        ops named in the mapping skip the counter entirely, unmapped ops
        auto-fill from the default palette minus the claimed colors (never
        stealing a fixed op's color), and if the pool runs dry with an
        unmapped op left it is an explicit NX_BAD_TOOL_PARAMS naming the
        op. A fixed multi-body op shares the one color across its bodies
        (direct-lookup semantics; per-body distinction is the counter
        mode's job). Single-body counter runs keep the shift-35 view
        exactly - one color per op. An op tagged on several bodies paints
        each body its own color so the one image tells the bodies apart
        (shift 37); the response row's body_colors echoes the per-body
        paint, while color/color_name stay the first body's paint for
        backward compatibility - restrict with body_id for the uniform
        one-op-one-color view. Each response row echoes the NX
        color-table name read back from NX, so the color choice is auditable.
        prefix must stay filename-safe (anything outside [A-Za-z0-9._-] is
        replaced; an op value that sanitizes to nothing falls back to its
        ordinal, and name collisions get _2/_3 suffixes) - CJK op values
        therefore land on ordinal names, keep ops ASCII if the filename
        should carry them.

        The batch is all-or-nothing on failure: a mid-loop error (color
        echo mismatch, export failure) stops the run, every still-colored
        face is restored (best effort) and the NX_OP_IMAGE_FAILED envelope
        names the failing op. Restoration is EXACT - the paint echoes carry
        each face's original display color, and the tool repaints those
        (faces with no usable original fall back to the body-inherit reset
        route) with a per-face read-back; a restore that did not take is
        itself an NX_OP_IMAGE_FAILED error, never a silent success (the
        dirty palette would leak into the next screenshot). Faces per body
        are chunked at 256 per nx_set_color call (the loader face cap).
        body_id restricts the whole run to one registered body. No
        OP-tagged faces at all -> NX_NO_OP_FACES with the stamping recipe
        in the message.
        """
        resolved_dir = resolve_path(dir_path)
        fixed, pool = _parse_op_palette(palette)
        prefix = re.sub(r"[^A-Za-z0-9._-]+", "_", str(prefix))

        rows_resp = await call("nx_list_op_faces", {"body_id": str(body_id or "")})
        rows = rows_resp.get("rows") or []
        if not rows:
            err = NXToolError(
                "NX_NO_OP_FACES",
                "no face carries a canonical OP attribute; stamp them with "
                "nx_set_attribute(name='OP', value='10', face_id='BODY_1:f3') "
                "(nx_list_holes rows carry face_index for hole walls), then "
                "retry - nx_list_op_faces shows the current inventory",
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err

        groups: dict[str, dict[str, list[int]]] = {}
        for r in rows:
            op = str(r.get("op", ""))
            bid = str(r.get("body_id", ""))
            groups.setdefault(op, {}).setdefault(bid, []).append(
                int(r.get("face_index", 0))
            )
        ops_sorted = sorted(groups, key=_op_sort_key)
        # With fixed assignments present, unmapped ops auto-fill from the
        # default palette minus the colors already claimed - a new op never
        # steals a fixed op's color. Pure plain-token runs (fixed empty)
        # keep the bare pool, byte-identical to the shift-35/37 counter.
        if fixed:
            claimed = set(fixed.values())
            pool = list(pool) + [
                c for c in _DEFAULT_OP_PALETTE_COLORS if c not in claimed
            ]
        # paint order: <op>=<idx> entries paint exactly their mapped color
        # on every body (direct lookup, counter untouched); the remaining
        # (op, body) pairs run a counter over the pool. Single-body runs
        # without fixed entries are byte-identical to the shift-35 behavior
        # - one color per op, cycled; a multi-body op gets each body its own
        # color so the one image tells the bodies apart (shift 37). Bodies
        # sort numerically (BODY_2 before BODY_10) so the assignment is
        # deterministic.
        pair_colors: dict[tuple[str, str], int] = {}
        pair_i = 0
        for op in ops_sorted:
            for bid in sorted(groups[op], key=_body_id_sort_key):
                if op in fixed:
                    pair_colors[(op, bid)] = fixed[op]
                    continue
                if not pool:
                    err = NXToolError(
                        "NX_BAD_TOOL_PARAMS",
                        f"palette does not cover op {op!r}: add {op}=<color> "
                        "to the palette, or drop a fixed/default color so "
                        "the auto-fill pool is not empty",
                    )
                    raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err
                pair_colors[(op, bid)] = pool[pair_i % len(pool)]
                pair_i += 1

        used_names: set[str] = set()
        images: list[OpImageRow] = []
        # faces colored but not yet restored: (body_id, face_index) -> the
        # original display color the paint echo read back
        painted: dict[tuple[str, int], int] = {}
        restore_failures: list[str] = []

        async def _restore_painted() -> None:
            # Exact-restore discipline: repaint every still-painted face to
            # the color the paint echo carried as `before` (grouped by
            # original color so a body-default majority restores in one
            # call), verify per-face `after` read-back, and COLLECT failures
            # - they surface as NX_OP_IMAGE_FAILED, never a silent success
            # (a dirty palette would leak straight into the next screenshot).
            by_color: dict[tuple[str, int], list[int]] = {}
            inherit: list[tuple[str, int]] = []
            while painted:
                (bid, fi), orig = painted.popitem()
                if orig > 0:
                    by_color.setdefault((bid, orig), []).append(fi)
                else:
                    inherit.append((bid, fi))
            for (bid, orig), faces in by_color.items():
                for chunk in _chunk_ints(sorted(faces), _OP_FACE_CHUNK):
                    csv = ",".join(str(f) for f in chunk)
                    try:
                        resp = await call(
                            "nx_set_color",
                            {"color": str(orig), "body_id": bid, "faces": csv},
                        )
                        afters = {
                            int(t.get("index", -1)): int(t.get("after", -1))
                            for t in resp.get("targets") or []
                            if t.get("kind") == "face"
                        }
                        for f in chunk:
                            if afters.get(f) != orig:
                                restore_failures.append(
                                    f"{bid}:f{f} want {orig} got {afters.get(f)}"
                                )
                    except Exception as exc:
                        restore_failures.append(
                            f"{bid} faces[{csv}] -> {orig}: {exc}"
                        )
            for bid, fi in inherit:
                # no usable original color -> body-inherit reset route
                try:
                    resp = await call(
                        "nx_set_color",
                        {"color": "1", "body_id": bid, "face_index": fi,
                         "reset": True},
                    )
                    t = next(
                        (x for x in resp.get("targets") or []
                         if x.get("kind") == "face"
                         and int(x.get("index", -1)) == fi),
                        None,
                    )
                    want = int(resp.get("color", -1))
                    if t is None or int(t.get("after", -1)) != want:
                        restore_failures.append(
                            f"{bid}:f{fi} inherit-reset want {want} got {t}"
                        )
                except Exception as exc:
                    restore_failures.append(f"{bid}:f{fi} inherit-reset: {exc}")

        current_op = ""
        try:
            for ordinal, op in enumerate(ops_sorted, start=1):
                current_op = op
                bodies = groups[op]
                color_name = ""
                first_color = 0
                face_total = 0
                body_colors_rows: list[OpBodyColorRow] = []
                for b_i, bid in enumerate(
                    sorted(bodies, key=_body_id_sort_key)
                ):
                    color = pair_colors[(op, bid)]
                    if b_i == 0:
                        # row.color stays the first body's paint even when
                        # a later body carries a different palette color
                        first_color = color
                    faces = sorted(bodies[bid])
                    face_total += len(faces)
                    body_color_name = ""
                    for chunk in _chunk_ints(faces, _OP_FACE_CHUNK):
                        csv = ",".join(str(f) for f in chunk)
                        resp = await call(
                            "nx_set_color",
                            {"color": str(color), "body_id": bid, "faces": csv},
                        )
                        body_color_name = (
                            str(resp.get("color_name", "") or "")
                            or body_color_name
                        )
                        for t in resp.get("targets") or []:
                            if (
                                isinstance(t, dict)
                                and t.get("kind") == "face"
                            ):
                                painted[(bid, int(t.get("index", -1)))] = int(
                                    t.get("before", 0)
                                )
                    color_name = color_name or body_color_name
                    body_colors_rows.append(
                        OpBodyColorRow(
                            body_id=bid,
                            color=color,
                            color_name=body_color_name,
                            face_count=len(faces),
                        )
                    )
                slug = re.sub(r"[^A-Za-z0-9._-]+", "_", op).strip("_")
                if not slug:
                    # CJK op value: the prefix already carries the "op_" cue,
                    # the fallback is just the 1-based ordinal.
                    slug = str(ordinal)
                filename = f"{prefix}{slug}.{ext}"
                n = 2
                while filename in used_names:
                    filename = f"{prefix}{slug}_{n}.{ext}"
                    n += 1
                used_names.add(filename)
                path = os.path.join(resolved_dir, filename)
                export = await call(
                    "nx_export_image", {"path": path, "background": bg}
                )
                nbytes = _bytes_from_export_message(
                    str(export.get("message", "") or "")
                )
                await _restore_painted()
                images.append(
                    OpImageRow(
                        op=op,
                        color=first_color,
                        color_name=color_name,
                        face_count=face_total,
                        bodies=sorted(bodies, key=_body_id_sort_key),
                        body_colors=body_colors_rows,
                        path=path,
                        bytes=nbytes,
                    )
                )
        except Exception as exc:
            await _restore_painted()
            detail = f"op '{current_op}' failed: {exc}"
            if restore_failures:
                detail += "; face restore failures: " + "; ".join(restore_failures)
            err = NXToolError("NX_OP_IMAGE_FAILED", detail)
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from exc

        if restore_failures:
            # the images are on disk, but the palette is dirty - surface it
            # instead of letting the next screenshot inherit the leftovers
            err = NXToolError(
                "NX_OP_IMAGE_FAILED",
                f"{len(images)} image(s) exported but face restore did "
                f"not fully take: " + "; ".join(restore_failures),
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err

        total = len(images)
        parts = "; ".join(
            f"{img.op} -> {os.path.basename(img.path)}"
            + f" (color {img.color} {img.color_name}, {img.face_count} face(s))"
            for img in images
        )
        palette_note = ""
        if fixed:
            fixed_ops = ",".join(sorted(fixed, key=_op_sort_key))
            auto_ops = [op for op in ops_sorted if op not in fixed]
            palette_note = (
                f"; palette fixed for op(s) {fixed_ops}"
                + (
                    " (counter: " + ",".join(auto_ops) + ")"
                    if auto_ops
                    else ""
                )
            )
        message = (
            f"exported {total} op image(s) to {resolved_dir} "
            f"(prefix={prefix}, ext={ext}, bg={bg})"
            + palette_note
            + (": " + parts if parts else "")
        )
        return OpImagesResult(
            status="success", images=images, total=total, message=message
        )

    @mcp.tool()
    async def nx_mark_holes_op(
        op: str,
        body_id: str = "",
        min_dia_mm: float | None = None,
        max_dia_mm: float | None = None,
    ) -> MarkHolesOpResult:
        """Stamp an OP operation tag on hole walls in one call (孔壁自动打标).

        The batch shortcut the shift-35 候选 asked for: instead of hand-
        building BODY_n:f<i> addresses from nx_list_holes rows into
        nx_set_attribute face=, this scans the holes, filters them by
        diameter band and stamps the canonical "OP" attribute on EVERY
        matching hole wall - the same tag nx_export_hole_table_csv
        group_by="op" sorts the drill sheet by and nx_list_op_faces /
        nx_export_op_images paint the 工序简图 from. Typical per-process
        routing: nx_mark_holes_op("20", dia_mm=6.7) for the M8 底孔 drill,
        then nx_mark_holes_op("30", min_dia_mm=8, max_dia_mm=8.5) for the
        reaming, then export the grouped sheet and the images.

        The stamp rides the nx_set_attribute face route unchanged, so the
        discipline is the same: every address resolves before anything is
        applied, one undo mark covers the batch, and a per-face read-back
        rolls everything back on a silent miss. kind="boss" walls are never
        touched (drilling ops cut holes); the response reports them as
        outside_band along with diameter-band rejects, and rows that
        already carried an OP value are reported as previously_tagged (the
        stamp overwrites them - re-routing a hole from OP10 to OP20 is
        just re-running the tool with the new tag).

        body_id scans one body; without it the loader falls back to the
        first solid body with faces and ECHOES the body it actually
        scanned (body_id in the response) - the face addresses are built
        from that echo. min_dia_mm/max_dia_mm are inclusive bounds; give
        both and min > max is refused. No matching hole wall at all ->
        NX_NO_HOLE_TARGET and zero write traffic.
        """
        op_val = str(op or "").strip()
        if not op_val:
            err = NXToolError(
                "NX_BAD_TOOL_PARAMS",
                "op tag must be a non-empty value, e.g. nx_mark_holes_op(op='20')",
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        if (min_dia_mm is not None and max_dia_mm is not None
                and min_dia_mm > max_dia_mm):
            err = NXToolError(
                "NX_BAD_TOOL_PARAMS",
                f"min_dia_mm {min_dia_mm} > max_dia_mm {max_dia_mm}",
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))

        scan_params: dict[str, Any] = {}
        if body_id:
            scan_params["body_id"] = str(body_id)
        scan = HoleListResult(**await call("nx_list_holes", scan_params))
        holes = [h for h in scan.holes if h.kind == "hole"]
        total = len(holes)

        def _in_band(dia: float) -> bool:
            if min_dia_mm is not None and dia < min_dia_mm:
                return False
            if max_dia_mm is not None and dia > max_dia_mm:
                return False
            return True

        targets = [h for h in holes if _in_band(h.diameter)]
        outside_band = total - len(targets)
        if not targets:
            band_txt = ""
            if min_dia_mm is not None or max_dia_mm is not None:
                band_txt = (f" within the dia band "
                            f"[{min_dia_mm if min_dia_mm is not None else '-inf'}"
                            f", {max_dia_mm if max_dia_mm is not None else 'inf'}] mm")
            err = NXToolError(
                "NX_NO_HOLE_TARGET",
                f"no hole wall matches{band_txt} on the scanned body "
                f"(scan found {total} hole(s), {outside_band} outside the "
                "band); run nx_list_holes to see what the scan classified",
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))

        # The loader echoes the body it ACTUALLY scanned (shift 36) - the
        # addresses must come from that echo, not from the caller's guess.
        scanned_body = str(scan.body_id or "")
        if not scanned_body.startswith("BODY_"):
            err = NXToolError(
                "NX_BODY_NOT_REGISTERED",
                f"the scanned body '{scanned_body}' is not a registered "
                "BODY_n id, so its faces cannot be addressed; run "
                "nx_list_bodies and pass an explicit registered body_id",
            )
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))

        # One wall per hole row in one scan -> indices are unique already,
        # but dedupe keeps the batch legal no matter what a future scan
        # change does to the row order.
        face_ids: list[str] = []
        seen: set[int] = set()
        for h in targets:
            fi = int(h.face_index)
            if fi in seen:
                continue
            seen.add(fi)
            face_ids.append(f"{scanned_body}:f{fi}")
        face_id_csv = ",".join(face_ids)
        previously_tagged = sum(1 for h in targets if str(h.op or "").strip())

        await call("nx_set_attribute", {
            "name": "OP",
            "value": op_val,
            "dimension_id": "",
            "face_id": face_id_csv,
        })

        dias = [h.diameter for h in targets]
        message = (
            f"stamped OP={op_val} on {len(face_ids)} hole wall(s) of "
            f"{scanned_body} (dia {min(dias):g}-{max(dias):g} mm; "
            f"{total} hole(s) scanned, {outside_band} outside the band "
            f"untouched, {previously_tagged} previously tagged overwritten). "
            "Review with nx_list_op_faces / nx_export_hole_table_csv "
            "group_by='op', or screenshot with nx_export_op_images."
        )
        return MarkHolesOpResult(
            status="success",
            op=op_val,
            body_id=scanned_body,
            face_id=face_id_csv,
            marked=len(face_ids),
            total_holes=total,
            outside_band=outside_band,
            previously_tagged=previously_tagged,
            dia_min_mm=min(dias),
            dia_max_mm=max(dias),
            message=message,
        )

    @mcp.tool()
    async def nx_create_centerline(
        view_id: str = "",
        body_id: str = "",
        face_index: int = 0,
    ) -> OperationResult:
        """Create a symmetrical centreline (轴线/中心线) for a shaft in a view.

        Select the cylindrical FACE of the shaft (face_index from nx_list_faces);
        the axis line is drawn across the view - the classic turned-part centre
        line. view_id follows nx_create_projected_view conventions ("0" = first
        view of the sheet). This replaced the dead-end AutomaticCenterlineBuilder
        route; see 受阻项调研档案.
        """
        return OperationResult(
            **await call(
                "nx_create_centerline",
                {"view_id": view_id, "body_id": body_id, "face_index": face_index},
            )
        )

    @mcp.tool()
    async def nx_create_detail_view(
        parent_view_id: str,
        center_x: float,
        center_y: float,
        radius: float,
        pos_x: float,
        pos_y: float,
        scale: float = 0.0,
        view_name: str = "",
    ) -> OperationResult:
        """Create an enlarged detail view (局部放大图) of an existing view.

        The circular boundary (center_x, center_y + radius) and the placement
        (pos_x, pos_y) are all in SHEET coordinates (mm, origin bottom-left) -
        put the circle over the region of the parent view you want enlarged.
        parent_view_id follows nx_list_drafting_views conventions ("Top@1",
        "0", ...). scale > 0 sets the enlargement ratio (2.0 = "SCALE 2:1");
        0 keeps the NX default. view_name optionally names the new view.
        2026-11-11: ported the GUI journal recipe (DetailViewBuilder +
        Style.PartName + sheet-coords boundary points) - the magnified
        content renders now and survives save/reopen (it was an empty
        circle before, see 受阻项调研档案 §4).
        """
        return OperationResult(
            **await call(
                "nx_create_detail_view",
                {
                    "parent_view_id": parent_view_id,
                    "center_x": center_x,
                    "center_y": center_y,
                    "radius": radius,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "scale": scale,
                    "view_name": view_name,
                },
            )
        )

    @mcp.tool()
    async def nx_create_note(
        text: str,
        pos_x: float = 20.0,
        pos_y: float = 20.0,
        leader_view_id: str = "",
        leader_body_id: str = "",
        leader_edge_index: int = -1,
        leader_curve_tag: int = 0,
        leader_side: Literal["", "left", "right"] = "",
        note_font: str = "",
    ) -> OperationResult:
        """Add technical-requirement / process text to the current drawing sheet.

        Use "|" to start a new line, e.g. "技术要求|1. 未注倒角 C0.5|2. 调质 28-32HRC".
        Position is in sheet coordinates (mm).

        IMPORTANT for Chinese text: the default lettering font has NO Chinese
        glyphs (renders as hollow boxes). Pass note_font="chinesef" (NX built-in
        FangSong-style CJK font, auto-added to the part font table on demand)
        whenever text contains CJK characters.

        Optional leader line, two families (mutually exclusive):
        (a) model edge - pass leader_view_id (from nx_list_drafting_views),
        leader_body_id and leader_edge_index (from nx_list_edges) together -
        the leader runs from the text to a filled arrow on that edge's
        midpoint inside the view (the annotation becomes a NX "label");
        (b) sheet curve (2026-11-13 第二十四班) - pass leader_curve_tag =
        the tag of a drawn sheet line/arc (nx_draw_line / nx_draw_arc /
        the nx_draw_thread rep tags). Lines anchor at the endpoint
        midpoint; arcs anchor at the MID-SPAN point of the swept angle
        (AskArcData; a 3/4 thread arc 90..360deg anchors at 225deg, a
        full circle at 180deg - both live-probed 2026-11-14 第二十五班
        with the arrow landing exactly on the curve). Live-probed
        convention: a sheet-curve leader goes through a NULL-view SetValue
        with sheet coordinates - the parent view makes NX reinterpret the
        point as model coordinates and the arrow flies off (re-probed for
        arcs, same result). leader_side selects which side of the text
        the stub leaves from (default: inferred) in either family.
        """
        params: dict[str, Any] = {"text": text, "pos_x": pos_x, "pos_y": pos_y}
        if leader_curve_tag > 0:
            params["leader_curve_tag"] = int(leader_curve_tag)
        if leader_view_id:
            params["leader_view_id"] = leader_view_id
        if leader_body_id:
            params["leader_body_id"] = leader_body_id
        if leader_edge_index >= 0:
            params["leader_edge_index"] = leader_edge_index
        if leader_side:
            params["leader_side"] = leader_side
        if note_font:
            params["note_font"] = note_font
        return OperationResult(**await call("nx_create_note", params))

    @mcp.tool()
    async def nx_create_angle_dimension(
        view_id: str = "",
        body_id: str = "",
        first_edge_index: int = 0,
        second_edge_index: int = 0,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        arc: Literal["minor", "major"] = "minor",
        dim_name: str = "MCP_ANGLE",
    ) -> OperationResult:
        """Create an associative ANGULAR dimension between two straight edges.

        The angle annotation for inclined faces / chamfer walls / taper flanks
        on process drawings. Edges are 0-based indices from nx_list_edges on
        the given body; both must be straight lines. arc=minor measures the
        acute-ish arc between the lines (default, what NX picks interactively),
        arc=major measures the reflex side. The value reads back in the
        result message in degrees; no linear tolerance is applied (angular
        tolerances use d/m/s and are not supported yet). pos_x/pos_y are
        sheet coordinates (mm) for the dimension text.
        """
        return OperationResult(
            **await call(
                "nx_create_angle_dimension",
                {
                    "view_id": view_id,
                    "body_id": body_id,
                    "first_edge_index": first_edge_index,
                    "second_edge_index": second_edge_index,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "arc": arc,
                    "dim_name": dim_name,
                },
            )
        )

    @mcp.tool()
    async def nx_create_diameter_dimension(
        view_id: str = "",
        body_id: str = "",
        edge_index: int = 0,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        upper_tolerance: float = 0.1,
        lower_tolerance: float = -0.1,
        fit_code: str = "",
        fit_show: Literal["symbols", "symbols_tol", "symbols_limits", "tol_only"] = "symbols",
        dim_name: str = "MCP_DIAMETER",
    ) -> DimensionResult:
        """Create a DIAMETER dimension on one edge (essential for shafts).

        A linear dimension between two edges cannot express a diameter; use this
        for cylindrical/circular features. edge_index is the 0-based index from
        nx_list_edges on the given body.

        SECTION VIEWS (剖面图): prefer nx_create_cylindrical_dimension instead -
        it dimensions the cylinder as a linear distance between the two
        silhouette lines with a Ø prefix (GB/ISO section style), while this
        tool draws a leader-style diameter callout. Keep this one for circles
        seen as circles (drill holes in a face view) and non-section views.

        fit_code adds a GB/T 1800 limits-and-fits annotation instead of the
        bilateral tolerance (the shaft/bore fit callout process drawings need):
        "H7" hole-basis, "g6" shaft-basis (lowercase), "H7/g6" pair display.
        NX computes the numeric deviations from its ISO tables and echoes them
        in the response (e.g. Ø30H7 -> calc=+0.021/0) - verify against that,
        not against upper_tolerance. fit_show picks the display style:
        symbols (default, GB minimum "Ø30H7"), symbols_tol ("Ø30H7(+0.021/0)"),
        symbols_limits, tol_only. When fit_code is set the bilateral
        upper/lower_tolerance parameters are ignored.
        """
        return DimensionResult(
            **await call(
                "nx_create_diameter_dimension",
                {
                    "view_id": view_id,
                    "body_id": body_id,
                    "edge_index": edge_index,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "upper_tolerance": upper_tolerance,
                    "lower_tolerance": lower_tolerance,
                    "fit_code": fit_code,
                    "fit_show": fit_show,
                    "dim_name": dim_name,
                },
            )
        )

    @mcp.tool()
    async def nx_create_cylindrical_dimension(
        view_id: str = "",
        body_id: str = "",
        face_index: int = 0,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        upper_tolerance: float = 0.1,
        lower_tolerance: float = -0.1,
        fit_code: str = "",
        fit_show: Literal["symbols", "symbols_tol", "symbols_limits", "tol_only"] = "symbols",
        dim_name: str = "MCP_CYLINDRICAL",
        lines: str = "",
    ) -> DimensionResult:
        """Create a CYLINDRICAL diameter dimension (圆柱式) - the standard way
        to dimension a diameter in a SECTION view (two silhouette lines, linear
        distance, Ø prefix - GB/ISO style).

        face_index is the 0-based index from nx_list_faces of the cylinder's
        wall (the row whose type is Cylindrical). Pass -1 to dimension EVERY
        cylindrical face of the body in one call (dims auto-staggered left of
        the view; nudge with nx_move_annotation afterwards). The loader matches
        the two silhouette curves itself by a view-wide scale consensus; when
        matching fails it says so - then run nx_list_view_curves and retry a
        single face with the explicit curve pair (lines=).

        lines="i1,i2" overrides the automatic match with an explicit pair of
        0-based indices from nx_list_view_curves (single-face mode only;
        format and the batch conflict are rejected here before any NX
        traffic).

        Prefer this over nx_create_diameter_dimension whenever the view is a
        section (hatched) view of a turned part; keep the diameter dimension
        for circles seen as circles (drill holes in a face view).

        fit_code adds a GB/T 1800 limits-and-fits annotation instead of the
        bilateral tolerance: "H7" hole-basis, "g6" shaft-basis (lowercase),
        "H7/g6" pair display; NX computes the deviations from its ISO tables
        and echoes them in the response (verify against that, not
        upper_tolerance). fit_show picks the display style, same as the
        diameter dimension.
        """
        lines_v = str(lines or "").strip()
        if lines_v:
            if not re.match(r"^\d+,\d+$", lines_v):
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    'lines= must be "i1,i2" - two 0-based indices from'
                    " nx_list_view_curves, got %r" % lines,
                )
                raise MCPToolError(
                    json.dumps(err.as_dict(), ensure_ascii=False)) from err
            if face_index == -1:
                err = NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    "lines= override works in single-face mode only -"
                    " pass a concrete face_index, not -1 (batch picks its"
                    " own pairs by consensus)",
                )
                raise MCPToolError(
                    json.dumps(err.as_dict(), ensure_ascii=False)) from err
        return DimensionResult(
            **await call(
                "nx_create_cylindrical_dimension",
                {
                    "view_id": view_id,
                    "body_id": body_id,
                    "face_index": face_index,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "upper_tolerance": upper_tolerance,
                    "lower_tolerance": lower_tolerance,
                    "fit_code": fit_code,
                    "fit_show": fit_show,
                    "dim_name": dim_name,
                    "lines": lines_v,
                },
            )
        )

    @mcp.tool()
    async def nx_list_view_curves(view_id: str = "") -> ViewCurveListResult:
        """List the STRAIGHT curves visible in a drafting view (视图直线曲线
        清单) - silhouettes, section edges, center lines - with sheet-space
        endpoints (mm) and 0-based indices.

        The addressing space behind nx_create_cylindrical_dimension
        lines=<i1>,<i2>: when that tool's automatic silhouette matching
        rejects, its error names this tool - list the view here, pick two
        rows that span the cylinder (kind SilhouetteCurve first), and retry
        a single face with the explicit pair. Read-only diagnostics, no
        annotation is created.
        """
        return ViewCurveListResult(
            **await call(
                "nx_list_view_curves", {"view_id": str(view_id or "")}
            )
        )

    @mcp.tool()
    async def nx_create_symb_thread(
        body_id: str,
        cyl_face: int,
        start_face: int,
        callout: str,
        form: str = "GB193",
        length: str = "",
        lf: Literal["fixed", "full"] = "fixed",
        hand: Literal["rh", "lh"] = "rh",
        internal: bool = False,
        num_starts: int = 1,
        method: str = "Cut",
        base_dir: str = "",
    ) -> SymbThreadResult:
        """Create a model-side symbolic thread (符号螺纹, GB/T 4459.1) on an
        ANALYTIC cylindrical face - SOLVED 2026-11-19 after 15 days (shift 43).

        The host cylinder MUST be a type-16 analytic face: cylinders made by
        nx_create_stock cyl / nx_revolve / the GUI cylinder/boss features
        qualify; a type-20 extruded side wall is rejected by NX itself
        ("No target solid defined.") no matter how perfect the parameters are
        - the loader gates on the UF face type and explains this. cyl_face /
        start_face are 0-based indices in the nx_list_faces order of that
        body; start_face must be the type-22 planar end cap where the thread
        starts, and the axis runs from it INTO the cylinder (auto-derived
        from the cap normal, GUI-identical).

        callout is REQUIRED and must match an NX thread-table entry EXACTLY -
        zh NX12 format is "M30_X_1.0" (underscore separators). With a callout
        set, NX reads major/minor/pitch/angle/tapered from the thread table
        and ignores any structure values, so those are not parameters here;
        "Invalid thread table entry." means the string missed the table.
        form selects the table FAMILY and the callout is looked up
        character-exact WITHIN it (live shift 44: form=Metric rejects
        M30_X_1.0 - that family has no such string - while M30_X_3.5
        succeeds; families even spell the same nominal thread differently,
        GB193 "M6_X_1.0" vs Metric "M6_X_1"). form defaults to GB193 (the zh
        NX12 GUI default). The valid callouts are programmatically
        enumerable with nx_list_thread_callouts (same data source: plain
        text %UGII_BASE_DIR%/ugii/thd_metric.dat + thd_english.dat, family =
        a "Name,0|1" section) and documented in docs/螺纹表callout清单.md;
        the host cylinder diameter is NOT validated against the table major
        (live: M10_X_1.5 on a Ø30 host succeeds, matching the official
        sample's Ø0.85 boss with a 1.0-in callout), but pick the nominal
        size that matches the host or the drawing representation lies.
        length with
        lf="fixed" (default) gives a fixed-length thread (the length string
        becomes an expression, e.g. "10"); lf="full" threads the whole
        cylinder. hand rh/lh, internal, num_starts and method map 1:1 to the
        UF fields (constants decoded from uf_modl_types.h:144-151:
        FIXED_LENGTH=0, FULL_THREAD=1, RIGHT_HAND=1, LEFT_HAND=2 - the old
        implementation passed invalid values, which is part of why this was
        blocked for 15 days).

        The loader creates via native UF_MODL_create_symb_thread with the
        proven 0x88 layout, then verifies with a native
        UF_MODL_ask_symb_thread_parms round-trip (same faces read back) plus
        a feature-count check before reporting success. Failures carry the
        UF_get_fail_message text and the live-known causes: "Invalid thread
        table entry." (callout missed the table) / "Threads overlapped."
        (this face already has a thread - delete it with nx_delete_feature)
        / "No target solid defined." (host face is not type-16). The
        drawing-side representation stays nx_draw_thread (GB/T 4459.1
        lines/arcs on views); this tool adds the real model feature the GUI
        would create.

        Shift 50 callout 表值预校验: BEFORE any NX traffic the callout is
        checked against the parsed thread tables (the same data NX reads,
        character-exact within form='s family) - a miss errors immediately
        with table-driven guidance instead of NX's terse "Invalid thread
        table entry.": an unknown form= names the family inventory; a
        callout spelled only in OTHER families names each spelling with its
        table values (44 班 live: GB193 spells M6_X_1.0, Metric spells
        M6_X_1 - fix the spelling or pass that family as form=); a callout
        spelled nowhere points at nx_list_thread_callouts. A resolved
        callout that other families ALSO spell with differing table values
        (49 班 live: M30_X_3.5 = Metric minor 26.158 vs GB193 26.211, both
        legitimate) succeeds but the message carries a caution line naming
        the alternatives - NX will use form='s values, and that choice must
        not stay invisible; the resolved table values always join the
        response message (family/unit/major/minor). When the thread tables
        are unreadable (base_dir= wrong / no UGII_BASE_DIR) the pre-check
        silently downgrades and NX validates the callout as before - a
        missing reference table never blocks the create. base_dir=
        overrides the table root for the pre-check only (same source as
        nx_list_thread_callouts); it never reaches NX.
        """
        try:
            pre = _check_symb_thread_callout(callout, form, base_dir)
        except NXToolError as error:
            raise MCPToolError(
                json.dumps(error.as_dict(), ensure_ascii=False)) from error
        result = SymbThreadResult(
            **await call(
                "nx_create_symb_thread",
                {
                    "body_id": body_id,
                    "cyl_face": cyl_face,
                    "start_face": start_face,
                    "callout": callout,
                    "form": form,
                    "length": length,
                    "lf": lf,
                    "hand": hand,
                    "internal": internal,
                    "num_starts": num_starts,
                    "method": method,
                },
            )
        )
        if pre is not None:
            # 50 班表值联动回显：解出的族/单位/直径进消息（应用的表值
            # 永远可见），跨族异值追加 caution——绝不静默选族
            note = ("callout table: family %s (%s table) major %s minor %s"
                    % (pre["family"], pre["table_unit"] or "?",
                       pre["major"], pre["minor"]))
            if pre["caution"]:
                note += "; " + pre["caution"]
            result = result.model_copy(
                update={"message": "%s; %s" % (result.message, note)})
        return result

    @mcp.tool()
    async def nx_list_thread_callouts(
        form: str = "GB193",
        q: str = "",
        base_dir: str = "",
    ) -> ThreadCalloutListResult:
        """List the NX thread-table callouts that nx_create_symb_thread accepts
        (螺纹表规格清单, shift 44).

        The NX thread dialog and UF_MODL_create_symb_thread read major/minor/
        pitch/angle from plain-text thread tables under
        ``%UGII_BASE_DIR%/ugii/`` - thd_metric.dat (mm families: GB193 M
        series, GB1415 ZM 米制锥螺纹, GB5796 梯形, GJB MJ, HB243 AG, Metric,
        Trapezoidal, Lowenherz, Spark Plug, ...) and thd_english.dat (in
        families: Unified, UNJ, Acme, Buttress, NPT). A family is one
        ``Name,0|1`` section of those files and IS the ``form=`` value the
        create tool takes; a callout only exists INSIDE its family and is
        matched character-exact (live 43rd shift: GB193 spells coarse pitch
        ``M6_X_1.0`` while the Metric family spells ``M6_X_1`` - same thread,
        different strings). This tool parses those files directly, so the
        valid callouts are programmatically enumerable instead of guessed or
        screenshotted from the GUI - zero NX traffic.

        form selects the family (case-insensitive; default GB193, the zh NX12
        GUI default); q is a case-insensitive substring filter on the callout
        (``q="M30"`` -> the M30 coarse/fine rows, ``q="ZM8"`` on form=GB1415,
        ``q="-NPT"`` on form=NPT). base_dir overrides the NX install root
        (defaults to the UGII_BASE_DIR environment variable) - pass it when
        NX lives somewhere the env var does not point at. The response always
        carries the full family inventory in ``forms`` (name + unit + file +
        entry count) so callers can discover what to ask for, and ``entries``
        echoes the raw table rows (callout/major/minor/pitch/tap_drill/shaft/
        depth) in the family's unit - the very values NX reads when the
        callout hits. Unknown family and missing table files are explicit
        NXToolErrors (NX_BAD_TOOL_PARAMS / NX_NO_THREAD_TABLE). The
        human-readable reference lives in docs/螺纹表callout清单.md.
        """
        try:
            tables = _load_thread_tables(base_dir or None)
        except NXToolError as error:
            raise MCPToolError(
                json.dumps(error.as_dict(), ensure_ascii=False)
            ) from error
        forms = [
            ThreadFormInfo(
                form=name,
                unit=info["unit"],
                file=info["file"],
                count=len(info["entries"]),
            )
            for name, info in tables.items()
        ]
        wanted = form.strip()
        matched = next(
            (name for name in tables if name.lower() == wanted.lower()), None)
        if matched is None:
            avail = ", ".join("%s(%d)" % (f.form, f.count) for f in forms)
            err = NXToolError(
                "NX_BAD_TOOL_PARAMS",
                "unknown thread-table form %r - available forms: %s"
                % (form, avail),
            )
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from err
        info = tables[matched]
        entries = info["entries"]
        needle = q.strip().lower()
        if needle:
            entries = [e for e in entries if needle in e["callout"].lower()]
        rows = [ThreadCalloutRow(**e) for e in entries]
        message = ("listed %d of %d callouts for form %s (%s, %s)"
                   % (len(rows), len(info["entries"]), matched,
                      info["unit"], info["file"]))
        if needle:
            message += " matching q=%s" % q
        return ThreadCalloutListResult(
            form=matched,
            unit=info["unit"],
            forms=forms,
            entries=rows,
            total=len(rows),
            message=message,
        )

    @mcp.tool()
    async def nx_query_thread_callouts(
        major: float,
        pitch: float = 0.0,
        q: str = "",
        base_dir: str = "",
    ) -> ThreadSpecQueryResult:
        """Reverse-lookup the NX thread table by nominal size (螺纹规格反向
        查询, shift 51) - the sibling of nx_list_thread_callouts.

        nx_list_thread_callouts enumerates ONE family (form=); this tool asks
        the question the other way round: "I need an M30x1.5 thread - which
        callout spellings exist for that, in which families, with which table
        values?" The 工艺工程师 thinks in nominal designations (M30, M30x1.5,
        ZM10), not in NX's family strings, and the live NX12 zh table proves
        spelling differs per family (GB193 spells coarse M6 "M6_X_1.0",
        Metric spells it "M6_X_1" - same thread, different strings), so
        picking callout=/form= blind is exactly what this prevents. Zero NX
        traffic - the thd_*.dat tables are parsed directly, the same data NX
        itself reads.

        major= is the nominal major diameter in MODEL mm (required). Every
        table entry whose parsed major matches within 1e-6 mm is returned -
        across ALL families; entries in thd_english.dat convert x25.4 first
        (row says converted_in=True). pitch= (optional, model mm, >0)
        narrows to that pitch: 30/1.5 -> the M30_X_1.5 rows only. q=
        (optional) is a case-insensitive substring filter on the callout on
        top (q="NPT" keeps only pipe-thread rows). Off-nominal table majors
        legitimately do NOT match: the live table stores M30_X_6 as
        major=30.500 and M300_X_24 as 301.000 - find those spellings via q=
        or nx_list_thread_callouts instead. Rows keep the RAW table strings
        (callout/major/minor/pitch/tap_drill/shaft/depth in the family's own
        unit - the very values NX reads) plus parsed model-mm
        major_mm/minor_mm/pitch_mm and the family's canonical taper (1:16
        for GB1415 ZM / NPT, None for parallel families) - the same fields
        nx_draw_thread's callout= resolution applies. Entries whose major
        column does not parse are skipped and counted in the message, never
        silently dropped.

        forms always carries the full family inventory (name + unit + file +
        entry count). Zero hits is a legitimate answer (rows empty; the
        message points at nx_list_thread_callouts for spelling discovery).
        Unknown install root (no UGII_BASE_DIR / base_dir wrong) is
        NX_NO_THREAD_TABLE. Feed a hit straight into nx_draw_thread
        (callout=<spelling> [family=<family>]) or nx_create_symb_thread
        (form=<family> callout=<spelling>); tap_drill on mm rows is the
        攻丝底孔 for the drilling op before tapping.
        """
        if not (major > 0.0):
            err = NXToolError(
                "NX_BAD_TOOL_PARAMS",
                "major= must be a positive nominal diameter in mm, got %r"
                % major)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from err
        if pitch and pitch < 0.0:
            err = NXToolError(
                "NX_BAD_TOOL_PARAMS",
                "pitch= must be >= 0 (0 = any pitch), got %r" % pitch)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from err
        try:
            tables = _load_thread_tables(base_dir or None)
        except NXToolError as error:
            raise MCPToolError(
                json.dumps(error.as_dict(), ensure_ascii=False)
            ) from error
        found = _query_thread_specs(tables, major, pitch, q)
        forms = [
            ThreadFormInfo(
                form=name,
                unit=info["unit"],
                file=info["file"],
                count=len(info["entries"]),
            )
            for name, info in tables.items()
        ]
        message = ("queried major=%s%s: %d callout(s) across %d of %d"
                   " thread-table famil%s"
                   % (major,
                      " pitch=%s" % pitch if pitch else "",
                      found["total"], found["families_matched"], len(forms),
                      "y" if found["families_matched"] == 1 else "ies"))
        if q.strip():
            message += " (q=%s)" % q
        if found["skipped"]:
            message += ("; %d row(s) skipped (non-numeric major column)"
                        % found["skipped"])
        if found["total"]:
            message += (" - pass callout=<spelling> [family=<family>] to"
                        " nx_draw_thread, or form=<family>"
                        " callout=<spelling> to nx_create_symb_thread")
        else:
            message += (" - no table entry carries that major (off-nominal"
                        " table values like M30_X_6 major=30.500 do not"
                        " match); enumerate spellings per family with"
                        " nx_list_thread_callouts")
        return ThreadSpecQueryResult(
            query_major=major,
            query_pitch=pitch,
            query_q=q,
            families_matched=found["families_matched"],
            total=found["total"],
            forms=forms,
            rows=[ThreadSpecQueryRow(**r) for r in found["rows"]],
            message=message,
        )

    @mcp.tool()
    async def nx_query_fit_tolerance(nominal: float, fit: str) -> FitQueryResult:
        """Look up GB/T 1800.1 (ISO 286-1) limit deviations for one nominal
        size (配合公差查询, shift 52 task 2) - the pure-Python sibling of
        nx_query_thread_callouts. ZERO NX traffic: works without NX running
        and never touches the bridge.

        The question it answers: "what will Ø25H7/g6 measure, is it a
        clearance/transition/interference fit, and what are the extremes?"
        - the numbers a 工艺工程师 needs BEFORE annotating (or to verify
        what NX just drew). fit= takes:
          - "H7" / "JS9"   hole side (UPPERCASE; H is the hole-basis zero,
                           JS is symmetric +-IT/2)
          - "K7" / "N7"    hole K/M/N/P/R/S (shift 53: Δ special rule)
          - "g6" / "k6"    shaft side (lowercase; h is the shaft-basis
                           zero, js symmetric)
          - "H7/g6"        hole-basis PAIR -> rows + pair verdict
                           (间隙/过渡/过盈 + 极限间隙/过盈)
          - "IT7"          standard-tolerance-only query (it_um set, rows
                           empty)

        Each row carries IT value, upper/lower deviation (μm and mm side by
        side, sign preserved) and the resulting limits of size; the
        fundamental field names where the base deviation came from (K~S
        hole rows name the Δ special rule: ES=-ei+Δ=ITn-ITn-1). The
        embedded table is DELIBERATELY narrow (v2, shift 53) - hole H/JS
        0-500 plus K/M/N/P/R/S 0-120 (grades 3-8 K/M/N / 3-7 P/R/S via
        the Δ special rule ES=-ei+Δ with Δ=ITn-ITn-1 derived from the
        embedded IT table; K/N >=IT9 ES=0, M >=IT9 =-ei(m), P/R/S >=IT8
        =-ei, grades 1~2 refused, <=3mm grade-independent =-ei); shaft
        h/js 0-500, c/d/e/f/g 0-120, k/m/n 0-120 (main segments), p/r/s
        0-120 (fine segments), t/u 24-50 (mm). Anything else raises
        NX_FIT_NOT_IN_TABLE naming the envelope instead of guessing
        (wrong fit numbers are worse than no numbers - consult GB/T 1800.1
        for the rest). k is grade-banded: k4~k7 only.

        Verification: the H/JS hole side is reconciled live against NX's
        own ISO-table echo (FitCalcEcho; NX12 computes real table
        deviations for hole-side codes only), and shift 53 extended that
        reconciliation to hole K~S (26/27 codes exact in
        work/test_fitks_probe_20261121.py; K9 echo=none is the NX border,
        its ES=0 standard value is pinned by GB/T 1800.3-1998 表 5-12);
        the shaft side is pinned by textbook-value unit tests. ⚠ shift 53
        erratum: the shaft n column had been mistyped 10/12 for 18-50
        (values of the >6~10 / >10~18 segments) - the standard main-segment
        values are 18-30=+15, 30-50=+17 (n6@25 is +28/+15, was +23/+10).
        The DRAWING is still annotated by NX (nx_create_*_dimension
        fit_code= / nx_set_dimension_fit) - this tool informs, it does
        not draw.
        """
        try:
            result = query_fit(float(nominal), str(fit or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return FitQueryResult(
            query_nominal=result["query_nominal"],
            query_fit=result["query_fit"],
            query_kind=result["query_kind"],
            it_um=result["it_um"],
            rows=[FitLimitRow(**r) for r in result["rows"]],
            pair=(FitPairSummary(**result["pair"]) if result["pair"] else None),
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_keyway(d: float, conn: str = "normal") -> KeywayQueryResult:
        """Look up the GB/T 1095-2003 keyway section for one shaft
        diameter (键槽查询, shift 54) - the pure-Python sibling of
        nx_query_fit_tolerance. ZERO NX traffic: works without NX
        running and never touches the bridge.

        The question it answers: "shaft Ø25 gets a key - which b*h,
        how deep are the grooves, which tolerance zones does the slot
        width carry, and how is the key marked?" - the numbers a
        工艺工程师 needs BEFORE planning the milling/slotting op (or to
        check an existing drawing). d= is the shaft (or hub bore)
        nominal diameter in mm; conn= picks the connection:
          - "normal"  正常联结 (default): shaft slot N9 / hub slot JS9
          - "tight"   紧密联结: shaft AND hub slot P9
          - "loose"   松联结 (sliding/guide keys): shaft H9 / hub D10
        Each result carries: key cross-section b*h, groove depths t1/t2
        with their +tol bands AND the drawing-annotation values
        d-t1 / d+t2 (轴槽深用 d−t1 或 t1 标注，轮毂槽深用 d+t2 标注),
        root radius r, both slot-width zones (ES/EI in um and mm with
        limits of size), the GB/T 1096 key marking (键 b*h*L with the
        standard length series to pick L from, L<=10*b), key
        tolerances (width h8, height h11) and the removal thread
        (附录A 起键螺孔, b>=8).

        The slot-width zones are DERIVED from GB/T 1800.1 at size b
        (H9=+IT9/0, JS9=+-IT9/2, N9 ES=0 above IT9, P9=-ei(p), D10=D+
        IT10) reusing the fit_tables IT/p data - NOT transcribed, which
        keeps them clear of the textbook print errata this route
        exposed (附表12's JS9 column is shifted one segment up:
        b=12~18 prints +-0.026, correct is +-0.0215; b=8~10 P9 prints
        -0.042, correct is -0.051 - both confirmed against
        mechtool.cn/164580 and IT arithmetic; N9/P9/H9/D10 textbook
        columns match the derivation exactly).

        The embedded table is DELIBERATELY narrow: shaft d 6~230 (20
        segments -> key b 2~50, the classic textbook d mapping; the
        2003 standard itself dropped the d column - >230 keys b 56~100
        have no authoritative d mapping to embed). Anything else raises
        NX_KEYWAY_NOT_IN_TABLE naming the envelope instead of guessing.
        This tool informs the process sheet - the drawing itself is
        annotated by NX (nx_create_dimension etc.)."""
        try:
            result = query_keyway(float(d), str(conn or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return KeywayQueryResult(
            query_d=result["query_d"],
            query_conn=result["query_conn"],
            segment=result["segment"],
            key_b=result["key_b"],
            key_h=result["key_h"],
            t1_mm=result["t1_mm"],
            t2_mm=result["t2_mm"],
            t1_tol=result["t1_tol"],
            t2_tol=result["t2_tol"],
            dt1_mm=result["dt1_mm"],
            dt2_mm=result["dt2_mm"],
            r_min=result["r_min"],
            r_max=result["r_max"],
            conn_cn=result["conn_cn"],
            shaft_zone=KeywayZone(**result["shaft_zone"]),
            hub_zone=KeywayZone(**result["hub_zone"]),
            key_mark=result["key_mark"],
            key_b_tol=result["key_b_tol"],
            key_h_tol=result["key_h_tol"],
            length_series=result["length_series"],
            removal_thread=result["removal_thread"],
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_center_hole(d: float, kind: str = "A") -> CenterHoleQueryResult:
        """Look up one GB/T 145-2001 center hole row (中心孔查询, shift
        55) - the pure-Python sibling of nx_query_keyway. ZERO NX
        traffic: works without NX running and never touches the bridge.

        The question it answers: "the shaft end needs center holes -
        what are the dimensions of the A-type d=4 center hole (cone
        mouth D, cone length l2, depth reference t), how is it
        annotated on the drawing, and which type fits which retention
        requirement?" - the numbers a 工艺工程师 needs BEFORE planning
        the center-drilling op (or to check an existing drawing).
        d= is the EXACT nominal in mm (bore d for A/B/R, thread
        nominal for C: 8 -> M8); kind= picks the type:
          - "A"  不带护锥 (default): d 0.5~10, columns D/l2/t
          - "B"  带护锥: d 1~10, columns D1/D2/l2/t (D1=60 deg cone
            large end, same values as A's D; D2=120 deg guard cone)
          - "C"  带螺纹: M3~M24, columns D1/D2/D3/l/l1 (motor rotors /
            ends that need hoisting; DIN 332-2 counterpart)
          - "R"  弧形: d 1~10, columns D/l_min/r_max/r_min (precision /
            regrinding-consistent location; r matches the R-type center
            drill GB/T 6078.3)
        Columns keep each type's OWN figure names (never flattened:
        B's D2 is the guard cone while C's D2 is the 60 deg cone).
        marking= carries the GB/T 4459.5-1999 annotation pair
        "<type><d>/<large end>" for the source-verified A/B examples
        (A4/8.5, A1.6/3.35, B2.5/8 per 教材表7-11 + mechtool); C/R
        formats are NOT guessed (empty + pointer to GB/T 4459.5).
        Retention guidance rides along in notes: 要求保留 -> B 型 /
        可以保留 -> A 型 / 不允许保留 -> A 型 (GB/T 4459.5-1999).

        The data is double/triple-sourced (164580 + 机械工程师设计手册
        merged matrix + R-drill GB/T 6078.3 arbitration + 60 deg cone
        geometric identities); one source typo (A d=0.8 l2) was
        arbitrated to 0.78 by the cone identity. The embedded rows are
        DELIBERATELY exact-nominal: anything else (d=4.1, d=15, M8.5)
        raises NX_CENTER_HOLE_NOT_IN_TABLE naming the series instead of
        guessing. This tool informs the process sheet - the drawing
        itself is annotated by NX (nx_create_note / nx_create_dimension)."""
        try:
            result = query_center_hole(str(kind or ""), float(d))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return CenterHoleQueryResult(
            status=result["status"],
            query_kind=result["query_kind"],
            type_cn=result["type_cn"],
            query_d=result["query_d"],
            d_nominal=result["d_nominal"],
            thread=result["thread"],
            bracketed=result["bracketed"],
            columns=[CenterHoleColumn(**c) for c in result["columns"]],
            marking=result["marking"],
            notes=result["notes"],
            d_list=result["d_list"],
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_relief_groove(
        d: float, table: int = 1, kind: str = "A"
    ) -> ReliefGrooveQueryResult:
        """Look up one GB/T 6403.5-2008 grinding-wheel relief groove
        selection (砂轮越程槽查询, shift 56) - the pure-Python closure of
        the shaft-process query suite (nx_query_fit_tolerance /
        nx_query_keyway / nx_query_center_hole / this). ZERO NX traffic:
        works without NX running and never touches the bridge.

        The question it answers: "the Ø25 shaft gets a grinding pass -
        how wide/deep is the relief groove on the cylinder (or the
        shoulder face, or the combined L-groove), what bottom radius,
        and which groove spec applies to a Ø80 journal on the same
        part?" - the numbers a 工艺工程师 needs BEFORE planning the
        grinding op (or to sanity-check a drawing).

        table= picks the standard's table:
          - 1 (default) 回转面及端面: d= is the workpiece diameter in mm
            (shaft for A/C/E, bore for B/D/F); kind= picks the 图1 type:
            "A" 磨外圆 (default, groove width b1) / "B" 磨内圆 (width b2)
            / "C" 磨外端面 / "D" 磨内端面 (axial width b1, radial depth
            h) / "E" 磨外圆及端面 (both legs b1) / "F" 磨内圆及端面
            (cylinder leg b2, face leg b1). The four d ranges (≤10 /
            >10~50 / >50~100 / >100) tile every positive d, and the
            segment's ALL columns come back (2~3 candidates): 2.3 条
            allows one spec for several diameters, 2.4 条 allows large
            diameters to take a smaller spec - picking within the
            segment is the engineer's call.
          - 2 平面: d= is the groove width b (exact nominal 2/3/4/5)
            -> r, depth H=0.5~1.0 (figure note).
          - 3 V形: d= is b (exact nominal 2/3/4/5) -> h, r.
          - 4 燕尾导轨: d= is the guide-rail height H (0<H≤5 as a range,
            else exact series 6/8/10/12/16/20/25/32/40/50/63/80)
            -> b=h, r; 燕尾斜角 α=30°~60°.
          - 5 矩形导轨: d= is H (exact series 8/10/12/16/20/25/32/40/
            50/63/80/100) -> b, h, r (groove flank 45°).
        kind= only applies to table=1 (A~F, case-insensitive).

        The data is triple-sourced (official 2008 standard PDF scan with
        per-cell pixel-verified spans + mechtool.cn 1986 full-text HTML
        colspans + ml21.com colspans; archives in work/tmp_relief/). Two
        transcription defects were arbitrated: the scanned reprint drops
        the ">" glyphs in 表1's d row (pinned back per the two HTML
        sources + range-tiling logic - ≤10 / >10~50 / >50~100 / >100),
        and ml21's d row spuriously excludes the b1=0.6 column from
        ≤10 (pinned to INCLUDE it per the official cell borders +
        mechtool colspan). Notes 1/2 (no sharp corners; r≤3h) and
        clauses 2.3/2.4/2.5 ride along. Non-nominal b/H (表2~表5) raises
        NX_RELIEF_GROOVE_NOT_IN_TABLE naming the series instead of
        guessing. This tool informs the process sheet - the groove
        itself is modeled/annotated by NX (nx_create_note /
        nx_create_dimension / sketch-extrude or revolve)."""
        try:
            result = query_relief_groove(int(table), float(d), str(kind or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return ReliefGrooveQueryResult(
            status=result["status"],
            table=result["table"],
            table_cn=result["table_cn"],
            query_kind=result["query_kind"],
            kind_cn=result["kind_cn"],
            query_d=result["query_d"],
            d_segment=result["d_segment"],
            columns=[ReliefGrooveColumn(**c) for c in result["columns"]],
            notes=result["notes"],
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_woodruff(b: float) -> WoodruffQueryResult:
        """Look up all GB/T 1098-2003 woodruff keyway rows for one key
        width (半圆键/月牙键槽查询, shift 56) - the pure-Python sibling
        of nx_query_keyway. ZERO NX traffic: works without NX running
        and never touches the bridge.

        The question it answers: "the drawing calls for a woodruff key
        6x10x25 - how deep is the shaft slot (t1) and the hub slot
        (t2), what tolerance zones does the slot width carry (normal
        N9/JS9, tight P9, loose H9/D10), what bottom radius, and how is
        the key blank marked?" - the numbers a 工艺工程师 needs BEFORE
        planning the woodruff slotting op (or to check a drawing).

        b= is the EXACT nominal key width in mm (1|1.5|2|2.5|3|4|5|6|8|
        10; 1e-6 window, no fuzzy). The 2003 revision DROPPED the
        shaft-diameter column (like GB/T 1095), so rows are selected by
        key width and SAME-WIDTH ROWS ALL COME BACK (b=2/3/4/6 two
        rows, b=5 three): pick the row by the drawing's key spec (or a
        design-handbook d mapping) - the tool never guesses a row from
        an unsourced d mapping.

        Each row carries: the normal-type key spec b*h*d1 (GB/T 1099.1,
        official-PDF-verified 16/16) and the flat-type spec (GB/T 1099.2
        - occasionally a different d1, e.g. 5x6.5x16 vs 5x5.2x19, both
        keyway sources agree); slot depths t1/t2 with their +tol bands
        (pinned per the two sources' printed rowspan structure - t2=2.8
        legitimately appears in both the +0.1 and +0.2 bands); bottom
        radius r min/max (164580 prints min/max transposed - arbitrated
        to the handbook order by min<max logic); the five slot-width
        zones DERIVED from GB/T 1800.1 at size b via the shift-54
        machinery (normal 轴N9/毂JS9, tight 轴毂P9, loose 轴H9/毂D10 -
        same letter set as GB/T 1095, all 15 printed band values
        cross-checked); the key marking GB/T 1099.1 键 b*h*d1 (sourced
        example; flat-type marking format not sourced, spec label only);
        key tolerances from the official scan (b width one merged
        0/-0.025 column - NOT banded h9; h and d1 h12-banded, all 32
        band cells agree with the IT12 identity, column ownership
        pinned by the official cell borders); chamfer s min/max.
        Notes ride along: slot symmetry tolerance per GB/T 1184-1996
        grade 7~9 (nominal = key width b); the (d-t1)/(d+t2) annotation
        rule ((d-t1) deviations negated). Non-nominal b raises
        NX_WOODRUFF_NOT_IN_TABLE naming the series instead of guessing.
        This tool informs the process sheet - the slot itself is
        modeled/annotated by NX (sketch-circle + nx_extrude subtract /
        nx_create_dimension)."""
        try:
            result = query_woodruff(float(b))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return WoodruffQueryResult(
            status=result["status"],
            query_b=result["query_b"],
            b_list=result["b_list"],
            rows=[WoodruffRow(**r) for r in result["rows"]],
            notes=result["notes"],
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_thread_undercut(
        pitch: float, side: str = "external", nominal: float = 0.0
    ) -> ThreadUndercutQueryResult:
        """Look up the GB/T 3-1997 thread run-out + undercut row pair for
        one exact-nominal pitch (螺纹收尾/肩距/退刀槽查询, shift 57) -
        the pure-Python sibling of nx_query_relief_groove. ZERO NX
        traffic: works without NX running and never touches the bridge.

        The question it answers: "before turning the M30x2 thread - how
        wide is the undercut, what diameter does the groove bottom get
        turned to (and which tolerance code), what bottom radius, how
        long is the thread run-out and the shoulder?" - the numbers a
        工艺工程师 needs BEFORE planning the turning/tapping op (or to
        sanity-check a drawing).

        pitch= is the EXACT nominal thread pitch P in mm (1e-6 window,
        no fuzzy). side= picks the table pair:
          - "external" (default) 表1 收尾/肩距 (x 一般/短的 + a 一般/
            长的/短的) + 表2 退刀槽 (g2 max width ~3P / g1 min width /
            groove diameter dg=d-offset / bottom radius r);
          - "internal" 表3 收尾/肩距 (X 一般/短的 + A 一般/长的 - the
            internal table has no 短的 shoulder) + 表4 退刀槽 (G1 一般/
            短的 width / groove diameter Dg=D+0.3 (P<=0.8) or D+0.5
            (P>=1) / radius R).
        nominal= (optional, thread nominal diameter d/D in mm) resolves
        the actual groove diameter and its tolerance band: external dg
        carries h13 (d>3mm) / h12 (d<=3mm) per 表2 注2 - the code
        selection rides on the thread nominal, the band width is
        DERIVED from GB/T 1800.1 at the resolved diameter via
        fit_tables (never transcribed); internal Dg carries H13.

        The data is triple-sourced (official GB/T 3-1997 standard scan
        as the primary source + 164580 + finesz HTML tables; archives
        in work/tmp_threadrelief/). Tables 2/3/4 agree cell-for-cell
        across all three; 表1's P=1.75 runout is the one dispute - both
        HTML sources print 1.3 (shared transcription chain) while the
        official scan pins 4.3 at 600dpi (consistent with the ~2.5P
        reference) - two HTML sources agreeing is NOT correctness, the
        official original arbitrates. 表2's P=5.5 g2=17.5 (breaking the
        ~3P pattern at 16.5) is the standard's own quirk, transcribed
        as printed. Pitches below the undercut tables' start (表2 self
        P=0.25, 表4 self P=0.5) return the runout row with
        undercut=null plus an explicit note - never a fabricated
        groove. Non-nominal pitch raises NX_THREAD_UNDERCUT_NOT_IN_TABLE
        naming the series instead of guessing. This tool informs the
        process sheet - the groove itself is modeled by NX (sketch +
        nx_extrude subtract / nx_create_symb_thread)."""
        try:
            result = query_thread_undercut(
                float(pitch), str(side or ""), float(nominal))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return ThreadUndercutQueryResult(
            status=result["status"],
            side=result["side"],
            side_cn=result["side_cn"],
            query_pitch=result["query_pitch"],
            nominal=result["nominal"],
            runout=ThreadRunoutRow(**result["runout"]),
            undercut=(ThreadUndercutRow(**result["undercut"])
                      if result["undercut"] is not None else None),
            resolved=(ThreadUndercutResolved(**result["resolved"])
                      if result["resolved"] is not None else None),
            notes=result["notes"],
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_spline(d: float) -> SplineQueryResult:
        """Look up the GB/T 1144-2001 rectangular-spline basic size
        series rows for one exact-nominal minor diameter (矩形花键尺寸
        系列查询, shift 57) - pure-Python sibling of the keyway query
        family. ZERO NX traffic: works without NX running and never
        touches the bridge.

        The question it answers: "the drawing marks a 6x23x28x6
        straight-sided spline - is minor diameter 23 the light or the
        medium series, what are the chamfer/corner values, and what
        are the d1/alpha reference values for generating-method
        machining?" - the numbers a 工艺工程师 needs BEFORE planning
        the spline broaching/milling op (or to sanity-check a
        drawing).

        d= is the EXACT nominal minor diameter in mm (series 11|13|16|
        18|21|23|26|28|32|36|42|46|52|56|62|72|82|92|102|112; 1e-6
        window, no fuzzy). Both series rows come back keyed by the
        standard's N x d x D x B marking: light= is None below d=23
        (the light series starts there) with an explicit note - never
        a guessed row; medium= always resolves for a nominal d. Each
        row carries the chamfer c / corner r (merged-cell spans
        expanded per the two rowspan sources) and the d1min/alpha-min
        reference values that apply to generating-method machining
        ONLY (table note; None where the standard leaves them blank).

        The data is triple-sourced (laparvalve flat transcription +
        机械工程师设计手册 inkcad new05252 rowspan + 嘉立创FA手册
        jlcfa rowspan; archives in work/tmp_spline/). Rows agree
        cell-for-cell once the merged cells are expanded; three
        laparvalve transcription defects were arbitrated by the two
        rowspan sources: d=92 B is 14 (not 11 - the B series steps
        12->14->16), d=72 medium d1min is 67.4 (not 67.7), d=56 light
        B is 10 (not "l0" - an OCR artifact).

        v1 deliberately embeds ONLY the size series: the tolerance-
        zone selection (internal d/D/B, external sliding/tight/fixed)
        and the position/symmetry tolerance tables stay in GB/T
        1144-2001 - secondhand transcriptions disagree on the
        precision-rows' semantics, and a wrong tolerance zone is worse
        than a refused query (notes point to the standard; the marking
        carries only the triple-sourced N x d x D x B spec, never a
        guessed tolerance-code string). Non-nominal d raises
        NX_SPLINE_NOT_IN_TABLE naming the series instead of guessing.
        This tool informs the process sheet - the spline itself is
        modeled/annotated by NX."""
        try:
            result = query_spline(float(d))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return SplineQueryResult(
            status=result["status"],
            query_d=result["query_d"],
            light=(SplineRow(**result["light"])
                   if result["light"] is not None else None),
            medium=SplineRow(**result["medium"]),
            notes=result["notes"],
            coverage=result["coverage"],
            message=result["message"],
        )

    @mcp.tool()
    async def nx_query_general_tolerance(
        size: float, table: int = 1, tol_class: str = "m"
    ) -> GeneralToleranceResult:
        """Look up one GB/T 1804-2000 general-tolerance cell for an
        untoleranced dimension (一般公差/未注公差查询, shift 58) - the
        pure-Python query face for "the drawing carries no tolerance on
        this size" (the complement of nx_query_fit_tolerance, which
        answers for dimensions that DO carry a fit code). ZERO NX
        traffic: works without NX running and never touches the bridge.

        The question it answers: the drawing says "GB/T 1804-m" (the
        marking every shop floor uses) and the process/inspection engineer
        asks "Ø30 untoleranced - how much deviation is allowed?"; or
        "chamfer C2 untoleranced - what does the standard allow?"; or
        "this angle has no tolerance - short leg 25 mm, what deviation
        applies?" - the numbers BEFORE quoting/inspecting a part.

        size= is the nominal size in mm - for table=1 (linear, default)
        the nominal dimension; for table=2 the radius/chamfer-height
        VALUE; for table=3 the angle's SHORTER LEG length (cone angles:
        the cone generatrix length, per 5.2). tol_class= is one of
        f(精密)/m(中等)/c(粗糙)/v(最粗), default m - the class the
        drawing policy states. The standard prints symmetric deviations
        only, so upper/lower carry +dev/-dev (mm for tables 1-2, decimal
        degrees for table 3; table 3 also carries the exact dev_deg/
        dev_min pair) and limit_upper/lower_mm = size ± dev for tables
        1-2 (e.g. size=25 class m -> ±0.2 -> 25.200/24.800). The whole
        segment row is echoed (row_mm / row_deg / row_display) so the
        answer stays self-documenting.

        Cells the standard prints as "—" come back as nulls with an
        explicit note - never a fabricated value: 表1 has NO f value in
        the >2000~4000 segment and NO v value in 0.5~3 (ISO 2768-1
        identical); the note names the classes that DO carry values
        there. 表2's f/m and c/v are printed merged cells (f==m, c==v);
        its four-segment layout (0.5~3, >3~6, >6~30, >30) is GB's own
        extension beyond ISO 2768-1's three segments - the >30 row is
        arbitrated by the official GB original only. Boundary semantics
        follow the standard's own segments ("0.5~3" includes both ends,
        ">3~6" the segment it closes). Sizes outside a table's coverage
        raise NX_GENERAL_TOL_NOT_IN_TABLE naming the envelope; bad
        table/class or size<=0 raise NX_BAD_TOOL_PARAMS. This tool
        informs the process/inspection sheet - the actual part geometry
        is modeled/annotated by NX."""
        try:
            result = query_general_tolerance(
                float(size), int(table), str(tol_class or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return GeneralToleranceResult(**result)

    @mcp.tool()
    async def nx_query_geo_tolerance(
        size: float = 0.0, table: int = 1, tol_class: str = "K"
    ) -> GeoToleranceResult:
        """Look up one GB/T 1184-1996 untoleranced geometrical-
        tolerance cell for a basic length + tolerance class (未注形位
        公差查询, shift 59) - the pure-Python sibling of
        nx_query_general_tolerance: GB/T 1804 governs untoleranced
        DIMENSIONS, GB/T 1184 the untoleranced GEOMETRY; the two
        markings "GB/T 1804-m" + "GB/T 1184-K" appear together near
        the title block of shop drawings. ZERO NX traffic: works
        without NX running and never touches the bridge.

        The question it answers: the drawing marks GB/T 1184-K and the
        process/inspection engineer asks "this face carries no
        flatness callout - what does the standard allow?"; or "the
        bore is untoleranced for perpendicularity, shorter leg 80 mm
        - how much?"; or "no runout callout on this journal - what
        does class K permit?" - the numbers BEFORE quoting/inspecting
        a part.

        table= picks the standard's table (1 直线度和平面度, default;
        2 垂直度; 3 对称度; 4 圆跳动). size= is the basic length the
        table headers call 基本长度, semantics per table: table=1 the
        line length for straightness / the longer side (or the round
        surface's diameter) for flatness; table=2 the SHORTER side of
        the right angle (longer side is the datum); table=3 the
        measured (shorter) feature's length; table=4 needs NO size -
        circular runout (radial/axial/any direction) is a single
        value per class (H 0.1 / K 0.2 / L 0.5), and a size passed
        with table=4 is explicitly rejected rather than silently
        ignored. tol_class= is H/K/L (default K - the class the
        common marking GB/T 1184-K states).

        ⚠ zone semantics, unlike GB/T 1804's symmetric deviations:
        value_mm is the tolerance-ZONE width (two-plane distance for
        flatness/straightness/perpendicularity/symmetry, max
        indicator movement for runout) - no upper/lower limit pair is
        fabricated. The whole class row is echoed (row_mm /
        row_display) so the answer stays self-documenting; 表3's
        merged cells (H=0.5 across ALL four segments, K=0.6 across
        ≤100 and >100~300) are arbitrated by the official print's
        ruling lines (pixel-verified on two independent scans) and
        pinned in tests. GB/T 1184-1996 is a cell-exact eqv adoption
        of ISO 2768-2:1989 - no modification points (cross-family
        identity pinned in tests, unlike GB/T 1804 表2). The standard's
        rule-based items ride along in notes: circularity = the
        diameter tolerance but never more than the radial runout
        value (5.1.2), cylindricity unspecified (5.1.3), parallelism
        = the size tolerance or the larger flatness/straightness
        value (5.2.1), coaxiality unspecified with runout as the
        extreme case (5.2.4), line/profile/position/angularity/total
        runout controlled by other tolerances (第4章). Sizes outside
        >0~3000 mm raise NX_GEO_TOL_NOT_IN_TABLE naming the envelope;
        bad table/class, size<=0, or size with table=4 raise
        NX_BAD_TOOL_PARAMS. This tool informs the process/inspection
        sheet - the actual part geometry is modeled/annotated by
        NX."""
        try:
            result = query_geo_tolerance(
                float(size), int(table), str(tol_class or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return GeoToleranceResult(**result)

    @mcp.tool()
    async def nx_query_counterbore(
        nominal: float, head: str = "socket"
    ) -> CounterboreResult:
        """Look up one GB/T 152.3-1988 cylindrical-head counterbore
        row for a thread nominal + screw-head family (圆柱头用沉孔
        查询, shift 59b) - the pure-Python query face for drilling and
        counterboring ops (zero NX traffic, works without NX running).

        The question it answers: the fixture plate or part carries an
        M6 socket-head cap screw and the process engineer asks "how
        big is the through hole, how big/deep is the counterbore?"
        - the drill and counterbore numbers BEFORE programming the
        drilling op.

        nominal= is the thread M size in mm - pass 6 for M6 (exact
        nominal, 1e-6 window, never fuzzy). head= picks the
        standard's table: socket (表1, GB 70 内六角圆柱头螺钉, 16
        sizes M1.6~M36 - the CNC/fixture workhorse, default) or
        cheese (表2, GB 65 开槽圆柱头螺钉 and GB/T 6190/6191 内六角
        花形圆柱头螺钉, 9 sizes M4~M20). The row carries d2 = 沉孔
        直径 (counterbore diameter), t = 沉孔深度 (counterbore
        depth), d1 = 通孔直径 (the through-hole drill size) and d3 -
        the diameter the standard's figure marks between the
        counterbore and the through hole, with NO verbal definition
        in the standard; d3 prints as "—" for nominal < M12 and comes
        back null with an explicit note - never a fabricated value.
        d1/d2/t all carry tolerance band H13 per the table note.
        Non-nominal sizes raise NX_COUNTERBORE_NOT_IN_TABLE naming
        the exact series (表2 has no M1.6~M3; both tables stop at
        M36/M20); bad head or nominal<=0 raise NX_BAD_TOOL_PARAMS.
        The GB/T 152.2-2014 (90° countersink) and GB/T 152.4 (hex
        bolt/nut counterbore) siblings are out of this tool's v1
        scope and named in the notes. This tool informs the process
        sheet - the actual holes are modeled/annotated by NX."""
        try:
            result = query_counterbore(float(nominal), str(head or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return CounterboreResult(**result)

    @mcp.tool()
    async def nx_query_countersink(nominal: float) -> CountersinkResult:
        """Look up one GB/T 152.2-2014 countersink row for an exact
        nominal size (沉头螺钉用沉孔查询, shift 60) - the pure-Python
        query face for 90° countersunk-screw holes (zero NX traffic,
        works without NX running).

        The question it answers: the part carries an M4 countersunk
        screw and the process engineer asks "how big is the 90°
        countersink mouth, how deep, and what drill for the through
        hole?" - the numbers BEFORE programming the drilling/spoting
        op.

        nominal= is the 公称规格 in mm - pass 4 for the M4 row
        (exact-nominal, 1e-6 window, never fuzzy). One row covers
        BOTH the countersunk/raised screw thread (M) and the
        self-tapping thread (ST) sharing that size - thread_m /
        thread_st echo which specs the row serves (either may be
        null; e.g. 5.5 is ST5.5 only). The row carries dh_min/dh_max
        (通孔: min = the nominal, the GB/T 5277 medium-assembly series
        H13; max is pinned derivable as min + IT13 band) and
        Dc_min/Dc_max (沉孔口径: the 2014 edition gives a toleranced
        RANGE - unlike the 1988 d2(H13) single value) plus
        t_approx_mm (锪孔深度近似值). 90°±1° countersink angle and the
        figure's coaxiality frame (◎ φIT12|A - the countersink must
        be coaxial with the through hole, datum A) ride in the notes;
        the marking per clause 4 is 沉孔 GB/T 152.2-<nominal>.

        ⚠ the 2014 edition CANCELLED M12/M14/M16/M20 (official
        foreword - "取消 M12、M14、M16 和 M20，增加 5.5 mm 的规格")
        and moved wood-screw countersinks to GB/T 152.5 - sizes
        outside 1.6~10 raise NX_COUNTERSINK_NOT_IN_TABLE naming the
        series and the cancellation (never a fabricated 1988 value;
        follow the drawing/company spec for larger countersinks);
        nominal<=0 raises NX_BAD_TOOL_PARAMS. This tool informs the
        process sheet - the actual holes are modeled/annotated by
        NX."""
        try:
            result = query_countersink(float(nominal))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return CountersinkResult(**result)

    @mcp.tool()
    async def nx_query_wood_screw_countersink(
        nominal: float
    ) -> WoodScrewCountersinkResult:
        """Look up one GB/T 152.5-2014 wood-screw countersink row for an
        exact nominal size (沉头木螺钉用沉孔查询, shift 62) - the
        pure-Python query face for wood-screw 90° countersunk holes
        (zero NX traffic, works without NX running).

        The question it answers: the part carries a countersunk wood
        screw of nominal d=5 and the process engineer asks "锥口锪多大、
        锪多深、底孔钻多大?" - the drill/countersink numbers BEFORE
        programming the op.

        nominal= is the 木螺钉公称规格 in mm (13 exact sizes
        1.6/2/2.5/3/3.5/4/4.5/5/5.5/6/7/8/10; 1e-6 window, never
        fuzzy). The row carries d1_min/d1_max (通孔: min=公称, the
        GB/T 5277 medium-assembly series for the 12 overlapping sizes,
        H13 band per the table footnote; the wood-screw-specific 5.5
        row's d1=6.0 is transcribed verbatim - 5277 has no M5.5) and
        dc_min/dc_max (沉孔大端口径: the 2014 edition gives a toleranced
        RANGE, unlike GB/T 152.2-1988's d2(H13) single value) plus
        t_approx (锪孔深度近似值). The 90°±1° cone angle and the
        figure's coaxiality frame (◎ φIT12|A - countersink coaxial
        with the through hole, datum A) ride in notes; the marking per
        clause 3 is 沉孔 GB/T 152.5-<nominal>, drawing per figure 2.

        GB/T 152.5-2014 (published 2014-06-24, effective 2015-03-01,
        2022 review: still current) PARTIALLY REPLACES GB/T 152.2-1988
        and took over the wood-screw rows from the 152 family; the
        13 official 表1 rows are embedded from the 国标电子书库 scan.
        Sizes outside the series (e.g. 1.8 or 12) raise
        NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE naming the series - never
        a fabricated 1988 value and never an interpolation; nominal<=0
        raises NX_BAD_TOOL_PARAMS. This tool informs the process sheet -
        the actual holes are modeled/annotated by NX."""
        try:
            result = query_wood_screw_countersink(float(nominal))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return WoodScrewCountersinkResult(**result)

    @mcp.tool()
    async def nx_query_rivet_hole(
        nominal: float, fit: str = "fine"
    ) -> RivetHoleResult:
        """Look up one GB/T 152.1-1988 rivet clearance-hole row for an
        exact-nominal rivet size + assembly column (铆钉用通孔查询,
        shift 63) - the pure-Python drill-selection face for riveting
        prep (zero NX traffic, works without NX running; the LAST
        piece of the GB/T 152 family, openstd confirms the 1988
        edition is current, replacing GB 152-1976).

        The question it answers: the bracket carries a d6 rivet and
        the process engineer asks "钉孔钻多大？粗装配呢?" - the drill
        numbers BEFORE programming the riveting op.

        nominal= is the 铆钉公称直径 in mm (0.6~36, exact-nominal
        1e-6 window, never fuzzy); fit= picks the column - fine
        (精装配, the default, covers d=0.6~16, 19 rows) or coarse
        (粗装配, covers d=10~36, 11 rows). ⚠ the standard carries
        exactly these TWO columns - there is NO medium column (unlike
        GB/T 5277's three-fit bolt-hole row); fit='medium' raises
        NX_BAD_TOOL_PARAMS naming the two columns so a 5277 habit
        cannot silently pick a wrong fit. The row carries d0_mm (钉孔
        直径 - per the table's own header note, d0 must exceed the
        rivet nominal so the rivet passes; no tolerance band is
        printed on d0 in this standard, so none is fabricated).
        Notes ride the original clauses: 钻孔 preferred over 冲孔
        (note 1 - punched holes carry hardened cracks, unimportant
        joints only; punch-then-drill with a 3~5mm allowance is the
        economical middle way) and d<8 is 精装配-only (note 2; the
        coarse column starts at d=10). Series sizes outside the
        chosen column (fine at d>=18, coarse at d<10) and non-series
        nominals (1.8/9/40) raise NX_RIVET_HOLE_NOT_IN_TABLE naming
        the coverage split - never an interpolation and never a
        borrowed GB/T 5277 bolt-hole value (a rivet hole is NOT a
        bolt hole). nominal<=0 raises NX_BAD_TOOL_PARAMS. This tool
        informs the process sheet - the actual holes are modeled/
        annotated by NX."""
        try:
            result = query_rivet_hole(float(nominal), str(fit))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return RivetHoleResult(**result)

    @mcp.tool()
    async def nx_query_center_drill(
        d: float, kind: str = "A"
    ) -> CenterDrillResult:
        """Look up one GB/T 6078 centre-drill row (A/B/R) for an
        exact-nominal center-hole diameter (中心钻查询, shift 64) - the
        pure-Python tool-selection face companion to
        nx_query_center_hole (zero NX traffic, works without NX
        running).

        The question it answers: the drawing marks a A2.5/8.5 center
        hole and the process engineer asks "which centre drill? how
        big is the shank, overall length, the marking, the cutting
        data?" - the numbers BEFORE programming the centre-drilling
        op.

        d= is the 中心孔直径 the drawing marks before the slash (2.5
        for A2.5/8.5; exact-nominal 1e-6 window, never fuzzy); kind=
        picks the drill form - A 不带护锥 (default, d=0.50~10.00 incl.
        the bracketed 0.50/0.63/0.80 rows 括号内尺寸尽量不采用), B
        带护锥 (d=1.00~10.00) or R 弧形 (d=1.00~10.00). GB/T 6078 has
        NO C-type centre drill (C 型带螺纹中心孔 is drilled+tapped,
        see nx_query_center_hole C 型) - any other kind raises
        NX_BAD_TOOL_PARAMS naming A/B/R.

        Columns ride the row exactly as each form prints them: shank
        d1 (h9) and overall length l (±2/±3 by row block - A/R split
        at 3.15/4.00, B at 2.00/2.50) everywhere; d2 (k12, the 60°
        cone large end == the GB/T 145 A 型 D column) only for B; r
        max/min (arc radius range == the GB/T 145 R 型 r columns) only
        for R; point_len_tol is null for R (no deviation column
        there). Cutting data rides the GB/T 6078.4-1998 表2
        performance values (1998 edition, labelled as such; 试坯 45
        钢, 8~10 m/min, feed 手动 for d<=2.00 so feed_mm_per_rev is
        null there).

        Current edition: GB/T 6078-2016 (openstd-confirmed, replacing
        the 1998 four parts); the 2016 full text is NOT publicly
        readable (adopted-standard copyright wall on openstd), so the
        values are pinned to the three 1998 official originals with
        the continuity chain documented in the module (DIN 333-1986
        shared rows identical, HMCT current catalog identical, TITEX
        table identical). Non-series d raises
        NX_CENTER_DRILL_NOT_IN_TABLE naming the per-kind coverage
        (B/R start at 1.00; if d matches an A-row bracketed size the
        error says so) - never an interpolation, and GB has no d=12.5
        row that DIN carries. d<=0 raises NX_BAD_TOOL_PARAMS. This
        tool informs the process sheet - the actual holes are
        modeled/annotated by NX."""
        try:
            result = query_center_drill(float(d), str(kind))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return CenterDrillResult(**result)

    @mcp.tool()
    async def nx_query_material(grade: str) -> MaterialResult:
        """Look up one GB/T 699-2015 grade row (材料牌号查询, shift 65) -
        表1 化学成分 + 表2 力学性能 for an exact 牌号 (zero NX traffic,
        works without NX running; the first material-face query tool -
        the question every process engineer asks on a new part: "45 钢
        棒料成分对不对？调质规范给多少？交货硬度多少？σb/σs 保多少？").

        grade= is the 牌号, e.g. "45", "45Mn", "65Mn" (case-insensitive,
        whitespace-stripped). "08Al" is accepted as the Al-killed
        variant of grade 08 (表1 footnote b: C/Mn lower bounds become
        unbounded, Mn<=0.45, Si<=0.03, total Al 0.020~0.070;
        al_variant=True; 表2 has no 08Al row so the mechanical block
        echoes the 08 row and says so).

        The response carries composition ranges exactly as 表1 prints
        them (Si 0.17~0.37, P/S <=0.035, Ni <=0.30, Cu <=0.25 uniform;
        Cr <=0.25 except 08 <=0.10 / 10 <=0.15) and the 表2 block:
        推荐热处理 (正火/淬火/回火 temps, null where the standard prints
        "—"; quench_medium 油淬 for 75/80/85 else 水淬 per footnote c),
        力学性能 minimums Rm/R_eL/A/Z/KU2 (2015 renamed 屈服点 σs to
        下屈服强度 R_eL; R_p0.2 allowed when yielding is not
        pronounced; KU2 only for the 25~50/25Mn~50Mn rows) and delivery
        hardness maxima 未热处理/退火 HBW (退火 null for the low-carbon
        rows). Notes ride the 2015 clauses (footnote c temperature
        adjustment ±30/±20/±50, footnote a hot-worked Cu<=0.20, 6.4.2
        impact scope, 6.4.4 25~60 Rm-20MPa relaxation, <=80mm scope).

        Current edition GB/T 699-2015 (2016-11-01, replacing
        GB/T 699-1999): values pinned to two independent official-scan
        copies and machine-reconciled (independent 表1 transcription
        identical; 1999 handbook page and the 1999 original 表3
        identical cell-for-cell except frozen version diffs - the F
        沸腾钢 grades and the A/E quality suffixes are GONE in 2015,
        grade 55 lost its 820/600 淬火/回火 suggestion, the oil-quench
        footnote moved 70->75). Grade 75 records the original's own
        misprint U20702 (=grade 70's code; series value would be
        U20752) in uni_code_note as printed - never corrected; 75/80
        share Rm 1080 as printed (not a transcription error).

        Out-of-table grades raise NX_MATERIAL_NOT_IN_TABLE naming WHY:
        08F/10F/15F/20F -> 沸腾钢 dropped in 2015 (query 08/10/15
        instead); 45A/45E -> 冶金质量分类 dropped (A/E is a 1999
        concept, P/S<=0.030/0.025); 40Cr/42CrMo/20CrMnTi -> GB/T 3077
        (not embedded); 60Si2Mn -> GB/T 1222; T8 -> GB/T 1298; Q235 ->
        GB/T 700; Y45 -> GB/T 8731; series gaps are never interpolated.
        An empty grade raises NX_BAD_TOOL_PARAMS. This tool informs
        the process sheet - procurement and heat-treatment planning
        happen outside NX."""
        try:
            result = query_material(str(grade))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return MaterialResult(**result)

    @mcp.tool()
    async def nx_query_alloy_material(grade: str,
                                      quality: str = "quality") -> AlloyMaterialResult:
        """Look up one GB/T 3077-2015 grade row (合金结构钢查询, shift 66) -
        表1 化学成分 + 表2 质量等级限值 + 表3 力学性能 for an exact 牌号
        (zero NX traffic, works without NX running; the alloy-sister of
        nx_query_material/GB/T 699 - the alloy structural steel face:
        "40Cr 调质后强度硬度保多少？42CrMo 油淬几度回火几度？20CrMnTi
        渗碳后心部强度多少？这批料 P/S 超不超 A 级？").

        grade= is the 牌号, e.g. "40Cr", "42CrMo", "40CrNiMo", "20CrMnTi"
        (case-insensitive, whitespace-stripped). "40CrA"/"42CrMoE" are
        accepted as the A (高级优质, P/S<=0.020) / E (特级优质,
        P<=0.020/S<=0.010) ordering variants per the 表1 footnote (any
        grade may be ordered with the A/E suffix; composition identical,
        only the 表2 quality-class limits differ). quality= selects the
        class for plain grades ("quality" default 优质 P/S<=0.030, "a",
        "e"); a suffix plus a conflicting quality= raises
        NX_BAD_TOOL_PARAMS. "38CrMoAl" (ends in "Al") and "25MnTiBRE"
        (ends in "RE") are exact grades, never parsed as variants.

        The response mirrors the standard's structure: composition
        ranges exactly as 表1 prints them ("—" -> null, never a
        residual limit; residual cu/cr/ni/mo maxima ride the 表2
        quality class), P/S per class, and mech_blocks = the 表3 rows
        (multi-row grades as printed: 20Mn2 one block with two quench
        variants 850+200/880+440; 35CrMnSi two blocks - the isothermal
        route 加热到880℃于280~310℃等温淬火 in isothermal_note plus the
        950/890 oil route, same mechanics; 40CrNi2Mo two blocks -
        正火890+850油淬+560~580空回 and the 试样 220℃两次回火 block with
        its own higher-strength row). Grades 30Cr2Ni2Mo/30Cr2Ni4Mo both
        print 统一数字代号 A50300 in the original - recorded as printed
        in uni_code_note, never corrected.

        Current edition GB/T 3077-2015 (official-scan page-by-page read
        + three-source machine reconciliation: independent caishuku
        transcription identical after adjudication; the 1999 handbook
        table pins 11 real 1999->2015 changes - P/S tightened
        0.035/0.025/0.015 -> 0.030/0.020/0.010, residual Cr/Ni/Mo
        columns added, sigma renamed to Rm/R_eL/A/Z/KU2, B range
        0.0005~0.0035 -> 0.0008~0.0035, 14 new grades, 18CrNiMnMoA
        renamed 18CrMnNiMo). Out-of-table grades raise
        NX_ALLOY_NOT_IN_TABLE naming WHY: 45/65Mn/Q235 -> GB/T 699
        (nx_query_material) / GB/T 700, 60Si2Mn -> GB/T 1222, T8 ->
        GB/T 1298, Y45 -> GB/T 8731; series gaps (41Cr, 43Cr,
        40CrNiMoV) are never interpolated. Empty grade /
        suffix-quality conflict raises NX_BAD_TOOL_PARAMS. This tool
        informs the process sheet - procurement and heat-treatment
        planning happen outside NX."""
        try:
            result = query_alloy_material(str(grade), str(quality))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return AlloyMaterialResult(**result)

    @mcp.tool()
    async def nx_query_hardness_convert(table: str, scale: str,
                                        value: float) -> HardnessConvertResult:
        """Look up one GB/T 1172-1999 conversion row (硬度及强度换算查询,
        shift 67) - the pure-Python query face for hardness-to-strength
        conversion at the heat-treatment / inspection bench (zero NX
        traffic, works without NX running; the "measured" sister of
        nx_query_material/nx_query_alloy_material: those answer "how
        hard should this grade be", this answers "what does this
        measured reading convert to": "图纸标 220~250HB，车间只有洛氏
        计该打多少 HRC？HRC 45.5 折 HV/σb 多少？这批 42CrMo 调质后
        HRC 48 折抗拉强度多少？").

        table= selects the standard's table: "carbon_alloy" = 表1 碳钢
        及合金钢 (main scale HRC 20.0~68.0 step 0.5, 97 rows: HRA/
        HR15N/HR30N/HR45N/HV/HBS/HBW + σb N/mm² split across 9 steel
        families 碳钢/铬钢/铬钒钢/铬镍钢/铬钼钢/铬镍钼钢/铬锰硅钢/
        超高强度钢/不锈钢 as sigma_blocks), "low_carbon" = 表2 低碳钢
        (main scale HRB 60.0~100.0, 81 rows: HR15T/HR30T/HR45T/HV +
        布氏两列 F/D²=10 / F/D²=30 handed over at 82.5/83.0 + single
        sigma_mpa). 表1's footnote excludes low-carbon steel; 表2 is
        the low-carbon complement - the two are complementary faces.

        scale= is the measured reading's scale (表1: HRC/HRA/HR15N/
        HR30N/HR45N/HV/HBS/HBW; 表2: HRB/HR15T/HR30T/HR45T/HV/HBS10/
        HBS30; a bare "HB" raises NX_BAD_TOOL_PARAMS asking for HBS or
        HBW - the standard prints both; 表1/表2 cross-family scales
        name the right table=). value= hits the printed value exactly
        when possible; otherwise it snaps to the nearest PRINTED value
        of that column (Rockwell-class tolerance 0.25, integer-column
        tolerance 5) with requested_value/matched_value/snap_note
        echoing the snap - the standard is a printed table, values are
        never interpolated or extrapolated. Cells printed 「—」 (column
        not covered: 表面洛氏三列止于 HRC 65.0, HBS 20.0~47.0, HBW
        40.0~60.5 with an overlap 40.0~47.0 where both print their own
        values, family columns start/end unevenly) come back null.

        Current edition GB/T 1172-1999 (openstd std_list confirms
        current; the "GB/T 1172-2017" some search summaries claim does
        not exist). Data arbitrated across three independent
        transcriptions (164580/易紧通, jlcfa/嘉立创FA机械设计手册,
        caishuku/材数库 + 时代仪器) - 2297 cells, 5 artifacts
        adjudicated 2:1 with monotonicity/column-endpoint structural
        identities (HRC 31.5 HRA=66.1, HRC 59.5 HR30N=76.9, HRC 55.0
        铬镍钢 σb=2058, HRB 95.0/95.5 rows as printed by 164580/jlcfa
        against a swapped transcription). Readings outside a column's
        printed range raise NX_HARDNESS_NOT_IN_TABLE naming the range
        and the nearest printed endpoint. σb is a reference conversion
        (footnote: precise values need a tensile test); ASTM E140/DIN
        50150/SAE J417 are different systems and are never mixed in.
        This tool informs the process/inspection sheet - acceptance
        testing happens outside NX."""
        try:
            result = query_hardness_convert(str(table), str(scale),
                                            float(value))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return HardnessConvertResult(**result)

    @mcp.tool()
    async def nx_query_roughness(param: str,
                                 value: float | None = None) -> RoughnessResult:
        """Look up one GB/T 1031-2009 surface-roughness parameter series
        row (表面粗糙度参数系列查询, shift 68) - the pure-Python query
        face for the process/inspection card's most-annotated parameter
        (zero NX traffic, works without NX running; the annotation side
        nx_create_roughness draws the symbol on the sheet, this answers
        "这个数能不能标、标了按什么取样长度评定": "Ra 3.2 的取样长度/
        评定长度多少？Ra 2.4 能不能标？Rz 50 按哪档取样长度？Rmr(c) 45
        在不在系列里？").

        param= selects the parameter: "Ra" = 轮廓的算术平均偏差 (表1
        第一系列 14 值 0.012~100 μm + 表A.1 补充系列 28 值 0.008~80 μm),
        "Rz" = 轮廓的最大高度 (表2 第一系列 17 值 0.025~1600 μm + 表A.2
        补充系列 32 值 0.032~1250 μm), "Rsm" = 轮廓单元的平均宽度 (表3
        第一系列 12 值 0.006~12.5 mm + 表A.3 补充系列 26 值 0.002~10.0
        mm, 附录A 孤印 0.023 - 0.020 与 0.040 之间印 0.023 不是 0.025,
        两份独立官方扫描同印, 照录不"修"), "rmr" = 轮廓的支承长度率
        Rmr(c) (表4 系列 10%~90% 共 11 值), "lr" = 取样长度 (表5 系列
        0.08~25 mm 共 6 值), "c" = 轮廓截面高度 c 的 Rz 百分数 (4.8 条
        系列 5%~90% 共 12 值). value= omitted returns the full series
        listing (mode=series).

        value= is a DESIGN-TIME series value, not a continuous reading:
        an exact hit echoes printed_value (原版印刷字符串, e.g. 0.010/
        2.0/0.0125) with series=preferred/supplementary (第一系列/补充
        系列, 4.3 条推荐优先 Ra, 6.6 条才选补充系列); Ra/Rz hits also
        return the recommended lr/ln and band label per 表6/表7 (ln=5×lr,
        5.2 条 - 按表选用时 lr 标注可省略). Out-of-band hits (Ra>80,
        Rz>320: beyond 表7's last band >50~320) return lr/ln null with
        an explicit "本标准未给出" note. A miss raises
        NX_ROUGHNESS_NOT_IN_SERIES naming the nearest printed value in
        each series and the gap - the discrete series is never snapped,
        interpolated or fabricated (67 班 hardness snap is the
        continuous-reading face; this is the discrete pick-a-value face,
        deliberately different).

        Current edition GB/T 1031-2009 (openstd std_list confirms
        current; replaces GB/T 1031-1995). 语义重定义课 (60 班):
        per GB/T 3505-2009 the 2009 edition renamed Ry->Rz, Sm->Rsm and
        sampling length l->lr - an old drawing's Rz (十点高度, obsolete)
        must NOT be read as the new Rz (轮廓最大高度); the series values
        themselves are unchanged across the edition. Data arbitrated
        from TWO independent digitizations of the official original
        (foodmate clean scan + 标准分享网 watermarked scan) agreeing
        cell-for-cell, zero disputes (evidence work_evidence/gbt1031/,
        错易格 450dpi 放大钉死: A.3 的 0.023, 表3 的 0.0125, 表6/表7
        首档 ≥, 表7 末档 >50~320). Selection guidance (哪道工序标多大)
        is outside this standard - annotation follows GB/T 131,
        evaluation rules GB/T 10610."""
        try:
            result = query_roughness(str(param), value)
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return RoughnessResult(**result)

    @mcp.tool()
    async def nx_query_spotface(nominal: float) -> SpotfaceResult:
        """Look up one GB/T 152.4-1988 hex-bolt/nut spot-face row for
        an exact-nominal thread size (六角头螺栓和六角螺母用沉孔查询,
        shift 60) - the pure-Python query face for spotting and
        through-hole drilling under hex bolts and nuts (zero NX
        traffic, works without NX running).

        The question it answers: the fixture plate carries an M12 hex
        bolt / nut and the process engineer asks "how big do I spot
        face (锪平), what drill for the through hole?" - the numbers
        BEFORE programming the op.

        nominal= is the thread M size in mm - pass 12 for M12
        (exact-nominal, 1e-6 window, never fuzzy). The row carries
        d2 = 锪平直径 (spot-face diameter for the bolt head / nut
        bearing surface, band H15), d1 = 通孔直径 (cell-exact GB/T
        5277 medium-assembly series, H13 - the drill size) and d3 -
        the diameter the standard's figure marks between the spot
        face and the through hole, with NO verbal definition in the
        standard; d3 prints as "—" below M12 and comes back null with
        an explicit note - never a fabricated value. This standard
        has NO numeric t column: the spot-face depth is a process
        guarantee (transcribed table note: just produce a flat
        annulus perpendicular to the through-hole axis) - unlike
        152.3's cylindrical-head counterbore where t is dimensioned.

        openstd confirms GB/T 152.4-1988 is the CURRENT edition (the
        AI-summary claim of a "152.4-2020" was checked and proven
        wrong); the values are arbitrated from two independent
        handbook transcriptions agreeing cell-for-cell plus
        structural identities (d1 == GB/T 5277 medium 28/28, d3 ==
        the official-arbitrated 152.3 values at shared sizes, d2 >=
        hex across-flats everywhere). Sizes outside M1.6~M64 raise
        NX_SPOTFACE_NOT_IN_TABLE naming the series; nominal<=0 raises
        NX_BAD_TOOL_PARAMS. This tool informs the process sheet - the
        actual holes are modeled/annotated by NX."""
        try:
            result = query_spotface(float(nominal))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return SpotfaceResult(**result)

    @mcp.tool()
    async def nx_query_clearance_hole(
        nominal: float, fit: str = "medium"
    ) -> ClearanceHoleResult:
        """Look up one GB/T 5277-1985 clearance-hole row for an exact
        nominal thread size + assembly fit (螺栓和螺钉通孔查询, shift
        60) - the pure-Python drill-selection face for plain through
        holes (zero NX traffic, works without NX running).

        The question it answers: the drawing shows a plain through
        hole for an M6 bolt with no fit note and the process engineer
        asks "what drill? and how does fine/medium/coarse change
        that?" - the foundation face under every counterbore tool
        (the d1 column of GB/T 152.2/152.3/152.4 IS this standard's
        medium series).

        nominal= is the thread M size in mm (M1~M150, exact-nominal
        1e-6 window, never fuzzy). fit= picks the assembly class:
        fine (精装配 H12, precision locating or reamed holes),
        medium (中等装配 H13, default - the shop standard), coarse
        (粗装配 H14, rough cast/forged holes or punched scrap). The
        row carries dh_mm (the drill size for the chosen fit) and the
        whole three-fit row_mm for context. Sizes outside M1~M150
        (note: M9 is not in the thread series) raise
        NX_CLEARANCE_HOLE_NOT_IN_TABLE naming the series; bad fit or
        nominal<=0 raise NX_BAD_TOOL_PARAMS. This tool informs the
        process sheet - the actual holes are modeled/annotated by
        NX."""
        try:
            result = query_clearance_hole(float(nominal), str(fit or ""))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return ClearanceHoleResult(**result)

    @mcp.tool()
    async def nx_query_tap_drill(
        nominal: float, pitch: float = 0.0
    ) -> TapDrillResult:
        """Look up GB/T 20330-2006 tap-drill row(s) for a thread
        nominal + optional exact pitch (攻丝前钻孔用麻花钻查询, shift
        61) - the pure-Python query face for tapping prep (zero NX
        traffic, works without NX running; the national-recommendation
        cross-check face for nx_list_threads' NX-table tap_drill
        column).

        The question it answers: the process sheet has an M6 tapped
        hole ("底孔钻多大？") or an M10×1.25 fine thread ("细牙底孔
        呢？") - the drill BEFORE tapping, with the internal-thread
        minor-diameter band that justifies it.

        nominal= is the thread 公称直径 in mm (M1~M56). pitch= is the
        exact thread pitch in mm - omit it (or pass 0) to list EVERY
        pitch row the standard carries for that nominal (coarse
        first; e.g. M6 → 1.0 coarse + 0.75 fine). Each row carries
        minor_5h_max / minor_6h_max / minor_7h_max / minor_min (the
        internal-thread minor-diameter limits per GB/T 197 tolerance
        grade - "—" cells come back null; the drill must land the
        hole's minor diameter inside the grade the drawing
        specifies, 5H strictest → 7H loosest) and drill_mm (the
        recommended tap drill - nominally ≈ d - P per the scope
        clause; grade deltas TD1 depend only on pitch, pinned as a
        structural identity test). The standard covers 表1 粗牙
        (37 rows M1~M56) and 表2 细牙 (91 rows M2.5~M52); 表3~表6
        (UNC/UNF inch + 55° pipe threads GB/T 7306.1/7307) are out
        of v1 scope and named in notes. Values are arbitrated: the
        official scan pins 表1 + 表2's first page cell-for-cell; the
        小径 columns are locked across all 128 rows by two identities
        (D1 min == round(D - 1.0825317·P, 3); max-min == TD1 with
        per-pitch uniqueness - which caught two transcription typos,
        arbitrated as M38×1.5 5Hmax=36.612 / M48×3 6Hmax=45.252); the
        drill column is cross-checked against two manufacturer
        quick-reference tables and JIS-lineage spot checks.
        Out-of-table pairs raise NX_TAP_DRILL_NOT_IN_TABLE naming the
        envelope; nominal<=0 or negative pitch raise
        NX_BAD_TOOL_PARAMS. This tool informs the process sheet - the
        actual holes are modeled/annotated by NX."""
        try:
            result = query_tap_drill(float(nominal), float(pitch))
        except FitQueryError as exc:
            err = NXToolError(exc.code, exc.message)
            raise MCPToolError(
                json.dumps(err.as_dict(), ensure_ascii=False)) from exc
        return TapDrillResult(**result)

    @mcp.tool()
    async def nx_list_threads(base_dir: str = "") -> ThreadListResult:
        """Scan the model for symbolic threads and join the NX thread table -
        the machining-list data source (模型侧螺纹清单, shift 45).

        The loader asks UF_MODL_ask_symb_thread_parms on EVERY feature of the
        work part (the shift-42/43 ask-back route); a zero return means the
        feature IS a symbolic thread, anything else just means "not a thread"
        - so the scan never errors on ordinary features and carries zero NX
        writes. Each row echoes the NX-stored raw values: callout/form (the
        character-exact table spelling), major/minor/tapped_dia/pitch/angle,
        internal (内螺纹 vs 外螺纹), hand (rotation 1=right / 2=left),
        num_starts, length_flag (1 = 全长 FULL_THREAD), the thread axis, and
        the host cylinder face as BODY_n:f<i> (face_index in the
        nx_list_faces space of the registered body; empty body_id = host not
        registered).

        The thread-table row is joined on the exact (form, callout) pair
        (shift-44 parser): matched rows carry tap_drill (攻丝底孔) /
        shaft_dia (杆径) / table_unit - tap drill is the internal-thread
        column, shaft dia the external one. Rows whose (form, callout)
        missed the tables (manual/custom threads) are KEPT with
        matched=False and counted into ``unmatched`` - never silently
        dropped. When the thd_*.dat files cannot be located the scan still
        succeeds (all rows unmatched) and the message names the reason;
        pass base_dir to point at an NX install root explicitly.

        Pair with nx_export_thread_list for the 螺纹加工清单 deliverable, or
        read rows directly: tap drill feeds the drilling op before tapping
        (nx_mark_holes_op can stamp the walls via face_index addresses).
        """
        scan = await _scan_model_threads(call)
        rows = scan["rows"]
        note = ""
        try:
            tables = _load_thread_tables(base_dir or None)
            joined, unmatched = _join_thread_rows(rows, tables)
        except NXToolError as error:
            joined = _join_thread_rows(rows, {})[0]
            unmatched = len(joined)
            note = "; thread table unavailable (%s: %s)" % (
                error.code, error.message)
        message = "%s; %s" % (scan["message"], _thread_summary(joined))
        if unmatched:
            message += "; %d thread(s) missed the thread table (matched=False)" % (
                unmatched)
        if note:
            message += note
        return ThreadListResult(
            features_scanned=scan["features_scanned"],
            count=len(joined),
            unmatched=unmatched,
            rows=[ThreadRow(**r) for r in joined],
            message=message,
        )

    @mcp.tool()
    async def nx_export_thread_list(
        path: str,
        base_dir: str = "",
        fmt: Literal["csv", "xlsx"] = "csv",
    ) -> ExportResult:
        """Export the model's symbolic threads as a machining list
        (螺纹加工清单) - CSV or Excel.

        Runs nx_list_threads (ask-back scan + thread-table join) and writes
        one row per thread into the workspace file ``path``: no/体/面/类型
        (内螺纹|外螺纹)/规格代号/标准族/螺距/大径/小径/攻丝底孔/杆径/单位/
        螺纹长度/旋向/线数/加工方式/特征名/表匹配 (UTF-8 BOM for the CSV so
        Excel opens it correctly). 全长 marks length_flag=FULL_THREAD rows;
        攻丝底孔 (tap drill) applies to internal threads, 杆径 (blank shaft)
        to external ones - the other column stays empty. Numeric columns are
        written as numbers when the raw value parses, keeping the table's
        raw string otherwise.

        The 表匹配 column is 是 only when the (form, callout) pair hit the
        NX thread table - 否 rows have no tap drill to give (manual/custom
        thread) and the message counts them; verify those by hand. When the
        part has no symbolic thread features the call errors with
        NX_NO_THREADS before any file is written. fmt="xlsx" writes the
        same table as a real workbook (worksheet 螺纹清单, bold frozen
        header); the path is normalized for xlsx like the other exports
        (.csv suffix swapped to .xlsx, missing suffix appended).
        """
        resolved = resolve_path(path)
        if fmt == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        scan = await _scan_model_threads(call)
        rows = scan["rows"]
        try:
            tables = _load_thread_tables(base_dir or None)
            joined, _unmatched = _join_thread_rows(rows, tables)
        except NXToolError as error:
            joined = _join_thread_rows(rows, {})[0]
        if not joined:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_NO_THREADS",
                        "no symbolic thread feature found in the active part "
                        "(scanned %d feature(s)); create threads with "
                        "nx_create_symb_thread first" % (
                            scan["features_scanned"]),
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        writer = _write_thread_xlsx if fmt == "xlsx" else _write_thread_csv
        message = await asyncio.to_thread(writer, resolved, joined)
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_list_tap_holes(base_dir: str = "") -> TapHoleMapResult:
        """Internal threads joined with their host holes' positions - the
        tap-drill sheet data (攻丝孔位数据, shift 46).

        Runs the nx_list_threads scan + thread-table join (tap drill for
        every internal thread) and the nx_list_holes wall scan over EVERY
        registered solid body, then joins each internal thread to its wall
        on the (body_id, face_index) address - both scans index the
        registered body's GetFaces() in order (the BODY_n:f<i> convention),
        so the join is exact. Each row carries: callout/form/pitch +
        tap_drill (攻丝底孔, table join) + x/y/z (wall axis mid-height, the
        drill position) + hole_dia (the MODELED wall diameter - symbolic
        threads do not change geometry, so this shows whether the modeled
        hole really is at tap-drill size) + hole_depth/full_wall/op.

        rows hold ONLY internal threads; external ones stay in
        nx_list_threads and are counted in ``external``. unmatched_table /
        unmatched_hole count rows with no tap drill (manual thread, missed
        the table) or no wall match (unregistered host body, wall rejected
        by the cylinder fit) - those rows are KEPT with the respective
        cells empty, never silently dropped. When the thd_*.dat files
        cannot be located the scan still succeeds (all rows unmatched,
        message names the reason); pass base_dir to point at an NX install
        root explicitly. Zero NX writes.

        Pair with nx_export_tap_hole_map for the 攻丝孔位清单 deliverable
        (one sheet: drill position + tap drill + thread spec), or read rows
        directly to plan the drilling op (nx_mark_holes_op can stamp the
        walls via the face addresses).
        """
        data = await _build_tap_rows(call, base_dir)
        message = "%s; %s" % (data["message"], _tap_map_summary(data["rows"]))
        return TapHoleMapResult(
            features_scanned=data["features_scanned"],
            count=len(data["rows"]),
            internal=data["internal"],
            external=data["external"],
            unmatched_table=data["unmatched_table"],
            unmatched_hole=data["unmatched_hole"],
            bodies_scanned=data["bodies_scanned"],
            rows=[TapHoleRow(**_tap_row_contract(r)) for r in data["rows"]],
            message=message,
        )

    @mcp.tool()
    async def nx_export_tap_hole_map(
        path: str,
        base_dir: str = "",
        group_by: Literal["", "op"] = "",
        fmt: Literal["csv", "xlsx"] = "csv",
        subtotal: bool = False,
    ) -> ExportResult:
        """Export the tapped-hole position sheet (攻丝孔位清单) - CSV or
        Excel.

        Runs nx_list_tap_holes data (internal threads + thread-table tap
        drill + hole-wall positions) and writes one row per internal
        thread into the workspace file ``path``: no/体/面/规格代号/标准族/
        螺距/攻丝底孔/孔径/X/Y/Z/孔深/螺纹长度/旋向/完整壁/工序/特征名/
        孔匹配/表匹配 (UTF-8 BOM for the CSV so Excel opens it correctly).
        The drill position x/y/z is the wall axis mid-height; 孔径 is the
        modeled wall diameter to cross-check against 攻丝底孔 (the table
        value) - when they differ the modeled hole is NOT at tap-drill
        size and the drilling op must decide which wins. 全长 marks
        length_flag=FULL_THREAD threads; 完整壁=否 flags partial walls
        (cross-drilled / milled flats) whose position needs manual
        verification; 工序 carries the hole-wall OP tag stamped with
        nx_set_attribute (the nx_export_hole_table_csv group_by=op key).

        Operation grouping (shift 47): with group_by="op" the sheet sorts
        by that tag - the CSV stays one flat filterable table with the 工序
        column carrying the group; the xlsx gets one bold section row per
        工序 (tagged ops ascending, untagged rows last under unassigned,
        no renumbered inside each group).
        Rows whose wall did not join (孔匹配=否) have no tag to group by
        and always land in the unassigned section. Exporting with
        group_by="op" before any wall is tagged still works - every row
        lands in the unassigned section and the message says so.

        Subtotal rows (shift 50): the xlsx already appends one plain 小计
        row after each group's data rows when group_by="op" (shift 49) -
        hole count + per-callout spec mix. subtotal=True opts the CSV into
        the same 小计 rows for the print-and-read drilling card; the
        default stays False because the flat filterable table IS the CSV's
        reason to exist (the 49 班 trade-off, resolved opt-in - filterers
        get a clean table, printers pass subtotal=True). subtotal= without
        group_by="op" is rejected NX_BAD_TOOL_PARAMS (there is nothing to
        subtotal - never a silent no-op).

        孔匹配=否 rows (host face not in the wall scan) export with empty
        position/depth cells and are counted in the message - verify those
        positions by hand; 表匹配=否 rows (manual thread, missed the
        table) have no tap drill to give. When the part has no symbolic
        thread the call errors with NX_NO_THREADS; when it has threads but
        none internal it errors with NX_NO_INTERNAL_THREADS (external
        threads belong in nx_export_thread_list) - either way no file is
        written. fmt="xlsx" writes the same table as a real workbook
        (worksheet 攻丝孔位, bold frozen header); the path is normalized
        for xlsx like the other exports (.csv suffix swapped to .xlsx,
        missing suffix appended).
        """
        resolved = resolve_path(path)
        if fmt == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        if subtotal and group_by != "op":
            raise MCPToolError(json.dumps(
                NXToolError(
                    "NX_BAD_TOOL_PARAMS",
                    "subtotal= applies to group_by=op only - pass"
                    ' group_by="op" (the 小计 rows are per-op) or drop'
                    " subtotal; the flat table stays filterable",
                ).as_dict(), ensure_ascii=False))
        data = await _build_tap_rows(call, base_dir)
        scan_msg = data["message"]
        if data["internal"] + data["external"] == 0:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_NO_THREADS",
                        "no symbolic thread feature found in the active part "
                        "(scanned %d feature(s)); create threads with "
                        "nx_create_symb_thread first" % (
                            data["features_scanned"]),
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        if not data["rows"]:
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_NO_INTERNAL_THREADS",
                        "%d symbolic thread(s) found but none internal - the "
                        "tap-hole map covers 内螺纹 only; export the thread "
                        "list (nx_export_thread_list) for the external "
                        "rows" % (data["internal"] + data["external"]),
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        writer = _write_tap_xlsx if fmt == "xlsx" else _write_tap_csv
        if fmt == "xlsx":
            message = await asyncio.to_thread(
                writer, resolved, data["rows"], group_by)
        else:
            message = await asyncio.to_thread(
                writer, resolved, data["rows"], group_by, subtotal)
        message = "%s; %s" % (message, scan_msg)
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_export_stock_list(
        path: str,
        body_id: str = "",
        stock_type: Literal["auto", "box", "cyl"] = "auto",
        axis: str = "",
        allow: float = 2.0,
        standard: bool = False,
        density: float = 7.85,
        use_material_density: bool = True,
        fmt: Literal["text", "csv", "xlsx"] = "csv",
    ) -> StockListResult:
        """Export the per-body blank-stock plan (下料规格/材料定额清单,
        shift 44) - the read-only planning sibling of nx_create_stock.

        For every registered solid body the blank spec is derived
        ANALYTICALLY from nx_list_body_bboxes data (bbox + solid volume +
        analytic cylinder faces) and written to a quota table; the model is
        NOT mutated - no stock body is created (that is nx_create_stock's
        job; feed its dia= with the dia this plan recommends to make the
        planned blank real). Sizing mirrors create_stock exactly: box adds
        2×allow per side (default allow=2.0), cyl length = axis extent +
        2×axial, utilization = part volume / analytic stock volume. cyl dia
        covers the section bbox diagonal + 2×allow (create_stock's auto
        convention - square-section safe) unless the body has analytic
        cylinders parallel to the stock axis, in which case the true
        turning diameter 2×max(radius) is used (the coaxial case the
        diagonal over-covers), with a plausibility guard that falls back to
        the diagonal when the cylinder radius exceeds the section bbox.
        stock_type=auto picks cyl only for the parallel-cylinder case, box
        otherwise; axis defaults to the longest bbox dimension (ties prefer
        z, then x - the create_stock rule), axis=x/y/z pins it.

        standard=True snaps the cyl diameter up to the embedded GB/T 702
        常用热轧圆钢 series (approximate reference - the standard text
        wins; the note column records every snap). density (g/cm³, default
        steel 7.85) turns volumes into 毛坯质量kg per row - the procurement
        figure. Per-material density (shift 48, same rules as the assembly
        quota): the work part's 材料 attribute (MATERIAL/NX_Material/材料/
        材质/MATERIAL_SPEC - NX renames a user MATERIAL to NX_Material on
        save, both spellings are queried) picks the density from the
        embedded GB handbook reference table and the applied value is
        always recorded in the note column (材料 X → 密度 Y g/cm³, never
        opaque); a grade that maps nowhere keeps density= with the note
        saying so. use_material_density=False forces density= for every
        row. fmt=csv (default, utf-8-sig Excel-ready) / xlsx (工作表
        下料清单, frozen bold header) / text. body_id restricts the plan to
        one registered body (the material is part-level - the work part's
        own attribute applies to every body of the plan; per-body
        materials need the assembly route). Zero model writes and
        read-only NX traffic (one bbox scan + one part-attribute read).
        Errors: NX_NO_BODIES when nothing is registered, NX_BAD_TOOL_PARAMS
        for allow<0 / density<=0 / bad axis or stock_type.
        """
        if allow < 0:
            err = NXToolError("NX_BAD_TOOL_PARAMS", "allow must be >= 0")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        if density <= 0:
            err = NXToolError("NX_BAD_TOOL_PARAMS", "density must be > 0")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        resp = await call("nx_list_body_bboxes", {"body_id": str(body_id or "")})
        raws = resp.get("rows") or []
        if not raws:
            err = NXToolError(
                "NX_NO_BODIES",
                "no registered solid bodies to plan - run nx_list_bodies "
                "first (unregistered bodies cannot be planned)")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        # work-part material (shift 48): one read-only attribute scan feeds
        # every row - the single-part quota is one part, so the part's own
        # 材料 attr is the material source (the nx_list_attributes
        # orchestration route; nx_list_body_bboxes stays attr-free so the
        # C# ListBodyBoxes DLL does not move)
        attr_resp = await call("nx_list_attributes", {})
        attrs = attr_resp.get("attributes") or {}
        mat = _part_material(attrs)
        rho = _material_density(mat) if (use_material_density and mat) else None
        eff_density = rho if rho is not None else density
        if use_material_density and mat and rho is not None:
            density_note = ("材料 %s → 密度 %g g/cm³（手册近似值）"
                            % (mat, rho))
        elif use_material_density and mat:
            density_note = ("材料 %s 未映射 → 默认密度 %g g/cm³"
                            % (mat, density))
        else:
            density_note = ""
        rows: list[StockListRow] = []
        for raw in raws:
            spec = _stock_spec(
                [float(v) for v in raw.get("bbox_min") or (0.0, 0.0, 0.0)],
                [float(v) for v in raw.get("bbox_max") or (0.0, 0.0, 0.0)],
                float(raw.get("volume_mm3") or 0.0),
                raw.get("cylinders") or [],
                stock_type, axis, allow, standard)
            part_vol = float(raw.get("volume_mm3") or 0.0)
            util = (part_vol / spec["stock_volume_mm3"] * 100.0
                    if spec["stock_volume_mm3"] > 0 else 0.0)
            if density_note:
                spec["note"] = "%s; %s" % (spec["note"], density_note) \
                    if spec["note"] else density_note
            rows.append(StockListRow(
                body_id=str(raw.get("id") or ""),
                material=mat,
                part_volume_mm3=part_vol,
                utilization_pct=round(util, 2),
                stock_mass_kg=spec["stock_volume_mm3"] * eff_density / 1e6,
                **spec))
        resolved = resolve_path(path)
        if fmt == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        message, _warnings = await asyncio.to_thread(
            _export_stock_list, resolved, rows, fmt)
        if use_material_density:
            if rho is not None:
                message = "%s; per-material density: 1/1 part mapped (%s→%g)" % (
                    message, mat, rho)
            elif mat:
                message = ("%s; per-material density: 0/1 part mapped; "
                           "material %s unmapped → default %g g/cm³"
                           % (message, mat, density))
            else:
                message = ("%s; per-material density: 0/1 part mapped; "
                           "part has no 材料 attribute → default %g g/cm³"
                           % (message, density))
        return StockListResult(
            body_count=len(rows), rows=rows, path=resolved, message=message)

    @mcp.tool()
    async def nx_list_assembly_stock() -> AssemblyStockListResult:
        """One planning row per DISTINCT prototype part of the assembly
        (装配下料数据源, shift 46) - read-only.

        Walks the component tree (nx_list_assembly route), dedups the
        prototype parts by file path and totals every instance into
        ``qty``; each solid body of the prototype is scanned IN THE
        PROTOTYPE'S OWN SPACE (bbox + volume + type-16 analytic cylinders,
        the shift-44 feed) - blank sizing is placement-independent, so the
        assembly's transforms never enter the numbers and the sheet is
        identical no matter how the components sit. qty is the purchase/
        cutting multiplicator (nx_export_assembly_stock_list multiplies
        the per-blank mass by it). attrs echoes the prototype part's
        string user attributes (material / drawing number, the BOM
        columns). body_count=0 marks an unloaded or featureless prototype
        - the row is KEPT and the message names the count (never silently
        dropped). The assembly part's own bodies are not scanned
        (assemblies rarely carry solids; nx_list_body_bboxes covers the
        single-part case). Zero NX writes.
        """
        return AssemblyStockListResult(
            **await call("nx_list_assembly_stock", {}))

    @mcp.tool()
    async def nx_export_assembly_stock_list(
        path: str,
        stock_type: Literal["auto", "box", "cyl"] = "auto",
        axis: str = "",
        allow: float = 2.0,
        standard: bool = False,
        density: float = 7.85,
        use_material_density: bool = True,
        fmt: Literal["csv", "xlsx"] = "csv",
    ) -> ExportResult:
        """Export the assembly-level blank-stock quota (装配下料/材料定额
        清单) - CSV or Excel.

        Runs nx_list_assembly_stock and derives each prototype body's
        blank spec with the SAME shift-44 rules as nx_export_stock_list
        (box = bbox + 2×allow per side; cyl dia prefers the true turning
        diameter 2×max(coaxial analytic cylinder radius) over the section
        bbox diagonal, with the plausibility guard; standard=True snaps
        the cyl dia up to the embedded GB/T 702 round-bar series;
        stock_type=auto picks cyl only for the coaxial-cylinder case).
        One row per prototype part × body, quantity multiplied:
        columns 零件|路径|数量|体|材料|毛坯形式|规格|轴向|毛坯体积|零件体积|
        利用率|单件毛坯质量kg|合计毛坯质量kg|备注 - 单件 is the per-blank
        mass, 合计 = 单件 × qty (the procurement figure for the whole
        assembly). body_count=0 prototypes export as a row with empty
        spec columns and the note 未取到实体（未加载或无实体） - verify
        those by hand.

        Per-material density (shift 47): the prototype part's 材料
        attribute (attrs: MATERIAL/NX_Material/材料/材质, the BOM column)
        picks the density per part from the embedded reference table
        (GB handbook approximations: 钢 7.85, 304→7.93, HT*→7.2, QT*→7.3,
        铝 6061→2.70, 7075→2.81, H62→8.5, TC4→4.43, 尼龙→1.15 ...);
        use_material_density=False forces the density= parameter for every
        row. An attribute that maps nowhere keeps density= and the note
        says so (材料 X 未映射 → 默认密度); the applied value is always
        recorded in 备注 - the numbers are never opaque. density= stays
        the fallback for parts without a material attribute.

        The model is NOT mutated (planning only - nx_create_stock builds
        the real blank per part). Errors: NX_NO_ASSEMBLY when the active
        part has no components (use nx_export_stock_list for the
        single-part plan), NX_NO_BODIES when no prototype part carries a
        solid body. fmt="xlsx" writes worksheet 装配下料清单 (bold frozen
        header); the path is normalized for xlsx like the other exports.
        """
        if allow < 0:
            err = NXToolError("NX_BAD_TOOL_PARAMS", "allow must be >= 0")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        if density <= 0:
            err = NXToolError("NX_BAD_TOOL_PARAMS", "density must be > 0")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        resp = await call("nx_list_assembly_stock", {})
        proto_rows = resp.get("rows") or []
        if not proto_rows:
            err = NXToolError(
                "NX_NO_ASSEMBLY",
                "active part has no components (not an assembly) - run "
                "nx_export_stock_list for the single-part plan")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        out_rows: list[dict[str, Any]] = []
        n_no_body = 0
        n_mapped = n_mat_unmapped = 0
        mapped_names: list[str] = []
        for raw in proto_rows:
            part = str(raw.get("part") or "")
            qty = int(raw.get("qty", 0) or 0)
            name = str(raw.get("name") or "")
            mat = _part_material(raw.get("attrs") or {})
            rho = _material_density(mat) if (use_material_density and mat) \
                else None
            if rho is not None:
                n_mapped += 1
                mapped_names.append("%s→%g" % (mat, rho))
            elif use_material_density and mat:
                n_mat_unmapped += 1
            body_raws = raw.get("bodies") or []
            if not body_raws:
                n_no_body += 1
                out_rows.append({
                    "part": part, "name": name, "qty": qty, "body_no": "",
                    "material": mat,
                    "spec": "", "stock_type": "", "axis": "",
                    "volume_mm3": 0.0, "part_volume_mm3": 0.0,
                    "utilization_pct": 0.0,
                    "mass_one_kg": 0.0, "mass_total_kg": 0.0,
                    "note": "未取到实体（未加载或无实体）",
                })
                continue
            # per-material density with explicit fallback; the applied
            # value always lands in 备注 so the mass figure is never opaque
            eff_density = rho if rho is not None else density
            if use_material_density and mat and rho is not None:
                density_note = ("材料 %s → 密度 %g g/cm³（手册近似值）"
                                % (mat, rho))
            elif use_material_density and mat:
                density_note = ("材料 %s 未映射 → 默认密度 %g g/cm³"
                                % (mat, density))
            else:
                density_note = ""
            for bi, b in enumerate(body_raws):
                spec = _stock_spec(
                    [float(v) for v in b.get("bbox_min") or (0, 0, 0)],
                    [float(v) for v in b.get("bbox_max") or (0, 0, 0)],
                    float(b.get("volume_mm3") or 0.0),
                    b.get("cylinders") or [],
                    stock_type, axis, allow, standard)
                part_vol = float(b.get("volume_mm3") or 0.0)
                stock_vol = float(spec["stock_volume_mm3"])
                util = (part_vol / stock_vol * 100.0 if stock_vol > 0 else 0.0)
                # 合计从圆整后的单件值算——打印列自洽（Excel 里 合计=单件×
                # 数量 逐位对得上），采购口径差在千分之一 kg 内可忽略
                mass_one = round(stock_vol * eff_density / 1e6, 3)
                note = spec["note"]
                if density_note:
                    note = "%s; %s" % (note, density_note)
                out_rows.append({
                    "part": part, "name": name, "qty": qty,
                    "body_no": bi,
                    "material": mat,
                    "spec": spec["spec"], "stock_type": spec["stock_type"],
                    "axis": spec["axis"],
                    "volume_mm3": round(stock_vol, 2),
                    "part_volume_mm3": round(part_vol, 2),
                    "utilization_pct": round(util, 1),
                    "mass_one_kg": mass_one,
                    "mass_total_kg": round(mass_one * qty, 3),
                    "note": note,
                })
        if n_no_body == len(proto_rows):
            err = NXToolError(
                "NX_NO_BODIES",
                "no prototype part carries a solid body (%d part(s) "
                "unloaded or featureless)" % n_no_body)
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False))
        resolved = resolve_path(path)
        if fmt == "xlsx":
            resolved = _normalize_xlsx_path(resolved)
        writer = (_export_asm_stock_xlsx if fmt == "xlsx"
                  else _export_asm_stock_csv)
        message = await asyncio.to_thread(writer, resolved, out_rows)
        message = "%s%s" % (
            message,
            "; %d part(s) had no solid body (未取到实体)" % n_no_body
            if n_no_body else "")
        if use_material_density:
            message = "%s; per-material density: %d/%d part(s) mapped%s" % (
                message, n_mapped, len(proto_rows),
                (" (%s)" % ", ".join(mapped_names) if mapped_names else ""))
            if n_mat_unmapped:
                message += "; %d material(s) unmapped → default %g g/cm³" % (
                    n_mat_unmapped, density)
        return ExportResult(status="success", path=resolved, message=message)

    @mcp.tool()
    async def nx_list_body_bboxes(body_id: str = "") -> BodyBoxListResult:
        """Per registered solid body: bounding box + solid volume + analytic
        cylinders (只读毛坯规划数据, shift 44).

        Read-only scan feeding nx_export_stock_list's blank-stock planning:
        bbox_min/bbox_max/dims come from UF_MODL.AskBoundingBox, volume_mm3
        from the solid evaluation, and cylinders lists every type-16
        ANALYTIC cylinder face as axis/point/radius (the parallel-cylinder
        set the planner derives the turning diameter 2×max(radius) from).
        Extruded side walls are type 20 and never appear here - a body with
        an empty cylinders list plans as a box blank. body_id restricts the
        scan to one registered body. Registered-ids-only discipline (same
        as nx_list_op_faces): unregistered solid bodies are counted into
        unregistered with a hint instead of being returned. Zero NX writes;
        pair with nx_create_stock (which mutates) for actually building the
        blank, or nx_export_stock_list for the whole quota table.
        """
        resp = await call("nx_list_body_bboxes",
                          {"body_id": str(body_id or "")})
        rows = []
        for raw in resp.get("rows") or []:
            lo = [float(v) for v in raw.get("bbox_min") or ()]
            hi = [float(v) for v in raw.get("bbox_max") or ()]
            rows.append(BodyBoxRow(
                body_id=str(raw.get("id") or ""),
                tag=int(raw.get("tag") or 0),
                bbox_min=lo, bbox_max=hi,
                dims=[round(h - v, 6) for v, h in zip(lo, hi)],
                volume_mm3=float(raw.get("volume_mm3") or 0.0),
                cylinders=[BodyCylinderInfo(
                    axis=[float(v) for v in cy.get("axis") or ()],
                    point=[float(v) for v in cy.get("point") or ()],
                    radius=float(cy.get("radius") or 0.0),
                ) for cy in raw.get("cylinders") or []],
            ))
        return BodyBoxListResult(
            count=int(resp.get("count") or 0),
            unregistered=int(resp.get("unregistered") or 0),
            rows=rows,
            message=str(resp.get("result") or ""),
        )

    @mcp.tool()
    async def nx_update_views() -> OperationResult:
        """Force every drafting view on the current sheet to a fresh update.

        Clears the out-of-date ("clock") flag shown in the Part Navigator after a
        drawing or projected view is created or modified.
        """
        return OperationResult(**await call("nx_update_views", {}))

    @mcp.tool()
    async def nx_create_dimension(
        view_id: str = "",
        body_id: str = "",
        first_edge_index: int = 0,
        second_edge_index: int = 0,
        pos_x: float = 0.0,
        pos_y: float = 0.0,
        measurement: Literal["horizontal", "vertical", "parallel"] = "horizontal",
        upper_tolerance: float = 0.1,
        lower_tolerance: float = -0.1,
        fit_code: str = "",
        fit_show: Literal["symbols", "symbols_tol", "symbols_limits", "tol_only"] = "symbols",
        dim_name: str = "MCP_DIMENSION",
    ) -> DimensionResult:
        """Create an associative linear dimension with a bilateral tolerance.

        Measures the distance between two model edges (selected by their 0-based
        index from nx_list_edges on the given body) inside the drafting view.
        Default tolerance is ±0.1 mm using the BilateralTwoLines style.

        fit_code swaps the bilateral tolerance for a GB/T 1800 limits-and-fits
        annotation (e.g. "50H7", "50g6", "50H7/g6"; uppercase deviation =
        hole-basis, lowercase = shaft-basis, "a/b" = fit pair). NX computes the
        numeric deviations from its ISO tables and echoes them in the response -
        verify against that. fit_show picks the display style (default
        "symbols" = "50H7" GB minimum; "symbols_tol" appends the deviations).
        When fit_code is set the bilateral upper/lower_tolerance parameters
        are ignored.
        """
        return DimensionResult(
            **await call(
                "nx_create_dimension",
                {
                    "view_id": view_id,
                    "body_id": body_id,
                    "first_edge_index": first_edge_index,
                    "second_edge_index": second_edge_index,
                    "pos_x": pos_x,
                    "pos_y": pos_y,
                    "measurement": measurement,
                    "upper_tolerance": upper_tolerance,
                    "lower_tolerance": lower_tolerance,
                    "fit_code": fit_code,
                    "fit_show": fit_show,
                    "dim_name": dim_name,
                },
            )
        )

    @mcp.tool()
    async def nx_create_wave_link(
        source_part: str,
        target_part: str,
        body_index: int = 1,
        associative: bool = False,
        position: Point3D | None = None,
    ) -> OperationResult:
        """Create a WAVE geometry link from a master part into a process part.

        The source part becomes the assembly root and the target part is added
        as its downstream component (NX WAVE requires this downstream
        structure), then the solid body is linked into the target part.

        Default link type is a fixed timestamp / extracted geometry snapshot:
        the process part does NOT update when the master changes - exactly
        what "freeze the master into each operation part" needs. Pass
        associative=true to keep the live link instead.

        body_index is 1-based (default 1 = first solid body). position is an
        optional {"x","y","z"} mm offset - RESERVED for now: the loader
        currently rejects it with a clear error while the transform path is
        being validated (see NX_MCP_Loader.cs CreateWaveLink).

        WARNING: the target part file is deleted and re-created if it exists.
        Paths must not contain spaces (tokenised pipe protocol, same as
        nx_open_part).
        """
        params: dict[str, Any] = {
            "source_part": source_part,
            "target_part": target_part,
            "body_index": body_index,
            "associative": associative,
        }
        if position is not None:
            params["position"] = {"x": position.x, "y": position.y, "z": position.z}
        return OperationResult(**await call("nx_create_wave_link", params))

    @mcp.tool()
    async def nx_read_sketch(sketch_name: str) -> OperationResult:
        """Dump a sketch's 2D geometry in sketch-local coordinates (u, w).

        Works on pre-existing / externally-authored sketches: returns the
        sketch plane (XY/XZ/YZ), origin and axes in part coordinates, plus
        every curve as line {a,b}, arc {c,r,a1,a2} or circle {c,d}. Use it to
        faithfully re-create a profile in another part, e.g. for WAVE-based
        process planning.
        """
        return OperationResult(
            **await call("nx_read_sketch", {"sketch_name": sketch_name})
        )

    @mcp.tool()
    async def nx_set_dimension_value(target_size: float, new_value: float) -> OperationResult:
        """Force an associative dimension's displayed nominal to a given value.

        Finds the dimension whose computed size is closest to target_size
        (e.g. a mid-tolerance nominal: computed 99.96, displayed 100) and pins
        its displayed value to new_value. NX 12 exposes no public value
        override on Dimension, so the loader probes the API surface at runtime;
        the reply text records which override path succeeded.
        """
        return OperationResult(
            **await call(
                "nx_set_dimension_value",
                {"target_size": target_size, "new_value": new_value},
            )
        )

    @mcp.tool()
    async def nx_set_dimension_fit(
        dimension_id: str,
        fit_code: str,
        fit_show: Literal["symbols", "symbols_tol", "symbols_limits", "tol_only"] = "symbols",
        upper_tol: float | None = None,
        lower_tol: float | None = None,
    ) -> DimensionResult:
        """Change an existing dimension's limits-and-fits (GB/T 1800) code,
        or CLEAR the fit back to a plain bilateral tolerance with
        fit_code="clear".

        The process-engineer "swap the fit on the drawing" edit - pairing
        with the create-side fit_code= options. Unlike nx_set_dimension_value
        this does NOT break associativity: the dimension stays tied to model
        geometry and only the tolerance presentation moves.

        dimension_id addresses the dimension (live probe 2026-11-14: NX 12
        dimension jids look like "ENTITY 26 1 1" - they contain spaces, so
        they cannot cross the pipe, AND they drift when more dimensions are
        created - the create-echo is informational only). Use:
        - "dim:<row>" - the 0-based nx_list_dimensions row; the read-back
          row you picked IS the address (same enumeration order);
        - the dimension name (dim_name= at create time);
        - a space-free jid.
        BATCH (2026-11-15 shift 30): dimension_id may be a comma-separated
        list of addresses - "dim:0,2,5" (rows), "dim:0-3" (inclusive range),
        or mixed with names ("dim:0,CHAMFER_10"). The batch is all-or-nothing:
        every address must resolve BEFORE anything is applied (a bad address
        rejects the whole call), the fit/clear applies to every resolved
        dimension under ONE undo mark (a mid-batch failure rolls everything
        back), and the response lists per-dimension results keyed by the
        address as typed. fit_show / upper_tol / lower_tol apply to every
        dimension in the batch; on the clear route the default deviations
        stay PER DIMENSION (each keeps what NX computed for its own fit).
        Dimension names containing ',' or shaped like "dim:a-b" are not
        batch-addressable. The response echoes the address back in
        "dimension" so it can be chained, with the live jid in the message
        for reference.

        fit_code: "H7" (uppercase = hole-basis; the response carries the
        deviations NX computed from its ISO tables, e.g. calc=+0.021/0),
        "g6" (lowercase = shaft-basis; NX 12 does not surface numeric
        deviations for shaft-basis / pair codes - the reply honestly says
        calc=none while the symbol renders; nx_list_dimensions still reads
        the true values back), "H7/g6" (pair display), or "clear"
        (2026-11-15 第二十九班: revert to a plain bilateral two-line
        tolerance - the undo path when a drawing review rejects the fit
        callout). clear keeps the deviations NX computed for the fit
        (H7 -> +0.021/0 renders as +0.021/0); pass upper_tol=/lower_tol= to
        pin other values. Tolerance decimals auto-size so +0.021 does not
        collapse to +0.0. fit_show is ignored on the clear route.

        fit_show picks the display style, default symbols (GB minimum). A
        rejected code leaves the existing dimension untouched.
        """
        params: dict[str, Any] = {
            "dimension_id": dimension_id,
            "fit_code": fit_code,
            "fit_show": fit_show,
        }
        is_clear = str(fit_code).strip().lower() == "clear"
        if not is_clear and (upper_tol is not None or lower_tol is not None):
            raise MCPToolError(
                json.dumps(
                    NXToolError(
                        "NX_FIT_TOL_WITHOUT_CLEAR",
                        "upper_tol/lower_tol are clear-route options: pass "
                        "fit_code='clear' to revert the dimension to a plain "
                        "bilateral tolerance.",
                    ).as_dict(),
                    ensure_ascii=False,
                )
            )
        if is_clear:
            if fit_show != "symbols":
                raise MCPToolError(
                    json.dumps(
                        NXToolError(
                            "NX_FIT_CLEAR_WITH_FITSHOW",
                            "fit_show is ignored on the clear route (the fit "
                            "display style leaves with the fit code); pass "
                            "fit_show='symbols' (default) or use a fit code "
                            "instead.",
                        ).as_dict(),
                        ensure_ascii=False,
                    )
                )
            if upper_tol is not None:
                params["upper_tol"] = float(upper_tol)
            if lower_tol is not None:
                params["lower_tol"] = float(lower_tol)
        return DimensionResult(**await call("nx_set_dimension_fit", params))

    @mcp.tool()
    async def nx_get_selection() -> SelectionResult:
        """Read the objects the user currently selected in the NX graphics area.

        Selection reflux: ask the user to click a face/edge/body in NX, then
        call this - each entry carries kind (face/edge/body or the raw NX type
        name), tag, body_id and the face/edge index in the SAME index space as
        nx_list_faces / nx_list_edges, so the picked entity can be fed straight
        into measure/provenance/edit tools. Faces additionally carry made_by
        ownership facts (owner_count + made_by feature name/type, the feature
        that produced the wall). An empty selection reads count=0 with an empty
        note - that is a fact, not an error; a missing selection-API route on
        the resident Loader names itself in note (run-time reflection, see
        nx_probe_uisel probes in the Loader source). Requires the resident
        Loader (NX 12) with an interactive session.
        """
        return SelectionResult(**await call("nx_get_selection", {}))

    @mcp.tool()
    async def nx_face_provenance(body_id: str, face_index: int) -> FaceProvenanceResult:
        """Who made this face: map a face back to its owning feature (made_by).

        face_index uses the body.GetFaces() order - the SAME indexing as
        nx_list_faces and nx_get_selection - so no second index space exists.
        Returns face_type, tag, owner_count and the made_by list (feature
        name via Name/JournalIdentifier + NXOpen FeatureType). Ownership
        follows NX feature entity-set semantics: the scan reports every
        feature whose entity set contains the face, oldest first - boolean
        results can therefore attribute modified faces to the body-level
        feature (e.g. a hole wall reporting EXTRUDE). owner_count=0 is a
        fact, not an error: post-unite bodies can lose face ownership
        (known NX unite limitation, see 受阻项调研档案); owner_err
        names any read failure. Pair with nx_list_faces for geometry facts
        (area/centroid) and nx_get_selection for user-picked faces.
        """
        return FaceProvenanceResult(
            **await call(
                "nx_face_provenance",
                {"body_id": body_id, "face_index": face_index},
            )
        )

    @mcp.tool()
    async def nx_set_color(
        color: str,
        body_id: str,
        face_index: int | None = None,
        faces: str | None = None,
        all_faces: bool = False,
        reset: bool = False,
    ) -> SetColorResult:
        """Recolor a body or faces (process visualization: mark machined faces).

        color is an NX color index (1..216) or a color NAME - names resolve
        against the NX color table and the response echoes the resolved index
        + name + RGB, so no hardcoded palette is trusted. Core colors accept
        both English and Chinese (red/红色, blue/蓝色, green/绿色, yellow/黄色,
        cyan/青色, white/白色, black/黑色, orange/橙色, brown/褐色, purple/紫色
        - zh NX builds localize only these ten; the rest keep English names,
        e.g. "Lime"). Targets: body_id only -> whole body; face_index (one)
        or faces ("0,2,5" CSV, same GetFaces() indexing as nx_list_faces) ->
        per-face color (Face is not a DisplayableObject, so this is the only
        face-level route); all_faces=True -> every face; reset=True -> faces
        painted back to the body's current color ("inherit"; UF has no color
        unset, reset without face targets covers all faces). Every target
        echoes before/after display color read back from NX - a recolor that
        did not take is an error, not a success. Typical process flow: color
        machined faces red, then nx_screenshot for the 工序卡. Pair with
        nx_face_provenance (color by owning feature) or nx_get_selection
        (color what the user picked).
        """
        params: dict[str, Any] = {"color": _color_spec(color), "body_id": body_id}
        if face_index is not None:
            params["face_index"] = face_index
        if faces:
            params["faces"] = faces
        if all_faces:
            params["all_faces"] = True
        if reset:
            params["reset"] = True
        return SetColorResult(**await call("nx_set_color", params))

    @mcp.tool()
    async def nx_set_layer(body_id: str, layer: int) -> SetLayerResult:
        """Move a solid body to a layer (1..256) - process layer management.

        body_id is a registered id (BODY_<n> from this session, e.g. from
        nx_extrude / nx_list_bodies) or the literal "all" to move every solid
        body in the work part (works on opened parts too). Read-back verified
        per target (before/after layer echo) - a move that did not take is an
        error, not a success. 毛坯/成品 分层流程: nx_create_stock -> move the
        stock body to its own layer (e.g. 101), finished part to 10, then
        toggle visibility per layer with nx_set_layer_status without touching
        the model. NX does NOT unblank on move: the response echoes the target
        layer's status and a hidden target layer adds a note (bodies moved but
        INVISIBLE - call nx_set_layer_status <layer> selectable to show them).
        Hidden/blanked bodies move fine (UF SetLayerAllowHidden route; plain
        UF_OBJ_set_layer refuses hidden objects).
        """
        return SetLayerResult(
            **await call("nx_set_layer", {"body_id": body_id, "layer": layer})
        )

    @mcp.tool()
    async def nx_list_layers() -> ListLayersResult:
        """Layer inventory: work layer + per-layer status and solid bodies.

        Status uses the UF_LAYER integers echoed with names: 1=work
        2=selectable 3=reference (visible-only) 4=hidden. Rows cover only
        layers that carry bodies or a non-default status (selectable+empty is
        skipped), so the payload stays compact. Bodies carry their registered
        body_id (empty for bodies of opened parts - feed "all" to nx_set_layer
        for those). Pair with nx_set_layer (move bodies) and nx_set_layer_status
        (show/hide a whole layer).
        """
        return ListLayersResult(**await call("nx_list_layers", {}))

    @mcp.tool()
    async def nx_set_layer_status(layer: int, status: str) -> SetLayerStatusResult:
        """Show/hide a whole layer (毛坯层/成品层 display switch primitive).

        status: work(工作) / selectable(可选) / reference(仅可见) /
        hidden(不可见) - or the raw integer 1..4. hidden blanks the layer
        (everything on it disappears from view, e.g. the 毛坯 once the 成品 is
        checked); selectable brings it back; work also makes the layer the
        work layer (the previous work layer drops to selectable - the .NET UF
        wrapper has no separate work-layer setter, UF_LAYER_set_status is the
        only route). The work layer cannot be blanked (NX rule, rejected with
        a hint). Read-back verified: echoes before/after status + the work
        layer after the change.
        """
        return SetLayerStatusResult(
            **await call(
                "nx_set_layer_status",
                {"layer": layer, "status": _layer_status_int(status)},
            )
        )

    @mcp.tool()
    async def nx_create_datum_plane(
        plane: str,
        offset: float = 0.0,
        flip: bool = False,
        origin: dict[str, float] | None = None,
        normal: dict[str, float] | None = None,
    ) -> DatumPlaneResult:
        """Create a fixed datum plane (基准面 - machining setup / datum primitive).

        plane is "XY" / "XZ" / "YZ" for an axis-parallel plane placed at
        offset along the base plane's global axis (XY -> z=offset, XZ ->
        y=offset, YZ -> x=offset) with flip=True reversing the plane normal;
        or "pn" with origin={x,y,z} + normal={x,y,z} for an arbitrary plane
        (normal auto-normalized, near-zero normal rejected). Route:
        Part.Datums.CreateFixedDatumPlane - the factory rejects non-orthonormal
        frames, so flip rotates 180 deg about local X and pn builds a
        Gram-Schmidt frame from a stable up vector. Read-back verified: the
        response echoes Origin/Normal read back from NX and a plane that did
        not land where asked is an error, not a success. Registered as
        PLANE_<n>. 装夹/对刀基准、划线基准，后续"在基准面上建草图"的前置。
        """
        params: dict[str, Any] = {"plane": plane}
        if plane.strip().lower() == "pn":
            if not origin or not normal:
                raise NXToolError(
                    "NX_BAD_DATUM_PLANE_PARAMS",
                    "plane='pn' needs origin={x,y,z} and normal={x,y,z}",
                )
            params["origin"] = origin
            params["normal"] = normal
        else:
            params["offset"] = offset
            if flip:
                params["flip"] = True
        return DatumPlaneResult(**await call("nx_create_datum_plane", params))

    @mcp.tool()
    async def nx_create_datum_axis(
        mode: Literal["p2", "od"],
        point1: dict[str, float] | None = None,
        point2: dict[str, float] | None = None,
        origin: dict[str, float] | None = None,
        direction: dict[str, float] | None = None,
    ) -> DatumAxisResult:
        """Create a fixed datum axis (基准轴 - alignment / setup datum).

        mode="p2" needs point1={x,y,z} + point2={x,y,z} (axis through two
        points, they must differ); mode="od" needs origin={x,y,z} +
        direction={x,y,z} (direction auto-normalized, near-zero rejected).
        Route: Part.Datums.CreateFixedDatumAxis. The response echoes the
        read-back direction (unit, either sign) and NX's own reference point
        on the line - an axis that did not land where asked is an error, not
        a success. Registered as AXIS_<n>. 找正/装夹基准：车削轴线、孔轴线。
        """
        params: dict[str, Any] = {"mode": mode}
        if mode == "p2":
            if not point1 or not point2:
                raise _bad_datum_axis("mode='p2' needs point1={x,y,z} and point2={x,y,z}")
            params["point1"] = point1
            params["point2"] = point2
        elif mode == "od":
            if not origin or not direction:
                raise _bad_datum_axis("mode='od' needs origin={x,y,z} and direction={x,y,z}")
            params["origin"] = origin
            params["direction"] = direction
        else:
            raise _bad_datum_axis("mode must be 'p2' (two points) or 'od' (origin + direction)")
        return DatumAxisResult(**await call("nx_create_datum_axis", params))

    @mcp.tool()
    async def nx_get_wcs() -> WcsFrameResult:
        """Read the work coordinate system (工作坐标系): origin and the three
        unit axis directions expressed in ABSOLUTE coordinates, plus visibility.
        z_axis is the machining orientation (对刀/工序 Z). Companion to
        nx_set_wcs / nx_map_point; also the read-back used to verify a set."""
        return WcsFrameResult(**await call("nx_get_wcs", {}))

    @mcp.tool()
    async def nx_set_wcs(
        mode: Literal["o", "om", "oz", "plane", "axis", "reset"],
        origin: dict[str, float] | None = None,
        matrix: dict[str, float] | None = None,
        zaxis: dict[str, float] | None = None,
        plane_id: str = "",
        axis_id: str = "",
    ) -> WcsFrameResult:
        """Set the work coordinate system (工序坐标系/对刀点设置, read-back
        verified).

        mode="o" needs origin={x,y,z} (translate, orientation kept);
        mode="om" needs origin + matrix={xx,xy,xz,yx,yy,yz,zx,zy,zz} (rows =
        local axes in absolute coords, right-handed orthonormal, rounded
        input tolerated to 1e-4); mode="oz" needs origin + zaxis={x,y,z}
        (machining Z direction, x/y derived via a stable up vector);
        mode="plane" needs plane_id="PLANE_<n>" (align onto a registered
        datum plane frame); mode="axis" needs axis_id="AXIS_<n>" + origin
        (Z along the datum axis - turning / 4-axis setups); mode="reset"
        restores the absolute coordinate system. The response echoes the
        frame NX read back AFTER the move - a WCS that did not land where
        asked is an error, not a success."""
        params: dict[str, Any] = {"mode": mode}
        if mode == "reset":
            pass
        elif mode == "plane":
            if not str(plane_id or "").strip():
                _bad_wcs("mode='plane' needs plane_id='PLANE_<n>'")
            params["plane_id"] = str(plane_id).strip()
        elif mode == "axis":
            if not str(axis_id or "").strip():
                _bad_wcs("mode='axis' needs axis_id='AXIS_<n>'")
            _check_xyz(origin, "origin")
            params["axis_id"] = str(axis_id).strip()
            params["origin"] = origin
        elif mode == "o":
            _check_xyz(origin, "origin")
            params["origin"] = origin
        elif mode == "om":
            _check_xyz(origin, "origin")
            for key in ("xx", "xy", "xz", "yx", "yy", "yz", "zx", "zy", "zz"):
                if not isinstance(matrix, dict) or key not in matrix:
                    _bad_wcs(f"mode='om' needs matrix={{xx,xy,xz,yx,yy,yz,zx,zy,zz}} (missing {key!r})")
            params["origin"] = origin
            params["matrix"] = matrix
        elif mode == "oz":
            _check_xyz(origin, "origin")
            _check_xyz(zaxis, "zaxis")
            params["origin"] = origin
            params["zaxis"] = zaxis
        else:
            _bad_wcs("mode must be one of o, om, oz, plane, axis, reset")
        return WcsFrameResult(**await call("nx_set_wcs", params))

    @mcp.tool()
    async def nx_map_point(
        mode: Literal["a2w", "w2a"],
        point: dict[str, float],
    ) -> MapPointResult:
        """Map a point between the absolute coordinate system and the work
        coordinate system (对刀点换算：模型绝对坐标 <-> 工序 WCS 坐标).

        mode="a2w" maps absolute -> WCS (the common direction: model point in,
        tool-setting coordinates out); mode="w2a" maps WCS -> absolute.
        point={x,y,z}. The response returns BOTH expressions (abs / wcs) of
        the same point, verified by mapping back (round trip within 1e-9).
        Coordinates are of the displayed part."""
        _check_xyz(point, "point")
        return MapPointResult(**await call("nx_map_point", {"mode": mode, "point": point}))

    @mcp.tool()
    async def nx_draw_line(x1: float, y1: float, x2: float, y2: float) -> CurveResult:
        """Draw a straight LINE on the active drawing sheet (图纸原生直线).

        Coordinates are sheet coordinates (same frame nx_read_view_borders /
        nx_read_annotations report). This is the foundation of 工艺简图:
        positioning/clamping symbol geometry, hatching patches, sketch
        outlines on process drawings. The curve is read back (endpoints must
        land where asked); the response tag feeds nx_delete_drawing_object.
        Visual acceptance: export the sheet with nx_export_pdf and inspect.
        """
        return CurveResult(**await call(
            "nx_draw_line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2}))

    @mcp.tool()
    async def nx_draw_arc(
        cx: float, cy: float, radius: float,
        start_deg: float = 0.0, end_deg: float = 360.0,
    ) -> CurveResult:
        """Draw a circular ARC on the active drawing sheet (图纸原生圆弧).

        Sheet coordinates; angles are degrees counter-clockwise from +X;
        start=0 end=360 draws a full circle. Read-back verified (centre +
        radius); response tag feeds nx_delete_drawing_object."""
        return CurveResult(**await call(
            "nx_draw_arc",
            {"cx": cx, "cy": cy, "radius": radius,
             "start_deg": start_deg, "end_deg": end_deg}))

    @mcp.tool()
    async def nx_delete_drawing_object(tag: int) -> OperationResult:
        """Delete a curve previously drawn by nx_draw_line / nx_draw_arc.

        Type-guarded: only UF line/arc/conic objects (types 2/3/4) are
        accepted, so a wrong tag cannot delete a view or a model body."""
        return OperationResult(**await call(
            "nx_delete_drawing_object", {"tag": int(tag)}))

    @mcp.tool()
    async def nx_read_annotations() -> AnnotationListResult:
        """Read back EVERY drafting annotation and dimension in the part
        (标注质量闭环 - 数据面).

        Per annotation: NX object tag (feeds nx_move_annotation), type,
        subtype, text (dimension main text / note text; "" for symbols), the
        sheet-space origin, and the EXACT text bounding box from
        UF_DRF_ask_annotation_box (lower-left corner + width/height in sheet
        coordinates, 2026-11-11 live-proven) - the box that makes overlap
        detection precise instead of heuristic. Pair with
        nx_read_view_borders + nx_check_drawing_layout."""
        return AnnotationListResult(**await call("nx_read_annotations", {}))

    @mcp.tool()
    async def nx_read_view_borders() -> ViewBordersResult:
        """Read back the active sheet's dimensions and every drafting view's
        border rectangle (标注质量闭环 - 视图面).

        borders = [xmin, ymin, xmax, ymax] in sheet coordinates (2026-11-11
        live-proven: the base view's border centre lands exactly on its
        CreateBaseView point); sheet_length/sheet_height in mm are the
        frame the layout checker tests against."""
        return ViewBordersResult(**await call("nx_read_view_borders", {}))

    @mcp.tool()
    async def nx_move_annotation(tag: int, x: float, y: float) -> MoveAnnotationResult:
        """Move an annotation's origin to a new sheet position (标注质量
        闭环 - 修正面).

        Read-back verified. Works for notes AND dimension text (2026-11-11
        live-proven: a moved dimension keeps its dim line + arrows attached
        to the view and does NOT snap back - only the text relocates, with
        a leader back to the dim line). Only annotations whose
        HasAssociativeOrigin is genuinely true are refused (delete and
        re-create instead). Get the tag from nx_read_annotations; verify
        the fix with nx_check_drawing_layout."""
        return MoveAnnotationResult(**await call(
            "nx_move_annotation", {"tag": int(tag), "x": x, "y": y}))

    @mcp.tool()
    async def nx_move_view(view_id: str, x: float, y: float) -> MoveViewResult:
        """Move a drawing view so its border CENTRE lands at (x, y) in sheet
        coordinates (视图移动 - 布局修复闭环的视图侧执行器).

        Same placement convention as view creation: the border centre lands
        exactly on the requested point (2026-11-14 第二十五班 live-probed,
        read-back verified - the loader re-reads the border rectangle after
        the move and refuses off-target landings). Use nx_list_drafting_views
        ids (name / journal id / 0-based index). Get the current layout from
        nx_read_view_borders, detect overlaps with nx_check_drawing_layout,
        move views here / annotations with nx_move_annotation, re-check, then
        nx_export_pdf. moved=False means the view was already at the target.
        Note: sheet curves drawn by nx_draw_line/nx_draw_arc/thread reps do
        NOT follow the view (same limitation as those tools' documentation)."""
        return MoveViewResult(**await call(
            "nx_move_view", {"view_id": str(view_id), "x": float(x), "y": float(y)}))

    @mcp.tool()
    async def nx_check_drawing_layout(
        min_overlap_area: float = 4.0,
        min_view_overlap_area: float = 4.0,
        min_view_annot_area: float = 4.0,
    ) -> LayoutCheckResult:
        """Quality gate for a generated drawing: detect annotations that fall
        OUTSIDE the sheet, annotations whose exact text boxes OVERLAP, and
        VIEWS that leave the sheet or overlap each other (标注质量闭环 -
        检查面).

        Reads annotations (exact text bounding boxes) and view borders via
        the loader, then checks in Python:
        - kind=out_of_sheet: annotation box crosses the sheet frame;
        - kind=overlap: two annotation boxes intersect with area greater
          than min_overlap_area (mm², default 4 - boxes merely touching do
          not flag);
        - kind=view_out_of_sheet: a view's border rectangle crosses the
          sheet frame (2026-11-14 第二十六班);
        - kind=view_overlap: two view border rectangles intersect with area
          greater than min_view_overlap_area (mm², default 4 - pass 0 to
          disable the view-overlap check, e.g. when a detail/section
          boundary legitimately sits over the parent view);
        - kind=view_annotation_overlap: an annotation text box STRADDLES a
          view border - it intersects the border rectangle with area greater
          than min_view_annot_area (mm², default 4 - pass 0 to disable)
          WITHOUT being fully contained in it (2026-11-15 第二十九班).
          Boxes fully inside a view are whitelisted: hole table tags / ID
          symbol bubbles / notes anchored inside the view sit there by
          design; only the straddling kind presses on the view edge and
          reads broken.
        An empty violations list means the layout passed. Fix annotations with
        nx_move_annotation (or re-create) and views with nx_move_view (the
        violation entries carry the view name/journal_id and both border
        rectangles, ready to feed the mover), then re-check. Run BEFORE
        nx_export_pdf so a human never sees a broken layout first."""
        borders = ViewBordersResult(**await call("nx_read_view_borders", {}))
        annots = AnnotationListResult(**await call("nx_read_annotations", {}))
        violations: list[dict[str, Any]] = []
        sheet_l = borders.sheet_length
        sheet_h = borders.sheet_height

        boxed: list[dict[str, Any]] = []
        for a in annots.annotations:
            box = a.get("box")
            if not box:
                continue
            x, y = float(box["x"]), float(box["y"])
            w, h = float(box["w"]), float(box["h"])
            boxed.append({"a": a, "x": x, "y": y, "w": w, "h": h})
            if sheet_l > 0 and sheet_h > 0 and (
                x < 0 or y < 0 or x + w > sheet_l or y + h > sheet_h
            ):
                violations.append({
                    "kind": "out_of_sheet",
                    "tag": int(a.get("tag", 0)),
                    "text": str(a.get("text", "")),
                    "box": {"x": x, "y": y, "w": w, "h": h},
                    "sheet": {"length": sheet_l, "height": sheet_h},
                })

        for i in range(len(boxed)):
            for j in range(i + 1, len(boxed)):
                a1, a2 = boxed[i], boxed[j]
                ix = max(a1["x"], a2["x"])
                iy = max(a1["y"], a2["y"])
                ix2 = min(a1["x"] + a1["w"], a2["x"] + a2["w"])
                iy2 = min(a1["y"] + a1["h"], a2["y"] + a2["h"])
                if ix2 > ix and iy2 > iy:
                    area = (ix2 - ix) * (iy2 - iy)
                    if area > float(min_overlap_area):
                        violations.append({
                            "kind": "overlap",
                            "tags": [int(a1["a"].get("tag", 0)),
                                     int(a2["a"].get("tag", 0))],
                            "texts": [str(a1["a"].get("text", "")),
                                      str(a2["a"].get("text", ""))],
                            "area_mm2": round(area, 2),
                        })

        # view-side checks (2026-11-14 第二十六班): a view whose border
        # rectangle leaves the sheet, or two views whose borders overlap -
        # the fixer nx_move_view landed 2026-11-14 第二十五班, so the
        # layout-repair loop now covers views too.
        def _view_label(v: dict) -> str:
            nm = str(v.get("name", "") or "")
            ji = str(v.get("journal_id", "") or "")
            return "%s|%s" % (nm, ji) if nm and ji else (nm or ji)

        vboxed: list[dict[str, Any]] = []
        for v in borders.views:
            b = v.get("borders") or []
            if len(b) < 4:
                continue  # AskViewBorders failed on this view - nothing to test
            vx1, vy1 = float(b[0]), float(b[1])
            vx2, vy2 = float(b[2]), float(b[3])
            vboxed.append({"v": v, "b": [vx1, vy1, vx2, vy2]})
            if sheet_l > 0 and sheet_h > 0 and (
                vx1 < 0 or vy1 < 0 or vx2 > sheet_l or vy2 > sheet_h
            ):
                violations.append({
                    "kind": "view_out_of_sheet",
                    "view": _view_label(v),
                    "journal_id": str(v.get("journal_id", "") or ""),
                    "border": [vx1, vy1, vx2, vy2],
                    "sheet": {"length": sheet_l, "height": sheet_h},
                })

        if float(min_view_overlap_area) > 0:
            for i in range(len(vboxed)):
                for j in range(i + 1, len(vboxed)):
                    v1, v2 = vboxed[i], vboxed[j]
                    b1, b2 = v1["b"], v2["b"]
                    ix = max(b1[0], b2[0])
                    iy = max(b1[1], b2[1])
                    ix2 = min(b1[2], b2[2])
                    iy2 = min(b1[3], b2[3])
                    if ix2 > ix and iy2 > iy:
                        area = (ix2 - ix) * (iy2 - iy)
                        if area > float(min_view_overlap_area):
                            violations.append({
                                "kind": "view_overlap",
                                "views": [_view_label(v1["v"]),
                                          _view_label(v2["v"])],
                                "journal_ids": [str(v1["v"].get("journal_id", "") or ""),
                                                str(v2["v"].get("journal_id", "") or "")],
                                "borders": [b1, b2],
                                "area_mm2": round(area, 2),
                            })

        # annotation-vs-view check (2026-11-15 第二十九班): an annotation
        # whose text box STRADDLES a view border rectangle - it intersects
        # the border with area above the threshold without being fully
        # contained in it. Fully-inside boxes are whitelisted (hole table
        # tags / ID symbol bubbles / notes anchored inside the view are
        # normal); the straddling kind presses on the view edge.
        if float(min_view_annot_area) > 0:
            for a in boxed:
                for vb in vboxed:
                    b = vb["b"]
                    ix = max(a["x"], b[0])
                    iy = max(a["y"], b[1])
                    ix2 = min(a["x"] + a["w"], b[2])
                    iy2 = min(a["y"] + a["h"], b[3])
                    if ix2 <= ix or iy2 <= iy:
                        continue
                    area = (ix2 - ix) * (iy2 - iy)
                    if area <= float(min_view_annot_area):
                        continue
                    contained = (
                        a["x"] >= b[0] - 1e-6 and a["y"] >= b[1] - 1e-6
                        and a["x"] + a["w"] <= b[2] + 1e-6
                        and a["y"] + a["h"] <= b[3] + 1e-6
                    )
                    if contained:
                        continue
                    violations.append({
                        "kind": "view_annotation_overlap",
                        "tag": int(a["a"].get("tag", 0)),
                        "text": str(a["a"].get("text", "")),
                        "box": {"x": a["x"], "y": a["y"],
                                "w": a["w"], "h": a["h"]},
                        "view": _view_label(vb["v"]),
                        "journal_id": str(vb["v"].get("journal_id", "") or ""),
                        "view_border": b,
                        "area_mm2": round(area, 2),
                    })

        message = "layout check: %d annotation(s), %d view(s), %d violation(s)" % (
            annots.count, borders.count, len(violations))
        return LayoutCheckResult(
            status="success",
            sheet_length=sheet_l, sheet_height=sheet_h,
            annotations=annots.count, views=borders.count,
            violations=violations, message=message,
        )

    if enable_experimental:
        from nx_mcp.experimental import add_experimental_tools

        add_experimental_tools(
            mcp,
            call,
            CERTIFIED_TOOL_NAMES,
            workspace,
            enable_journal=enable_journal,
        )

    return mcp
