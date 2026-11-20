"""Tests for the Loader command translation layer (nx_mcp.loader_bridge._command).

The C# Loader speaks a space-separated token protocol; `_command` maps MCP
tool calls onto it. These tests pin the wire format of the WAVE-link /
sketch-read / dimension-value commands added for the NX12 adaptation, plus a
few regressions for the existing grammar.
"""

from nx_mcp.loader_bridge import _command


def test_status_command_has_no_args():
    assert _command("nx_status", {}) == "nx_status"


def test_open_part_passes_path_verbatim():
    assert (
        _command("nx_open_part", {"path": "C:/dir/part.prt"})
        == "nx_open_part C:/dir/part.prt"
    )


def test_wave_link_minimal_form_uses_timestamp_snapshot():
    cmd = _command(
        "nx_create_wave_link",
        {"source_part": "C:/m/master.prt", "target_part": "C:/m/op10.prt"},
    )
    # body_index defaults to 1; no assoc flag -> fixed timestamp (extract)
    assert cmd == "nx_create_wave_link C:/m/master.prt C:/m/op10.prt 1"


def test_add_component_minimal_form():
    cmd = _command(
        "nx_add_component",
        {"child_part": "C:/m/bolt.prt"},
    )
    # no name -> Loader defaults to the file name without extension;
    # no refset token -> Loader defaults to MODEL (same as the MCP default)
    assert cmd == "nx_add_component C:/m/bolt.prt"


def test_add_component_full_form():
    cmd = _command(
        "nx_add_component",
        {
            "child_part": "C:/m/bolt.prt",
            "instance_name": "BOLT_1",
            "refset": "TRUE_SET",
            "position": {"x": 100.0, "y": 0.0, "z": -5.5},
            "layer": 15,
        },
    )
    assert cmd == (
        "nx_add_component C:/m/bolt.prt name=BOLT_1 refset=TRUE_SET"
        " x=100 y=0 z=-5.5 layer=15"
    )


def test_wave_link_associative_flag():
    cmd = _command(
        "nx_create_wave_link",
        {
            "source_part": "C:/m/master.prt",
            "target_part": "C:/m/op10.prt",
            "associative": True,
        },
    )
    assert cmd.endswith(" 1 assoc=1")


def test_wave_link_body_index_and_placement():
    cmd = _command(
        "nx_create_wave_link",
        {
            "source_part": "C:/m/master.prt",
            "target_part": "C:/m/op20.prt",
            "body_index": 2,
            "position": {"x": 10.0, "y": 0.0, "z": -3.5},
        },
    )
    assert cmd == (
        "nx_create_wave_link C:/m/master.prt C:/m/op20.prt 2"
        " x=10 y=0 z=-3.5"
    )


def test_weld_symbol_chinese_alias_and_options():
    cmd = _command(
        "nx_create_weld_symbol",
        {
            "weld_type": "fillet",
            "weld_size": "5",
            "pos_x": 30.0,
            "pos_y": 40.0,
            "side": "both",
            "length_pitch": "3x50",
            "tail": "tail",
            "standard": "gb",
        },
    )
    assert cmd == (
        "nx_create_weld_symbol fillet 5 30 40 side=both"
        " length_pitch=3x50 tail=tail std=gb"
    )


def test_weld_symbol_minimal_defaults():
    cmd = _command(
        "nx_create_weld_symbol",
        {"weld_type": "vbutt", "pos_x": 0.0, "pos_y": 0.0},
    )
    # empty size becomes "0"; side/std always sent
    assert cmd == "nx_create_weld_symbol vbutt 0 0 0 side=arrow std=gb"


def test_read_sketch():
    assert (
        _command("nx_read_sketch", {"sketch_name": "SKETCH_1"})
        == "nx_read_sketch SKETCH_1"
    )


def test_list_holes_wire_format():
    assert _command("nx_list_holes", {}) == "nx_list_holes"
    assert _command("nx_list_holes", {"body_id": "BODY_1"}) == "nx_list_holes BODY_1"


def test_explosion_wire_formats():
    assert _command("nx_create_explosion", {}) == "nx_create_explosion"
    assert (
        _command("nx_create_explosion", {"name": "EXP_1"})
        == "nx_create_explosion EXP_1"
    )
    assert _command("nx_list_explosions", {}) == "nx_list_explosions"
    assert (
        _command(
            "nx_explode_component",
            {"explosion": "EXP_1", "component": "CLAMP_A", "dx": 30.0, "dy": 0.0, "dz": -5.5},
        )
        == "nx_explode_component EXP_1 CLAMP_A 30 0 -5.5"
    )
    assert (
        _command("nx_unexplode_component", {"explosion": "EXP_1", "component": "CLAMP_A"})
        == "nx_unexplode_component EXP_1 CLAMP_A"
    )


def test_projected_view_carries_explosion_token_last():
    cmd = _command(
        "nx_create_projected_view",
        {"x": 100.0, "y": 80.0, "parent_view_id": "V_TOP", "explosion": "EXP_1"},
    )
    assert cmd == "nx_create_projected_view 100 80 V_TOP explosion=EXP_1"
    # no explosion -> unchanged grammar
    plain = _command("nx_create_projected_view", {"x": 1.0, "y": 2.0})
    assert plain == "nx_create_projected_view 1 2"


def test_adapt_list_explosions():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_explosions",
        {},
        {
            "ok": True,
            "count": 1,
            "explosions": [{"name": "EXP_1", "tag": 4242}],
            "result": "found 1 explosion(s)",
        },
    )
    assert adapted["count"] == 1
    assert adapted["explosions"][0]["name"] == "EXP_1"
    assert adapted["explosions"][0]["tag"] == 4242


def test_adapt_explode_component_echoes_message():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_explode_component",
        {},
        {
            "ok": True,
            "component": "CLAMP_A",
            "result": "component CLAMP_A exploded by (30,0,0) status=Exploded"
                      "; stored translation=(30,0,0)",
        },
    )
    assert adapted["component"] == "CLAMP_A"
    assert "stored translation=(30,0,0)" in adapted["message"]


def test_set_dimension_value_formats_numbers():
    cmd = _command(
        "nx_set_dimension_value",
        {"target_size": 99.96, "new_value": 100.0},
    )
    assert cmd == "nx_set_dimension_value 99.96 100"


def test_mass_properties_defaults_to_steel():
    assert _command("nx_mass_properties", {}) == "nx_mass_properties 7830 0.99"


def test_mass_properties_custom_density():
    assert (
        _command("nx_mass_properties", {"density_kg_m3": 2700.5})
        == "nx_mass_properties 2700.5 0.99"
    )


def test_centerline_wire_format():
    cmd = _command(
        "nx_create_centerline",
        {"view_id": "0", "body_id": "1", "face_index": 3},
    )
    assert cmd == "nx_create_centerline 0 1 3"


def test_export_dwg_is_local_not_pipe():
    # NX 内 DxfdwgCreator.Commit() 从不 spawn translator（2026-11-04 实测，
    # 见 受阻项调研档案 第 2 节），nx_export_dwg 由 Python 侧
    # 进程外 translator 实现，没有线格式。
    assert _command("nx_export_dwg", {"path": "C:/w/out.dxf"}) is None


def test_detail_view_boundary_and_placement():
    cmd = _command(
        "nx_create_detail_view",
        {
            "parent_view_id": "V_TOP",
            "center_x": 30.0,
            "center_y": 30.0,
            "radius": 12.5,
            "pos_x": 200.0,
            "pos_y": 60.0,
        },
    )
    assert cmd == "nx_create_detail_view V_TOP 30 30 12.5 200 60"


def test_detail_view_scale_and_name():
    cmd = _command(
        "nx_create_detail_view",
        {
            "parent_view_id": "0",
            "center_x": 0.0,
            "center_y": 0.0,
            "radius": 10.0,
            "pos_x": 100.0,
            "pos_y": 50.0,
            "scale": 2.0,
            "view_name": "DETAIL_A",
        },
    )
    assert cmd == "nx_create_detail_view 0 0 0 10 100 50 2 DETAIL_A"


def test_measure_angle_wire_format():
    cmd = _command("nx_measure_angle", {"body_id": "1", "edge_index_1": 2, "edge_index_2": 5})
    assert cmd == "nx_measure_angle 1 2 5"


# ---- fit= limits-and-fits tolerance tokens (2026-11-14 shift 27) ----------

def test_diameter_dimension_wire_fit_tokens():
    cmd = _command(
        "nx_create_diameter_dimension",
        {"view_id": "0", "body_id": "1", "edge_index": 3,
         "pos_x": 40.0, "pos_y": 20.0, "fit_code": "H7"},
    )
    assert cmd.endswith(" fit=H7")


def test_diameter_dimension_wire_fit_pair_and_show():
    cmd = _command(
        "nx_create_diameter_dimension",
        {"view_id": "0", "body_id": "1", "edge_index": 3,
         "pos_x": 40.0, "pos_y": 20.0,
         "fit_code": "H7/g6", "fit_show": "symbols_tol"},
    )
    assert cmd.endswith(" fit=H7/g6 fitshow=symbols_tol")


def test_diameter_dimension_wire_fit_default_show_omitted():
    # fitshow defaults to symbols (GB minimum); the token is only sent
    # when the caller picks a non-default style.
    cmd = _command(
        "nx_create_diameter_dimension",
        {"view_id": "0", "body_id": "1", "edge_index": 3,
         "pos_x": 40.0, "pos_y": 20.0,
         "fit_code": "g6", "fit_show": "symbols"},
    )
    assert cmd.endswith(" fit=g6")


def test_diameter_dimension_wire_without_fit_unchanged():
    cmd = _command(
        "nx_create_diameter_dimension",
        {"view_id": "0", "body_id": "1", "edge_index": 3,
         "pos_x": 40.0, "pos_y": 20.0, "upper_tolerance": 0.1,
         "lower_tolerance": -0.1, "dim_name": "MCP_DIAMETER"},
    )
    assert cmd == (
        "nx_create_diameter_dimension 0 1 3 40 20 0.1 -0.1 MCP_DIAMETER"
    )


def test_linear_dimension_wire_fit_tokens():
    cmd = _command(
        "nx_create_dimension",
        {"view_id": "0", "body_id": "1", "first_edge_index": 1,
         "second_edge_index": 2, "pos_x": 10.0, "pos_y": 30.0,
         "fit_code": "50H7/k6"},
    )
    assert cmd.endswith(" fit=50H7/k6")


def test_linear_dimension_wire_without_fit_unchanged():
    cmd = _command(
        "nx_create_dimension",
        {"view_id": "0", "body_id": "1", "first_edge_index": 1,
         "second_edge_index": 2, "pos_x": 10.0, "pos_y": 30.0,
         "measurement": "horizontal", "upper_tolerance": 0.1,
         "lower_tolerance": -0.1, "dim_name": "MCP_DIMENSION"},
    )
    assert cmd == (
        "nx_create_dimension 0 1 1 2 10 30 horizontal 0.1 -0.1 MCP_DIMENSION"
    )


def test_mass_properties_per_body_flag():
    cmd = _command(
        "nx_mass_properties",
        {"density_kg_m3": 2700.0, "accuracy": 0.99, "per_body": True},
    )
    assert cmd == "nx_mass_properties 2700 0.99 per=1"


def test_section_view_minimal_wire_format():
    cmd = _command(
        "nx_create_section_view",
        {
            "parent_view_id": "0",
            "cut_x1": 20.0, "cut_y1": 30.0,
            "cut_x2": 120.0, "cut_y2": 30.0,
            "pos_x": 200.0, "pos_y": 100.0,
        },
    )
    assert cmd == "nx_create_section_view 0 20 30 120 30 200 100"


def test_section_view_full_wire_format():
    cmd = _command(
        "nx_create_section_view",
        {
            "parent_view_id": "TOP",
            "cut_x1": 20.0, "cut_y1": 30.0,
            "cut_x2": 120.0, "cut_y2": 30.0,
            "pos_x": 200.0, "pos_y": 100.0,
            "scale": 2.0,
            "arrow_dx": 0.0, "arrow_dy": -1.0,
            "step_dx": 0.0, "step_dy": 1.0,
            "view_name": "SECTION_A",
        },
    )
    assert cmd == (
        "nx_create_section_view TOP 20 30 120 30 200 100"
        " scale=2 arrow=0,-1 step=0,1 name=SECTION_A"
    )


def test_id_symbol_wire_format():
    cmd = _command(
        "nx_create_id_symbol",
        {"symbol_type": "circle", "pos_x": 40.0, "pos_y": 50.0, "upper_text": "3"},
    )
    assert cmd == "nx_create_id_symbol circle 40 50 3"
    cmd2 = _command(
        "nx_create_id_symbol",
        {
            "symbol_type": "divcir",
            "pos_x": 40.0, "pos_y": 50.0,
            "size": 8.0,
            "upper_text": "OP 10",
            "lower_text": "A2",
        },
    )
    assert cmd2 == "nx_create_id_symbol divcir 40 50 size=8 lower=A2 OP 10"


def test_datum_symbol_wire_format():
    assert _command(
        "nx_create_datum_symbol", {"letter": "A", "pos_x": 100.0, "pos_y": 40.0}
    ) == "nx_create_datum_symbol A 100 40"
    assert _command(
        "nx_create_datum_symbol", {"letter": "b", "pos_x": 12.5, "pos_y": 0.0}
    ) == "nx_create_datum_symbol b 12.5 0"


