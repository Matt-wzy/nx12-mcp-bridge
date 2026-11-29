import math
import os
from pathlib import Path
import zipfile

import pytest
from mcp.client import Client

from nx_mcp.certified import CERTIFIED_TOOL_NAMES
from nx_mcp.contracts import NXToolError
from nx_mcp.server import create_server
from nx_mcp.workspace import Workspace

pytestmark = pytest.mark.integration


class StubBridge:
    async def call(self, method: str, params: dict):
        return {
            "connected": True,
            "nx_version": "NX test",
            "bridge_protocol": 1,
            "active_part": None,
        }


class RecordingBridge:
    def __init__(self, response: dict):
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method: str, params: dict):
        self.calls.append((method, params))
        return self.response


@pytest.mark.asyncio
async def test_default_server_lists_only_certified_tools():
    server = create_server(StubBridge())

    async with Client(server) as client:
        response = await client.list_tools()

    assert {tool.name for tool in response.tools} == CERTIFIED_TOOL_NAMES
    # 2026-11: 53 tools + mass-properties = 54. If this trips after adding a
    # tool, update the count (or derive it from the set).
    assert len(response.tools) == len(CERTIFIED_TOOL_NAMES)


@pytest.mark.asyncio
async def test_status_returns_structured_content():
    server = create_server(StubBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_status", {})

    assert result.is_error is False
    assert result.structured_content == {
        "status": "success",
        "connected": True,
        "nx_version": "NX test",
        "bridge_protocol": 1,
        "active_part": None,
    }


@pytest.mark.asyncio
async def test_create_part_resolves_path_inside_workspace(tmp_path: Path):
    bridge = RecordingBridge(
        {
            "part": {"id": "part-1", "kind": "part", "name": "bracket", "part_id": "part-1"},
            "message": "created",
        }
    )
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_part", {"path": "parts/bracket.prt", "units": "mm"}
        )

    assert result.is_error is False
    assert bridge.calls == [
        (
            "nx_create_part",
            {"path": str(tmp_path / "parts" / "bracket.prt"), "units": "mm"},
        )
    ]


@pytest.mark.asyncio
async def test_file_tool_rejects_workspace_escape_before_bridge_call(tmp_path: Path):
    bridge = RecordingBridge({})
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool("nx_open_part", {"path": "../secret.prt"})

    assert result.is_error is True
    assert "NX_PATH_OUTSIDE_WORKSPACE" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_bridge_error_preserves_machine_readable_code():
    class ErrorBridge:
        async def call(self, method: str, params: dict):
            raise NXToolError("NX_NO_WORK_PART", "No work part is open")

    server = create_server(ErrorBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_save_part", {})

    assert result.is_error is True
    assert "NX_NO_WORK_PART" in result.content[0].text


@pytest.mark.asyncio
async def test_certified_tools_publish_strict_input_and_output_schemas():
    server = create_server(StubBridge())

    async with Client(server) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    assert tools["nx_create_part"].input_schema["properties"]["units"]["enum"] == ["mm", "inch"]
    # plane is a validated plain string (principal planes + PLANE_<n> datum
    # ids), not an enum - see _resolve_plane
    assert tools["nx_create_sketch"].input_schema["properties"]["plane"]["type"] == "string"
    assert tools["nx_extrude"].input_schema["properties"]["distance"]["exclusiveMinimum"] == 0
    assert all(tool.output_schema is not None for tool in tools.values())


@pytest.mark.asyncio
async def test_experimental_tools_require_explicit_opt_in_and_keep_journals_disabled():
    server = create_server(StubBridge(), enable_experimental=True)

    async with Client(server) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}

    assert names > CERTIFIED_TOOL_NAMES
    assert "nx_blend" in names
    assert "nx_measure_distance" in names
    assert "nx_run_journal" not in names
    assert "nx_record_start" not in names
    assert "nx_record_stop" not in names


@pytest.mark.asyncio
async def test_journal_tools_require_their_own_explicit_opt_in():
    server = create_server(StubBridge(), enable_experimental=True, enable_journal=True)

    async with Client(server) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}

    assert {"nx_run_journal", "nx_record_start", "nx_record_stop"} <= names


@pytest.mark.asyncio
async def test_experimental_file_tools_still_enforce_workspace_boundary(tmp_path: Path):
    bridge = RecordingBridge({})
    server = create_server(
        bridge,
        Workspace(tmp_path),
        enable_experimental=True,
    )

    async with Client(server) as client:
        result = await client.call_tool("nx_screenshot", {"path": "../screen.png"})

    assert result.is_error is True
    assert "NX_PATH_OUTSIDE_WORKSPACE" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("tool", ["nx_extrude", "nx_sketch_line"])
async def test_nonfinite_values_fail_before_bridge_call(tmp_path, value, tool):
    bridge = RecordingBridge({})
    server = create_server(bridge, Workspace(tmp_path))
    params = {"sketch_id": "unused", "distance": value}
    if tool == "nx_sketch_line":
        params = {"sketch_id": "unused", "start": {"x": value, "y": 0}, "end": {"x": 1, "y": 1}}
    async with Client(server) as client:
        result = await client.call_tool(tool, params)
    assert result.is_error
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_gdt_frame_maps_chinese_characteristic_and_passes_through():
    bridge = RecordingBridge({"status": "success", "message": "created"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_gdt_frame",
            {
                "characteristic": "位置度",
                "tolerance": " 0.05 ",
                "pos_x": 60.0,
                "pos_y": 30.0,
                "datum_primary": "A",
                "datum_secondary": "b",
                "zone_shape": "diameter",
                "material_modifier": "mmc",
            },
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_gdt_frame"
    # 中文特征名归一化为英文枚举名；基准字母大写；tolerance 去空白
    assert params["characteristic"] == "position"
    assert params["tolerance"] == "0.05"
    assert params["datum_primary"] == "A"
    assert params["datum_secondary"] == "B"
    assert params["zone_shape"] == "diameter"
    assert params["material_modifier"] == "mmc"


@pytest.mark.asyncio
async def test_gdt_frame_english_characteristic_passthrough():
    bridge = RecordingBridge({"status": "success", "message": "created"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_gdt_frame",
            {"characteristic": "Circular Runout", "tolerance": "0.03",
             "pos_x": 0.0, "pos_y": 0.0},
        )

    assert result.is_error is False
    _, params = bridge.calls[0]
    assert params["characteristic"] == "circularrunout"


@pytest.mark.asyncio
async def test_weld_symbol_maps_chinese_type_contour_finish():
    bridge = RecordingBridge({"status": "success", "message": "created"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_weld_symbol",
            {
                "weld_type": "角焊缝",
                "weld_size": " 5 ",
                "pos_x": 10.0,
                "pos_y": 20.0,
                "contour": "凹面",
                "finish": "打磨",
            },
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_weld_symbol"
    assert params["weld_type"] == "fillet"
    assert params["weld_size"] == "5"
    assert params["contour"] == "concave"
    assert params["finish"] == "grinding"
    assert params["standard"] == "gb"
    assert params["side"] == "arrow"


@pytest.mark.asyncio
async def test_add_component_passes_child_and_defaults():
    bridge = RecordingBridge(
        {
            "status": "success",
            "component_name": "bolt",
            "journal_id": "jid-1",
            "part_path": "C:/m/bolt.prt",
            "children": 2,
            "message": "component 'bolt' added (children 1 -> 2)",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_add_component", {"child_part": "C:/m/bolt.prt"}
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_add_component"
    assert params["child_part"] == "C:/m/bolt.prt"
    assert params["refset"] == "MODEL"
    assert params["layer"] == 0
    # instance_name defaults to the file name server-side; omitted here
    assert "instance_name" not in params
    assert result.structured_content["component_name"] == "bolt"
    assert result.structured_content["children"] == 2


@pytest.mark.asyncio
async def test_create_stock_passes_mode_and_defaults():
    bridge = RecordingBridge(
        {
            "status": "success",
            "mode": "box",
            "body_id": "BODY_1",
            "feature_tag": 42,
            "stock_volume_mm3": 123456.0,
            "part_volume_mm3": 90000.0,
            "utilization_pct": 72.9,
            "bbox_min": {"x": 0.0, "y": 0.0, "z": 0.0},
            "bbox_max": {"x": 100.0, "y": 60.0, "z": 10.0},
            "message": "stock block 104x64x14 allowance=2 utilization=72.9%",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_create_stock", {"mode": "cyl", "dia": 55.0})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_stock"
    assert params["mode"] == "cyl"
    assert params["dia"] == 55.0
    assert params["allowance"] == 2.0
    # axis defaults to auto -> omitted from the wire params
    assert "axis" not in params
    assert "body_id" not in params
    content = result.structured_content
    assert content["body_id"] == "BODY_1"
    assert content["utilization_pct"] == 72.9
    assert content["bbox_min"] == {"x": 0.0, "y": 0.0, "z": 0.0}


@pytest.mark.asyncio
async def test_create_table_carries_cells_and_echoes_contract():
    bridge = RecordingBridge(
        {
            "status": "success",
            "rows": 2,
            "cols": 3,
            "note_tag": 77,
            "tables_after": 1,
            "cell_echo": "孔号",
            "font": "font=chinesef (id 4) applied",
            "message": "table 2x3 created at (30,200) cells=6 tables 0->1",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_table",
            {
                "pos_x": 30.0,
                "pos_y": 200.0,
                "cells": "NO,DIA,DEPTH|1,8,15",
                "header": True,
                "font": "chinesef",
            },
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_table"
    assert params["cells"] == "NO,DIA,DEPTH|1,8,15"
    assert params["header"] is True
    assert params["font"] == "chinesef"
    # zero-default sizes stay off the wire; the loader applies 20/6
    assert "col_width" not in params
    assert "row_height" not in params
    content = result.structured_content
    assert content["rows"] == 2
    assert content["cols"] == 3
    assert content["cell_echo"] == "孔号"


@pytest.mark.asyncio
async def test_create_table_rejects_cjk_cells_by_default():
    bridge = RecordingBridge({})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_table",
            {"pos_x": 30.0, "pos_y": 200.0, "cells": "孔号,直径|1,8"},
        )

    assert result.is_error is True
    assert "NX_CJK_CELL_TEXT" in result.content[0].text
    # rejection happens before any bridge call
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_create_table_allow_cjk_passes_through():
    bridge = RecordingBridge(
        {
            "status": "success",
            "rows": 1,
            "cols": 2,
            "note_tag": 5,
            "tables_after": 1,
            "cell_echo": "孔号",
            "font": "font=none",
            "message": "created (CJK cells render as boxes in NX12)",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_table",
            {"pos_x": 30.0, "pos_y": 200.0, "cells": "孔号,直径", "allow_cjk": True},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_table"
    assert params["allow_cjk"] is True
    assert params["cells"] == "孔号,直径"


@pytest.mark.asyncio
async def test_export_iges_resolves_path(tmp_path: Path):
    bridge = RecordingBridge(
        {"status": "success", "path": "x.iges", "message": "exported IGES 4321 bytes"}
    )
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool("nx_export_iges", {"path": "out.iges"})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_export_iges"
    assert params["path"] == str(tmp_path / "out.iges")
    assert result.structured_content["path"] == "x.iges"


@pytest.mark.asyncio
async def test_export_image_resolves_path(tmp_path: Path):
    bridge = RecordingBridge(
        {"status": "success", "path": "x.png", "message": "exported 12345 bytes"}
    )
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool("nx_export_image", {"path": "out.png"})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_export_image"
    assert params["path"] == str(tmp_path / "out.png")
    assert params["background"] == "white"
    assert result.structured_content["path"] == "x.png"


@pytest.mark.asyncio
async def test_set_feature_suppressed_roundtrip():
    bridge = RecordingBridge(
        {
            "status": "success",
            "feature_index": 3,
            "feature_name": "拉伸(1)",
            "suppressed_before": False,
            "suppressed_after": True,
            "suppressed_count": 1,
            "message": "feature[3] '拉伸(1)' suppressed 0 -> 1; suppressed total 1/3",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_feature_suppressed", {"feature": "extrude", "suppress": True}
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_set_feature_suppressed"
    assert params == {"feature": "extrude", "suppress": True}
    content = result.structured_content
    assert content["feature_index"] == 3
    assert content["suppressed_after"] is True
    assert content["suppressed_count"] == 1


@pytest.mark.asyncio
async def test_delete_feature_roundtrip():
    bridge = RecordingBridge(
        {
            "status": "success",
            "feature_index": 4,
            "feature_name": "倒斜角(1)",
            "feature_jid": "CHAMFER(1)::8",
            "features_before": 5,
            "features_after": 4,
            "cascade": False,
            "message": "feature[4] '倒斜角(1)' deleted; features 5 -> 4",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_delete_feature", {"feature": "倒斜角"}
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_delete_feature"
    assert params == {"feature": "倒斜角", "cascade": False}
    content = result.structured_content
    assert content["feature_name"] == "倒斜角(1)"
    assert content["feature_jid"] == "CHAMFER(1)::8"
    assert content["features_before"] == 5
    assert content["features_after"] == 4
    assert content["cascade"] is False


@pytest.mark.asyncio
async def test_delete_feature_cascade_optin_passthrough():
    # cascade=True flows to the loader as the cascade=1 tail token and the
    # multi-feature cascade echoes back as cascade=True
    bridge = RecordingBridge(
        {
            "status": "success",
            "feature_index": 3,
            "feature_name": "拉伸(1)",
            "feature_jid": "EXTRUDE(1)",
            "features_before": 8,
            "features_after": 6,
            "cascade": True,
            "message": "feature[3] '拉伸(1)' deleted; features 8 -> 6"
                       " (cascade removed 2)",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_delete_feature", {"feature": "1", "cascade": True})

    assert result.is_error is False
    assert bridge.calls[0] == ("nx_delete_feature",
                               {"feature": "1", "cascade": True})
    content = result.structured_content
    assert content["cascade"] is True
    assert content["features_before"] == 8
    assert content["features_after"] == 6


@pytest.mark.asyncio
async def test_delete_feature_rejected_envelope():
    # the loader-side failure (ambiguous spec, child guard, update refused)
    # surfaces as the standard NX_LOADER_ERROR JSON envelope
    class RejectBridge:
        def __init__(self):
            self.calls: list[tuple[str, dict]] = []

        async def call(self, method: str, params: dict):
            self.calls.append((method, params))
            raise NXToolError(
                "NX_LOADER_ERROR",
                "feature '拉伸(1)' has 2 dependent feature(s): 拉伸(3), "
                "拉伸(4) - deleting it would cascade-remove them and their "
                "geometry; delete the children first, pass cascade=1 to "
                "accept the cascade, or suppress it with "
                "nx_set_feature_suppressed",
            )

    bridge = RejectBridge()
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_delete_feature", {"feature": "1"})

    assert result.is_error is True
    assert "NX_LOADER_ERROR" in result.content[0].text
    assert "dependent feature(s)" in result.content[0].text
    assert "cascade=1" in result.content[0].text
    assert bridge.calls[0] == ("nx_delete_feature",
                               {"feature": "1", "cascade": False})


@pytest.mark.asyncio
async def test_check_interference_roundtrip():
    bridge = RecordingBridge(
        {
            "status": "success",
            "mode": "components",
            "objects_checked": 2,
            "pairs_checked": 1,
            "interference_count": 1,
            "nx_count": 1,
            "items": ["HARD B A depth=10"],
            "set_deleted": True,
            "message": "1 interference pair(s) of 1 checked",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_check_interference",
            {"asm": True, "collection_one": "BODY_1", "zone_mm": 0.0},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_check_interference"
    assert params["asm"] is True
    # empty collections / zero zone / keep_set default stay off the wire
    assert params["collection_one"] == "BODY_1"
    assert params["collection_two"] == ""
    assert params["zone_mm"] == 0.0
    assert params["keep_set"] is False
    content = result.structured_content
    assert content["mode"] == "components"
    assert content["interference_count"] == 1
    assert content["items"] == ["HARD B A depth=10"]
    assert content["set_deleted"] is True


@pytest.mark.asyncio
async def test_save_part_as_resolves_workspace(tmp_path: Path):
    bridge = RecordingBridge(
        {
            "status": "success",
            "saved_path": str(tmp_path / "OP10.prt"),
            "message": "saved as",
        }
    )
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool("nx_save_part_as", {"path": "OP10.prt"})

    assert result.is_error is False
    assert bridge.calls == [("nx_save_part_as", {"path": str(tmp_path / "OP10.prt")})]
    assert result.structured_content["saved_path"] == str(tmp_path / "OP10.prt")


# ---- plane args: principal planes + PLANE_<n> datum ids (2026-11-09) -------


def _obj_bridge_response(kind: str, obj_id: str) -> dict:
    return {
        "status": "success",
        "message": "created",
        "object": {"id": obj_id, "kind": kind, "name": "", "part_id": ""},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "params", "kind", "expected"),
    [
        ("nx_create_sketch", {"plane": "XZ"}, "sketch", "XZ"),
        ("nx_create_sketch", {"plane": " plane_2 "}, "sketch", "PLANE_2"),
        ("nx_mirror", {"body_id": "BODY_1", "plane": "PLANE_7"}, "body", "PLANE_7"),
        ("nx_mirror", {"body_id": "BODY_1", "plane": "yz", "offset": 4.0}, "body", "YZ"),
    ],
)
async def test_plane_args_accept_datum_ids_normalized(tool, params, kind, expected):
    bridge = RecordingBridge(_obj_bridge_response(kind, "obj-1"))
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(tool, params)

    assert result.is_error is False
    method, sent = bridge.calls[0]
    assert method == tool
    assert sent["plane"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "params"),
    [
        ("nx_create_sketch", {"plane": "PLANE_X"}),
        ("nx_create_sketch", {"plane": "plane 1"}),
        ("nx_create_sketch", {"plane": ""}),
        ("nx_mirror", {"body_id": "BODY_1", "plane": "PLANE_"}),
        ("nx_mirror", {"body_id": "BODY_1", "plane": "AB"}),
    ],
)
async def test_plane_args_reject_malformed_ids_before_bridge(tool, params):
    bridge = RecordingBridge({"status": "success", "message": "created"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(tool, params)

    assert result.is_error
    assert "NX_BAD_PLANE_PARAMS" in result.content[0].text
    assert bridge.calls == []


# ---- trim/split body (2026-11-11 第十六班：切料头/拆件) ----------------------


def _trim_bridge_response() -> dict:
    return {
        "status": "success",
        "object": {"id": "BODY_1", "kind": "body", "name": "", "part_id": ""},
        "message": "trimmed BODY_1 with PLANE_1 dir=0",
    }


def _split_bridge_response() -> dict:
    return {
        "status": "success",
        "objects": [
            {"id": "BODY_2", "kind": "body", "name": "", "part_id": ""},
            {"id": "BODY_3", "kind": "body", "name": "", "part_id": ""},
        ],
        "message": "split BODY_1 into 2 bodies",
    }


@pytest.mark.asyncio
async def test_trim_body_normalizes_tool_and_passes_dir():
    bridge = RecordingBridge(_trim_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_trim_body",
            {"body_id": "BODY_1", "tool": " plane_3 ", "dir": True},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_trim_body", {"body_id": "BODY_1", "tool": "PLANE_3", "dir": True})
    ]


@pytest.mark.asyncio
async def test_split_body_maps_object_list():
    bridge = RecordingBridge(_split_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_split_body",
            {"body_id": "BODY_1", "tool": "PLANE_4"},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_split_body", {"body_id": "BODY_1", "tool": "PLANE_4"})
    ]
    ids = [o["id"] for o in result.structured_content["objects"]]
    assert ids == ["BODY_2", "BODY_3"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "params"),
    [
        ("nx_trim_body", {"body_id": "BODY_1", "tool": "PLANE_X"}),
        ("nx_trim_body", {"body_id": "BODY_1", "tool": "XY"}),
        ("nx_trim_body", {"body_id": "BODY_1", "tool": ""}),
        # NX12 UF trim rejects solid tool bodies and UF split runs in carve
        # mode (live 2026-11-11): the Python layer rejects BODY_<n> tools
        # for BOTH commands before the bridge
        ("nx_trim_body", {"body_id": "BODY_1", "tool": "BODY_5"}),
        ("nx_split_body", {"body_id": "BODY_1", "tool": "BODY_5"}),
        ("nx_split_body", {"body_id": "BODY_1", "tool": "SKETCH_1"}),
    ],
)
async def test_trim_split_reject_malformed_tool_before_bridge(tool, params):
    bridge = RecordingBridge(_trim_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(tool, params)

    assert result.is_error
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert bridge.calls == []


# ---- slot types u/t/dovetail (2026-11-12 第十九班) ---------------------------


def _slot_bridge_response() -> dict:
    return {
        "status": "success",
        "object": {"id": "BODY_1", "kind": "body", "name": "", "part_id": ""},
        "message": "slot created on PLANE_1 (u), volume 1000.000->905.061930 mm3",
    }


@pytest.mark.asyncio
async def test_create_slot_u_passes_extras_and_normalizes_type():
    bridge = RecordingBridge(_slot_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_slot",
            {
                "face": "PLANE_1",
                "location": {"x": 0.0, "y": 20.0, "z": 30.0},
                "tool_axis": {"x": 0.0, "y": -1.0, "z": 0.0},
                "direction": {"x": 0.0, "y": 0.0, "z": 1.0},
                "width": 8.0,
                "depth": 4.0,
                "length": 30.0,
                "slot_type": " U ",
                "corner_radius": 2.0,
            },
        )

    assert result.is_error is False
    assert len(bridge.calls) == 1
    method, params = bridge.calls[0]
    assert method == "nx_create_slot"
    assert params["type"] == "u"
    assert params["corner_radius"] == 2.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        # unknown type
        {"slot_type": "oval"},
        # u needs a corner radius
        {"slot_type": "u"},
        {"slot_type": "u", "corner_radius": 0.0},
        # u corner radius must be strictly below width/2 (width=8 -> 4)
        {"slot_type": "u", "corner_radius": 4.0},
        {"slot_type": "u", "corner_radius": 5.0},
        # t needs the bottom slot dims
        {"slot_type": "t"},
        {"slot_type": "t", "bottom_width": 14.0},
        # t bottom must be wider than the neck
        {"slot_type": "t", "bottom_width": 6.0, "bottom_depth": 5.0},
        # dovetail angle range (flank vs face, < 90 strictly)
        {"slot_type": "dovetail", "dovetail_angle": 0.0},
        {"slot_type": "dovetail", "dovetail_angle": 90.0},
        {"slot_type": "dovetail", "dovetail_angle": 180.0},
    ],
)
async def test_create_slot_rejects_bad_type_params_before_bridge(params):
    bridge = RecordingBridge(_slot_bridge_response())
    server = create_server(bridge)

    call_params = {
        "face": "PLANE_1",
        "location": {"x": 0.0, "y": 20.0, "z": 30.0},
        "tool_axis": {"x": 0.0, "y": -1.0, "z": 0.0},
        "direction": {"x": 0.0, "y": 0.0, "z": 1.0},
        "width": 8.0,
        "depth": 4.0,
        "length": 30.0,
    }
    call_params.update(params)

    async with Client(server) as client:
        result = await client.call_tool("nx_create_slot", call_params)

    assert result.is_error
    assert "NX_BAD_SLOT_PARAMS" in result.content[0].text
    assert bridge.calls == []


# ---- hole table (2026-11-12 第二十班 §8 收口) --------------------------------


def _holetable_bridge_response() -> dict:
    return {
        "status": "success",
        "hole_table_jid": "ENTITY 165 14 1",
        "hole_count": 3,
        "holes": [
            {"r": 5.0, "cx": 30.0, "cy": 20.0},
            {"r": 4.0, "cx": -10.0, "cy": 0.0},
            {"r": 3.0, "cx": -40.0, "cy": -20.0},
        ],
        "message": "hole table created from 3 member curve(s), tables 0->1",
    }


@pytest.mark.asyncio
async def test_create_hole_table_passes_view_and_position():
    bridge = RecordingBridge(_holetable_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_hole_table",
            {"view": "Top@1", "x": 90.0, "y": 30.0},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_create_hole_table", {"view": "Top@1", "x": 90.0, "y": 30.0,
                                  "origin_x": None, "origin_y": None,
                                  "origin_z": None})
    ]
    sc = result.structured_content
    assert sc["hole_count"] == 3
    assert sc["holes"][2]["cx"] == -40.0


@pytest.mark.asyncio
async def test_create_hole_table_passes_origin_datum():
    # 2026-11-13 第二十一班: origin= ordinate datum (model coordinates)
    resp = _holetable_bridge_response()
    resp["origin"] = [30.0, 20.0, 0.0]
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_hole_table",
            {"view": "Top@1", "x": 60.0, "y": 30.0,
             "origin_x": 30.0, "origin_y": 20.0, "origin_z": 0.0},
        )

    assert result.is_error is False
    assert bridge.calls[0][1]["origin_x"] == 30.0
    sc = result.structured_content
    assert sc["origin"] == [30.0, 20.0, 0.0]


# ---- thread representation (2026-11-13 第二十一班 §9 J2 落地) ----------------


def _draw_thread_bridge_response() -> dict:
    return {
        "status": "success",
        "kind": "side",
        "internal": False,
        "scale": 1.0,
        "mapping": "Anchor|M",
        "match_dia": 10.0,
        "tags": [44397, 44398, 44399],
        "message": "thread representation (side view) drawn on ORTHO@2",
    }


@pytest.mark.asyncio
async def test_draw_thread_maps_fields():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0},
        )

    assert result.is_error is False
    assert bridge.calls == [(
        "nx_draw_thread",
        {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
         "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "internal": False,
         "gap": "ne", "chamfer": 0.0, "taper": None, "blind": False,
         "drill": None, "label": None, "lx": None, "ly": None,
         "lfont": None, "llead": False},
    )]
    sc = result.structured_content
    assert sc["kind"] == "side"
    assert sc["mapping"] == "Anchor|M"
    assert sc["tags"] == [44397, 44398, 44399]
    assert sc["match_dia"] == 10.0


@pytest.mark.asyncio
async def test_draw_thread_end_kind_and_defaults():
    resp = _draw_thread_bridge_response()
    resp["kind"] = "end"
    resp["tags"] = [44400]
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "Top@1", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "internal": True, "gap": "nw", "chamfer": 1.5},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["internal"] is True
    assert params["gap"] == "nw"
    assert params["chamfer"] == 1.5
    assert result.structured_content["kind"] == "end"


@pytest.mark.asyncio
async def test_draw_thread_rejects_minor_ge_major():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 0.0, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0},
        )

    assert result.is_error
    assert bridge.calls == []


# ---- thread blind + label options (2026-11-13 第二十二班) --------------------


@pytest.mark.asyncio
async def test_draw_thread_blind_label_maps_fields():
    resp = _draw_thread_bridge_response()
    resp.update({
        "internal": True,
        "blind": True,
        "drill": 25.0,
        "note_tag": 44500,
        "note_jid": "NOTE/1",
        "label": "M10x1.5-6H",
        "label_pos": [60.0, 40.0],
        "tags": [44397, 44398, 44399, 44401, 44402, 44403, 44404],
    })
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "SEC_A@3", "major": 10.0, "minor": 8.5, "len": 14.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 30.0, "internal": True,
             "blind": True, "drill": 25.0, "label": "M10x1.5-6H",
             "lx": 60.0, "ly": 40.0},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["blind"] is True
    assert params["drill"] == 25.0
    assert params["label"] == "M10x1.5-6H"
    assert params["lx"] == 60.0 and params["ly"] == 40.0
    assert params["lfont"] is None
    sc = result.structured_content
    assert sc["blind"] is True
    assert sc["drill"] == 25.0
    assert sc["note_tag"] == 44500
    assert sc["note_jid"] == "NOTE/1"
    assert sc["label"] == "M10x1.5-6H"
    assert sc["label_pos"] == [60.0, 40.0]


@pytest.mark.asyncio
async def test_draw_thread_rejects_blind_external():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "blind": True},
        )

    assert result.is_error
    assert "blind=" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_rejects_drill_without_blind():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "drill": 40.0},
        )

    assert result.is_error
    assert "drill=" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_rejects_drill_le_len():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "internal": True, "blind": True, "drill": 30.0},
        )

    assert result.is_error
    assert "drill=" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_rejects_label_without_pos():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "label": "M10"},
        )

    assert result.is_error
    assert "lx=" in result.content[0].text
    assert bridge.calls == []


# ---- thread taper option (2026-11-13 第二十三班, R/Rc 锥管螺纹) --------------


@pytest.mark.asyncio
async def test_draw_thread_taper_maps_fields():
    resp = _draw_thread_bridge_response()
    resp.update({"taper": 0.0625, "od_end": 8.5, "md_end": 9.0})
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "taper": 0.0625},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["taper"] == 0.0625
    sc = result.structured_content
    assert sc["taper"] == 0.0625
    assert sc["od_end"] == 8.5
    assert sc["md_end"] == 9.0


@pytest.mark.asyncio
async def test_draw_thread_rejects_taper_with_blind():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "SEC_A@3", "major": 10.0, "minor": 8.5, "len": 14.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 30.0, "internal": True,
             "taper": 0.0625, "blind": True},
        )

    assert result.is_error
    assert "taper" in result.content[0].text
    assert "blind" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_rejects_taper_consuming_diameter():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 200.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "taper": 0.0625},
        )

    assert result.is_error
    assert "consumes the thread diameter" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_match_route_maps_fields():
    # 2026-11-13 第二十四班: 锥度感知匹配路线指纹回显
    resp = _draw_thread_bridge_response()
    resp.update({
        "taper": 0.0625, "od_end": 10.5, "md_end": 12.0,
        "match_route": "cone-sil",
    })
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 13.0, "minor": 11.5, "len": 16.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0, "taper": 0.0625},
        )

    assert result.is_error is False
    sc = result.structured_content
    assert sc["match_route"] == "cone-sil"
    assert sc["taper"] == 0.0625
    assert sc["od_end"] == 10.5
    assert sc["md_end"] == 12.0


@pytest.mark.asyncio
async def test_draw_thread_llead_maps_fields():
    # 2026-11-13 第二十四班: llead= 指引线（钉终止线）+ leader_mid 回显
    resp = _draw_thread_bridge_response()
    resp.update({
        "label": "Rc1/2",
        "label_pos": [150.0, 80.0],
        "note_tag": 49746,
        "note_jid": "NOTE/1",
        "leader_mid": [150.0, 70.0],
    })
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "label": "Rc1/2", "lx": 150.0, "ly": 80.0, "llead": True},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["llead"] is True
    assert params["label"] == "Rc1/2"
    sc = result.structured_content
    assert sc["leader_mid"] == [150.0, 70.0]
    assert sc["note_tag"] == 49746


@pytest.mark.asyncio
async def test_draw_thread_rejects_llead_without_label():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.5, "len": 24.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "llead": True},
        )

    assert result.is_error
    assert "llead" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_move_view_maps_fields():
    # 2026-11-14 第二十五班: view moved so its border CENTRE lands on the
    # request point; read-back verified loader-side, no-op echoes moved=False
    resp = {
        "status": "success", "moved": True, "before": [124.74, 60.0],
        "after": [200.0, 80.0],
        "border_after": [186.15, 66.15, 213.85, 93.85],
        "message": "view moved to (200,80)",
    }
    bridge = RecordingBridge(resp)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_move_view", {"view_id": "ORTHO@2", "x": 200.0, "y": 80.0},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_move_view"
    assert params == {"view_id": "ORTHO@2", "x": 200.0, "y": 80.0}
    sc = result.structured_content
    assert sc["moved"] is True
    assert sc["after"] == [200.0, 80.0]
    assert sc["border_after"] == [186.15, 66.15, 213.85, 93.85]


@pytest.mark.asyncio
async def test_draw_thread_rejects_pos_without_label():
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "major": 10.0, "minor": 8.376, "len": 30.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "lx": 10.0, "ly": 20.0},
        )

    assert result.is_error
    assert "label=" in result.content[0].text
    assert bridge.calls == []


# ---- feature expression tools (2026-11-12 第十九班) --------------------------


def _featexp_bridge_response() -> dict:
    return {
        "status": "success",
        "feature_tag": 43798,
        "count": 2,
        "exps": [
            {"tag": 44224, "name": "p2", "rhs": "36", "value": 36,
             "desc": "Groove Diameter"},
            {"tag": 44230, "name": "p3", "rhs": "3", "value": 3,
             "desc": "Width"},
        ],
        "message": "listed 2 expression(s)",
    }


