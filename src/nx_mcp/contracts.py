"""Typed public contracts shared by MCP tools and the NX bridge."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from nx_mcp.runtime import NXToolError, ObjectKind, ObjectRef

__all__ = [
    "AssemblyListResult",
    "BodyMassProperties",
    "BomRow",
    "ExportResult",
    "ExplosionInfo",
    "ExplosionListResult",
    "ExplosionResult",
    "ExtrudeResult",
    "FaceProvenanceResult",
    "FeatureOwner",
    "FeatureSuppressResult",
    "HoleInfo",
    "HoleListResult",
    "InterferenceResult",
    "MassPropertiesResult",
    "MarkHolesOpResult",
    "MeasureAngleResult",
    "NXToolError",
    "ObjectKind",
    "ObjectListResult",
    "ObjectRef",
    "ObjectResult",
    "OperationResult",
    "PartResult",
    "Point2D",
    "SaveAsResult",
    "SelectionResult",
    "SelectedEntity",
    "SetColorResult",
    "ColorTarget",
    "StockResult",
    "StatusResult",
    "TapHoleMapResult",
    "TapHoleRow",
    "TableResult",
    "ToolSuccess",
    "Vector3D",
    "WoodScrewCountersinkResult",
]


class Point2D(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)


class Vector3D(BaseModel):
    """A 3D vector/point in model space (mm)."""

    model_config = ConfigDict(extra="forbid")

    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)
    z: float = Field(allow_inf_nan=False)


class BodyMassProperties(BaseModel):
    """Per-body mass properties (nx_mass_properties with per_body=True)."""

    model_config = ConfigDict(extra="forbid")

    body_id: str = ""
    mass_kg: float = 0.0
    volume_mm3: float = 0.0
    surface_area_mm2: float = 0.0
    center_of_gravity: Vector3D = Field(default_factory=lambda: Vector3D(x=0.0, y=0.0, z=0.0))


class MassPropertiesResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    body_count: int
    mass_kg: float
    volume_mm3: float
    surface_area_mm2: float
    density_kg_m3: float
    center_of_gravity: Vector3D
    bodies: list[BodyMassProperties] = Field(default_factory=list)
    message: str = ""


class BomRow(BaseModel):
    """One flattened component instance of the assembly tree (BOM data)."""

    model_config = ConfigDict(extra="forbid")

    level: int = 1
    name: str = ""
    display_name: str = ""
    part_path: str = ""
    children: int = 0
    # total instances of the same prototype part across the whole assembly
    qty: int = 1
    # prototype part's string user attributes (MATERIAL/材料, DB_PART_NO/图号...)
    attributes: dict[str, str] = Field(default_factory=dict)


class AttributeListResult(BaseModel):
    """All string user attributes of the active part (structured)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    attributes: dict[str, str] = Field(default_factory=dict)
    message: str = ""


class AssemblyListResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    rows: list[BomRow] = Field(default_factory=list)
    message: str = ""


class MeasureAngleResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    angle_deg: float
    acute_deg: float
    message: str = ""


class HoleInfo(BaseModel):
    """One cylindrical wall found by nx_list_holes.

    kind=hole means the material is outside the cylinder (void on the axis);
    kind=boss means the material is inside (shaft/boss wall). x/y/z is the
    axis point at the bbox mid-height, so a blind hole reads z = start +
    depth/2. The row comes from a sampled cylinder fit, so both analytic
    walls (UF type 16) and parametric swept walls (type 20, e.g. holes made
    by nx_hole) are covered; uf_type records which one it was. full_wall
   =False marks partial walls (cross-drilled / milled): their geometry is
    still exact, but the hole position should be verified manually.
    """

    model_config = ConfigDict(extra="forbid")

    index: int
    face_index: int
    kind: Literal["hole", "boss", "unknown"]
    diameter: float
    radius: float = 0.0
    depth: float = 0.0
    # Operation tag stamped on the hole wall with
    # nx_set_attribute OP <n> face=BODY_n:f<i> (2026-11-17 shift 33);
    # nx_export_hole_table_csv group_by=op sorts the drill sheet by it.
    op: str = ""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    area: float = 0.0
    sweep_rad: float = 0.0
    full_wall: bool = False
    containment: int = 0
    uf_type: int = 0
    tag: int = 0
    axis_uf: list[float] = Field(default_factory=list)
    point_uf: list[float] = Field(default_factory=list)
    err: str = ""


class HoleListResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    # The body ACTUALLY scanned (shift 36): when nx_list_holes runs without
    # body_id the loader falls back to the first solid body with faces and
    # now echoes its registered BODY_n id back, so callers can build
    # BODY_n:f<i> addresses from the rows (nx_mark_holes_op). Empty means an
    # unregistered body was scanned (name fallback kept the echo truthful).
    body_id: str = ""
    count: int = 0
    cylinders: int = 0
    face_count: int = 0
    holes: list[HoleInfo] = Field(default_factory=list)
    message: str = ""


class MarkHolesOpResult(BaseModel):
    """Result of nx_mark_holes_op: the hole-wall OP batch stamp.

    marked counts the hole walls the OP tag landed on; outside_band counts
    scanned holes that the diameter band excluded (untouched); previously_
    tagged counts rows that already carried an OP value before the stamp
    (overwritten). dia_min_mm/dia_max_mm describe the marked rows only."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    op: str = ""
    body_id: str = ""
    face_id: str = ""
    marked: int = 0
    total_holes: int = 0
    outside_band: int = 0
    previously_tagged: int = 0
    dia_min_mm: float = 0.0
    dia_max_mm: float = 0.0
    message: str = ""


class FeatureOwner(BaseModel):
    """The feature that produced a face (made_by provenance).

    feature is the (possibly localized) NX feature name, e.g. HOLE_1(7);
    type is the NXOpen FeatureType string, e.g. HOLE / EXTRUDE. Post-unite
    bodies may legitimately report zero owners (known NX limitation, see
    受阻项调研档案) - owner_count=0 is a fact, not an error.
    """

    model_config = ConfigDict(extra="forbid")

    feature: str = ""
    type: str = ""


class SelectedEntity(BaseModel):
    """One object currently selected in the NX graphics area.

    kind is body/face/edge or the raw NX type name for anything else. Faces
    carry body_id + index (same indexing as nx_list_faces) and made_by
    ownership facts. err keeps per-entity read failures visible instead of
    dropping the row silently.
    """

    model_config = ConfigDict(extra="forbid")

    kind: str = ""
    tag: int = 0
    body_id: str = ""
    index: int = -1
    face_type: str = ""
    name: str = ""
    owner_count: int = 0
    made_by: list[FeatureOwner] = Field(default_factory=list)
    err: str = ""


class SelectionResult(BaseModel):
    """Current graphics-area selection (selection reflux for the agent).

    route names the NX API member the resident Loader used; note carries a
    named reason when nothing could be read (empty selection reads as
    count=0 with an empty note, not an error).
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    route: str = ""
    note: str = ""
    selection: list[SelectedEntity] = Field(default_factory=list)
    message: str = ""


class FaceProvenanceResult(BaseModel):
    """made_by facts for one face (pairs with nx_list_faces indexing).

    face_index uses the body.GetFaces() order, identical to nx_list_faces /
    nx_get_selection, so geometry facts and ownership facts share one index
    space.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    body_id: str = ""
    face_index: int = -1
    tag: int = 0
    face_type: str = ""
    owner_count: int = 0
    made_by: list[FeatureOwner] = Field(default_factory=list)
    owner_err: str = ""
    message: str = ""


class ColorTarget(BaseModel):
    """One recolored object with before/after read-back (change verified)."""

    model_config = ConfigDict(extra="forbid")

    kind: str = ""
    index: int = -1
    tag: int = 0
    before: int = -1
    after: int = -1
    changed: bool = False


class SetColorResult(BaseModel):
    """Result of nx_set_color (display-color control, read-back verified).

    color is the resolved NX color index; color_name/rgb are NX's own table
    read-back for that index (AskColor), so name mapping is evidence-based,
    not hardcoded. Every target echoes before/after display color; count
    counts targets whose after == color (0 would have been a loader error).
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    color: int = 0
    color_name: str = ""
    rgb: list[float] = Field(default_factory=list)
    body_id: str = ""
    mode: str = ""
    count: int = 0
    targets: list[ColorTarget] = Field(default_factory=list)
    message: str = ""


class LayerBodyRef(BaseModel):
    """One solid body on a layer (body_id as registered this session, if any;
    bodies of opened parts have no registry id and carry an empty body_id)."""

    model_config = ConfigDict(extra="forbid")

    body_id: str = ""
    name: str = ""
    tag: int = 0


class LayerTarget(BaseModel):
    """One moved body with before/after layer read-back (change verified)."""

    model_config = ConfigDict(extra="forbid")

    body_id: str = ""
    name: str = ""
    tag: int = 0
    before: int = -1
    after: int = -1
    changed: bool = False


class SetLayerResult(BaseModel):
    """Result of nx_set_layer (body -> layer move, read-back verified).

    layer is the target layer 1..256; mode is "body" or "all"; every target
    echoes before/after layer read back from NX (count counts targets whose
    after == layer; 0 would have been a loader error). target_layer_status
    echoes the target layer's UF status - when it is 4 (hidden) the bodies
    moved but stay INVISIBLE (NX does not unblank on move) and note says how
    to show them (nx_set_layer_status)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    layer: int = 0
    mode: str = ""
    count: int = 0
    target_layer_status: int = 0
    target_layer_status_name: str = ""
    note: str = ""
    targets: list[LayerTarget] = Field(default_factory=list)
    message: str = ""


class LayerRow(BaseModel):
    """One layer in the nx_list_layers inventory (non-default layers only).

    status is the UF_LAYER integer 1=work 2=selectable 3=reference 4=hidden
    with the English status_name echo; count/bodies bucket the solid bodies
    living on the layer."""

    model_config = ConfigDict(extra="forbid")

    layer: int = 0
    status: int = 0
    status_name: str = ""
    count: int = 0
    bodies: list[LayerBodyRef] = Field(default_factory=list)


class ListLayersResult(BaseModel):
    """Result of nx_list_layers (work layer + per-layer status/bodies)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    work_layer: int = 0
    row_count: int = 0
    rows: list[LayerRow] = Field(default_factory=list)
    message: str = ""


class SetLayerStatusResult(BaseModel):
    """Result of nx_set_layer_status (whole-layer display state change).

    layer_status is the UF_LAYER integer after the change (1=work
    2=selectable 3=reference 4=hidden); before echoes the prior state and
    work_layer the work layer AFTER the change (a work change moves it)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    layer: int = 0
    layer_status: int = 0
    layer_status_name: str = ""
    before: int = -1
    work_layer: int = 0
    message: str = ""


class DatumPlaneResult(BaseModel):
    """Result of nx_create_datum_plane (fixed datum plane, read-back verified).

    plane_id is the session registration (PLANE_<n>); origin/normal echo the
    Plane read-back from NX (unit normal) - a plane that did not land where
    asked is a loader error, never a success."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    plane_id: str = ""
    name: str = ""
    tag: int = 0
    mode: str = ""
    origin: list[float] = Field(default_factory=list)
    normal: list[float] = Field(default_factory=list)
    message: str = ""


class DatumAxisResult(BaseModel):
    """Result of nx_create_datum_axis (fixed datum axis, read-back verified).

    axis_id is the session registration (AXIS_<n>); direction is the unit
    read-back from NX (parallel either sign) and origin is NX's own reference
    point ON the asked line, not necessarily the asked endpoint - a line that
    did not land where asked is a loader error, never a success."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    axis_id: str = ""
    name: str = ""
    tag: int = 0
    mode: str = ""
    origin: list[float] = Field(default_factory=list)
    direction: list[float] = Field(default_factory=list)
    message: str = ""


class WcsFrameResult(BaseModel):
    """Result of nx_get_wcs / nx_set_wcs (work coordinate system, read-back
    verified).

    origin + x_axis/y_axis/z_axis are the WCS frame in ABSOLUTE coordinates
    (axes unit, right-handed, z = cross(x,y)); z is the machining orientation
    (对刀/工序 Z). For nx_set_wcs the frame is what NX read back AFTER the
    move - a WCS that did not land where asked is a loader error, never a
    success. mode echoes the set form (""/"get" for nx_get_wcs)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    mode: str = ""
    origin: list[float] = Field(default_factory=list)
    x_axis: list[float] = Field(default_factory=list)
    y_axis: list[float] = Field(default_factory=list)
    z_axis: list[float] = Field(default_factory=list)
    visible: bool = True
    message: str = ""


