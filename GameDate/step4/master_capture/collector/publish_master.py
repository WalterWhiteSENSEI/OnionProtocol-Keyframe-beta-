"""Validate and publish an existing master capture. Run with Python 3.10+ and NumPy."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import zipfile

import numpy as np


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def sha_stream(handle):
    digest = hashlib.sha256()
    for block in iter(lambda: handle.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def sha(path):
    with path.open("rb") as handle:
        return sha_stream(handle)


def distance(a, b):
    return math.dist(a, b)


def angular(a, b):
    return math.degrees(2 * math.acos(min(1.0, abs(float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))))))


def summary(values):
    if not values:
        return {"n": 0, "median": None, "p95": None, "max": None}
    return {"n": len(values), "median": float(np.median(values)), "p95": float(np.quantile(values, 0.95)), "max": max(values)}


def index(rows):
    return {row["id"]: row for row in rows}


def canonical(path):
    return path[path.index("/@character"):] if "/@character" in path else None


def file_ref(path, root):
    return {"game_date_path": Path(path).relative_to(root).as_posix(), "sha256": sha(path)}


def candidate(root, session, history):
    repo = history.parent
    path = repo / "data/processed/game_control/offline_candidate.json"
    plan = load(path)
    old = history / "step3/calibration_next"
    old_manifest = load(old / "manifest.json")
    old_path = old / "snapshots" / (plan["snapshot"] + ".json")
    previous = load(old_path)
    source_path = session / "evidence/source_baseline.json"
    current = load(source_path)
    old_bones = index(previous["bones"])
    old_character = {canonical(k): v for k, v in old_bones.items() if canonical(k)}
    new_character = {canonical(r["id"]): r for r in current["bones"] if canonical(r["id"])}
    common = old_character.keys() & new_character.keys()
    root_path = next(k for k in common if k.endswith("@character[0]"))
    root_before = old_character[root_path]["world_matrix"]
    root_now = new_character[root_path]["world_matrix"]
    changes = []
    for command in plan["commands"]:
        path_key = canonical(command["bone_id"])
        current_fk = [r for r in current["controllers"] if r["id"].startswith("fk:") and canonical(r["bone_id"]) == path_key]
        assert len(current_fk) <= 1, current_fk
        found = current_fk[0] if current_fk else None
        changes.append({"semantic": command["semantic"], "path": path_key, "historical_id": command["controller_id"],
                        "current_source_id": found["id"] if found else None, "expected_raw": command["expected_before"],
                        "current_raw": found["parameters"]["rot"] if found else None,
                        "local_matrix_then": old_character[path_key]["local_matrix"],
                        "local_matrix_now": new_character[path_key]["local_matrix"] if path_key in new_character else None})
    old_target_file = old / "snapshots/fk_chain_shoulder_elbow.json"
    witness = load(old_target_file)
    points = [row["world_position"] for row in witness["bones"] if row["id"].endswith("/cf_j_hand_R[2]")]
    assert len(points) == 1, points
    matrix_delta = [float(np.max(np.abs(np.array(old_character[k]["local_matrix"]) - new_character[k]["local_matrix"]))) for k in common]
    return {
        "schema": "kkai.master.candidate_gate.v1", "decision": "rejected_before_write",
        "old_session": plan["session"], "matches_historical_manifest": plan["session"] == old_manifest["capture_session"],
        "current_session": session.name, "historical_snapshot": plan["snapshot"],
        "historical_plan_executable": plan["executable"],
        "historical_plan": {"repository_path": path.relative_to(repo).as_posix(), "sha256": sha(path)},
        "historical_frame": file_ref(old_path, history),
        "current_frame": source_path.relative_to(root).as_posix(),
        "matching_character_relative_bone_paths": len(common), "counts": [len(old_character), len(new_character)],
        "character_identity_verified_across_sessions": None,
        "root_world_then": root_before, "root_world_now": root_now,
        "root_matrix_max_component_delta": float(np.max(np.abs(np.array(root_before) - root_now))),
        "local_matrix_max_component_delta": summary(matrix_delta), "commands": changes,
        "historical_desired_wrist_world_unity_u": points[0],
        "historical_target_source": file_ref(old_target_file, history),
        "reason": "Session-scoped identity and nonzero FK preconditions are not established in the live source. No historical values were sent."
    }


def summarize_frame(snap, keep_ids):
    subset = {r["id"]: r for r in snap["bones"] if r["id"] in keep_ids}
    return {"frame_index": snap["frame_index"], "bones": subset, "root": snap.get("root_guide"),
            "controllers": snap["controllers"], "modes": snap["kinematic_modes"]}


def frame_key(frame, ids, include_world):
    key = []
    for bone_id in ids:
        row = frame["bones"][bone_id]
        key.extend(np.asarray(row["local_matrix"]).round(5).reshape(-1).tolist())
    if include_world:
        key.extend(np.asarray(frame["root"]["target"]["world_matrix"]).round(5).reshape(-1).tolist())
    return tuple(key)


def stats_after(a, b, ids):
    a_bones, b_bones = a["bones"], b["bones"]
    ids = [key for key in ids if key in a_bones and key in b_bones]
    return {"max_world_bone_delta_u": max((distance(a_bones[k]["world_position"], b_bones[k]["world_position"]) for k in ids), default=None),
            "max_local_rotation_delta_deg": max((angular(a_bones[k]["local_rotation_xyzw"], b_bones[k]["local_rotation_xyzw"]) for k in ids), default=None)}


def closed_loop_targets(frames, operations, right_wrist):
    attest = []
    for op in operations:
        if op["mode"] != "IK":
            continue
        compare = op["restore_comparison"]
        for request, end in zip(op["commands"], op["final_targets"], strict=True):
            desired = request["desired_world_raw"]
            desired_rot = request["desired_world_rotation_xyzw"]
            row = {"operation_id": op["operation_id"], "controller_id": request["controller_id"],
                   "position_u": {name: distance(desired, pose["world_position"]) for name, pose in
                                  {"guide": end["guide"]["target"], "solver": end["solver"], "effector": end["effector"]}.items()},
                   "angles_deg": {name: angular(desired_rot, pose["world_rotation_xyzw"]) if desired_rot is not None else None
                                  for name, pose in {"guide": end["guide"]["target"], "solver": end["solver"], "effector": end["effector"]}.items()},
                   "frame_end_effector_error_u": distance(desired, frames[op["result_snapshot"]]["bones"][request["stable_path"]]["world_position"]),
                   "restored_effector_error_u": next(x["effector_drift_u"] for x in compare if x["guide_key"] == end["guide"]["studio_guide_key"])}
            assert abs(row["position_u"]["effector"] - row["frame_end_effector_error_u"]) < 0.000002
            attest.append(row)
    positive = []
    for op in operations:
        if op["operation_id"] not in {"p0_fk_positive_chain", "p0_fk_repeat_chain", "p0_fk_alternate_initial"}:
            continue
        a, b = (frames[op[k]] for k in ("before_snapshot", "result_snapshot"))
        wrist_before = a["bones"][right_wrist]["world_position"]
        wrist_after = b["bones"][right_wrist]["world_position"]
        positive.append({"operation_id": op["operation_id"], "before": wrist_before, "after": wrist_after,
                         "observed_wrist_delta_u": distance(wrist_before, wrist_after),
                         "target_rotation_errors_deg": [c["target_rotation_error_deg"] for c in op["commands"]]})
    return attest, positive


def anatomy_reports(root, prefix, records, bones, frames, history):
    unique = {n: xs[0] for n, xs in bones.items() if len(xs) == 1}
    rows = []
    for record in records:
        fid, side = record["snapshot_id"], record["side"]
        frame = frames[fid]
        # Regenerate from the same raw frame. Some short trials sampled the auxiliary
        # landmark observation only after restoring the command.
        names = ["arm00", "forearm01", "hand", "thigh00", "leg01", "leg03", "foot", "toes"]
        names += [finger + number for finger in ("thumb", "index", "middle", "ring", "little") for number in ("01", "03", "04")]
        names = ["cf_j_" + name + "_" + side for name in names]
        points = {n: {"bone_id": unique[n], "world_position_u": frame["bones"][unique[n]]["world_position"],
                      "local_position_u": frame["bones"][unique[n]]["local_position"]}
                  for n in names if n in unique and unique[n] in frame["bones"]}
        def included(codes):
            keys = ["cf_j_" + n + "_" + side for n in codes]
            if not all(k in points for k in keys):
                return None
            a, b, c = [np.array(points[k]["world_position_u"]) for k in keys]
            u, v = a - b, c - b
            lengths = np.linalg.norm(u) * np.linalg.norm(v)
            return math.degrees(math.acos(float(np.clip(np.dot(u, v) / lengths, -1, 1)))) if lengths else None
        rows.append({"snapshot_id": fid, "frame_index": frame["frame_index"], "side": side,
                     "evidence": prefix + "/snapshots/" + fid + ".json", "landmarks": points,
                     "elbow_deg": included(["arm00", "forearm01", "hand"]),
                     "knee_deg": included(["thigh00", "leg01", "leg03"]),
                     "palm_surface_point": None, "signed_palm_normal": None})
    dump(root / "anatomy/landmarks.json", {"schema": "kkai.master.anatomy.v1", "samples": rows,
         "source": "Same-frame Unity bone joint origins, including terminal transforms. Surface and tip interpretations require separate evidence."})
    dump(root / "anatomy/joint_axes.json", {"schema": "kkai.master.joint_geometry.v1",
         "method": "Included angle from world vectors leaving the middle joint. The signed anatomical axes remain unresolved.",
         "angles": [{k: r[k] for k in ("snapshot_id", "side", "elbow_deg", "knee_deg", "evidence")} for r in rows],
         "signed_elbow_flexion_axis": None, "clinical_rom": None})
    old = history / "step3/calibration_next/evidence/bindposes.json"
    scales = [{"snapshot_id": fid, "root": frame["root"], "evidence": prefix + "/snapshots/" + fid + ".json"}
              for fid, frame in frames.items() if fid.startswith("p1_scale_")]
    dump(root / "anatomy/binding_scale.json", {"historical_bindposes": file_ref(old, history), "root_scale_trials": scales,
         "rest_local_matrix": None, "metres_per_unit": None, "distinct_shape_variant": None})


def publish(root, session, history, game):
    prefix = session.relative_to(root).as_posix()
    evidence = session / "evidence"
    manifest = load(session / "manifest.json")
    mapping = load(session / "controller_mapping.json")
    skeleton = load(session / "skeleton.json")
    operations = load(session / "operations.json")["operations"]
    dataset = load(evidence / "dataset_runtime.json")
    program = history / "step1/collector/validate_capture.py"
    staged_validator = root / ".staging/raw-validation.json"
    if staged_validator.exists():
        raw_validation = load(staged_validator)
    else:
        spec = importlib.util.spec_from_file_location("validate_kkai_capture", program)
        validator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(validator)
        raw_validation = validator.validate(session)
    assert [r["snapshot_id"] for r in raw_validation] == [r["snapshot_id"] for r in manifest["frames"]]
    bones = defaultdict(list)
    for row in skeleton["bones"]:
        bones[row["name"]].append(row["id"])
    controller_ids = {row["id"]: row for row in mapping["controllers"]}
    driven_ids = {row["bone_id"] for row in mapping["controllers"] if row["bone_id"]}
    keep_ids = driven_ids | {row["id"] for row in skeleton["bones"] if (row["name"] or "").startswith("cf_j_")}
    pose_ids = sorted({row["bone_id"] for row in mapping["controllers"] if row["bone_id"] and row["id"].startswith("fk:")})
    frames = {}
    for ref in manifest["frames"]:
        frame = load(session / ref["file"])
        assert frame["snapshot_id"] not in frames
        assert {r["id"] for r in frame["controllers"]} == controller_ids.keys()
        frames[frame["snapshot_id"]] = summarize_frame(frame, keep_ids)
    operation_ids = {r["operation_id"]: r for r in operations}
    assert len(operation_ids) == len(operations)
    for row in operations:
        assert row["capture_session"] == session.name
        for field in ("before_snapshot", "result_snapshot", "restore_snapshot"):
            assert row.get(field) is None or row[field] in frames, (row["operation_id"], field)
        for command in row["commands"]:
            cid = command.get("controller_id")
            if cid is not None:
                assert controller_ids[cid]["bone_id"] == command["stable_path"]
    p2 = dataset["samples"]
    pairs = dataset["pairs"]
    samples = {}
    duplicates = defaultdict(list)
    local_pose_duplicates = defaultdict(list)
    for row in p2:
        assert row["capture_session"] == session.name and row["sample_id"] not in samples
        assert row["final_snapshot"] in frames and row["baseline_id"] in frames
        assert operation_ids[row["operation_id"]]["result_snapshot"] == row["final_snapshot"]
        sample_frame = frames[row["final_snapshot"]]
        duplicates[frame_key(sample_frame, pose_ids, True)].append(row["sample_id"])
        local_pose_duplicates[frame_key(sample_frame, pose_ids, False)].append(row["sample_id"])
        samples[row["sample_id"]] = row
    for pair in pairs:
        a = samples[pair["before_sample_id"]]
        b = samples[pair["after_sample_id"]]
        assert a["pose_family_id"] == b["pose_family_id"] == pair["pose_family_id"]
        assert pair["capture_session"] == session.name
        start, end = frames[a["final_snapshot"]], frames[b["final_snapshot"]]
        pair["measured_delta"] = stats_after(start, end, pose_ids)
        pair["root_world_position_delta_u"] = distance(start["root"]["target"]["world_position"], end["root"]["target"]["world_position"])
        pair["root_world_rotation_delta_deg"] = angular(start["root"]["target"]["world_rotation_xyzw"], end["root"]["target"]["world_rotation_xyzw"])
        pair["root_scale_component_delta"] = distance(start["root"]["scale_raw"], end["root"]["scale_raw"])
        pair["wrist_deltas"] = {side: stats_after(start, end, bones["cf_j_hand_" + side]) for side in ("L", "R")}
        pair["status"] = "observed_edit" if frame_key(start, pose_ids, True) != frame_key(end, pose_ids, True) else "no_observed_difference"
    jsonl(root / "dataset/samples.jsonl", p2)
    jsonl(root / "dataset/pose_pairs.jsonl", pairs)
    group_index = defaultdict(list)
    for row in p2:
        group_index[(row["capture_session"], row["character_id"], row["pose_family_id"])].append(row["sample_id"])
    dump(root / "dataset/split_groups.json", {
        "seed": dataset["seed"], "split_assignment": None, "cross_character_validation": None,
        "policy": "Keep each pose family together. The collected character alone cannot furnish a role-disjoint test set.",
        "groups": [{"capture_session": k[0], "character_id": k[1], "pose_family_id": k[2], "samples": vs} for k, vs in group_index.items()]})
    candidates = candidate(root, session, history)
    dump(root / "validation/offline_candidate_gate.json", candidates)
    ik_rows, positive = closed_loop_targets(frames, operations, bones["cf_j_hand_R"][0])
    dump(root / "validation/closed_loop_metrics.json", {"ik": ik_rows, "fk_positive_control": positive,
        "ik_effector_error_u": summary([r["position_u"]["effector"] for r in ik_rows]),
        "ik_solver_error_u": summary([r["position_u"]["solver"] for r in ik_rows]),
        "ik_restore_error_u": summary([r["restored_effector_error_u"] for r in ik_rows]),
        "ik_effector_error_deg": summary([r["angles_deg"]["effector"] for r in ik_rows if r["angles_deg"]["effector"] is not None])})
    anatomy_reports(root, prefix, load(evidence / "anatomy_runtime.json"), bones, frames, history)

    geometry = load(evidence / "geometry_probe.json")
    dump(root / "geometry/probe_results.json", geometry)
    collider_rows = load(session / "colliders.json")["colliders"]
    collider_counts = Counter(r["component_type"] for r in collider_rows)
    filters = [{"collider_id": r["id"], "bone_id": r["bone_id"], "registrations": r["collision_filters"],
                "role": r["collision_role"]} for r in collider_rows]
    dump(root / "geometry/consumer_mapping.json", {"capture_session": session.name,
        "collider_source": prefix + "/colliders.json", "rows": filters, "j694_runtime_association": None})
    geom_source = history / "step3/calibration_next/evidence/geometry_probe.json"
    dump(root / "geometry/collider_rules.json", {"current_evidence": "geometry/probe_results.json",
        "prior_geometry": file_ref(geom_source, history),
        "measurement": "Collider.Raycast along three world axes and collider bounds after a fixed update. DynamicBoneCollider.Collide in both bounds.",
        "axis_enum": {"0": "X", "2": "Z"}, "geometry_is_skin_surface": None, "actual_self_collision": None,
        "metres_per_unit": None, "j694_runtime_association": None, "universal_shear_rule": None})

    cleanup = load(evidence / "cleanup.json")
    before, after = cleanup["source_before"], cleanup["source_after"]
    root_delta = float(np.max(np.abs(np.array(before["character_top"]["world_matrix"]) - after["character_top"]["world_matrix"])))
    config_before = (root / "evidence/runtime-config-before.sha256").read_text(encoding="utf-8-sig").strip().lower()
    config_after = sha(game / "BepInEx/config/RuntimeUnityEditor.cfg")
    checks = {"runtime_config_sha256_before": config_before, "runtime_config_sha256_after": config_after,
        "runtime_config_bytes_restored": config_before == config_after, "source_root_matrix_max_component_delta": root_delta,
        "source_root_guide_equal": before["root_guide"] == after["root_guide"],
        "watched_source_control_rows_equal": before["watched_targets"] == after["watched_targets"],
        "source_visibility_restored": cleanup["source_visibility_before"] == cleanup["source_visibility_after"],
        "object_keys_restored": cleanup["object_keys_restored"], "selection_restored": cleanup["selection_restored"],
        "copy_removed": cleanup["copy_removed"], "geometry": load(evidence / "geometry_cleanup.json"),
        "runtime_error": cleanup["error"], "runtime_evidence": prefix + "/evidence/cleanup.json"}
    dump(root / "validation/cleanup.json", checks)
    only_duplicate = [rows for rows in duplicates.values() if len(rows) > 1]
    p0 = [row for row in operations if row["priority"] == "P0"]
    p1 = [row for row in operations if row["priority"] == "P1"]
    ik_ops = [row for row in p0 if row["mode"] == "IK"]
    fk_ops = [row for row in p0 if row["mode"] == "FK"]
    sample_failure = sum(row["status"] != "observed" for row in p2)
    counts = {"raw_frames": len(frames), "p0_trials": len(p0), "p0_fk_trials": len(fk_ops),
              "p0_fk_target_success": sum(r["target_success"] for r in fk_ops), "p0_ik_trials": len(ik_ops),
              "p0_ik_input_success": sum(r["input_success"] for r in ik_ops),
              "p0_ik_target_success": sum(r["target_success"] for r in ik_ops),
              "p0_ik_effector_success": sum(r["effector_success"] for r in ik_ops),
              "p0_ik_restore_success": sum(r["restore_success"] for r in ik_ops),
              "p1_control_trials": len(p1), "p1_geometry_trials": len(geometry["rows"]),
              "p2_samples": len(p2), "p2_unique_poses_including_root": len(duplicates),
              "p2_unique_local_poses": len(local_pose_duplicates), "p2_pose_families": len(group_index),
              "p2_control_failures": sample_failure, "p2_pairs": len(pairs),
              "p2_observed_edits": sum(x["status"] == "observed_edit" for x in pairs),
              "camera_projection_records": len(load(evidence / "projection.json")),
              "collider_components": dict(collider_counts)}
    dump(root / "validation/validation.json", {"raw_validator": file_ref(program, history),
        "raw_frames": raw_validation, "resolved_operation_references": len(operations),
        "counts": counts, "duplicate_groups_including_root": only_duplicate,
        "pose_identity": "Raw FK-controlled bone local matrices and root world matrix, rounded to 5 decimals.",
        "categories": dict(Counter(x["condition_tags"][0] for x in p2)),
        "matrix_tolerance": {"atol": 0.0005, "rtol": 0.0005}})
    calibration = {"capture_session": session.name, "counts": counts, "operation_log": "operations.json",
                   "position_tolerance_u": 0.002, "rotation_tolerance_deg": 0.5,
                   "verified_fk_control_paths": sorted({x["stable_path"] for op in fk_ops if op["target_success"] for x in op["commands"]}),
                   "candidate_gate": "../../validation/offline_candidate_gate.json",
                   "effector_metrics": "../../validation/closed_loop_metrics.json"}
    dump(session / "calibration.json", calibration)
    return prefix, counts, checks, candidates, ik_rows


def validate_supplement(root):
    rel = "supplement/observations.json"
    supplemental = load(root / rel)
    cleanup = load(root / "supplement/cleanup.json")
    assert cleanup["session"] == supplemental["session"]
    assert cleanup["object_keys_restored"] and cleanup["original_root_exact"] and cleanup["selection_restored"]
    hit_count = Counter()
    barycentric_errors, world_errors, ray_errors, relative_errors = [], [], [], []
    body_rows = []
    for condition in supplemental["conditions"]:
        source = np.array(condition["source_root"]["world_matrix"])
        copy = np.array(condition["copy_root"]["world_matrix"])
        relative = np.linalg.solve(source, copy)
        relative_errors.append(float(np.max(np.abs(relative - condition["copy_root_in_source"]))))
        for mesh in condition["mesh_surface_observations"]:
            renderer = np.array(mesh["renderer_world_matrix"])
            for ray in mesh["opposite_surface_hits"]:
                if ray is None:
                    continue
                assert all(0 <= v < mesh["mesh_vertex_count"] for v in ray["triangle_vertex_indices"])
                bary = np.array(ray["barycentric"])
                assert min(bary) >= -1e-6 and abs(sum(bary) - 1) < 1e-6
                local = bary @ ray["vertex_local"]
                world = (renderer @ np.r_[local, 1])[:3]
                predicted_ray = np.array(ray["ray_origin_world"]) + np.array(ray["ray_dir_world"]) * ray["ray_distance_u"]
                barycentric_errors.append(distance(local, ray["hit_local"]))
                world_errors.append(distance(world, ray["hit_world"]))
                ray_errors.append(distance(predicted_ray, ray["hit_world"]))
                if ray["surface_normal_world"] is not None:
                    assert abs(np.linalg.norm(ray["surface_normal_world"]) - 1) < 0.001
                hit_count[mesh["renderer_name"]] += 1
            if mesh["renderer_name"] == "o_body_a":
                body_rows.append({"frame_index": condition["frame_index"], "condition": condition["condition"], **mesh})
    assert max(barycentric_errors + world_errors + ray_errors + relative_errors, default=0) < 0.00001
    dump(root / "anatomy/palm_surface.json", {"capture_session": supplemental["session"], "method": supplemental["method"],
        "source": rel, "representative_viewport": "supplement/viewport.png",
        "viewport_capture_condition": 2, "viewport_crop_ltrb_pixels_before_downstream_scaling": [250, 0, 1792, 940],
        "body_mesh_observations": body_rows, "signed_palm_normal": None})
    result = {"capture_session": supplemental["session"], "evidence": rel,
            "conditions": len(supplemental["conditions"]), "body_mesh_hits": hit_count["o_body_a"],
            "mesh_hits_by_renderer": dict(hit_count), "barycentric_position_error_u": summary(barycentric_errors),
            "world_position_error_u": summary(world_errors), "ray_reconstruction_error_u": summary(ray_errors),
            "relative_matrix_error": summary(relative_errors), "cleanup_report": "supplement/cleanup.json"}
    dump(root / "validation/supplement_validation.json", result)
    return result


def finish(root, session, history, game, archive):
    prefix, counts, cleanup, gate, rows = publish(root, session, history, game)
    if (root / "supplement/observations.json").exists():
        supplemental = validate_supplement(root)
        counts["p1_body_mesh_hits"] = supplemental["body_mesh_hits"]
        counts["p3_two_object_conditions"] = supplemental["conditions"]
    else:
        counts["p1_body_mesh_hits"] = counts["p3_two_object_conditions"] = 0
    optional_surface = ["anatomy/palm_surface.json"] if counts["p1_body_mesh_hits"] else []
    optional_scene = ["supplement/observations.json", "validation/supplement_validation.json"] if counts["p3_two_object_conditions"] else []
    def task(key, priority, status, evidence, reason=None, stats=None):
        if status == "completed":
            assert evidence
        return {"task_id": key, "priority": priority, "status": status,
                "evidence_paths": evidence, "reason": reason, "counts": stats or {}}
    e = prefix + "/evidence/"
    statuses = [
        task("historical_candidate_replay", "P0", "blocked", ["validation/offline_candidate_gate.json", e + "source_baseline.json"],
             "Live source session and FK expected-before values do not match. Re-solve and bind to this live baseline before replay."),
        task("fk_registry_and_response", "P0", "partial", [prefix + "/controller_mapping.json", prefix + "/operations.json"],
             "Runtime list captured. Tested FK axes and combinations are scoped to the loaded character. Whole-hand presets, wrap and clamp sweeps are open.",
             {"trials": counts["p0_fk_trials"], "successful": counts["p0_fk_target_success"]}),
        task("ik_modes_and_residuals", "P0", "partial", ["validation/closed_loop_metrics.json", prefix + "/operations.json"],
             "Both mode orders, two root orientations, combined endpoints and auxiliary rows were sampled. Explicit-parent nonconnect, attachment and a different-chain-only mix are open.",
             {"trials": counts["p0_ik_trials"], "within_effector_tolerance": counts["p0_ik_effector_success"]}),
        task("refusal_and_cleanup", "P0", "completed" if cleanup["object_keys_restored"] and cleanup["copy_removed"] else "partial",
             [e + "rejection.json", "validation/cleanup.json"],
             "Preflight tests use the same FK gate check without issuing a write. Restore errors are recorded independently from registry cleanup."),
        task("landmarks_and_joint_geometry", "P1", "partial", ["anatomy/landmarks.json", "anatomy/joint_axes.json"] + optional_surface,
             "Same-frame bone landmarks, included angles and unsigned opposite hand-mesh samples when available. Signed palm direction, distal skin tip, elbow flexion sign and foot contact plane remain unresolved."),
        task("binding_and_scale", "P1", "partial", ["anatomy/binding_scale.json"],
             "Uniform/nonuniform root-scale trials and historical bindposes. Metre conversion, full binding rest and independently edited morphology remain unresolved."),
        task("collider_probes_and_consumers", "P1", "partial", ["geometry/probe_results.json", "geometry/consumer_mapping.json", "geometry/collider_rules.json"],
             "X/Z native capsule rays plus shear, mirror, degeneration and dynamic bounds. J694 instance association, skin correspondence and actual self-contact remain unresolved.",
             {"trials": counts["p1_geometry_trials"]}),
        task("runtime_pose_dataset", "P2", "completed", ["dataset/samples.jsonl", "dataset/pose_pairs.jsonl", "validation/validation.json"],
             "FK-centered dataset. IK closed-loop residuals and gated states are in the P0 log. Distinct characters, physical contact labels and an independent cross-character split are unavailable in this run.",
             {"samples": counts["p2_samples"], "pairs": counts["p2_pairs"], "families": counts["p2_pose_families"]}),
        task("camera_and_scene_interface", "P3", "partial", [e + "projection.json", e + "scene_capabilities.json"] + optional_scene,
             "Projection matrices, named interfaces and relative roots with an in-memory duplicate. Save/load round-trip, physical support, attachment and distinct-character interactions remain open.",
             {"same_frame_projection_records": counts["camera_projection_records"], "two_object_conditions": counts["p3_two_object_conditions"]}),
    ]
    for row in statuses:
        for path in row["evidence_paths"]:
            assert (root / path).is_file(), path
    dump(root / "task_status.json", statuses)
    run_validation = load(root / "validation/validation.json")
    run_validation["counts"] = counts
    dump(root / "validation/validation.json", run_validation)
    report = f"""# KKAI 实机综合采集