@pytest.mark.asyncio
async def test_list_feature_exps_maps_items():
    bridge = RecordingBridge(_featexp_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_list_feature_exps", {"feature": "43798"}
        )

    assert result.is_error is False
    assert bridge.calls == [("nx_list_feature_exps", {"feature": "43798"})]
    sc = result.structured_content
    assert sc["count"] == 2
    assert sc["exps"][0]["desc"] == "Groove Diameter"


@pytest.mark.asyncio
async def test_set_feature_exp_passes_normalized_name():
    bridge = RecordingBridge(
        {"status": "success", "exp": "p2", "value_before": 36,
         "value_after": 46, "message": "edited p2=46"}
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_feature_exp", {"exp_name": "p2", "value": 46.0}
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_set_feature_exp", {"exp_name": "p2", "value": 46.0})
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "params"),
    [
        ("nx_list_feature_exps", {"feature": ""}),
        ("nx_list_feature_exps", {"feature": "SLOT(1) extra"}),
        ("nx_set_feature_exp", {"exp_name": "width", "value": 10.0}),
        ("nx_set_feature_exp", {"exp_name": "p", "value": 10.0}),
        ("nx_set_feature_exp", {"exp_name": "P2", "value": 10.0}),
        ("nx_set_feature_exp", {"exp_name": "p2; drop table", "value": 1.0}),
    ],
)
async def test_feature_exps_reject_bad_params_before_bridge(tool, params):
    bridge = RecordingBridge(_featexp_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(tool, params)

    assert result.is_error
    assert bridge.calls == []


# ---- datum axis (2026-11-09 第九班第二批) -----------------------------------


def _datum_axis_bridge_response() -> dict:
    return {
        "status": "success",
        "axis_id": "AXIS_1",
        "name": "AXIS_1",
        "tag": 600,
        "mode": "p2",
        "origin": [0.0, 0.0, 0.0],
        "direction": [0.0, 0.0, 1.0],
        "message": "datum axis AXIS_1 created",
    }


@pytest.mark.asyncio
async def test_datum_axis_passes_points_through():
    bridge = RecordingBridge(_datum_axis_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_datum_axis",
            {"mode": "p2", "point1": {"x": 0, "y": 0, "z": 0},
             "point2": {"x": 0, "y": 0, "z": 50}},
        )

    assert result.is_error is False
    assert bridge.calls == [
        (
            "nx_create_datum_axis",
            {"mode": "p2", "point1": {"x": 0, "y": 0, "z": 0},
             "point2": {"x": 0, "y": 0, "z": 50}},
        )
    ]
    assert result.structured_content["axis_id"] == "AXIS_1"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        {"mode": "p2"},
        {"mode": "p2", "point1": {"x": 0, "y": 0, "z": 0}},
        {"mode": "od", "origin": {"x": 0, "y": 0, "z": 0}},
        {"mode": "od", "direction": {"x": 1, "y": 0, "z": 0}},
    ],
)
async def test_datum_axis_rejects_incomplete_params_before_bridge(params):
    bridge = RecordingBridge(_datum_axis_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_create_datum_axis", params)

    assert result.is_error
    assert "NX_BAD_DATUM_AXIS_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_datum_axis_rejects_unknown_mode_at_schema():
    # mode is a Literal - unknown modes never reach the tool body
    bridge = RecordingBridge(_datum_axis_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_datum_axis",
            {"mode": "pn", "origin": {"x": 0, "y": 0, "z": 0},
             "direction": {"x": 1, "y": 0, "z": 0}},
        )

    assert result.is_error
    assert bridge.calls == []


# ---- work coordinate system (2026-11-09 第十班：工序坐标系/对刀点) ------------


def _wcs_bridge_response(mode: str = "oz") -> dict:
    return {
        "status": "success",
        "mode": mode,
        "origin": [10.0, 5.0, 20.0],
        "x_axis": [0.7071067811865476, -0.7071067811865476, 0.0],
        "y_axis": [0.0, 0.0, 1.0],
        "z_axis": [0.7071067811865476, 0.7071067811865476, 0.0],
        "visible": True,
        "message": "WCS set (%s)" % mode,
    }


@pytest.mark.asyncio
async def test_get_wcs_calls_bridge():
    bridge = RecordingBridge(_wcs_bridge_response("get"))
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_get_wcs", {})

    assert result.is_error is False
    assert bridge.calls == [("nx_get_wcs", {})]
    assert result.structured_content["z_axis"][2] == 0.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mode,params",
    [
        ("o", {"origin": {"x": 10, "y": 5, "z": 20}}),
        ("om", {"origin": {"x": 10, "y": 5, "z": 20},
                "matrix": {"xx": 1, "xy": 0, "xz": 0, "yx": 0, "yy": 1, "yz": 0,
                           "zx": 0, "zy": 0, "zz": 1}}),
        ("oz", {"origin": {"x": 10, "y": 5, "z": 20},
                "zaxis": {"x": 1, "y": 1, "z": 0}}),
        ("plane", {"plane_id": "PLANE_3"}),
        ("axis", {"axis_id": "AXIS_2", "origin": {"x": 10, "y": 5, "z": 20}}),
        ("reset", {}),
    ],
)
async def test_set_wcs_all_modes_pass_through(mode, params):
    bridge = RecordingBridge(_wcs_bridge_response(mode))
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_wcs", {"mode": mode, **params})

    assert result.is_error is False
    assert bridge.calls == [("nx_set_wcs", {"mode": mode, **params})]
    assert result.structured_content["mode"] == mode


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        {"mode": "o"},
        {"mode": "o", "origin": {"x": 10, "y": 5}},
        {"mode": "om", "origin": {"x": 10, "y": 5, "z": 20}},
        {"mode": "om", "origin": {"x": 10, "y": 5, "z": 20},
         "matrix": {"xx": 1, "yy": 1, "zz": 1}},
        {"mode": "oz", "origin": {"x": 10, "y": 5, "z": 20}},
        {"mode": "oz", "origin": {"x": 10, "y": 5, "z": 20}, "zaxis": {}},
        {"mode": "plane"},
        {"mode": "plane", "plane_id": ""},
        {"mode": "axis", "origin": {"x": 10, "y": 5, "z": 20}},
        {"mode": "axis", "axis_id": ""},
        {"mode": "axis", "axis_id": "AXIS_2", "origin": {"x": 10, "z": 20}},
    ],
)
async def test_set_wcs_rejects_incomplete_params_before_bridge(params):
    bridge = RecordingBridge(_wcs_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_set_wcs", params)

    assert result.is_error
    assert "NX_BAD_WCS_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_set_wcs_rejects_unknown_mode_at_schema():
    # mode is a Literal - unknown modes never reach the tool body
    bridge = RecordingBridge(_wcs_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_wcs", {"mode": "flip", "origin": {"x": 0, "y": 0, "z": 0}})

    assert result.is_error
    assert bridge.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        {"mode": "a2w", "point": {"x": 1, "y": 2}},
        {"mode": "a2w", "point": {}},
        {"mode": "w2a", "point": {"x": 1, "z": 3}},
    ],
)
async def test_map_point_rejects_incomplete_params_before_bridge(params):
    bridge = RecordingBridge({"status": "success", "mode": "a2w",
                              "abs": [0.0, 0.0, 0.0], "wcs": [0.0, 0.0, 0.0],
                              "message": ""})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_map_point", params)

    assert result.is_error
    assert "NX_BAD_WCS_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_map_point_passes_point_through():
    bridge = RecordingBridge({"status": "success", "mode": "a2w",
                              "abs": [10.0, 5.0, 20.0], "wcs": [0.0, 0.0, 0.0],
                              "message": "map_point a2w"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_map_point",
            {"mode": "a2w", "point": {"x": 10, "y": 5, "z": 20}},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_map_point", {"mode": "a2w", "point": {"x": 10, "y": 5, "z": 20}})
    ]
    assert result.structured_content["wcs"] == [0.0, 0.0, 0.0]


# ---- child-part attributes + CSV batch import (BOM 数据上游) -------------------


def _component_attr_response() -> dict:
    return {
        "status": "success",
        "component": "CLAMP_A",
        "part": "C:/w/clamp_a.prt",
        "name": "材料",
        "value": "45钢",
        "saved": False,
        "message": "set 材料 = 45钢 on CLAMP_A",
    }


@pytest.mark.asyncio
async def test_set_component_attribute_passes_through():
    bridge = RecordingBridge(_component_attr_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_component_attribute",
            {"component": "CLAMP_A", "name": "材料", "value": "45钢"},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_set_component_attribute",
         {"component": "CLAMP_A", "name": "材料", "value": "45钢", "save": False})
    ]
    assert result.structured_content["part"] == "C:/w/clamp_a.prt"


@pytest.mark.asyncio
async def test_import_attributes_csv_happy_path(tmp_path: Path):
    bridge = RecordingBridge(_component_attr_response())
    server = create_server(bridge)
    csv_path = tmp_path / "attrs.csv"
    # utf-8-sig + Chinese headers, the Excel-export shape
    csv_path.write_bytes(
        "component,材料,图号\r\nCLAMP_A,45钢,X-100\r\nPLATE,Q235,X-200\r\n".encode("utf-8-sig")
    )

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_import_attributes_csv", {"path": str(csv_path)}
        )

    assert result.is_error is False
    assert result.structured_content["imported"] == 2
    assert result.structured_content["failed"] == 0
    assert len(bridge.calls) == 4  # 2 rows x 2 attribute columns
    assert bridge.calls[0] == (
        "nx_set_component_attribute",
        {"component": "CLAMP_A", "name": "材料", "value": "45钢", "save": False},
    )
    assert bridge.calls[3] == (
        "nx_set_component_attribute",
        {"component": "PLATE", "name": "图号", "value": "X-200", "save": False},
    )


@pytest.mark.asyncio
async def test_import_attributes_csv_unknown_component_warns(tmp_path: Path):
    import json

    from mcp.server.mcpserver.exceptions import ToolError as MCPToolError

    class RejectingBridge:
        def __init__(self):
            self.calls = []

        async def call(self, method: str, params: dict):
            self.calls.append((method, params))
            err = NXToolError("NX_UNKNOWN_COMPONENT", "unknown component GHOST")
            raise MCPToolError(json.dumps(err.as_dict(), ensure_ascii=False)) from err

    bridge = RejectingBridge()
    server = create_server(bridge, Workspace(tmp_path))
    csv_path = tmp_path / "attrs.csv"
    csv_path.write_bytes(
        "component,材料\r\nGHOST,45钢\r\n".encode("utf-8-sig")
    )

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_import_attributes_csv", {"path": str(csv_path)}
        )

    # unknown components are warnings, not tool failures
    assert result.is_error is False
    assert result.structured_content["imported"] == 0
    assert result.structured_content["failed"] == 1
    assert "unknown component GHOST" in result.structured_content["rows"][0]["error"]


@pytest.mark.asyncio
async def test_import_attributes_csv_bad_header_rejected(tmp_path: Path):
    bridge = RecordingBridge(_component_attr_response())
    server = create_server(bridge)
    csv_path = tmp_path / "bad.csv"
    csv_path.write_bytes("id,材料\r\nCLAMP_A,45钢\r\n".encode("utf-8-sig"))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_import_attributes_csv", {"path": str(csv_path)}
        )

    assert result.is_error
    assert "NX_BAD_CSV_FORMAT" in result.content[0].text
    assert bridge.calls == []


def _move_component_response() -> dict:
    return {
        "status": "success",
        "component": "CLAMP_A",
        "translation": [10.0, 0.0, 0.0],
        "rotated": False,
        "origin": [10.0, 0.0, 0.0],
        "orientation": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
        "saved": False,
        "message": "moved CLAMP_A by (10,0,0)",
    }


@pytest.mark.asyncio
async def test_move_component_passes_through():
    bridge = RecordingBridge(_move_component_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_move_component",
            {"component": "CLAMP_A", "dx": 10, "dy": 0, "dz": 0},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_move_component",
         {"component": "CLAMP_A", "dx": 10, "dy": 0, "dz": 0, "save": False})
    ]
    assert result.structured_content["origin"] == [10.0, 0.0, 0.0]


@pytest.mark.asyncio
async def test_move_component_passes_rot_and_save():
    bridge = RecordingBridge(_move_component_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_move_component",
            {"component": "PLATE", "dx": 0, "dy": 0, "dz": 5,
             "rot": {"xx": 1, "xy": 0, "xz": 0, "yx": 0, "yy": 1, "yz": 0,
                     "zx": 0, "zy": 0, "zz": 1},
             "save": True},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_move_component",
         {"component": "PLATE", "dx": 0, "dy": 0, "dz": 5,
          "rot": {"xx": 1, "xy": 0, "xz": 0, "yx": 0, "yy": 1, "yz": 0,
                  "zx": 0, "zy": 0, "zz": 1},
          "save": True})
    ]


@pytest.mark.asyncio
async def test_move_component_rejects_bad_rot_before_bridge():
    bridge = RecordingBridge(_move_component_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_move_component",
            {"component": "PLATE", "dx": 0, "dy": 0, "dz": 5,
             "rot": {"xx": 1, "yy": 1, "zz": 1}},
        )

    assert result.is_error
    assert "NX_BAD_WCS_PARAMS" in result.content[0].text
    assert bridge.calls == []


# ---- sheet curves + annotation closed loop (2026-11-09 第十一班) ---------------


@pytest.mark.asyncio
async def test_draw_line_passes_through():
    bridge = RecordingBridge({"status": "success", "tag": 1234,
                              "message": "sheet line"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_line", {"x1": 10, "y1": 5, "x2": 110, "y2": 5})

    assert result.is_error is False
    assert bridge.calls == [("nx_draw_line", {"x1": 10, "y1": 5, "x2": 110, "y2": 5})]
    assert result.structured_content["tag"] == 1234


def _layout_bridge(annotations, views, sheet_length=420.0, sheet_height=297.0):
    """Bridge answering read_annotations + read_view_borders in order."""

    class LayoutBridge:
        def __init__(self):
            self.calls = []

        async def call(self, method: str, params: dict):
            self.calls.append((method, params))
            if method == "nx_read_view_borders":
                return {"status": "success", "sheet_length": sheet_length,
                        "sheet_height": sheet_height, "views": views,
                        "count": len(views), "message": ""}
            if method == "nx_read_annotations":
                return {"status": "success", "annotations": annotations,
                        "count": len(annotations), "message": ""}
            raise AssertionError("unexpected method " + method)

    return LayoutBridge()


@pytest.mark.asyncio
async def test_check_drawing_layout_flags_out_of_sheet_and_overlap():
    bridge = _layout_bridge(
        [
            {"tag": 1, "type": "dimension", "subtype": 3, "text": "45",
             "origin": [410.0, 290.0],
             "box": {"x": 415.0, "y": 288.0, "w": 10.0, "h": 4.0}},
            # two clearly overlapping boxes
            {"tag": 2, "type": "annotation", "subtype": 1, "text": "精铣此面",
             "origin": [100.0, 200.0],
             "box": {"x": 100.0, "y": 200.0, "w": 20.0, "h": 5.0}},
            {"tag": 3, "type": "annotation", "subtype": 2, "text": "45",
             "origin": [105.0, 201.0],
             "box": {"x": 105.0, "y": 201.0, "w": 10.0, "h": 5.0}},
            # clean annotation far away
            {"tag": 4, "type": "annotation", "subtype": 1, "text": "其余",
             "origin": [250.0, 60.0],
             "box": {"x": 250.0, "y": 60.0, "w": 15.0, "h": 5.0}},
        ],
        [{"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]}],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})

    assert result.is_error is False
    sc = result.structured_content
    kinds = sorted(v["kind"] for v in sc["violations"])
    assert kinds == ["out_of_sheet", "overlap"]
    out = next(v for v in sc["violations"] if v["kind"] == "out_of_sheet")
    assert out["tag"] == 1
    ov = next(v for v in sc["violations"] if v["kind"] == "overlap")
    assert ov["tags"] == [2, 3]
    assert sc["annotations"] == 4 and sc["views"] == 1


@pytest.mark.asyncio
async def test_check_drawing_layout_clean_sheet_passes():
    bridge = _layout_bridge(
        [{"tag": 1, "type": "annotation", "subtype": 1, "text": "ok",
          "origin": [100.0, 100.0],
          "box": {"x": 100.0, "y": 100.0, "w": 15.0, "h": 5.0}}],
        [{"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]}],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})

    assert result.is_error is False
    assert result.structured_content["violations"] == []


@pytest.mark.asyncio
async def test_check_drawing_layout_small_overlap_passes_threshold():
    # 5x4 overlapping region = 20 mm2; default threshold 4 -> flagged; a
    # 2x1 = 2 mm2 graze should NOT flag with the default threshold
    bridge = _layout_bridge(
        [
            {"tag": 1, "type": "annotation", "subtype": 1, "text": "a",
             "origin": [0.0, 0.0],
             "box": {"x": 0.0, "y": 0.0, "w": 20.0, "h": 5.0}},
            {"tag": 2, "type": "annotation", "subtype": 1, "text": "b",
             "origin": [19.0, 4.0],
             "box": {"x": 19.0, "y": 4.0, "w": 20.0, "h": 5.0}},
        ],
        [],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})

    sc = result.structured_content
    assert sc["violations"] == []  # 1x1 mm2 graze below threshold


@pytest.mark.asyncio
async def test_check_drawing_layout_flags_view_overlap_and_view_out_of_sheet():
    # 2026-11-14 第二十六班: view-side layout checks. TOP and ISO borders
    # intersect (10x100 mm2), RIGHT sticks 10 mm past the 420 sheet edge.
    bridge = _layout_bridge(
        [],
        [
            {"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]},
            {"journal_id": "V2", "name": "ISO", "borders": [190, 140, 300, 260]},
            {"journal_id": "V3", "name": "RIGHT", "borders": [400, 260, 430, 290]},
        ],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})

    assert result.is_error is False
    sc = result.structured_content
    kinds = sorted(v["kind"] for v in sc["violations"])
    assert kinds == ["view_out_of_sheet", "view_overlap"]
    vo = next(v for v in sc["violations"] if v["kind"] == "view_overlap")
    assert vo["views"] == ["TOP|V1", "ISO|V2"]
    assert vo["journal_ids"] == ["V1", "V2"]
    assert vo["area_mm2"] == 1000.0
    assert vo["borders"] == [[100.0, 150.0, 200.0, 250.0],
                             [190.0, 140.0, 300.0, 260.0]]
    vout = next(v for v in sc["violations"] if v["kind"] == "view_out_of_sheet")
    assert vout["view"] == "RIGHT|V3"
    assert vout["border"] == [400.0, 260.0, 430.0, 290.0]


@pytest.mark.asyncio
async def test_check_drawing_layout_view_overlap_threshold():
    # 2x1.5 mm2 view-border graze stays under the default 4 mm2 threshold;
    # the same pair widened to 12x100 mm2 flags with both journal ids
    graze = [
        {"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]},
        {"journal_id": "V2", "name": "SEC", "borders": [198, 248.5, 300, 260]},
    ]
    server = create_server(_layout_bridge([], graze))

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})
        assert result.structured_content["violations"] == []

    wide = [
        graze[0],
        {"journal_id": "V2", "name": "SEC", "borders": [188, 149, 300, 260]},
    ]
    server2 = create_server(_layout_bridge([], wide))

    async with Client(server2) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})
        sc = result.structured_content
        assert [v["kind"] for v in sc["violations"]] == ["view_overlap"]
        assert sc["violations"][0]["journal_ids"] == ["V1", "V2"]


@pytest.mark.asyncio
async def test_check_drawing_layout_zero_threshold_disables_view_overlap_only():
    # min_view_overlap_area=0 disables the view-overlap check entirely but
    # view_out_of_sheet stays active (same spirit as the annotation checks).
    bridge = _layout_bridge(
        [],
        [
            {"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]},
            {"journal_id": "V2", "name": "SEC", "borders": [190, 150, 300, 260]},
            {"journal_id": "V3", "name": "EDGE", "borders": [400, 260, 430, 290]},
        ],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_check_drawing_layout", {"min_view_overlap_area": 0})

    kinds = sorted(v["kind"] for v in result.structured_content["violations"])
    assert kinds == ["view_out_of_sheet"]
    assert result.structured_content["violations"][0]["view"] == "EDGE|V3"

# ---- assembly constraints (装配约束, 2026-11-11 第十五班) ---------------------


def _constraint_created_response():
    return {
        "status": "success",
        "constraint": "CONSTRAINT_1",
        "type": "touch",
        "solver_status": "Solved",
        "references": [{"movable": "CLAMP_A", "geometry": "face(Planar)@456"}],
        "origins_before": [{"component": "CLAMP_A", "origin": [0.0, 0.0, 10.0]}],
        "origins_after": [{"component": "CLAMP_A", "origin": [0.0, 0.0, 0.0]}],
        "saved": False,
        "message": "constraint touch solved (2 references)",
    }


@pytest.mark.asyncio
async def test_create_constraint_passes_through():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint",
            {"ctype": "touch", "ref1": "CLAMP_A:f3", "ref2": "PLATE:f0"},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_create_constraint",
         {"type": "touch", "ref1": "CLAMP_A:f3", "ref2": "PLATE:f0",
          "save": False})
    ]
    assert result.structured_content["solver_status"] == "Solved"


@pytest.mark.asyncio
async def test_create_constraint_chinese_alias_offset_save():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint",
            {"ctype": "距离", "ref1": "PLATE:f2", "ref2": "PLANE_1",
             "offset": 12.5, "save": True},
        )

    assert result.is_error is False
    call = bridge.calls[0][1]
    assert call["type"] == "distance"
    assert call["offset"] == 12.5
    assert call["save"] is True


@pytest.mark.asyncio
async def test_create_constraint_fix_single_ref():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint", {"ctype": "固定", "ref1": "BASE"},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_create_constraint", {"type": "fix", "ref1": "BASE", "save": False})
    ]


@pytest.mark.asyncio
async def test_create_constraint_rejects_missing_ref2_before_bridge():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint", {"ctype": "touch", "ref1": "CLAMP_A:f3"},
        )

    assert result.is_error
    assert "NX_BAD_CONSTRAINT_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_create_constraint_rejects_unknown_type_before_bridge():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint",
            {"ctype": "touchalign_x", "ref1": "A:f0", "ref2": "B:f1"},
        )

    assert result.is_error
    assert "NX_BAD_CONSTRAINT_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_create_constraint_rejects_offset_on_touch():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint",
            {"ctype": "touch", "ref1": "A:f0", "ref2": "B:f1", "offset": 5.0},
        )

    assert result.is_error
    assert "NX_BAD_CONSTRAINT_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_create_constraint_rejects_bad_ref_shape_before_bridge():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint",
            {"ctype": "touch", "ref1": "A:f", "ref2": "B:f0"},
        )

    assert result.is_error
    assert "NX_BAD_CONSTRAINT_PARAMS" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_list_component_faces_passes_through():
    bridge = RecordingBridge(
        {
            "status": "success",
            "component": "CLAMP_A",
            "part": "C:/w/clamp_a.prt",
            "face_count": 1,
            "address_syntax": "CLAMP_A:f<i>",
            "faces": [
                {"index": 0, "tag": 123, "face_type": "Planar",
                 "uf_type": 18, "point": [0.0, 0.0, 10.0],
                 "dir": [0.0, 0.0, 1.0], "adjacent_edges": 4}
            ],
            "message": "listed",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_list_component_faces", {"component": "CLAMP_A"},
        )

    assert result.is_error is False
    assert bridge.calls == [("nx_list_component_faces", {"component": "CLAMP_A"})]
    assert result.structured_content["faces"][0]["face_type"] == "Planar"


@pytest.mark.asyncio
async def test_list_constraints_and_delete_constraint():
    listed = {
        "status": "success",
        "count": 1,
        "constraints": [
            {"index": "c0", "jid": "CONSTRAINT_1", "type": "Fix",
             "status": "Solved", "references": []}
        ],
        "message": "ok",
    }
    bridge = RecordingBridge(listed)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_list_constraints", {})

    assert result.is_error is False
    assert bridge.calls == [("nx_list_constraints", {})]
    assert result.structured_content["constraints"][0]["index"] == "c0"

    bridge2 = RecordingBridge(
        {"status": "success", "message": "deleted index c0 (CONSTRAINT_1), 0 constraint(s) remain"}
    )
    server2 = create_server(bridge2)

    async with Client(server2) as client:
        result = await client.call_tool(
            "nx_delete_constraint", {"constraint": "c0", "save": True},
        )

    assert result.is_error is False
    assert bridge2.calls == [
        ("nx_delete_constraint", {"constraint": "c0", "save": True})
    ]


@pytest.mark.asyncio
async def test_list_component_edges_passes_through():
    bridge = RecordingBridge(
        {
            "status": "success",
            "component": "PIN",
            "part": "C:/w/pin.prt",
            "edge_count": 1,
            "address_syntax": "PIN:e<i>",
            "edges": [
                {"index": 0, "edge_type": "Circle", "v1": [10.0, 0.0, 0.0],
                 "v2": [10.0, 0.0, 0.0], "length": 62.83,
                 "arc": {"center": [0.0, 0.0, 0.0], "radius": 10.0}}
            ],
            "message": "listed",
        }
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_list_component_edges", {"component": "PIN"},
        )

    assert result.is_error is False
    assert bridge.calls == [("nx_list_component_edges", {"component": "PIN"})]
    assert result.structured_content["edges"][0]["edge_type"] == "Circle"


@pytest.mark.asyncio
async def test_create_constraint_accepts_edge_refs():
    bridge = RecordingBridge(_constraint_created_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_constraint",
            {"ctype": "同心", "ref1": "PIN:e0", "ref2": "PLATE:e5"},
        )

    assert result.is_error is False
    assert bridge.calls == [
        ("nx_create_constraint",
         {"type": "concentric", "ref1": "PIN:e0", "ref2": "PLATE:e5",
          "save": False})
    ]
from pathlib import Path
import zipfile

import pytest
from mcp.client import Client

from nx_mcp.certified import CERTIFIED_TOOL_NAMES
from nx_mcp.contracts import NXToolError
from nx_mcp.server import create_server
from nx_mcp.workspace import Workspace

pytestmark = pytest.mark.integration


class StubBridge:
    async def call(self, method: str, params: dict):
        return {
            "connected": True,
            "nx_version": "NX test",
            "bridge_protocol": 1,
            "active_part": None,
        }


class RecordingBridge:
    def __init__(self, response: dict):
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method: str, params: dict):
        self.calls.append((method, params))
        return self.response


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_diameter_dimension_fit_code_passthrough():
    bridge = RecordingBridge({"status": "success", "message": "created", "dimension": "DIM1"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_diameter_dimension",
            {"view_id": "0", "body_id": "1", "edge_index": 3,
             "pos_x": 40.0, "pos_y": 20.0,
             "fit_code": "H7/g6", "fit_show": "symbols_tol"},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_diameter_dimension"
    assert params["fit_code"] == "H7/g6"
    assert params["fit_show"] == "symbols_tol"


@pytest.mark.asyncio
async def test_linear_dimension_fit_code_passthrough():
    bridge = RecordingBridge({"status": "success", "message": "created", "dimension": "DIM2"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_dimension",
            {"view_id": "0", "body_id": "1", "first_edge_index": 1,
             "second_edge_index": 2, "pos_x": 10.0, "pos_y": 30.0,
             "fit_code": "50H7/k6"},
        )

    assert result.is_error is False
    _, params = bridge.calls[0]
    assert params["fit_code"] == "50H7/k6"
    # fit_show defaults to symbols (GB minimum display)
    assert params["fit_show"] == "symbols"


@pytest.mark.asyncio
async def test_set_dimension_fit_passthrough():
    bridge = RecordingBridge({"status": "success", "message": "fit set", "dimension": "DIM1"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "DIM1", "fit_code": "H8", "fit_show": "symbols_tol"},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_set_dimension_fit"
    assert params["dimension_id"] == "DIM1"
    assert params["fit_code"] == "H8"
    assert params["fit_show"] == "symbols_tol"
    # jid flows back out of the adapt layer into DimensionResult.dimension
    assert result.structured_content["dimension"] == "DIM1"


@pytest.mark.asyncio
async def test_set_dimension_fit_defaults():
    bridge = RecordingBridge({"status": "success", "message": "fit set", "dimension": "DIM2"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "DIM2", "fit_code": "k6"},
        )

    assert result.is_error is False
    _, params = bridge.calls[0]
    assert params["fit_code"] == "k6"
    # fit_show defaults to symbols (GB minimum display)
    assert params["fit_show"] == "symbols"


# ---- shift 29 (2026-11-15): view_annotation_overlap / fit clear / dim CSV ----


@pytest.mark.asyncio
async def test_check_drawing_layout_flags_view_annotation_overlap():
    # "8xM6" box (195..225 x 155..162) straddles the TOP view border
    # [100,150,200,250]: 5x7 = 35 mm2 pokes inside and the box is NOT
    # contained - the straddling kind presses on the view edge.
    bridge = _layout_bridge(
        [{"tag": 7, "type": "annotation", "subtype": 0, "text": "8xM6",
          "origin": [195.0, 155.0],
          "box": {"x": 195.0, "y": 155.0, "w": 30.0, "h": 7.0}}],
        [{"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]}],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})

    assert result.is_error is False
    sc = result.structured_content
    kinds = [v["kind"] for v in sc["violations"]]
    assert kinds == ["view_annotation_overlap"]
    v = sc["violations"][0]
    assert v["tag"] == 7
    assert v["view"] == "TOP|V1"
    assert v["journal_id"] == "V1"
    assert v["area_mm2"] == 35.0
    assert v["view_border"] == [100.0, 150.0, 200.0, 250.0]
    assert v["box"] == {"x": 195.0, "y": 155.0, "w": 30.0, "h": 7.0}


@pytest.mark.asyncio
async def test_check_drawing_layout_view_annotation_inside_whitelisted():
    # a hole-table tag / ID bubble fully inside the view border sits there
    # by design - 12x6 = 72 mm2 of overlap but no straddle, not flagged
    bridge = _layout_bridge(
        [{"tag": 9, "type": "annotation", "subtype": 0, "text": "A2",
          "origin": [120.0, 160.0],
          "box": {"x": 120.0, "y": 160.0, "w": 12.0, "h": 6.0}}],
        [{"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]}],
    )
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})

    assert result.structured_content["violations"] == []


@pytest.mark.asyncio
async def test_check_drawing_layout_view_annotation_threshold_and_disable():
    # a 2x1 mm2 graze stays under the default 4 mm2 threshold; the same
    # straddle flags with min_view_annot_area=1; min_view_annot_area=0
    # disables the check entirely.
    ann = [{"tag": 3, "type": "annotation", "subtype": 1, "text": "t",
            "origin": [198.0, 155.0],
            "box": {"x": 198.0, "y": 155.0, "w": 10.0, "h": 5.0}}]
    view = [{"journal_id": "V1", "name": "TOP", "borders": [100, 150, 200, 250]}]
    # intersection: x 198..200 (2) x y 155..160 (5) = 10 mm2 - above default
    server = create_server(_layout_bridge(ann, view))
    async with Client(server) as client:
        result = await client.call_tool("nx_check_drawing_layout", {})
        kinds = [v["kind"] for v in result.structured_content["violations"]]
        assert kinds == ["view_annotation_overlap"]

    server2 = create_server(_layout_bridge(ann, view))
    async with Client(server2) as client:
        result = await client.call_tool(
            "nx_check_drawing_layout", {"min_view_annot_area": 0})
        assert result.structured_content["violations"] == []


@pytest.mark.asyncio
async def test_set_dimension_fit_clear_passthrough():
    # clear route: revert the fit code to a plain bilateral tolerance;
    # upper_tol/lower_tol override the deviations NX computed for the fit.
    bridge = RecordingBridge({
        "status": "success",
        "message": "fit cleared tol=+0.021/0 type=BilateralTwoLines",
        "dimension": "dim:0",
    })
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "dim:0", "fit_code": "clear",
             "upper_tol": 0.021, "lower_tol": 0.0},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_set_dimension_fit"
    assert params["fit_code"] == "clear"
    assert params["upper_tol"] == 0.021
    assert params["lower_tol"] == 0.0
    assert result.structured_content["dimension"] == "dim:0"


@pytest.mark.asyncio
async def test_set_dimension_fit_clear_defaults_omit_tol_keys():
    # without overrides the loader keeps the deviations NX computed for
    # the fit - the tol keys must not cross the bridge at all.
    bridge = RecordingBridge({
        "status": "success",
        "message": "fit cleared tol=+0.021/0 type=BilateralTwoLines",
        "dimension": "DIM1",
    })
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "DIM1", "fit_code": "clear"},
        )

    assert result.is_error is False
    _, params = bridge.calls[0]
    assert "upper_tol" not in params
    assert "lower_tol" not in params


@pytest.mark.asyncio
async def test_set_dimension_fit_upper_tol_without_clear_rejected():
    # upper_tol/lower_tol only make sense on the clear route - reject the
    # mixture before any bridge call.
    bridge = RecordingBridge({"status": "success", "message": "fit set",
                              "dimension": "DIM1"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "DIM1", "fit_code": "H7", "upper_tol": 0.021},
        )

    assert result.is_error is True
    assert "NX_FIT_TOL_WITHOUT_CLEAR" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_set_dimension_fit_clear_with_fitshow_rejected():
    # fit_show is ignored on the clear route - reject instead of silently
    # dropping a display-style the caller explicitly picked.
    bridge = RecordingBridge({"status": "success", "message": "fit cleared",
                              "dimension": "DIM1"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "DIM1", "fit_code": "clear",
             "fit_show": "symbols_tol"},
        )

    assert result.is_error is True
    assert "NX_FIT_CLEAR_WITH_FITSHOW" in result.content[0].text
    assert bridge.calls == []


def test_parse_dimension_item_variants():
    from nx_mcp.certified import _parse_dimension_item

    r = _parse_dimension_item(
        "ENTITY 26 1 1|MCP_DIMENSION|size=25|tol=0.021/0|LimitsAndFits|fit=H7")
    assert r is not None
    assert r["journal_id"] == "ENTITY 26 1 1"
    assert r["name"] == "MCP_DIMENSION"
    assert r["value_mm"] == 25.0
    assert r["upper_tol_mm"] == 0.021
    assert r["lower_tol_mm"] == 0.0
    assert r["tolerance_type"] == "LimitsAndFits"
    assert r["fit_code"] == "H7"

    r2 = _parse_dimension_item(
        "jid2|LEN_120|size=120|tol=0.1/-0.1|BilateralTwoLines")
    assert r2 is not None
    assert r2["fit_code"] == ""
    assert r2["tolerance_type"] == "BilateralTwoLines"
    assert r2["upper_tol_mm"] == 0.1
    assert r2["lower_tol_mm"] == -0.1

    assert _parse_dimension_item("junk") is None


@pytest.mark.asyncio
async def test_export_dimension_csv_writes_inspection_sheet(tmp_path: Path):
    rows = [
        "ENTITY 26 1 1|MCP_DIMENSION|size=25|tol=0.021/0|LimitsAndFits|fit=H7",
        "ENTITY 26 2 1|LEN_120|size=120|tol=0.1/-0.1|BilateralTwoLines",
    ]

    class DimBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_dimensions"
            return {"status": "success", "message": "found 2 dimension(s)",
                    "dimensions": rows}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv", {"path": "dims.csv"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert "exported 2 dimension(s)" in sc["message"]
    assert "1 with fit code" in sc["message"]
    out = tmp_path / "dims.csv"
    assert out.exists()
    text = out.read_text(encoding="utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0] == ("no,name,value_mm,upper_tol_mm,lower_tol_mm,"
                        "tolerance_type,fit_code,op,journal_id")
    assert "MCP_DIMENSION" in lines[1] and "H7" in lines[1]
    assert "BilateralTwoLines" in lines[2] and "LEN_120" in lines[2]


@pytest.mark.asyncio
async def test_export_dimension_csv_empty_errors(tmp_path: Path):
    class EmptyBridge:
        async def call(self, method: str, params: dict):
            return {"status": "success", "message": "found 0 dimension(s) []",
                    "dimensions": []}

    server = create_server(EmptyBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv", {"path": "dims.csv"})

    assert result.is_error is True
    assert "NX_NO_DIMENSIONS" in result.content[0].text


# ---- nx_export_dimension_csv key-dimension filters (2026-11-15 shift 30) ----

def _dim_rows() -> list[str]:
    return [
        # fit dimension, tight band (0.021)
        "ENTITY 26 1 1|AXLE_H7|size=25|tol=0.021/0|LimitsAndFits|fit=H7",
        # shaft-basis fit, wide band (0.018)
        "ENTITY 26 2 1|axle_g6|size=25|tol=-0.007/-0.02|LimitsAndFits|fit=g6",
        # plain bilateral, wide band (0.2)
        "ENTITY 26 3 1|LEN_120|size=120|tol=0.1/-0.1|BilateralTwoLines",
        # plain bilateral, tight band (0.04)
        "ENTITY 26 4 1|DIA_10|size=10|tol=0.02/-0.02|BilateralTwoLines",
    ]


def test_filter_dimension_rows_variants():
    from nx_mcp.certified import _filter_dimension_rows
    from nx_mcp.certified import _parse_dimension_item as _parse_row

    rows = [r for r in (_parse_row(i) for i in _dim_rows())]

    # fit_only keeps the two limits-and-fits rows
    assert [r["name"] for r in _filter_dimension_rows(rows, fit_only=True)] == [
        "AXLE_H7", "axle_g6"]
    # fit_code substring is case-sensitive (GB hole/shaft basis distinction)
    assert [r["name"] for r in _filter_dimension_rows(rows, fit_code="H7")] == [
        "AXLE_H7"]
    assert _filter_dimension_rows(rows, fit_code="h7") == []
    # pair code rows match on the hole side substring
    pair = dict(rows[0], fit_code="H7/g6")
    assert [r["name"] for r in _filter_dimension_rows([pair], fit_code="H7")] == [
        "AXLE_H7"]
    # tolerance band: rows whose (upper - lower) fits within the value
    assert [r["name"] for r in
            _filter_dimension_rows(rows, max_tol_band_mm=0.05)] == [
        "AXLE_H7", "axle_g6", "DIA_10"]
    # name substring is case-insensitive
    assert [r["name"] for r in _filter_dimension_rows(rows, name_contains="AXLE")] == [
        "AXLE_H7", "axle_g6"]
    # combinable: fit + tight band
    assert [r["name"] for r in _filter_dimension_rows(
        rows, fit_only=True, max_tol_band_mm=0.01)] == []


@pytest.mark.asyncio
async def test_export_dimension_csv_fit_filter(tmp_path: Path):
    class DimBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_dimensions"
            return {"status": "success", "message": "found 4 dimension(s)",
                    "dimensions": _dim_rows()}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv",
            {"path": "key_dims.csv", "fit_only": True})

    assert result.is_error is False
    sc = result.structured_content
    assert "exported 2 of 4 dimension(s)" in sc["message"]
    out = tmp_path / "key_dims.csv"
    text = out.read_text(encoding="utf-8-sig")
    lines = text.strip().splitlines()
    assert len(lines) == 3  # header + 2 fit rows
    assert "AXLE_H7" in lines[1] and "H7" in lines[1]
    assert "axle_g6" in lines[2]
    assert "LEN_120" not in text


@pytest.mark.asyncio
async def test_export_dimension_csv_filter_no_match_errors(tmp_path: Path):
    # an empty sheet would look like a finished checklist - zero matches
    # must error instead of writing an empty CSV.
    class DimBridge:
        async def call(self, method: str, params: dict):
            return {"status": "success", "message": "found 4 dimension(s)",
                    "dimensions": _dim_rows()}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv",
            {"path": "key_dims.csv", "fit_code": "Z9"})

    assert result.is_error is True
    assert "NX_NO_DIMENSIONS_MATCH" in result.content[0].text
    assert "4" in result.content[0].text  # pre-filter row count in the message
    assert not (tmp_path / "key_dims.csv").exists()


# ---- inspection sheet: op tag + grouping + xlsx (2026-11-15 shift 31) ------

def _op_dim_rows() -> list[str]:
    # rows carry the shift-31 op= token when the dimension was stamped with
    # nx_set_attribute OP <n> dim=<addr>; OP20 row sits out of drawing order
    # on purpose so the grouping sort has something to move.
    return [
        "ENTITY 26 1 1|AXLE_H7|size=25|tol=0.021/0|LimitsAndFits|fit=H7"
        "|op=20",
        "ENTITY 26 2 1|LEN_120|size=120|tol=0.1/-0.1|BilateralTwoLines",
        "ENTITY 26 3 1|DIA_10|size=10|tol=0.02/-0.02|BilateralTwoLines"
        "|op=10",
        "ENTITY 26 4 1|FACE_DA|size=40|tol=0.03/0|BilateralTwoLines|op=10",
    ]


def test_parse_dimension_item_op_token():
    from nx_mcp.certified import _parse_dimension_item

    r = _parse_dimension_item(
        "ENTITY 26 1 1|AXLE_H7|size=25|tol=0.021/0|LimitsAndFits|fit=H7"
        "|op=20")
    assert r is not None
    assert r["op"] == "20"
    assert r["fit_code"] == "H7"

    r2 = _parse_dimension_item(
        "jid2|LEN_120|size=120|tol=0.1/-0.1|BilateralTwoLines")
    assert r2 is not None
    assert r2["op"] == ""  # untagged rows stay parseable


def test_group_dimension_rows_order():
    from nx_mcp.certified import _group_dimension_rows
    from nx_mcp.certified import _parse_dimension_item as _parse_row

    rows = [_parse_row(i) for i in _op_dim_rows()]

    # group_by="" is a single pass-through - no reordering
    assert _group_dimension_rows(rows, "") == [("", rows)]

    # op groups: numeric tags ascending, untagged last keeping draw order
    grouped = _group_dimension_rows(rows, "op")
    assert [k for k, _ in grouped] == ["10", "20", ""]
    assert [r["name"] for _, grp in grouped for r in grp] == [
        "DIA_10", "FACE_DA", "AXLE_H7", "LEN_120"]

    # non-numeric tags sort after the numeric ones (5 < 10 < 100 < A)
    rows2 = [_parse_row(i) for i in [
        "j1|A|size=1|tol=0/0|BilateralTwoLines|op=FINISH",
        "j2|B|size=2|tol=0/0|BilateralTwoLines|op=100",
        "j3|C|size=3|tol=0/0|BilateralTwoLines|op=5",
    ]]
    grouped2 = _group_dimension_rows(rows2, "op")
    assert [k for k, _ in grouped2] == ["5", "100", "FINISH"]


@pytest.mark.asyncio
async def test_export_dimension_csv_group_by_op(tmp_path: Path):
    class DimBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_dimensions"
            return {"status": "success", "message": "found 4 dimension(s)",
                    "dimensions": _op_dim_rows()}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv",
            {"path": "insp.csv", "group_by": "op"})

    assert result.is_error is False
    assert "grouped by op: 3 tagged in 2 group(s)" in \
        result.structured_content["message"]
    out = tmp_path / "insp.csv"
    lines = out.read_text(encoding="utf-8-sig").strip().splitlines()
    # flat table, reordered by op (10, 10, 20, untagged last)
    assert lines[1].split(",")[7] == "10" and "DIA_10" in lines[1]
    assert "FACE_DA" in lines[2] and lines[2].split(",")[7] == "10"
    assert "AXLE_H7" in lines[3] and lines[3].split(",")[7] == "20"
    assert "LEN_120" in lines[4] and lines[4].split(",")[7] == ""


@pytest.mark.asyncio
async def test_export_dimension_csv_group_by_op_untagged_warns(tmp_path: Path):
    # exporting before any dimension is tagged must still work - the sheet
    # is valid, only the message tells the caller the tags are missing.
    class DimBridge:
        async def call(self, method: str, params: dict):
            return {"status": "success", "message": "found 2 dimension(s)",
                    "dimensions": _dim_rows()}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv",
            {"path": "insp.csv", "group_by": "op"})

    assert result.is_error is False
    msg = result.structured_content["message"]
    assert "no dimension carries an op attribute" in msg
    assert "nx_set_attribute OP <n> dim=<addr>" in msg


@pytest.mark.asyncio
async def test_export_dimension_xlsx_basic(tmp_path: Path):
    class DimBridge:
        async def call(self, method: str, params: dict):
            return {"status": "success", "message": "found 4 dimension(s)",
                    "dimensions": _dim_rows()}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv",
            {"path": "insp.csv", "fmt": "xlsx"})

    assert result.is_error is False
    sc = result.structured_content
    # .csv path swapped to .xlsx - the message path is where bytes landed
    out = tmp_path / "insp.xlsx"
    assert sc["path"].endswith("insp.xlsx")
    assert out.exists()
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        for part in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                     "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                     "xl/worksheets/sheet1.xml"):
            assert part in names
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "AXLE_H7" in sheet and "LEN_120" in sheet
        assert "journal_id" in sheet  # frozen bold header row
        assert "frozen" in sheet  # flat layout freezes row 1
        wb = zf.read("xl/workbook.xml").decode("utf-8")
        assert "检验清单" in wb