class MapPointResult(BaseModel):
    """Result of nx_map_point (UF_CSYS_map_point, round-trip verified).

    abs and wcs are the SAME point expressed in the displayed part's absolute
    coordinate system and in its work coordinate system (对刀点换算). mode is
    the asked direction (a2w = absolute->WCS, w2a = WCS->absolute); the result
    contains both expressions regardless of direction."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    mode: str = ""
    abs: list[float] = Field(default_factory=list)
    wcs: list[float] = Field(default_factory=list)
    message: str = ""


class ToolSuccess(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class ComponentAttrResult(BaseModel):
    """Result of nx_set_component_attribute (child-part attribute write,
    read-back verified).

    The attribute lands on the child PART (component prototype) - what
    nx_list_assembly / nx_export_bom_csv read - not on the occurrence
    instance. saved=True means the child .prt was written to disk (session
    edits do not persist otherwise)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    component: str = ""
    part: str = ""
    name: str = ""
    value: str = ""
    saved: bool = False
    message: str = ""


class ImportAttrsResult(BaseModel):
    """Result of nx_import_attributes_csv (CSV -> child-part attributes).

    rows carry one entry per CSV line (component + attrs written, or the
    error of a skipped row); unknown components are warnings, not failures -
    the import continues with the rest. imported/failed count the outcomes."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    imported: int = 0
    failed: int = 0
    rows: list[dict[str, Any]] = Field(default_factory=list)
    message: str = ""


class ComponentMoveResult(BaseModel):
    """Result of nx_move_component (component repositioning, read-back
    verified).

    translation echoes the applied displacement; origin/orientation are what
    NX read back AFTER the move (orientation is the row-major local-axis
    matrix in the parent's coordinates). An origin that did not move by the
    asked delta is a loader error, never a success."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    component: str = ""
    translation: list[float] = Field(default_factory=list)
    rotated: bool = False
    origin: list[float] = Field(default_factory=list)
    orientation: list[float] = Field(default_factory=list)
    saved: bool = False
    message: str = ""


class ComponentEdgeListResult(BaseModel):
    """Result of nx_list_component_edges (component prototype edge listing).

    edges are indexed e0..eN flat over the prototype's solid bodies - the
    SAME index space nx_create_constraint's ``<component>:e<i>`` references
    use (the GUI-equivalent concentric route between circular edges). Per
    edge: solid edge type (Linear/Circle/...), both vertices, length; closed
    circular edges additionally report arc center + radius when NX's
    UF_CURVE.AskArcData accepts them (null otherwise)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    component: str = ""
    part: str = ""
    edge_count: int = 0
    address_syntax: str = ""
    edges: list[dict[str, Any]] = Field(default_factory=list)
    message: str = ""


class ComponentFaceListResult(BaseModel):
    """Result of nx_list_component_faces (component prototype face listing).

    faces are indexed f0..fN flat over the prototype's solid bodies - the
    SAME index space nx_create_constraint's ``<component>:f<i>`` references
    use. Per face: index, NX tag, solid face type, UF type, param-span-center
    point + normal (model space mm), adjacent edge count. point/dir are null
    when the UF sampling could not evaluate that face."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    component: str = ""
    part: str = ""
    face_count: int = 0
    address_syntax: str = ""
    faces: list[dict[str, Any]] = Field(default_factory=list)
    message: str = ""


class ConstraintResult(BaseModel):
    """Result of nx_create_constraint (one solved positioning constraint).

    constraint is the NX JournalIdentifier - the address nx_delete_constraint
    consumes (nx_list_constraints c<i> indexes also work). solver_status is
    NX's solver verdict; the loader only returns success on Solved and deletes
    an unsolvable constraint again, so a success always means the assembly
    actually satisfies the constraint. origins_before/origins_after report
    every referenced component's placement origin around the solve - they
    differ when the solver pulled the movable component into place."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    constraint: str = ""
    type: str = ""
    solver_status: str = ""
    references: list[dict[str, Any]] = Field(default_factory=list)
    origins_before: list[dict[str, Any]] = Field(default_factory=list)
    origins_after: list[dict[str, Any]] = Field(default_factory=list)
    saved: bool = False
    message: str = ""


class ConstraintListResult(BaseModel):
    """Result of nx_list_constraints (all positioning constraints of the
    active assembly).

    index (c0, c1, ...) is this listing's order and feeds
    nx_delete_constraint; jid is the stable JournalIdentifier. references
    echo each constraint's movable object + geometry as read back from NX
    (face entries are face(type)@tag, datums report their name)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    constraints: list[dict[str, Any]] = Field(default_factory=list)
    message: str = ""


class CurveResult(BaseModel):
    """Result of nx_draw_line / nx_draw_arc (sheet-space curve, read-back
    verified).

    tag is the NX object tag of the new curve - the id that
    nx_delete_drawing_object consumes. Coordinates are SHEET coordinates of
    the active drawing sheet; a curve that did not land where asked is a
    loader error, never a success."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    tag: int = 0
    message: str = ""


class AnnotationListResult(BaseModel):
    """Result of nx_read_annotations (every drafting annotation + dimension
    with sheet origin and exact text bounding box).

    tag feeds nx_move_annotation / layout fixes; text is the dimension main
    text or note text ("" for symbol-type subtypes); box = lower-left corner
    + width/height in sheet coordinates (null when NX reported no box;
    2026-11-11 live: note box corner == note origin, dim box sits above the
    dim-line anchor - overlap math cross-checked against hand-computed
    54.95 mm2)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    count: int = 0
    message: str = ""


class ViewBordersResult(BaseModel):
    """Result of nx_read_view_borders (sheet size + per-view border
    rectangles in sheet coordinates).

    borders = [xmin, ymin, xmax, ymax] as UF_DRAW_ask_view_borders reports
    (2026-11-11 live: the base view's border centre lands exactly on its
    CreateBaseView point, so the four numbers are min/max corners, NOT
    centre+size); sheet_length/sheet_height are the sheet dimensions in mm -
    the frame nx_check_drawing_layout tests against."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    sheet_length: float = 0.0
    sheet_height: float = 0.0
    views: list[dict[str, Any]] = Field(default_factory=list)
    count: int = 0
    message: str = ""


class MoveAnnotationResult(BaseModel):
    """Result of nx_move_annotation (non-associative annotation moved,
    read-back verified)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    tag: int = 0
    before: list[float] = Field(default_factory=list)
    origin: list[float] = Field(default_factory=list)
    message: str = ""


class MoveViewResult(BaseModel):
    """Result of nx_move_view (2026-11-14 第二十五班): a drawing view moved
    so its border CENTRE lands on the requested sheet point - the same
    convention as view placement (border centre == placement point).
    before/after are the border centres around the call, border_after the
    full [xmin, ymin, xmax, ymax] rectangle after the move, and moved=False
    means the view was already at the target (no-op, not an error). The
    loader verifies the landing explicitly - an off-target move never
    reaches this model."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    moved: bool = False
    before: list[float] = Field(default_factory=list)
    after: list[float] = Field(default_factory=list)
    border_after: list[float] = Field(default_factory=list)
    message: str = ""


class LayoutCheckResult(BaseModel):
    """Result of nx_check_drawing_layout (annotation quality closed loop).

    violations carry one entry per finding (kind=out_of_sheet/overlap/
    view_out_of_sheet/view_overlap/view_annotation_overlap, tags or view
    ids involved, sheet rectangle details) - an empty list means the
    layout passed.
    overlap is a bbox-intersection test on NX's exact text boxes
    (AskAnnotationTextBox), not a heuristic; view_overlap/view_out_of_sheet
    test the per-view border rectangles the same way (2026-11-14 第二十六班,
    fixable with nx_move_view); view_annotation_overlap flags an annotation
    box STRADDLING a view border (intersects the border rectangle without
    being fully contained in it - fully-inside boxes like hole table tags /
    ID bubbles are whitelisted; 2026-11-15 第二十九班, fixable with
    nx_move_annotation)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    sheet_length: float = 0.0
    sheet_height: float = 0.0
    annotations: int = 0
    views: int = 0
    violations: list[dict[str, Any]] = Field(default_factory=list)
    message: str = ""


class OperationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    message: str


class DimensionResult(BaseModel):
    """Created-dimension echo (nx_create_dimension / nx_create_diameter_dimension / nx_create_cylindrical_dimension).

    The loader answers OkJson("dimension", jid, ...); the jid is the dimension's
    JournalIdentifier (session-scoped, same convention as other object ids) and
    lets the AI reference the annotation it just created without a read-back.
    2026-11-14 shift 27: fixes a pre-existing live bug - the adapt layer always
    injected this key but OperationResult(extra=forbid) rejected it, so every
    certified nx_create_dimension call died with extra_forbidden.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    dimension: str = ""
    message: str


class HoleTableHole(BaseModel):
    """One hole row of a created hole table (nx_create_hole_table)."""

    model_config = ConfigDict(extra="forbid")

    r: float
    cx: float
    cy: float


class HoleTableResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    hole_table_jid: str = ""
    hole_count: int = 0
    holes: list[HoleTableHole] = Field(default_factory=list)
    # the ordinate datum actually used, model coordinates (empty list =
    # legacy default: the first straight member curve's sample point)
    origin: list[float] = Field(default_factory=list)
    message: str = ""


class DrawThreadResult(BaseModel):
    """Result of nx_draw_thread (GB/T 4459.1 drawing-side thread
    representation). ``kind`` says which representation was drawn (the tool
    auto-detects from the view content); ``mapping`` echoes the verified
    model->sheet mapping convention; ``tags`` are the created sheet-curve
    tags (deletable via nx_delete_drawing_object). Geometry echo, sheet
    coordinates: side rep carries ``start``/``end`` (thread axis segment);
    end rep carries ``center``/``radius`` of the 3/4 arc.

    Blind-hole extras (2026-11-13 第二十二班): ``blind``/``drill`` echo the
    blind internal-thread drill representation (drill = total drill depth in
    model units, None when not blind). Label extras: ``note_tag``/
    ``note_jid``/``label``/``label_pos`` echo the thread designation note
    when ``label`` was requested (sheet coordinates).

    Taper extras (2026-11-13 第二十三班, tapered pipe threads R/Rc per
    GB/T 4459.1): ``taper`` echoes the diameter shrink per unit length
    (None for a parallel thread); side rep also echoes ``od_end``/``md_end``
    - the thin-line and crest diameters at the thread END station
    (= od - taper*len / md - taper*len; major/minor= are the diameters at
    the from= end, the large end for standard R/Rc).

    ``match_route`` (2026-11-13 第二十四班, side rep) names the cylinder/
    cone matching route that located the thread axis: ``cyl-pair`` (two
    end-circle edges, cylindrical blank), ``cyl-sil`` (one end circle +
    silhouette anchors at major/2, cylindrical blank) or ``cone-sil``
    (anchors on a TRUE conical blank R/Rc, station inverted from the
    radius via tS = (md - 2*perp)/taper and cross-checked against the
    axis projection). Empty for the end representation.

    ``leader_mid`` (2026-11-13 第二十四班): sheet point where the label
    note's leader arrow landed when ``llead`` was requested - the
    thread-end line midpoint (side rep) or the 3/4 arc mid-span point
    (end rep, 2026-11-14 第二十五班); None otherwise.

    Thread-table extras (2026-11-20 第四十九班, 牙型公称联动): when the
    thread was named via ``callout=`` the response echoes ``callout``
    (the designation), ``callout_family`` (the table family that matched)
    and ``callout_table_unit`` ("mm"/"in" - in-table entries were
    converted x25.4 to model mm); all empty when major=/minor= were
    passed explicitly. The message spells the resolved diameters."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    kind: Literal["side", "end"] = "side"
    internal: bool = False
    scale: float = 1.0
    mapping: str = ""
    match_dia: float = 0.0
    match_route: str = ""
    tags: list[int] = Field(default_factory=list)
    start: list[float] | None = None
    end: list[float] | None = None
    center: list[float] | None = None
    radius: float | None = None
    blind: bool = False
    drill: float | None = None
    taper: float | None = None
    od_end: float | None = None
    md_end: float | None = None
    note_tag: int | None = None
    note_jid: str = ""
    label: str = ""
    label_pos: list[float] = Field(default_factory=list)
    leader_mid: list[float] | None = None
    callout: str = ""
    callout_family: str = ""
    callout_table_unit: str = ""
    message: str = ""


class FeatureExpItem(BaseModel):
    """One expression of a UF form feature (nx_list_feature_exps).

    ``name`` is the p<n> token to pass to nx_set_feature_exp; ``desc``
    is NX's English parameter description ("Groove Diameter"/"Width"...);
    ``value`` is the numeric value when the expression evaluates to a
    number (None for non-numeric definitions)."""

    model_config = ConfigDict(extra="forbid")

    tag: int
    name: str
    rhs: str = ""
    value: float | None = None
    desc: str | None = None


class FeatureExpListResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    feature_tag: int
    count: int
    exps: list[FeatureExpItem] = Field(default_factory=list)
    message: str = ""


class FeatureExpSetResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    exp: str
    value_before: float | None = None
    value_after: float | None = None
    message: str


class DrawingViewResult(BaseModel):
    """Result of view-creating drafting commands (nx_create_revolved_section /
    nx_create_auxiliary_view). ``view`` is the new view's JournalIdentifier;
    ``sxline_type`` (revolved/half section only) echoes the NX section-line
    type readback - RevolvedSxline/HalfSxline is the acceptance fingerprint
    the UF route could never reach (受阻项 §7)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    view: str = ""
    sxline_type: str = ""
    message: str = ""


class ComponentAddResult(BaseModel):
    """Result of nx_add_component: the new component instance plus the
    assembly child count after the add (verification-by-counting)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    component_name: str = ""
    journal_id: str = ""
    part_path: str = ""
    children: int = 0
    message: str = ""


class StatusResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    connected: bool
    nx_version: str
    bridge_protocol: int
    active_part: ObjectRef | None = None


class PartResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    part: ObjectRef
    message: str = ""


class ObjectResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    object: ObjectRef
    message: str = ""


class ObjectListResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    objects: list[ObjectRef]
    message: str = ""


class ExtrudeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    feature: ObjectRef
    body: ObjectRef
    message: str = ""


class ExportResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    path: str
    message: str = ""


class SymbThreadResult(BaseModel):
    """Result of nx_create_symb_thread: one symbolic thread on an analytic
    (type-16) cylindrical face, with native ask read-back verification.

    length_flag echoes the UF semantics: 0 = FIXED_LENGTH (with length),
    1 = FULL_THREAD. The callout/form echo what was requested; the loader
    additionally round-trips UF_MODL_ask_symb_thread_parms and refuses to
    report success unless the faces read back identical."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    thread_tag: int = 0
    feature_name: str = ""
    cyl_face: int = 0
    start_face: int = 0
    callout: str = ""
    form: str = ""
    length_flag: int = 0
    axis: list[float] = Field(default_factory=list)
    message: str = ""


class ProcessSummaryRow(BaseModel):
    """One 汇总表 row of nx_export_process_summary.

    kind is 工时/刀具/设备; for 工时 the single row carries the parsed
    total in detail (分 + h), for 刀具/设备 each row is one grouped tool or
    machine with its op numbers in detail (e.g. "10,20,30")."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    name: str
    op_count: int = 0
    detail: str = ""


class ProcessSummaryResult(BaseModel):
    """Result of nx_export_process_summary: the aggregated 工序汇总表.

    Aggregations over the same OP<n>_<field> attributes the process card
    reads - 工时 total (only values parseable as 数字[单位]; unparseable
    ones are named warnings, never silently dropped), tools and machines
    grouped by exact string with their op numbers. ops_total counts every
    OP row found; time_parsed counts the rows that entered the total."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    ops_total: int = 0
    time_parsed: int = 0
    time_total_min: float = 0.0
    rows: list[ProcessSummaryRow] = Field(default_factory=list)
    path: str = ""
    message: str = ""


class ThreadCalloutRow(BaseModel):
    """One thread-table entry row of nx_list_thread_callouts.

    The values are the raw strings from the NX thd_*.dat table (major/minor/
    pitch/tap_drill/shaft/depth) in the family's unit (mm on thd_metric.dat,
    in on thd_english.dat). callout is the exact string nx_create_symb_thread
    must receive - thread-table matching is character-exact within the form."""
    model_config = ConfigDict(extra="forbid")

    callout: str
    major: str
    minor: str
    pitch: str
    tap_drill: str = ""
    shaft: str = ""
    depth: str = ""


class ThreadFormInfo(BaseModel):
    """One thread-table family (= form= value for nx_create_symb_thread).

    A family is one "Name,0|1" section of an NX thd_*.dat file; unit is mm
    for thd_metric.dat and in for thd_english.dat."""
    model_config = ConfigDict(extra="forbid")

    form: str
    unit: str
    file: str
    count: int = 0


class ThreadCalloutListResult(BaseModel):
    """Result of nx_list_thread_callouts: the NX thread-table callout
    inventory.

    forms always carries the whole family inventory (discover what form=
    values exist); entries are the filtered rows of the requested form in
    file order, total counts them. Zero NX traffic - the tables are read
    straight from %UGII_BASE_DIR%/ugii/thd_metric.dat and thd_english.dat."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    form: str = ""
    unit: str = ""
    forms: list[ThreadFormInfo] = Field(default_factory=list)
    entries: list[ThreadCalloutRow] = Field(default_factory=list)
    total: int = 0
    message: str = ""