使用当前载入角色的独立内存副本。基准为该副本稳定后的 Unity 帧末状态，单位沿用 Unity U，矩阵按行保存且作用于列向量。研究容差为 0.002 U 和 0.5°。正式数据含 {counts['raw_frames']} 帧，并通过第一阶段的骨骼、碰撞体、四元数及仿射矩阵校验。

## P0 控制闭环

- 运行 {counts['p0_trials']} 个工况。FK {counts['p0_fk_target_success']}/{counts['p0_fk_trials']} 达到旋转目标。失败条目保留原始命令和读回。
- IK 共 {counts['p0_ik_trials']} 个工况。输入通过 {counts['p0_ik_input_success']}，Guide 和 solver 目标通过 {counts['p0_ik_target_success']}，实际末端通过 {counts['p0_ik_effector_success']}，被测末端恢复通过 {counts['p0_ik_restore_success']}。目标与末端分别判定。
- {len(rows)} 条 IK 末端位置观测的最大残差为 {max(r['position_u']['effector'] for r in rows):.6f} U。操作日志和复算文件保留每条残差、角误差及恢复时间点。
- 历史候选在写入前被拒绝。当前会话和非零 FK 前值与候选前提不符。证据包含当前源角色完整帧、原始候选哈希、前值及局部矩阵对照。同批完成多关节 FK 阳性对照。