def test_gdt_frame_wire_format():
    cmd = _command(
        "nx_create_gdt_frame",
        {
            "characteristic": "flatness",
            "tolerance": "0.02",
            "pos_x": 60.0,
            "pos_y": 30.0,
            "datum_primary": "A",
        },
    )
    assert cmd == "nx_create_gdt_frame flatness 0.02 60 30 d1=A"
    cmd2 = _command(
        "nx_create_gdt_frame",
        {
            "characteristic": "position",
            "tolerance": "0.05",
            "pos_x": 10.5,
            "pos_y": 0.0,
            "datum_primary": "A",
            "datum_secondary": "B",
            "datum_tertiary": "C",
            "zone_shape": "diameter",
            "material_modifier": "mmc",
        },
    )
    assert cmd2 == (
        "nx_create_gdt_frame position 0.05 10.5 0"
        " d1=A d2=B d3=C shape=diameter mat=mmc"
    )


def test_note_leader_wire_format():
    # no leader options -> identical to the legacy plain-note grammar
    assert _command(
        "nx_create_note", {"text": "技术要求", "pos_x": 20.0, "pos_y": 20.0}
    ) == "nx_create_note 20 20 技术要求"
    # full leader: options sit between the position and the free text
    cmd = _command(
        "nx_create_note",
        {
            "text": "精铣此面 Ra1.6",
            "pos_x": 100.0,
            "pos_y": 50.0,
            "leader_view_id": "TOP",
            "leader_body_id": "BODY_1",
            "leader_edge_index": 3,
        },
    )
    assert cmd == "nx_create_note 100 50 lv=TOP lb=BODY_1 le=3 精铣此面 Ra1.6"
    # side option is appended after le
    cmd2 = _command(
        "nx_create_note",
        {
            "text": "留磨量 0.3",
            "pos_x": 1.0,
            "pos_y": 2.0,
            "leader_view_id": "FRONT",
            "leader_body_id": "B",
            "leader_edge_index": 0,
            "leader_side": "left",
        },
    )
    assert cmd2 == "nx_create_note 1 2 lv=FRONT lb=B le=0 side=left 留磨量 0.3"
    # 2026-11-13 第二十四班: sheet-curve leader lt= (leader_curve_tag) -
    # pin to a drawn sheet line (nx_draw_line / thread rep output)
    cmd3 = _command(
        "nx_create_note",
        {
            "text": "Rc1/2",
            "pos_x": 150.0,
            "pos_y": 80.0,
            "leader_curve_tag": 44340,
        },
    )
    assert cmd3 == "nx_create_note 150 80 lt=44340 Rc1/2"
    # lt= 与 lv/lb/le 互斥：lt= 优先（loader 端同款守卫兜底）
    cmd4 = _command(
        "nx_create_note",
        {
            "text": "Rc1/2",
            "pos_x": 150.0,
            "pos_y": 80.0,
            "leader_curve_tag": 44340,
            "leader_view_id": "TOP",
            "leader_body_id": "B",
            "leader_edge_index": 1,
        },
    )
    assert cmd4 == "nx_create_note 150 80 lt=44340 Rc1/2"
    # note-only CJK font option rides in the same option block
    cmd3 = _command(
        "nx_create_note",
        {
            "text": "精铣此面",
            "pos_x": 100.0,
            "pos_y": 170.0,
            "note_font": "chinesef",
            "leader_view_id": "V_FRONT",
            "leader_body_id": "BODY_1",
            "leader_edge_index": 6,
        },
    )
    assert cmd3 == (
        "nx_create_note 100 170 lv=V_FRONT lb=BODY_1 le=6 font=chinesef 精铣此面"
    )
    # 2026-11-14 第二十五班 FIX: lt= used to early-return and silently drop
    # side=/note_font= for the whole sheet-curve family - leader_curve_tag
    # + note_font notes rendered CJK as placeholder boxes in the PDF.
    cmd5 = _command(
        "nx_create_note",
        {
            "text": "端面粗糙度Ra3.2",
            "pos_x": 220.0,
            "pos_y": 110.0,
            "leader_curve_tag": 44577,
            "note_font": "chinesef",
        },
    )
    assert cmd5 == "nx_create_note 220 110 lt=44577 font=chinesef 端面粗糙度Ra3.2"
    cmd6 = _command(
        "nx_create_note",
        {
            "text": "Ra3.2",
            "pos_x": 220.0,
            "pos_y": 110.0,
            "leader_curve_tag": 44577,
            "leader_side": "right",
        },
    )
    assert cmd6 == "nx_create_note 220 110 lt=44577 side=right Ra3.2"


def test_roughness_leader_wire_format():
    assert (
        _command("nx_create_roughness", {"pos_x": 60.0, "pos_y": 40.0, "value": "3.2"})
        == "nx_create_roughness 60 40 3.2"
    )
    cmd = _command(
        "nx_create_roughness",
        {
            "pos_x": 60.0,
            "pos_y": 40.0,
            "value": "1.6",
            "leader_view_id": "TOP",
            "leader_body_id": "BODY_1",
            "leader_edge_index": 5,
            "leader_side": "right",
        },
    )
    assert cmd == "nx_create_roughness 60 40 lv=TOP lb=BODY_1 le=5 side=right 1.6"


def test_datum_symbol_leader_wire_format():
    cmd = _command(
        "nx_create_datum_symbol",
        {
            "letter": "A",
            "pos_x": 100.0,
            "pos_y": 40.0,
            "leader_view_id": "TOP",
            "leader_body_id": "BODY_1",
            "leader_edge_index": 2,
        },
    )
    assert cmd == "nx_create_datum_symbol A 100 40 lv=TOP lb=BODY_1 le=2"


def test_gdt_frame_leader_wire_format():
    cmd = _command(
        "nx_create_gdt_frame",
        {
            "characteristic": "position",
            "tolerance": "0.05",
            "pos_x": 10.5,
            "pos_y": 0.0,
            "datum_primary": "A",
            "zone_shape": "diameter",
            "leader_view_id": "TOP",
            "leader_body_id": "BODY_1",
            "leader_edge_index": 7,
        },
    )
    assert cmd == (
        "nx_create_gdt_frame position 0.05 10.5 0 d1=A shape=diameter"
        " lv=TOP lb=BODY_1 le=7"
    )


def test_angle_dimension_wire_format():
    cmd = _command(
        "nx_create_angle_dimension",
        {
            "view_id": "TOP",
            "body_id": "BODY_1",
            "first_edge_index": 2,
            "second_edge_index": 5,
            "pos_x": 100.0,
            "pos_y": 60.0,
        },
    )
    assert cmd == "nx_create_angle_dimension TOP BODY_1 2 5 100 60"
    cmd2 = _command(
        "nx_create_angle_dimension",
        {
            "view_id": "TOP",
            "body_id": "BODY_1",
            "first_edge_index": 2,
            "second_edge_index": 5,
            "pos_x": 100.0,
            "pos_y": 60.0,
            "arc": "major",
            "dim_name": "ANG1",
        },
    )
    assert cmd2 == "nx_create_angle_dimension TOP BODY_1 2 5 100 60 arc=major name=ANG1"


def test_add_section_segment_wire_format():
    cmd = _command(
        "nx_add_section_segment",
        {"view_id": "SEC_A", "cut_x1": 210.0, "cut_y1": 80.0, "cut_x2": 210.0, "cut_y2": 220.0},
    )
    assert cmd == "nx_add_section_segment SEC_A 210 80 210 220"


def test_delete_view_wire_format():
    assert _command("nx_delete_view", {"view_id": "SECTION_A"}) == "nx_delete_view SECTION_A"


def test_list_assembly_wire_format():
    assert _command("nx_list_assembly", {}) == "nx_list_assembly"


def test_adapt_mass_properties_carries_per_body_rows():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_mass_properties",
        {},
        {
            "ok": True,
            "body_count": 2,
            "mass_kg": 1.0,
            "volume_mm3": 1000.0,
            "surface_area_mm2": 600.0,
            "density_kg_m3": 7830.0,
            "cog_x_mm": 1.0,
            "cog_y_mm": 2.0,
            "cog_z_mm": 3.0,
            "per_body": [
                {
                    "body_id": "Block",
                    "volume_mm3": 1000.0,
                    "surface_area_mm2": 600.0,
                    "mass_kg": 1.0,
                    "cog_x_mm": 1.0,
                    "cog_y_mm": 2.0,
                    "cog_z_mm": 3.0,
                }
            ],
            "result": "ok",
        },
    )
    assert adapted["bodies"][0]["body_id"] == "Block"
    assert adapted["bodies"][0]["center_of_gravity"] == {"x": 1.0, "y": 2.0, "z": 3.0}


def test_adapt_list_assembly_maps_rows():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_assembly",
        {},
        {
            "ok": True,
            "count": 2,
            "rows": [
                {"level": 1, "name": "OP10", "display": "OP10", "part": "C:/m/op10.prt", "children": 1},
                {"level": 2, "name": "COMP_2", "display": "COMP_2", "part": "", "children": 0},
            ],
            "result": "assembly has 2 component instance(s)",
        },
    )
    assert adapted["count"] == 2
    assert adapted["rows"][0]["part_path"] == "C:/m/op10.prt"
    assert adapted["rows"][1]["display_name"] == "COMP_2"


def test_adapt_list_assembly_maps_qty_and_attributes():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_assembly",
        {},
        {
            "ok": True,
            "count": 1,
            "rows": [
                {
                    "level": 1,
                    "name": "BOLT_M8",
                    "display": "BOLT_M8",
                    "part": "C:/m/bolt.prt",
                    "children": 0,
                    "qty": 4,
                    "attrs": {"MATERIAL": "45钢", "图号": "JX-01", "NOTE": "42钢代用"},
                }
            ],
            "result": "assembly has 1 component instance(s)",
        },
    )
    row = adapted["rows"][0]
    assert row["qty"] == 4
    assert row["attributes"]["MATERIAL"] == "45钢"
    assert row["attributes"]["图号"] == "JX-01"
    # legacy rows without attrs/qty still work
    legacy = _adapt(
        "nx_list_assembly",
        {},
        {"ok": True, "count": 1, "rows": [{"level": 1, "name": "X"}]},
    )
    assert legacy["rows"][0]["qty"] == 1
    assert legacy["rows"][0]["attributes"] == {}


def test_bom_csv_carries_material_and_drawing_no(tmp_path):
    from nx_mcp.certified import _write_bom_csv

    out = str(tmp_path / "bom.csv")
    msg = _write_bom_csv(
        out,
        [
            {
                "level": 1,
                "name": "BOLT_M8",
                "display_name": "BOLT_M8",
                "part_path": "C:/m/bolt.prt",
                "children": 0,
                "qty": 4,
                "attributes": {"MATERIAL": "45钢", "DB_PART_NO": "JX-01"},
            },
            {
                "level": 1,
                "name": "PLATE",
                "display_name": "PLATE",
                "part_path": "C:/m/plate.prt",
                "children": 2,
                "attributes": {"材料": "Q235", "图号": "JX-02"},
            },
        ],
    )
    assert "2 BOM row(s)" in msg
    text = open(out, encoding="utf-8-sig").read()
    lines = text.strip().splitlines()
    assert lines[0] == "level,name,display_name,part_path,children,qty,material,drawing_no"
    assert "45钢" in lines[1] and "JX-01" in lines[1]
    assert "Q235" in lines[2] and "JX-02" in lines[2]
    # missing qty defaults to 1, empty attrs leave the cells blank
    assert lines[2].split(",")[5] == "1"


def test_adapt_list_attributes_structured():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_attributes",
        {},
        {
            "ok": True,
            "attributes": "3",
            "attrs": {"名称": "阶梯轴", "OP10_NAME": "车", "MATERIAL": "45钢"},
            "result": "found 3 attribute(s) [...]",
        },
    )
    assert adapted["count"] == 3
    assert adapted["attributes"]["名称"] == "阶梯轴"
    assert adapted["attributes"]["OP10_NAME"] == "车"


def test_adapt_list_holes_counts_holes_only():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_holes",
        {},
        {
            "ok": True,
            "face_count": 12,
            "cylinder_count": 3,
            "holes": [
                {
                    "index": 0, "face_index": 2, "tag": 555, "kind": "hole",
                    "diameter": 10.0, "radius": 5.0, "depth": 20.0,
                    "x": 30.0, "y": 30.0, "z": 10.0, "area": 628.3,
                    "sweep_rad": 6.283, "full_wall": True, "containment": 2,
                    "uf_type": 20,
                    "axis_uf": [0, 0, 1], "point_uf": [30, 30, 10],
                    "err": "",
                },
                {
                    "index": 1, "face_index": 5, "kind": "boss",
                    "diameter": 12.0, "depth": 30.0, "x": 50, "y": 50, "z": 35,
                    "area": 1130.9, "full_wall": True, "containment": 1,
                },
                {
                    "index": 2, "face_index": 9, "kind": "unknown",
                    "diameter": 6.0, "depth": 0.0, "err": "containment: boom",
                },
            ],
            "result": "cylindrical faces=3 on 12 face(s); hole=1 boss=1 unknown=1",
        },
    )
    assert adapted["count"] == 1  # kind=hole only
    assert adapted["cylinders"] == 3
    assert adapted["face_count"] == 12
    assert adapted["holes"][0]["diameter"] == 10.0
    assert adapted["holes"][0]["full_wall"] is True
    assert adapted["holes"][1]["kind"] == "boss"
    # legacy/partial rows still map with defaults
    assert adapted["holes"][1]["axis_uf"] == []
    assert adapted["holes"][2]["err"] == "containment: boom"
    # legacy fixture without the echo field still adapts (default "")
    assert adapted["body_id"] == ""