class ThreadSpecQueryRow(BaseModel):
    """One reverse-lookup hit of nx_query_thread_callouts (规格反向查询).

    major/minor/pitch/tap_drill/shaft/depth are the RAW table strings in the
    family's own unit (mm on thd_metric.dat, in on thd_english.dat) - the
    exact values NX reads for that callout. major_mm/minor_mm/pitch_mm are
    the parsed floats in MODEL mm (inch-table entries converted x25.4,
    converted_in=True says so) - the numbers the match itself compared.
    taper carries the canonical 1:16 for tapered families (GB1415 ZM / NPT)
    and None for parallel ones, mirroring nx_draw_thread's callout=
    resolution. family is the form= value nx_create_symb_thread takes;
    callout is the character-exact spelling nx_draw_thread takes."""
    model_config = ConfigDict(extra="forbid")

    callout: str
    family: str
    unit: str
    major: str
    minor: str
    pitch: str
    tap_drill: str = ""
    shaft: str = ""
    depth: str = ""
    major_mm: float | None = None
    minor_mm: float | None = None
    pitch_mm: float | None = None
    taper: float | None = None
    converted_in: bool = False


class ThreadSpecQueryResult(BaseModel):
    """Result of nx_query_thread_callouts: all thread-table callouts whose
    parsed major diameter (and optionally pitch) matches the query, across
    EVERY family - the reverse of nx_list_thread_callouts' per-family
    enumeration (the 工艺工程师 thinks "M30×1.5", not "a Metric-family
    member"). forms always carries the whole family inventory; total/families
    _matched count the hits; zero hits is a legitimate answer (rows empty,
    message points at nx_list_thread_callouts for spelling discovery)."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    query_major: float = 0.0
    query_pitch: float = 0.0
    query_q: str = ""
    families_matched: int = 0
    total: int = 0
    forms: list[ThreadFormInfo] = Field(default_factory=list)
    rows: list[ThreadSpecQueryRow] = Field(default_factory=list)
    message: str = ""


class FitLimitRow(BaseModel):
    """One limit-deviation row of nx_query_fit_tolerance (GB/T 1800.1).

    Hole rows carry upper=ES / lower=EI; shaft rows carry upper=es /
    lower=ei (sign preserved, μm and mm side by side like the thread
    query's raw/parsed columns). max/min_limit_mm are the resulting
    limits of size; fundamental names where the base deviation came
    from (H/JS/h/js are derived, letters are table values)."""

    model_config = ConfigDict(extra="forbid")

    code: str = ""
    role: Literal["hole", "shaft"] = "hole"
    segment: str = ""
    it_um: float = 0.0
    upper_um: float = 0.0
    lower_um: float = 0.0
    upper_mm: float = 0.0
    lower_mm: float = 0.0
    max_limit_mm: float = 0.0
    min_limit_mm: float = 0.0
    fundamental: str = ""


class FitPairSummary(BaseModel):
    """Hole-basis pair verdict of nx_query_fit_tolerance.

    ymin/ymax are the signed extreme values (EI-es / ES-ei, positive =
    clearance): clearance fits quote them as min/max clearance,
    interference fits as max/min interference, transition fits as max
    clearance + max interference - note carries the labelled reading."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["clearance", "transition", "interference"] = "clearance"
    kind_cn: str = ""
    ymax_um: float = 0.0
    ymin_um: float = 0.0
    ymax_mm: float = 0.0
    ymin_mm: float = 0.0
    note: str = ""


class FitQueryResult(BaseModel):
    """Result of nx_query_fit_tolerance: GB/T 1800.1 limit deviations for
    one nominal size (配合公差查询, shift 52 task 2) - the pure-Python
    sibling of nx_query_thread_callouts (zero NX traffic, works without
    NX running).

    fit= takes H7 / g6 / JS9 (single letter+grade, case significant:
    uppercase = hole, lowercase = shaft), H7/g6 (hole-basis pair -> pair
    verdict) or IT7 (standard-tolerance-only query -> rows empty, it_um
    set). The embedded table is DELIBERATELY narrow - anything outside
    the envelope raises NX_FIT_NOT_IN_TABLE rather than guessing; the
    drawing itself is still annotated by NX (fit_code= /
    nx_set_dimension_fit), which remains the authority."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    query_nominal: float = 0.0
    query_fit: str = ""
    query_kind: Literal["limits", "it"] = "limits"
    it_um: float | None = None
    rows: list[FitLimitRow] = Field(default_factory=list)
    pair: FitPairSummary | None = None
    coverage: str = ""
    message: str = ""


class KeywayZone(BaseModel):
    """One keyway slot-width tolerance zone of nx_query_keyway.

    All five letters (H9/N9/JS9/P9/D10) are hole-side zones applied to
    the slot width b (ES/EI, sign preserved, μm and mm side by side like
    FitLimitRow). fundamental names the derivation (JS9=+-IT9/2, D10=D+
    IT10, P9=-ei(p), N9 ES=0 above IT9, <=3mm grade-independent) - the
    zones are DERIVED from GB/T 1800.1 at size b, not transcribed, so
    the textbook's JS9/P9 print errata (shift 54) cannot leak in."""

    model_config = ConfigDict(extra="forbid")

    code: str = ""
    part: Literal["shaft", "hub"] = "shaft"
    upper_um: float = 0.0
    lower_um: float = 0.0
    upper_mm: float = 0.0
    lower_mm: float = 0.0
    max_limit_mm: float = 0.0
    min_limit_mm: float = 0.0
    fundamental: str = ""


class KeywayQueryResult(BaseModel):
    """Result of nx_query_keyway: GB/T 1095-2003 keyway section for one
    shaft diameter (键槽查询, shift 54) - pure-Python sibling of
    nx_query_fit_tolerance (zero NX traffic, works without NX running).

    Rows carry the key cross-section (b*h), groove depths t1/t2 with
    their +tol bands, the d-t1 / d+t2 drawing-annotation values, root
    radius r, the connection's shaft/hub slot-width zones, the GB/T
    1096 key marking with h8/h11 key tolerances, the standard length
    series and the removal thread (附录A) for long keys. The embedded
    table is DELIBERATELY narrow (shaft d 6~230 -> b 2~50); anything
    outside raises NX_KEYWAY_NOT_IN_TABLE instead of guessing."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    query_d: float = 0.0
    query_conn: str = ""
    segment: str = ""
    key_b: float = 0.0
    key_h: float = 0.0
    t1_mm: float = 0.0
    t2_mm: float = 0.0
    t1_tol: str = ""
    t2_tol: str = ""
    dt1_mm: float = 0.0
    dt2_mm: float = 0.0
    r_min: float = 0.0
    r_max: float = 0.0
    conn_cn: str = ""
    shaft_zone: KeywayZone = Field(default_factory=KeywayZone)
    hub_zone: KeywayZone = Field(default_factory=KeywayZone)
    key_mark: str = ""
    key_b_tol: str = ""
    key_h_tol: str = ""
    length_series: list[float] = Field(default_factory=list)
    removal_thread: str = ""
    coverage: str = ""
    message: str = ""


class CenterHoleColumn(BaseModel):
    """One dimension column of a GB/T 145-2001 center hole row.

    Column names follow each type's own figure (shift 55, inkcad fig145
    archive): A: D/l2/t, B: D1/D2/l2/t, C: D1/D2/D3/l/l1, R:
    D/l_min/r_max/r_min - NOT flattened across types, because the same
    letter means different features per type (B D2 = 120 deg guard,
    C D2 = 60 deg cone)."""
    model_config = ConfigDict(extra="forbid")

    name: str = ""
    value_mm: float = 0.0
    note: str = ""


class CenterHoleQueryResult(BaseModel):
    """Result of nx_query_center_hole: one GB/T 145-2001 center hole row
    (中心孔查询, shift 55) - pure-Python sibling of nx_query_keyway /
    nx_query_fit_tolerance (zero NX traffic, works without NX running).

    kind= picks the type (A 不带护锥 / B 带护锥 / C 带螺纹 / R 弧形);
    d= is the exact nominal (bore d for A/B/R, thread nominal for C,
    8 -> M8). Columns carry the type's own dimensions; marking is the
    GB/T 4459.5-1999 annotation pair (d/large-end, verified for the A/B
    examples only - C/R stay empty rather than guessing). bracketed
    rows flag the standard's "bracketed sizes to be avoided" note; the
    kind's full nominal series rides along in d_list. Outside the
    embedded rows raises NX_CENTER_HOLE_NOT_IN_TABLE instead of
    guessing."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    query_kind: str = ""
    type_cn: str = ""
    query_d: float = 0.0
    d_nominal: float = 0.0
    thread: str = ""
    bracketed: bool = False
    columns: list[CenterHoleColumn] = Field(default_factory=list)
    marking: str = ""
    notes: list[str] = Field(default_factory=list)
    d_list: list[float] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class ReliefGrooveColumn(BaseModel):
    """One selectable column of a GB/T 6403.5-2008 relief-groove table.

    表1 (回转面及端面): the nine b1 columns are the selectable variants -
    each entry carries the column's own b1/b2/h/r; the d range it applies
    to rides in seg_text. 表2~表5: one entry per selected row, with b/h/r
    (b1/b2 stay 0 - those tables have no b1/b2 split)."""
    model_config = ConfigDict(extra="forbid")

    index: int = 0
    seg_text: str = ""
    b1_mm: float = 0.0
    b2_mm: float = 0.0
    h_mm: float = 0.0
    r_mm: float = 0.0
    b_mm: float = 0.0