## P1 解剖与几何

- 采集 {counts['p1_control_trials']} 个定向控制工况，包含左右肘三轴正负输入、手腕及代表性手指、根整体与非均匀缩放。解剖汇总从同一原始帧重算，保存骨骼标志和几何夹角。骨段原点、末端骨和趋近的几何解释见对应 JSON。
- 采集 {counts['p1_geometry_trials']} 个独立测试对象工况。记录 X/Z 胶囊、退化、剪切、镜像、原生射线样本和 Dynamic Bone Inside/Outside 输出。
- 双手掌部网格取得 {counts['p1_body_mesh_hits']} 个可复算的对向射线命中，记录三角形、顶点索引、重心坐标和法线。掌背符号、真实米制、第二种体型、全模型绑定零位和 J694 运行时关联仍未确认。缩放使用同一角色。

## P2 姿态与编辑对

- 保留 {counts['p2_samples']} 个实机姿态、{counts['p2_pose_families']} 个姿态族和 {counts['p2_pairs']} 个编辑对。其中 {counts['p2_observed_edits']} 对产生可观测差异。
- 按 FK 骨骼局部矩阵加根世界矩阵去重为 {counts['p2_unique_poses_including_root']} 个姿态，仅按局部矩阵去重为 {counts['p2_unique_local_poses']} 个。控制失败样本 {counts['p2_control_failures']} 个。原始姿态和控制有效性分开标记。
- 数据集中包含单链、全身、手指、根朝向与位置及根缩放。接触标签与跨角色划分保留待验证。分组文件把同族生成和编辑样本放在一起。