def test_adapt_list_holes_body_echo_passthrough():
    # shift 36: the loader echoes the body it ACTUALLY scanned when no
    # body_id was passed - nx_mark_holes_op builds its BODY_n:f<i>
    # addresses from this echo
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_holes",
        {},
        {
            "ok": True,
            "body_id": "BODY_1",
            "face_count": 2,
            "cylinder_count": 1,
            "holes": [
                {"index": 0, "face_index": 2, "kind": "hole",
                 "diameter": 8.0, "depth": 10.0, "full_wall": True},
            ],
            "result": "scan",
        },
    )
    assert adapted["body_id"] == "BODY_1"


def test_hole_csv_writes_rows_and_dia_summary(tmp_path):
    from nx_mcp.certified import _write_hole_csv

    out = str(tmp_path / "holes.csv")
    msg = _write_hole_csv(
        out,
        [
            {"diameter": 8.0, "x": 30.0, "y": 30.0, "z": 10.0, "depth": 20.0,
             "face_index": 2, "full_wall": True},
            {"diameter": 8.0, "x": 70.0, "y": 30.0, "z": 10.0, "depth": 20.0,
             "face_index": 4, "full_wall": True},
            {"diameter": 10.0, "x": 50.0, "y": 50.0, "z": 5.0, "depth": 10.0,
             "face_index": 7, "full_wall": False},
        ],
    )
    assert "3 hole(s)" in msg
    assert "d8x2" in msg and "d10x1" in msg
    assert "partial wall" in msg
    text = open(out, encoding="utf-8-sig").read()
    lines = text.strip().splitlines()
    # 33 班：op 列在 depth_mm 与 face_index 之间（无标签 = 空）
    assert lines[0] == "hole_no,dia_mm,x_mm,y_mm,z_mm,depth_mm,op,face_index"
    assert lines[1].startswith("1,8.0,30.0,30.0,10.0,20.0,,2")
    assert lines[2].startswith("2,8.0,70.0,30.0,10.0,20.0,,4")
    assert lines[3].startswith("3,10.0,50.0,50.0,5.0,10.0,,7")


def test_hole_csv_group_by_op_reorders_and_renumbers(tmp_path):
    # 33 班：group_by=op 平表重排（tagged 数字升序、未标注殿后）+ 组内重编号
    from nx_mcp.certified import _write_hole_csv

    out = str(tmp_path / "holes.csv")
    msg = _write_hole_csv(
        out,
        [
            {"diameter": 8.0, "x": 30.0, "y": 30.0, "z": 10.0, "depth": 20.0,
             "face_index": 2, "full_wall": True},           # untagged
            {"diameter": 8.0, "x": 70.0, "y": 30.0, "z": 10.0, "depth": 20.0,
             "face_index": 4, "full_wall": True, "op": "20"},
            {"diameter": 10.0, "x": 50.0, "y": 50.0, "z": 5.0, "depth": 10.0,
             "face_index": 7, "full_wall": False, "op": "10"},
        ],
        group_by="op",
    )
    assert "grouped by op: 2 tagged in 2 group(s)" in msg
    text = open(out, encoding="utf-8-sig").read()
    lines = text.strip().splitlines()
    assert lines[0] == "hole_no,dia_mm,x_mm,y_mm,z_mm,depth_mm,op,face_index"
    # op10 row first (renumbered 1), op20 second, untagged last
    assert lines[1] == "1,10.0,50.0,50.0,5.0,10.0,10,7"
    assert lines[2] == "2,8.0,70.0,30.0,10.0,20.0,20,4"
    assert lines[3] == "3,8.0,30.0,30.0,10.0,20.0,,2"


def test_hole_xlsx_group_by_op_sections(tmp_path):
    # 33 班：xlsx group_by=op 出分节钻工卡（每工序一条加粗节标题）
    import zipfile

    from nx_mcp.certified import _write_hole_xlsx

    out = str(tmp_path / "holes.xlsx")
    msg = _write_hole_xlsx(
        out,
        [
            {"diameter": 8.0, "x": 30.0, "y": 30.0, "z": 10.0, "depth": 20.0,
             "face_index": 2, "full_wall": True},
            {"diameter": 8.0, "x": 70.0, "y": 30.0, "z": 10.0, "depth": 20.0,
             "face_index": 4, "full_wall": True, "op": "10"},
        ],
        group_by="op",
    )
    assert "1 tagged in 1 group(s)" in msg
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "孔表" in wb
    assert "op=10 - 1 hole(s)" in sheet
    assert "op=unassigned - 1 hole(s)" in sheet
    assert "frozen" not in sheet  # sectioned layout scrolls free
    # hole_no renumbers inside each group: op10 hole is A3, untagged is A5
    assert '<c r="A3" s="0"><v>1</v></c>' in sheet
    assert '<c r="A5" s="0"><v>1</v></c>' in sheet


# ---- selection reflux + face provenance (made_by) ---------------------------
def test_selection_wire_format():
    assert _command("nx_get_selection", {}) == "nx_get_selection"


def test_face_provenance_wire_format():
    assert (
        _command("nx_face_provenance", {"body_id": "BODY_1", "face_index": 3})
        == "nx_face_provenance BODY_1 3"
    )


def test_set_color_wire_format():
    # body-level: bare color + body id
    assert (
        _command("nx_set_color", {"color": "186", "body_id": "BODY_1"})
        == "nx_set_color 186 BODY_1"
    )
    # color name passes through verbatim (loader resolves against NX table)
    assert (
        _command("nx_set_color", {"color": "Red", "body_id": "BODY_1"})
        == "nx_set_color Red BODY_1"
    )
    # single face
    assert (
        _command(
            "nx_set_color",
            {"color": "Red", "body_id": "BODY_1", "face_index": 3},
        )
        == "nx_set_color Red BODY_1 face=3"
    )
    # face CSV + all_faces + reset
    assert (
        _command(
            "nx_set_color",
            {"color": "Red", "body_id": "BODY_1", "faces": "0,2,5"},
        )
        == "nx_set_color Red BODY_1 face=0,2,5"
    )
    assert (
        _command(
            "nx_set_color",
            {"color": "Red", "body_id": "BODY_1", "all_faces": True},
        )
        == "nx_set_color Red BODY_1 all_faces=1"
    )
    assert (
        _command(
            "nx_set_color",
            {"color": "Red", "body_id": "BODY_1", "face_index": 1, "reset": True},
        )
        == "nx_set_color Red BODY_1 face=1 reset=1"
    )
    # face_index=None must not emit face=0
    assert (
        _command("nx_set_color", {"color": "7", "body_id": "BODY_2"})
        == "nx_set_color 7 BODY_2"
    )


def test_set_color_bilingual_name_spec():
    # zh NX builds localize only the core palette; the Python side appends the
    # bilingual alias as a '|'-candidate (evidence-based map, see certified.py)
    from nx_mcp.certified import _color_spec

    assert _color_spec("Red") == "Red|红色"
    assert _color_spec("red") == "red|红色"
    assert _color_spec("红色") == "红色|red"
    assert _color_spec("Lime") == "Lime"  # non-core colors keep English names
    assert _color_spec("186") == "186"  # numeric passes through untouched
    assert _color_spec("Red|红色") == "Red|红色"  # alias already present
    # and the '|' spec rides the wire verbatim
    assert (
        _command("nx_set_color", {"color": "Red|红色", "body_id": "BODY_1"})
        == "nx_set_color Red|红色 BODY_1"
    )


def test_adapt_set_color_readback():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_set_color",
        {"color": "Red", "body_id": "BODY_1"},
        {
            "ok": True,
            "color": 186,
            "color_name": "Red",
            "rgb": [1.0, 0.0, 0.0],
            "body_id": "BODY_1",
            "mode": "faces",
            "count": 2,
            "targets": [
                {"kind": "body", "index": -1, "tag": 100,
                 "before": 7, "after": 7, "changed": False},
                {"kind": "face", "index": 3, "tag": 555,
                 "before": 7, "after": 186, "changed": True},
            ],
        },
    )
    assert adapted["status"] == "success"
    assert adapted["color"] == 186
    assert adapted["color_name"] == "Red"
    assert adapted["rgb"] == [1.0, 0.0, 0.0]
    assert adapted["count"] == 2
    assert adapted["targets"][1]["changed"] is True
    assert adapted["targets"][1]["after"] == 186
    # empty targets tolerated (kept for loader-error symmetry)
    adapted2 = _adapt(
        "nx_set_color",
        {"color": "7", "body_id": "BODY_1"},
        {"ok": True, "color": 7, "color_name": "Green", "rgb": [],
         "body_id": "BODY_1", "mode": "body", "count": 1, "targets": []},
    )
    assert adapted2["mode"] == "body"
    assert adapted2["targets"] == []


def test_adapt_get_selection_normalizes_entities():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_get_selection",
        {},
        {
            "ok": True,
            "route": "SelectionManager",
            "count": 2,
            "selection": [
                {
                    "kind": "face", "tag": 555, "body_id": "BODY_1",
                    "face_index": 3, "face_type": "Cylindrical",
                    "owner_count": 1,
                    "made_by": [{"feature": "HOLE_1(7)", "type": "HOLE"}],
                    "err": "",
                },
                {
                    "kind": "edge", "tag": 777, "body_id": "BODY_1",
                    "edge_index": 5, "err": "",
                },
            ],
            "result": "2 selected object(s)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["count"] == 2
    assert adapted["route"] == "SelectionManager"
    face = adapted["selection"][0]
    assert face["kind"] == "face"
    assert face["index"] == 3  # face_index/edge_index unify into index
    assert face["made_by"][0]["feature"] == "HOLE_1(7)"
    edge = adapted["selection"][1]
    assert edge["index"] == 5


def test_adapt_get_selection_empty_with_note():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_get_selection",
        {},
        {"ok": True, "route": "", "count": 0, "selection": [],
         "result": "0 selected object(s)",
         "note": "no selection-manager route found on this NX build; run nx_probe_uisel"},
    )
    assert adapted["status"] == "success"
    assert adapted["count"] == 0
    assert adapted["selection"] == []
    assert "nx_probe_uisel" in adapted["note"]