class ReliefGrooveQueryResult(BaseModel):
    """Result of nx_query_relief_groove: one GB/T 6403.5-2008
    grinding-wheel relief groove selection (砂轮越程槽查询, shift 56) -
    pure-Python sibling of nx_query_center_hole (zero NX traffic, works
    without NX running).

    table= picks the standard's table (1 回转面及端面 default / 2 平面 /
    3 V形 / 4 燕尾导轨 / 5 矩形导轨). table=1 takes kind= A磨外圆 /
    B磨内圆 / C磨外端面 / D磨内端面 / E磨外圆及端面 / F磨内圆及端面
    (the 图1 a~f types) and d= the workpiece diameter - ANY positive d
    resolves (the four d ranges tile the axis), returning ALL columns of
    the segment (2.3 条: one groove spec may serve several diameters;
    2.4 条: large diameters may take a smaller spec - picking within the
    segment is the process engineer's call). 表2/表3 select by groove
    width b (exact nominal 2/3/4/5); 表4/表5 select by guide-rail height
    H (表4: ≤5 range + exact series 6~80; 表5: exact series 8~100) -
    non-nominals raise NX_RELIEF_GROOVE_NOT_IN_TABLE instead of
    guessing."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    table: int = 1
    table_cn: str = ""
    query_kind: str = ""
    kind_cn: str = ""
    query_d: float = 0.0
    d_segment: str = ""
    columns: list[ReliefGrooveColumn] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class WoodruffRow(BaseModel):
    """One GB/T 1098-2003 woodruff-keyway row (shift 56).

    spec_normal is the normal-type key GB/T 1099.1 b*h*d1, spec_flat the
    flat-type GB/T 1099.2 b*h*d1 (smaller h, occasionally a different
    d1 - e.g. 5x6.5x16 vs 5x5.2x19, both sources agree); both types
    share the keyway (t1/t2/r). The five slot-width zones are DERIVED
    from GB/T 1800.1 at size b via the shift-54 machinery (never
    transcribed); t1/t2 tolerance bands are pinned per the two sources'
    printed rowspan structure. Key tolerances come from the official
    GB/T 1099.1 scan (b width tolerance is one merged 0/-0.025 column -
    NOT banded h9; h/D h12 bands agree with the IT12 identity on all
    32 cells, column ownership pinned by the official cell borders)."""
    model_config = ConfigDict(extra="forbid")

    spec_normal: str = ""
    spec_flat: str = ""
    b_mm: float = 0.0
    h_mm: float = 0.0
    d1_mm: float = 0.0
    h_flat_mm: float = 0.0
    d1_flat_mm: float = 0.0
    t1_mm: float = 0.0
    t1_tol: str = ""
    t2_mm: float = 0.0
    t2_tol: str = ""
    r_min: float = 0.0
    r_max: float = 0.0
    zone_n9_shaft: KeywayZone = Field(default_factory=KeywayZone)
    zone_js9_hub: KeywayZone = Field(default_factory=KeywayZone)
    zone_p9_shaft: KeywayZone = Field(default_factory=KeywayZone)
    zone_p9_hub: KeywayZone = Field(default_factory=KeywayZone)
    zone_h9_shaft: KeywayZone = Field(default_factory=KeywayZone)
    zone_d10_hub: KeywayZone = Field(default_factory=KeywayZone)
    key_mark: str = ""
    key_b_tol: str = ""
    key_h_tol: str = ""
    key_d1_tol: str = ""
    chamfer_min: float = 0.0
    chamfer_max: float = 0.0


class WoodruffQueryResult(BaseModel):
    """Result of nx_query_woodruff: all GB/T 1098-2003 woodruff keyway
    rows for one exact-nominal key width b (半圆键查询, shift 56) - pure-
    Python sibling of nx_query_keyway (zero NX traffic, works without NX
    running).

    The 2003 revision dropped the shaft-diameter column (like GB/T
    1095), so the query face is the key width b (1~10 exact nominal,
    1e-6 window); same-width rows come back together (b=2/3/4/6 have
    two rows, b=5 three) and the row is picked by the drawing's key
    spec - no unsourced d->row guessing. Non-nominal b raises
    NX_WOODRUFF_NOT_IN_TABLE naming the series instead of guessing."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    query_b: float = 0.0
    b_list: list[float] = Field(default_factory=list)
    rows: list[WoodruffRow] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class ThreadRunoutRow(BaseModel):
    """One GB/T 3-1997 run-out/shoulder row (收尾 x / 肩距 a, shift 57).

    external 表1: x 一般/短的 + a 一般/长的/短的 (five values);
    internal 表3: X 一般/短的 + A 一般/长的 (a_short stays 0 - the
    internal table has no 短的 shoulder column)."""
    model_config = ConfigDict(extra="forbid")

    x_general_mm: float = 0.0
    x_short_mm: float = 0.0
    a_general_mm: float = 0.0
    a_long_mm: float = 0.0
    a_short_mm: float = 0.0


class ThreadUndercutRow(BaseModel):
    """One GB/T 3-1997 undercut row (退刀槽, shift 57).

    Column names follow each table's own figure (列名按各型自己的型式图
    回显不摊平, center_hole discipline): external 表2 fills g2_max (槽宽
    上限 ≈3P) / g1_min (槽宽下限) / dg_expr ("d-3" style tabulated
    expression) / dg_offset / r (槽底圆角); internal 表4 fills
    G1_general / G1_short (槽宽 =4P/=2P) / Dg_expr ("D+0.3"/"D+0.5")
    / R. The unused side's fields stay 0/""."""
    model_config = ConfigDict(extra="forbid")

    g2_max_mm: float = 0.0
    g1_min_mm: float = 0.0
    dg_expr: str = ""
    dg_offset_mm: float = 0.0
    r_mm: float = 0.0
    G1_general_mm: float = 0.0
    G1_short_mm: float = 0.0
    Dg_expr: str = ""
    Dg_offset_mm: float = 0.0
    R_mm: float = 0.0


class ThreadUndercutResolved(BaseModel):
    """The resolved undercut diameter with its tolerance band (shift 57).

    external: dg = nominal - dg_offset, band h13 (nominal > 3mm) / h12
    (nominal <= 3mm) - the code selection rides on the thread nominal
    per 表2 注2, the IT band width is DERIVED at the resolved diameter
    via fit_tables (GB/T 1800.1 single source, never transcribed).
    internal: Dg = nominal + Dg_offset, band H13."""
    model_config = ConfigDict(extra="forbid")

    diameter_mm: float = 0.0
    tol_code: str = ""
    es_um: float = 0.0
    ei_um: float = 0.0
    upper_mm: float = 0.0
    lower_mm: float = 0.0
    segment: str = ""
    source: str = ""


class SplineRow(BaseModel):
    """One GB/T 1144-2001 basic-size-series row (矩形花键尺寸, shift 57).

    spec is the N x d x D x B marking (键数×小径×大径×键宽); c/r are the
    chamfer/corner values (merged cells expanded per the two rowspan
    sources); d1_min/a_min are the reference values that apply to
    generating-method machining ONLY (table note) - None where the
    standard leaves them blank (light-series d below 23, medium d=11/
    13)."""
    model_config = ConfigDict(extra="forbid")

    spec: str = ""
    n_keys: int = 0
    d_mm: float = 0.0
    D_mm: float = 0.0
    B_mm: float = 0.0
    c_mm: float = 0.0
    r_mm: float = 0.0
    d1_min_mm: float | None = None
    a_min_mm: float | None = None