@pytest.mark.asyncio
async def test_export_dimension_xlsx_grouped_sections(tmp_path: Path):
    class DimBridge:
        async def call(self, method: str, params: dict):
            return {"status": "success", "message": "found 4 dimension(s)",
                    "dimensions": _op_dim_rows()}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv",
            {"path": "insp.xlsx", "group_by": "op", "fmt": "xlsx"})

    assert result.is_error is False
    assert "2 section(s)" in result.structured_content["message"]
    out = tmp_path / "insp.xlsx"
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    # one bold section row per op group, unassigned last
    assert "op=10 - 2 item(s)" in sheet
    assert "op=20 - 1 item(s)" in sheet
    assert "op=unassigned - 1 item(s)" in sheet
    assert "frozen" not in sheet  # sectioned layout scrolls free
    # the header row is written once at the top - sections carry their own
    # bold title row instead of repeating the column headers
    assert sheet.count("<t>name</t>") == 1


@pytest.mark.asyncio
async def test_export_dimension_xlsx_appends_suffix(tmp_path: Path):
    # a bare path gets .xlsx appended so the bytes match what Excel opens
    class DimBridge:
        async def call(self, method: str, params: dict):
            return {"status": "success", "message": "found 1 dimension(s)",
                    "dimensions": _dim_rows()[:1]}

    server = create_server(DimBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_dimension_csv", {"path": "insp", "fmt": "xlsx"})

    assert result.is_error is False
    assert (tmp_path / "insp.xlsx").exists()


# ---- shift 32: shared xlsx writer + BOM/hole xlsx + inspection table -------

def test_normalize_xlsx_path_variants():
    from nx_mcp.certified import _normalize_xlsx_path

    # .csv swapped, bare path appended, .xlsx kept case-insensitively
    assert _normalize_xlsx_path("out/bom.csv").endswith("bom.xlsx")
    assert _normalize_xlsx_path("out/bom") == "out/bom.xlsx"
    assert _normalize_xlsx_path("out/bom.xlsx") == "out/bom.xlsx"
    assert _normalize_xlsx_path("out/bom.CSV").endswith("bom.xlsx")


@pytest.mark.asyncio
async def test_export_bom_csv_xlsx(tmp_path: Path):
    class BomBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_assembly"
            return {"status": "success", "message": "found 2 row(s)", "rows": [
                {"level": 1, "name": "SHAFT_ASSY", "display_name": "SHAFT_ASSY",
                 "part_path": "u:/a.prt", "children": 1, "qty": 1,
                 "attributes": {"材料": "45钢", "图号": "JX-01"}},
                {"level": 2, "name": "CLAMP_A", "display_name": "CLAMP_A",
                 "part_path": "u:/b.prt", "children": 0, "qty": 2,
                 "attributes": {"MATERIAL": "Q235", "DB_PART_NO": "JX-02"}},
            ]}

    server = create_server(BomBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_bom_csv", {"path": "bom.csv", "fmt": "xlsx"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["path"].endswith("bom.xlsx")  # .csv swapped, message truthful
    assert "exported 2 BOM row(s)" in sc["message"] and "(xlsx)" in sc["message"]
    out = tmp_path / "bom.xlsx"
    assert out.exists()
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "明细表" in wb
    assert "drawing_no" in sheet  # bold frozen header
    assert "JX-02" in sheet and "45钢" in sheet  # attr lookups still work
    assert "frozen" in sheet
    # numbers are numeric cells: qty 2 in F3 (row 2 = first data row)
    assert '<c r="F3" s="0"><v>2</v></c>' in sheet


@pytest.mark.asyncio
async def test_export_process_card_xlsx(tmp_path: Path):
    class AttrBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_attributes"
            return {
                "status": "success",
                "message": "found 9 attribute(s)",
                "attributes": {
                    "名称": "阶梯轴",
                    "图号": "JX-01",
                    "材料": "45钢",
                    "OP5_NAME": "备料",
                    "OP5_CONTENT": "下料 φ50×250",
                    "OP10_NAME": "车",
                    "OP10_CONTENT": "车两端面",
                    "OP10_MACHINE": "CA6140",
                    "OP10_装夹": "三爪卡盘",
                },
            }

    server = create_server(AttrBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_card", {"path": "card.csv", "format": "xlsx"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["path"].endswith("card.xlsx")  # .csv swapped, message truthful
    assert "exported 2 operation(s)" in sc["message"]
    assert "(xlsx)" in sc["message"]
    out = tmp_path / "card.xlsx"
    assert out.exists()
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "工序卡" in wb
    # printable card: bold title + bold part-info line + bold column header
    assert "机械加工工艺卡片" in sheet
    assert "零件名称: 阶梯轴 | 图号: JX-01 | 材料: 45钢" in sheet
    assert "工序号" in sheet and "单件工时" in sheet
    assert "备料" in sheet and "三爪卡盘" in sheet  # Chinese field key reads back
    # ops sort numerically: OP5 is the first data row (row 4 = after the three
    # bold layout rows), and 工序号 is a numeric cell
    assert '<c r="A4" s="0"><v>5</v></c>' in sheet
    assert '<c r="A5" s="0"><v>10</v></c>' in sheet


@pytest.mark.asyncio
async def test_export_process_card_no_ops_mcp_envelope(tmp_path: Path):
    # the NX_NO_PROCESS_OPS code must survive to the MCP error text (the
    # worker-thread NXToolError is converted to the same JSON envelope the
    # other exporters raise) - live 2026-11-17 caught the generic wrapper
    class AttrBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_attributes"
            return {"status": "success", "message": "found 1 attribute(s)",
                    "attributes": {"名称": "轴"}}

    server = create_server(AttrBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_card", {"path": "card", "format": "xlsx"})

    assert result.is_error is True
    assert "NX_NO_PROCESS_OPS" in result.content[0].text
    assert not (tmp_path / "card.xlsx").exists()


# ---- 模型侧符号螺纹 (nx_create_symb_thread, shift 43) ------------------------

@pytest.mark.asyncio
async def test_create_symb_thread_roundtrip():
    bridge = RecordingBridge(
        {
            "status": "success",
            "thread_tag": 43805,
            "feature_name": "符号螺纹(2)",
            "cyl_face": 44359,
            "start_face": 44361,
            "callout": "M30_X_1.0",
            "form": "GB193",
            "length_flag": 0,
            "axis": [0.0, 0.0, -1.0],
            "message": "symbolic thread created on face 0 (callout=M30_X_1.0)",
        }
    )
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M30_X_1.0", "length": "10"})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_symb_thread"
    assert params["body_id"] == "BODY_2" and params["cyl_face"] == 0
    assert params["callout"] == "M30_X_1.0" and params["length"] == "10"
    assert params["lf"] == "fixed" and params["hand"] == "rh"
    content = result.structured_content
    assert content["thread_tag"] == 43805
    assert content["feature_name"] == "符号螺纹(2)"
    assert content["length_flag"] == 0
    assert content["axis"] == [0.0, 0.0, -1.0]


@pytest.mark.asyncio
async def test_create_symb_thread_error_texts_pass_through():
    # the loader carries the UF_get_fail_message text plus hints; the three
    # live-known causes must survive to the MCP error envelope
    causes = [
        "Invalid thread table entry.",
        "Threads overlapped.",
        "No target solid defined.",
    ]
    for text_msg in causes:
        class RejectBridge:
            async def call(self, method, params):
                raise NXToolError(
                    "NX_LOADER_ERROR",
                    "create_symb_thread failed ret=0x%x: %s" % (672178, text_msg))
        server = create_server(RejectBridge(), Workspace(Path(".")))
        async with Client(server) as client:
            result = await client.call_tool(
                "nx_create_symb_thread",
                {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
                 "callout": "M30_X_1.0"})
        assert result.is_error is True, text_msg
        # the loader assembles the hint (delete/nx_delete_feature/type-16)
        # C#-side; this fake bridge only proves the cause text survives
        assert text_msg in result.content[0].text, text_msg


# ---- 50 班：nx_create_symb_thread callout 表值预校验联动 ---------------------

def _symb_thread_ok_response():
    return {
        "status": "success",
        "thread_tag": 43805,
        "feature_name": "符号螺纹(2)",
        "cyl_face": 44359,
        "start_face": 44361,
        "callout": "M30_X_1.0",
        "form": "GB193T",
        "length_flag": 0,
        "axis": [0.0, 0.0, -1.0],
        "message": "symbolic thread created on face 0 (callout=M30_X_1.0)",
    }


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_message(tmp_path: Path):
    # 命中本族：解出的表值进消息（族/单位/大径/小径），base_dir 不进 bridge
    base = _make_thread_tables(tmp_path)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M30_X_1.0", "form": "GB193T",
             "base_dir": str(base)})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_symb_thread"
    assert "base_dir" not in params          # 预校验数据源只留在 Python 层
    msg = result.structured_content["message"]
    assert ("callout table: family GB193T (mm table) major 30.000"
            " minor 28.917") in msg
    assert "DIFFERING" not in msg            # 本族独有拼写——零噪音


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_caution(tmp_path: Path):
    # 跨族异值 caution：同代号多族不同表值（49 班 live 形态）——成功创建但
    # 消息点名其他族取值，NX 用 form= 的值这一选择永远可见
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_AMBIG_DIFF_DAT)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M6_X_1", "form": "Metric",
             "base_dir": str(base)})

    assert result.is_error is False
    msg = result.structured_content["message"]
    assert ("callout table: family Metric (mm table) major 6.000"
            " minor 4.891") in msg
    assert ("note: callout 'M6_X_1' is also spelled in WrongT(major=6.000"
            " minor=4.917) with DIFFERING table values - NX will use"
            " form=Metric") in msg


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_inch_family_raw(tmp_path: Path):
    # 英制族表值原样回显（NX 读自己的表，预校验绝不换算单位）
    base = _make_thread_tables(tmp_path)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "1/8-NPT", "form": "NPTT", "base_dir": str(base)})

    assert result.is_error is False
    assert ("callout table: family NPTT (in table) major 0.4050"
            " minor 0.3339") in result.structured_content["message"]


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_miss_names_family(tmp_path: Path):
    # 本族缺失但别族拼写：报错点名别族表值（拼写修正 or form= 二选一指引），
    # bridge 零调用——错误流量止步 Python 层，不产生 NX 写
    base = _make_thread_tables(tmp_path)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M6_X_1", "form": "GB193T",
             "base_dir": str(base)})

    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_THREAD_PARAMS" in text
    assert ("not in thread-table family 'GB193T'") in text
    assert "IS spelled in Metric(major=6.000 minor=4.891)" in text
    assert bridge.calls == []                # 零 NX 流量实锤


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_unknown_callout(tmp_path: Path):
    # 全族皆无：指路 nx_list_thread_callouts，零 NX 写流量
    base = _make_thread_tables(tmp_path)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M99_X_9", "form": "GB193T",
             "base_dir": str(base)})

    assert result.is_error is True
    text = result.content[0].text
    assert "in no thread-table family" in text
    assert "nx_list_thread_callouts" in text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_unknown_family(tmp_path: Path):
    # 未知 form=：报错附全家清单，零 NX 写流量
    base = _make_thread_tables(tmp_path)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M6_X_1.0", "form": "GB1959",
             "base_dir": str(base)})

    assert result.is_error is True
    text = result.content[0].text
    assert "unknown thread-table family 'GB1959' (form=)" in text
    assert "GB193T(3)" in text and "Metric(2)" in text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_create_symb_thread_callout_precheck_downgrades(tmp_path: Path,
                                                             monkeypatch):
    # 表不可读（无 UGII_BASE_DIR、base_dir 空）→ 静默降级：create 照常
    # 进 bridge，消息不带预校验注记——参考表缺失绝不阻塞建模
    monkeypatch.delenv("UGII_BASE_DIR", raising=False)
    bridge = RecordingBridge(_symb_thread_ok_response())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_symb_thread",
            {"body_id": "BODY_2", "cyl_face": 0, "start_face": 2,
             "callout": "M30_X_1.0", "form": "GB193T"})

    assert result.is_error is False
    assert len(bridge.calls) == 1
    assert "callout table" not in result.structured_content["message"]


# ---- 工序汇总表 (nx_export_process_summary, shift 41) -----------------------

def test_parse_time_min_units():
    from nx_mcp.certified import _parse_time_min
    assert _parse_time_min("30") == (30.0, True)          # bare -> assumed min
    assert _parse_time_min("1.5h") == (90.0, False)
    assert _parse_time_min("2小时") == (120.0, False)
    assert _parse_time_min("20min") == (20.0, False)
    assert _parse_time_min("45分") == (45.0, False)
    assert _parse_time_min("90s") == (1.5, False)
    assert _parse_time_min("0.5H") == (30.0, False)       # case-insensitive
    assert _parse_time_min("abc") == (None, False)
    assert _parse_time_min("") == (None, False)