def test_adapt_face_provenance_ownership_facts():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_face_provenance",
        {"body_id": "BODY_1", "face_index": 3},
        {
            "ok": True,
            "body_id": "BODY_1",
            "face_index": 3,
            "tag": 555,
            "face_type": "Cylindrical",
            "owner_count": 1,
            "made_by": [{"feature": "HOLE_1(7)", "type": "HOLE"}],
            "owner_err": "",
            "result": "face 3: 1 owner(s)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["owner_count"] == 1
    assert adapted["made_by"][0]["type"] == "HOLE"
    # zero owners is a fact (post-unite limitation), not an error
    adapted2 = _adapt(
        "nx_face_provenance",
        {"body_id": "BODY_1", "face_index": 4},
        {"ok": True, "body_id": "BODY_1", "face_index": 4, "tag": 556,
         "face_type": "Planar", "owner_count": 0, "made_by": [],
         "owner_err": "", "result": "face 4: 0 owner(s)"},
    )
    assert adapted2["owner_count"] == 0
    assert adapted2["made_by"] == []
    assert adapted2["owner_err"] == ""


def _write_card(tmp_path, attributes, fmt="text"):
    from nx_mcp.certified import _write_process_card

    out = str(tmp_path / ("card." + ("csv" if fmt == "csv" else "txt")))
    message, warnings = _write_process_card(out, attributes, fmt)
    return out, open(out, encoding="utf-8-sig").read(), message, warnings


def test_process_card_text_renders_sorted_ops(tmp_path):
    attrs = {
        "名称": "阶梯轴",
        "图号": "JX-01",
        "材料": "45钢",
        "OP100_NAME": "磨",
        "OP100_CONTENT": "磨外圆至图样",
        "OP5_NAME": "备料",
        "OP5_CONTENT": "下料 φ50×250",
        "OP10_NAME": "车",
        "OP10_CONTENT": "车两端面",
        "OP10_MACHNE": "CA6140",  # typo -> warning
        "OP20_设备": "CA6140",
        "OP20_内容": "半精车各外圆",
    }
    out, text, message, warnings = _write_card(tmp_path, attrs, "text")
    assert "exported 4 operation(s)" in message
    # numeric op order, not string order (OP5 < OP10 < OP100)
    assert text.index("工序 5") < text.index("工序 10") < text.index("工序 100")
    assert "零件名称: 阶梯轴" in text and "图号: JX-01" in text and "材料: 45钢" in text
    assert "设备: CA6140" in text  # Chinese field key
    assert any("MACHNE" in w for w in warnings)
    # OP20 has 设备/内容 but no NAME -> warning
    assert any("OP20 missing 工序名称" in w for w in warnings)


def test_process_card_csv_columns(tmp_path):
    attrs = {
        "OP10_NAME": "铣",
        "OP10_CONTENT": "铣键槽",
        "OP10_MACHINE": "X52K",
        "OP10_装夹": "分度头",
        "OP10_刀具": "键槽铣刀",
        "OP10_切削参数": "n=475r/min",
        "OP10_单件工时": "15min",
    }
    out, text, message, warnings = _write_card(tmp_path, attrs, "csv")
    lines = text.strip().splitlines()
    assert lines[0] == "工序号,工序名称,工序内容,设备,装夹,刀具,切削参数,单件工时"
    assert lines[1] == "10,铣,铣键槽,X52K,分度头,键槽铣刀,n=475r/min,15min"
    assert warnings == []


def test_process_card_no_ops_errors(tmp_path):
    import json

    import pytest

    from nx_mcp.contracts import NXToolError
    from nx_mcp.certified import _write_process_card

    with pytest.raises(NXToolError) as exc:
        _write_process_card(str(tmp_path / "x.txt"), {"名称": "轴"}, "text")
    assert "NX_NO_PROCESS_OPS" in json.dumps(exc.value.as_dict(), ensure_ascii=False)


def test_process_card_xlsx_layout(tmp_path):
    """fmt=xlsx: printable card layout, CSV-identical columns, warnings kept."""
    import zipfile

    from nx_mcp.certified import _write_process_card

    out = str(tmp_path / "card.xlsx")
    attributes = {
        "名称": "阶梯轴",
        "OP10_NAME": "车",
        "OP10_CONTENT": "车两端面",
        "OP10_MACHINE": "CA6140",
        "OP20_设备": "X52K",  # no name/content -> missing-field warnings
    }
    message, warnings = _write_process_card(out, attributes, "xlsx")
    assert "exported 2 operation(s)" in message and "(xlsx)" in message
    assert any("OP20 missing 工序名称" in w for w in warnings)
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "工序卡" in wb
    assert "零件名称: 阶梯轴" in sheet  # bold info row (text-card parity)
    assert sheet.count("工序名称") == 1  # column header written once
    # OP10 is the first data row: row 4 (title / info / column header above)
    assert '<c r="A4" s="0"><v>10</v></c>' in sheet


def test_set_attribute_wire_face_route():
    # 33 班：face_id 追加 face=<addr>（最后 token；BODY_n:f<i> 逗号批量）
    assert _command(
        "nx_set_attribute", {"name": "OP", "value": "20",
                             "face_id": "BODY_1:f3"}) == \
        "nx_set_attribute OP 20 face=BODY_1:f3"
    assert _command(
        "nx_set_attribute", {"name": "OP", "value": "20",
                             "face_id": "BODY_1:f3,BODY_1:f5"}) == \
        "nx_set_attribute OP 20 face=BODY_1:f3,BODY_1:f5"
    # 零件级回归（无 dim/face 目标不变）
    assert _command("nx_set_attribute", {"name": "名称", "value": "阶梯轴"}) == \
        "nx_set_attribute 名称 阶梯轴"


def test_set_attribute_wire_face_dim_exclusive():
    # dim= 与 face= 同时给出在 wire 层就显式报错——Loader 只认最后 token，
    # 静默丢一个会打错对象；NXToolError 才能走到 certified 的 JSON 信封
    import pytest

    from nx_mcp.runtime import NXToolError

    with pytest.raises(NXToolError) as exc:
        _command("nx_set_attribute", {"name": "OP", "value": "20",
                                      "dimension_id": "dim:0",
                                      "face_id": "BODY_1:f3"})
    assert "mutually exclusive" in str(exc.value)


def test_adapt_list_holes_carries_op():
    # 33 班：孔壁行带 op（face 属性读回）；旧 wire 无 op 字段时缺省 ""
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_holes",
        {},
        {"ok": True, "body_id": "BODY_1", "face_count": 4, "cylinder_count": 2,
         "result": "cylindrical faces=2 on 4 face(s)",
         "holes": [
             {"index": 0, "face_index": 3, "tag": 11, "kind": "hole",
              "uf_type": 16, "diameter": 8.0, "radius": 4.0, "depth": 15.0,
              "x": 10.0, "y": 20.0, "z": 5.0, "area": 376.99,
              "sweep_rad": 6.28, "full_wall": True, "containment": 2,
              "axis_uf": [0, 0, 1], "point_uf": [10, 20, 0], "err": "",
              "op": "20"},
             {"index": 1, "face_index": 5, "tag": 12, "kind": "hole",
              "uf_type": 20, "diameter": 10.0, "radius": 5.0, "depth": 12.0,
              "x": 30.0, "y": 20.0, "z": 5.0, "area": 376.99,
              "sweep_rad": 6.28, "full_wall": True, "containment": 2,
              "axis_uf": [0, 0, 1], "point_uf": [30, 20, 0], "err": ""},
         ]},
    )
    assert adapted["holes"][0]["op"] == "20"
    assert adapted["holes"][1]["op"] == ""
    assert adapted["count"] == 2


def test_stock_wire_format_minimal_box():
    assert _command("nx_create_stock", {"mode": "box"}) == "nx_create_stock box allow=2"


def test_stock_wire_format_full_cyl():
    cmd = _command(
        "nx_create_stock",
        {
            "mode": "cyl",
            "body_id": "BODY_3",
            "allowance": 2.5,
            "axis": "z",
            "dia": 55.0,
            "length": 120.0,
        },
    )
    # dia=/len= are explicit -> no additional allowance is applied loader-side
    assert cmd == "nx_create_stock cyl BODY_3 allow=2.5 axis=z dia=55 len=120"


def test_table_wire_format_cells_last_and_may_contain_spaces():
    cmd = _command(
        "nx_create_table",
        {
            "pos_x": 30.0,
            "pos_y": 200.0,
            "cells": "NO,DIA,DEPTH|1, 8,15",
            "header": True,
            "font": "chinesef",
            "col_width": 25.0,
        },
    )
    assert cmd == (
        "nx_create_table 30 200 cw=25 header=1 font=chinesef NO,DIA,DEPTH|1, 8,15"
    )


def test_iges_wire_format():
    assert (
        _command("nx_export_iges", {"path": "C:/m/part.iges"})
        == "nx_export_iges C:/m/part.iges"
    )


def test_export_image_wire_format():
    assert (
        _command("nx_export_image", {"path": "C:/m/shot.png"})
        == "nx_export_image C:/m/shot.png"
    )
    assert (
        _command("nx_export_image", {"path": "C:/m/shot.png", "background": "original"})
        == "nx_export_image C:/m/shot.png original"
    )


def test_export_image_adapt():
    from nx_mcp.contracts import ExportResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_export_image",
        {"path": "C:/m/shot.png"},
        {"ok": True, "image": "C:/m/shot.png", "result": "exported 12345 bytes"},
    )
    assert adapted["path"] == "C:/m/shot.png"
    assert "12345" in adapted["message"]
    ExportResult(**adapted)


def test_table_head_loc_token():
    cmd = _command(
        "nx_create_table",
        {"pos_x": 30.0, "pos_y": 200.0, "cells": "A,B|1,2", "head_loc": "top"},
    )
    assert cmd == "nx_create_table 30 200 head_loc=top A,B|1,2"
    # the bridge encodes literally; the tool layer omits the "bottom" default
    cmd2 = _command(
        "nx_create_table",
        {"pos_x": 30.0, "pos_y": 200.0, "cells": "A,B|1,2", "head_loc": "bottom"},
    )
    assert cmd2 == "nx_create_table 30 200 head_loc=bottom A,B|1,2"


def test_set_feature_suppressed_wire_format():
    assert (
        _command("nx_set_feature_suppressed", {"feature": "3", "suppress": True})
        == "nx_set_feature_suppressed 3 1"
    )
    assert (
        _command("nx_set_feature_suppressed", {"feature": "extrude", "suppress": False})
        == "nx_set_feature_suppressed extrude 0"
    )


def test_check_interference_wire_format_minimal():
    assert _command("nx_check_interference", {}) == "nx_check_interference"
    assert (
        _command("nx_check_interference", {"asm": True})
        == "nx_check_interference asm=1"
    )


def test_check_interference_wire_format_collections_zone_keep():
    cmd = _command(
        "nx_check_interference",
        {
            "asm": False,
            "collection_one": ["BODY_1", "BODY_2"],
            "collection_two": "BODY_3",
            "zone_mm": 2.0,
            "keep_set": True,
        },
    )
    assert cmd == "nx_check_interference c1=BODY_1,BODY_2 c2=BODY_3 zone=2 keep_set=1"
    # zero defaults stay off the wire
    cmd2 = _command("nx_check_interference", {"zone_mm": 0.0, "keep_set": False})
    assert cmd2 == "nx_check_interference"


def test_save_part_as_wire_format():
    assert (
        _command("nx_save_part_as", {"path": "C:/w/OP10.prt"})
        == "nx_save_part_as C:/w/OP10.prt"
    )


# ---- layer management (图层管理：毛坯层/成品层显示切换) -----------------------


def test_set_layer_wire_format():
    assert (
        _command("nx_set_layer", {"body_id": "BODY_1", "layer": 10})
        == "nx_set_layer BODY_1 10"
    )
    # "all" rides the wire verbatim; loader resolves it to every solid body
    assert (
        _command("nx_set_layer", {"body_id": "all", "layer": 101})
        == "nx_set_layer all 101"
    )


def test_set_layer_status_wire_format():
    # status arrives as the UF_LAYER integer 1..4 (names resolve Python-side)
    assert (
        _command("nx_set_layer_status", {"layer": 101, "status": 4})
        == "nx_set_layer_status 101 4"
    )


def test_layer_status_name_resolution():
    import pytest

    from nx_mcp.certified import _layer_status_int

    # EN names
    assert _layer_status_int("work") == 1
    assert _layer_status_int("selectable") == 2
    assert _layer_status_int("active") == 2
    assert _layer_status_int("reference") == 3
    assert _layer_status_int("hidden") == 4
    assert _layer_status_int("blank") == 4
    # zh UI terms (中文字面量只能放 Python 侧)
    assert _layer_status_int("工作") == 1
    assert _layer_status_int("可选") == 2
    assert _layer_status_int("仅可见") == 3
    assert _layer_status_int("不可见") == 4
    # raw integers 1..4 pass through
    assert _layer_status_int("3") == 3
    # everything else is a clean tool error, not a loader round-trip
    from nx_mcp.runtime import NXToolError

    with pytest.raises(NXToolError):
        _layer_status_int("visible")
    with pytest.raises(NXToolError):
        _layer_status_int("0")
    with pytest.raises(NXToolError):
        _layer_status_int("5")


def test_adapt_set_layer_readback():
    from nx_mcp.contracts import SetLayerResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_set_layer",
        {"body_id": "BODY_1", "layer": 10},
        {
            "ok": True,
            "layer": 10,
            "mode": "body",
            "count": 1,
            "target_layer_status": 4,
            "target_layer_status_name": "hidden",
            "note": "layer 10 is hidden - bodies moved but INVISIBLE;"
                    " nx_set_layer_status 10 selectable to show them",
            "targets": [
                {"body_id": "BODY_1", "name": "Block", "tag": 100,
                 "before": 1, "after": 10, "changed": True},
            ],
        },
    )
    assert adapted["status"] == "success"
    assert adapted["layer"] == 10
    assert adapted["mode"] == "body"
    assert adapted["count"] == 1
    assert adapted["target_layer_status"] == 4
    assert "INVISIBLE" in adapted["note"]
    assert adapted["targets"][0]["changed"] is True
    assert adapted["targets"][0]["after"] == 10
    # the adapted dict must satisfy the MCP result contract exactly
    SetLayerResult(**adapted)

    adapted2 = _adapt(
        "nx_set_layer",
        {"body_id": "all", "layer": 101},
        {
            "ok": True,
            "layer": 101,
            "mode": "all",
            "count": 2,
            "target_layer_status": 2,
            "target_layer_status_name": "selectable",
            "note": "",
            "targets": [
                {"body_id": "", "name": "STOCK", "tag": 300,
                 "before": 1, "after": 101, "changed": True},
                {"body_id": "BODY_1", "name": "Block", "tag": 100,
                 "before": 1, "after": 101, "changed": True},
            ],
        },
    )
    assert adapted2["mode"] == "all"
    assert adapted2["note"] == ""
    SetLayerResult(**adapted2)


def test_adapt_list_layers_rows():
    from nx_mcp.contracts import ListLayersResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_layers",
        {},
        {
            "ok": True,
            "work_layer": 1,
            "row_count": 2,
            "rows": [
                {"layer": 1, "status": 2, "status_name": "selectable",
                 "count": 1,
                 "bodies": [{"body_id": "BODY_1", "name": "Block", "tag": 100}]},
                {"layer": 101, "status": 4, "status_name": "hidden",
                 "count": 1,
                 "bodies": [{"body_id": "", "name": "STOCK", "tag": 300}]},
            ],
        },
    )
    assert adapted["status"] == "success"
    assert adapted["work_layer"] == 1
    assert adapted["row_count"] == 2
    assert adapted["rows"][1]["status_name"] == "hidden"
    assert adapted["rows"][0]["bodies"][0]["body_id"] == "BODY_1"
    ListLayersResult(**adapted)