class SplineQueryResult(BaseModel):
    """Result of nx_query_spline: the GB/T 1144-2001 basic size series
    rows for one exact-nominal minor diameter (矩形花键尺寸系列查询,
    shift 57) - pure-Python sibling of the keyway query family (zero NX
    traffic, works without NX running).

    d= is the exact-nominal minor diameter in mm (11~112 series, 1e-6
    window). light= is None below d=23 (the light series starts there)
    with an explicit note - never a guessed row; medium= always
    resolves for nominal d. v1 deliberately embeds ONLY the size
    series: tolerance-zone selection and position/symmetry tables stay
    in the standard (single-source transcriptions disagree in the
    precision rows - guessing is worse than refusing)."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    query_d: float = 0.0
    light: SplineRow | None = None
    medium: SplineRow = Field(default_factory=SplineRow)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class GeneralToleranceResult(BaseModel):
    """Result of nx_query_general_tolerance: one GB/T 1804-2000
    general-tolerance cell for a size + tolerance class (一般公差/未注
    公差查询, shift 58) - the pure-Python query face for dimensions that
    carry no individual tolerance indication (zero NX traffic, works
    without NX running).

    table= picks the standard's table (1 linear dimensions, 2
    radius/chamfer, 3 angular); size= is the nominal size - for angles
    the SHORTER LEG length (cone angles: the cone generatrix length);
    tol_class= is f/m/c/v (default m, the common drawing policy, marked
    "GB/T 1804-m" near the title block). The standard prints symmetric
    deviations only: upper/lower carry +dev/-dev (mm for tables 1-2,
    decimal degrees for table 3), limits = size ± dev for tables 1-2.
    Cells the standard prints as "—" (表1 f >2000~4000, v 0.5~3) come
    back null with an explicit note - never a fabricated value; the
    whole segment row is echoed (row_mm / row_deg / row_display) so the
    caller sees which classes DO carry values there. 表2 f/m and c/v
    share merged cells (printed rowspan structure); 表2's >30 segment is
    GB's own extension beyond ISO 2768-1's three segments."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    table: int = 1
    table_cn: str = ""
    query_size: float = 0.0
    tol_class: str = ""
    class_cn: str = ""
    segment: str = ""
    deviation: str = ""
    upper_mm: float | None = None
    lower_mm: float | None = None
    tolerance_mm: float | None = None
    limit_upper_mm: float | None = None
    limit_lower_mm: float | None = None
    upper_deg: float | None = None
    lower_deg: float | None = None
    tolerance_deg: float | None = None
    dev_deg: int | None = None
    dev_min: int | None = None
    row_display: dict[str, str] = Field(default_factory=dict)
    row_mm: dict[str, float | None] | None = None
    row_deg: dict[str, float] | None = None
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class GeoToleranceResult(BaseModel):
    """Result of nx_query_geo_tolerance: one GB/T 1184-1996
    untoleranced-geometrical-tolerance cell for a basic length +
    tolerance class (未注形位公差查询, shift 59) - the pure-Python
    sibling of nx_query_general_tolerance (GB/T 1804 governs the
    untoleranced DIMENSIONS, GB/T 1184 the untoleranced GEOMETRY;
    the two markings "GB/T 1804-m" + "GB/T 1184-K" appear together
    on shop drawings). ZERO NX traffic: works without NX running.

    table= picks the standard's table (1 straightness+flatness with
    the 6-segment basic-length row, 2 perpendicularity by the SHORTER
    leg of the right angle, 3 symmetry by the measured (shorter)
    feature length, 4 circular runout - size-independent). size= is
    that basic length in mm; table=4 takes no size (explicitly
    rejected when given - the standard's runout row is a single
    value per class). tol_class= is H/K/L (default K - the class the
    common marking GB/T 1184-K states).

    ⚠ zone semantics, unlike GB/T 1804's symmetric deviations:
    value_mm is the tolerance-ZONE width (distance between the two
    planes of a flatness zone, diametral zone of a symmetry run,
    max indicator reading for runout) - upper/lower limit pairs are
    intentionally absent, never fabricated. The whole class row is
    echoed (row_mm / row_display) so the answer stays
    self-documenting; 表3's merged cells (H=0.5 across all four
    segments, K=0.6 across ≤100 and >100~300) are arbitrated by the
    official print's ruling lines (pixel-verified) and pinned in
    tests. GB/T 1184-1996 is a cell-exact eqv adoption of ISO
    2768-2:1989 - no modification points (pinned as a cross-family
    identity test, unlike GB/T 1804 表2). Sizes outside >0~3000 mm
    raise NX_GEO_TOL_NOT_IN_TABLE; bad table/class or size<=0 raise
    NX_BAD_TOOL_PARAMS. This tool informs the process/inspection
    sheet - the actual geometry is modeled/annotated by NX."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    table: int = 1
    table_cn: str = ""
    query_size: float | None = None
    tol_class: str = ""
    class_cn: str = ""
    segment: str | None = None
    value_mm: float = 0.0
    value_display: str = ""
    row_display: dict[str, str] = Field(default_factory=dict)
    row_mm: dict[str, float] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class CounterboreResult(BaseModel):
    """Result of nx_query_counterbore: one GB/T 152.3-1988
    cylindrical-head counterbore row for a thread nominal + screw-head
    family (圆柱头用沉孔查询, shift 59b) - the pure-Python query face
    for drilling/counterboring ops on plates and fixture bodies (zero
    NX traffic, works without NX running).

    nominal= is the thread M size in mm (exact-nominal, 1e-6 window,
    never fuzzy); head= picks the standard's table: socket (表1, GB 70
    内六角圆柱头螺钉, 16 sizes M1.6~M36 - the CNC/fixture workhorse;
    default) or cheese (表2, GB 65 开槽圆柱头螺钉 and GB/T 6190/6191
    内六角花形圆柱头螺钉, 9 sizes M4~M20). The row carries d2 (沉孔
    直径, counterbore diameter), t (沉孔深度, counterbore depth), d1
    (通孔直径, the through-hole drill size) and d3 - the diameter the
    standard's figure marks between the counterbore and the through
    hole with NO verbal definition; d3 is "—" for small sizes and
    comes back null with an explicit note - never a fabricated value.
    d1/d2/t carry tolerance band H13 per the table note (pinned).
    Non-nominal sizes raise NX_COUNTERBORE_NOT_IN_TABLE naming the
    series; bad head or nominal<=0 raise NX_BAD_TOOL_PARAMS. The
    GB/T 152.2 (90° countersink, 2014 current) and GB/T 152.4 (hex
    bolt) siblings are named in notes as out of v1 scope."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    head: str = ""
    head_cn: str = ""
    table: int = 1
    nominal: float = 0.0
    d2_mm: float = 0.0
    t_mm: float = 0.0
    d3_mm: float | None = None
    d1_mm: float = 0.0
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class CountersinkResult(BaseModel):
    """Result of nx_query_countersink: one GB/T 152.2-2014 countersink
    row for an exact-nominal size (沉头螺钉用沉孔查询, shift 60) - the
    pure-Python query face for 90° countersunk-screw holes (zero NX
    traffic, works without NX running).

    nominal= is the 公称规格 in mm (1.6~10, exact-nominal 1e-6 window,
    never fuzzy); one row covers BOTH the M countersunk/raised screw
    and the ST self-tapping thread sharing that size (thread_m /
    thread_st echo which, either may be null). The row carries
    dh_min/dh_max (通孔 min=nominal per GB/T 5277 medium assembly
    H13, max pinned derivable as min + IT13 band) and Dc_min/Dc_max
    (沉孔口径 - the 2014 edition gives a toleranced RANGE, unlike the
    1988 d2(H13) single value) plus t_approx (锪孔深度近似值).
    90°±1° countersink angle and the drawing's coaxiality frame
    (◎ φIT12|A - countersink coaxial with the through hole) ride in
    the notes; the marking is 沉孔 GB/T 152.2-<nominal>. The 2014
    edition CANCELLED M12/M14/M16/M20 (official foreword) - sizes
    outside 1.6~10 raise NX_COUNTERSINK_NOT_IN_TABLE naming the
    series; never a fabricated 1988 value. nominal<=0 raises
    NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    nominal: float = 0.0
    thread_m: str | None = None
    thread_st: str | None = None
    dh_min_mm: float = 0.0
    dh_max_mm: float = 0.0
    dc_min_mm: float = 0.0
    dc_max_mm: float = 0.0
    t_approx_mm: float = 0.0
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class WoodScrewCountersinkResult(BaseModel):
    """Result of nx_query_wood_screw_countersink: one GB/T 152.5-2014
    countersink row for a wood-screw nominal (沉头木螺钉用沉孔查询,
    shift 62) - the pure-Python query face for 90° wood-screw
    countersunk holes (zero NX traffic, works without NX running).

    nominal= is the 木螺钉公称规格 in mm (13 exact sizes 1.6~10, 1e-6
    window, never fuzzy). The row carries d1_min/d1_max (通孔 min=公称
    per GB/T 5277 medium assembly where the size overlaps, H13 band)
    and dc_min/dc_max (沉孔大端口径 - the 2014 edition gives a
    toleranced RANGE like GB/T 152.2-2014, unlike the 1988 d2(H13)
    single value) plus t_approx (锪孔深度近似值). The 90°±1° cone angle
    and the drawing's coaxiality frame (◎ φIT12|A) ride in notes; the
    marking is 沉孔 GB/T 152.5-<nominal>. GB/T 152.5-2014 partially
    replaces GB/T 152.2-1988 (wood-screw rows moved out of 152.2);
    sizes outside the 13-size series raise
    NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE naming the series and never
    borrowing a 1988 value or interpolating. nominal<=0 raises
    NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    nominal: float = 0.0
    d1_min_mm: float = 0.0
    d1_max_mm: float = 0.0
    dc_min_mm: float = 0.0
    dc_max_mm: float = 0.0
    t_approx_mm: float = 0.0
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class SpotfaceResult(BaseModel):
    """Result of nx_query_spotface: one GB/T 152.4-1988 hex-bolt/nut
    spot-face row for an exact-nominal thread size (六角头螺栓和六角
    螺母用沉孔查询, shift 60) - the pure-Python query face for
    spotting/through-hole drilling under hex bolts and nuts (zero NX
    traffic, works without NX running).

    nominal= is the thread M size in mm (1.6~64, exact-nominal 1e-6
    window, never fuzzy). The row carries d2 (锪平直径, spot-face
    diameter, band H15), d1 (通孔直径 - cell-exact GB/T 5277 medium
    assembly series, H13) and d3 - the diameter the standard's figure
    marks between the spot face and the through hole with NO verbal
    definition; d3 is "—" below M12 and comes back null with an
    explicit note - never a fabricated value. This standard has NO
    numeric t column (spot-face depth is a process guarantee - the
    transcribed table note says a flat annulus perpendicular to the
    through-hole axis is all that is required). Values are arbitrated
    from two independent handbook transcriptions (cell-for-cell) plus
    structural identities: d1 == GB/T 5277 medium (28/28),
    d3 == the shift-59b official-arbitrated 152.3 values at shared
    sizes, d2 >= hex across-flats everywhere. Non-nominal sizes raise
    NX_SPOTFACE_NOT_IN_TABLE naming the series; nominal<=0 raises
    NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    nominal: float = 0.0
    d2_mm: float = 0.0
    d3_mm: float | None = None
    d1_mm: float = 0.0
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class ClearanceHoleResult(BaseModel):
    """Result of nx_query_clearance_hole: one GB/T 5277-1985
    clearance-hole row for an exact-nominal thread size + assembly fit
    (螺栓和螺钉通孔查询, shift 60) - the pure-Python drill-selection
    face for plain through holes (zero NX traffic, works without NX
    running).

    nominal= is the thread M size in mm (M1~M150, exact-nominal 1e-6
    window, never fuzzy); fit= picks the assembly class - fine (精装配
    H12, precision locating / reamed), medium (中等装配 H13, the
    default and the shop standard - every counterbore/spotface
    standard's d1 column IS this series) or coarse (粗装配 H14, rough
    cast/forged holes). The row carries dh_mm (the drill size for the
    chosen fit) plus the whole three-fit row_mm for context.
    Non-nominal sizes raise NX_CLEARANCE_HOLE_NOT_IN_TABLE naming the
    series; bad fit or nominal<=0 raise NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    nominal: float = 0.0
    fit: str = ""
    fit_cn: str = ""
    dh_mm: float = 0.0
    row_mm: dict[str, float] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class RivetHoleResult(BaseModel):
    """Result of nx_query_rivet_hole: one GB/T 152.1-1988 rivet
    clearance-hole row for an exact-nominal rivet size + assembly
    column (铆钉用通孔查询, shift 63) - the pure-Python drill-selection
    face for rivet holes (zero NX traffic, works without NX running;
    the last piece of the GB/T 152 family).

    nominal= is the 铆钉公称直径 in mm (0.6~36, exact-nominal 1e-6
    window, never fuzzy); fit= picks the column - fine (精装配,
    default, covers d=0.6~16) or coarse (粗装配, covers d=10~36).
    ⚠ the standard carries exactly these TWO columns - there is NO
    medium column (unlike GB/T 5277's three-fit bolt-hole row) and
    fit='medium' raises NX_BAD_TOOL_PARAMS naming the two columns.
    The row carries d0_mm (钉孔直径, the drill size for the chosen
    column). The standard prints no tolerance band on d0 (unlike
    5277's H12/H13/H14) - none is fabricated. Series sizes outside
    the chosen column's coverage (fine at d>=18, coarse at d<10) and
    non-series nominals raise NX_RIVET_HOLE_NOT_IN_TABLE naming the
    coverage split - never an interpolation, never a borrowed 5277
    value. nominal<=0 raises NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    nominal: float = 0.0
    fit: str = ""
    fit_cn: str = ""
    d0_mm: float = 0.0
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class CenterDrillResult(BaseModel):
    """Result of nx_query_center_drill: one GB/T 6078 centre-drill row
    (A/B/R) for an exact-nominal center-hole diameter (中心钻查询,
    shift 64) - the pure-Python tool-selection face companion to
    nx_query_center_hole (GB/T 145 hole side). Zero NX traffic, works
    without NX running.

    d= is the 中心孔直径 the drawing marks before the slash (e.g. 2.5
    for A2.5/8.5; exact-nominal 1e-6 window, never fuzzy); kind= picks
    the drill form - A 不带护锥 (default, d=0.50~10.00 incl. bracketed
    0.50/0.63/0.80 rows), B 带护锥 (d=1.00~10.00) or R 弧形
    (d=1.00~10.00). GB/T 6078 has NO C-type centre drill (C 型带螺纹
    中心孔 is drilled+ tapped, see nx_query_center_hole C 型) - other
    kinds raise NX_BAD_TOOL_PARAMS. The row carries the columns as the
    standard prints them per form: shank d1 (h9) and overall length l
    (±2/±3 by row block) everywhere; d2 (k12, the 60° cone's large end
    = GB/T 145 A 型 D value) only for B; r max/min (arc radius range =
    GB/T 145 R 型 r columns) only for R. point_len_tol is None for R
    (the table prints no deviation column there). Cutting data rides
    the GB/T 6078.4-1998 表2 performance-test values (1998 edition,
    labelled as such): feed_mm_per_rev is null where the standard says
    手动 (d<=2.00 rows). Current edition is GB/T 6078-2016 (openstd);
    the 2016 full text is not publicly readable (adopted-standard
    copyright wall), so values are pinned to the three 1998 official
    originals with a cross-checked continuity chain (DIN 333-1986
    shared rows, HMCT current catalog, TITEX table - see module
    docstring). Non-series d raises NX_CENTER_DRILL_NOT_IN_TABLE -
    never an interpolation. d<=0 raises NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    kind: str = "A"
    kind_cn: str = ""
    d_mm: float = 0.0
    shank_dia_mm: float = 0.0
    d2_mm: float | None = None
    overall_len_mm: float = 0.0
    overall_len_tol: str = ""
    point_len_mm: float = 0.0
    point_len_tol: str | None = None
    r_max_mm: float | None = None
    r_min_mm: float | None = None
    bracketed: bool = False
    marking: str = ""
    feed_mm_per_rev: float | None = None
    feed_manual: bool = False
    test_drill_depth_mm: float | None = None
    cutting_note: str = ""
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class MaterialResult(BaseModel):
    """Result of nx_query_material: one GB/T 699-2015 grade row (表1
    化学成分 + 表2 力学性能) for an exact 牌号 (材料牌号查询, shift 65)
    - the first material-face query tool (previously the material side
    only had density mapping in the stock list). Zero NX traffic, works
    without NX running.

    grade= is the 牌号 (e.g. "45", "45Mn", "65Mn"; case-insensitive,
    whitespace-stripped). "08Al" is accepted as the Al-killed variant
    of grade 08 (表1 footnote b: C/Mn lower bounds become unbounded,
    Mn <=0.45, Si <=0.03, total Al 0.020~0.070 - al_variant=True with
    the nullable *_min_pct fields and al_min/al_max_pct riding the
    footnote); 表2 has no 08Al row so the mechanical block echoes the
    08 row and says so. The row carries composition ranges exactly as
    表1 prints them (P/S 0.035, Ni 0.30, Cu 0.25 uniform; Cr 0.10 for
    08 / 0.15 for 10 / 0.25 elsewhere) plus the 表2 block: 推荐热处理
    (正火/淬火/回火 temps, null where the standard prints "—";
    quench_medium follows footnote c - 油淬 for 75/80/85, 水淬 for the
    other quenched rows), 力学性能 minimums (Rm/R_eL/A/Z/KU2 - the 2015
    column renamed from 屈服点 σs to 下屈服强度 R_eL, R_p0.2 allowed
    when yielding is not pronounced) and the delivery hardness maximums
    (未热处理/退火 HBW, 退火 null for the low-carbon rows). Grade 75
    carries uni_code_note because the original prints U20702 (same as
    grade 70; the GB/T 17616 series value would be U20752) - recorded
    as printed, never "corrected". Current edition GB/T 699-2015
    (official-scan double-read + machine reconciliation against an
    independent 表1 transcription and the 1999 handbook/original;
    documented 1999->2015 diffs frozen: F 沸腾钢 grades and the A/E
    quality suffixes are gone, grade 55 lost its 淬火/回火 suggestion,
    the oil-quench footnote moved 70->75). Out-of-table grades raise
    NX_MATERIAL_NOT_IN_TABLE naming why (F suffix dropped, A/E
    suffixes dropped, alloy grades -> GB/T 3077 / spring -> GB/T 1222
    / tool -> GB/T 1298 / Q -> GB/T 700 / Y -> GB/T 8731); an empty
    grade raises NX_BAD_TOOL_PARAMS. Never an interpolation."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    standard: str = "GB/T 699-2015"
    standard_cn: str = "优质碳素结构钢"
    grade: str = ""
    uni_code: str = ""
    uni_code_note: str | None = None
    al_variant: bool = False
    al_min_pct: float | None = None
    al_max_pct: float | None = None
    c_min_pct: float | None = None
    c_max_pct: float = 0.0
    si_min_pct: float | None = None
    si_max_pct: float = 0.0
    mn_min_pct: float | None = None
    mn_max_pct: float = 0.0
    p_max_pct: float = 0.035
    s_max_pct: float = 0.035
    cr_max_pct: float = 0.25
    ni_max_pct: float = 0.30
    cu_max_pct: float = 0.25
    sample_blank: str = "25"
    normalize_temp_c: int | None = None
    quench_temp_c: int | None = None
    temper_temp_c: int | None = None
    quench_medium: str | None = None
    tensile_min_mpa: int = 0
    yield_min_mpa: int = 0
    elongation_min_pct: int = 0
    reduction_min_pct: int = 0
    impact_ku2_min_j: int | None = None
    hbw_untreated_max: int = 0
    hbw_annealed_max: int | None = None
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class AlloyHTVariant(BaseModel):
    """One 推荐的热处理制度 variant (表3 淬火/回火列). first/second quench
    temps as printed; 第二次淬火 may be a range (15Cr 770~820 渗碳
    第二次淬火) - second_quench_range rides the range, never an
    interpolation. 40CrNi2Mo rows carry normalize_temp_c=890 (第1次淬火
    列印「正火 890」) + quench 850; the 35CrMnSi first row is the
    isothermal route (加热到 880℃ 于 280℃~310℃ 等温淬火) in
    isothermal_note with no temp fields; 40CrNi2Mo row B carries
    temper_note=两次回火."""
    model_config = ConfigDict(extra="forbid")

    first_quench_c: int | None = None
    second_quench_c: int | None = None
    second_quench_range: str | None = None
    normalize_temp_c: int | None = None
    isothermal_note: str | None = None
    quench_medium: str | None = None
    temper_temp_c: int | None = None
    temper_temp_range: str | None = None
    temper_medium: str | None = None
    temper_note: str | None = None


class AlloyMechBlock(BaseModel):
    """One 表3 力学性能 row: 试样毛坯尺寸 (25 / 15 / "试样") + its 热处理
    variants + minimums Rm/R_eL/A/Z/KU2 (R_eL null where the original
    prints "—", e.g. 20SiMn2MoV) + delivery HBW max (退火或高温回火
    状态). 20Mn2 has one block with two quench variants; 35CrMnSi and
    40CrNi2Mo have two blocks as printed."""
    model_config = ConfigDict(extra="forbid")

    sample_blank: str = "25"
    heat_treatment: list[AlloyHTVariant] = Field(default_factory=list)
    tensile_min_mpa: int = 0
    yield_min_mpa: int | None = None
    elongation_min_pct: int = 0
    reduction_min_pct: int = 0
    impact_ku2_min_j: int | None = None
    hbw_annealed_max: int = 0


class AlloyMaterialResult(BaseModel):
    """Result of nx_query_alloy_material: one GB/T 3077-2015 牌号
    (表1 化学成分 + 表2 质量等级限值 + 表3 力学性能, shift 66) - the
    alloy-sister of nx_query_material (GB/T 699). Zero NX traffic.

    grade= is the 牌号 ("40Cr"/"42CrMo"/"20CrMnTi"; case-insensitive).
    "40CrA"/"42CrMoE" are accepted as the A (高级优质 P,S<=0.020) / E
    (特级优质 P<=0.020, S<=0.010) ordering variants - composition
    identical to the base grade, only the 表2 quality-class limits
    (p/s/residual cu/cr/ni/mo) differ; quality= selects the class for
    plain grades (default 优质). 38CrMoAl (ends in "Al") and 25MnTiBRE
    (ends in "RE") are exact grades, never parsed as variants. 表1
    prints 86 base grades (序号 1~86); grades 77/78 (30Cr2Ni2Mo and
    30Cr2Ni4Mo) both print 统一数字代号 A50300 in the original -
    recorded as printed in uni_code_note, never corrected. mech_blocks
    mirror the 表3 rows exactly (multi-row grades as printed). Current
    edition 2015: P/S tightened vs 1999 (0.035/0.025/0.015 ->
    0.030/0.020/0.010), residual Cr/Ni/Mo columns added, sigma names
    renamed to Rm/R_eL/A/Z/KU2, B range 0.0005~0.0035 -> 0.0008~0.0035,
    14 new grades (25MnB...40CrNi2Mo), 18CrNiMnMoA renamed
    18CrMnNiMo. Out-of-table grades raise NX_ALLOY_NOT_IN_TABLE naming
    why (carbon -> GB/T 699 nx_query_material / GB/T 700, spring ->
    GB/T 1222, tool -> GB/T 1298, free-cutting -> GB/T 8731; series
    gaps never interpolated); empty grade or a suffix/quality=
    conflict raises NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    standard: str = "GB/T 3077-2015"
    standard_cn: str = "合金结构钢"
    grade: str = ""
    base_grade: str = ""
    quality_suffix: str | None = None
    quality_class: Literal["quality", "a", "e"] = "quality"
    quality_class_cn: str = ""
    uni_code: str = ""
    uni_code_note: str | None = None
    group: str = ""
    seq: int = 0
    c_min_pct: float | None = None
    c_max_pct: float | None = None
    si_min_pct: float | None = None
    si_max_pct: float | None = None
    mn_min_pct: float | None = None
    mn_max_pct: float | None = None
    cr_min_pct: float | None = None
    cr_max_pct: float | None = None
    mo_min_pct: float | None = None
    mo_max_pct: float | None = None
    ni_min_pct: float | None = None
    ni_max_pct: float | None = None
    w_min_pct: float | None = None
    w_max_pct: float | None = None
    b_min_pct: float | None = None
    b_max_pct: float | None = None
    al_min_pct: float | None = None
    al_max_pct: float | None = None
    ti_min_pct: float | None = None
    ti_max_pct: float | None = None
    v_min_pct: float | None = None
    v_max_pct: float | None = None
    p_max_pct: float = 0.030
    s_max_pct: float = 0.030
    residual_cu_max_pct: float = 0.30
    residual_cr_max_pct: float = 0.30
    residual_ni_max_pct: float = 0.30
    residual_mo_max_pct: float = 0.10
    mech_blocks: list[AlloyMechBlock] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class TapDrillRow(BaseModel):
    """One GB/T 20330-2006 row: a (nominal, pitch) pair with the
    internal-thread minor-diameter limits (5H/6H/7H per GB/T 197 -
    cells the standard prints as "—" come back null) and the
    recommended tap drill."""
    model_config = ConfigDict(extra="forbid")

    pitch: float = 0.0
    minor_5h_max: float | None = None
    minor_6h_max: float | None = None
    minor_7h_max: float | None = None
    minor_min: float = 0.0
    drill_mm: float = 0.0
    table: int = 1
    series_cn: str = ""