@pytest.mark.asyncio
async def test_export_process_summary_xlsx(tmp_path: Path):
    class AttrBridge:
        def __init__(self):
            self.calls: list[tuple[str, dict]] = []

        async def call(self, method, params):
            self.calls.append((method, params))
            return {"status": "success", "message": "found 13 attribute(s)",
                    "attributes": {
                        "名称": "阶梯轴", "图号": "JX-41",
                        "OP5_NAME": "备料", "OP5_TIME": "30",
                        "OP5_TOOL": "锯床", "OP5_MACHINE": "G4025",
                        "OP10_NAME": "车", "OP10_TIME": "1.5h",
                        "OP10_TOOL": "CNMG1204", "OP10_MACHINE": "CA6140",
                        "OP20_NAME": "精车", "OP20_TIME": "20min",
                        "OP20_TOOL": "CNMG1204", "OP20_MACHINE": "CA6140",
                    }}

    bridge = AttrBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_summary", {"path": "sum.csv", "format": "xlsx"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["ops_total"] == 3
    assert sc["time_parsed"] == 3
    assert sc["time_total_min"] == 140.0                  # 30 + 90 + 20
    kinds = {r["kind"]: r for r in sc["rows"]}
    assert kinds["工时"]["detail"].startswith("140.0 分")
    tools = [(r["name"], r["op_count"], r["detail"])
             for r in sc["rows"] if r["kind"] == "刀具"]
    assert tools == [("CNMG1204", 2, "10,20"), ("锯床", 1, "5")]
    machines = [(r["name"], r["detail"])
                for r in sc["rows"] if r["kind"] == "设备"]
    assert machines == [("CA6140", "10,20"), ("G4025", "5")]
    assert "未带单位" in sc["message"]        # bare "30" assumption surfaced
    # .csv swapped to .xlsx by the same path normalizer as the card
    assert sc["path"].endswith("sum.xlsx")
    with zipfile.ZipFile(tmp_path / "sum.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "类别" in sheet and "CNMG1204" in sheet and "140.0" in sheet
    assert bridge.calls == [("nx_list_attributes", {})]


@pytest.mark.asyncio
async def test_export_process_summary_bad_time_warning(tmp_path: Path):
    # unparseable time is a named warning and stays out of the total
    class AttrBridge:
        async def call(self, method, params):
            return {"status": "success", "message": "found 4 attribute(s)",
                    "attributes": {
                        "OP10_NAME": "车", "OP10_TIME": "约30分钟",
                        "OP20_NAME": "铣", "OP20_TIME": "45",
                    }}

    server = create_server(AttrBridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_summary", {"path": "sum.txt", "format": "text"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["time_parsed"] == 1
    assert sc["time_total_min"] == 45.0
    assert "OP10" in sc["message"] and "未计入合计" in sc["message"]
    assert (tmp_path / "sum.txt").exists()


@pytest.mark.asyncio
async def test_export_process_summary_no_ops_envelope(tmp_path: Path):
    class AttrBridge:
        async def call(self, method, params):
            return {"status": "success", "message": "found 1 attribute(s)",
                    "attributes": {"名称": "轴"}}

    server = create_server(AttrBridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_summary", {"path": "sum", "format": "xlsx"})

    assert result.is_error is True
    assert "NX_NO_PROCESS_OPS" in result.content[0].text


# ---- 工序卡嵌入工序简图 (nx_export_process_card images=, shift 39) ----------

def _tiny_png(rgb: tuple[int, int, int] = (255, 0, 0)) -> bytes:
    """A valid 1x1 RGB PNG built with stdlib zlib - the writer embeds the
    bytes verbatim, so the assertions compare against this exact payload."""
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes([0]) + bytes(rgb))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


_CARD_ATTRS = {
    "名称": "阶梯轴",
    "图号": "JX-01",
    "OP5_NAME": "备料",
    "OP5_CONTENT": "下料 φ50×250",
    "OP10_NAME": "车",
    "OP10_CONTENT": "车两端面",
    "OP10_MACHINE": "CA6140",
}


def _attr_bridge() -> "object":
    class AttrBridge:
        def __init__(self):
            self.calls: list[tuple[str, dict]] = []

        async def call(self, method: str, params: dict):
            self.calls.append((method, params))
            assert method == "nx_list_attributes"
            return {"status": "success", "message": "found 7 attribute(s)",
                    "attributes": dict(_CARD_ATTRS)}

    return AttrBridge()


@pytest.mark.asyncio
async def test_export_process_card_xlsx_embedded_images(tmp_path: Path):
    # images= embeds the op sketches into the card: a trailing 简图 column,
    # the image bytes verbatim under xl/media, one oneCellAnchor per op row
    # (0-based col 8, sheet rows 3/4), the anchor rows raised to sketch
    # height, and the drawing/content-type plumbing all present.
    p1 = tmp_path / "op_5.png"
    p2 = tmp_path / "op_10.png"
    png1, png2 = _tiny_png((255, 0, 0)), _tiny_png((0, 128, 0))
    p1.write_bytes(png1)
    p2.write_bytes(png2)

    server = create_server(_attr_bridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_card",
            {"path": "card.xlsx", "format": "xlsx",
             "images": "5=%s,10=%s" % (p1, p2)})

    assert result.is_error is False
    sc = result.structured_content
    assert "exported 2 operation(s)" in sc["message"]
    assert "+2 embedded image(s)" in sc["message"]

    out = tmp_path / "card.xlsx"
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        drawing = zf.read("xl/drawings/drawing1.xml").decode("utf-8")
        drels = zf.read("xl/drawings/_rels/drawing1.xml.rels").decode("utf-8")
        srels = zf.read("xl/worksheets/_rels/sheet1.xml.rels").decode("utf-8")
        ct = zf.read("[Content_Types].xml").decode("utf-8")
        assert zf.read("xl/media/image1.png") == png1
        assert zf.read("xl/media/image2.png") == png2

    assert "xl/media/image1.png" in names and "xl/media/image2.png" in names
    # trailing 简图 column on the header row, ops still numeric at A4/A5
    assert "简图" in sheet
    assert '<c r="A4" s="0"><v>5</v></c>' in sheet
    assert '<c r="A5" s="0"><v>10</v></c>' in sheet
    # both op rows carry the sketch height; the info/header rows do not
    assert '<row r="4" ht="114" customHeight="1">' in sheet
    assert '<row r="5" ht="114" customHeight="1">' in sheet
    assert 'ht="114"' not in sheet.split('<row r="3"')[0]
    # worksheet points at the drawing; anchors target col 8, sheet rows 3/4
    assert '<drawing r:id="rId1"/>' in sheet
    assert 'Target="../drawings/drawing1.xml"' in srels
    assert 'Target="../media/image1.png"' in drels
    assert 'Target="../media/image2.png"' in drels
    assert drawing.count("<xdr:oneCellAnchor>") == 2
    assert "<xdr:col>8</xdr:col>" in drawing
    assert "<xdr:row>3</xdr:row>" in drawing and "<xdr:row>4</xdr:row>" \
        in drawing
    assert 'r:embed="rId1"' in drawing and 'r:embed="rId2"' in drawing
    assert "/xl/drawings/drawing1.xml" in ct and 'Extension="png"' in ct


@pytest.mark.asyncio
async def test_export_process_card_images_bad_params(tmp_path: Path):
    # format mismatch, missing file, tif extension, non-numeric key,
    # duplicate key - all NX_BAD_TOOL_PARAMS before any NX traffic
    p1 = tmp_path / "op_5.png"
    p1.write_bytes(_tiny_png())

    bridge = _attr_bridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        cases = [
            {"format": "text", "images": "5=%s" % p1},
            {"format": "csv", "images": "5=%s" % p1},
            {"format": "xlsx", "images": "5=%s" % (tmp_path / "nope.png")},
            {"format": "xlsx", "images": "5=%s" % (tmp_path / "op_5.tif")},
            {"format": "xlsx", "images": "钻=%s" % p1},
            {"format": "xlsx", "images": "5=%s,5=%s" % (p1, p1)},
            {"format": "xlsx", "images": "5="},
            {"format": "xlsx", "images": "=op_5.png"},
        ]
        for params in cases:
            result = await client.call_tool(
                "nx_export_process_card",
                {"path": "card.xlsx", **params})
            assert result.is_error is True, params
            assert "NX_BAD_TOOL_PARAMS" in result.content[0].text, params
    assert not (tmp_path / "card.xlsx").exists()
    # zero traffic: the parameter gate runs before nx_list_attributes
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_export_process_card_images_unattached_warning(tmp_path: Path):
    # an image keyed to an op with no card row is a named warning and is
    # NOT embedded (no media part, no drawing) - export still succeeds
    p1 = tmp_path / "op_99.png"
    p1.write_bytes(_tiny_png())

    server = create_server(_attr_bridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_process_card",
            {"path": "card.xlsx", "format": "xlsx", "images": "99=%s" % p1})

    assert result.is_error is False
    sc = result.structured_content
    assert "image for op 99 not attached - no OP99 row on the card" \
        in sc["message"]
    assert "embedded image(s)" not in sc["message"]
    with zipfile.ZipFile(tmp_path / "card.xlsx") as zf:
        assert not [n for n in zf.namelist() if n.startswith("xl/media/")]
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "简图" not in sheet and "<drawing" not in sheet


@pytest.mark.asyncio
async def test_export_hole_table_xlsx_grouped(tmp_path: Path):
    # shift 33: op tags flow from nx_list_holes rows into the grouped xlsx
    class HoleBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_holes"
            return {"status": "success", "message": "found 3", "holes": [
                {"kind": "hole", "diameter": 8.0, "x": 10.0, "y": 20.0,
                 "z": 5.0, "depth": 15.0, "face_index": 3, "full_wall": True,
                 "op": "20"},
                {"kind": "hole", "diameter": 8.0, "x": 30.0, "y": 20.0,
                 "z": 5.0, "depth": 15.0, "face_index": 4, "full_wall": True,
                 "op": "10"},
                {"kind": "hole", "diameter": 10.5, "x": 50.0, "y": 20.0,
                 "z": 5.0, "depth": 12.0, "face_index": 6,
                 "full_wall": False},
            ]}

    server = create_server(HoleBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_hole_table_csv",
            {"path": "holes.csv", "group_by": "op", "fmt": "xlsx"})

    assert result.is_error is False
    msg = result.structured_content["message"]
    assert "2 tagged in 2 group(s)" in msg
    out = tmp_path / "holes.xlsx"
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    # one bold section row per op group, unassigned last (holes renumbered
    # inside their group)
    assert "op=10 - 1 hole(s)" in sheet
    assert "op=20 - 1 hole(s)" in sheet
    assert "op=unassigned - 1 hole(s)" in sheet
    assert "frozen" not in sheet


@pytest.mark.asyncio
async def test_export_hole_table_csv_xlsx(tmp_path: Path):
    class HoleBridge:
        async def call(self, method: str, params: dict):
            assert method == "nx_list_holes"
            return {"status": "success", "message": "found 2", "holes": [
                {"kind": "hole", "diameter": 8.0, "x": 10.0, "y": 20.0,
                 "z": 5.0, "depth": 15.0, "face_index": 3, "full_wall": True},
                {"kind": "hole", "diameter": 10.5, "x": 30.0, "y": 20.0,
                 "z": 5.0, "depth": 12.0, "face_index": 4,
                 "full_wall": False},
                {"kind": "boss", "diameter": 20.0, "x": 0.0, "y": 0.0,
                 "z": 0.0, "depth": 10.0, "face_index": 9, "full_wall": True},
            ]}

    server = create_server(HoleBridge(), Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_hole_table_csv", {"path": "holes", "fmt": "xlsx"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["path"].endswith("holes.xlsx")  # bare path got the suffix
    msg = sc["message"]
    assert "exported 2 hole(s)" in msg and "(xlsx)" in msg
    assert "by dia: d8x1 d10.5x1" in msg  # bosses excluded from the totals
    assert "1 partial wall row(s)" in msg
    out = tmp_path / "holes.xlsx"
    with zipfile.ZipFile(out) as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "孔表" in wb
    assert "dia_mm" in sheet
    # dia 8.0 is a numeric cell in B2, hole_no 1 numeric in A2
    assert '<c r="A2" s="0"><v>1</v></c>' in sheet
    assert '<c r="B2" s="0"><v>8.0</v></c>' in sheet


def _insp_bridge(dims: list[str]) -> "DimTableBridge":
    return DimTableBridge(dims)


class DimTableBridge:
    """Two-method bridge: dimension list + one fixed table response."""

    def __init__(self, dims: list[str]):
        self.dims = dims
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method: str, params: dict):
        self.calls.append((method, params))
        if method == "nx_list_dimensions":
            return {"status": "success", "message": "found %d dimension(s)"
                    % len(self.dims), "dimensions": self.dims}
        assert method == "nx_create_table"
        return {"status": "success", "rows": 5, "cols": 5, "note_tag": 42,
                "tables_after": 3, "cell_echo": "NO", "font": "font=none",
                "message": "table 5x7 created"}


@pytest.mark.asyncio
async def test_inspection_table_basic_cells():
    bridge = DimTableBridge(_dim_rows())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table", {"pos_x": 120.0, "pos_y": 30.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["rows_exported"] == 4 and sc["cols"] == 5  # 5-col NX12 ceiling
    assert sc["dims_total"] == 4
    assert sc["names_replaced"] == 0 and sc["names_sanitized"] == 0
    assert sc["cell_echo"] == "NO"
    assert sc["note_tag"] == 42

    method, params = bridge.calls[1]
    assert method == "nx_create_table"
    rows = params["cells"].split("|")
    assert rows[0] == "NO,NAME,SIZE_TOL,FIT,OP"
    # drawing order preserved without group_by, nominal+deviations merged
    # into SIZE_TOL the way the drawing annotates it
    assert rows[1] == "1,AXLE_H7,25 +0.021/0,H7,"
    assert rows[2] == "2,axle_g6,25 -0.007/-0.02,g6,"
    assert rows[3].startswith("3,LEN_120,120 +0.1/-0.1,")
    assert params["header"] is True
    assert "allow_cjk" not in params  # ASCII-only sheet, no flag needed
    assert "placed 4 dimension(s) as a 5-row inspection table" in sc["message"]


@pytest.mark.asyncio
async def test_inspection_table_group_by_op_order():
    bridge = DimTableBridge(_op_dim_rows())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table",
            {"pos_x": 120.0, "pos_y": 30.0, "group_by": "op"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["op_groups"] == 3  # OP10 / OP20 / unassigned
    method, params = bridge.calls[1]
    rows = params["cells"].split("|")
    # tagged ops ascending (OP10 rows first), untagged LEN_120 last
    assert rows[1] == "1,DIA_10,10 +0.02/-0.02,,10"
    assert rows[2].startswith("2,FACE_DA,40 +0.03/0,,10")
    assert rows[3].startswith("3,AXLE_H7,25 +0.021/0,H7,20")
    assert rows[4].startswith("4,LEN_120,120 +0.1/-0.1,,")  # no op tag


@pytest.mark.asyncio
async def test_inspection_table_cjk_name_placeholder():
    # note: '|' cannot appear in a dimension name - the loader wire format
    # itself is pipe-separated (_parse_dimension_item), so only ',' needs
    # the rewrite in practice; the '|' case stays defensive.
    bridge = DimTableBridge([
        "ENTITY 26 1 1|MCP_DIMENSION|size=25|tol=0.021/0|BilateralTwoLines",
        "ENTITY 26 2 1|直径10|size=10|tol=0.02/-0.02|BilateralTwoLines",
        "ENTITY 26 3 1|A,B|size=8|tol=0.1/-0.1|BilateralTwoLines",
    ])
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table", {"pos_x": 10.0, "pos_y": 10.0})

    assert result.is_error is False
    sc = result.structured_content
    # CJK name -> DIM<no> placeholder; ',' rewritten - both counted loudly
    assert sc["names_replaced"] == 1
    assert sc["names_sanitized"] == 1
    method, params = bridge.calls[1]
    rows = params["cells"].split("|")
    assert rows[2] == "2,DIM2,10 +0.02/-0.02,,"
    assert rows[3] == "3,A;B,8 +0.1/-0.1,,"
    assert "allow_cjk=True" in sc["message"]


@pytest.mark.asyncio
async def test_inspection_table_allow_cjk_passthrough():
    bridge = DimTableBridge([
        "ENTITY 26 1 1|孔径10|size=10|tol=0.02/-0.02|BilateralTwoLines",
    ])
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table",
            {"pos_x": 10.0, "pos_y": 10.0, "allow_cjk": True})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["names_replaced"] == 0
    method, params = bridge.calls[1]
    assert params["allow_cjk"] is True  # forwarded so the loader stores CJK
    assert "孔径10" in params["cells"]


@pytest.mark.asyncio
async def test_inspection_table_include_name_false():
    bridge = DimTableBridge(_dim_rows()[:1])
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table",
            {"pos_x": 10.0, "pos_y": 10.0, "include_name": False})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["cols"] == 4
    method, params = bridge.calls[1]
    rows = params["cells"].split("|")
    assert rows[0] == "NO,SIZE_TOL,FIT,OP"
    assert rows[1] == "1,25 +0.021/0,H7,"


@pytest.mark.asyncio
async def test_inspection_table_row_cap_errors():
    # 51 data rows + header exceed the 50-row tabular note cap - the list
    # must never be truncated to fit; no table call goes out.
    dims = ["ENTITY 26 %d 1|DIM_%d|size=%d|tol=0.1/-0.1|BilateralTwoLines"
            % (i, i, i) for i in range(51)]
    bridge = DimTableBridge(dims)
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table", {"pos_x": 10.0, "pos_y": 10.0})

    assert result.is_error is True
    assert "NX_TABLE_TOO_MANY_ROWS" in result.content[0].text
    assert [m for m, _ in bridge.calls] == ["nx_list_dimensions"]


@pytest.mark.asyncio
async def test_inspection_table_filter_no_match_errors():
    bridge = DimTableBridge(_dim_rows())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_inspection_table",
            {"pos_x": 10.0, "pos_y": 10.0, "fit_code": "Z9"})

    assert result.is_error is True
    assert "NX_NO_DIMENSIONS_MATCH" in result.content[0].text
    assert "4" in result.content[0].text  # pre-filter count in the message
    assert [m for m, _ in bridge.calls] == ["nx_list_dimensions"]


@pytest.mark.asyncio
async def test_export_pdf_resolves_workspace_path(tmp_path: Path):
    # shift 32: nx_export_pdf was the one export passing the raw string
    # through - a relative path landed in the NX process's working
    # directory (success message, file elsewhere). It must resolve against
    # the workspace like step/iges/image/dwg do.
    bridge = RecordingBridge({"status": "success", "message": "exported 1 page(s)"})
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_pdf", {"path": "pkg.pdf"})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_export_pdf"
    resolved = params["path"].replace("\\", "/").lower()
    assert resolved.endswith("pkg.pdf") and str(tmp_path).lower().replace("\\", "/") in resolved


@pytest.mark.asyncio
async def test_set_attribute_dimension_route_passthrough():
    # the dim batch token crosses to the bridge verbatim as dimension_id;
    # the expansion / all-or-nothing resolution happens loader-side.
    bridge = RecordingBridge({"status": "success", "message":
                              "set OP on 2 dimension(s)"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_attribute",
            {"name": "OP", "value": "10", "dimension_id": "dim:0,2-3"})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_set_attribute"
    assert params["name"] == "OP"
    assert params["value"] == "10"
    assert params["dimension_id"] == "dim:0,2-3"


@pytest.mark.asyncio
async def test_set_attribute_part_route_unchanged():
    # no dimension_id -> the part-level call keeps its old shape
    bridge = RecordingBridge({"status": "success", "message": "set 名称 = 轴"})
    server = create_server(bridge)

    async with Client(server) as client:
        await client.call_tool(
            "nx_set_attribute", {"name": "名称", "value": "轴"})

    method, params = bridge.calls[0]
    assert method == "nx_set_attribute"
    assert params["dimension_id"] == ""


@pytest.mark.asyncio
async def test_set_dimension_fit_batch_passthrough():
    # batch addressing: the comma token crosses to the bridge verbatim;
    # the expansion / all-or-nothing resolution happens loader-side.
    bridge = RecordingBridge({"status": "success", "message": "fit set",
                              "dimension": "dim:0,2,5"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_set_dimension_fit",
            {"dimension_id": "dim:0,2,5", "fit_code": "H7"})

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_set_dimension_fit"
    assert params["dimension_id"] == "dim:0,2,5"
    assert params["fit_code"] == "H7"



# ---- 工序简图批量出图 (nx_list_op_faces + nx_export_op_images, shift 35) ----

_BODY_COLOR = 93  # the fake part's body default the paint echoes read back


class OpImagesBridge:
    """Scripted bridge: nx_list_op_faces rows, set_color/export echoes with
    per-face before/after read-backs (the real loader echoes every target).

    fail_export_path makes the image export raise on the matching path;
    bad_restore makes the restore repaint echo a WRONG after color - used
    to prove a restore failure never masquerades as success."""

    def __init__(self, rows: list[dict], fail_export_path: str | None = None,
                 bad_restore: bool = False):
        self.rows = rows
        self.fail_export_path = fail_export_path
        self.bad_restore = bad_restore
        self.calls: list[tuple[str, dict]] = []

    def _face_targets(self, faces_csv: str, before: int, after: int):
        targets = [{"kind": "body", "index": -1, "tag": 1,
                    "before": _BODY_COLOR, "after": _BODY_COLOR,
                    "changed": False}]
        for f in str(faces_csv).split(","):
            targets.append({"kind": "face", "index": int(f), "tag": 100,
                            "before": before, "after": after,
                            "changed": before != after})
        return targets

    async def call(self, method: str, params: dict):
        self.calls.append((method, params))
        if method == "nx_list_op_faces":
            return {
                "status": "success",
                "count": len(self.rows),
                "bodies_scanned": 1,
                "unregistered": 0,
                "op_values": sorted({r["op"] for r in self.rows}),
                "rows": self.rows,
                "message": "found %d op face(s)" % len(self.rows),
            }
        if method == "nx_set_color":
            bid = params["body_id"]
            faces_csv = str(params.get("faces", "") or "")
            if params.get("reset"):
                # inherit route: the resolved body color is echoed, faces
                # read back at it (single face_index form)
                fi = int(params.get("face_index", -1))
                return {"status": "success", "color": _BODY_COLOR,
                        "color_name": "Gray", "rgb": [0.5, 0.5, 0.5],
                        "body_id": bid, "mode": "reset",
                        "count": 1 if fi >= 0 else 0,
                        "targets": self._face_targets(str(fi), 0, _BODY_COLOR),
                        "message": "reset"}
            after = int(str(params["color"]))
            # a restore call paints back to the body default with faces= set
            is_restore = (faces_csv
                          and str(params["color"]) == str(_BODY_COLOR))
            if self.bad_restore and is_restore:
                after = _BODY_COLOR + 6  # wrong read-back -> restore failure
            return {"status": "success", "color": after,
                    "color_name": "Red", "rgb": [1.0, 0.0, 0.0],
                    "body_id": bid, "mode": "faces",
                    "count": len(faces_csv.split(",")) if faces_csv else 1,
                    "targets": self._face_targets(
                        faces_csv, _BODY_COLOR,
                        after if faces_csv else _BODY_COLOR),
                    "message": "painted"}
        if method == "nx_export_image":
            if self.fail_export_path and params["path"].endswith(
                    self.fail_export_path):
                raise RuntimeError("export boom")
            return {"status": "success", "path": params["path"],
                    "message": "exported 1234 bytes"}
        raise AssertionError("unexpected method " + method)


_OP_ROWS = [
    {"body_id": "BODY_1", "face_index": 3, "tag": 101, "op": "10"},
    {"body_id": "BODY_1", "face_index": 4, "tag": 102, "op": "5"},
    {"body_id": "BODY_1", "face_index": 7, "tag": 103, "op": "钻"},
]


@pytest.mark.asyncio
async def test_list_op_faces_contract_passthrough():
    calls: list[tuple[str, dict]] = []

    class Bridge:
        async def call(self, method: str, params: dict):
            calls.append((method, params))
            return {"status": "success", "count": 2, "bodies_scanned": 1,
                    "unregistered": 3,
                    "op_values": ["10", "5"],
                    "rows": [
                        {"body_id": "BODY_1", "face_index": 3, "tag": 9,
                         "op": "10"},
                        {"body_id": "BODY_2", "face_index": 1, "tag": 10,
                         "op": "5"},
                    ],
                    "message": "found 2 op-tagged face(s)"}

    server = create_server(Bridge(), Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_list_op_faces", {"body_id": "BODY_1"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["count"] == 2 and sc["unregistered"] == 3
    assert [r["op"] for r in sc["rows"]] == ["10", "5"]
    assert sc["rows"][0]["body_id"] == "BODY_1"
    method, params = calls[0]
    assert method == "nx_list_op_faces" and params == {"body_id": "BODY_1"}


@pytest.mark.asyncio
async def test_export_op_images_happy_path(tmp_path: Path):
    # ops sort numerically (5 < 10) with non-numeric tags after; each op is
    # paint -> export -> exact-restore (original colors from the paint
    # echo), and the CJK op value falls back to an ordinal filename.
    bridge = OpImagesBridge(_OP_ROWS)
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["total"] == 3
    assert [img["op"] for img in sc["images"]] == ["5", "10", "钻"]
    assert [img["color"] for img in sc["images"]] == [186, 36, 211]
    assert all(img["color_name"] == "Red" for img in sc["images"])
    assert [Path(img["path"]).name for img in sc["images"]] == \
        ["op_5.png", "op_10.png", "op_3.png"]
    assert all(img["bytes"] == 1234 for img in sc["images"])

    seq = [c[0] for c in bridge.calls]
    assert seq == ["nx_list_op_faces"] + ["nx_set_color", "nx_export_image",
                                          "nx_set_color"] * 3
    # paint call for op 5 (first group): palette color 186 (NX red), face 4
    paint0 = bridge.calls[1][1]
    assert paint0["color"] == "186" and paint0["body_id"] == "BODY_1"
    assert paint0["faces"] == "4"
    # the restore repaints the ORIGINAL color the paint echo carried
    restore0 = bridge.calls[3][1]
    assert restore0["color"] == str(_BODY_COLOR)
    assert restore0["faces"] == "4"
    assert not restore0.get("reset")
    # second group is op 10 with palette color 36
    paint1 = bridge.calls[4][1]
    assert paint1["color"] == "36" and paint1["faces"] == "3"
    # the message names every image
    assert "op_5.png" in sc["message"] and "op_3.png" in sc["message"]


@pytest.mark.asyncio
async def test_export_op_images_face_chunking():
    # 300 faces on one op -> the loader 256-face cap forces two paint calls
    # (256 + 44); the restore groups by original color and chunks again.
    rows = [{"body_id": "BODY_1", "face_index": i, "tag": i, "op": "10"}
            for i in range(300)]
    bridge = OpImagesBridge(rows)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["images"][0]["face_count"] == 300

    paints = [p for m, p in bridge.calls
              if m == "nx_set_color" and p["color"] == "186"]
    restores = [p for m, p in bridge.calls
                if m == "nx_set_color" and p["color"] == str(_BODY_COLOR)]
    assert len(paints) == 2 and len(restores) == 2
    assert len(paints[0]["faces"].split(",")) == 256
    assert len(paints[1]["faces"].split(",")) == 44
    assert paints[1]["faces"].split(",")[0] == "256"
    # the union of the chunks covers all 300 faces exactly once
    covered = [int(f) for p in paints for f in p["faces"].split(",")]
    assert sorted(covered) == list(range(300))


@pytest.mark.asyncio
async def test_export_op_images_no_ops_envelope():
    bridge = OpImagesBridge([])
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is True
    assert "NX_NO_OP_FACES" in result.content[0].text
    # no paint traffic happened
    assert all(m != "nx_set_color" for m, _ in bridge.calls)


@pytest.mark.asyncio
async def test_export_op_images_restore_on_failure(tmp_path: Path):
    # the export of op 10 blows up: the run stops, and the still-colored
    # group is restored (original colors) inside the NX_OP_IMAGE_FAILED
    # envelope.
    bridge = OpImagesBridge(_OP_ROWS, fail_export_path="op_10.png")
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is True
    text = result.content[0].text
    assert "NX_OP_IMAGE_FAILED" in text
    assert "op '10'" in text and "export boom" in text
    # op 5 completed (paint+export+restore) before the failure; op 10's
    # paint was followed by a restore, and no third group was touched
    seq = [c[0] for c in bridge.calls]
    assert seq == ["nx_list_op_faces",
                   "nx_set_color", "nx_export_image", "nx_set_color",
                   "nx_set_color", "nx_export_image", "nx_set_color"]
    assert bridge.calls[4][1]["color"] == "36"  # op 10 paint attempt
    assert bridge.calls[6][1]["color"] == str(_BODY_COLOR)
    assert bridge.calls[6][1]["faces"] == "3"


@pytest.mark.asyncio
async def test_export_op_images_restore_failure_surfaces(tmp_path: Path):
    # a restore read-back mismatch must NOT pass as success - the dirty
    # palette would leak into the next screenshot (live-caught class).
    bridge = OpImagesBridge(_OP_ROWS[:2], bad_restore=True)
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is True
    text = result.content[0].text
    assert "NX_OP_IMAGE_FAILED" in text
    assert "face restore did not fully take" in text
    assert "want 93" in text


@pytest.mark.asyncio
async def test_export_op_images_inherit_route_for_zero_before():
    # a face whose paint echo read before=0 (no usable original) falls back
    # to the body-inherit reset route on restore.
    rows = [{"body_id": "BODY_1", "face_index": 2, "tag": 5, "op": "10"}]
    bridge = OpImagesBridge(rows)

    orig_face_targets = bridge._face_targets

    def zero_before(faces_csv, before, after):
        t = orig_face_targets(faces_csv, before, after)
        for x in t:
            if x["kind"] == "face":
                x["before"] = 0
        return t

    bridge._face_targets = zero_before
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is False
    restores = [p for m, p in bridge.calls
                if m == "nx_set_color" and p.get("reset")]
    assert len(restores) == 1 and restores[0]["face_index"] == 2


@pytest.mark.asyncio
async def test_export_op_images_palette_rejected_before_traffic():
    bridge = OpImagesBridge(_OP_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs", "palette": "0,999"})

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert bridge.calls == []  # rejected before any NX traffic

    async with Client(server) as client:
        result2 = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs", "palette": "red"})

    assert result2.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result2.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_export_op_images_body_filter_passthrough():
    bridge = OpImagesBridge(_OP_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs", "body_id": "BODY_2"})

    method, params = bridge.calls[0]
    assert method == "nx_list_op_faces" and params["body_id"] == "BODY_2"


# ---- 工序简图多体分色 (shift 37) --------------------------------------------

_MULTIBODY_ROWS = [
    {"body_id": "BODY_1", "face_index": 3, "tag": 101, "op": "10"},
    {"body_id": "BODY_2", "face_index": 1, "tag": 102, "op": "10"},
]


@pytest.mark.asyncio
async def test_export_op_images_multibody_per_body_colors(tmp_path: Path):
    # one op on two bodies: each body gets its own palette color inside the
    # single image; body_colors echoes the per-body paint, color/color_name
    # stay the first body's paint, and the restore covers both bodies.
    bridge = OpImagesBridge(_MULTIBODY_ROWS)
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["total"] == 1
    img = sc["images"][0]
    assert img["op"] == "10"
    assert img["color"] == 186  # first body's paint (BODY_1 sorts first)
    assert img["bodies"] == ["BODY_1", "BODY_2"]
    assert [(b["body_id"], b["color"], b["face_count"])
            for b in img["body_colors"]] == \
        [("BODY_1", 186, 1), ("BODY_2", 36, 1)]
    assert all(b["color_name"] == "Red" for b in img["body_colors"])

    paints = [p for m, p in bridge.calls
              if m == "nx_set_color"
              and str(p.get("color")) != str(_BODY_COLOR)]
    assert [(p["body_id"], p["color"], p["faces"]) for p in paints] == \
        [("BODY_1", "186", "3"), ("BODY_2", "36", "1")]
    # exact restore: both bodies repaint their echoed original color
    restores = [p for m, p in bridge.calls
                if m == "nx_set_color"
                and str(p.get("color")) == str(_BODY_COLOR)]
    assert sorted((p["body_id"], p["faces"]) for p in restores) == \
        [("BODY_1", "3"), ("BODY_2", "1")]


@pytest.mark.asyncio
async def test_export_op_images_palette_runs_across_op_body_pairs():
    # the palette counter runs over (op, body) pairs, not just ops: a
    # single-body op following a two-body op picks up where the counter
    # stopped (186, 36 consumed -> 211), while a single-body-only run is
    # unchanged from shift 35 (one color per op).
    rows = [
        {"body_id": "BODY_1", "face_index": 3, "tag": 101, "op": "10"},
        {"body_id": "BODY_2", "face_index": 1, "tag": 102, "op": "10"},
        {"body_id": "BODY_1", "face_index": 5, "tag": 103, "op": "20"},
    ]
    bridge = OpImagesBridge(rows)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is False
    paints = [p for m, p in bridge.calls
              if m == "nx_set_color"
              and str(p.get("color")) != str(_BODY_COLOR)]
    assert [(p["body_id"], p["color"]) for p in paints] == \
        [("BODY_1", "186"), ("BODY_2", "36"), ("BODY_1", "211")]
    sc = result.structured_content
    assert [img["color"] for img in sc["images"]] == [186, 211]


@pytest.mark.asyncio
async def test_export_op_images_body_numeric_sort():
    # BODY_2 paints before BODY_10 (numeric order; lexicographic would put
    # BODY_10 first) and the bodies echo follows the same order.
    rows = [
        {"body_id": "BODY_10", "face_index": 2, "tag": 101, "op": "10"},
        {"body_id": "BODY_2", "face_index": 7, "tag": 102, "op": "10"},
    ]
    bridge = OpImagesBridge(rows)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images", {"dir_path": "imgs"})

    assert result.is_error is False
    img = result.structured_content["images"][0]
    assert img["bodies"] == ["BODY_2", "BODY_10"]
    assert [b["body_id"] for b in img["body_colors"]] == \
        ["BODY_2", "BODY_10"]
    assert [b["color"] for b in img["body_colors"]] == [186, 36]


# ---- 工序简图调色板定色映射 (<op>=<idx> 直查, shift 38) ----------------------

@pytest.mark.asyncio
async def test_export_op_images_palette_fixed_op_mapping(tmp_path: Path):
    # <op>=<idx> tokens pin each op to exactly its mapped color regardless
    # of the (op, body) counter - the legend stays stable across calls and
    # part revisions, and the message notes which ops were fixed.
    rows = [
        {"body_id": "BODY_1", "face_index": 3, "tag": 101, "op": "10"},
        {"body_id": "BODY_1", "face_index": 5, "tag": 103, "op": "20"},
    ]
    bridge = OpImagesBridge(rows)
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images",
            {"dir_path": "imgs", "palette": "10=186,20=36"})

    assert result.is_error is False
    sc = result.structured_content
    assert [(i["op"], i["color"]) for i in sc["images"]] == \
        [("10", 186), ("20", 36)]
    assert "fixed for op(s) 10,20" in sc["message"]
    paints = [p for m, p in bridge.calls
              if m == "nx_set_color"
              and str(p.get("color")) != str(_BODY_COLOR)]
    assert [(p["body_id"], p["color"], p["faces"]) for p in paints] == \
        [("BODY_1", "186", "3"), ("BODY_1", "36", "5")]


@pytest.mark.asyncio
async def test_export_op_images_palette_fixed_multibody_one_color(tmp_path: Path):
    # a fixed op paints ALL its bodies the one mapped color (直查表语义:
    # 工序号->色号) - per-body distinction stays the counter mode's job,
    # and body_colors echoes the shared color on every body row.
    bridge = OpImagesBridge(_MULTIBODY_ROWS)  # op 10 on BODY_1 + BODY_2
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images",
            {"dir_path": "imgs", "palette": "10=78"})

    assert result.is_error is False
    img = result.structured_content["images"][0]
    assert img["color"] == 78
    assert [(b["body_id"], b["color"]) for b in img["body_colors"]] == \
        [("BODY_1", 78), ("BODY_2", 78)]
    paints = [p for m, p in bridge.calls
              if m == "nx_set_color"
              and str(p.get("color")) != str(_BODY_COLOR)]
    assert sorted((p["body_id"], p["color"]) for p in paints) == \
        [("BODY_1", "78"), ("BODY_2", "78")]


@pytest.mark.asyncio
async def test_export_op_images_palette_fixed_partial_autofill(tmp_path: Path):
    # unmapped ops auto-fill from the default palette minus the claimed
    # colors (op 10 fixed to 186 -> op 20 takes 36, never the fixed red);
    # plain tokens keep forming the pool ahead of the auto-fill colors.
    rows = [
        {"body_id": "BODY_1", "face_index": 3, "tag": 101, "op": "10"},
        {"body_id": "BODY_1", "face_index": 5, "tag": 103, "op": "20"},
    ]
    bridge = OpImagesBridge(rows)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images",
            {"dir_path": "imgs", "palette": "10=186"})

    assert result.is_error is False
    sc = result.structured_content
    assert [(i["op"], i["color"]) for i in sc["images"]] == \
        [("10", 186), ("20", 36)]
    assert "fixed for op(s) 10 (counter: 20)" in sc["message"]

    bridge2 = OpImagesBridge(rows)
    server2 = create_server(bridge2, Workspace(Path(".")))
    async with Client(server2) as client:
        result2 = await client.call_tool(
            "nx_export_op_images",
            {"dir_path": "imgs", "palette": "186,20=36"})

    assert result2.is_error is False
    sc2 = result2.structured_content
    # op 10 unmapped takes the plain pool (186); op 20 keeps its fixed 36
    assert [(i["op"], i["color"]) for i in sc2["images"]] == \
        [("10", 186), ("20", 36)]
    assert "fixed for op(s) 20 (counter: 10)" in sc2["message"]


@pytest.mark.asyncio
async def test_export_op_images_palette_fixed_bad_params_rejected():
    # duplicate op, empty key, empty/malformed/out-of-range color - all
    # rejected with NX_BAD_TOOL_PARAMS before any NX traffic
    bridge = OpImagesBridge(_OP_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        for bad in ("10=186,10=36", "=186", "10=", "10=999", "10=0",
                    "10=red"):
            result = await client.call_tool(
                "nx_export_op_images",
                {"dir_path": "imgs", "palette": bad})
            assert result.is_error is True, bad
            assert "NX_BAD_TOOL_PARAMS" in result.content[0].text, bad
    assert bridge.calls == []  # rejected before any NX traffic


@pytest.mark.asyncio
async def test_export_op_images_palette_fixed_uncovered_op_rejected(tmp_path: Path):
    # every default color claimed by fixed entries, no plain tokens, and
    # the model still carries an unmapped op -> explicit NX_BAD_TOOL_PARAMS
    # naming the op, raised before any paint traffic (scan is read-only)
    rows = [
        {"body_id": "BODY_1", "face_index": 3, "tag": 101, "op": "10"},
        {"body_id": "BODY_1", "face_index": 5, "tag": 103, "op": "70"},
    ]
    bridge = OpImagesBridge(rows)
    server = create_server(bridge, Workspace(tmp_path))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_op_images",
            {"dir_path": "imgs",
             "palette": "10=186,20=36,30=211,40=6,50=31,60=78"})

    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text and "70" in text
    assert [m for m, _ in bridge.calls] == ["nx_list_op_faces"]


# ---- 孔壁自动 OP 打标 (nx_mark_holes_op, shift 36) --------------------------

_HOLE_ROWS = [
    {"index": 0, "kind": "hole", "diameter": 8.0, "depth": 15.0,
     "face_index": 3, "full_wall": True, "op": ""},
    {"index": 1, "kind": "hole", "diameter": 8.0, "depth": 15.0,
     "face_index": 4, "full_wall": True, "op": "10"},
    {"index": 2, "kind": "hole", "diameter": 10.5, "depth": 12.0,
     "face_index": 6, "full_wall": False, "op": ""},
    {"index": 3, "kind": "boss", "diameter": 20.0, "depth": 30.0,
     "face_index": 9, "full_wall": True, "op": ""},
]


class MarkHolesBridge:
    """Scripted bridge: nx_list_holes scan + nx_set_attribute stamp echo."""

    def __init__(self, holes: list[dict], body_id: str = "BODY_1"):
        self.holes = holes
        self.body_id = body_id
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method: str, params: dict):
        self.calls.append((method, params))
        if method == "nx_list_holes":
            return {"status": "success", "body_id": self.body_id,
                    "count": sum(1 for h in self.holes if h["kind"] == "hole"),
                    "holes": self.holes, "message": "scan"}
        assert method == "nx_set_attribute"
        return {"status": "success", "attribute": "OP",
                "message": "set OP on batch"}


@pytest.mark.asyncio
async def test_mark_holes_op_happy_path_band():
    # dia band keeps the two 8.0 walls, drops the 10.5 hole; boss never
    # counts; the stamp rides nx_set_attribute face= verbatim
    bridge = MarkHolesBridge(_HOLE_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_mark_holes_op",
            {"op": "20", "min_dia_mm": 7.5, "max_dia_mm": 8.5})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["marked"] == 2 and sc["outside_band"] == 1
    assert sc["total_holes"] == 3  # boss row excluded from the scan tally
    assert sc["previously_tagged"] == 1  # the op="10" row gets overwritten
    assert sc["dia_min_mm"] == 8.0 and sc["dia_max_mm"] == 8.0
    assert sc["body_id"] == "BODY_1"
    assert "group_by='op'" in sc["message"]
    assert bridge.calls[0][0] == "nx_list_holes" and bridge.calls[0][1] == {}
    method, params = bridge.calls[1]
    assert method == "nx_set_attribute"
    assert params["name"] == "OP" and params["value"] == "20"
    assert params["face_id"] == "BODY_1:f3,BODY_1:f4"
    assert params["dimension_id"] == ""


@pytest.mark.asyncio
async def test_mark_holes_op_all_holes_no_band():
    bridge = MarkHolesBridge(_HOLE_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool("nx_mark_holes_op", {"op": "30"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["marked"] == 3 and sc["outside_band"] == 0
    _, params = bridge.calls[1]
    assert params["face_id"] == "BODY_1:f3,BODY_1:f4,BODY_1:f6"


@pytest.mark.asyncio
async def test_mark_holes_op_body_id_passthrough():
    bridge = MarkHolesBridge(_HOLE_ROWS, body_id="BODY_2")
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        await client.call_tool(
            "nx_mark_holes_op", {"op": "20", "body_id": "BODY_2"})

    assert bridge.calls[0] == ("nx_list_holes", {"body_id": "BODY_2"})
    _, params = bridge.calls[1]
    # addresses come from the ECHO, not from the caller's guess
    assert params["face_id"] == "BODY_2:f3,BODY_2:f4,BODY_2:f6"


@pytest.mark.asyncio
async def test_mark_holes_op_no_target_zero_traffic():
    # band excludes every hole -> NX_NO_HOLE_TARGET and NO write traffic
    bridge = MarkHolesBridge(_HOLE_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_mark_holes_op", {"op": "40", "min_dia_mm": 50.0})

    assert result.is_error is True
    assert "NX_NO_HOLE_TARGET" in result.content[0].text
    assert [m for m, _ in bridge.calls] == ["nx_list_holes"]


@pytest.mark.asyncio
async def test_mark_holes_op_empty_scan_no_target():
    bridge = MarkHolesBridge([])
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool("nx_mark_holes_op", {"op": "10"})

    assert result.is_error is True
    assert "NX_NO_HOLE_TARGET" in result.content[0].text
    assert [m for m, _ in bridge.calls] == ["nx_list_holes"]


@pytest.mark.asyncio
async def test_mark_holes_op_bad_params_zero_traffic():
    bridge = MarkHolesBridge(_HOLE_ROWS)
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool("nx_mark_holes_op", {"op": ""})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result2 = await client.call_tool(
            "nx_mark_holes_op", {"op": "20", "min_dia_mm": 9.0,
                                 "max_dia_mm": 8.0})
    assert result2.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result2.content[0].text
    assert bridge.calls == []  # both rejected before any NX traffic


@pytest.mark.asyncio
async def test_mark_holes_op_unregistered_body_rejected():
    # the echo is not a BODY_n id -> the faces cannot be addressed; refuse
    # BEFORE the write (the C# face route would reject the batch anyway,
    # but the tool says why instead of forwarding a resolve error)
    bridge = MarkHolesBridge(_HOLE_ROWS, body_id="BLOCK(3)")
    server = create_server(bridge, Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool("nx_mark_holes_op", {"op": "20"})

    assert result.is_error is True
    assert "NX_BODY_NOT_REGISTERED" in result.content[0].text
    assert [m for m, _ in bridge.calls] == ["nx_list_holes"]


# ---- NX 螺纹表 callout 清单 (nx_list_thread_callouts, shift 44) --------------

_THREAD_METRIC_DAT = """# synthetic metric table
Metric,0
#   Name       Major    Minor   Pitch  TapDrill  Shaft   Depth
M6_X_1          6.000    4.891   1.00    5.188    5.795   24.000
M30_X_3.5      30.000   26.158   3.50   27.158   29.522   72.000

GB193T,0

M1_X_0.2        1.000    0.783   0.20    0.783    1.000   10.000
M6_X_1.0        6.000    4.917   1.00    4.917    6.000   10.000
M30_X_1.0      30.000   28.917   1.00   28.917   30.000   10.000
"""

_THREAD_ENGLISH_DAT = """# synthetic english table
NPTT,1
1/8-NPT         0.4050   0.3339  0.0370  0.3339  0.4050  0.3924
"""


def _make_thread_tables(tmp_path: Path) -> Path:
    ugii = tmp_path / "ugii"
    ugii.mkdir()
    (ugii / "thd_metric.dat").write_text(_THREAD_METRIC_DAT, encoding="utf-8")
    (ugii / "thd_english.dat").write_text(_THREAD_ENGLISH_DAT, encoding="utf-8")
    return tmp_path


def test_load_thread_tables_parses_families(tmp_path: Path):
    from nx_mcp.certified import _load_thread_tables

    base = _make_thread_tables(tmp_path)
    tables = _load_thread_tables(str(base))
    assert set(tables) == {"Metric", "GB193T", "NPTT"}
    assert tables["Metric"]["unit"] == "mm"
    assert tables["NPTT"]["unit"] == "in" and tables["NPTT"]["file"] == "thd_english.dat"
    gb = tables["GB193T"]["entries"]
    assert [e["callout"] for e in gb] == ["M1_X_0.2", "M6_X_1.0", "M30_X_1.0"]
    assert gb[1]["pitch"] == "1.00" and gb[1]["tap_drill"] == "4.917"


@pytest.mark.asyncio
async def test_thread_callouts_lists_and_filters(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    server = create_server(StubBridge(), Workspace(base))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_thread_callouts",
                                        {"form": "GB193T", "q": "m30",
                                         "base_dir": str(base)})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["form"] == "GB193T"
    assert sc["total"] == 1
    assert sc["entries"][0]["callout"] == "M30_X_1.0"
    assert sc["entries"][0]["major"] == "30.000"
    # family inventory always present so callers can discover what to ask for
    assert {f["form"]: f["count"] for f in sc["forms"]} == {
        "Metric": 2, "GB193T": 3, "NPTT": 1}
    assert "1 of 3" in sc["message"]
    # q filter must not leak into the forms inventory counts
    assert all(f["count"] > 1 or f["form"] == "NPTT" for f in sc["forms"])


@pytest.mark.asyncio
async def test_thread_callouts_unknown_form_lists_available(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    server = create_server(StubBridge(), Workspace(base))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_thread_callouts",
                                        {"form": "GB1959", "base_dir": str(base)})

    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text
    assert "GB193T(3)" in text and "Metric(2)" in text  # inventory in the error


@pytest.mark.asyncio
async def test_thread_callouts_missing_tables(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("UGII_BASE_DIR", raising=False)
    server = create_server(StubBridge(), Workspace(tmp_path))
    async with Client(server) as client:
        no_base = await client.call_tool("nx_list_thread_callouts", {})
        empty = await client.call_tool("nx_list_thread_callouts",
                                       {"base_dir": str(tmp_path)})

    assert no_base.is_error is True
    assert "NX_NO_THREAD_TABLE" in no_base.content[0].text
    assert empty.is_error is True
    assert "NX_NO_THREAD_TABLE" in empty.content[0].text


@pytest.mark.skipif(not Path(os.environ.get("UGII_BASE_DIR", "")).is_dir(),
                    reason="NX install not present")
@pytest.mark.asyncio
async def test_thread_callouts_real_nx_tables():
    # live NX12 (zh) install: the exact strings nx_create_symb_thread
    # validated in shift 43 must be in the parsed inventory
    from nx_mcp.certified import _load_thread_tables

    tables = _load_thread_tables()
    gb = tables["GB193"]["entries"]
    names = [e["callout"] for e in gb]
    assert "M30_X_1.0" in names and "M6_X_1.0" in names and "M10_X_1.5" in names
    # the Metric family spells the same nominal thread WITHOUT the .0 -
    # the family (form=) decides the string, never the nominal size alone
    metric = [e["callout"] for e in tables["Metric"]["entries"]]
    assert "M6_X_1" in metric and "M6_X_1.0" not in metric
    assert tables["GB1415"]["entries"][0]["callout"].startswith("ZM")
    assert tables["NPT"]["entries"][0]["callout"].endswith("-NPT")


# ---- nx_draw_thread callout= 牙型公称联动 (shift 49) -------------------------

def _make_thread_tables_raw(tmp_path: Path, metric: str,
                            english: str = "") -> Path:
    ugii = tmp_path / "ugii"
    ugii.mkdir(exist_ok=True)
    (ugii / "thd_metric.dat").write_text(metric, encoding="utf-8")
    if english:
        (ugii / "thd_english.dat").write_text(english, encoding="utf-8")
    return tmp_path


_CALLOUT_TAPER_DAT = """# taper + inch fixture
Metric,0
M30_X_3.5      30.000   26.158   3.50   27.158   29.522   72.000

GB1415,0
ZM10    10.000  8.700   1.00    8.700   10.000  10.000
"""

_CALLOUT_INCH_DAT = """NPT,1
1/8-NPT         0.4050   0.3339  0.0370  0.3339  0.4050  0.3924
"""

_CALLOUT_AMBIG_SAME_DAT = """Metric,0
M6_X_1          6.000    4.891   1.00    5.188    5.795   24.000

GB193T,0
M6_X_1          6.0      4.891   1.00    5.188    5.795   24.000
"""

_CALLOUT_AMBIG_DIFF_DAT = """Metric,0
M6_X_1          6.000    4.891   1.00    5.188    5.795   24.000

WrongT,0
M6_X_1          6.000    4.917   1.00    5.188    5.795   24.000
"""


@pytest.mark.asyncio
async def test_draw_thread_callout_resolves_metric(tmp_path: Path):
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT,
                                   _CALLOUT_INCH_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 35.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "callout": "M30_X_3.5", "base_dir": str(base)},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["major"] == 30.0
    assert params["minor"] == 26.158
    assert params["taper"] is None  # Metric is a parallel family
    sc = result.structured_content
    assert sc["callout"] == "M30_X_3.5"
    assert sc["callout_family"] == "Metric"
    assert sc["callout_table_unit"] == "mm"
    assert "major 30 / minor 26.158" in sc["message"]


@pytest.mark.asyncio
async def test_draw_thread_callout_rejects_double_spec(tmp_path: Path):
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 35.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "major": 30.0, "callout": "M30_X_3.5", "base_dir": str(base)},
        )

    assert result.is_error is True
    assert "NX_BAD_THREAD_PARAMS" in result.content[0].text
    assert "EITHER callout= OR" in result.content[0].text
    assert bridge.calls == []  # rejected before any NX traffic


@pytest.mark.asyncio
async def test_draw_thread_callout_missing_diameters_error():
    # neither callout= nor explicit major=/minor= -> the body names both
    # routes in the error
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 35.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0, "minor": 26.0},
        )

    assert result.is_error is True
    assert "callout=" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_callout_unknown(tmp_path: Path):
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 35.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "callout": "M99_X_9", "base_dir": str(base)},
        )

    assert result.is_error is True
    assert "not in the NX thread table" in result.content[0].text
    assert "nx_list_thread_callouts" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_callout_missing_tables(tmp_path: Path,
                                                  monkeypatch):
    monkeypatch.delenv("UGII_BASE_DIR", raising=False)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 35.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 80.0,
             "callout": "M30_X_3.5"},
        )

    assert result.is_error is True
    assert "NX_NO_THREAD_TABLE" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_callout_taper_autofills(tmp_path: Path):
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 12.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0,
             "callout": "ZM10", "base_dir": str(base)},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["major"] == 10.0
    assert params["minor"] == 8.7
    assert params["taper"] == pytest.approx(1.0 / 16.0)
    sc = result.structured_content
    assert sc["callout_family"] == "GB1415"
    assert "taper 1:16 auto-filled" in sc["message"]