def test_adapt_set_layer_status_readback():
    from nx_mcp.contracts import SetLayerStatusResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_set_layer_status",
        {"layer": 101, "status": 4},
        {
            "ok": True,
            "layer": 101,
            "layer_status": 4,
            "layer_status_name": "hidden",
            "before": 2,
            "work_layer": 1,
            "message": "layer 101 -> hidden",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["layer_status"] == 4
    assert adapted["layer_status_name"] == "hidden"
    assert adapted["before"] == 2
    assert adapted["work_layer"] == 1
    SetLayerStatusResult(**adapted)


# ---- datum plane (基准面：装夹/对刀基准) --------------------------------------


def test_datum_plane_wire_format_axis():
    # offset=0 stays off the wire (loader default), flip=1 appends
    assert (
        _command("nx_create_datum_plane", {"plane": "XY"})
        == "nx_create_datum_plane XY"
    )
    assert (
        _command("nx_create_datum_plane", {"plane": "XZ", "offset": 10.0})
        == "nx_create_datum_plane XZ offset=10"
    )
    assert (
        _command(
            "nx_create_datum_plane",
            {"plane": "YZ", "offset": -5.5, "flip": True},
        )
        == "nx_create_datum_plane YZ offset=-5.5 flip=1"
    )


def test_datum_plane_wire_format_point_normal():
    cmd = _command(
        "nx_create_datum_plane",
        {
            "plane": "pn",
            "origin": {"x": 10.0, "y": 20.0, "z": 30.0},
            "normal": {"x": 0.0, "y": 0.0, "z": 1.0},
        },
    )
    assert cmd == "nx_create_datum_plane pn 10 20 30 0 0 1"


def test_datum_plane_adapt_readback():
    from nx_mcp.contracts import DatumPlaneResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_create_datum_plane",
        {"plane": "XY", "offset": 10.0},
        {
            "ok": True,
            "plane_id": "PLANE_1",
            "name": "PLANE_1",
            "tag": 500,
            "mode": "xy",
            "origin": [0.0, 0.0, 10.0],
            "normal": [0.0, 0.0, 1.0],
            "message": "datum plane PLANE_1 created",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["plane_id"] == "PLANE_1"
    assert adapted["origin"] == [0.0, 0.0, 10.0]
    assert adapted["normal"] == [0.0, 0.0, 1.0]
    DatumPlaneResult(**adapted)


# ---- datum axis (基准轴：找正/装夹基准) --------------------------------------


def test_datum_axis_wire_format():
    assert (
        _command(
            "nx_create_datum_axis",
            {"mode": "p2", "point1": {"x": 0.0, "y": 0.0, "z": 0.0},
             "point2": {"x": 0.0, "y": 0.0, "z": 50.0}},
        )
        == "nx_create_datum_axis p2 0 0 0 0 0 50"
    )
    assert (
        _command(
            "nx_create_datum_axis",
            {"mode": "od", "origin": {"x": 10.0, "y": 0.0, "z": 0.0},
             "direction": {"x": 1.0, "y": 1.0, "z": 1.0}},
        )
        == "nx_create_datum_axis od 10 0 0 1 1 1"
    )


def test_datum_axis_adapt_readback():
    from nx_mcp.contracts import DatumAxisResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_create_datum_axis",
        {"mode": "p2", "point1": {"x": 0, "y": 0, "z": 0},
         "point2": {"x": 0, "y": 0, "z": 50}},
        {
            "ok": True,
            "axis_id": "AXIS_1",
            "name": "AXIS_1",
            "tag": 600,
            "mode": "p2",
            "origin": [0.0, 0.0, 0.0],
            "direction": [0.0, 0.0, 1.0],
            "message": "datum axis AXIS_1 created",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["axis_id"] == "AXIS_1"
    assert adapted["direction"] == [0.0, 0.0, 1.0]
    DatumAxisResult(**adapted)


# ---- sketch on / mirror about a registered datum plane (PLANE_<n>) ----------


def test_create_sketch_wire_format_planes():
    assert _command("nx_create_sketch", {}) == "nx_create_sketch XY"
    assert _command("nx_create_sketch", {"plane": "XZ"}) == "nx_create_sketch XZ"
    # datum-plane sketch: plane id passed through verbatim (validated upstream)
    assert (
        _command("nx_create_sketch", {"plane": "PLANE_12"})
        == "nx_create_sketch PLANE_12"
    )


def test_mirror_wire_format_planes():
    assert (
        _command("nx_mirror", {"body_id": "BODY_1", "plane": "XZ", "offset": 5.0})
        == "nx_mirror BODY_1 XZ 5"
    )
    # mirror about a registered datum plane; offset=0 stays on the wire
    # because the loader cannot distinguish "omitted" from "0"
    assert (
        _command("nx_mirror", {"body_id": "BODY_1", "plane": "PLANE_3"})
        == "nx_mirror BODY_1 PLANE_3 0"
    )
    assert (
        _command("nx_mirror", {"body_id": "BODY_1", "plane": "PLANE_3", "offset": -2.5})
        == "nx_mirror BODY_1 PLANE_3 -2.5"
    )


def test_trim_split_wire_format():
    # dir/keep_tool only ride the wire when non-default (mirror offset style)
    assert (
        _command("nx_trim_body", {"body_id": "BODY_1", "tool": "PLANE_3", "dir": False})
        == "nx_trim_body BODY_1 PLANE_3"
    )
    assert (
        _command("nx_trim_body", {"body_id": "BODY_1", "tool": "PLANE_3", "dir": True})
        == "nx_trim_body BODY_1 PLANE_3 dir=1"
    )
    assert (
        _command("nx_trim_body", {"body_id": "BODY_2", "tool": "PLANE_5", "dir": False})
        == "nx_trim_body BODY_2 PLANE_5"
    )
    assert (
        _command("nx_split_body", {"body_id": "BODY_1", "tool": "PLANE_3"})
        == "nx_split_body BODY_1 PLANE_3"
    )


# ---- work coordinate system (工作坐标系：工序坐标系/对刀点) -------------------


def test_get_wcs_wire_format():
    assert _command("nx_get_wcs", {}) == "nx_get_wcs"


def test_set_wcs_wire_format_all_modes():
    o = {"x": 10.0, "y": 5.0, "z": 20.0}
    assert _command("nx_set_wcs", {"mode": "reset"}) == "nx_set_wcs reset"
    assert (
        _command("nx_set_wcs", {"mode": "o", "origin": o})
        == "nx_set_wcs o 10 5 20"
    )
    assert (
        _command("nx_set_wcs", {"mode": "om", "origin": o, "matrix": {
            "xx": 1, "xy": 0, "xz": 0, "yx": 0, "yy": 1, "yz": 0,
            "zx": 0, "zy": 0, "zz": 1}})
        == "nx_set_wcs om 10 5 20 1 0 0 0 1 0 0 0 1"
    )
    assert (
        _command("nx_set_wcs", {"mode": "oz", "origin": o,
                                "zaxis": {"x": 1.0, "y": 1.0, "z": 0.0}})
        == "nx_set_wcs oz 10 5 20 1 1 0"
    )
    assert (
        _command("nx_set_wcs", {"mode": "plane", "plane_id": "PLANE_3"})
        == "nx_set_wcs plane PLANE_3"
    )
    assert (
        _command("nx_set_wcs", {"mode": "axis", "axis_id": "AXIS_2",
                                "origin": o})
        == "nx_set_wcs axis AXIS_2 10 5 20"
    )


def test_map_point_wire_format():
    assert (
        _command("nx_map_point",
                 {"mode": "a2w", "point": {"x": 1.5, "y": -2.0, "z": 3.25}})
        == "nx_map_point a2w 1.5 -2 3.25"
    )


def test_wcs_adapt_readback():
    from nx_mcp.contracts import MapPointResult, WcsFrameResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_get_wcs",
        {},
        {
            "ok": True,
            "origin": [10.0, 5.0, 20.0],
            "x_axis": [1.0, 0.0, 0.0],
            "y_axis": [0.0, 1.0, 0.0],
            "z_axis": [0.0, 0.0, 1.0],
            "visible": True,
            "message": "WCS origin=(10,5,20)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["mode"] == "get"
    assert adapted["z_axis"] == [0.0, 0.0, 1.0]
    assert adapted["visible"] is True
    WcsFrameResult(**adapted)

    adapted = _adapt(
        "nx_set_wcs",
        {"mode": "oz", "origin": {"x": 10, "y": 5, "z": 20},
         "zaxis": {"x": 1, "y": 1, "z": 0}},
        {
            "ok": True,
            "mode": "oz",
            "origin": [10.0, 5.0, 20.0],
            "x_axis": [0.7071067811865476, -0.7071067811865476, 0.0],
            "y_axis": [0.0, 0.0, 1.0],
            "z_axis": [0.7071067811865476, 0.7071067811865476, 0.0],
            "visible": True,
            "message": "WCS set (oz)",
        },
    )
    assert adapted["mode"] == "oz"
    WcsFrameResult(**adapted)

    adapted = _adapt(
        "nx_map_point",
        {"mode": "a2w", "point": {"x": 10, "y": 5, "z": 20}},
        {
            "ok": True,
            "mode": "a2w",
            "abs": [10.0, 5.0, 20.0],
            "wcs": [0.0, 0.0, 0.0],
            "message": "map_point a2w",
        },
    )
    assert adapted["abs"] == [10.0, 5.0, 20.0]
    assert adapted["wcs"] == [0.0, 0.0, 0.0]
    MapPointResult(**adapted)


# ---- child-part attributes (BOM/明细表数据上游) --------------------------------


def test_component_attr_wire_format():
    assert (
        _command(
            "nx_set_component_attribute",
            {"component": "CLAMP_A", "name": "材料", "value": "45钢"},
        )
        == "nx_set_component_attribute CLAMP_A 材料 45钢"
    )
    # multi-space values ride the wire as tokens and re-join loader-side
    assert (
        _command(
            "nx_set_component_attribute",
            {"component": "PLATE", "name": "note", "value": "a b c"},
        )
        == "nx_set_component_attribute PLATE note a b c"
    )
    # save flag must be the LAST token (loader strips it from the tail)
    assert (
        _command(
            "nx_set_component_attribute",
            {"component": "PLATE", "name": "图号", "value": "X-100", "save": True},
        )
        == "nx_set_component_attribute PLATE 图号 X-100 save=1"
    )


def test_component_attr_adapt_readback():
    from nx_mcp.contracts import ComponentAttrResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_set_component_attribute",
        {"component": "CLAMP_A", "name": "材料", "value": "45钢", "save": True},
        {
            "ok": True,
            "component": "CLAMP_A",
            "part": "C:/w/clamp_a.prt",
            "name": "材料",
            "value": "45钢",
            "saved": True,
            "message": "set 材料 = 45钢 on CLAMP_A (part saved)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["saved"] is True
    ComponentAttrResult(**adapted)


def test_move_component_wire_format():
    assert (
        _command(
            "nx_move_component",
            {"component": "CLAMP_A", "dx": 10.0, "dy": -5.0, "dz": 2.5},
        )
        == "nx_move_component CLAMP_A 10 -5 2.5"
    )
    assert (
        _command(
            "nx_move_component",
            {"component": "PLATE", "dx": 0.0, "dy": 0.0, "dz": 0.0,
             "rot": {"xx": 1, "xy": 0, "xz": 0, "yx": 0, "yy": 1, "yz": 0,
                     "zx": 0, "zy": 0, "zz": 1},
             "save": True},
        )
        == "nx_move_component PLATE 0 0 0 rot=1,0,0,0,1,0,0,0,1 save=1"
    )


def test_move_component_adapt_readback():
    from nx_mcp.contracts import ComponentMoveResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_move_component",
        {"component": "CLAMP_A", "dx": 10.0, "dy": 0.0, "dz": 0.0},
        {
            "ok": True,
            "component": "CLAMP_A",
            "translation": [10.0, 0.0, 0.0],
            "rotated": False,
            "origin": [10.0, 0.0, 0.0],
            "orientation": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
            "saved": False,
            "message": "moved CLAMP_A by (10,0,0)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["origin"] == [10.0, 0.0, 0.0]
    ComponentMoveResult(**adapted)


# ---- sheet curves + annotation closed loop (图纸曲线/标注闭环) -----------------


def test_draw_line_arc_wire_format():
    assert (
        _command("nx_draw_line", {"x1": 10.0, "y1": 5.0, "x2": 110.0, "y2": 5.0})
        == "nx_draw_line 10 5 110 5"
    )
    assert (
        _command("nx_draw_arc", {"cx": 50.0, "cy": 60.0, "radius": 8.0,
                                 "start_deg": 0.0, "end_deg": 360.0})
        == "nx_draw_arc 50 60 8 0 360"
    )
    assert (
        _command("nx_delete_drawing_object", {"tag": 1234})
        == "nx_delete_drawing_object 1234"
    )
    assert (
        _command("nx_move_annotation", {"tag": 567, "x": 100.5, "y": 20.0})
        == "nx_move_annotation 567 100.5 20"
    )
    assert _command("nx_read_annotations", {}) == "nx_read_annotations"
    assert _command("nx_read_view_borders", {}) == "nx_read_view_borders"


def test_sheet_curve_adapt_readback():
    from nx_mcp.contracts import (
        AnnotationListResult,
        CurveResult,
        FeatureExpListResult,
        FeatureExpSetResult,
        MoveAnnotationResult,
        MoveViewResult,
        ViewBordersResult,
    )
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_draw_line",
        {"x1": 10, "y1": 5, "x2": 110, "y2": 5},
        {"ok": True, "tag": 1234, "message": "sheet line"},
    )
    assert adapted["tag"] == 1234
    CurveResult(**adapted)

    adapted = _adapt(
        "nx_read_annotations",
        {},
        {
            "ok": True,
            "count": 1,
            "annotations": [{
                "tag": 567, "type": "dimension", "subtype": 3,
                "text": "45", "origin": [100.0, 20.0],
                "box": {"x": 95.0, "y": 18.0, "w": 10.0, "h": 4.0},
            }],
            "result": "found 1",
        },
    )
    assert adapted["annotations"][0]["box"]["w"] == 10.0
    AnnotationListResult(**adapted)

    adapted = _adapt(
        "nx_read_view_borders",
        {},
        {
            "ok": True, "sheet_length": 420.0, "sheet_height": 297.0,
            "count": 1,
            "views": [{"journal_id": "VIEW1", "name": "TOP@1",
                       "borders": [100.0, 150.0, 200.0, 250.0]}],
            "result": "sheet A3 1 view(s)",
        },
    )
    assert adapted["sheet_length"] == 420.0
    ViewBordersResult(**adapted)

    adapted = _adapt(
        "nx_move_annotation",
        {"tag": 567, "x": 100, "y": 20},
        {"ok": True, "tag": 567, "before": [90.0, 15.0],
         "origin": [100.0, 20.0], "message": "moved"},
    )
    assert adapted["before"] == [90.0, 15.0]
    MoveAnnotationResult(**adapted)


def test_move_view_wire_and_adapt():
    # 2026-11-14 第二十五班: view moved so its border CENTRE lands on the
    # request point (layout-repair loop actuator for views).
    from nx_mcp.contracts import MoveViewResult
    from nx_mcp.loader_bridge import _adapt
    assert (
        _command("nx_move_view", {"view_id": "ORTHO@2", "x": 200.0, "y": 80.0})
        == "nx_move_view ORTHO@2 200 80"
    )
    assert (
        _command("nx_move_view", {"view_id": "1", "x": 124.74, "y": 60})
        == "nx_move_view 1 124.74 60"
    )
    adapted = _adapt(
        "nx_move_view",
        {"view_id": "1", "x": 200, "y": 80},
        {"ok": True, "moved": True, "before": [124.74, 60.0],
         "after": [200.0, 80.0],
         "border_after": [186.15, 66.15, 213.85, 93.85],
         "result": "view moved to (200,80)"},
    )
    assert adapted["moved"] is True
    assert adapted["after"] == [200.0, 80.0]
    assert adapted["border_after"] == [186.15, 66.15, 213.85, 93.85]
    MoveViewResult(**adapted)
    # no-op response (already at target) adapts too
    adapted2 = _adapt(
        "nx_move_view",
        {"view_id": "1", "x": 200, "y": 80},
        {"ok": True, "moved": False, "before": [200.0, 80.0],
         "after": [200.0, 80.0],
         "result": "view already at (200,80)"},
    )
    assert adapted2["moved"] is False
    MoveViewResult(**adapted2)

# ---- assembly constraints (装配约束, 2026-11-11 第十五班) ---------------------


def test_constraint_wire_format():
    assert (
        _command("nx_list_component_faces", {"component": "CLAMP_A"})
        == "nx_list_component_faces CLAMP_A"
    )
    assert (
        _command("nx_list_component_edges", {"component": "CLAMP_A"})
        == "nx_list_component_edges CLAMP_A"
    )
    assert (
        _command(
            "nx_create_constraint",
            {"type": "touch", "ref1": "CLAMP_A:f3", "ref2": "PLATE:f0"},
        )
        == "nx_create_constraint touch CLAMP_A:f3 PLATE:f0"
    )
    # edge refs (:e<i>) - the GUI-equivalent concentric route
    assert (
        _command(
            "nx_create_constraint",
            {"type": "concentric", "ref1": "PIN:e0", "ref2": "PLATE:e5"},
        )
        == "nx_create_constraint concentric PIN:e0 PLATE:e5"
    )
    assert (
        _command(
            "nx_create_constraint",
            {"type": "distance", "ref1": "PLATE:f2", "ref2": "PLANE_1",
             "offset": 12.5, "save": True},
        )
        == "nx_create_constraint distance PLATE:f2 PLANE_1 offset=12.5 save=1"
    )
    assert (
        _command("nx_create_constraint", {"type": "fix", "ref1": "BASE"})
        == "nx_create_constraint fix BASE"
    )
    assert _command("nx_list_constraints", {}) == "nx_list_constraints"
    assert (
        _command("nx_delete_constraint", {"constraint": "c1"})
        == "nx_delete_constraint c1"
    )
    assert (
        _command(
            "nx_delete_constraint",
            {"constraint": "CONSTRAINT_2", "save": True},
        )
        == "nx_delete_constraint CONSTRAINT_2 save=1"
    )


def test_constraint_adapt_readback():
    from nx_mcp.contracts import (
        ComponentFaceListResult,
        ConstraintListResult,
        ConstraintResult,
    )
    from nx_mcp.loader_bridge import _adapt

    faces = _adapt(
        "nx_list_component_faces",
        {"component": "CLAMP_A"},
        {
            "ok": True,
            "component": "CLAMP_A",
            "part": "C:/w/clamp_a.prt",
            "face_count": 1,
            "address_syntax": "CLAMP_A:f<i>",
            "faces": [
                {
                    "index": 0,
                    "tag": 123,
                    "face_type": "Planar",
                    "uf_type": 18,
                    "point": [0.0, 0.0, 10.0],
                    "dir": [0.0, 0.0, 1.0],
                    "adjacent_edges": 4,
                }
            ],
            "message": "listed 1 face(s)",
        },
    )
    assert faces["status"] == "success"
    assert faces["faces"][0]["uf_type"] == 18
    ComponentFaceListResult(**faces)

    created = _adapt(
        "nx_create_constraint",
        {"type": "touch", "ref1": "CLAMP_A:f3", "ref2": "PLATE:f0"},
        {
            "ok": True,
            "constraint": "CONSTRAINT_1",
            "type": "touch",
            "status": "Solved",
            "references": [{"movable": "CLAMP_A", "geometry": "face(Planar)@456"}],
            "origins_before": [{"component": "CLAMP_A", "origin": [0.0, 0.0, 10.0]}],
            "origins_after": [{"component": "CLAMP_A", "origin": [0.0, 0.0, 0.0]}],
            "saved": False,
            "message": "constraint touch solved (2 references)",
        },
    )
    assert created["status"] == "success"
    # the loader's solver verdict arrives as "status"; the model's "status"
    # slot is the protocol success marker, so the verdict is renamed
    assert created["solver_status"] == "Solved"
    assert created["references"][0]["movable"] == "CLAMP_A"
    ConstraintResult(**created)

    listed = _adapt(
        "nx_list_constraints",
        {},
        {
            "ok": True,
            "count": 2,
            "constraints": [
                {
                    "index": "c0",
                    "jid": "CONSTRAINT_1",
                    "type": "Fix",
                    "status": "Solved",
                    "references": [{"movable": "BASE", "geometry": "BASE"}],
                },
                {
                    "index": "c1",
                    "jid": "CONSTRAINT_2",
                    "type": "Distance",
                    "status": "Solved",
                    "offset": 12.5,
                    "references": [],
                },
            ],
            "message": "ok",
        },
    )
    assert listed["count"] == 2
    assert listed["constraints"][1]["offset"] == 12.5
    ConstraintListResult(**listed)

    # a non-numeric right-hand side (part expression name) surfaces as text
    listed2 = _adapt(
        "nx_list_constraints",
        {},
        {
            "ok": True,
            "count": 1,
            "constraints": [
                {
                    "index": "c0",
                    "jid": "CONSTRAINT_2",
                    "type": "Distance",
                    "status": "Solved",
                    "offset_expr": "P5",
                    "references": [],
                }
            ],
            "message": "ok",
        },
    )
    assert listed2["constraints"][0]["offset_expr"] == "P5"
    ConstraintListResult(**listed2)


def test_component_edges_adapt_readback():
    from nx_mcp.contracts import ComponentEdgeListResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_component_edges",
        {"component": "PIN"},
        {
            "ok": True,
            "component": "PIN",
            "part": "C:/w/pin.prt",
            "edge_count": 2,
            "address_syntax": "PIN:e<i>",
            "edges": [
                {"index": 0, "edge_type": "Circle", "v1": [10.0, 0.0, 0.0],
                 "v2": [10.0, 0.0, 0.0], "length": 62.83,
                 "arc": {"center": [0.0, 0.0, 0.0], "radius": 10.0}},
                {"index": 1, "edge_type": "Linear", "v1": [0.0, 0.0, 0.0],
                 "v2": [1.0, 0.0, 0.0], "length": 1.0, "arc": None},
            ],
            "message": "listed 2 edge(s)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["edges"][0]["arc"]["radius"] == 10.0
    ComponentEdgeListResult(**adapted)


# ---- slot / groove / sweep / loft (键槽/退刀槽/扫掠/放样) ----------------------


def _slot_params(**over):
    p = {
        "face": "PLANE_1",
        "location": {"x": 0.0, "y": 20.0, "z": 30.0},
        "tool_axis": {"x": 0.0, "y": -1.0, "z": 0.0},
        "direction": {"x": 0.0, "y": 0.0, "z": 1.0},
        "width": 8.0,
        "depth": 4.0,
        "length": 30.0,
    }
    p.update(over)
    return p


def test_create_slot_wire_format_rect():
    assert _command("nx_create_slot", _slot_params()) == (
        "nx_create_slot PLANE_1 0 20 30 0 -1 0 0 0 1 8 4 30"
    )


def test_create_slot_wire_format_ball_and_body():
    cmd = _command(
        "nx_create_slot",
        _slot_params(
            face="BODY_1:f3", type="ball", body="BODY_2",
            location={"x": 1.5, "y": 20.0, "z": 30.0},
        ),
    )
    assert cmd == "nx_create_slot BODY_1:f3 1.5 20 30 0 -1 0 0 0 1 8 4 30 type=ball body=BODY_2"


def test_create_slot_wire_format_rect_is_default():
    # type=rect must NOT ride the wire (default on the loader side)
    cmd = _command("nx_create_slot", _slot_params(type="rect"))
    assert cmd == "nx_create_slot PLANE_1 0 20 30 0 -1 0 0 0 1 8 4 30"


def test_feature_exps_wire_format():
    assert _command("nx_list_feature_exps", {"feature": "43798"}) == (
        "nx_list_feature_exps 43798"
    )
    assert _command("nx_list_feature_exps", {"feature": "SLOT(1)"}) == (
        "nx_list_feature_exps SLOT(1)"
    )
    assert _command(
        "nx_set_feature_exp", {"exp_name": " p2 ", "value": 46.0}
    ) == "nx_set_feature_exp p2 46"


def test_create_hole_table_wire_format():
    assert _command("nx_create_hole_table", {"view": "Top@1", "x": 90.0, "y": 30.0}) == (
        "nx_create_hole_table Top@1 90 30"
    )


def test_create_hole_table_wire_format_origin():
    # 2026-11-13 第二十一班: origin= ordinate datum (model coordinates)
    assert _command(
        "nx_create_hole_table",
        {"view": "Top@1", "x": 60.0, "y": 30.0,
         "origin_x": 30.0, "origin_y": 20.0, "origin_z": 0.0},
    ) == "nx_create_hole_table Top@1 60 30 origin=30,20,0"
    assert _command(
        "nx_create_hole_table",
        {"view": "Top@1", "x": 60.0, "y": 30.0,
         "origin_x": None, "origin_y": None, "origin_z": None},
    ) == "nx_create_hole_table Top@1 60 30"


def test_draw_thread_wire_format():
    assert _command(
        "nx_draw_thread",
        {"view": "Top@1", "major": 10.0, "minor": 8.376, "len": 30.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
         "internal": False, "gap": "ne", "chamfer": 0.0},
    ) == "nx_draw_thread Top@1 major=10 minor=8.376 len=30 from=0,0,80"
    assert _command(
        "nx_draw_thread",
        {"view": "Front@2", "major": 10.0, "minor": 8.5, "len": 25.0,
         "from_x": 1.0, "from_y": 2.0, "from_z": 3.0,
         "internal": True, "gap": "nw", "chamfer": 1.5},
    ) == ("nx_draw_thread Front@2 major=10 minor=8.5 len=25 from=1,2,3"
          " internal gap=nw chamfer=1.5")


def test_draw_thread_wire_format_blind_label():
    # 2026-11-13 第二十二班: blind= 盲孔内螺纹 + label= 规格标注
    assert _command(
        "nx_draw_thread",
        {"view": "SEC_A@3", "major": 10.0, "minor": 8.5, "len": 14.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 30.0,
         "internal": True, "gap": "ne", "chamfer": 0.0,
         "blind": True, "drill": 25.0,
         "label": None, "lx": None, "ly": None, "lfont": None},
    ) == ("nx_draw_thread SEC_A@3 major=10 minor=8.5 len=14 from=0,0,30"
          " internal blind=1 drill=25")
    assert _command(
        "nx_draw_thread",
        {"view": "SEC_A@3", "major": 10.0, "minor": 8.5, "len": 14.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 30.0,
         "internal": True, "gap": "ne", "chamfer": 0.0,
         "blind": True, "drill": None,
         "label": "M10x1.5-6H", "lx": 60.0, "ly": 40.0,
         "lfont": "chinesef"},
    ) == ("nx_draw_thread SEC_A@3 major=10 minor=8.5 len=14 from=0,0,30"
          " internal blind=1 label=M10x1.5-6H lx=60 ly=40 lfont=chinesef")


def test_draw_thread_wire_format_taper():
    # 2026-11-13 第二十三班: taper= 锥管螺纹 R/Rc（GB/T 4459.1 锥画法）
    assert _command(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
         "internal": False, "gap": "ne", "chamfer": 0.0, "taper": 0.0625,
         "blind": False, "drill": None,
         "label": None, "lx": None, "ly": None, "lfont": None},
    ) == ("nx_draw_thread ORTHO@2 major=10 minor=8.5 len=24 from=0,0,80"
          " taper=0.0625")


def test_adapt_draw_thread():
    from nx_mcp.contracts import DrawThreadResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0},
        {
            "ok": True,
            "scale": 1.0,
            "mapping": "Anchor|M",
            "internal": False,
            "match_dia": 10.0,
            "tags": [44397, 44398, 44399],
            "kind": "side",
            "start": [124.74, -10.0],
            "end": [124.74, 20.0],
            "result": "thread representation (side view) drawn on ORTHO@2",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["kind"] == "side"
    assert adapted["mapping"] == "Anchor|M"
    assert adapted["tags"] == [44397, 44398, 44399]
    assert adapted["taper"] is None
    DrawThreadResult(**adapted)


def test_adapt_draw_thread_taper():
    # 2026-11-13 第二十三班: taper 回显（side 站点直径）
    from nx_mcp.contracts import DrawThreadResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "taper": 0.0625},
        {
            "ok": True,
            "scale": 1.0,
            "mapping": "Anchor|M",
            "internal": False,
            "match_dia": 10.0,
            "tags": [44397, 44398, 44399],
            "kind": "side",
            "start": [124.74, -8.5],
            "end": [124.74, 15.5],
            "taper": 0.0625,
            "od_end": 7.0,
            "md_end": 8.5,
            "result": "thread representation (side view) drawn on ORTHO@2",
        },
    )
    assert adapted["taper"] == 0.0625
    assert adapted["od_end"] == 7.0
    assert adapted["md_end"] == 8.5
    DrawThreadResult(**adapted)


def test_draw_thread_wire_format_llead():
    # 2026-11-13 第二十四班: llead= 规格标注指引线（钉终止线）
    assert _command(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
         "internal": False, "gap": "ne", "chamfer": 0.0, "taper": 0.0625,
         "blind": False, "drill": None,
         "label": "Rc1/2", "lx": 150.0, "ly": 80.0, "lfont": None,
         "llead": True},
    ) == ("nx_draw_thread ORTHO@2 major=10 minor=8.5 len=24 from=0,0,80"
          " taper=0.0625 label=Rc1/2 lx=150 ly=80 llead=1")


def test_adapt_draw_thread_match_route():
    # 2026-11-13 第二十四班: match_route 回显（锥度感知匹配路线指纹）
    from nx_mcp.contracts import DrawThreadResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 13.0, "minor": 11.5, "len": 16.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 40.0, "taper": 0.0625},
        {
            "ok": True,
            "scale": 1.0,
            "mapping": "Anchor|M",
            "internal": False,
            "match_dia": 13.0,
            "match_route": "cone-sil",
            "tags": [44397, 44398, 44399],
            "kind": "side",
            "start": [124.74, -6.5],
            "end": [124.74, 9.5],
            "taper": 0.0625,
            "od_end": 10.5,
            "md_end": 12.0,
            "result": "thread representation (side view) drawn on ORTHO@2",
        },
    )
    assert adapted["match_route"] == "cone-sil"
    assert adapted["leader_mid"] is None
    DrawThreadResult(**adapted)

    # leader_mid 透传（llead= 指引线箭头落点）
    resp = dict(adapted)
    resp["leader_mid"] = [150.0, 70.0]
    adapted3 = _adapt("nx_draw_thread", {}, resp)
    assert adapted3["leader_mid"] == [150.0, 70.0]
    DrawThreadResult(**adapted3)

    # 管道响应缺 match_route（旧 DLL）→ 空串兜底
    adapted2 = _adapt(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0},
        {"ok": True, "scale": 1.0, "mapping": "Anchor|M", "internal": False,
         "match_dia": 10.0, "tags": [1], "kind": "side", "start": [0.0, 0.0],
         "end": [0.0, 24.0], "result": "x"},
    )
    assert adapted2["match_route"] == ""
    DrawThreadResult(**adapted2)