## P3 场景接口

保存 {counts['camera_projection_records']} 条同帧投影观测，以及场景对象、根变换和预设、动画、加载、摄像机接口的反射清单。另采原角色与同模型副本的 {counts['p3_two_object_conditions']} 个相对根变换工况。异角色交互、道具附挂、保存加载精度和实际支撑尚未做闭环。

## 清理

副本与几何探针已移除。对象键集合、原角色可见性、选中状态、被监视控制量和运行时编辑器配置由清理记录逐项核对。未写出角色卡或场景。所有分项状态见 task_status.json。
"""
    (root / "report.md").write_text(report, encoding="utf-8")
    readme = """# KKAI 实机采集文件

report.md 汇总实测结果，task_status.json 给出各子任务状态，manifest.json 记录文件和证据哈希。

sessions 下的快照兼容 kkai.game.raw.v1。原始坐标与矩阵来自 Unity。各快照由同一个会话的 manifest 绑定，控制器和骨骼引用随会话解释。dataset 中的 JSONL 用 session 和 snapshot ID 引用快照。相邻编辑通过 pose_family_id 归组。

运行 collector/Build-Master.ps1 需本机 .NET SDK、原始游戏程序集以及同一 GameDate 中的前三阶段源码。构建产物进入 .staging。新采集应使用空批次并选中一个无附挂的已加载角色。在现有 Runtime Unity Editor C# REPL 通过 runCoroutine 调用 KkaiCalibrationCapture.RunMaster，并传入批次根目录。采集在 Unity 主线程协程执行，输入、同帧读回、目标、骨骼和恢复结果分别保留。CaptureSupplement 是补充的离散网格和双对象观测入口。复现该入口时可隐藏工具覆盖层以采集视口。