@pytest.mark.asyncio
async def test_draw_thread_callout_taper_conflict_rejected(tmp_path: Path):
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 12.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0,
             "callout": "ZM10", "taper": 0.05, "base_dir": str(base)},
        )

    assert result.is_error is True
    assert "canonical taper 1:16" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_callout_taper_equal_accepted(tmp_path: Path):
    # an explicit taper= matching the family canonical value is fine
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 12.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0,
             "callout": "ZM10", "taper": 0.0625, "base_dir": str(base)},
        )

    assert result.is_error is False
    assert bridge.calls[0][1]["taper"] == pytest.approx(0.0625)


@pytest.mark.asyncio
async def test_draw_thread_callout_taper_blind_rejected(tmp_path: Path):
    # blind= + a tapered family callout: the auto-filled taper hits the
    # settled-convention rule (no drill-bottom convention for tapered
    # tap holes) - the caller must see WHY even without passing taper=
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 12.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0,
             "callout": "ZM10", "internal": True, "blind": True,
             "base_dir": str(base)},
        )

    assert result.is_error is True
    assert "blind= with taper=" in result.content[0].text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_callout_inch_converted(tmp_path: Path):
    # NPT entries live in the inch table: x25.4 to model mm, echoed
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT,
                                   _CALLOUT_INCH_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 10.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 30.0,
             "callout": "1/8-NPT", "base_dir": str(base)},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["major"] == pytest.approx(0.4050 * 25.4)
    assert params["minor"] == pytest.approx(0.3339 * 25.4)
    assert params["taper"] == pytest.approx(1.0 / 16.0)
    sc = result.structured_content
    assert sc["callout_table_unit"] == "in"
    assert "x25.4" in sc["message"]


@pytest.mark.asyncio
async def test_draw_thread_callout_ambiguous_same_values_resolves(
        tmp_path: Path):
    # Metric + GB193T both spell M6_X_1 with equal diameters (formatting
    # differs, floats agree) -> one resolution, first family named
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_AMBIG_SAME_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 20.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 50.0,
             "callout": "M6_X_1", "base_dir": str(base)},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["major"] == 6.0
    assert params["minor"] == 4.891
    sc = result.structured_content
    assert sc["callout_family"] == "Metric"


@pytest.mark.asyncio
async def test_draw_thread_callout_ambiguous_differing_rejected(
        tmp_path: Path):
    # the same callout with DIFFERING diameters in two families is never
    # a silent pick - the error names every candidate AND points at family=
    # (live 49 班: M30_X_3.5 is Metric 26.158 vs GB193 26.211 on the real
    # NX12 zh install - both legitimate table values)
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_AMBIG_DIFF_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 20.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 50.0,
             "callout": "M6_X_1", "base_dir": str(base)},
        )

    assert result.is_error is True
    text = result.content[0].text
    assert "DIFFERING diameters" in text
    assert "Metric(major=6.000 minor=4.891)" in text
    assert "WrongT(major=6.000 minor=4.917)" in text
    assert "family=<name>" in text
    assert bridge.calls == []


@pytest.mark.asyncio
async def test_draw_thread_callout_family_pins_ambiguity(tmp_path: Path):
    # family= scopes the character-exact lookup to one family and always
    # resolves - the honest route when families spell the same callout
    # with different diameters (shift 49, live-pinned)
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_AMBIG_DIFF_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 20.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 50.0,
             "callout": "M6_X_1", "family": "WrongT",
             "base_dir": str(base)},
        )

    assert result.is_error is False
    params = bridge.calls[0][1]
    assert params["major"] == 6.0
    assert params["minor"] == 4.917
    sc = result.structured_content
    assert sc["callout_family"] == "WrongT"


@pytest.mark.asyncio
async def test_draw_thread_callout_family_unknown_and_miss(tmp_path: Path):
    # unknown family name lists the inventory; a family-scoped miss names
    # the family it searched
    base = _make_thread_tables_raw(tmp_path, _CALLOUT_TAPER_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        bad_fam = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 12.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0,
             "callout": "ZM10", "family": "GB1915",
             "base_dir": str(base)})
        miss = await client.call_tool(
            "nx_draw_thread",
            {"view": "ORTHO@2", "len": 12.0,
             "from_x": 0.0, "from_y": 0.0, "from_z": 40.0,
             "callout": "M30_X_3.5", "family": "GB1415",
             "base_dir": str(base)})

    assert bad_fam.is_error is True
    assert "available families" in bad_fam.content[0].text
    assert "GB1415(1)" in bad_fam.content[0].text
    assert miss.is_error is True
    assert "not in thread-table family 'GB1415'" in miss.content[0].text
    assert bridge.calls == []  # both rejected before any NX traffic


# ---- 规格反向查询 (nx_query_thread_callouts, shift 51) ------------------------
#
# The reverse of nx_list_thread_callouts: the 工艺工程师 asks "M30x1.5"
# (nominal size) and the answer is WHICH callout spellings exist across ALL
# families with which table values. Matching happens in model mm - inch
# tables convert x25.4 first; off-nominal table majors (live: M30_X_6
# stores 30.500) legitimately do not match the nominal 30.

_QUERY_METRIC_DAT = """Metric,0
M30_X_3.5      30.000   26.158   3.50   27.1584   29.522   72.000
M30_X_1.5      30.000   28.344   1.50   28.7822   29.732   72.000
M6_X_1         6.000    4.891    1.00   5.188     5.795    24.000

GB193,0
M30_X_3.5      30.000   26.211   3.50   26.211    30.000   10.000
M30_X_1.5      30.000   28.376   1.50   28.376    30.000   10.000
M30_X_6        30.500   23.500   6.00   24.3000   30.000   60.000
M300_X_24      301.000  273.000  26.00  275.3000  300.000  600.000

GB1415,0
ZM10           10.000   8.700    1.00   8.700     10.000   10.000
"""

_QUERY_INCH_DAT = """NPT,1
1/8-NPT        0.4050   0.3339   0.0370  0.3339   0.4050   0.3924
1/16-NPT       0.3125   0.2416   0.0370  0.2416   0.3125   0.3896
"""

_QUERY_BADNUM_DAT = """Bad,0
BAD_ROW        abc      1.0      2.0     3.0      4.0      5.0
"""


def _make_query_tables(tmp_path: Path, metric: str, english: str = "") -> Path:
    return _make_thread_tables_raw(tmp_path, metric, english)


def test_query_thread_specs_helper_cross_family(tmp_path: Path):
    # major=30 hits both mm families' M30 rows; off-nominal M30_X_6
    # (table major 30.500) and M300_X_24 (301.000) stay out
    from nx_mcp.certified import _load_thread_tables, _query_thread_specs

    tables = _load_thread_tables(str(_make_query_tables(
        tmp_path, _QUERY_METRIC_DAT, _QUERY_INCH_DAT)))
    found = _query_thread_specs(tables, 30.0)
    assert found["total"] == 4
    assert found["families_matched"] == 2
    assert found["skipped"] == 0
    # file order: thd_metric.dat families first (Metric before GB193),
    # entries in table order
    assert [(r["family"], r["callout"]) for r in found["rows"]] == [
        ("Metric", "M30_X_3.5"), ("Metric", "M30_X_1.5"),
        ("GB193", "M30_X_3.5"), ("GB193", "M30_X_1.5")]
    # raw table values echo per family - the 49 班 live divergence is
    # visible, never silently unified
    m = next(r for r in found["rows"] if r["family"] == "Metric")
    g = next(r for r in found["rows"] if r["family"] == "GB193"
             and r["callout"] == "M30_X_3.5")
    assert m["minor"] == "26.158" and g["minor"] == "26.211"
    assert m["unit"] == "mm" and m["converted_in"] is False
    assert m["major_mm"] == pytest.approx(30.0, abs=1e-9)
    assert m["minor_mm"] == pytest.approx(26.158, abs=1e-9)
    assert m["pitch_mm"] == pytest.approx(3.5, abs=1e-9)
    assert m["taper"] is None  # parallel family


def test_query_thread_specs_helper_pitch_and_q(tmp_path: Path):
    from nx_mcp.certified import _load_thread_tables, _query_thread_specs

    tables = _load_thread_tables(str(_make_query_tables(
        tmp_path, _QUERY_METRIC_DAT, _QUERY_INCH_DAT)))
    fine = _query_thread_specs(tables, 30.0, pitch=1.5)
    assert fine["total"] == 2
    assert all(r["callout"] == "M30_X_1.5" for r in fine["rows"])
    # pitch that no M30 row carries -> zero hits, not an error
    none = _query_thread_specs(tables, 30.0, pitch=4.0)
    assert none["total"] == 0 and none["rows"] == []
    # q= narrows by spelling on top of the numeric match
    qd = _query_thread_specs(tables, 30.0, q="1.5")
    assert qd["total"] == 2
    assert all("1.5" in r["callout"] for r in qd["rows"])


def test_query_thread_specs_helper_inch_converted(tmp_path: Path):
    # NPT rows live in thd_english.dat (in): 1/8-NPT major 0.4050 in
    # converts to model mm before matching - query 10.287 hits it
    from nx_mcp.certified import _load_thread_tables, _query_thread_specs

    tables = _load_thread_tables(str(_make_query_tables(
        tmp_path, _QUERY_METRIC_DAT, _QUERY_INCH_DAT)))
    found = _query_thread_specs(tables, 10.287)
    assert found["total"] == 1
    row = found["rows"][0]
    assert row["callout"] == "1/8-NPT" and row["family"] == "NPT"
    assert row["unit"] == "in" and row["converted_in"] is True
    assert row["major"] == "0.4050"  # raw table string echoes unchanged
    assert row["major_mm"] == pytest.approx(10.287, abs=1e-6)
    assert row["taper"] == pytest.approx(1.0 / 16.0)  # canonical 1:16
    # ZM10 (10.000 mm) does NOT collide with 10.287
    assert all(r["family"] != "GB1415" for r in found["rows"])


def test_query_thread_specs_helper_skips_nonnumeric(tmp_path: Path):
    from nx_mcp.certified import _load_thread_tables, _query_thread_specs

    tables = _load_thread_tables(str(_make_query_tables(
        tmp_path, _QUERY_METRIC_DAT + "\n" + _QUERY_BADNUM_DAT)))
    found = _query_thread_specs(tables, 30.0)
    assert found["total"] == 4
    assert found["skipped"] == 1  # counted in the message, never dropped


@pytest.mark.asyncio
async def test_query_thread_callouts_tool_contract(tmp_path: Path):
    base = _make_query_tables(tmp_path, _QUERY_METRIC_DAT, _QUERY_INCH_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_callouts",
            {"major": 30.0, "pitch": 1.5, "base_dir": str(base)})

    assert result.is_error is False
    assert bridge.calls == []  # pure table query - zero NX traffic
    sc = result.structured_content
    assert sc["query_major"] == 30.0 and sc["query_pitch"] == 1.5
    assert sc["total"] == 2 and sc["families_matched"] == 2
    assert len(sc["forms"]) == 4  # whole inventory rides along
    assert sc["rows"][0]["callout"] == "M30_X_1.5"
    assert "callout=<spelling>" in sc["message"]  # next-step guidance


@pytest.mark.asyncio
async def test_query_thread_callouts_zero_and_errors(tmp_path: Path,
                                                     monkeypatch):
    base = _make_query_tables(tmp_path, _QUERY_METRIC_DAT)
    bridge = RecordingBridge(_draw_thread_bridge_response())
    server = create_server(bridge)

    async with Client(server) as client:
        zero = await client.call_tool(
            "nx_query_thread_callouts",
            {"major": 29.9, "base_dir": str(base)})
        bad_major = await client.call_tool(
            "nx_query_thread_callouts", {"major": 0.0})
        bad_pitch = await client.call_tool(
            "nx_query_thread_callouts", {"major": 30.0, "pitch": -1.0})
        monkeypatch.delenv("UGII_BASE_DIR", raising=False)
        no_tables = await client.call_tool(
            "nx_query_thread_callouts", {"major": 30.0})

    assert zero.is_error is False  # zero hits is an answer, not an error
    sc = zero.structured_content
    assert sc["total"] == 0 and sc["rows"] == []
    assert "nx_list_thread_callouts" in sc["message"]
    assert bad_major.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in bad_major.content[0].text
    assert "positive" in bad_major.content[0].text
    assert bad_pitch.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in bad_pitch.content[0].text
    assert no_tables.is_error is True
    assert "NX_NO_THREAD_TABLE" in no_tables.content[0].text
    assert bridge.calls == []  # rejected/served entirely Python-side


@pytest.mark.skipif(not Path(os.environ.get("UGII_BASE_DIR", "")).is_dir(),
                    reason="NX install not present")
@pytest.mark.asyncio
async def test_query_thread_callouts_real_nx_tables():
    # live NX12 (zh) install: the nominal M30 query hits 14 rows across 5
    # families (Metric/GB193 M30_* PLUS the aero GJB3.x MJ30_* spellings -
    # real-table fact the first version of this test didn't know), keeps
    # the 49 班-pinned cross-family divergence visible (Metric minor 26.158
    # vs GB193 26.211 for M30_X_3.5), and the off-nominal M30_X_6 row
    # (table major 30.500) stays out of the nominal-30 result
    from nx_mcp.certified import _load_thread_tables, _query_thread_specs

    tables = _load_thread_tables()
    found = _query_thread_specs(tables, 30.0)
    callouts = {(r["family"], r["callout"]) for r in found["rows"]}
    assert ("GB193", "M30_X_3.5") in callouts
    assert ("Metric", "M30_X_3.5") in callouts
    assert ("GJB3.4", "MJ30_X_1.5") in callouts
    assert ("GJB3.2", "MJ30_X_2.0") in callouts
    assert ("GB193", "M30_X_6") not in callouts  # table major 30.500
    assert found["total"] == 14 and found["families_matched"] == 5
    fine = _query_thread_specs(tables, 30.0, pitch=1.5)
    assert {(r["family"], r["callout"]) for r in fine["rows"]} == \
        {("GB193", "M30_X_1.5"), ("Metric", "M30_X_1.5"),
         ("GJB3.4", "MJ30_X_1.5"), ("GJB3.3", "MJ30_X_1.5")}


# ---- 下料规格/材料定额清单 (nx_export_stock_list, shift 44) ------------------

def _bbox_bridge_rows():
    return {
        "ok": True, "count": 2, "unregistered": 0,
        "rows": [
            {"id": "BODY_2", "tag": 443,
             "bbox_min": [0.0, 0.0, 0.0], "bbox_max": [30.0, 30.0, 30.0],
             "volume_mm3": 21205.75,
             "cylinders": [{"axis": [0.0, 0.0, 1.0],
                            "point": [15.0, 0.0, 15.0], "radius": 15.0}]},
            {"id": "BODY_1", "tag": 442,
             "bbox_min": [0.0, 0.0, 0.0], "bbox_max": [80.0, 60.0, 20.0],
             "volume_mm3": 96000.0, "cylinders": []},
        ],
        "result": "found 2 registered solid body(ies)",
    }


class BBoxBridge:
    def __init__(self, rows=_bbox_bridge_rows(), attrs=None):
        self.rows = rows
        self.attrs = dict(attrs or {})
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method, params):
        self.calls.append((method, params))
        if method == "nx_list_attributes":
            # the work-part attribute scan nx_export_stock_list orchestrates
            # for per-material density (shift 48)
            return {"status": "success", "count": len(self.attrs),
                    "attributes": self.attrs, "message": "listed"}
        if method == "nx_list_body_bboxes":
            bid = str(params.get("body_id") or "").strip()
            if bid == "BODY_9":
                from nx_mcp.contracts import NXToolError
                raise NXToolError("NX_LOADER_ERROR",
                                  "unknown body id: BODY_9")
            if not bid:
                return self.rows
            # mirror the loader: the body_id arg restricts the scan
            return {**self.rows,
                    "rows": [r for r in self.rows["rows"] if r["id"] == bid],
                    "count": sum(1 for r in self.rows["rows"] if r["id"] == bid)}
        raise AssertionError("unexpected method " + method)


def test_stock_spec_math_units():
    from nx_mcp.certified import _choose_stock_axis, _snap_round_bar, _stock_spec
    assert _snap_round_bar(33.9) == 34.0 and _snap_round_bar(34.0) == 34.0
    assert _snap_round_bar(999.0) is None
    assert _choose_stock_axis([30.0, 30.0, 30.0], "") == "z"   # tie prefers z
    assert _choose_stock_axis([30.0, 30.0, 40.0], "") == "z"
    assert _choose_stock_axis([50.0, 30.0, 10.0], "") == "x"   # then x
    assert _choose_stock_axis([10.0, 50.0, 30.0], "") == "y"
    # coaxial analytic cylinders give the true turning diameter
    r = _stock_spec([0, 0, 0], [30, 30, 30], 21205.75,
                    [{"axis": [0, 0, 1], "point": [15, 0, 15], "radius": 15}],
                    "auto", "", 2.0, False)
    assert (r["stock_type"], r["axis"]) == ("cyl", "z")
    assert abs(r["dia_mm"] - 34.0) < 1e-9          # OD=30 + 2x2
    assert abs(r["len_mm"] - 34.0) < 1e-9          # extent + 2x2
    assert abs(r["stock_volume_mm3"] - math.pi * 17 * 17 * 34) < 1e-6
    # no parallel cylinder -> box, bbox + 2xallow per side
    r2 = _stock_spec([0, 0, 0], [80, 60, 20], 96000.0, [], "auto", "", 2.0, False)
    assert r2["stock_type"] == "box"
    assert (r2["box_L_mm"], r2["box_W_mm"], r2["box_H_mm"]) == (84.0, 64.0, 24.0)
    # standard series snap: required 39 -> 40 (GB/T 702)
    r3 = _stock_spec([0, 0, 0], [30, 30, 30], 21205.75,
                     [{"axis": [0, 0, 1], "point": [15, 0, 15], "radius": 15}],
                     "cyl", "", 4.5, True)
    assert r3["dia_mm"] == 40.0 and "GB/T 702" in r3["note"]
    # plausibility guard: cylinder radius beyond the section bbox -> diagonal
    r4 = _stock_spec([0, 0, 0], [50, 50, 10], 1000.0,
                     [{"axis": [1, 0, 0], "point": [25, 5, 25], "radius": 49}],
                     "auto", "", 2.0, False)
    assert r4["stock_type"] == "cyl" and "fell back" in r4["note"]
    assert abs(r4["dia_mm"] - (math.hypot(50, 10) + 4)) < 1e-2


