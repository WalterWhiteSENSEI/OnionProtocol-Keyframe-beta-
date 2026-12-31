"""Validate and publish the phase-three runtime session."""
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path
import argparse
import json
import math
import runpy
import shutil
from tempfile import TemporaryDirectory


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
                    encoding="utf-8")


def require(test, message):
    if not test:
        raise ValueError(message)


def index(rows):
    result = {row["id"]: row for row in rows}
    require(len(result) == len(rows), "Duplicate ID")
    return result


def sub(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def normalize(vector):
    magnitude = math.hypot(*vector)
    return [value / magnitude for value in vector]


def cross(a, b):
    return [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]]


def angle(a, b):
    return math.degrees(math.acos(max(-1, min(1, dot(normalize(a), normalize(b))))))


def qangle(a, b):
    return math.degrees(2 * math.acos(min(1, abs(dot(normalize(a), normalize(b))))))


def qmul(a, b):
    x, y, z, w = a
    i, j, k, l = b
    return [w*i+x*l+y*k-z*j, w*j-x*k+y*l+z*i, w*k+x*j-y*i+z*l, w*l-x*i-y*j-z*k]


def qaxis(axis, degrees):
    half = math.radians(degrees / 2)
    return [math.sin(half) if i == axis else 0 for i in range(3)] + [math.cos(half)]


def euler_order(raw, order):
    q = [0, 0, 0, 1]
    for axis in order:
        q = qmul(qaxis(axis, raw[axis]), q)
    return q


def transform_point(matrix, point):
    return [dot(row, [*point, 1]) for row in matrix[:3]] if matrix else point


def transform_vector(matrix, vector):
    return [dot(row[:3], vector) for row in matrix[:3]]


def inverse_vector_rotation(q, v):
    q = normalize(q)
    inv = [-q[0], -q[1], -q[2], q[3]]
    return qmul(qmul(inv, [*v, 0]), q)[:3]


def body_reference(observations, frames, skeleton):
    ids = {key: item["bone_id"] for key, item in skeleton["semantic_landmarks"].items()}

    def basis(name):
        b = index(frames[name]["bones"])
        p = lambda key: b[ids[key]]["world_position"]
        r = normalize(sub(p("right_shoulder"), p("left_shoulder")))
        up_hint = sub(p("head"), p("pelvis"))
        up = normalize(sub(up_hint, [dot(up_hint, r)*x for x in r]))
        forward = normalize(cross(r, up))
        camera = observations[name]["camera"]["world_position"]
        if dot(forward, sub(camera, p("head"))) < 0:
            forward = [-x for x in forward]
        axes = [r, up, forward]
        pelvis_q = b[ids["pelvis"]]["world_rotation_xyzw"]
        local = [inverse_vector_rotation(pelvis_q, direction) for direction in axes]
        return {"snapshot": name, "origin_world": p("pelvis"), "axes_world_right_up_forward": axes,
                "axes_pelvis_rotation_frame_right_up_forward": local,
                "body_to_world_rigid": [[axis[i] for axis in axes] + [p("pelvis")[i]] for i in range(3)] + [[0, 0, 0, 1]],
                "pelvis_world_matrix_raw": b[ids["pelvis"]]["world_matrix"]}

    first, second = map(basis, ("baseline", "root_transformed_ik_off"))
    local_differences = [angle(a, b) for a, b in zip(first["axes_pelvis_rotation_frame_right_up_forward"],
                                                   second["axes_pelvis_rotation_frame_right_up_forward"], strict=True)]
    knees = []
    for side in ("left", "right"):
        ref, result = "fk_extended_enabled", f"fk_control_{side}_knee"
        samples = [index(frames[name]["bones"]) for name in (ref, result)]
        joints = [[data[ids[f"{side}_{part}"]]["world_position"] for part in ("hip", "knee", "ankle")] for data in samples]
        interior = [angle(sub(hip, knee), sub(ankle, knee)) for hip, knee, ankle in joints]
        distal_relative_delta = sub(sub(joints[1][2], joints[1][1]), sub(joints[0][2], joints[0][1]))
        anterior_delta = dot(first["axes_world_right_up_forward"][2], distal_relative_delta)
        # The stated sign is geometric: the shin closes towards the back of this upright test rig.
        status = "verified_for_test_pose" if anterior_delta < -0.03 and interior[1] < interior[0] - 5 else "tentative"
        knees.append({"side": side, "status": status, "bone_id": ids[f"{side}_knee"],
                      "baseline_snapshot": ref, "result_snapshot": result,
                      "anatomical_sign_definition": "the knee angle closes and the distal shin moves posteriorly",
                      "guide_input_delta": [12, 0, 0], "tested_local_axis": [1, 0, 0],
                      "inside_angle_before_after_deg": interior, "anterior_distal_relative_delta": anterior_delta,
                      "right_up_forward_frame": "Baseline body directions; both FK frames have the same root.",
                      "scope": "Tested rig and stance only; continuous anatomical hinge and limits unverified.",
                      "zero_source": None, "axis_reference": "Rotation of the observed knee Transform relative to its parent."})
    return {"status": "repeatable_landmark_reference", "origin_bone_id": ids["pelvis"], "landmark_bone_ids": ids,
            "method": "Shoulder-to-shoulder right; pelvis-to-head projected orthogonally to right; cross product sign chosen from the visible front camera. Express each direction in the rotation-only actual pelvis frame.",
            "scope": "Character landmark reference; no asserted palm, finger, or elbow local anatomical axes.",
            "samples": [first, second], "pelvis_frame_axis_differences_deg": local_differences,
            "knee_flexion": knees, "left_palm_normal": None, "right_palm_normal": None,
            "left_fingertip_direction": None, "right_fingertip_direction": None,
            "left_elbow_positive_flexion_axis": None, "right_elbow_positive_flexion_axis": None,
            "evidence_paths": ["evidence/viewport/baseline.png", "evidence/observations/root_transformed_ik_off.json",
                               "snapshots/fk_control_left_knee.json", "snapshots/fk_control_right_knee.json"]}


