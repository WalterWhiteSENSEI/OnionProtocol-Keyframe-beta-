"""Validate and publish a completed controlled CharaStudio session."""
import argparse
import json
import math
import runpy
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def index(rows):
    result = {row["id"]: row for row in rows}
    require(len(result) == len(rows), "Duplicate ID")
    return result


def subtract(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def quat_angle(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True)) / math.hypot(*a) / math.hypot(*b)
    return math.degrees(2 * math.acos(min(abs(dot), 1)))


def quat_mul(a, b):
    x, y, z, w = a
    i, j, k, l = b
    return [w*i+x*l+y*k-z*j, w*j-x*k+y*l+z*i, w*k+x*j-y*i+z*l, w*l-x*i-y*j-z*k]


def axis_quat(index, degrees):
    half = math.radians(degrees / 2)
    return [math.sin(half) if axis == index else 0 for axis in range(3)] + [math.cos(half)]


def target(observation, key, kind):
    item, = (row for row in observation["watched_targets"]
             if row["kind"] == kind and row["guide"]["studio_guide_key"] == key)
    return item


def publish(session, root, gated_session):
    require((session / "ready").read_text().strip() == session.name, "Session incomplete")
    validate = runpy.run_path(str(root.parent / "step1/collector/validate_capture.py"))["validate"]
    observations, frames = {}, {}
    for path in session.glob("*/observation.json"):
        folder = path.parent
        name = folder.name
        observed = read(path)
        frame = read(folder / "snapshots/initial.json")
        require(observed["snapshot_id"] == name and observed["session_id"] == session.name
                and observed["frame_index"] == frame["frame_index"], f"Frame identity mismatch: {name}")
        observations[name] = observed
        frames[name] = frame
    order = sorted(frames, key=lambda name: frames[name]["frame_index"])
    require(len(order) == 35 and len({frame["frame_index"] for frame in frames.values()}) == len(order)
            and order[:2] == ["baseline", "baseline_repeat"] and order[-1] == "final_restored",
            "Unexpected frame sequence")
    for field in ("studio_process_id", "character_top_instance_id"):
        require(len({obs[field] for obs in observations.values()}) == 1, f"Capture identity changed: {field}")

    baseline_dir = session / "baseline"
    manifest = read(baseline_dir / "manifest.json")
    skeleton = read(baseline_dir / "skeleton.json")
    colliders = read(baseline_dir / "colliders.json")
    bones = index(skeleton["bones"])
    bone_ids = {n: info["bone_id"] for n, info in skeleton["semantic_landmarks"].items()}
    names = {bones[bone_id]["name"]: bone_id for bone_id in set(bone_ids.values()) if bone_id}
    root_id, = (key for key in bones if key.rsplit("/", 1)[-1].startswith("@character["))
    original = index(frames["baseline"]["bones"])
    repeat = index(frames["baseline_repeat"]["bones"])
    final = index(frames["final_restored"]["bones"])
    baseline_obs = observations["baseline"]
    final_obs = observations["final_restored"]
    raw = ("position_raw", "rotation_raw", "scale_raw")
    require(all(baseline_obs["root_guide"][field] == final_obs["root_guide"][field] for field in raw)
            and frames["baseline"]["kinematic_modes"] == frames["final_restored"]["kinematic_modes"],
            "Root raw input or mode switches did not restore")
    control_fields = ("enabled", "guide_object_active_self", "parameters")
    before_controls = index(frames["baseline"]["controllers"])
    after_controls = index(frames["final_restored"]["controllers"])
    require(before_controls.keys() == after_controls.keys() and
            all(before_controls[key][field] == after_controls[key][field]
                for key in before_controls for field in control_fields),
            "A controller input or entry state did not restore")
    for name in order:
        check = session / name
        require(read(check / "skeleton.json") == skeleton, f"Skeleton identity drift: {name}")
        require(index(read(check / "colliders.json")["colliders"]).keys() == index(colliders["colliders"]).keys(),
                f"Collider identity drift: {name}")

    operations = read(session / "operations.json")
    require(len(operations) == 29 and all(op["restored"] for op in operations), "A controlled input did not restore")
    measurements = {}
    single_fk = []
    for op in operations:
        name, ref = op["result_snapshot"], op["baseline_snapshot"]
        frame = frames[name]
        op["affected_bone_id"] = names[op["watched_bone_name"]] if op["watched_bone_name"] else root_id
        op["evidence_paths"] = [f"evidence/observations/{case}.json" for case in (ref, name)]
        if (session / name / "viewport.png").is_file():
            op["evidence_paths"].append(f"evidence/viewport/{name}.png")
        require(op["result_frame_index"] == frame["frame_index"], f"Operation frame mismatch: {name}")
        a, b = op["before_guide_target"], op["after_guide_target"]
        angles = {space: quat_angle(a[f"{space}_rotation_xyzw"], b[f"{space}_rotation_xyzw"])
                  for space in ("local", "world")}
        item = {"guide_target_world_delta": subtract(b["world_position"], a["world_position"]),
                "guide_target_rotation_delta_degrees": angles, "kinematic_modes": frame["kinematic_modes"]}
        if name.startswith("root_translate"):
            require(math.dist(item["guide_target_world_delta"], op["nominal_delta"]) < 1e-5,
                    f"Root translation outside tolerance: {name}")
        if name.startswith("root_rotate"):
            axis = "xyz".index(name[-1])
            expected = quat_mul(a["local_rotation_xyzw"], axis_quat(axis, 15))
            item["positive_axis_model_error_degrees"] = quat_angle(b["local_rotation_xyzw"], expected)
            require(item["positive_axis_model_error_degrees"] < 0.01, f"Root rotation outside tolerance: {name}")
        if name.startswith("fk_"):
            controller, = (c for c in frame["controllers"]
                           if c["id"].startswith("fk:") and c["studio_guide_key"] == op["studio_guide_key"])
            item["controller_id"] = controller["id"]
            item["entry_enabled"] = controller["enabled"]
            item["bone_id"] = controller["bone_id"]
            require(controller["bone_id"] == op["affected_bone_id"], f"FK target ID mismatch: {name}")
            if name.startswith("fk_off"):
                require(not controller["enabled"] and angles["local"] < 0.01, "FK-off control moved")
            else:
                require(controller["enabled"] and frame["kinematic_modes"]["studio_enable_fk"], f"FK gated: {name}")
                if name.endswith(("_pos", "_neg")):
                    axis = next(i for i, v in enumerate(op["nominal_delta"]) if v)
                    expected = axis_quat(axis, op["nominal_delta"][axis])
                    item["signed_local_axis_error_degrees"] = quat_angle(b["local_rotation_xyzw"], expected)
                    require(item["signed_local_axis_error_degrees"] < 0.01, f"FK local-axis error: {name}")
                    single_fk.append(name)
                else:
                    x, y = axis_quat(0, 15), axis_quat(1, 25)
                    item["fixed_axis_order_errors_degrees"] = {
                        "apply_x_then_y": quat_angle(b["local_rotation_xyzw"], quat_mul(y, x)),
                        "apply_y_then_x": quat_angle(b["local_rotation_xyzw"], quat_mul(x, y)),
                    }
        if name.startswith("ik_"):
            before = target(observations[ref], op["studio_guide_key"], "IK")
            after = target(observations[name], op["studio_guide_key"], "IK")
            controller, = (c for c in frame["controllers"]
                           if c["id"].startswith("ik:") and c["studio_guide_key"] == op["studio_guide_key"])
            wrist = after["actual_bone"]
            solver = after["solver_target"]
            item.update(
                controller_id=controller["id"], bone_id=controller["bone_id"],
                guide_target_instance_id=after["guide"]["target"]["instance_id"],
                solver_target_instance_id=solver["instance_id"], wrist_instance_id=wrist["instance_id"],
                solver_target_path=controller["target_path"],
                solver_target_world_delta=subtract(solver["world_position"], before["solver_target"]["world_position"]),
                wrist_world_delta=subtract(wrist["world_position"], before["actual_bone"]["world_position"]),
                wrist_to_target_world_distance=math.dist(wrist["world_position"], solver["world_position"]),
                wrist_to_target_orientation_error_degrees=quat_angle(wrist["world_rotation_xyzw"], solver["world_rotation_xyzw"]),
            )
            require(controller["bone_id"] == op["affected_bone_id"]
                    and math.dist(item["solver_target_world_delta"], op["nominal_delta"]) < 1e-5,
                    f"IK target translation outside tolerance: {name}")
        measurements[name] = item

    maximum_total, maximum_total_id = max((math.dist(row["world_position"], final[key]["world_position"]), key)
                                           for key, row in original.items())
    critical = [root_id, *set(bone_ids.values())]
    critical_position = max(math.dist(original[key]["world_position"], final[key]["world_position"]) for key in critical)
    critical_rotation = max(quat_angle(original[key]["world_rotation_xyzw"], final[key]["world_rotation_xyzw"])
                            for key in critical)
    require(critical_position < 0.001 and critical_rotation < 0.15, "Main pose failed restoration tolerances")
    require(len(single_fk) == 18, "Missing signed FK runs")
    operations = [
        {"baseline_snapshot": "baseline", "result_snapshot": "baseline_repeat",
         "controlled_field": None, "before_input": {f: baseline_obs["root_guide"][f] for f in raw},
         "after_input": {f: observations["baseline_repeat"]["root_guide"][f] for f in raw},
         "units": None, "coordinate_frame": "Studio root guide raw values", "affected_bone_id": root_id,
         "evidence_paths": ["evidence/observations/baseline.json", "evidence/observations/baseline_repeat.json"],
         "restored": None, "restoration_required": False, "operator_action": "No control edits over 45 frames."},
        *operations,
    ]
    for mode, ref, name in (("FK", "baseline", "fk_right_arm_enabled"), ("IK", "fk_disabled_restored", "ik_right_arm_enabled")):
        operations.append({
            "baseline_snapshot": ref, "result_snapshot": name, "controlled_field": f"Studio {mode} mode and group switches",
            "before_input": frames[ref]["kinematic_modes"], "after_input": frames[name]["kinematic_modes"],
            "units": None, "coordinate_frame": None, "affected_bone_id": None,
            "evidence_paths": [f"evidence/observations/{case}.json" for case in (ref, name, "final_restored")],
            "restored": True, "operator_action": "Enabled the mode with the measured group and restored switches after the sweep.",
        })

    def position(landmark):
        return original[bone_ids[landmark]]["world_position"]

    right = subtract(position("right_shoulder"), position("left_shoulder"))
    up = subtract(position("head"), position("right_foot"))
    camera_displacement = subtract(baseline_obs["camera"]["world_position"], position("head"))
    require(right[0] > 0.1 and up[1] > 0.5 and camera_displacement[2] > 1, "Axis evidence disagrees")
    basis = [[1, 0, 0], [0, 0, 1], [0, 1, 0]]
    calibration = {
        "schema": "kkai.calibration.v1", "capture_session": session.name,
        "basis_raw_to_kkai": basis, "metres_per_unit": None,
        "basis_evidence": [{
            "scope": "Axis-aligned convention for the zero-root-rotation reference scene, not a fitted anatomical frame.",
            "raw_positive_axes": ["character right", "up", "towards the camera viewing the character's face"],
            "kkai_positive_axes": ["right", "forward", "up"],
            "right_minus_left_shoulder": right, "head_minus_right_foot": up,
            "visible_front_camera_minus_head": camera_displacement, "determinant": -1,
            "evidence_paths": ["evidence/viewport/baseline.png", "evidence/viewport/root_rotate_y.png",
                               "evidence/observations/baseline.json", "snapshots/baseline.json"],
        }],
        "scale_evidence": [],
        "verified_landmarks": [
            {"name": key, "bone_id": bone_ids[key], "status": "verified", "scope": "Studio controller target and corresponding visible joint region; anatomical axes unverified",
             "evidence": [f"snapshots/fk_right_{joint}_z_pos.json", f"snapshots/fk_right_{joint}_z_neg.json"]}
            for key, joint in (("right_shoulder", "shoulder"), ("right_elbow", "elbow"), ("right_wrist", "wrist"))
        ],
        "landmark_status": {key: ("verified" if key in ("right_shoulder", "right_elbow", "right_wrist")
                                  else "tentative" if ident else "unknown") for key, ident in bone_ids.items()},
        "anatomical_axes": {},
        "controller_calibration": [
            {"target_id": measurements[f"fk_right_{joint}_z_pos"]["controller_id"], "bone_id": bone_ids[f"right_{joint}"],
             "write_space": "localRotation in the FK target's parent reference frame", "units": "degrees",
             "axis_mapping": {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]},
             "mode_gate": ["studio_enable_fk", "activeFK[3] / Body", "FK target entry enabled"],
             "evidence": [f"snapshots/{name}.json" for name in single_fk if f"_{joint}_" in name]}
            for joint in ("shoulder", "elbow", "wrist")
        ] + [{
            **{key: measurements["ik_right_wrist_x"][key] for key in ("controller_id", "bone_id",
                 "guide_target_instance_id", "solver_target_instance_id", "solver_target_path", "wrist_instance_id")},
            "target_id": measurements["ik_right_wrist_x"]["solver_target_path"],
            "write_space": "GuideObject ChangeAmount.pos, input converted from world with the applicable parent transform",
            "units": "Unity world unit", "axis_mapping": None,
            "mode_gate": ["studio_enable_ik", "activeIK[3] / RightArm", "Final IK enabled"],
            "evidence": [f"snapshots/ik_right_wrist_{axis}.json" for axis in "xyz"],
        }],
        "operations": operations, "measurements": measurements,
        "baseline_repeat_measurements": {
            "frame_interval": frames["baseline_repeat"]["frame_index"] - frames["baseline"]["frame_index"],
            "maximum_bone_world_displacement": max(math.dist(row["world_position"], repeat[key]["world_position"])
                                                   for key, row in original.items()),
        },
        "restoration": {
            "frame": frames["final_restored"]["frame_index"], "root_inputs_and_mode_switches_restored": True,
            "controller_inputs_and_entry_states_restored": len(before_controls),
            "maximum_landmark_world_displacement": critical_position,
            "maximum_landmark_world_rotation_difference_degrees": critical_rotation,
            "maximum_all_node_world_displacement": maximum_total, "maximum_all_node_world_displacement_id": maximum_total_id,
        },
        "unresolved": [
            {"item": "Anatomical flexion/twist axes, palm normal, finger direction", "reason": "Controller-axis tests and available viewport images do not uniquely define anatomical local axes."},
            {"item": "Three-axis Euler order", "reason": "The two-axis elbow experiment distinguishes X/Y order only."},
            {"item": "Metres per unit and rest local transforms", "reason": "No verified physical reference or game bind-zero source."},
            {"item": "Controlled parent scaling, native Unity Collider geometry and J694", "reason": "No independent parent-scale intervention or matched component evidence."},
        ],
    }

    descriptions = {"baseline": "Controlled session baseline", "baseline_repeat": "Same selected object, 45 frames later without edits",
                    "fk_right_arm_enabled": "FK enabled with the Body group active",
                    "fk_disabled_restored": "FK phase ended and original control values restored",
                    "ik_right_arm_enabled": "IK enabled for RightArm before target offsets",
                    "final_restored": "Final baseline restoration check after 180 settling frames"}
    manifest.update(capture_session=session.name,
                    source="Controlled OCIChar guide inputs via existing Runtime Unity Editor on the Unity main thread.",
                    frames=[])
    manifest["coordinate_system"].update(handedness="left-handed in the observed right/up/forward convention",
        x_direction="+X character right in the baseline", y_direction="+Y up in the baseline",
        z_direction="+Z towards the visible front in the baseline")
    for name in order:
        frame = frames[name]
        description = descriptions.get(name, name.replace("_", " "))
        frame.update(snapshot_id=name, description=description)
        manifest["frames"].append({"snapshot_id": name, "file": f"snapshots/{name}.json", "description": description})

    with TemporaryDirectory(dir=root / ".staging") as staging:
        out = Path(staging)
        for subdir in ("snapshots", "evidence/observations", "evidence/viewport"):
            (out / subdir).mkdir(parents=True)
        for name, data in (("manifest.json", manifest), ("calibration.json", calibration),
                           ("colliders.json", colliders), ("skeleton.json", skeleton)):
            write(out / name, data)
        for name in order:
            write(out / f"snapshots/{name}.json", frames[name])
            shutil.copy2(session / name / "observation.json", out / f"evidence/observations/{name}.json")
            png = session / name / "viewport.png"
            if png.is_file():
                shutil.copy2(png, out / f"evidence/viewport/{name}.png")
        if gated_session:
            ref = "fk_right_arm_enabled"
            case = "fk_right_elbow_z_pos"
            op, = (entry for entry in read(gated_session / "operations.json") if entry["result_snapshot"] == case)
            write(out / "evidence/fk_group_off.json", {
                "session": gated_session.name, "operation": op,
                "baseline": read(gated_session / ref / "observation.json"),
                "result": read(gated_session / case / "observation.json"),
                "result_kinematic_modes": read(gated_session / case / "snapshots/initial.json")["kinematic_modes"],
            })
        stats = validate(out)
        write(out / "evidence/capture-validation.json", stats)
        published = [item for item in out.rglob("*") if item.is_file() and item.name != "manifest.json"]
        for item in [*published, out / "manifest.json"]:
            target_path = root / item.relative_to(out)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target_path)
    require(len(validate(root)) == 35, "Published dataset failed validation")
    print(json.dumps({"frames": len(order), "operations": len(operations), "restoration": calibration["restoration"],
                      "dual_axis": measurements["fk_right_elbow_xy"]["fixed_axis_order_errors_degrees"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--gated-session", type=Path)
    args = parser.parse_args()
    publish(args.session.resolve(), args.root.resolve(), args.gated_session.resolve() if args.gated_session else None)