@pytest.mark.asyncio
async def test_export_stock_list_csv(tmp_path: Path):
    bridge = BBoxBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_stock_list", {"path": "stock.csv"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["body_count"] == 2 and sc["status"] == "success"
    rows = {r["body_id"]: r for r in sc["rows"]}
    assert rows["BODY_2"]["stock_type"] == "cyl"
    assert rows["BODY_2"]["dia_mm"] == 34.0 and rows["BODY_2"]["len_mm"] == 34.0
    util2 = 21205.75 / (math.pi * 17 * 17 * 34) * 100.0
    assert abs(rows["BODY_2"]["utilization_pct"] - round(util2, 2)) < 0.01
    assert abs(rows["BODY_2"]["stock_mass_kg"]
               - math.pi * 17 * 17 * 34 * 7.85 / 1e6) < 1e-9
    assert rows["BODY_1"]["stock_type"] == "box"
    assert rows["BODY_1"]["box_L_mm"] == 84.0
    assert rows["BODY_1"]["material"] == ""     # 工作件无材料属性 → 材料列空
    # read-only: the only NX traffic is the bbox scan + the part-attr scan
    assert [m for m, _ in bridge.calls] == ["nx_list_body_bboxes",
                                            "nx_list_attributes"]
    with open(tmp_path / "stock.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("体,材料,毛坯形式,规格")
    assert "BODY_2" in lines[1] and "BODY_1" in lines[2]
    assert "利用率" in lines[0] and "毛坯质量kg" in lines[0]
    # 无材料属性 → 默认密度，消息点名绝不瞎猜
    assert "part has no 材料 attribute → default 7.85 g/cm³" in sc["message"]
    assert "密度" not in lines[1]               # 备注不带密度来源（无属性可记）


@pytest.mark.asyncio
async def test_export_stock_list_material_density(tmp_path: Path):
    # 工作件 attrs 材料映射进密度（48 班，装配版 47 班同款）：铝6061 → 2.70，
    # 质量按材质换算，备注记密度来源，材料列直出
    bridge = BBoxBridge(attrs={"MATERIAL": "铝6061"})
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_stock_list", {"path": "al.csv"})

    assert result.is_error is False
    sc = result.structured_content
    rows = {r["body_id"]: r for r in sc["rows"]}
    assert rows["BODY_2"]["material"] == "铝6061"
    # 轴：π×17²×34 mm³ × 2.70 g/cm³（钢 7.85 会是 0.242）
    mass2 = math.pi * 17 * 17 * 34 * 2.70 / 1e6
    assert abs(rows["BODY_2"]["stock_mass_kg"] - mass2) < 1e-9
    assert "材料 铝6061 → 密度 2.7 g/cm³（手册近似值）" in rows["BODY_2"]["note"]
    assert "per-material density: 1/1 part mapped (铝6061→2.7)" in sc["message"]
    with open(tmp_path / "al.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert ",铝6061," in lines[1] and ",铝6061," in lines[2]
    assert "材料 铝6061 → 密度 2.7 g/cm³" in lines[1]


@pytest.mark.asyncio
async def test_export_stock_list_material_unmapped(tmp_path: Path):
    # 材料属性存在但查表未映射 → density= 兜底，备注/消息点名，绝不猜
    bridge = BBoxBridge(attrs={"材料": "ZAlSi9未知合金"})
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_stock_list", {"path": "unk.csv"})

    assert result.is_error is False
    sc = result.structured_content
    rows = {r["body_id"]: r for r in sc["rows"]}
    assert rows["BODY_2"]["material"] == "ZAlSi9未知合金"
    assert abs(rows["BODY_2"]["stock_mass_kg"]
               - math.pi * 17 * 17 * 34 * 7.85 / 1e6) < 1e-9
    assert ("材料 ZAlSi9未知合金 未映射 → 默认密度 7.85 g/cm³"
            in rows["BODY_2"]["note"])
    msg = sc["message"]
    assert "per-material density: 0/1 part mapped" in msg
    assert "material ZAlSi9未知合金 unmapped → default 7.85 g/cm³" in msg
    with open(tmp_path / "unk.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert ",ZAlSi9未知合金," in lines[1]


@pytest.mark.asyncio
async def test_export_stock_list_use_material_false(tmp_path: Path):
    # use_material_density=False：一律 density= 参数，不查表；材料列照常
    # 直出（表头自文档化），备注/消息不带密度来源
    bridge = BBoxBridge(attrs={"MATERIAL": "铝6061"})
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_stock_list",
            {"path": "steel.csv", "use_material_density": False})

    assert result.is_error is False
    sc = result.structured_content
    rows = {r["body_id"]: r for r in sc["rows"]}
    assert rows["BODY_2"]["material"] == "铝6061"
    assert abs(rows["BODY_2"]["stock_mass_kg"]
               - math.pi * 17 * 17 * 34 * 7.85 / 1e6) < 1e-9
    assert "密度" not in rows["BODY_2"]["note"]
    assert "per-material density" not in sc["message"]
    with open(tmp_path / "steel.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert ",铝6061," in lines[1]


@pytest.mark.asyncio
async def test_export_stock_list_xlsx_and_body_filter(tmp_path: Path):
    bridge = BBoxBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_stock_list",
            {"path": "stock.csv", "fmt": "xlsx", "body_id": "BODY_2"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["body_count"] == 1 and sc["rows"][0]["body_id"] == "BODY_2"
    assert sc["path"].endswith("stock.xlsx")     # .csv swapped like other tools
    with zipfile.ZipFile(tmp_path / "stock.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "BODY_2" in sheet and "34" in sheet
    assert "下料清单" in wb


@pytest.mark.asyncio
async def test_export_stock_list_negatives(tmp_path: Path):
    server = create_server(BBoxBridge({"ok": True, "count": 0,
                                       "unregistered": 0, "rows": [],
                                       "result": "found 0"}),
                           Workspace(tmp_path))
    async with Client(server) as client:
        neg_allow = await client.call_tool(
            "nx_export_stock_list", {"path": "a.csv", "allow": -1.0})
        neg_density = await client.call_tool(
            "nx_export_stock_list", {"path": "a.csv", "density": 0.0})
        empty = await client.call_tool(
            "nx_export_stock_list", {"path": "a.csv"})
        unknown = await client.call_tool(
            "nx_export_stock_list", {"path": "a.csv", "body_id": "BODY_9"})

    assert neg_allow.is_error and "NX_BAD_TOOL_PARAMS" in neg_allow.content[0].text
    assert neg_density.is_error and "NX_BAD_TOOL_PARAMS" in neg_density.content[0].text
    assert empty.is_error and "NX_NO_BODIES" in empty.content[0].text
    assert unknown.is_error and "NX_LOADER_ERROR" in unknown.content[0].text
    assert not (tmp_path / "a.csv").exists()      # rejected before any write


@pytest.mark.asyncio
async def test_list_body_bboxes_passthrough(tmp_path: Path):
    # the read-only planner feed is its own MCP tool (nx_list_op_faces
    # precedent); the wire row is reshaped into dims + typed cylinders
    bridge = BBoxBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_body_bboxes",
                                        {"body_id": "BODY_2"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["count"] == 1
    row = sc["rows"][0]
    assert row["body_id"] == "BODY_2"
    assert row["dims"] == [30.0, 30.0, 30.0]
    assert row["cylinders"][0]["radius"] == 15.0
    assert row["cylinders"][0]["axis"][2] == 1.0
    assert [m for m, _ in bridge.calls] == ["nx_list_body_bboxes"]


# ---- 模型侧螺纹清单 (nx_list_threads / nx_export_thread_list, shift 45) ----

def _thread_scan_rows():
    # raw loader JSON shape (internal/length_flag/tapered as ints) - the
    # wire adapt layer turns them into typed booleans before the join
    return {
        "ok": True, "features_scanned": 9, "count": 3,
        "rows": [
            {"feature_name": "螺纹(1)", "feature_tag": 101,
             "body_id": "BODY_1", "face_index": 3,
             "cyl_face": 55501, "start_face": 55502,
             "axis": [0.0, 0.0, 1.0], "internal": 1, "length_flag": 0,
             "tapered": 0, "num_starts": 1, "include_instances": 0,
             "rotation": 1, "length": "17.5", "form": "GB193T",
             "method": "Cut", "callout": "M6_X_1.0", "major_dia": "6.000",
             "minor_dia": "4.917", "tapped_dia": "4.917", "pitch": "1.00",
             "angle": "60"},
            {"feature_name": "螺纹(2)", "feature_tag": 102,
             "body_id": "BODY_1", "face_index": 7,
             "cyl_face": 55601, "start_face": 55602,
             "axis": [0.0, 0.0, 1.0], "internal": 0, "length_flag": 1,
             "tapered": 0, "num_starts": 2, "include_instances": 0,
             "rotation": 2, "length": "", "form": "Metric",
             "method": "Cut", "callout": "M6_X_1", "major_dia": "6.000",
             "minor_dia": "4.891", "tapped_dia": "", "pitch": "1.00",
             "angle": "60"},
            # manual thread: (form, callout) misses both tables - kept,
            # matched=False, no tap drill to give
            {"feature_name": "螺纹(3)", "feature_tag": 103,
             "body_id": "", "face_index": -1,
             "cyl_face": 99999, "start_face": 0,
             "axis": [1.0, 0.0, 0.0], "internal": 0, "length_flag": 0,
             "tapered": 0, "num_starts": 1, "include_instances": 0,
             "rotation": 0, "length": "10", "form": "Manual",
             "method": "Cut", "callout": "CUSTOM_X_2", "major_dia": "20",
             "minor_dia": "17", "tapped_dia": "", "pitch": "2",
             "angle": "55"},
        ],
        "result": "scanned 9 feature(s), found 3 symbolic thread(s)",
    }


class ThreadBridge:
    def __init__(self, rows=None):
        self.rows = rows if rows is not None else _thread_scan_rows()
        self.calls: list[tuple[str, dict]] = []

    async def call(self, method, params):
        self.calls.append((method, params))
        if method == "nx_list_threads":
            return self.rows
        raise AssertionError("unexpected method " + method)


@pytest.mark.asyncio
async def test_list_threads_join_and_unmatched(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    bridge = ThreadBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_list_threads", {"base_dir": str(base)})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["features_scanned"] == 9 and sc["count"] == 3
    assert sc["unmatched"] == 1
    rows = sc["rows"]
    # internal: tap drill joined from GB193T, shaft column stays empty
    r0 = rows[0]
    assert r0["internal"] is True
    assert r0["matched"] is True and r0["tap_drill"] == "4.917"
    assert r0["shaft_dia"] == "" and r0["table_unit"] == "mm"
    assert r0["hand"] == "right" and r0["full_thread"] is False
    # external full thread: shaft dia joined from Metric, tap drill empty,
    # hand=left, num_starts=2 survives
    r1 = rows[1]
    assert r1["internal"] is False and r1["full_thread"] is True
    assert r1["matched"] is True and r1["shaft_dia"] == "5.795"
    assert r1["tap_drill"] == "" and r1["hand"] == "left"
    assert r1["num_starts"] == 2
    # manual thread kept but unmatched - never silently dropped
    r2 = rows[2]
    assert r2["matched"] is False and r2["tap_drill"] == ""
    assert r2["body_id"] == "" and r2["face_index"] == -1
    assert "1 thread(s) missed the thread table" in sc["message"]
    assert "内螺纹 1 / 外螺纹 2" in sc["message"]
    assert [m for m, _ in bridge.calls] == ["nx_list_threads"]


@pytest.mark.asyncio
async def test_list_threads_missing_table_still_scans(tmp_path: Path,
                                                      monkeypatch):
    # the scan is the primary job - a missing thread table must not kill
    # the rows, it downgrades to unmatched with the reason in the message
    monkeypatch.delenv("UGII_BASE_DIR", raising=False)
    bridge = ThreadBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_threads", {})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["count"] == 3 and sc["unmatched"] == 3
    assert all(r["matched"] is False for r in sc["rows"])
    assert "thread table unavailable" in sc["message"]
    assert "NX_NO_THREAD_TABLE" in sc["message"]


@pytest.mark.asyncio
async def test_export_thread_list_csv(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    bridge = ThreadBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_thread_list", {"path": "threads.csv",
                                      "base_dir": str(base)})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["path"].endswith("threads.csv")
    with open(tmp_path / "threads.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    header = lines[0].split(",")
    for col in ("规格代号", "攻丝底孔", "杆径", "旋向", "线数", "表匹配"):
        assert col in header
    # internal row: 内螺纹 + tap drill + 表匹配=是
    assert lines[1].startswith("1,BODY_1,3,内螺纹,M6_X_1.0,GB193T")
    assert "4.917" in lines[1] and ",是" in lines[1]
    # external full thread: 杆径 joined, 螺纹长度=全长, 左旋
    assert "外螺纹" in lines[2] and "全长" in lines[2] and "5.795" in lines[2]
    # manual row: 表匹配=否
    assert ",否" in lines[3]
    assert "内螺纹 1 / 外螺纹 2" in sc["message"]
    assert "1 row(s) missed the thread table" in sc["message"]


@pytest.mark.asyncio
async def test_export_thread_list_xlsx(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    bridge = ThreadBridge()
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_thread_list",
            {"path": "threads.csv", "fmt": "xlsx", "base_dir": str(base)})

    assert result.is_error is False
    assert result.structured_content["path"].endswith("threads.xlsx")
    with zipfile.ZipFile(tmp_path / "threads.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "螺纹清单" in wb
    assert "M6_X_1.0" in sheet and "攻丝底孔" in sheet


@pytest.mark.asyncio
async def test_export_thread_list_no_threads(tmp_path: Path):
    empty = {"ok": True, "features_scanned": 6, "count": 0, "rows": [],
             "result": "scanned 6 feature(s), found 0 symbolic thread(s)"}
    server = create_server(ThreadBridge(empty), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_thread_list", {"path": "none.csv"})

    assert result.is_error is True
    assert "NX_NO_THREADS" in result.content[0].text
    assert not (tmp_path / "none.csv").exists()   # nothing written


# ---- 攻丝孔位联动 (nx_list_tap_holes / nx_export_tap_hole_map, 46 班) ----
#
# 内螺纹行按 (body_id, face_index) 联接 nx_list_holes 孔壁行（两面扫描同用
# 注册体 GetFaces() 顺序，BODY_n:f<i> 同一地址空间）——攻丝底孔 + 孔位
# X/Y/Z 一张表；表匹配/孔匹配未命中的行保留点名。

def _tap_thread_rows():
    rows = _thread_scan_rows()["rows"]
    # r0 内螺纹表命中 BODY_1:f3（M6_X_1.0 攻丝底孔 4.917）、
    # r1 外螺纹 BODY_1:f7（不入本表）、
    # r2 手工内螺纹 body_id="" face_index=-1（表/孔双未命中）
    rows[2] = dict(rows[2], tapped_dia="8.5")   # tapped<major -> 内螺纹
    # r3 表命中但孔壁扫描无此面（BODY_1:f21）——孔匹配=否
    rows.append({"feature_name": "螺纹(4)", "feature_tag": 104,
                 "body_id": "BODY_1", "face_index": 21,
                 "cyl_face": 55701, "start_face": 55702,
                 "axis": [0.0, 0.0, 1.0], "internal": 1, "length_flag": 0,
                 "tapered": 0, "num_starts": 1, "include_instances": 0,
                 "rotation": 1, "length": "20", "form": "GB193T",
                 "method": "Cut", "callout": "M30_X_1.0", "major_dia": "30.000",
                 "minor_dia": "28.917", "tapped_dia": "28.917", "pitch": "1.00",
                 "angle": "60"})
    return {"ok": True, "features_scanned": 11, "count": len(rows),
            "rows": rows,
            "result": "scanned 11 feature(s), found %d symbolic thread(s)"
                      % len(rows)}


def _tap_wall_rows():
    return {
        "BODY_1": [
            {"face_index": 3, "kind": "hole", "diameter": 5.0,
             "x": 10.0, "y": 20.0, "z": -5.0, "depth": 15.0,
             "full_wall": True, "op": "10"},
            {"face_index": 7, "kind": "hole", "diameter": 6.0,
             "x": 40.0, "y": 0.0, "z": 0.0, "depth": 10.0,
             "full_wall": True, "op": "20"},
            {"face_index": 9, "kind": "hole", "diameter": 17.0,
             "x": 0.0, "y": 0.0, "z": 8.0, "depth": 12.0,
             "full_wall": False, "op": ""},
        ],
        "BODY_2": [],
    }


class TapBridge(ThreadBridge):
    """45 班 ThreadBridge + 注册体列表 / 每体孔壁扫描（46 班联动面）。"""

    def __init__(self, rows=None, holes=None, fail_bodies=()):
        super().__init__(rows)
        self.holes = holes if holes is not None else _tap_wall_rows()
        self.fail_bodies = fail_bodies

    async def call(self, method, params):
        self.calls.append((method, params))
        if method == "nx_list_threads":
            return self.rows
        if method == "nx_list_body_bboxes":
            return {"ok": True,
                    "rows": [{"id": b} for b in sorted(self.holes)],
                    "result": "2 body row(s)"}
        if method == "nx_list_holes":
            bid = str(params.get("body_id", ""))
            if bid in self.fail_bodies:
                raise NXToolError("NX_LOADER_ERROR", "body scan failed")
            return {"ok": True, "body_id": bid,
                    "holes": self.holes.get(bid, []), "result": "ok"}
        raise AssertionError("unexpected method " + method)


@pytest.mark.asyncio
async def test_list_tap_holes_join(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_tap_holes",
                                        {"base_dir": str(base)})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    # 只有内螺纹行：r0/r2/r3 入表，r1 外螺纹排除但计数
    assert sc["count"] == 3 and sc["internal"] == 3 and sc["external"] == 1
    assert sc["bodies_scanned"] == 2
    assert sc["unmatched_table"] == 1 and sc["unmatched_hole"] == 2
    assert len(sc["rows"]) == 3
    # r0：表命中（攻丝底孔 4.917）+ 孔命中（坐标/孔径/孔深/op 全联上）
    r0 = sc["rows"][0]
    assert r0["callout"] == "M6_X_1.0" and r0["tap_drill"] == "4.917"
    assert r0["matched"] is True and r0["hole_matched"] is True
    assert (r0["x"], r0["y"], r0["z"]) == (10.0, 20.0, -5.0)
    assert r0["hole_dia"] == 5.0 and r0["hole_depth"] == 15.0
    assert r0["full_wall"] is True and r0["op"] == "10"
    # r2：手工内螺纹——表未命中（无攻丝底孔）+ 孔未命中（坐标 None），
    # 行保留不静默丢
    r2 = sc["rows"][1]
    assert r2["matched"] is False and r2["tap_drill"] == ""
    assert r2["hole_matched"] is False
    assert r2["x"] is None and r2["hole_dia"] is None
    # r3：表命中但 BODY_1:f21 无孔壁行——孔匹配=否
    r3 = sc["rows"][2]
    assert r3["callout"] == "M30_X_1.0" and r3["tap_drill"] == "28.917"
    assert r3["matched"] is True and r3["hole_matched"] is False
    assert r3["x"] is None
    assert "internal 3 / external 1" in sc["message"]
    assert "2 row(s) had no hole-wall match" in sc["message"]
    # 调用序：螺纹扫描 -> 体列表 -> BODY_1/BODY_2 逐体孔壁
    assert [m for m, _ in bridge.calls] == [
        "nx_list_threads", "nx_list_body_bboxes",
        "nx_list_holes", "nx_list_holes"]


@pytest.mark.asyncio
async def test_list_tap_holes_missing_table(tmp_path: Path, monkeypatch):
    # 表缺失降级：扫描与孔位联接照常，全部表匹配=否
    monkeypatch.delenv("UGII_BASE_DIR", raising=False)
    bridge = TapBridge(_tap_thread_rows())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_tap_holes", {})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["count"] == 3 and sc["unmatched_table"] == 3
    assert all(r["matched"] is False for r in sc["rows"])
    # r0 的孔位联接不受表缺失影响
    assert sc["rows"][0]["hole_matched"] is True and sc["rows"][0]["x"] == 10.0
    assert "thread table unavailable" in sc["message"]


@pytest.mark.asyncio
async def test_list_tap_holes_body_scan_failure(tmp_path: Path):
    # 单体孔壁扫描失败不杀联动：BODY_2 失败点名，BODY_1 行照常联接
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), fail_bodies={"BODY_2"})
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_tap_holes",
                                        {"base_dir": str(base)})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["rows"][0]["hole_matched"] is True
    assert "wall scan FAILED on BODY_2" in sc["message"]


@pytest.mark.asyncio
async def test_export_tap_hole_map_csv(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    server = create_server(TapBridge(_tap_thread_rows()), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map", {"path": "tap.csv",
                                       "base_dir": str(base)})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["path"].endswith("tap.csv")
    with open(tmp_path / "tap.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    header = lines[0].split(",")
    for col in ("攻丝底孔", "孔径", "X", "Y", "Z", "孔深", "孔匹配", "表匹配"):
        assert col in header
    # r0：底孔 4.917（表）+ 孔径 5.0（模型）+ 坐标 + 工序 10 + 双匹配=是
    assert lines[1].startswith("1,BODY_1,3,M6_X_1.0,GB193T")
    assert "4.917" in lines[1] and "5.0" in lines[1]
    assert ",10.0,20.0,-5.0,15.0" in lines[1]
    assert lines[1].endswith("是,是")
    # r2：手工内螺纹双未命中——坐标空、表/孔匹配=否
    assert ",否,否" in lines[2]
    # r3：表命中孔未命中——坐标列空
    assert lines[3].startswith("3,BODY_1,21,M30_X_1.0,GB193T")
    assert "28.917" in lines[3] and ",否" in lines[3]
    assert "internal 3 / external 1" in sc["message"]
    assert "1 row(s) missed the thread table" in sc["message"]


@pytest.mark.asyncio
async def test_export_tap_hole_map_xlsx(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    server = create_server(TapBridge(_tap_thread_rows()), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap.csv", "fmt": "xlsx", "base_dir": str(base)})

    assert result.is_error is False
    assert result.structured_content["path"].endswith("tap.xlsx")
    with zipfile.ZipFile(tmp_path / "tap.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "攻丝孔位" in wb
    assert "M6_X_1.0" in sheet and "攻丝底孔" in sheet


@pytest.mark.asyncio
async def test_export_tap_hole_map_no_internal(tmp_path: Path):
    # 只有外螺纹 -> NX_NO_INTERNAL_THREADS，不落文件
    rows = [_thread_scan_rows()["rows"][1]]   # 外螺纹行
    scan = {"ok": True, "features_scanned": 4, "count": 1, "rows": rows,
            "result": "scanned 4 feature(s), found 1 symbolic thread(s)"}
    server = create_server(TapBridge(scan), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map", {"path": "none.csv"})

    assert result.is_error is True
    assert "NX_NO_INTERNAL_THREADS" in result.content[0].text
    assert not (tmp_path / "none.csv").exists()   # nothing written


@pytest.mark.asyncio
async def test_export_tap_hole_map_no_threads(tmp_path: Path):
    empty = {"ok": True, "features_scanned": 6, "count": 0, "rows": [],
             "result": "scanned 6 feature(s), found 0 symbolic thread(s)"}
    server = create_server(TapBridge(empty), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map", {"path": "none.csv"})

    assert result.is_error is True
    assert "NX_NO_THREADS" in result.content[0].text
    assert not (tmp_path / "none.csv").exists()   # nothing written


# ---- group_by=op (47 班): 攻丝孔位清单按工序分组，与孔表 group_by=op 同
# 惯例——CSV 平表按工序重排、xlsx 每工序一条加粗段行、未标工序殿后。 ----

def _tap_group_holes():
    # f3→OP10、f21→OP20（r3 有墙可联）、手工螺纹 r2 无墙（未分配）
    holes = _tap_wall_rows()
    holes["BODY_1"] = holes["BODY_1"] + [
        {"face_index": 21, "kind": "hole", "diameter": 28.9,
         "x": 60.0, "y": 0.0, "z": 10.0, "depth": 18.0,
         "full_wall": True, "op": "20"},
    ]
    return holes


@pytest.mark.asyncio
async def test_export_tap_hole_map_csv_group_by_op(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), holes=_tap_group_holes())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_op.csv", "group_by": "op", "base_dir": str(base)})

    assert result.is_error is False
    with open(tmp_path / "tap_op.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    # 重排：OP10 行、OP20 行在前（组内重编号），未分配殿后
    assert lines[1].startswith("1,BODY_1,3,M6_X_1.0")      # op 10
    assert lines[2].startswith("2,BODY_1,21,M30_X_1.0")    # op 20
    assert lines[3].startswith("3,,")                      # 手工螺纹无墙
    # 工序列进 CSV（孔匹配=否行工序列空）
    assert ",10," in lines[1] and ",20," in lines[2]
    sc_msg = result.structured_content["message"]
    assert "grouped by op: 2 tagged in 2 group(s)" in sc_msg
    assert "1 row(s) had no hole-wall match" in sc_msg


@pytest.mark.asyncio
async def test_export_tap_hole_map_xlsx_group_by_op(tmp_path: Path):
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), holes=_tap_group_holes())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_op.csv", "group_by": "op", "fmt": "xlsx",
             "base_dir": str(base)})

    assert result.is_error is False
    assert result.structured_content["path"].endswith("tap_op.xlsx")
    with zipfile.ZipFile(tmp_path / "tap_op.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    # 每工序一条段行，未分配殿后（孔匹配=否行没有墙带不了 tag）
    assert "op=10 - 1 row(s)" in sheet
    assert "op=20 - 1 row(s)" in sheet
    assert "op=unassigned - 1 row(s)" in sheet
    assert "frozen" not in sheet
    assert "grouped by op: 2 tagged in 2 group(s)" in \
        result.structured_content["message"]


@pytest.mark.asyncio
async def test_export_tap_hole_map_xlsx_group_subtotal_rows(tmp_path: Path):
    # shift 49 小计行：每组数据行后一条（no=小计、规格代号=孔数+规格分布、
    # 工序=组键），普通字重（段行才是结构行）；消息点名小计行
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), holes=_tap_group_holes())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_op.csv", "group_by": "op", "fmt": "xlsx",
             "base_dir": str(base)})

    assert result.is_error is False
    with zipfile.ZipFile(tmp_path / "tap_op.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "小计" in sheet
    assert "1 孔: M6_X_1.0 x1" in sheet        # op10 组
    assert "1 孔: M30_X_1.0 x1" in sheet       # op20 组
    assert "1 孔: CUSTOM_X_2 x1" in sheet      # 未分配组（手工螺纹）
    assert "op=10</c>" in sheet or ">op=10<" in sheet   # 工序列带组键
    assert "小计 row after each group" in \
        result.structured_content["message"]


def test_tap_subtotal_row_shape():
    # 单元级：19 列定形，no/规格代号/工序三格有值，其余空
    from nx_mcp.certified import _TAP_MAP_HEADER, _tap_subtotal_row

    row = _tap_subtotal_row("10", [
        {"callout": "M20_X_2.5"}, {"callout": "M6_X_1"},
        {"callout": "M20_X_2.5"}])
    assert len(row) == len(_TAP_MAP_HEADER)
    assert row[0] == "小计"
    assert row[3] == "3 孔: M20_X_2.5 x2 / M6_X_1 x1"  # 计数降序按名排序
    assert row[15] == "op=10"
    assert row[1] == "" and row[6] == "" and row[18] == ""
    # 空 callout 行兜底点名，不静默
    row2 = _tap_subtotal_row("", [{"callout": ""}])
    assert row2[3] == "1 孔: (无规格) x1"
    assert row2[15] == "op=unassigned"


@pytest.mark.asyncio
async def test_export_tap_hole_map_csv_group_no_subtotal(tmp_path: Path):
    # CSV 保持平表可筛选——绝不出小计行（xlsx-only 特性）
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), holes=_tap_group_holes())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_op.csv", "group_by": "op", "base_dir": str(base)})

    assert result.is_error is False
    with open(tmp_path / "tap_op.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    assert "小计" not in text
    assert "小计" not in result.structured_content["message"]


# ---- 50 班：csv 可选小计（opt-in，下卡打印用；缺省平表纪律不变） ----------

@pytest.mark.asyncio
async def test_export_tap_hole_map_csv_subtotal_optin(tmp_path: Path):
    # subtotal=True + group_by=op + csv：每组数据行后一条小计，编号跳过
    # 小计行（数据行连续 1..3），消息点名小计行
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), holes=_tap_group_holes())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_sub.csv", "group_by": "op", "subtotal": True,
             "base_dir": str(base)})

    assert result.is_error is False
    with open(tmp_path / "tap_sub.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("no,")                 # 表头
    assert lines[1].startswith("1,BODY_1,3,M6_X_1.0")     # op10 数据行
    assert lines[2].startswith("小计,")                    # 组后小计
    assert "1 孔: M6_X_1.0 x1" in lines[2]
    assert "op=10" in lines[2]
    assert lines[3].startswith("2,BODY_1,21,M30_X_1.0")   # op20 数据行（编号跳过小计）
    assert lines[4].startswith("小计,")
    assert "1 孔: M30_X_1.0 x1" in lines[4]
    assert lines[5].startswith("3,,")                     # 未分配数据行
    assert lines[6].startswith("小计,")
    assert "1 孔: CUSTOM_X_2 x1" in lines[6]
    assert len(lines) == 7                                # 表头+3数据+3小计
    assert "小计 row after each group" in result.structured_content["message"]


@pytest.mark.asyncio
async def test_export_tap_hole_map_subtotal_requires_group(tmp_path: Path):
    # subtotal= 脱离 group_by=op 是无意义调用——显式拒绝不静默 no-op，不落文件
    base = _make_thread_tables(tmp_path)
    bridge = TapBridge(_tap_thread_rows(), holes=_tap_group_holes())
    server = create_server(bridge, Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_bad.csv", "subtotal": True, "base_dir": str(base)})

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "group_by" in result.content[0].text
    assert not (tmp_path / "tap_bad.csv").exists()
    # xlsx 的 subtotal= 与既有段行小计同义（49 班已恒开）——带 group_by 合法
    async with Client(server) as client:
        ok = await client.call_tool(
            "nx_export_tap_hole_map",
            {"path": "tap_op.csv", "group_by": "op", "fmt": "xlsx",
             "subtotal": True, "base_dir": str(base)})
    assert ok.is_error is False


def test_tap_row_values_unmatched_cells():
    # 未联接行的坐标/完整壁列：坐标空、完整壁空（没见过墙不作答）
    from nx_mcp.certified import _tap_row_values

    vals = _tap_row_values(1, {"body_id": "", "face_index": -1,
                               "callout": "CUSTOM_X_2", "form": "Manual",
                               "pitch": "2", "tap_drill": "", "hand": "right",
                               "length": "10", "full_thread": False,
                               "matched": False, "hole_matched": False,
                               "x": None, "y": None, "z": None,
                               "hole_dia": None, "hole_depth": None,
                               "full_wall": False, "op": "",
                               "feature_name": "螺纹(3)"})
    assert vals[0] == 1 and vals[6] == ""          # 攻丝底孔空
    assert vals[7] == "" and vals[8] == ""         # 孔径/X 空
    assert vals[12] == 10.0                        # 螺纹长度可解析出数值
    assert vals[14] == ""                          # 完整壁空
    assert vals[17] == "否" and vals[18] == "否"   # 孔/表匹配=否


def test_thread_internal_derivation():
    # 45 班 4 样本 live 实证：ask@0x80 对 UF/GUI 螺纹恒读 1（create 写 0
    # 的杆螺纹也读 1），真实分类存在 tapped 槽——tapped==major → 外螺纹、
    # tapped==minor/<major → 内螺纹（NX 建时按几何推导存储）
    from nx_mcp.certified import _derive_thread_internal, _slot_num

    # 表达式串（NX12 UF/GUI 螺纹的实际存储形态）
    assert _slot_num("p11=30 // Used By ...") == 30.0
    assert _slot_num("p7=17.294") == 17.294
    assert _slot_num("28.376") == 28.376
    assert _slot_num("") is None and _slot_num("p8=abc") is None
    # f1_cyl30b 实锤形态：raw 标志 1 但 tapped==major -> 外螺纹
    assert _derive_thread_internal({
        "internal": 1, "tapped_dia": "p75=30", "major_dia": "p73=30",
        "minor_dia": "p74=28.917"}) is False
    # 管件内孔实锤形态：tapped==minor -> 内螺纹
    assert _derive_thread_internal({
        "internal": 1, "tapped_dia": "p7=17.294", "major_dia": "p5=20",
        "minor_dia": "p6=17.294"}) is True
    # 裸数字表（手工螺纹）：tapped<major -> 内螺纹
    assert _derive_thread_internal({
        "internal": 0, "tapped_dia": "8.5", "major_dia": "10",
        "minor_dia": "8.376"}) is True
    # 槽全空（无法解析）-> 回退 raw 标志
    assert _derive_thread_internal({"internal": 1, "tapped_dia": "",
                                    "major_dia": "", "minor_dia": ""}) is True
    assert _derive_thread_internal({"internal": 0, "tapped_dia": "",
                                    "major_dia": "", "minor_dia": ""}) is False


def test_thread_num_expressions():
    # 45 班：NX12 UF/GUI 螺纹槽值是表达式串（"p73=30 // Used By ..."），
    # 导出列要出干净数值
    from nx_mcp.certified import _thread_num
    assert _thread_num("p71=1 // Used By ...") == 1.0
    assert _thread_num("30.000") == 30.0
    assert _thread_num("") == ""
    assert _thread_num("M30") == "M30"      # 不可解析保原样


# ---- 装配下料清单 (nx_list_assembly_stock / nx_export_assembly_stock_list,
# 46 班第二项): 逐 distinct 原型件原型空间扫描（放置无关）× 装配树 qty，
# 复用 44 班 _stock_spec 规则出整机材料定额。 --------------------------------

def _asm_stock_scan_rows():
    return {
        "ok": True,
        "count": 2,
        "rows": [
            {
                "part": "C:/w/shaft46.prt", "name": "shaft", "qty": 3,
                "body_count": 1,
                "bodies": [{
                    "bbox_min": [-15.0, -15.0, -60.0],
                    "bbox_max": [15.0, 15.0, 60.0],
                    "volume_mm3": 169646.0,
                    "cylinders": [{"axis": [0.0, 0.0, 1.0],
                                   "point": [0.0, 0.0, 0.0],
                                   "radius": 15.0}],
                }],
                "attrs": {"MATERIAL": "45钢"},
            },
            {
                "part": "C:/w/plate46.prt", "name": "plate", "qty": 1,
                "body_count": 1,
                "bodies": [{
                    "bbox_min": [-50.0, -40.0, -5.0],
                    "bbox_max": [50.0, 40.0, 5.0],
                    "volume_mm3": 40000.0,
                    "cylinders": [],
                }],
                "attrs": {},
            },
        ],
        "result": "planning feed: 2 distinct prototype part(s)",
    }


class AsmStockBridge:
    """返回 adapt 后形状的假桥（真链路 LoaderBridge._adapt 会把 C# 原始
    响应裁成契约键——测试假桥直接给裁剪后的形状，与 nx_list_body_bboxes
    测试同惯例）。"""

    def __init__(self, response=None):
        raw = response if response is not None else _asm_stock_scan_rows()
        self.calls: list[tuple[str, dict]] = []
        self.response = {
            "status": "success",
            "count": raw.get("count", len(raw.get("rows") or [])),
            "rows": raw.get("rows") or [],
            "message": raw.get("result", ""),
        }

    async def call(self, method, params):
        self.calls.append((method, params))
        if method == "nx_list_assembly_stock":
            return self.response
        raise AssertionError("unexpected method " + method)


@pytest.mark.asyncio
async def test_list_assembly_stock_roundtrip(tmp_path: Path):
    server = create_server(AsmStockBridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool("nx_list_assembly_stock", {})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["count"] == 2
    r0 = sc["rows"][0]
    assert r0["part"] == "C:/w/shaft46.prt" and r0["qty"] == 3
    assert r0["bodies"][0]["cylinders"][0]["radius"] == 15.0
    assert r0["attrs"] == {"MATERIAL": "45钢"}
    # 板类原型行：1 body 无圆柱（方料路线）
    assert sc["rows"][1]["body_count"] == 1
    assert sc["rows"][1]["bodies"][0]["cylinders"] == []


@pytest.mark.asyncio
async def test_export_assembly_stock_list_csv(tmp_path: Path):
    server = create_server(AsmStockBridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list", {"path": "asm46.csv"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["path"].endswith("asm46.csv")
    with open(tmp_path / "asm46.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    header = lines[0].split(",")
    for col in ("零件", "数量", "材料", "规格", "单件毛坯质量kg",
                "合计毛坯质量kg"):
        assert col in header
    # 轴类（z 向最长+平行解析圆柱）→ 棒料 Ø34×124，qty=3 合计=单件×3；
    # 45钢 → 表 7.85（与默认一致），材料列带值、备注记密度来源
    assert "shaft46.prt" in lines[1] and ",3," in lines[1]
    assert "Ø34×124" in lines[1] and "棒料" in lines[1]
    assert ",45钢," in lines[1]
    assert "材料 45钢 → 密度 7.85 g/cm³" in lines[1]
    one = float(lines[1].split(",")[11])
    total = float(lines[1].split(",")[12])
    assert abs(total - one * 3) < 1e-6
    assert abs(one - 0.884) < 0.01   # π×17²×124 mm³ × 7.85 g/cm³
    # 板类（无平行圆柱）→ 方料 104×84×14，qty=1，无材料属性 → 默认密度
    assert "plate46.prt" in lines[2] and "104×84×14" in lines[2]
    assert "方料" in lines[2] and ",1," in lines[2]
    assert "total blank mass" in sc["message"]
    assert "per-material density: 1/2 part(s) mapped (45钢→7.85)" in \
        sc["message"]


@pytest.mark.asyncio
async def test_export_assembly_stock_list_material_density(tmp_path: Path):
    # 材料映射进密度：铝 6061 → 2.70，质量按分件材质换算（采购口径）
    rows = _asm_stock_scan_rows()["rows"]
    rows[0]["attrs"] = {"MATERIAL": "铝6061"}
    scan = {"ok": True, "count": 2, "rows": rows,
            "result": "planning feed: 2 distinct prototype part(s)"}
    server = create_server(AsmStockBridge(scan), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list", {"path": "al.csv"})

    assert result.is_error is False
    with open(tmp_path / "al.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    # 轴：π×17²×124 mm³ × 2.70 g/cm³ ≈ 0.304 kg（钢 7.85 会是 0.884）
    one = float(lines[1].split(",")[11])
    total = float(lines[1].split(",")[12])
    assert abs(one - 0.304) < 0.01
    assert abs(total - one * 3) < 1e-6
    assert "材料 铝6061 → 密度 2.7 g/cm³" in lines[1]
    # 板无材料属性 → 默认 7.85
    one_plate = float(lines[2].split(",")[11])
    assert abs(one_plate - 0.960) < 0.01   # 104×84×14 mm³ × 7.85 g/cm³
    assert "per-material density: 1/2 part(s) mapped (铝6061→2.7)" in \
        result.structured_content["message"]


@pytest.mark.asyncio
async def test_export_assembly_stock_list_material_unmapped(tmp_path: Path):
    # 材料属性存在但查表未映射 → 默认密度兜底，备注/消息点名，绝不猜
    rows = _asm_stock_scan_rows()["rows"]
    rows[0]["attrs"] = {"材料": "ZAlSi9未知合金"}
    scan = {"ok": True, "count": 2, "rows": rows,
            "result": "planning feed: 2 distinct prototype part(s)"}
    server = create_server(AsmStockBridge(scan), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list", {"path": "unk.csv"})

    assert result.is_error is False
    with open(tmp_path / "unk.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert ",ZAlSi9未知合金," in lines[1]           # 材料列照常带值
    assert "材料 ZAlSi9未知合金 未映射 → 默认密度 7.85 g/cm³" in lines[1]
    one = float(lines[1].split(",")[11])
    assert abs(one - 0.884) < 0.01                  # 默认 7.85 兜底
    msg = result.structured_content["message"]
    assert "1 material(s) unmapped → default 7.85 g/cm³" in msg
    assert "per-material density: 0/2 part(s) mapped" in msg


@pytest.mark.asyncio
async def test_export_assembly_stock_list_use_material_false(tmp_path: Path):
    # use_material_density=False：一律用 density= 参数，不查表
    rows = _asm_stock_scan_rows()["rows"]
    rows[0]["attrs"] = {"MATERIAL": "铝6061"}
    scan = {"ok": True, "count": 2, "rows": rows,
            "result": "planning feed: 2 distinct prototype part(s)"}
    server = create_server(AsmStockBridge(scan), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list",
            {"path": "steel.csv", "use_material_density": False})

    assert result.is_error is False
    with open(tmp_path / "steel.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    lines = text.strip().splitlines()
    one = float(lines[1].split(",")[11])
    assert abs(one - 0.884) < 0.01                  # 7.85 参数兜底
    assert "密度" not in lines[1]                    # 备注不带密度来源
    assert "per-material density" not in \
        result.structured_content["message"]


def test_material_density_lookup():
    # 分件材质密度参考表（47 班）：精确 → 最长键前缀/包含 → 族前缀 → None
    from nx_mcp.certified import _material_density as d

    assert d("45") == 7.85 and d("45钢") == 7.85 and d("45 钢") == 7.85
    assert d("40Cr") == 7.85 and d("Q235-B") == 7.85 and d("Q345B") == 7.85
    assert d("A3") == 7.85 and d("GCR15") == 7.81
    assert d("304") == 7.93 and d("304L") == 7.93
    assert d("不锈钢304") == 7.93 and d("SUS304") == 7.93
    assert d("316L") == 7.98 and d("1CR18NI9TI") == 7.9
    assert d("2CR13") == 7.75 and d("430") == 7.7 and d("17-4PH") == 7.8
    assert d("不锈钢") == 7.9
    assert d("HT200") == 7.2 and d("HT200-GB") == 7.2
    assert d("HTX") == 7.2 and d("HT25-GB") == 7.2   # HT 族前缀兜底
    assert d("QT450-10") == 7.3 and d("球墨铸铁") == 7.3
    assert d("6061-T6") == 2.7 and d("LY12") == 2.78 and d("7075") == 2.81
    assert d("ZL104") == 2.65 and d("ZL999") == 2.68
    assert d("铝6061") == 2.7 and d("AL6061") == 2.7
    assert d("H62") == 8.5 and d("HPb59-1") == 8.5
    assert d("TC4") == 4.43 and d("TA2") == 4.51
    assert d("AZ91D") == 1.82
    assert d("尼龙PA66") == 1.15 and d("POM") == 1.41 and d("PTFE") == 2.2
    assert d("PEEK") == 1.3 and d("PET") == 1.38 and d("PE") == 0.95
    # 两字符别名只允许精确/前缀命中——"ZAlSi9…" 不含匹配 AL，不误判
    assert d("ZAlSi9未知合金") is None
    assert d("未知合金") is None and d("CR12MOV") is None
    assert d("") is None and d("   ") is None


@pytest.mark.asyncio
async def test_export_assembly_stock_list_xlsx(tmp_path: Path):
    server = create_server(AsmStockBridge(), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list",
            {"path": "asm46.csv", "fmt": "xlsx"})

    assert result.is_error is False
    assert result.structured_content["path"].endswith("asm46.xlsx")
    with zipfile.ZipFile(tmp_path / "asm46.xlsx") as zf:
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        wb = zf.read("xl/workbook.xml").decode("utf-8")
    assert "装配下料清单" in wb
    assert "shaft46.prt" in sheet and "合计毛坯质量kg" in sheet


@pytest.mark.asyncio
async def test_export_assembly_stock_list_no_assembly(tmp_path: Path):
    empty = {"ok": True, "count": 0, "rows": [], "result": "no components"}
    server = create_server(AsmStockBridge(empty), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list", {"path": "none.csv"})

    assert result.is_error is True
    assert "NX_NO_ASSEMBLY" in result.content[0].text
    assert not (tmp_path / "none.csv").exists()   # nothing written


@pytest.mark.asyncio
async def test_export_assembly_stock_list_no_bodies(tmp_path: Path):
    # 全部原型无实体（未加载/无特征）→ NX_NO_BODIES，不落文件
    rows = [{"part": "C:/w/x.prt", "name": "x", "qty": 2,
             "body_count": 0, "bodies": [], "attrs": {}}]
    scan = {"ok": True, "count": 1, "rows": rows,
            "result": "planning feed: 1 part(s), 0 solid body(ies)"}
    server = create_server(AsmStockBridge(scan), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list", {"path": "none.csv"})

    assert result.is_error is True
    assert "NX_NO_BODIES" in result.content[0].text
    assert not (tmp_path / "none.csv").exists()   # nothing written


@pytest.mark.asyncio
async def test_export_assembly_stock_list_no_body_part_kept(tmp_path: Path):
    # 有实体的件正常出格 + 无实体的件保留行（备注点名），绝不静默丢
    rows = _asm_stock_scan_rows()["rows"]
    rows.append({"part": "C:/w/ghost46.prt", "name": "ghost", "qty": 5,
                 "body_count": 0, "bodies": [], "attrs": {}})
    scan = {"ok": True, "count": 3, "rows": rows,
            "result": "planning feed: 3 part(s)"}
    server = create_server(AsmStockBridge(scan), Workspace(tmp_path))
    async with Client(server) as client:
        result = await client.call_tool(
            "nx_export_assembly_stock_list", {"path": "mixed.csv"})

    assert result.is_error is False
    with open(tmp_path / "mixed.csv", "rb") as fh:
        text = fh.read().decode("utf-8-sig")
    assert "ghost46.prt" in text
    assert "未取到实体" in text
    assert "1 part(s) had no solid body" in result.structured_content["message"]


# ---- 圆柱式直径标注 + 视图直线曲线清单 (shift 52) -----------------------

@pytest.mark.asyncio
async def test_cylindrical_dimension_lines_passthrough():
    bridge = RecordingBridge(
        {"status": "success", "message": "created 1 cylindrical dim(s)",
         "dimension": "DIM9"})
    server = create_server(bridge)

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_cylindrical_dimension",
            {"view_id": "0", "body_id": "1", "face_index": 2,
             "pos_x": 30.0, "pos_y": 20.0, "lines": "2,7"},
        )

    assert result.is_error is False
    method, params = bridge.calls[0]
    assert method == "nx_create_cylindrical_dimension"
    assert params["lines"] == "2,7"
    assert params["face_index"] == 2


@pytest.mark.asyncio
async def test_cylindrical_dimension_lines_bad_format_zero_traffic():
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_cylindrical_dimension",
            {"view_id": "0", "body_id": "1", "face_index": 2,
             "pos_x": 0.0, "pos_y": 0.0, "lines": "2;7"},
        )

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "nx_list_view_curves" in result.content[0].text


@pytest.mark.asyncio
async def test_cylindrical_dimension_lines_with_batch_face_rejected_zero_traffic():
    # lines= 是自动共识配对的逐面出路：face_index=-1（批量）自己挑对，
    # 两者同给没有定义——参数闸在触碰 NX 之前拒绝。
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_create_cylindrical_dimension",
            {"view_id": "0", "body_id": "1", "face_index": -1,
             "pos_x": 0.0, "pos_y": 0.0, "lines": "2,7"},
        )

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "single-face" in result.content[0].text


@pytest.mark.asyncio
async def test_list_view_curves_contract_passthrough():
    calls: list[tuple[str, dict]] = []

    class Bridge:
        async def call(self, method: str, params: dict):
            calls.append((method, params))
            return {
                "status": "success",
                "view_id": "VIEW_4",
                "count": 2,
                "lines": [
                    {"index": 0, "x1": 10.0, "y1": -15.0, "x2": 70.0,
                     "y2": -15.0, "length": 60.0, "kind": "SilhouetteCurve"},
                    {"index": 1, "x1": 10.0, "y1": 15.0, "x2": 70.0,
                     "y2": 15.0, "length": 60.0, "kind": "SectionCurve"},
                ],
                "view_origin": [-26.9, 0.0],
                "message": "2 straight curve(s) in view",
            }

    server = create_server(Bridge(), Workspace(Path(".")))

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_list_view_curves", {"view_id": "0"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["count"] == 2 and sc["view_id"] == "VIEW_4"
    assert sc["lines"][0]["index"] == 0
    assert sc["lines"][0]["kind"] == "SilhouetteCurve"
    assert sc["lines"][1]["kind"] == "SectionCurve"
    assert sc["view_origin"] == [-26.9, 0.0]
    method, params = calls[0]
    assert method == "nx_list_view_curves" and params == {"view_id": "0"}


# ---- 配合公差查询 (nx_query_fit_tolerance, shift 52 task 2) -------------

@pytest.mark.asyncio
async def test_query_fit_tolerance_contract_zero_traffic():
    # 纯 Python 查表（nx_query_thread_callouts 同款）：桥零调用，
    # NX 不在运行也可用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_fit_tolerance", {"nominal": 25.0, "fit": "H7/g6"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["query_kind"] == "limits"
    assert [r["code"] for r in sc["rows"]] == ["H7", "g6"]
    hole, shaft = sc["rows"]
    assert hole["role"] == "hole" and hole["upper_um"] == 21
    assert shaft["role"] == "shaft" and shaft["lower_um"] == -20
    assert sc["pair"]["kind"] == "clearance"
    assert sc["pair"]["ymax_um"] == 41 and sc["pair"]["ymin_um"] == 7
    assert "间隙配合" in sc["message"]
    assert sc["coverage"]  # 覆盖包络随行


@pytest.mark.asyncio
async def test_query_fit_tolerance_it_only():
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_fit_tolerance", {"nominal": 25.0, "fit": "IT7"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["query_kind"] == "it" and sc["it_um"] == 21.0
    assert sc["rows"] == [] and sc["pair"] is None


@pytest.mark.asyncio
async def test_query_fit_tolerance_not_in_table_envelope():
    # 覆盖之外显式 NX_FIT_NOT_IN_TABLE（绝不硬造），消息点名包络与手册
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_fit_tolerance", {"nominal": 200.0, "fit": "g6"})

    assert result.is_error is True
    assert "NX_FIT_NOT_IN_TABLE" in result.content[0].text
    assert "GB/T 1800.1" in result.content[0].text


@pytest.mark.asyncio
async def test_query_fit_tolerance_bad_params_envelope():
    # J6：孔字母仍未覆盖（53 班后 K~S 已入表，J/T 照旧显式拒绝）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_fit_tolerance", {"nominal": 25.0, "fit": "J6"})

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


@pytest.mark.asyncio
async def test_query_fit_tolerance_ks_hole_contract():
    # 53 班：孔侧 K~S 入表（Δ 特殊规则）。N7@25 = -7/-28 与 NX ISO 回显
    # 逐位对账（work/test_fitks_probe_20261121.py），桥仍零调用。
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_fit_tolerance", {"nominal": 25.0, "fit": "N7/h6"})

    assert result.is_error is False
    sc = result.structured_content
    assert [r["code"] for r in sc["rows"]] == ["N7", "h6"]
    hole, shaft = sc["rows"]
    assert hole["role"] == "hole"
    assert (hole["upper_um"], hole["lower_um"]) == (-7, -28)
    assert sc["pair"]["kind"] == "transition"
    assert (sc["pair"]["ymax_um"], sc["pair"]["ymin_um"]) == (6, -28)
    assert "过渡配合" in sc["message"]


# ---- 键槽查询 (nx_query_keyway, shift 54) -------------------------------

@pytest.mark.asyncio
async def test_query_keyway_contract_zero_traffic():
    # 纯 Python 查表（fit/thread 查询同款）：桥零调用，NX 不在运行也可用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_keyway", {"d": 25.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["segment"] == ">22~30"
    assert sc["key_b"] == 8.0 and sc["key_h"] == 7.0
    assert (sc["t1_mm"], sc["t2_mm"]) == (4.0, 3.3)
    assert sc["t1_tol"] == "+0.2/0"
    assert sc["conn_cn"] == "正常联结"
    assert sc["shaft_zone"]["code"] == "N9"
    assert (sc["shaft_zone"]["upper_um"], sc["shaft_zone"]["lower_um"]) == (0, -36)
    assert sc["hub_zone"]["code"] == "JS9"
    assert (sc["hub_zone"]["upper_um"], sc["hub_zone"]["lower_um"]) == (18, -18)
    assert sc["key_mark"] == "GB/T 1096 键 8×7×L"
    assert sc["removal_thread"] == "M3"
    assert len(sc["length_series"]) == 36
    assert sc["coverage"]  # 覆盖包络随行
    assert "d−t1" in sc["message"] and "d+t2" in sc["message"]


@pytest.mark.asyncio
async def test_query_keyway_tight_contract():
    # conn=tight：轴/毂均 P9（b=8 -> -15/-51，教材 -0.042 勘误规避）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_keyway", {"d": 25.0, "conn": "tight"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["conn_cn"] == "紧密联结"
    assert sc["shaft_zone"]["code"] == "P9" and sc["hub_zone"]["code"] == "P9"
    assert (sc["shaft_zone"]["upper_um"], sc["shaft_zone"]["lower_um"]) == (-15, -51)


@pytest.mark.asyncio
async def test_query_keyway_not_in_table_envelope():
    # 覆盖之外显式 NX_KEYWAY_NOT_IN_TABLE（绝不硬造），消息点名包络
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_keyway", {"d": 300.0})

    assert result.is_error is True
    assert "NX_KEYWAY_NOT_IN_TABLE" in result.content[0].text
    assert "6~230" in result.content[0].text


@pytest.mark.asyncio
async def test_query_keyway_bad_conn_envelope():
    # conn 未知值显式拒绝，错误文本即操作指引（三种合法值随行）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_keyway", {"d": 25.0, "conn": "xxx"})

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "normal" in result.content[0].text
    assert "tight" in result.content[0].text
    assert "loose" in result.content[0].text


# ---- 中心孔查询 (nx_query_center_hole, shift 55) -------------------------

@pytest.mark.asyncio
async def test_query_center_hole_contract_zero_traffic():
    # 纯 Python 查表（fit/thread/keyway 查询同款）：桥零调用，NX 不在
    # 运行也可用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_center_hole", {"d": 4.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["query_kind"] == "A" and sc["type_cn"] == "不带护锥"
    assert sc["d_nominal"] == 4.0 and sc["thread"] == ""
    assert sc["bracketed"] is False
    cols = {c["name"]: c["value_mm"] for c in sc["columns"]}
    assert (cols["D"], cols["l2"], cols["t"]) == (8.5, 3.90, 3.5)
    # GB/T 4459.5-1999 标注对（可以保留 -> A 型 D=4/D1=8.5）
    assert sc["marking"] == "A4/8.5"
    assert len(sc["d_list"]) == 14
    assert sc["coverage"]
    assert "GB/T 145-2001" in sc["message"]
    assert "要求保留" in "".join(sc["notes"])


@pytest.mark.asyncio
async def test_query_center_hole_c_thread_contract():
    # C 型：d=8 -> M8（螺纹孔口 D1/60°锥大端 D2/120°护锥大端 D3/l/l1）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_center_hole", {"d": 8.0, "kind": "C"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["query_kind"] == "C" and sc["thread"] == "M8"
    cols = {c["name"]: c["value_mm"] for c in sc["columns"]}
    assert (cols["D1"], cols["D2"], cols["D3"], cols["l"], cols["l1"]) == (
        8.4, 12.2, 13.2, 6.0, 3.3)
    # C 型标记格式无源不硬造（留空 + 指路 4459.5）
    assert sc["marking"] == ""
    assert "GB/T 4459.5" in sc["message"]


@pytest.mark.asyncio
async def test_query_center_hole_not_in_table_envelope():
    # 覆盖之外显式 NX_CENTER_HOLE_NOT_IN_TABLE（绝不硬造），消息点名系列
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_center_hole", {"d": 15.0})

    assert result.is_error is True
    assert "NX_CENTER_HOLE_NOT_IN_TABLE" in result.content[0].text
    assert "0.5~10" in result.content[0].text


@pytest.mark.asyncio
async def test_query_center_hole_bad_kind_envelope():
    # kind 未知值显式拒绝，错误文本即操作指引（四种合法型式随行）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_center_hole", {"d": 4.0, "kind": "X"})

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    for letter in ("A", "B", "C", "R"):
        assert letter in result.content[0].text


# ---- 砂轮越程槽查询 (nx_query_relief_groove, shift 56) ---------------------

@pytest.mark.asyncio
async def test_query_relief_groove_contract_zero_traffic():
    # 纯 Python 查表（fit/thread/keyway/center_hole 查询同款）：桥零调用，
    # NX 不在运行也可用；表1 d=25 落 >10~50 段、段内 2 列全回
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_relief_groove", {"d": 25.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 1 and sc["table_cn"] == "回转面及端面"
    assert sc["query_kind"] == "A" and sc["kind_cn"] == "磨外圆"
    assert sc["d_segment"] == ">10~50"
    cols = sc["columns"]
    assert len(cols) == 2
    assert (cols[0]["index"], cols[0]["b1_mm"], cols[0]["h_mm"],
            cols[0]["r_mm"], cols[0]["b2_mm"]) == (4, 2.0, 0.3, 0.8, 4.0)
    assert (cols[1]["index"], cols[1]["b1_mm"], cols[1]["h_mm"],
            cols[1]["r_mm"]) == (5, 3.0, 0.4, 1.0)
    assert "r≤3h" in "".join(sc["notes"])
    assert "GB/T 6403.5-2008" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_relief_groove_t4_guide_rail_contract():
    # 表4 燕尾导轨：H=12 落 10~16 组，b=h=3、r=1.0（b/h 同值同跨双源钉死）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_relief_groove", {"d": 12.0, "table": 4})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 4 and sc["table_cn"] == "燕尾导轨"
    assert sc["d_segment"] == "10~16"
    col = sc["columns"][0]
    assert (col["b_mm"], col["h_mm"], col["r_mm"]) == (3.0, 3.0, 1.0)
    assert "α=30°~60°" in sc["message"]


@pytest.mark.asyncio
async def test_query_relief_groove_not_in_table_envelope():
    # 表5 H 非系列值显式拒绝（绝不硬造），消息点名系列
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_relief_groove", {"d": 45.0, "table": 5})

    assert result.is_error is True
    assert "NX_RELIEF_GROOVE_NOT_IN_TABLE" in result.content[0].text
    assert "8, 10, 12" in result.content[0].text


@pytest.mark.asyncio
async def test_query_relief_groove_bad_params_envelope():
    # kind= 只属于表1；非法 table 点名五张表；坏 kind 点名 A~F 六字母
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_relief_groove", {"d": 3.0, "table": 2, "kind": "B"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "kind" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_relief_groove", {"d": 25.0, "table": 6})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    for name in ("回转面及端面", "平面", "V形", "燕尾导轨", "矩形导轨"):
        assert name in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_relief_groove", {"d": 25.0, "kind": "X"})
    assert result.is_error is True
    for letter in ("A", "B", "C", "D", "E", "F"):
        assert letter in result.content[0].text


# ---- 半圆键查询 (nx_query_woodruff, shift 56) -------------------------------

@pytest.mark.asyncio
async def test_query_woodruff_contract_zero_traffic():
    # 纯 Python 查表（fit/keyway/center_hole/relief 查询同款）：桥零调用，
    # NX 不在运行也可用；b=5 同宽 3 行全回
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_woodruff", {"b": 5.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["query_b"] == 5.0 and len(sc["rows"]) == 3
    specs = [r["spec_normal"] for r in sc["rows"]]
    assert specs == ["5×6.5×16", "5×7.5×19", "5×9×22"]
    row = sc["rows"][0]
    assert row["spec_flat"] == "5×5.2×19" and row["d1_flat_mm"] == 19.0
    assert (row["t1_mm"], row["t1_tol"], row["t2_mm"], row["t2_tol"]) == (
        4.5, "+0.2/0", 2.3, "+0.1/0")
    assert (row["r_min"], row["r_max"]) == (0.16, 0.25)
    # 槽宽公差带推导值随行（GB/T 1800.1 在 b 处）
    assert row["zone_n9_shaft"]["upper_mm"] == 0.0
    assert row["zone_n9_shaft"]["lower_mm"] == -0.030
    assert row["zone_d10_hub"]["upper_mm"] == 0.078
    assert row["key_mark"] == "GB/T 1099.1 键 5×6.5×16"
    assert row["key_b_tol"] == "0/-0.025"
    assert "GB/T 1184-1996" in "".join(sc["notes"])
    assert "GB/T 1098-2003" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_woodruff_b3_two_rows_contract():
    # b=3 两行（3×5×13 / 3×6.5×16）；h=5 归 h12 −0.12 段（官方分格线钉死）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_woodruff", {"b": 3.0})

    assert result.is_error is False
    sc = result.structured_content
    assert [r["spec_normal"] for r in sc["rows"]] == ["3×5×13", "3×6.5×16"]
    assert sc["rows"][0]["key_h_tol"] == "h12 0/-0.12"
    assert sc["rows"][1]["key_h_tol"] == "h12 0/-0.15"
    assert "同宽 2 行" in sc["message"]


@pytest.mark.asyncio
async def test_query_woodruff_not_in_table_envelope():
    # 覆盖外显式 NX_WOODRUFF_NOT_IN_TABLE（绝不硬造），消息点名系列
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_woodruff", {"b": 12.0})

    assert result.is_error is True
    assert "NX_WOODRUFF_NOT_IN_TABLE" in result.content[0].text
    assert "1|1.5|2|2.5|3|4|5|6|8|10" in result.content[0].text


@pytest.mark.asyncio
async def test_query_woodruff_bad_b_envelope():
    # d/b≤0 显式拒绝（NX_BAD_TOOL_PARAMS）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_woodruff", {"b": 0.0})

    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 螺纹收尾/肩距/退刀槽查询 (nx_query_thread_undercut, shift 57) ----------

@pytest.mark.asyncio
async def test_query_thread_undercut_contract_zero_traffic():
    # 纯 Python 查表（fit/keyway/center_hole/relief/woodruff 查询同款）：
    # 桥零调用，NX 不在运行也可用；外螺纹 P=2 nominal=30 全字段钉值
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut",
            {"pitch": 2.0, "side": "external", "nominal": 30.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["side"] == "external" and sc["side_cn"] == "外螺纹"
    assert sc["query_pitch"] == 2.0 and sc["nominal"] == 30.0
    run = sc["runout"]
    assert (run["x_general_mm"], run["x_short_mm"], run["a_general_mm"],
            run["a_long_mm"], run["a_short_mm"]) == (5.0, 2.5, 6.0, 8.0, 4.0)
    u = sc["undercut"]
    assert (u["g2_max_mm"], u["g1_min_mm"], u["dg_expr"],
            u["dg_offset_mm"], u["r_mm"]) == (6.0, 3.4, "d-3", 3.0, 1.0)
    rv = sc["resolved"]
    assert (rv["diameter_mm"], rv["tol_code"], rv["es_um"], rv["ei_um"],
            rv["upper_mm"], rv["lower_mm"]) == (27.0, "h13", 0.0, -330.0,
                                                27.0, 26.67)
    assert "α 不应小于 30°" in "".join(sc["notes"])
    assert "GB/T 3-1997" in sc["message"] and "dg=27 h13" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_thread_undercut_internal_contract():
    # 内螺纹 P=2 nominal=20：G1 一般/短的 + Dg=D+0.5 + H13 +330/0
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut",
            {"pitch": 2.0, "side": "internal", "nominal": 20.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["side"] == "internal" and sc["side_cn"] == "内螺纹"
    run = sc["runout"]
    assert (run["x_general_mm"], run["x_short_mm"], run["a_general_mm"],
            run["a_long_mm"], run["a_short_mm"]) == (8.0, 4.0, 10.0, 16.0, 0.0)
    u = sc["undercut"]
    assert (u["G1_general_mm"], u["G1_short_mm"], u["Dg_expr"],
            u["R_mm"]) == (8.0, 4.0, "D+0.5", 1.0)
    rv = sc["resolved"]
    assert (rv["diameter_mm"], rv["tol_code"], rv["es_um"], rv["ei_um"],
            rv["upper_mm"], rv["lower_mm"]) == (20.5, "H13", 330.0, 0.0,
                                                20.83, 20.5)
    assert "120°" in "".join(sc["notes"])
    assert "Dg=20.5 H13" in sc["message"]


@pytest.mark.asyncio
async def test_query_thread_undercut_p020_no_undercut_contract():
    # P=0.2 在表2 无行（表2 自 0.25 起）：runout 照回 + undercut=null +
    # notes 点名（不硬造）；resolved 亦为 null
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut", {"pitch": 0.2})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["runout"]["x_general_mm"] == 0.5
    assert sc["undercut"] is None and sc["resolved"] is None
    assert any("表2" in n and "0.25" in n for n in sc["notes"])


@pytest.mark.asyncio
async def test_query_thread_undercut_not_in_table_envelope():
    # 螺距非公称（1.1）显式拒绝（绝不硬造），消息点名系列
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut", {"pitch": 1.1})

    assert result.is_error is True
    assert "NX_THREAD_UNDERCUT_NOT_IN_TABLE" in result.content[0].text
    assert "0.2" in result.content[0].text


@pytest.mark.asyncio
async def test_query_thread_undercut_bad_params_envelope():
    # side 非法点名两合法值；pitch<=0 拒绝；nominal 超 IT 包络拒绝
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut", {"pitch": 2.0, "side": "foo"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "external" in result.content[0].text
    assert "internal" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut", {"pitch": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool(
            "nx_query_thread_undercut",
            {"pitch": 2.0, "nominal": 600.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "0~500" in result.content[0].text


# ---- 矩形花键尺寸系列查询 (nx_query_spline, shift 57 之二) ------------------

@pytest.mark.asyncio
async def test_query_spline_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；d=23 轻中两行全字段钉值
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spline", {"d": 23.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["query_d"] == 23.0
    light = sc["light"]
    assert (light["spec"], light["n_keys"], light["D_mm"], light["B_mm"],
            light["c_mm"], light["r_mm"], light["d1_min_mm"],
            light["a_min_mm"]) == ("6x23x26x6", 6, 26.0, 6.0, 0.2, 0.1,
                                   22.0, 3.5)
    medium = sc["medium"]
    assert (medium["spec"], medium["D_mm"], medium["B_mm"],
            medium["d1_min_mm"]) == ("6x23x28x6", 28.0, 6.0, 21.2)
    assert "小径定心" in "".join(sc["notes"])
    assert "GB/T 1144-2001" in sc["message"]
    # 消息不携带公差带代号（v1 不硬造标记）
    assert "H7" not in sc["message"] and "f7" not in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_spline_light_none_contract():
    # d=13：轻系列无行（自 d=23 起）-> light=null + note 点名（不硬造）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spline", {"d": 13.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["light"] is None
    assert sc["medium"]["spec"] == "6x13x16x3.5"
    assert any("轻系列自 d=23 起" in n for n in sc["notes"])


@pytest.mark.asyncio
async def test_query_spline_not_in_table_envelope():
    # 小径非公称（22）显式拒绝（绝不硬造），消息点名系列
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spline", {"d": 22.0})

    assert result.is_error is True
    assert "NX_SPLINE_NOT_IN_TABLE" in result.content[0].text
    assert "112" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spline", {"d": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 一般公差查询 (nx_query_general_tolerance, shift 58) --------------------

@pytest.mark.asyncio
async def test_query_general_tolerance_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；size=25 缺省 m 级全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 25.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 1 and sc["table_cn"] == "线性尺寸"
    assert sc["segment"] == ">6~30"
    assert sc["tol_class"] == "m" and sc["class_cn"] == "中等 m"
    assert sc["deviation"] == "±0.2"
    assert sc["upper_mm"] == 0.2 and sc["lower_mm"] == -0.2
    assert sc["tolerance_mm"] == 0.4
    assert sc["limit_upper_mm"] == 25.2 and sc["limit_lower_mm"] == 24.8
    assert sc["row_mm"] == {"f": 0.1, "m": 0.2, "c": 0.5, "v": 1.0}
    assert "GB/T 1804-m" in "\n".join(sc["notes"])
    assert "GB/T 1804-2000" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_general_tolerance_empty_cell_contract():
    # f 级 >2000~4000 分段标准印"—"：置空 + note 点名，行内 m/c/v 照回
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 3000.0, "tol_class": "f"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["segment"] == ">2000~4000"
    assert sc["deviation"] == "-" and sc["upper_mm"] is None
    assert sc["row_mm"] == {"f": None, "m": 2.0, "c": 4.0, "v": 8.0}
    assert any("绝不编造" in n for n in sc["notes"])


@pytest.mark.asyncio
async def test_query_general_tolerance_angle_contract():
    # 表3 角度尺寸：短边 30 mm 属 >10~50，m 级 ±30′（(0,30) 精确对）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 30.0, "table": 3})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 3 and sc["table_cn"] == "角度尺寸"
    assert sc["segment"] == ">10~50"
    assert sc["deviation"] == "±30′"
    assert sc["dev_deg"] == 0 and sc["dev_min"] == 30
    assert sc["upper_deg"] == pytest.approx(0.5, rel=1e-9)
    assert sc["row_display"]["f"] == "±30′" and sc["row_display"]["c"] == "±1°"
    assert sc["row_mm"] is None and sc["row_deg"]["v"] == pytest.approx(2.0)


@pytest.mark.asyncio
async def test_query_general_tolerance_envelopes():
    # 覆盖外 / 坏等级 / 坏表号 / size<=0 四面信封，全过桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 5000.0})
    assert result.is_error is True
    assert "NX_GENERAL_TOL_NOT_IN_TABLE" in result.content[0].text
    assert "0.5~4000" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 25.0, "tol_class": "x"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 25.0, "table": 4})
    assert result.is_error is True
    assert "线性尺寸" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_general_tolerance",
                                        {"size": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 未注形位公差查询 (nx_query_geo_tolerance, shift 59) --------------------

@pytest.mark.asyncio
async def test_query_geo_tolerance_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；size=200 缺省 K 级表1
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 200.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 1 and sc["table_cn"] == "直线度和平面度"
    assert sc["segment"] == ">100~300"
    assert sc["tol_class"] == "K" and sc["class_cn"] == "K 级"
    # 公差带宽度语义：单值，无 ±极限尺寸对
    assert sc["value_mm"] == 0.4 and sc["value_display"] == "0.4"
    assert sc["row_mm"] == {"H": 0.2, "K": 0.4, "L": 0.8}
    assert "GB/T 1184-K" in "\n".join(sc["notes"])
    assert "公差带宽度" in sc["message"]
    assert "GB/T 1184-1996" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_geo_tolerance_sym_merged_contract():
    # 表3 对称度合并格（官方分格线像素钉死）：K 级 >100~300 → 0.6
    # （与 ≤100 共值合并格）；H 全段 0.5
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 200.0, "table": 3})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 3 and sc["table_cn"] == "对称度"
    assert sc["segment"] == ">100~300"
    assert sc["value_mm"] == 0.6
    assert sc["row_mm"] == {"H": 0.5, "K": 0.6, "L": 1.0}
    joined = "\n".join(sc["notes"])
    assert "合并格" in joined and "跨" in joined


@pytest.mark.asyncio
async def test_query_geo_tolerance_runout_contract():
    # 表4 圆跳动：无 size（缺省 0.0 不触发拒绝）——K 级 0.2 与长度无关
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"table": 4})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 4 and sc["table_cn"] == "圆跳动"
    assert sc["query_size"] is None and sc["segment"] is None
    assert sc["value_mm"] == 0.2
    assert sc["row_mm"] == {"H": 0.1, "K": 0.2, "L": 0.5}
    assert "与基本长度无关" in sc["message"]


@pytest.mark.asyncio
async def test_query_geo_tolerance_envelopes():
    # 覆盖外 / 坏等级 / 表4+size / size<=0 / 坏表号 五面信封，全过桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 3500.0})
    assert result.is_error is True
    assert "NX_GEO_TOL_NOT_IN_TABLE" in result.content[0].text
    assert "3000" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 80.0, "tol_class": "x"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 50.0, "table": 4})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "与基本长度无关" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 0.0, "table": 2})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_geo_tolerance",
                                        {"size": 80.0, "table": 9})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "圆跳动" in result.content[0].text


# ---- 圆柱头用沉孔查询 (nx_query_counterbore, shift 59b) ---------------------

@pytest.mark.asyncio
async def test_query_counterbore_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；M6 socket 全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 6.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 1 and sc["head"] == "socket"
    assert sc["nominal"] == 6.0
    assert sc["d2_mm"] == 11.0 and sc["t_mm"] == 6.8
    assert sc["d1_mm"] == 6.6 and sc["d3_mm"] is None
    joined = "\n".join(sc["notes"])
    assert "H13" in joined and "GB/T 152.2-2014" in joined
    assert "GB/T 152.3-1988" in sc["message"] and "H13" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_counterbore_cheese_contract():
    # 表2 cheese：M8 -> d2 15/t 6.0/d1 9.0；与表1 同规格 t 不同
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 8.0, "head": "cheese"})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["table"] == 2 and sc["head"] == "cheese"
    assert sc["d2_mm"] == 15.0 and sc["t_mm"] == 6.0
    assert sc["d1_mm"] == 9.0 and sc["d3_mm"] is None


