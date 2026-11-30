# -*- coding: utf-8 -*-
"""Targeted regressions for the 2026-11-30 Runner fixes (no NX involved).

Covers:
- Gate A ``overall_dimensions.length_x/width_y/height_z`` compatibility in
  ``expected_bbox_spans`` (2026-11-28 QA G3 bbox family unverified);
- ``nx_revolve`` registered as a body producer in ``build_executable_plan``
  (2026-11-28 QA G2 needed an ``nx_list_bodies`` fallback to bind body_main).

Run:  python tests/test_runner_fixes_20261130.py
or:   pytest tests/test_runner_fixes_20261130.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import runner as R  # noqa: E402


NEW_DIMS = {"length_x": 25, "width_y": 25, "height_z": 120}
LEGACY_DIMS = {"length": 25, "width": 25, "height": 120}
EXPECTED_SPANS = {"x": 25, "y": 25, "z": 120}


# --------------------------------------------------------------------------
# 1. expected_bbox_spans: Gate A keys, legacy keys, priority, missing axes
# --------------------------------------------------------------------------
def test_bbox_spans_from_gate_a_keys():
    spans, errors = R.expected_bbox_spans({"overall_dimensions": NEW_DIMS})
    assert errors == [], errors
    assert spans == EXPECTED_SPANS, spans


def test_bbox_spans_legacy_keys_do_not_regress():
    spans, errors = R.expected_bbox_spans({"overall_dimensions": LEGACY_DIMS})
    assert errors == [], errors
    assert spans == EXPECTED_SPANS, spans


def test_bbox_spans_new_keys_win_when_mixed_or_duplicated():
    mixed = {
        "length_x": 25, "length": 99,
        "width_y": 25, "width": 99,
        "height_z": 120, "height": 99,
    }
    spans, errors = R.expected_bbox_spans({"overall_dimensions": mixed})
    assert errors == [], errors
    assert spans == EXPECTED_SPANS, spans
    # the same numeric value under both spellings is harmless
    duplicated = {
        "length_x": 25, "length": 25,
        "width_y": 25, "width": 25,
        "height_z": 120, "height": 120,
    }
    spans2, errors2 = R.expected_bbox_spans({"overall_dimensions": duplicated})
    assert errors2 == [], errors2
    assert spans2 == EXPECTED_SPANS, spans2


def test_bbox_spans_missing_axis_names_all_keys_and_stays_unverified():
    axes = (
        ("x", "length_x", "length"),
        ("y", "width_y", "width"),
        ("z", "height_z", "height"),
    )
    for axis, new_key, legacy_key in axes:
        dims = dict(NEW_DIMS)
        del dims[new_key]
        spans, errors = R.expected_bbox_spans({"overall_dimensions": dims})
        assert errors, axis
        assert axis not in spans, (axis, spans)
        message = errors[0]
        assert new_key in message and legacy_key in message, message
        assert "unverified" in message, message
        # a blocked bbox family must never be silently turned into a pass
        assert R._verify_verdict([], errors) == "unverified"


def test_bbox_spans_legacy_missing_axis_names_all_keys_and_stays_unverified():
    dims = {"length": 25, "width": 25}
    spans, errors = R.expected_bbox_spans({"overall_dimensions": dims})
    assert "z" not in spans
    assert errors
    assert "height_z" in errors[0] and "height" in errors[0], errors[0]
    assert R._verify_verdict([], errors) == "unverified"


def test_bbox_spans_empty_or_missing_overall_dimensions_is_unverified():
    for drawing in ({}, {"overall_dimensions": {}}, {"overall_dimensions": None}):
        spans, errors = R.expected_bbox_spans(drawing)
        assert spans == {}, (drawing, spans)
        assert len(errors) == 3, errors
        assert R._verify_verdict([], errors) == "unverified"


# --------------------------------------------------------------------------
# 2. build_executable_plan: nx_revolve as a body producer
# --------------------------------------------------------------------------
def _revolve_frozen_plan():
    """Minimal SMP-103-style half-profile revolve, no nx_list_bodies fallback."""
    return {
        "mode": "FAST",
        "operations": [
            {"step": 1, "tool": "nx_create_sketch",
             "tool_args": {"plane": "XZ"}, "topology_changes": False},
            {"step": 2, "tool": "nx_sketch_line",
             "tool_args": {"sketch_id": "sketch_shaft",
                           "start": {"x": 0, "y": 0},
                           "end": {"x": 12.5, "y": 0}},
             "topology_changes": False},
            {"step": 3, "tool": "nx_sketch_line",
             "tool_args": {"sketch_id": "sketch_shaft",
                           "start": {"x": 12.5, "y": 0},
                           "end": {"x": 12.5, "y": 40}},
             "topology_changes": False},
            {"step": 4, "tool": "nx_finish_sketch",
             "tool_args": {"sketch_id": "sketch_shaft"},
             "topology_changes": False},
            {"step": 5, "tool": "nx_revolve",
             "tool_args": {"sketch_id": "sketch_shaft",
                           "axis_start": {"x": 0, "y": 0},
                           "axis_end": {"x": 0, "y": 120},
                           "angle": 360},
             "topology_changes": True},
            {"step": 6, "tool": "nx_list_edges",
             "tool_args": {"body_id": "body_main"},
             "topology_changes": False},
        ],
    }


def test_build_revolve_binds_body_without_list_bodies_workaround():
    frozen = _revolve_frozen_plan()
    assert all(op["tool"] != "nx_list_bodies" for op in frozen["operations"])
    exe = R.build_executable_plan(frozen)
    ops = exe["operations"]
    revolve = ops[4]
    assert revolve["tool"] == "nx_revolve"
    assert revolve.get("result_bindings") == {"body": "body_main"}, revolve
    # the consumer's bare logical name is rewritten to a resolvable $ ref
    assert ops[5]["tool_args"]["body_id"] == "$body_main"
    # static check proves $body_main resolves with no nx_list_bodies step
    assert R.check_plan(exe, executable=True) == []


def test_build_revolve_first_sketch_binding_is_intact():
    exe = R.build_executable_plan(_revolve_frozen_plan())
    assert exe["operations"][0].get("result_bindings") == {
        "object": "sketch_shaft"
    }
    assert exe["operations"][4]["tool_args"]["sketch_id"] == "$sketch_shaft"


def _extrude_frozen_plan():
    return {
        "mode": "FAST",
        "operations": [
            {"step": 1, "tool": "nx_create_sketch",
             "tool_args": {"plane": "XY"}, "topology_changes": False},
            {"step": 2, "tool": "nx_sketch_rectangle",
             "tool_args": {"sketch_id": "sketch_base",
                           "corner1": {"x": -10, "y": -10},
                           "corner2": {"x": 10, "y": 10}},
             "topology_changes": False},
            {"step": 3, "tool": "nx_finish_sketch",
             "tool_args": {"sketch_id": "sketch_base"},
             "topology_changes": False},
            {"step": 4, "tool": "nx_extrude",
             "tool_args": {"sketch_id": "sketch_base", "distance": 20,
                           "operation": "create"},
             "topology_changes": True},
            {"step": 5, "tool": "nx_hole",
             "tool_args": {"body_id": "body_main",
                           "center": {"x": 0, "y": 0},
                           "diameter": 6, "depth": 5},
             "topology_changes": True},
        ],
    }


def test_build_extrude_create_body_binding_does_not_regress():
    exe = R.build_executable_plan(_extrude_frozen_plan())
    ops = exe["operations"]
    assert ops[3]["tool"] == "nx_extrude"
    assert ops[3].get("result_bindings") == {"body": "body_main"}, ops[3]
    assert ops[4]["tool_args"]["body_id"] == "$body_main"
    assert R.check_plan(exe, executable=True) == []


def test_build_list_bodies_binding_does_not_regress():
    frozen = {
        "mode": "FAST",
        "operations": [
            {"step": 1, "tool": "nx_list_bodies", "tool_args": {},
             "expectation": {"body_count": 1}, "topology_changes": False},
            {"step": 2, "tool": "nx_hole",
             "tool_args": {"body_id": "body_main",
                           "center": {"x": 0, "y": 0},
                           "diameter": 8, "depth": 10},
             "topology_changes": True},
        ],
    }
    exe = R.build_executable_plan(frozen)
    assert exe["operations"][0].get("result_bindings") == {
        "objects": "body_main"
    }
    assert exe["operations"][1]["tool_args"]["body_id"] == "$body_main"
    assert R.check_plan(exe, executable=True) == []


def test_build_mirror_binding_does_not_regress():
    frozen = {
        "mode": "FAST",
        "operations": [
            {"step": 1, "tool": "nx_mirror",
             "tool_args": {"body_id": "B1", "plane": "YZ"},
             "topology_changes": True},
            {"step": 2, "tool": "nx_list_edges",
             "tool_args": {"body_id": "body_mirrored"},
             "topology_changes": False},
        ],
    }
    exe = R.build_executable_plan(frozen)
    assert exe["operations"][0].get("result_bindings") == {
        "object": "body_mirrored"
    }
    assert exe["operations"][1]["tool_args"]["body_id"] == "$body_mirrored"
    assert R.check_plan(exe, executable=True) == []


if __name__ == "__main__":
    import traceback
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for fn in fns:
        try:
            fn()
            print("PASS  %s" % fn.__name__)
            passed += 1
        except Exception:
            print("FAIL  %s" % fn.__name__)
            traceback.print_exc()
    print("%d/%d tests passed" % (passed, len(fns)))
    sys.exit(0 if passed == len(fns) else 1)