def test_adapt_create_hole_table():
    from nx_mcp.contracts import HoleTableResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_create_hole_table",
        {"view": "Top@1", "x": 90.0, "y": 30.0},
        {
            "ok": True,
            "hole_table_jid": "ENTITY 165 14 1",
            "hole_count": 2,
            "holes": [{"r": 5.0, "cx": 30.0, "cy": 20.0},
                      {"r": 4.0, "cx": -10.0, "cy": 0.0}],
            "result": "hole table created from 2 member curve(s), tables 0->1",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["hole_table_jid"] == "ENTITY 165 14 1"
    assert adapted["holes"][0]["r"] == 5.0
    HoleTableResult(**adapted)


def test_adapt_feature_exps():
    from nx_mcp.contracts import FeatureExpListResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_feature_exps",
        {"feature": "43798"},
        {
            "ok": True,
            "feature_tag": 43798,
            "count": 2,
            "exps": [
                {"tag": 44224, "name": "p2", "rhs": "36", "value": 36,
                 "desc": "Groove Diameter"},
                {"tag": 44230, "name": "p3", "rhs": "3", "value": 3,
                 "desc": "Width"},
            ],
            "result": "listed 2 expression(s)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["count"] == 2
    assert adapted["exps"][0]["desc"] == "Groove Diameter"
    FeatureExpListResult(**adapted)


def test_adapt_set_feature_exp():
    from nx_mcp.contracts import FeatureExpSetResult
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_set_feature_exp",
        {"exp_name": "p2", "value": 46.0},
        {
            "ok": True,
            "exp": "p2",
            "before": 36,
            "after": 46,
            "result": "edited p2=46",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["value_before"] == 36
    assert adapted["value_after"] == 46
    FeatureExpSetResult(**adapted)


def test_create_slot_wire_format_u():
    cmd = _command(
        "nx_create_slot",
        _slot_params(type="u", corner_radius=2.0),
    )
    assert cmd == "nx_create_slot PLANE_1 0 20 30 0 -1 0 0 0 1 8 4 30 type=u cr=2"


def test_create_slot_wire_format_t():
    cmd = _command(
        "nx_create_slot",
        _slot_params(type="t", bottom_width=14.0, bottom_depth=6.5),
    )
    assert cmd == "nx_create_slot PLANE_1 0 20 30 0 -1 0 0 0 1 8 4 30 type=t w2=14 d2=6.5"


def test_create_slot_wire_format_dovetail():
    cmd = _command(
        "nx_create_slot",
        _slot_params(type="dovetail", dovetail_angle=60.0, body="BODY_3"),
    )
    assert cmd == "nx_create_slot PLANE_1 0 20 30 0 -1 0 0 0 1 8 4 30 type=dovetail angle=60 body=BODY_3"


def test_create_sweep_wire_format():
    assert (
        _command(
            "nx_create_sweep",
            {"section_sketch_id": "SKETCH_1", "guide_sketch_id": "SKETCH_2"},
        )
        == "nx_create_sweep SKETCH_1 SKETCH_2"
    )
    assert (
        _command(
            "nx_create_sweep",
            {
                "section_sketch_id": "SKETCH_3",
                "guide_sketch_id": "SKETCH_4",
                "sign": "subtract",
                "target": "BODY_1",
            },
        )
        == "nx_create_sweep SKETCH_3 SKETCH_4 sign=subtract target=BODY_1"
    )


def test_create_loft_wire_format():
    assert (
        _command(
            "nx_create_loft",
            {"sketch_ids": ["SKETCH_1", "SKETCH_2"], "sheet": False, "closed_v": False},
        )
        == "nx_create_loft SKETCH_1 SKETCH_2"
    )
    assert (
        _command(
            "nx_create_loft",
            {"sketch_ids": ["SKETCH_1", "SKETCH_2", "SKETCH_3"], "sheet": True, "closed_v": True},
        )
        == "nx_create_loft SKETCH_1 SKETCH_2 SKETCH_3 sheet=1 closed_v=1"
    )


def test_create_loft_rejects_single_section():
    import pytest

    with pytest.raises(ValueError):
        _command("nx_create_loft", {"sketch_ids": ["SKETCH_1"]})


# ---- revolved/half section + auxiliary view (旋转剖/半剖/辅助视图) ------------


def test_create_revolved_section_wire_format():
    assert _command(
        "nx_create_revolved_section",
        {
            "parent_view_id": "Top@1",
            "rot_x": 176.4, "rot_y": 148.5,
            "leg1_x": 201.4, "leg1_y": 148.5,
            "leg2_x": 176.4, "leg2_y": 173.5,
            "pos_x": 266.4, "pos_y": 208.5,
        },
    ) == "nx_create_revolved_section Top@1 176.4 148.5 201.4 148.5 176.4 173.5 266.4 208.5"


def test_create_revolved_section_wire_format_half_and_name():
    cmd = _command(
        "nx_create_revolved_section",
        {
            "parent_view_id": "Top@1",
            "rot_x": 10.0, "rot_y": 20.0,
            "leg1_x": 30.0, "leg1_y": 20.0,
            "leg2_x": 10.0, "leg2_y": 45.0,
            "pos_x": 120.0, "pos_y": 200.0,
            "section_type": "half",
            "scale": 2.0,
            "view_name": "REVSEC",
        },
    )
    assert cmd == (
        "nx_create_revolved_section Top@1 10 20 30 20 10 45 120 200"
        " type=half scale=2 name=REVSEC"
    )


def test_adapt_create_revolved_section():
    from nx_mcp.loader_bridge import _adapt
    from nx_mcp.contracts import DrawingViewResult

    adapted = _adapt(
        "nx_create_revolved_section",
        {},
        {
            "ok": True,
            "view": "REVSEC",
            "sxline_type": "RevolvedSxline",
            "result": "revolved section created views=2 (sxline RevolvedSxline)",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["view"] == "REVSEC"
    assert adapted["sxline_type"] == "RevolvedSxline"
    DrawingViewResult(**adapted)


def test_create_auxiliary_view_wire_format_face():
    assert _command(
        "nx_create_auxiliary_view",
        {
            "parent_view_id": "Top@1",
            "face_ref": "BODY_1:f4",
            "pos_x": 256.4, "pos_y": 108.5,
        },
    ) == "nx_create_auxiliary_view Top@1 face=BODY_1:f4 256.4 108.5"


def test_create_auxiliary_view_wire_format_hinge_and_options():
    cmd = _command(
        "nx_create_auxiliary_view",
        {
            "parent_view_id": "Top@1",
            "hinge_dx": 1.0, "hinge_dy": 0.0,
            "pos_x": 176.4, "pos_y": 28.5,
            "scale": 1.5, "flip": True, "view_name": "AUXH",
        },
    )
    assert cmd == (
        "nx_create_auxiliary_view Top@1 hinge=1,0 176.4 28.5 scale=1.5 flip=1 name=AUXH"
    )


def test_create_auxiliary_view_requires_hinge_source():
    import pytest

    with pytest.raises(ValueError):
        _command(
            "nx_create_auxiliary_view",
            {"parent_view_id": "Top@1", "pos_x": 1.0, "pos_y": 2.0},
        )


def test_adapt_create_auxiliary_view():
    from nx_mcp.loader_bridge import _adapt
    from nx_mcp.contracts import DrawingViewResult

    adapted = _adapt(
        "nx_create_auxiliary_view",
        {},
        {
            "ok": True,
            "view": "AUX1",
            "result": "auxiliary view created via builder views=2",
        },
    )
    assert adapted["status"] == "success"
    assert adapted["view"] == "AUX1"
    assert adapted["sxline_type"] == ""
    DrawingViewResult(**adapted)


# ---- nx_set_dimension_fit wire (2026-11-14 shift 28) ------------------------
# Edit-side companion of shift 27's create-side fit= tokens.

def test_set_dimension_fit_wire():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "DIM1", "fit_code": "H8"})
    assert cmd == "nx_set_dimension_fit DIM1 H8"


def test_set_dimension_fit_wire_pair_and_show():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "DIM1", "fit_code": "H7/g6",
                    "fit_show": "symbols_tol"})
    assert cmd == "nx_set_dimension_fit DIM1 H7/g6 fitshow=symbols_tol"


def test_set_dimension_fit_wire_default_show_omitted():
    # fitshow defaults to symbols (GB minimum); the token is only sent
    # when the caller picks a non-default style - same convention as the
    # create-side fit tokens.
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "DIM1", "fit_code": "k6",
                    "fit_show": "symbols"})
    assert cmd == "nx_set_dimension_fit DIM1 k6"