class TapDrillResult(BaseModel):
    """Result of nx_query_tap_drill: GB/T 20330-2006 tap-drill row(s)
    for a thread nominal + optional pitch (攻丝前钻孔用麻花钻查询,
    shift 61) - the pure-Python query face for tapping prep (zero NX
    traffic, works without NX running; the national-recommendation
    cross-check face for nx_list_threads' NX-table tap_drill column).

    nominal= is the thread 公称直径 in mm (M1~M56); pitch= is the
    exact thread pitch in mm (optional - omit it, or pass 0, to list
    EVERY pitch row the standard carries for that nominal, coarse
    first). Each row carries the minor-diameter band per tolerance
    grade (minor_5h_max / minor_6h_max / minor_7h_max / minor_min -
    the drill must land the hole's minor diameter inside the grade
    the drawing specifies; grade deltas TD1 depend only on pitch,
    pinned as a structural identity test) and drill_mm (the
    recommended tap drill - nominally ≈ d - P per the scope clause).

    The standard covers 表1 粗牙 (37 rows, M1~M56) and 表2 细牙
    (91 rows, M2.5~M52); 表3~表6 (UNC/UNF inch and 55° pipe threads)
    are out of v1 scope and named in notes. Values are arbitrated:
    the official scan (bzxz preview, 5 pages) pins 表1 and 表2's
    first page cell-for-cell against the transcription; the 小径
    columns are additionally locked by two identities across all 128
    rows (D1 min == round(D - 1.0825317·P, 3); max - min == TD1 with
    per-pitch uniqueness - which caught and arbitrated two single-
    cell transcription typos, M38×1.5 5Hmax=36.612 and M48×3
    6Hmax=45.252); the drill column is cross-checked against two
    manufacturer quick-reference tables (plus JIS-lineage spot
    checks). Out-of-table pairs raise NX_TAP_DRILL_NOT_IN_TABLE
    naming the envelope; nominal<=0 or negative pitch raise
    NX_BAD_TOOL_PARAMS."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    nominal: float = 0.0
    query_pitch: float | None = None
    rows: list[TapDrillRow] = Field(default_factory=list)
    count: int = 0
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class ThreadUndercutQueryResult(BaseModel):
    """Result of nx_query_thread_undercut: one GB/T 3-1997 run-out +
    undercut row pair for an exact-nominal pitch (螺纹收尾/肩距/退刀槽
    查询, shift 57) - pure-Python sibling of nx_query_relief_groove
    (zero NX traffic, works without NX running).

    pitch= is the exact-nominal thread pitch P in mm (1e-6 window, no
    fuzzy); side= picks external (表1+表2, default) or internal (表3+
    表4). Pitches below the undercut tables' start (表2 self P=0.25,
    表4 self P=0.5) return the runout row with undercut=null plus an
    explicit note - never a fabricated groove. nominal= (thread
    nominal d/D, optional) resolves the actual undercut diameter with
    its derived tolerance band. Non-nominal pitch raises
    NX_THREAD_UNDERCUT_NOT_IN_TABLE naming the series instead of
    guessing."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    side: Literal["external", "internal"] = "external"
    side_cn: str = ""
    query_pitch: float = 0.0
    nominal: float = 0.0
    runout: ThreadRunoutRow = Field(default_factory=ThreadRunoutRow)
    undercut: ThreadUndercutRow | None = None
    resolved: ThreadUndercutResolved | None = None
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class StockListRow(BaseModel):
    """One body's blank-stock spec row of nx_export_stock_list (下料清单).

    spec is the human-readable sizing string ("Ø34×34 棒料 (轴 z)" or
    "94×74×54 方料"); dia_mm/len_mm or L/W/H carry the numbers behind it.
    stock_volume_mm3 is the ANALYTIC blank volume (no NX body is created);
    utilization_pct = part volume / stock volume, the nx_create_stock
    convention. note records where the sizing came from (coaxial cylinder
    cover, bbox diagonal cover, standard-series snap, ...) and - shift 48 -
    the applied density's provenance (材料 X → 密度 Y, the work part's
    材料 attribute). material echoes that attribute (the quota sheet stays
    self-documenting; part-level, so every row of one plan carries it)."""
    model_config = ConfigDict(extra="forbid")

    body_id: str
    material: str = ""
    stock_type: str
    spec: str
    axis: str = ""
    dia_mm: float = 0.0
    len_mm: float = 0.0
    box_L_mm: float = 0.0
    box_W_mm: float = 0.0
    box_H_mm: float = 0.0
    stock_volume_mm3: float = 0.0
    part_volume_mm3: float = 0.0
    utilization_pct: float = 0.0
    stock_mass_kg: float = 0.0
    note: str = ""