用 Python 3.10 或以上版本和 NumPy 运行 collector/publish_master.py，传入批次根、会话目录、游戏目录及压缩包路径。历史文件按 GameDate 相对路径和 SHA-256 引用。压缩包保留原始 JSON，解压可直接复用，没有静态拓扑重建步骤。
"""
    (root / "README.md").write_text(readme, encoding="utf-8")
    historical = [
        "README_GAME_DATA_MASTER.md",
        "step1/collector/KkaiReadOnlyCapture.cs",
        "step1/collector/validate_capture.py",
        "step2/calibration/collector/KkaiCalibrationCapture.cs",
        "step2/calibration/manifest.json",
        "step3/calibration_next/manifest.json",
        "step3/calibration_next/collector/KkaiCalibrationNext.cs",
        "step3/calibration_next/collector/KkaiNextEvidence.cs",
        "step3/calibration_next/evidence/control-implementation.txt",
        "step3/calibration_next/evidence/bindposes.json",
    ]
    game_refs = ["CharaStudio.exe", "CharaStudio_Data/Managed/Assembly-CSharp.dll",
                 "CharaStudio_Data/Managed/Assembly-CSharp-firstpass.dll", "CharaStudio_Data/Managed/UnityEngine.dll",
                 "BepInEx/plugins/RuntimeUnityEditor/RuntimeUnityEditor.Bepin5.dll",
                 "BepInEx/plugins/RuntimeUnityEditor/RuntimeUnityEditor.Core.dll"]
    files = sorted(p for p in root.rglob("*") if p.is_file() and ".staging" not in p.relative_to(root).parts
                   and "__pycache__" not in p.parts and p != root / "manifest.json" and p.name != "finished")
    run = load(session / "manifest.json")
    compiled = root / ".staging/KkaiMasterCapture.dll"
    supplement_dll = root / ".staging/KkaiMasterSupplement.dll"
    entries = [{"path": p.relative_to(root).as_posix(), "sha256": sha(p), "bytes": p.stat().st_size} for p in files]
    dump(root / "manifest.json", {"schema": "kkai.master_capture.v1", "status": "partial_scope_delivered",
        "session": session.name, "runtime_manifest": prefix + "/manifest.json", "task_status": "task_status.json",
        "anonymous_character": run["character_id"], "character_provenance": "In-memory duplicate of one selected existing Studio object",
        "game": run["game"], "unity_version": run["unity_version"], "studio_version": run["studio_version"],
        "scene_serialization_version": run["scene_serialization_version"], "plugins": run["plugins"],
        "authorization_scope": "Local research capture and bounded temporary Studio character/geometry control",
        "capture_host_time_local": {"first_file": datetime.fromtimestamp(
             (session / "snapshots/master_baseline.json").stat().st_mtime, timezone(timedelta(hours=8))).isoformat(),
             "cleanup_file": datetime.fromtimestamp((session / "evidence/cleanup.json").stat().st_mtime,
                 timezone(timedelta(hours=8))).isoformat()},
        "counts": counts, "files": entries, "historical_references": [file_ref(history / x, history) for x in historical],
        "runtime_assembly_sha256": [{"game_relative_path": x, "sha256": sha(game / x)} for x in game_refs],
         "built_collector_sha256": sha(compiled) if compiled.exists() else None,
        "built_supplement_sha256": sha(supplement_dll) if supplement_dll.exists() else None})
    temp = root / ".staging/archive.tmp"
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for p in files + [root / "manifest.json"]:
            z.write(p, root.name + "/" + p.relative_to(root).as_posix())
    with zipfile.ZipFile(temp) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(files) + 1
        for entry in entries:
            with z.open(root.name + "/" + entry["path"]) as handle:
                assert sha_stream(handle) == entry["sha256"]
    if archive.exists():
        raise FileExistsError(f"Choose an unused archive path: {archive}")
    temp.replace(archive)
    print(json.dumps({"archive": str(archive), "bytes": archive.stat().st_size,
                      "sha256": sha(archive), "counts": counts, "cleanup": cleanup}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    history = root.parent if root.name == "master_capture" else root.parent.parent
    finish(root, args.session.resolve(), history, args.game.resolve(), args.archive.resolve())