@pytest.mark.asyncio
async def test_query_counterbore_d3_contract():
    # M12 起 d3 有值（表1）：20/13.0/16/13.5
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 12.0})

    assert result.is_error is False
    sc = result.structured_content
    assert (sc["d2_mm"], sc["t_mm"], sc["d3_mm"],
            sc["d1_mm"]) == (20.0, 13.0, 16.0, 13.5)


@pytest.mark.asyncio
async def test_query_counterbore_envelopes():
    # 覆盖外 / 坏 head / nominal<=0 三面信封，全过桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 42.0})
    assert result.is_error is True
    assert "NX_COUNTERBORE_NOT_IN_TABLE" in result.content[0].text
    assert "GB/T 152.3-1988" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 2.0, "head": "cheese"})
    assert result.is_error is True
    assert "NX_COUNTERBORE_NOT_IN_TABLE" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 6.0, "head": "hex"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_counterbore",
                                        {"nominal": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 沉头螺钉用沉孔查询 (nx_query_countersink, shift 60) ---------------------

@pytest.mark.asyncio
async def test_query_countersink_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；公称 4 全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_countersink",
                                        {"nominal": 4.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["nominal"] == 4.0
    assert sc["thread_m"] == "M4" and sc["thread_st"] == "ST4.2"
    assert sc["dh_min_mm"] == 4.50 and sc["dh_max_mm"] == 4.68
    assert sc["dc_min_mm"] == 9.4 and sc["dc_max_mm"] == 9.6
    assert sc["t_approx_mm"] == 2.55
    joined = "\n".join(sc["notes"])
    assert "90°±1°" in joined and "φIT12" in joined
    assert "沉孔 GB/T 152.2-4" in joined
    assert "GB/T 152.2-2014" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_countersink_st_only_and_cancelled():
    # 5.5 行仅 ST（注b 规格照录）；M12 → 2014 取消规格 NOT_IN_TABLE
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_countersink",
                                        {"nominal": 5.5})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["thread_m"] is None and sc["thread_st"] == "ST5.5"
    assert sc["dh_min_mm"] == 6.00 and sc["t_approx_mm"] == 2.88

    async with Client(server) as client:
        result = await client.call_tool("nx_query_countersink",
                                        {"nominal": 12.0})
    assert result.is_error is True
    assert "NX_COUNTERSINK_NOT_IN_TABLE" in result.content[0].text
    assert "cancelled" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_countersink",
                                        {"nominal": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 沉头木螺钉用沉孔查询 (nx_query_wood_screw_countersink, shift 62) --------

@pytest.mark.asyncio
async def test_query_wood_screw_countersink_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；公称 5 全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_wood_screw_countersink",
                                        {"nominal": 5.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["nominal"] == 5.0
    assert sc["d1_min_mm"] == 5.5 and sc["d1_max_mm"] == 5.68
    assert sc["dc_min_mm"] == 11.2 and sc["dc_max_mm"] == 11.47
    assert sc["t_approx_mm"] == 3.0
    joined = "\n".join(sc["notes"])
    assert "90°±1°" in joined and "φIT12|A" in joined
    assert "沉孔 GB/T 152.5-<公称规格>" in joined
    assert "GB/T 152.5-2014" in sc["message"]
    assert "13" in sc["coverage"]


@pytest.mark.asyncio
async def test_query_wood_screw_countersink_envelopes():
    # 三面信封：出表（绝不搬 1988/插值）+ 非正公称；桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_wood_screw_countersink",
                                        {"nominal": 1.6})
    assert result.is_error is False
    assert result.structured_content["d1_min_mm"] == 1.8

    async with Client(server) as client:
        result = await client.call_tool("nx_query_wood_screw_countersink",
                                        {"nominal": 1.8})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_WOOD_SCREW_COUNTERSINK_NOT_IN_TABLE" in text
    assert "1988" in text and "interpolate" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_wood_screw_countersink",
                                        {"nominal": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 铆钉用通孔查询 (nx_query_rivet_hole, shift 63) --------------------------

@pytest.mark.asyncio
async def test_query_rivet_hole_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；d=6 缺省精装配全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_rivet_hole",
                                        {"nominal": 6.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success" and sc["nominal"] == 6.0
    assert sc["fit"] == "fine" and sc["fit_cn"] == "精装配"
    assert sc["d0_mm"] == 6.2
    joined = "\n".join(sc["notes"])
    assert "大于铆钉公称直径" in joined and "3~5mm" in joined
    assert "无公差带标注" in joined
    assert "GB/T 152.1-1988" in sc["message"]
    assert "26" in sc["coverage"]

    # 粗装配档 + 同规格另一档回显（d=12 两档都有值）
    async with Client(server) as client:
        result = await client.call_tool("nx_query_rivet_hole",
                                        {"nominal": 12.0, "fit": "coarse"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["d0_mm"] == 13.0
    assert "精装配列 d0=12.4" in sc["message"]


@pytest.mark.asyncio
async def test_query_rivet_hole_envelopes():
    # 四面信封：档位无值 / 出表（绝不借 5277/插值）/ medium 显式拒绝 /
    # nominal<=0；桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    # 系列规格但所选档印空（精装配 d≥18 / 粗装配 d<10）
    async with Client(server) as client:
        result = await client.call_tool("nx_query_rivet_hole",
                                        {"nominal": 20.0, "fit": "fine"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_RIVET_HOLE_NOT_IN_TABLE" in text
    assert "not a 0" in text

    # 出两档系列
    async with Client(server) as client:
        result = await client.call_tool("nx_query_rivet_hole",
                                        {"nominal": 9.0})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_RIVET_HOLE_NOT_IN_TABLE" in text
    assert "5277" in text and "interpolate" in text

    # medium 显式拒绝（152.1 无中等装配列——防 5277 串档）
    async with Client(server) as client:
        result = await client.call_tool("nx_query_rivet_hole",
                                        {"nominal": 6.0, "fit": "medium"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
    assert "NO" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_rivet_hole",
                                        {"nominal": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 中心钻查询 (nx_query_center_drill, shift 64) -----------------------------

@pytest.mark.asyncio
async def test_query_center_drill_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；A 型 d=2.5 全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 2.5})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["kind"] == "A" and sc["d_mm"] == 2.5
    assert sc["shank_dia_mm"] == 6.3
    assert sc["overall_len_mm"] == 45.0 and sc["overall_len_tol"] == "±2"
    assert sc["point_len_mm"] == 3.1 and sc["point_len_tol"] == "+1/0"
    assert sc["marking"] == "中心钻 A2.5/6.3"
    assert sc["feed_mm_per_rev"] == 0.03
    assert sc["test_drill_depth_mm"] == 5.5
    joined = "\n".join(sc["notes"])
    assert "GB/T 6078-2016" in joined and "1998" in joined
    assert "DIN 333-1986" in joined
    assert "GB/T 6078 A 中心钻" in sc["message"]
    assert "36 行" in sc["coverage"]

    # B 型档（d2/r 列按型回显）+ 切削字段（d=1.0 手动档）
    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 3.15, "kind": "B"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["shank_dia_mm"] == 11.2 and sc["d2_mm"] == 6.7
    assert sc["test_drill_depth_mm"] == 8.0
    assert "中心钻 B3.15/11.2" in sc["message"]

    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 1.0})
    sc = result.structured_content
    assert sc["feed_mm_per_rev"] is None and sc["feed_manual"] is True
    assert sc["test_drill_depth_mm"] == 2.3


@pytest.mark.asyncio
async def test_query_center_drill_envelopes():
    # 五面信封：B 型查 A 独有行（kind 提示）/ 出系列（DIN 12.5 不采）/
    # kind=C 显式拒绝 / d<=0 / 非系列绝不插值；桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    # B 型无 0.80 行（A 型括号行独有）——错误点名 kind=A 可查
    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 0.8, "kind": "B"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_CENTER_DRILL_NOT_IN_TABLE" in text
    assert "kind=A" in text

    # 出系列 + DIN 差异点名
    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 12.5})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_CENTER_DRILL_NOT_IN_TABLE" in text
    assert "DIN" in text

    # 非系列间隙绝不插值
    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 2.51})
    assert result.is_error is True
    assert "NX_CENTER_DRILL_NOT_IN_TABLE" in result.content[0].text

    # GB/T 6078 无 C 型中心钻——kind=C 显式拒绝并指路 nx_query_center_hole
    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 2.5, "kind": "C"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text
    assert "C" in text and "center_hole" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_center_drill",
                                        {"d": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 材料牌号查询 (nx_query_material, shift 65) -------------------------------

@pytest.mark.asyncio
async def test_query_material_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；45 全字段 + 65Mn
    # 高锰档 + 08Al 变体（脚注 b 可空下限）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "45"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["grade"] == "45" and sc["uni_code"] == "U20452"
    assert (sc["c_min_pct"], sc["c_max_pct"]) == (0.42, 0.50)
    assert (sc["mn_min_pct"], sc["mn_max_pct"]) == (0.50, 0.80)
    assert (sc["normalize_temp_c"], sc["quench_temp_c"],
            sc["temper_temp_c"]) == (850, 840, 600)
    assert sc["quench_medium"] == "水淬"
    assert sc["tensile_min_mpa"] == 600 and sc["yield_min_mpa"] == 355
    assert sc["elongation_min_pct"] == 16 and sc["reduction_min_pct"] == 40
    assert sc["impact_ku2_min_j"] == 39
    assert sc["hbw_untreated_max"] == 229 and sc["hbw_annealed_max"] == 197
    joined = "\n".join(sc["notes"])
    assert "GB/T 699-2015" in joined and "R_p0.2" in joined
    assert "±30℃" in joined
    assert "GB/T 699-2015 优质碳素结构钢 45（U20452）" in sc["message"]
    assert "28 牌号" in sc["coverage"]

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "65mn"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["grade"] == "65Mn"
    assert sc["mn_min_pct"] == 0.90 and sc["mn_max_pct"] == 1.20
    assert sc["tensile_min_mpa"] == 735
    assert sc["quench_temp_c"] is None and sc["quench_medium"] is None

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "08Al"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["al_variant"] is True
    assert sc["c_min_pct"] is None and sc["c_max_pct"] == 0.11
    assert (sc["al_min_pct"], sc["al_max_pct"]) == (0.020, 0.070)
    assert sc["tensile_min_mpa"] == 325  # 表2 无 08Al 行，按 08 行


@pytest.mark.asyncio
async def test_query_material_envelopes():
    # 五面信封：沸腾钢 F（2015 取消）/ A/E 质量后缀（冶金质量分类
    # 取消）/ 合金钢指路 3077 / 弹簧钢指路 1222 / 出表绝不插值 /
    # 空牌号 BAD_PARAMS；桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "08F"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_MATERIAL_NOT_IN_TABLE" in text and "沸腾钢" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "45A"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_MATERIAL_NOT_IN_TABLE" in text
    assert "冶金质量" in text and "45 本身可查" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "40Cr"})
    assert result.is_error is True
    assert "GB/T 3077" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "60Si2Mn"})
    assert result.is_error is True
    assert "GB/T 1222" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "44"})
    assert result.is_error is True
    assert "NX_MATERIAL_NOT_IN_TABLE" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_material",
                                        {"grade": "  "})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 六角头螺栓螺母用沉孔查询 (nx_query_spotface, shift 60) -------------------