class StockListResult(BaseModel):
    """Result of nx_export_stock_list: the per-body blank-stock plan
    (下料规格/材料定额).

    Read-only planning - the model is NOT mutated (no stock bodies are
    created; that is nx_create_stock's job, whose sizing conventions this
    tool mirrors analytically). allowance adds 2×allowance to every
    non-explicit dimension exactly like create_stock's default allow=2.0."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    body_count: int = 0
    rows: list[StockListRow] = Field(default_factory=list)
    path: str = ""
    message: str = ""


class BodyCylinderInfo(BaseModel):
    """One type-16 analytic cylinder face of a body (nx_list_body_bboxes).

    axis is the UF face direction (the cylinder axis, normalized by UF);
    point is a representative point on the face; radius is the cylinder
    radius - together they feed the blank-stock OD derivation."""
    model_config = ConfigDict(extra="forbid")

    axis: list[float] = Field(default_factory=list)
    point: list[float] = Field(default_factory=list)
    radius: float = 0.0


class BodyBoxRow(BaseModel):
    """One registered solid body of nx_list_body_bboxes (read-only planning
    feed).

    bbox_min/bbox_max is the UF_MODL.AskBoundingBox box in model space,
    dims its extents (computed client-side), volume_mm3 the solid volume.
    cylinders lists the type-16 analytic cylinder faces (empty for
    extruded/prism bodies - that absence is what flips the stock planner
    to box blanks)."""
    model_config = ConfigDict(extra="forbid")

    body_id: str
    tag: int = 0
    bbox_min: list[float] = Field(default_factory=list)
    bbox_max: list[float] = Field(default_factory=list)
    dims: list[float] = Field(default_factory=list)
    volume_mm3: float = 0.0
    cylinders: list[BodyCylinderInfo] = Field(default_factory=list)


class BodyBoxListResult(BaseModel):
    """Result of nx_list_body_bboxes: per registered solid body bbox +
    volume + analytic cylinders.

    Read-only (zero NX writes) - the data source behind
    nx_export_stock_list's blank-stock planning. Registered-ids-only
    discipline: unregistered solid bodies are counted into unregistered
    with a hint, never silently returned."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    unregistered: int = 0
    rows: list[BodyBoxRow] = Field(default_factory=list)
    message: str = ""


class ProtoBodyStock(BaseModel):
    """One solid body of a prototype part (nx_list_assembly_stock), scanned
    in the prototype's own space - blank sizing is placement-independent,
    so the assembly's transforms never enter the numbers."""
    model_config = ConfigDict(extra="forbid")

    bbox_min: list[float] = Field(default_factory=list)
    bbox_max: list[float] = Field(default_factory=list)
    volume_mm3: float = 0.0
    cylinders: list[BodyCylinderInfo] = Field(default_factory=list)


class AssemblyStockRow(BaseModel):
    """One DISTINCT prototype part of the assembly (nx_list_assembly_stock,
    shift 46): qty comes from the full component walk (every instance of
    the same prototype part totals into it), bodies carries the per-solid-
    body stock-planning feed. body_count=0 marks an unloaded/featureless
    prototype - the row is KEPT so the sheet never silently drops a part.
    attrs echoes the prototype part's string user attributes (material /
    drawing number, the BOM columns)."""
    model_config = ConfigDict(extra="forbid")

    part: str
    name: str = ""
    qty: int = 0
    body_count: int = 0
    bodies: list[ProtoBodyStock] = Field(default_factory=list)
    attrs: dict[str, str] = Field(default_factory=dict)


class AssemblyStockListResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    rows: list[AssemblyStockRow] = Field(default_factory=list)
    message: str = ""


class ThreadRow(BaseModel):
    """One symbolic thread feature found by nx_list_threads (2026-11-19
    shift 45).

    The NX-stored raw strings (form/callout/major_dia/minor_dia/tapped_dia/
    pitch/angle/length/method) come straight from the
    UF_MODL_ask_symb_thread_parms ask-back (shift-42 probe route) - values
    keep the thread-table spelling (UF/GUI threads store sketch expressions
    like "p11=30 // Used By ..."), callout is character-exact within its
    form family. internal=True marks 内螺纹 (tap drill matters), False 外螺纹
    (blank shaft dia) - DERIVED from the tapped-vs-major/minor slots
    (shift-45 live matrix: NX12's ask-back internal flag at layout offset
    0x80 reads 1 for EVERY UF/GUI thread regardless of what create wrote,
    so the raw flag is kept in internal_uf for forensics only). rotation
    follows the UF constants 1=right / 2=left; length_flag 0=FIXED_LENGTH /
    1=FULL_THREAD (thread runs the whole cylinder). body_id/face_index
    locate the host cylinder face in the registered-body nx_list_faces
    space (BODY_n:f<i> addressing, hole-scan precedent); an empty body_id
    means the host body is not registered."""

    model_config = ConfigDict(extra="forbid")

    feature_name: str = ""
    feature_tag: int = 0
    body_id: str = ""
    face_index: int = -1
    cyl_face: int = 0
    start_face: int = 0
    axis: list[float] = Field(default_factory=list)
    internal: bool = False
    # raw ask-back flag (offset 0x80) - always 1 on NX12 UF/GUI threads,
    # kept for forensics; internal above is the derived truth
    internal_uf: bool = False
    length_flag: int = 0
    tapered: bool = False
    num_starts: int = 1
    include_instances: int = 0
    rotation: int = 0
    length: str = ""
    form: str = ""
    method: str = ""
    callout: str = ""
    major_dia: str = ""
    minor_dia: str = ""
    tapped_dia: str = ""
    pitch: str = ""
    angle: str = ""
    # thread-table join (Python side, shift 45): hand from rotation
    # (1=right/2=left), full_thread from length_flag==1, and the thd_*.dat
    # row keyed by the exact (form, callout) pair - tap_drill (攻丝底孔) is
    # the internal-thread column, shaft_dia (杆径) the external one; the
    # N/A column stays empty. matched=False marks a manual/custom thread
    # that missed every family (kept, never dropped).
    hand: Literal["right", "left", ""] = ""
    full_thread: bool = False
    tap_drill: str = ""
    shaft_dia: str = ""
    table_unit: str = ""
    matched: bool = False


class ThreadListResult(BaseModel):
    """Result of nx_list_threads: the model-side symbolic-thread scan joined
    with the NX thread table (tap drill / 杆径 columns of thd_*.dat).

    matched=False marks threads whose (form, callout) missed the parsed
    table families (manual/custom threads) - tap_drill/shaft_dia/table_unit
    stay empty and unmatched counts them in the message; rows are never
    silently dropped. When the table files themselves cannot be loaded the
    scan still succeeds with all rows unmatched and the message names the
    reason."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    features_scanned: int = 0
    count: int = 0
    unmatched: int = 0
    rows: list[ThreadRow] = Field(default_factory=list)
    message: str = ""


class TapHoleRow(BaseModel):
    """One internal (内螺纹) thread row joined with its host hole's position
    data - the nx_list_tap_holes row (2026-11-19 shift 46).

    The thread side mirrors ThreadRow's machining fields (callout/form/pitch/
    tap_drill/hand/length, matched = the (form, callout) pair hit the thread
    table); the hole side comes from the nx_list_holes wall scan keyed on the
    same (body_id, face_index) address - both scans index the registered
    body's GetFaces() in order, so a tapped hole's thread host and its wall
    are the same face and the join is exact. hole_matched=False means the
    host face did not appear in the wall scan (unregistered body, wall
    rejected by the cylinder fit, partial wall) - x/y/z/hole_dia/hole_depth
    stay None and the row is KEPT, never silently dropped; nx_export_tap_
    hole_map writes the empty cells. hole_dia is the MODELED wall diameter -
    alongside the table tap_drill it shows whether the modeled hole really
    is at the tap-drill size (a symbolic thread does not change geometry)."""

    model_config = ConfigDict(extra="forbid")

    feature_name: str = ""
    feature_tag: int = 0
    body_id: str = ""
    face_index: int = -1
    callout: str = ""
    form: str = ""
    pitch: str = ""
    tap_drill: str = ""
    table_unit: str = ""
    hand: str = ""
    length: str = ""
    full_thread: bool = False
    matched: bool = False
    # hole-join side (None = no wall row for this (body_id, face_index))
    hole_matched: bool = False
    x: float | None = None
    y: float | None = None
    z: float | None = None
    hole_dia: float | None = None
    hole_depth: float | None = None
    full_wall: bool = False
    op: str = ""


class TapHoleMapResult(BaseModel):
    """Result of nx_list_tap_holes: the internal-thread rows joined with
    their host holes' positions (攻丝孔位数据, shift 46).

    rows carry ONLY internal threads (the tap-drill sheet's domain);
    external threads stay in nx_list_threads / nx_export_thread_list and
    are counted in ``external`` so nothing disappears silently. unmatched_
    table counts rows whose (form, callout) missed the thread table (no
    tap drill to give), unmatched_hole counts rows whose host face did not
    appear in the wall scan (no position to give); both row groups are
    kept in ``rows``."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    features_scanned: int = 0
    count: int = 0
    internal: int = 0
    external: int = 0
    unmatched_table: int = 0
    unmatched_hole: int = 0
    bodies_scanned: int = 0
    rows: list[TapHoleRow] = Field(default_factory=list)
    message: str = ""


class ExplosionResult(BaseModel):
    """Result of nx_create_explosion / explode / unexplode operations.

    name is the explosion name (create) and component the instance name
    (explode/unexplode); both messages echo what NX stored so a transform
    convention mismatch surfaces immediately, not at PDF time."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    name: str = ""
    component: str = ""
    message: str = ""


class ExplosionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    tag: int = 0


class ExplosionListResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    explosions: list[ExplosionInfo] = Field(default_factory=list)
    message: str = ""


class StockResult(BaseModel):
    """Result of nx_create_stock: the machining blank around the resolved body.

    utilization_pct = part_volume / stock_volume * 100 - the everyday stock
    allowance check (NaN becomes null). The blank is a NEW solid registered as
    BODY_<n> (body_id), so it can be referenced by later tools; bbox echoes the
    source body's bounding box the blank was derived from."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    mode: str = "box"
    body_id: str = ""
    feature_tag: int = 0
    stock_volume_mm3: float = 0.0
    part_volume_mm3: float = 0.0
    utilization_pct: float | None = None
    bbox_min: Vector3D = Field(default_factory=lambda: Vector3D(x=0.0, y=0.0, z=0.0))
    bbox_max: Vector3D = Field(default_factory=lambda: Vector3D(x=0.0, y=0.0, z=0.0))
    message: str = ""


class TableResult(BaseModel):
    """Result of nx_create_table: a tabular note (表格注解) on the drawing sheet.

    cell_echo is the round-trip read-back of the first cell (AskCellText), so a
    text/encoding mismatch surfaces in the response instead of at PDF time.
    font reports what happened to the optional font= request (applied id,
    skipped reason, or none)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    rows: int = 0
    cols: int = 0
    note_tag: int = 0
    tables_after: int = 0
    cell_echo: str = ""
    font: str = ""
    message: str = ""


class InspectionTableResult(BaseModel):
    """Result of nx_create_inspection_table: a drawing-side 检验表 (shift 32).

    Wraps the TableResult fields (note_tag / tables_after / cell_echo from
    the underlying nx_create_table call) with the inspection-sheet counts:
    dims_total is the pre-filter dimension count, rows_exported the data
    rows placed (never truncated - the 50-row cap errors out instead),
    names_replaced / names_sanitized the transparent cell rewrites."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    dims_total: int = 0
    rows_exported: int = 0
    cols: int = 0
    op_groups: int = 0
    names_replaced: int = 0
    names_sanitized: int = 0
    note_tag: int = 0
    tables_after: int = 0
    cell_echo: str = ""
    message: str = ""


class FeatureSuppressResult(BaseModel):
    """Result of nx_set_feature_suppressed: read-back of one feature's state.

    suppressed_before/after are the Feature.Suppressed read-backs around the
    call and suppressed_count is the part-wide suppressed total (verification
    by counting). A state that did not change as requested never reaches this
    model - the loader turns it into an explicit error."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    feature_index: int = 0
    feature_name: str = ""
    suppressed_before: bool = False
    suppressed_after: bool = False
    suppressed_count: int = 0
    message: str = ""


class FeatureDeleteResult(BaseModel):
    """Result of nx_delete_feature: one feature removed from the work part.

    features_before/after verify the delete by counting - an update that
    did not take never reaches this model (the loader turns it into an
    explicit error). A feature that reports dependent children is REFUSED
    by default (live 2026-11-18: the headless NX delete cascades through
    children silently and can wipe the whole body) - the error names them;
    cascade=True opts in, and a multi-feature cascade echoes
    cascade=True with the real before/after counts. feature_jid lets the
    caller re-address sibling features after the list shifts."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    feature_index: int = 0
    feature_name: str = ""
    feature_jid: str = ""
    features_before: int = 0
    features_after: int = 0
    cascade: bool = False
    message: str = ""


class InterferenceResult(BaseModel):
    """Result of nx_check_interference: per-pair interference report.

    items lines look like "HARD BODY_1 BODY_2 depth=12.5" or
    "SOFT A B clearance<2" (zone check). nx_count echoes the loader's
    GetNumberOfInterferences so a pair read-back mismatch is visible; the
    analysis set is deleted after read-back unless keep_set was requested."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    mode: str = "bodies"
    objects_checked: int = 0
    pairs_checked: int = 0
    loaded_children: int = 0
    interference_count: int = 0
    nx_count: int | None = None
    items: list[str] = Field(default_factory=list)
    set_deleted: bool = False
    message: str = ""


class SaveAsResult(BaseModel):
    """Result of nx_save_part_as: the work part switched to the new file.

    saved_path is the loader's FullPath read-back (may differ in separators
    from the request); the loader's active-part tracking follows the new
    file, so subsequent tools operate on the copy."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    saved_path: str = ""
    message: str = ""