def test_adapt_set_dimension_fit():
    # the loader answers OkJson("dimension", jid, ...) like create_dimension;
    # the adapt layer must surface the jid into DimensionResult.dimension
    from nx_mcp.loader_bridge import _adapt
    from nx_mcp.contracts import DimensionResult

    adapted = _adapt(
        "nx_set_dimension_fit",
        {},
        {"ok": True, "dimension": "DIM1",
         "result": "fit set fit=H8 calc=+0.039/0"},
    )
    assert adapted["status"] == "success"
    assert adapted["dimension"] == "DIM1"
    DimensionResult(**adapted)


# ---- nx_set_dimension_fit clear wire (2026-11-15 shift 29) -------------------
# Undo path of the fit tools: revert the limits-and-fits code to a plain
# bilateral two-line tolerance.

def test_set_dimension_fit_wire_clear():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "DIM1", "fit_code": "clear"})
    assert cmd == "nx_set_dimension_fit DIM1 clear"


def test_set_dimension_fit_wire_clear_accepts_fit_prefix():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "DIM1", "fit_code": "CLEAR"})
    assert cmd == "nx_set_dimension_fit DIM1 clear"


def test_set_dimension_fit_wire_clear_with_tol_overrides():
    # upper=/lower= override the deviations NX computed for the fit
    # (default route keeps them).
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "dim:0", "fit_code": "clear",
                    "upper_tol": 0.021, "lower_tol": 0.0})
    assert cmd == "nx_set_dimension_fit dim:0 clear upper=0.021 lower=0"