def bind_statistics(data):
    entries = [entry for row in data["renderers"] for entry in row["entries"]]
    pairs = [entry for entry in entries if entry["candidate_bind_local_parent_from_same_renderer"] and entry["observed_local"]]
    distances = [max(abs(a - b) for r, s in zip(entry["candidate_bind_local_parent_from_same_renderer"],
                                               entry["observed_local"], strict=True)
                     for a, b in zip(r, s, strict=True)) for entry in pairs]
    return {"renderers": len(data["renderers"]), "raw_bindposes": sum(row["mesh_bindpose_count"] for row in data["renderers"]),
            "indexed_parent_child_comparisons": len(pairs), "comparisons_over_1e-4": sum(d > 1e-4 for d in distances),
            "maximum_matrix_element_difference": max(distances, default=None),
            "t_shape_equals_all_mesh_bind_candidates": False if any(d > 1e-4 for d in distances) else None,
            "global_character_rest_source": None, "evidence_path": "evidence/bindposes.json"}


def publish(session, root):
    require((session / "ready").read_text().strip() == session.name, "Capture session did not finish")
    validator = runpy.run_path(str(root.parent / "step1/collector/validate_capture.py"))["validate"]
    shots = {path.parent.name: path.parent for path in session.glob("*/observation.json")}
    observations = {name: read(path / "observation.json") for name, path in shots.items()}
    frames = {name: read(path / "snapshots/initial.json") for name, path in shots.items()}
    order = sorted(frames, key=lambda name: frames[name]["frame_index"])
    require(len(order) >= 21 and order[0] == "baseline" and order[-1] == "final_restored", "Missing expected frames")
    require(len({frame["frame_index"] for frame in frames.values()}) == len(frames), "Repeated frame index")
    baseline_path = shots["baseline"]
    manifest = read(baseline_path / "manifest.json")
    skeleton = read(baseline_path / "skeleton.json")
    colliders = read(baseline_path / "colliders.json")
    raw_controller = {name: {item["studio_guide_key"]: item for item in frame["controllers"]} for name, frame in frames.items()}
    for name, shot in shots.items():
        observed = observations[name]
        require(observed["snapshot_id"] == name and observed["session_id"] == session.name
                and observed["frame_index"] == frames[name]["frame_index"], f"Observation identity mismatch: {name}")
        require(observed["character_top_instance_id"] == observations["baseline"]["character_top_instance_id"],
                f"Character changed: {name}")
        require(read(shot / "skeleton.json") == skeleton, f"Skeleton identity changed: {name}")
        require(index(read(shot / "colliders.json")["colliders"]).keys() == index(colliders["colliders"]).keys(),
                f"Collider IDs changed: {name}")
    original, final = (frames[name] for name in ("baseline", "final_restored"))
    watched_controls = ("enabled", "guide_object_active_self", "parameters")
    a, b = (index(frame["controllers"]) for frame in (original, final))
    require(a.keys() == b.keys() and all(a[key][field] == b[key][field] for key in a for field in watched_controls),
            "Test-instance controller fields did not restore")
    require(original["kinematic_modes"] == final["kinematic_modes"], "Test-instance mode switches did not restore")

    cleanup = read(session / "cleanup.json")
    raw = ("position_raw", "rotation_raw", "scale_raw")
    for flag in ("original_selection_restored", "test_duplicate_removed", "object_key_set_restored"):
        require(cleanup[flag], f"Studio cleanup not verified: {flag}")
    require(cleanup["source_before"]["character_top_instance_id"] == cleanup["source_after"]["character_top_instance_id"]
            and cleanup["source_before"]["character_top_instance_id"] != observations["baseline"]["character_top_instance_id"],
            "Source and disposable copy identities not established")
    for before, after in ((cleanup["source_before"]["root_guide"], cleanup["source_after"]["root_guide"]),
                          (observations["baseline"]["root_guide"], observations["final_restored"]["root_guide"])):
        require(all(before[field] == after[field] for field in raw), "Root input changed after restoration")
    require(cleanup["source_visible_before"] == cleanup["source_visible_after"], "Original visibility changed")

    op_by_key = defaultdict(list)
    operations = read(session / "operations.json")
    measurements = {}
    for operation in operations:
        result, baseline = (operation[key] for key in ("result_snapshot", "baseline_snapshot"))
        kind = operation["kind"].split()[0]
        operation["evidence_paths"] = [f"evidence/observations/{name}.json" for name in (baseline, result)]
        operation["mode_gate"] = frames[result]["kinematic_modes"]
        keys = operation.get("target_ids") or [operation["target_id"]]
        actual = [raw_controller[result][key] for key in keys]
        operation["controllers"] = [{key: target.get(key) for key in
                                     ("id", "bone_id", "enabled", "guide_object_active_self", "target_path", "group")}
                                    for target in actual]
        for key in keys:
            op_by_key[key].append(result)
        measure = {}
        if kind == "FK":
            expected = operation["requested"] if len(keys) > 1 else [operation["requested"]]
            measured = [index(frames[result]["bones"])[item["bone_id"]]["local_rotation_xyzw"] for item in actual]
            require(all(item["enabled"] for item in actual), f"FK mode did not activate: {result}")
            errors = [qangle(q, euler_order(value, (2, 0, 1))) for q, value in zip(measured, expected, strict=True)]
            require(max(errors) < 0.01, f"FK write disagrees with Z-X-Y: {result}")
            measure["absolute_zxy_errors_deg"] = errors
            if len(keys) == 1:
                require(operation["after"] == operation["requested"] and operation["restored"] == operation["before"],
                        f"FK input readback/restoration failed: {result}")
                require(qangle(measured[0], operation["unity_quaternion_euler_xyzw"]) < 0.01,
                        f"FK actual Quaternion.Euler mismatch: {result}")
                measure["measured_vs_unity_euler_deg"] = qangle(measured[0], operation["unity_quaternion_euler_xyzw"])
                if result.startswith("fk_three_"):
                    measure["fixed_axis_order_errors_deg"] = {
                        "".join("XYZ"[i] for i in order): qangle(measured[0], euler_order(expected[0], order))
                        for order in permutations(range(3))}
                if result == "fk_nonzero_elbow_absolute":
                    delta = euler_order(sub(operation["requested"], operation["before"]), (2, 0, 1))
                    prior = operation["before_target"]["local_rotation_xyzw"]
                    measure["relative_postmultiply_error_deg"] = qangle(measured[0], qmul(prior, delta))
                    measure["relative_premultiply_error_deg"] = qangle(measured[0], qmul(delta, prior))
            else:
                restore = raw_controller[operation["restore_by"]]
                require(all(restore[key]["parameters"]["rot"] == value for key, value in zip(keys, operation["restored"], strict=True)),
                        "Sequential FK restoration failed")
                require(raw_controller[operation["intermediate_snapshot"]][keys[1]]["parameters"]["rot"] == operation["before"][1],
                        "Elbow changed before its sequential write")
        else:
            require(operation["after"] == operation["requested"] and operation["restored"] == operation["before"],
                    f"IK raw input did not round trip: {result}")
            guide = operation["after_guide"]
            parent = guide["effective_input_parent"]
            mapped = transform_point(parent["world_matrix"] if parent else None, operation["after"])
            point = guide["target"]["world_position"]
            require(math.dist(mapped, point) < 1e-5, f"IK input matrix did not predict actual target: {result}")
            guide_delta = sub(point, operation["before_guide"]["target"]["world_position"])
            solver_delta = sub(operation["after_solver"]["world_position"], operation["before_solver"]["world_position"])
            require(math.dist(guide_delta, operation["requested_world_offset"]) < 1e-5 and
                    math.dist(solver_delta, operation["requested_world_offset"]) < 1e-5, f"IK target write drift: {result}")
            require(frames[result]["kinematic_modes"]["final_ik_component_enabled"], f"Final IK disabled: {result}")
            require(math.dist(operation["before_guide"]["target"]["world_position"],
                              operation["restored_guide"]["target"]["world_position"]) < 1e-5, f"IK target not restored: {result}")
            reference = next((entry["ik"] for entry in observations[baseline]["mapping"]
                              if entry["ik"] and entry["ik"]["guide"]["studio_guide_key"] == keys[0]), None)
            require(reference is not None, f"IK reference entry missing: {result}")
            measure["effector_to_solver_target_before_write"] = math.dist(
                operation["before_effector_bone"]["world_position"], operation["before_solver"]["world_position"])
            measure["prewrite_effector_drift_from_mode_reference"] = math.dist(
                operation["before_effector_bone"]["world_position"], reference["effector_bone"]["world_position"])
            measure["reference_goal_to_prewrite_goal_drift"] = math.dist(
                operation["before_solver"]["world_position"], reference["solver_target"]["world_position"])
            measure.update(world_target_prediction_error=math.dist(mapped, point), world_target_delta=solver_delta,
                           world_actual_effector_delta=sub(operation["after_effector_bone"]["world_position"],
                                                           operation["before_effector_bone"]["world_position"]),
                           effector_to_solver_target=operation["distance_to_solver_target"],
                           effector_to_solver_target_rotation_error_deg=qangle(
                               operation["after_effector_bone"]["world_rotation_xyzw"], operation["after_solver"]["world_rotation_xyzw"]),
                           write_branch=guide["write_branch"], goal_instance_id=guide["target"]["instance_id"],
                           solver_instance_id=operation["after_solver"]["instance_id"],
                           actual_bone_instance_id=operation["after_effector_bone"]["instance_id"])
        measurements[result] = measure

    require(sum(name.startswith("fk_three_") for name in measurements) == 3 and
            {"ik_right_hand_world_x", "ik_right_hand_world_y", "ik_right_hand_world_z", "ik_right_hand_combined"}.issubset(measurements),
            "P0 sweep incomplete")
    groups = {item["semantic"]: item for item in observations["baseline"]["mapping"]}
    mappings = []
    candidates = ("baseline", "fk_enabled", "fk_extended_enabled", "ik_transformed_reference", "ik_extended_reference")
    for name, entry in groups.items():
        for kind in ("fk", "ik"):
            control = entry[kind]
            if not control:
                continue
            key = control["guide"]["studio_guide_key"]
            data = raw_controller["baseline"][key]
            stages = []
            for frame_name in candidates:
                observed_entry = next(x for x in observations[frame_name]["mapping"] if x["semantic"] == name)[kind]
                active = raw_controller[frame_name][key]
                stages.append({"snapshot": frame_name, "kinematic_modes": frames[frame_name]["kinematic_modes"],
                               "guide_active_self": observed_entry["guide_active"], "entry_enabled_readback": active["enabled"]})
            observed_guide = control["guide"]
            target = observed_guide["target"]
            parent = observed_guide["target_parent"]
            mappings.append({
                "semantic": name, "mode": kind.upper(), "bone_name": entry["bone_name"],
                "controller_id": data["id"], "actual_bone_id": data["bone_id"],
                "controller_guide_key": key, "studio_group_mask": control["group_mask"],
                "studio_fk_bone_number": control.get("studio_bone_id"),
                "studio_solver_target_path": data["target_path"], "guide_target_instance_id": target["instance_id"],
                "actual_bone_instance_id": target["instance_id"] if kind == "fk" else control["effector_bone"]["instance_id"],
                "input_parent_instance_id": parent["instance_id"] if parent else None,
                "status": "verified" if op_by_key[key] else "tentative",
                "status_scope": "Runtime controller correspondence and measured response, not anatomical axis verification.",
                "gate_observations": stages, "response_snapshots": op_by_key[key],
                "evidence_paths": [f"evidence/observations/{f}.json" for f in candidates],
            })

    original_bones, final_bones = (index(frame["bones"]) for frame in (original, final))
    tracked = {row["actual_bone_id"] for row in mappings}
    dq = lambda key: qangle(original_bones[key]["world_rotation_xyzw"], final_bones[key]["world_rotation_xyzw"])
    dp = lambda key: math.dist(original_bones[key]["world_position"], final_bones[key]["world_position"])
    main_pos = max(map(dp, tracked))
    main_rot = max(map(dq, tracked))
    largest, largest_id = max((dp(key), key) for key in original_bones)
    require(main_pos < 0.001 and main_rot < 0.1, "Tracked joint restoration not within tolerances")
    bind = bind_statistics(read(session / "bindposes.json"))
    c_count = Counter((row["bound_raw"] or {}).get("name") for row in colliders["colliders"])
    anatomy = body_reference(observations, frames, skeleton)
    calibration = {
        "schema": "kkai.calibration.v1", "capture_session": session.name,
        "measured_fk_fixed_axis_order": "ZXY", "quaternion_product_column_vectors": "qY * qX * qZ",
        "operations": operations, "measurements": measurements,
        "root_transformed_ik_test": {
            "baseline_snapshot": "baseline", "result_snapshot": "root_transformed_ik_off",
            "before": observations["baseline"]["root_guide"],
            "requested": {"world_displacement": [0.17, 0.06, -0.12], "absolute_guide_rotation_xyz_deg": [8, 32, -6]},
            "after": observations["root_transformed_ik_off"]["root_guide"],
            "restored": observations["final_restored"]["root_guide"],
        },
        "basis_raw_to_kkai": None, "metres_per_unit": None, "rest_local_matrix": None,
        "anatomical_axes": anatomy, "bindpose_summary": bind,
        "geometry": {"evidence_file": "evidence/geometry_probe.json", "character_outside_components": c_count["Outside"],
                     "character_inside_components": c_count["Inside"], "scene_dynamic_registrations":
                         sum(len(c["collision_filters"]["registrations"]) for c in colliders["colliders"]),
                     "j694_component_id": None},
        "restoration": {
            "tracked_joint_max_world_displacement": main_pos, "tracked_joint_max_world_rotation_degrees": main_rot,
            "all_node_max_world_displacement": largest, "all_node_max_world_displacement_id": largest_id,
            "controller_fields_restored": len(a), "copy_removed_and_original_selected": True,
            "evidence_paths": ["evidence/cleanup.json", "snapshots/final_restored.json"]},
        "unresolved": ["Palmar normals and digit direction", "Positive elbow anatomical flexion axes", "J694 correspondence",
                       "Rig-wide bind/rest pose and physical scale", "Nonconnect=true live test on this rig",
                       "Native geometry with shear, reflected scale, or other axis configurations"],
    }
    for name in order:
        frame = frames[name]
        desc = name.replace("_", " ")
        frame.update(snapshot_id=name, description=desc)
    manifest.update(capture_session=session.name, studio_scene_serialization_version=observations["baseline"]["scene_version"],
                    source="Phase-three disposable Studio memory duplicate; frame-end runtime measurements.",
                    character_identity_scope="Current session only; name character_001 is a local label.",
                    frames=[{"snapshot_id": name, "file": f"snapshots/{name}.json", "description": frames[name]["description"]}
                            for name in order],
                    calibration_file="calibration.json", controller_mapping_file="controller_mapping.json",
                    evidence_directory="evidence")

    with TemporaryDirectory(dir=root / ".staging") as staging:
        out = Path(staging)
        for subdir in ("snapshots", "evidence/observations", "evidence/viewport"):
            (out / subdir).mkdir(parents=True)
        for name, data in (("manifest.json", manifest), ("calibration.json", calibration),
                           ("colliders.json", colliders), ("skeleton.json", skeleton),
                           ("controller_mapping.json", {"schema": "kkai.controller_mapping.v1", "capture_session": session.name,
                                                        "entries": mappings, "identity_scope": manifest["character_identity_scope"]})):
            write(out / name, data)
        for name in order:
            write(out / f"snapshots/{name}.json", frames[name])
            shutil.copy2(shots[name] / "observation.json", out / f"evidence/observations/{name}.json")
            if (shots[name] / "viewport.png").exists():
                shutil.copy2(shots[name] / "viewport.png", out / f"evidence/viewport/{name}.png")
        for name in ("bindposes.json", "cleanup.json", "geometry_probe.json"):
            shutil.copy2(session / name, out / "evidence" / name)
        stats = validator(out)
        write(out / "evidence/capture-validation.json", stats)
        for path in sorted((f for f in out.rglob("*") if f.is_file()), key=lambda f: f.name == "manifest.json"):
            target = root / path.relative_to(out)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    require(len(validator(root)) == len(order), "Published frame coverage changed")
    print(json.dumps({"frames": len(order), "operations": len(operations), "mapping_status": Counter(x["status"] for x in mappings),
                      "restoration": calibration["restoration"], "bindposes": bind,
                      "body_axis_differences_deg": anatomy["pelvis_frame_axis_differences_deg"],
                      "knees": anatomy["knee_flexion"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    publish(args.session.resolve(), args.root.resolve())