class OpFaceInfo(BaseModel):
    """One OP-tagged model face found by nx_list_op_faces.

    body_id + face_index feed the nx_set_color faces= route directly (same
    GetFaces() indexing as nx_list_faces); op is the canonical "OP" attribute
    value stamped with nx_set_attribute OP <n> face=BODY_n:f<i> (2026-11-17
    shift 33) - the same tag nx_export_hole_table_csv group_by=op sorts by."""

    model_config = ConfigDict(extra="forbid")

    body_id: str
    face_index: int
    tag: int = 0
    op: str = ""


class OpFaceListResult(BaseModel):
    """Result of nx_list_op_faces: the OP-tagged face inventory.

    unregistered counts solid bodies with faces that carry no registered
    BODY_n id - they cannot be painted by nx_set_color (registered-ids-only
    discipline); run nx_list_bodies first to include them."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    count: int = 0
    bodies_scanned: int = 0
    unregistered: int = 0
    op_values: list[str] = Field(default_factory=list)
    rows: list[OpFaceInfo] = Field(default_factory=list)
    message: str = ""


class ViewCurveRow(BaseModel):
    """One straight curve of a drafting view (nx_list_view_curves row).

    Sheet-space endpoints (x1,y1)->(x2,y2) in mm; index is the 0-based
    addressing space of nx_create_cylindrical_dimension lines=<i1>,<i2>.
    kind mirrors the NX DraftingCurve type (SilhouetteCurve / SectionCurve /
    CenterLine / ...), so silhouette pairs can be told from section edges."""

    model_config = ConfigDict(extra="forbid")

    index: int = 0
    x1: float = 0.0
    y1: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    length: float = 0.0
    kind: str = ""


class ViewCurveListResult(BaseModel):
    """Result of nx_list_view_curves: the straight curves visible in one
    drafting view (shift 52 companion of nx_create_cylindrical_dimension).

    Debugging surface for the cylindrical dimension's automatic silhouette
    matching: when the loader rejects the consensus it names this tool - feed
    two row indices back through lines=<i1>,<i2> (single-face mode)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    view_id: str = ""
    count: int = 0
    lines: list[ViewCurveRow] = Field(default_factory=list)
    view_origin: list[float] = Field(default_factory=list)
    message: str = ""


class OpBodyColorRow(BaseModel):
    """Per-body paint detail for one op image of nx_export_op_images.

    A multi-body op hands each body its own palette color so the single
    工序简图 tells the bodies apart (shift 37); single-body ops carry
    exactly one row that matches the parent color/color_name."""

    model_config = ConfigDict(extra="forbid")

    body_id: str
    color: int = 0
    color_name: str = ""
    face_count: int = 0


class OpImageRow(BaseModel):
    """One 工序简图 image exported by nx_export_op_images.

    color is the NX color index the op group was painted with (from the
    palette, cycled when there are more ops than palette entries); color_name
    is the NX color table read-back so the palette choice is auditable.
    body_colors carries the per-body detail: for a single-body op it is one
    row equal to color/color_name, for a multi-body op it is one row per
    body with that body's own palette color (color/color_name stay the
    first body's paint for backward compatibility)."""

    model_config = ConfigDict(extra="forbid")

    op: str
    color: int = 0
    color_name: str = ""
    face_count: int = 0
    bodies: list[str] = Field(default_factory=list)
    body_colors: list[OpBodyColorRow] = Field(default_factory=list)
    path: str = ""
    bytes: int = 0


class OpImagesResult(BaseModel):
    """Result of nx_export_op_images: per-OP highlighted screenshots.

    One image per op value found on the model faces: every face tagged
    nx_set_attribute OP <n> face=... is painted a palette color, the fitted
    graphics window is captured, and the faces are reset - the 工序卡 gets a
    per-operation 简图 without a single manual recolor. An op tagged on
    several bodies paints each body its own palette color (body_colors
    echo); restrict with body_id for the uniform one-op-one-color view."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    images: list[OpImageRow] = Field(default_factory=list)
    total: int = 0
    message: str = ""


class HardnessSigmaBlock(BaseModel):
    """One GB/T 1172-1999 表1 σb steel-family cell: the family key +
    中文名 + the 换算抗拉强度 (N/mm²) the standard prints at this row.
    Families whose column prints 「—」 at this hardness are omitted
    (never interpolated), so the block list is the row's exactly-printed
    strength face across 碳钢/铬钢/铬钒钢/铬镍钢/铬钼钢/铬镍钼钢/
    铬锰硅钢/超高强度钢/不锈钢."""
    model_config = ConfigDict(extra="forbid")

    family: str = ""
    family_cn: str = ""
    sigma_mpa: float | None = None


class HardnessConvertResult(BaseModel):
    """Result of nx_query_hardness_convert: one GB/T 1172-1999 row
    (黑色金属硬度及强度换算, shift 67) - the pure-Python query face for
    hardness-to-strength conversion at the heat-treatment / inspection
    process-card bench (zero NX traffic, works without NX running).

    table='carbon_alloy' returns the 表1 row (main scale HRC 20.0~68.0
    step 0.5, 97 rows x 8 hardness columns + σb split across 9 steel
    families as the standard prints them); table='low_carbon' returns
    the 表2 row (main scale HRB 60.0~100.0, 81 rows x HR15T/HR30T/
    HR45T/HV + the two 布氏 F/D² columns 10/30 handed over at 82.5/83.0
    + single σb). Cells the standard prints as 「—」 (column not
    covered there: HR15N/30N/45N end at HRC 65.0, HBS ends at 47.0,
    HBW starts at 40.0, family columns start/end unevenly) come back
    null - never interpolated.

    value= snaps to the nearest PRINTED value of the requested column
    (Rockwell-class tolerance 0.25, integer-column tolerance 5): an
    exact hit leaves snap_note empty, a snap echoes requested_value vs
    matched_value and states the never-interpolate policy in snap_note.
    Out-of-column readings raise NX_HARDNESS_NOT_IN_TABLE naming the
    printed range and the nearest endpoint; wrong-family scales raise
    NX_BAD_TOOL_PARAMS pointing at the right table=."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    standard: str = "GB/T 1172-1999"
    standard_cn: str = "黑色金属硬度及强度换算值"
    table: str = ""
    table_cn: str = ""
    main_scale: str = ""
    main_value: float = 0.0
    requested_scale: str = ""
    requested_value: float = 0.0
    matched_scale: str = ""
    matched_value: float = 0.0
    snap_note: str = ""
    hra: float | None = None
    hr15n: float | None = None
    hr30n: float | None = None
    hr45n: float | None = None
    hv: float | None = None
    hbs: float | None = None
    hbw: float | None = None
    sigma_blocks: list[HardnessSigmaBlock] = Field(default_factory=list)
    hrb: float | None = None
    hr15t: float | None = None
    hr30t: float | None = None
    hr45t: float | None = None
    hbs10: float | None = None
    hbs30: float | None = None
    sigma_mpa: float | None = None
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""


class RoughnessResult(BaseModel):
    """Result of nx_query_roughness: one GB/T 1031-2009 series row (表面
    粗糙度参数系列, shift 68) - the pure-Python query face for the
    process/inspection card's most-annotated parameter (zero NX traffic,
    works without NX running).

    param= Ra (表1 第一系列 14 值 + 表A.1 补充 28 值, μm) / Rz (表2 17 +
    表A.2 32, μm) / Rsm (表3 12 + 表A.3 26, mm, 附录A 孤印 0.023 照录) /
    rmr (表4 10%~90%) / lr (表5 0.08~25 mm) / c (4.8 条 Rz 百分数 5%~90%).
    mode='series' (value omitted) echoes the full preferred/supplementary
    listing; mode='lookup' hits exactly one printed value (printed_value
    keeps the original print string, series=preferred/supplementary) and
    carries lr_mm/ln_mm/band_label per 表6/表7 for Ra/Rz (ln=5×lr; beyond
    the printed bands - Ra>80, Rz>320 - they come back null with an
    explicit note, never extended). A non-series value raises
    NX_ROUGHNESS_NOT_IN_SERIES naming the nearest printed value per
    series (nearest_* fields) - the discrete series is never snapped,
    interpolated or fabricated. Old-drawing Rz (1995 十点高度 semantics)
    must not be read as the 2009 Rz (轮廓最大高度) - the semantic
    redefinition is pinned in notes."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["success"] = "success"
    standard: str = "GB/T 1031-2009"
    standard_cn: str = ""
    param: str = ""
    param_cn: str = ""
    unit: str = ""
    mode: Literal["lookup", "series"] = "series"
    requested_value: float | None = None
    value: float | None = None
    printed_value: str | None = None
    series: Literal["preferred", "supplementary", "single"] | None = None
    series_cn: str | None = None
    series_table: str | None = None
    lr_mm: float | None = None
    ln_mm: float | None = None
    band_label: str | None = None
    nearest_preferred: float | None = None
    nearest_preferred_printed: str | None = None
    nearest_supplementary: float | None = None
    nearest_supplementary_printed: str | None = None
    preferred_series: list[float] = Field(default_factory=list)
    preferred_printed: list[str] = Field(default_factory=list)
    supplementary_series: list[float] = Field(default_factory=list)
    supplementary_printed: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    coverage: str = ""
    message: str = ""