def test_set_dimension_fit_wire_clear_drops_fitshow():
    # fit_show is meaningless on the clear route - the display style leaves
    # with the fit code, so the token must not be sent even when present.
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "DIM1", "fit_code": "clear",
                    "fit_show": "symbols_tol"})
    assert cmd == "nx_set_dimension_fit DIM1 clear"


# ---- nx_set_dimension_fit batch addressing (2026-11-15 shift 30) ------------
# The token may be a comma-separated address list / dim:a-b range; it is
# space-free, so the wire layer passes it through verbatim - the all-or-
# nothing expansion happens loader-side.

def test_set_dimension_fit_wire_batch_rows():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "dim:0,2,5", "fit_code": "H7"})
    assert cmd == "nx_set_dimension_fit dim:0,2,5 H7"


def test_set_dimension_fit_wire_batch_range_and_clear():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "dim:0-3", "fit_code": "clear",
                    "upper_tol": 0.05, "lower_tol": -0.05})
    assert cmd == "nx_set_dimension_fit dim:0-3 clear upper=0.05 lower=-0.05"


def test_set_dimension_fit_wire_batch_mixed_names():
    cmd = _command("nx_set_dimension_fit",
                   {"dimension_id": "dim:0,CHAMFER_10,AXLE_H7", "fit_code": "clear"})
    assert cmd == "nx_set_dimension_fit dim:0,CHAMFER_10,AXLE_H7 clear"


def test_adapt_set_dimension_fit_batch_echo():
    # the batch response echoes the caller's token (not a jid) in
    # "dimension"; the adapt layer passes it through untouched.
    from nx_mcp.loader_bridge import _adapt
    from nx_mcp.contracts import DimensionResult

    adapted = _adapt(
        "nx_set_dimension_fit",
        {},
        {"ok": True, "dimension": "dim:0,2,5",
         "result": "fit cleared on 3 dimension(s): dim:0: tol=+0.021/0 "
                   "type=BilateralTwoLines [addr=dim:0,2,5]"},
    )
    assert adapted["status"] == "success"
    assert adapted["dimension"] == "dim:0,2,5"
    DimensionResult(**adapted)


def test_adapt_list_dimensions_keeps_structured_rows():
    # shift 29: nx_export_dimension_csv needs the raw pipe rows; the adapt
    # layer must keep them under "dimensions" while the message stays
    # unchanged for nx_list_dimensions.
    from nx_mcp.loader_bridge import _adapt

    row = "ENTITY 26 1 1|MCP_DIMENSION|size=25|tol=0.021/0|LimitsAndFits|fit=H7"
    adapted = _adapt(
        "nx_list_dimensions",
        {},
        {"ok": True, "dimensions": [row], "count": 1,
         "result": "found 1 dimension(s)"},
    )
    assert adapted["status"] == "success"
    assert adapted["dimensions"] == [row]
    assert "MCP_DIMENSION" in adapted["message"]


def test_list_op_faces_command_body_filter():
    # shift 35: op-face inventory - optional body filter, no other tokens
    assert _command("nx_list_op_faces", {}) == "nx_list_op_faces"
    assert (
        _command("nx_list_op_faces", {"body_id": "BODY_2"})
        == "nx_list_op_faces BODY_2"
    )


def test_list_op_faces_adapt_rows():
    from nx_mcp.loader_bridge import _adapt

    resp = _adapt(
        "nx_list_op_faces",
        {"body_id": ""},
        {
            "ok": True,
            "count": 2,
            "bodies_scanned": 2,
            "unregistered": 1,
            "op_values": ["5", "10"],
            "rows": [
                {"body_id": "BODY_1", "face_index": 3, "tag": 11, "op": "5"},
                {"body_id": "BODY_2", "face_index": 0, "tag": 12, "op": "10"},
            ],
            "result": "found 2 op-tagged face(s)",
        },
    )
    assert resp["status"] == "success"
    assert resp["count"] == 2
    assert resp["bodies_scanned"] == 2 and resp["unregistered"] == 1
    assert resp["op_values"] == ["5", "10"]
    assert resp["rows"][0] == {
        "body_id": "BODY_1", "face_index": 3, "tag": 11, "op": "5"}
    assert resp["message"] == "found 2 op-tagged face(s)"


# ---- 模型侧螺纹清单 (nx_list_threads, shift 45) ----------------------------

def test_list_threads_wire_format():
    # read-only scan, no parameters - the loader asks every feature and
    # non-thread features just fail the ask (never an error)
    assert _command("nx_list_threads", {}) == "nx_list_threads"


def test_adapt_list_threads_rows():
    from nx_mcp.loader_bridge import _adapt

    resp = _adapt(
        "nx_list_threads",
        {},
        {
            "ok": True,
            "features_scanned": 5,
            "count": 1,
            "rows": [
                {
                    "feature_name": "THREAD(1)", "feature_tag": 101,
                    "body_id": "BODY_1", "face_index": 3,
                    "cyl_face": 55501, "start_face": 55502,
                    "axis": [0.0, 0.0, 1.0],
                    "internal": 1, "length_flag": 0, "tapered": 0,
                    "num_starts": 2, "include_instances": 0, "rotation": 2,
                    "length": "17.5", "form": "GB193T", "method": "Cut",
                    "callout": "M6_X_1.0", "major_dia": "6.000",
                    "minor_dia": "4.917", "tapped_dia": "4.917",
                    "pitch": "1.00", "angle": "60",
                },
            ],
            "result": "scanned 5 feature(s), found 1 symbolic thread(s)",
        },
    )
    assert resp["status"] == "success"
    assert resp["features_scanned"] == 5 and resp["count"] == 1
    row = resp["rows"][0]
    assert row["body_id"] == "BODY_1" and row["face_index"] == 3
    assert row["internal"] is True and row["tapered"] is False
    assert row["num_starts"] == 2 and row["rotation"] == 2
    assert row["axis"] == [0.0, 0.0, 1.0]
    assert row["callout"] == "M6_X_1.0" and row["form"] == "GB193T"
    assert row["pitch"] == "1.00"
    # a thread on an unregistered host keeps the empty id / -1 index
    legacy = _adapt("nx_list_threads", {},
                    {"ok": True, "features_scanned": 0, "count": 0,
                     "rows": [], "result": "found 0"})
    assert legacy["rows"] == [] and legacy["message"] == "found 0"


def test_sketch_rectangle_corners_convert_to_center_wh():
    # 45 班修复：certified 层 corner1/corner2（对角点）此前被直传，
    # loader 按 cx cy w h 解释——照文档调用的调用方静默画出错位矩形
    # （探针实证 corner (10,-5)-(20,5) 出 20x5 错位矩形）。wire 层做
    # 角点→中心+宽高换算；直连管道的 cx cy w h 格式不受影响。
    assert _command(
        "nx_sketch_rectangle",
        {"sketch_id": "SKETCH_1",
         "corner1": {"x": 10.0, "y": -5.0},
         "corner2": {"x": 20.0, "y": 5.0}},
    ) == "nx_sketch_rectangle SKETCH_1 15 0 10 10"
    # 反对角与任意象限同形（abs 宽高）
    assert _command(
        "nx_sketch_rectangle",
        {"sketch_id": "SKETCH_1",
         "corner1": {"x": 20.0, "y": 5.0},
         "corner2": {"x": 10.0, "y": -5.0}},
    ) == "nx_sketch_rectangle SKETCH_1 15 0 10 10"


# ---- 装配下料数据源 (nx_list_assembly_stock, shift 46) ---------------------

def test_asm_stock_wire_format():
    # read-only scan, no parameters - one row per DISTINCT prototype part,
    # bodies scanned in prototype space (placement-independent)
    assert _command("nx_list_assembly_stock", {}) == "nx_list_assembly_stock"


def test_adapt_asm_stock_rows():
    # 44 班教训：新 C# 命令必须同时登记 _adapt——未登记时响应被裁成
    # {status,message}，rows 静默消失
    from nx_mcp.loader_bridge import _adapt

    resp = _adapt(
        "nx_list_assembly_stock",
        {},
        {
            "ok": True,
            "count": 2,
            "rows": [
                {
                    "part": "C:/w/shaft.prt", "name": "shaft", "qty": 3,
                    "body_count": 1,
                    "bodies": [{
                        "bbox_min": [-15.0, -15.0, -60.0],
                        "bbox_max": [15.0, 15.0, 60.0],
                        "volume_mm3": 169646.0,
                        "cylinders": [{"axis": [0, 0, 1], "point": [0, 0, 0],
                                       "radius": 15.0}],
                    }],
                    "attrs": {"MATERIAL": "45钢", "GB": "GB/T 702"},
                },
                {
                    "part": "C:/w/plate.prt", "name": "plate", "qty": 1,
                    "body_count": 0, "bodies": [], "attrs": {},
                },
            ],
            "result": "planning feed: 2 distinct prototype part(s)",
        },
    )
    assert resp["status"] == "success" and resp["count"] == 2
    r0 = resp["rows"][0]
    assert r0["part"] == "C:/w/shaft.prt" and r0["qty"] == 3
    assert r0["body_count"] == 1
    assert r0["bodies"][0]["bbox_max"] == [15.0, 15.0, 60.0]
    assert r0["bodies"][0]["cylinders"][0]["radius"] == 15.0
    assert r0["attrs"] == {"MATERIAL": "45钢", "GB": "GB/T 702"}
    # 未加载/无实体原型保留行（body_count=0），绝不静默丢
    r1 = resp["rows"][1]
    assert r1["body_count"] == 0 and r1["bodies"] == []
    assert r1["attrs"] == {}
    assert resp["message"] == "planning feed: 2 distinct prototype part(s)"


# ---- 圆柱式直径标注 + 视图直线曲线清单 (shift 52) -----------------------

def test_cylindrical_dimension_wire_baseline():
    cmd = _command(
        "nx_create_cylindrical_dimension",
        {"view_id": "0", "body_id": "1", "face_index": -1,
         "pos_x": 30.0, "pos_y": 20.0},
    )
    assert cmd == (
        "nx_create_cylindrical_dimension 0 1 -1 30 20 0.1 -0.1 MCP_CYLINDRICAL"
    )


def test_cylindrical_dimension_wire_lines_override():
    # lines= 手动素线对（nx_list_view_curves 下标）透传；无 fit 时直接
    # 跟在 name 之后，C# 按前缀扫描选项 token，位置无关。
    cmd = _command(
        "nx_create_cylindrical_dimension",
        {"view_id": "0", "body_id": "1", "face_index": 2,
         "pos_x": 30.0, "pos_y": 20.0, "lines": "2,7"},
    )
    assert cmd.endswith(" MCP_CYLINDRICAL lines=2,7")


def test_cylindrical_dimension_wire_lines_after_fit():
    cmd = _command(
        "nx_create_cylindrical_dimension",
        {"view_id": "0", "body_id": "1", "face_index": 2,
         "pos_x": 30.0, "pos_y": 20.0, "fit_code": "H7", "lines": "2,7"},
    )
    assert cmd.endswith(" fit=H7 lines=2,7")


def test_list_view_curves_wire():
    assert (
        _command("nx_list_view_curves", {"view_id": "3"})
        == "nx_list_view_curves 3"
    )


def test_adapt_list_view_curves_maps_rows():
    from nx_mcp.loader_bridge import _adapt

    adapted = _adapt(
        "nx_list_view_curves",
        {"view_id": "0"},
        {
            "ok": True,
            "view": "VIEW_4",
            "count": 2,
            "lines": [
                {"i": 0, "x1": 10.0, "y1": -15.0, "x2": 70.0, "y2": -15.0,
                 "len": 60.0, "kind": "SilhouetteCurve"},
                {"i": 1, "x1": 10.0, "y1": 15.0, "x2": 70.0, "y2": 15.0,
                 "len": 60.0, "kind": "SilhouetteCurve"},
            ],
            "view_origin": [-26.9, 0.0],
            # loader 裸 JSON 里的排障诊断直方图——不该漏进契约
            "_uf_independent": 43,
            "DraftingCurve": 43,
        },
    )
    assert adapted["status"] == "success"
    assert adapted["view_id"] == "VIEW_4"
    assert adapted["count"] == 2
    assert adapted["lines"][0]["index"] == 0
    assert adapted["lines"][0]["x1"] == 10.0 and adapted["lines"][0]["y1"] == -15.0
    assert adapted["lines"][0]["length"] == 60.0
    assert adapted["lines"][0]["kind"] == "SilhouetteCurve"
    assert adapted["view_origin"] == [-26.9, 0.0]
    assert "_uf_independent" not in adapted and "DraftingCurve" not in adapted