@pytest.mark.asyncio
async def test_query_spotface_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；M12 全字段（d3 有值）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spotface",
                                        {"nominal": 12.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["nominal"] == 12.0
    assert sc["d2_mm"] == 26.0 and sc["d3_mm"] == 16.0
    assert sc["d1_mm"] == 13.5
    joined = "\n".join(sc["notes"])
    assert "H15" in joined and "H13" in joined
    assert "无数值 t 列" in joined
    assert "GB/T 152.4-1988" in sc["message"] and "d2=26" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_spotface_envelopes():
    # 覆盖外 / d3 置空行 / nominal<=0 三面信封，全过桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spotface",
                                        {"nominal": 3.5})
    assert result.is_error is True
    assert "NX_SPOTFACE_NOT_IN_TABLE" in result.content[0].text
    assert "GB/T 152.4-1988" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spotface",
                                        {"nominal": 66.0})
    assert result.is_error is True
    assert "NX_SPOTFACE_NOT_IN_TABLE" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_spotface",
                                        {"nominal": -12.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 通孔查询 (nx_query_clearance_hole, shift 60) ----------------------------

@pytest.mark.asyncio
async def test_query_clearance_hole_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；M6 缺省中档全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_clearance_hole",
                                        {"nominal": 6.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["nominal"] == 6.0
    assert sc["fit"] == "medium" and sc["fit_cn"] == "中等装配（H13）"
    assert sc["dh_mm"] == 6.6
    assert sc["row_mm"] == {"fine": 6.4, "medium": 6.6, "coarse": 7}
    joined = "\n".join(sc["notes"])
    assert "ISO 273:1979" in joined and "H12" in joined
    assert "GB/T 5277-1985" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_clearance_hole_envelopes():
    # fit 非法 / M9 缺系列 / nominal<=0 三面信封，全过桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_clearance_hole",
                                        {"nominal": 6.0, "fit": "x"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_clearance_hole",
                                        {"nominal": 9.0})
    assert result.is_error is True
    assert "NX_CLEARANCE_HOLE_NOT_IN_TABLE" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_clearance_hole",
                                        {"nominal": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 攻丝底孔查询 (nx_query_tap_drill, shift 61) -----------------------------

@pytest.mark.asyncio
async def test_query_tap_drill_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；M6×1 粗牙全字段
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_tap_drill",
                                        {"nominal": 6.0, "pitch": 1.0})

    assert result.is_error is False
    sc = result.structured_content
    assert sc["count"] == 1 and sc["query_pitch"] == 1.0
    row = sc["rows"][0]
    assert (row["pitch"], row["drill_mm"], row["table"],
            row["series_cn"]) == (1.0, 5.0, 1, "粗牙")
    assert (row["minor_5h_max"], row["minor_6h_max"], row["minor_7h_max"],
            row["minor_min"]) == (5.107, 5.153, 5.217, 4.917)
    assert "GB/T 197" in "\n".join(sc["notes"])
    assert "5 mm" in sc["message"]
    assert sc["coverage"]


@pytest.mark.asyncio
async def test_query_tap_drill_multi_pitch_and_envelopes():
    # 不带 pitch → M10 四个螺距行粗牙在前；M60 出包络；坏参数信封
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_tap_drill",
                                        {"nominal": 10.0})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["count"] == 4
    assert [r["pitch"] for r in sc["rows"]] == [1.5, 1.25, 1.0, 0.75]
    assert sc["rows"][0]["drill_mm"] == 8.5

    async with Client(server) as client:
        result = await client.call_tool("nx_query_tap_drill",
                                        {"nominal": 60.0})
    assert result.is_error is True
    assert "NX_TAP_DRILL_NOT_IN_TABLE" in result.content[0].text
    assert "GB/T 20330-2006" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_tap_drill",
                                        {"nominal": 6.0, "pitch": 0.5})
    assert result.is_error is True
    assert "NX_TAP_DRILL_NOT_IN_TABLE" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_tap_drill",
                                        {"nominal": 0.0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 合金结构钢查询 (nx_query_alloy_material, shift 66) -----------------------

@pytest.mark.asyncio
async def test_query_alloy_material_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；42CrMo 全字段 +
    # 20crmnti 归一化 + 40CrA 变体（表1 脚注 A 订货后缀）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "42CrMo"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["grade"] == "42CrMo" and sc["uni_code"] == "A30422"
    assert sc["quality_class"] == "quality"
    assert (sc["c_min_pct"], sc["c_max_pct"]) == (0.38, 0.45)
    assert (sc["cr_min_pct"], sc["cr_max_pct"]) == (0.90, 1.20)
    assert (sc["mo_min_pct"], sc["mo_max_pct"]) == (0.15, 0.25)
    assert sc["p_max_pct"] == 0.030 and sc["s_max_pct"] == 0.030
    assert sc["residual_ni_max_pct"] == 0.30
    blocks = sc["mech_blocks"]
    assert len(blocks) == 1
    b = blocks[0]
    assert b["sample_blank"] == "25"
    assert b["heat_treatment"][0]["first_quench_c"] == 850
    assert b["heat_treatment"][0]["quench_medium"] == "油"
    assert b["heat_treatment"][0]["temper_temp_c"] == 560
    assert b["heat_treatment"][0]["temper_medium"] == "水、油"
    assert b["tensile_min_mpa"] == 1080 and b["yield_min_mpa"] == 930
    assert b["elongation_min_pct"] == 12 and b["reduction_min_pct"] == 45
    assert b["impact_ku2_min_j"] == 63 and b["hbw_annealed_max"] == 229
    joined = "\n".join(sc["notes"])
    assert "GB/T 3077-2015" in joined and "淬火±15℃" in joined
    assert "R_p0.2" in joined
    assert "GB/T 3077-2015 合金结构钢 42CrMo（A30422" in sc["message"]
    assert "86 基础牌号" in sc["coverage"]

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "20crmnti"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["grade"] == "20CrMnTi"
    assert (sc["c_min_pct"], sc["c_max_pct"]) == (0.17, 0.23)
    assert (sc["ti_min_pct"], sc["ti_max_pct"]) == (0.04, 0.10)
    blocks = sc["mech_blocks"]
    assert blocks[0]["heat_treatment"][0]["second_quench_c"] == 870
    assert blocks[0]["yield_min_mpa"] == 850  # 2015 收紧（1999 印 835）

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "40CrA"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["grade"] == "40CrA" and sc["base_grade"] == "40Cr"
    assert sc["quality_suffix"] == "A" and sc["quality_class"] == "a"
    assert sc["p_max_pct"] == 0.020 and sc["s_max_pct"] == 0.020
    assert sc["mech_blocks"][0]["tensile_min_mpa"] == 980

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "40CrNi2Mo"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["uni_code"] == "A50400"
    blocks = sc["mech_blocks"]
    assert len(blocks) == 2
    assert blocks[0]["heat_treatment"][0]["normalize_temp_c"] == 890
    assert blocks[0]["heat_treatment"][0]["temper_temp_range"] == "560~580"
    assert blocks[0]["tensile_min_mpa"] == 1050
    assert blocks[1]["sample_blank"] == "试样"
    assert blocks[1]["heat_treatment"][0]["temper_note"] == "两次回火"
    assert blocks[1]["tensile_min_mpa"] == 1790
    assert blocks[1]["impact_ku2_min_j"] is None


@pytest.mark.asyncio
async def test_query_alloy_material_envelopes():
    # 六面信封：碳素钢指路 699/700 / 弹簧钢 1222 / 工具钢 1298 / 系列间隙
    # 绝不插值 / quality 非法与后缀冲突 BAD_PARAMS / 桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "45"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_ALLOY_NOT_IN_TABLE" in text and "GB/T 699" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "60Si2Mn"})
    assert result.is_error is True
    assert "GB/T 1222" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "T8"})
    assert result.is_error is True
    assert "GB/T 1298" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "41Cr"})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_ALLOY_NOT_IN_TABLE" in text and "绝不插值" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "40Cr", "quality": "medium"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "40CrA", "quality": "e"})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "  "})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text

    async with Client(server) as client:
        # 38CrMoAl/25MnTiBRE 精确牌号（Al/RE 结尾绝不剥成变体）
        result = await client.call_tool("nx_query_alloy_material",
                                        {"grade": "38CrMoAl"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["quality_suffix"] is None
    assert (sc["al_min_pct"], sc["al_max_pct"]) == (0.70, 1.10)


# ---- 硬度及强度换算查询 (nx_query_hardness_convert, shift 67) -------------

@pytest.mark.asyncio
async def test_query_hardness_convert_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；表1 HRC 55.0 全字段
    # + 表2 HRB 60.0 + 吸附回显（44.8→45.0）
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HRC", "value": 55.0})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["standard"] == "GB/T 1172-1999"
    assert sc["table"] == "carbon_alloy" and sc["main_scale"] == "HRC"
    assert sc["main_value"] == 55.0
    assert (sc["hra"], sc["hr15n"], sc["hr30n"], sc["hr45n"]) == (
        78.5, 88.4, 73.1, 60.5)
    assert sc["hv"] == 596 and sc["hbs"] is None and sc["hbw"] == 585
    blocks = {b["family"]: b for b in sc["sigma_blocks"]}
    assert sorted(blocks) == ["crmnsi", "crni", "crv", "ultra"]
    assert blocks["crni"]["family_cn"] == "铬镍钢"
    assert blocks["crni"]["sigma_mpa"] == 2058
    assert blocks["ultra"]["sigma_mpa"] == 2090
    assert sc["snap_note"] == ""
    assert any("本表不包括低碳钢" in n for n in sc["notes"])
    assert "97 行" in sc["coverage"]
    assert "拉伸" in sc["message"]

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "low_carbon",
                                         "scale": "HRB", "value": 60.0})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["table_cn"] == "表2 低碳钢"
    assert (sc["hr15t"], sc["hr30t"], sc["hr45t"]) == (80.4, 56.1, 30.4)
    assert (sc["hv"], sc["hbs10"], sc["hbs30"]) == (105, 102, None)
    assert sc["sigma_mpa"] == 375
    assert sc["sigma_blocks"] == []
    assert sc["hra"] is None  # 表1 列在表2 响应里回 null（模型默认）

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HRC", "value": 44.8})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["requested_value"] == 44.8
    assert sc["matched_value"] == 45.0 and sc["main_value"] == 45.0
    assert "吸附" in sc["snap_note"] and "绝不插值" in sc["snap_note"]

    async with Client(server) as client:
        # 布氏读数入口：图纸标 ~HB220 的常见问法（HBS 列）
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HBS", "value": 225})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["main_value"] == 20.0
    assert (sc["hv"], sc["hbs"]) == (226, 225)


@pytest.mark.asyncio
async def test_query_hardness_convert_envelopes():
    # 信封：table 非法 / 跨族标尺点名正确表 / 裸 HB 歧义 / 超区间
    # NX_HARDNESS_NOT_IN_TABLE / value 非正——桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "stainless",
                                         "scale": "HRC", "value": 40.0})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text and "low_carbon" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HRB", "value": 90.0})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text and "low_carbon" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HB", "value": 230.0})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text and "HBS" in text and "HBW" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HBW", "value": 300.0})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_HARDNESS_NOT_IN_TABLE" in text
    assert "印出区间" in text and "绝不外推" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "carbon_alloy",
                                         "scale": "HRC", "value": 68.3})
    assert result.is_error is True
    assert "NX_HARDNESS_NOT_IN_TABLE" in result.content[0].text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_hardness_convert",
                                        {"table": "low_carbon",
                                         "scale": "HRB", "value": 0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text


# ---- 表面粗糙度参数系列查询 (nx_query_roughness, shift 68) -----------------

@pytest.mark.asyncio
async def test_query_roughness_contract_zero_traffic():
    # 纯 Python 查表（查询面家族同款）：桥零调用；Ra 1.6 全字段
    # （表6 档 lr/ln）+ Rsm 0.023 孤印 + 清单模式
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "Ra", "value": 1.6})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["status"] == "success"
    assert sc["standard"] == "GB/T 1031-2009"
    assert sc["param"] == "Ra" and sc["mode"] == "lookup"
    assert sc["value"] == 1.6 and sc["printed_value"] == "1.6"
    assert sc["series"] == "preferred" and sc["series_cn"] == "第一系列"
    assert sc["series_table"] == "表1"
    assert (sc["lr_mm"], sc["ln_mm"], sc["band_label"]) == (
        0.8, 4.0, ">0.1~2.0")
    assert len(sc["preferred_series"]) == 14
    assert len(sc["supplementary_series"]) == 28
    assert any("Ry 改为 Rz" in n for n in sc["notes"])
    assert "0.023" in sc["coverage"]
    assert sc["message"].startswith("按表 6")

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "Rsm", "value": 0.023})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["series"] == "supplementary" and sc["series_table"] == "表A.3"
    assert sc["printed_value"] == "0.023"
    assert sc["lr_mm"] is None  # Rsm 无表6/表7 对应

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "Rz", "value": 800})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["series"] == "preferred"
    assert sc["lr_mm"] is None and sc["ln_mm"] is None
    assert "本标准未给出" in sc["message"] and "GB/T 10610" in sc["message"]

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness", {"param": "c"})
    assert result.is_error is False
    sc = result.structured_content
    assert sc["mode"] == "series"
    assert len(sc["preferred_series"]) == 12
    assert sc["preferred_series"][0] == 5.0


@pytest.mark.asyncio
async def test_query_roughness_envelopes():
    # 信封：param 不识别（旧代号 Ry 点名语义重定义）/非系列值点名最近/
    # 超档拒绝是命中不是错/percent 越界——桥零调用
    class BoomBridge:
        async def call(self, method: str, params: dict):
            raise AssertionError("bridge must not be called")

    server = create_server(BoomBridge())

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "Ry", "value": 3.2})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text and "Rz" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "Ra", "value": 2.4})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_ROUGHNESS_NOT_IN_SERIES" in text
    assert "1.6" in text and "2.5" in text  # 两个系列各点名最近印出值
    assert "绝不吸附" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "rmr", "value": 45})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_ROUGHNESS_NOT_IN_SERIES" in text and "表4" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "c", "value": 150})
    assert result.is_error is True
    text = result.content[0].text
    assert "NX_BAD_TOOL_PARAMS" in text and "百分数" in text

    async with Client(server) as client:
        result = await client.call_tool("nx_query_roughness",
                                        {"param": "Ra", "value": 0})
    assert result.is_error is True
    assert "NX_BAD_TOOL_PARAMS" in result.content[0].text
