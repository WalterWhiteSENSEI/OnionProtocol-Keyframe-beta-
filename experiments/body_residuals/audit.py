"""Recompute P0 results from the step4 capture without starting CharaStudio."""
import json
import sys
from collections import Counter
from math import dist, isclose
from pathlib import Path
from tempfile import NamedTemporaryFile

from scipy.spatial.transform import Rotation

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "src/python"))
from kkai.game_control import angle_error, unity_euler
from kkai.game_master import MasterCapture
from kkai.game_raw import read_json

SOURCE = ROOT / "GameDate/step4/master_capture"
QUAT = Rotation.from_quat
# Corresponds to MasterCapture.Limbs, used for the restoration check.
WATCHED = {f"cf_j_{part}_{side}" for side in ("L", "R")
           for part in ("arm00", "forearm01", "hand", "thigh00", "leg01", "leg03")}


def require(condition, context):
    if not condition:
        raise ValueError(context)


def fk_observation(command, before, after, capture):
    row = {"bone": command["semantic"], "controller": command.get("controller_id"),
           "status": command["status"]}
    if command["status"] != "written":
        return dict(row, input_deg=None, target_deg=None, input_ok=False, target_ok=False)
    control = before["controls"][row["controller"]]
    path = command["stable_path"]
    require(path == control["bone_id"], row)
    require(dist(control["parameters"]["rot"], command["expected_before"]) < 1e-5, row)
    request = command["requested_raw_value"]
    input_error = dist(request, command["readback_raw_value"])
    actual = QUAT(after["localq"][capture.index[path]])
    angle = angle_error(unity_euler(request), actual)
    require(angle_error(actual, QUAT(command["final_local_rotation_xyzw"])) < 1e-5, row)
    return dict(row, requested_xyz_deg=request, input_deg=input_error, target_deg=angle,
                input_ok=input_error < 0.001, target_ok=input_error < 0.001 and angle <= 0.5)


def fk_restoration(op, before, restored, capture):
    if restored is None:
        require(op["restore_success"] is None, op["operation_id"])
        return None
    paths = {control["bone_id"] for key, control in capture.registry.items() if key.startswith("fk:")}
    watched = [i for i, bone in enumerate(capture.bones) if bone["name"] in WATCHED and bone["id"] in paths]
    require(len(watched) == len(WATCHED), op["operation_id"])
    max_drift = max(dist(before["world"][i, :3, 3], restored["world"][i, :3, 3]) for i in watched)
    local_errors, input_errors = [], []
    for command in op["commands"]:
        if "controller_id" not in command:
            continue
        cid = command["controller_id"]
        i = capture.index[command["stable_path"]]
        local_errors.append(angle_error(QUAT(before["localq"][i]), QUAT(restored["localq"][i])))
        input_errors.append(dist(before["controls"][cid]["parameters"]["rot"],
                                 restored["controls"][cid]["parameters"]["rot"]))
    passed = (max_drift <= 0.002 and all(e <= 0.5 for e in local_errors)
              and all(e < 0.001 for e in input_errors))
    require(passed == op["restore_success"], op["operation_id"])
    return {"watched_drift_u": max_drift, "controls": len(local_errors),
            "max_local_deg": max(local_errors, default=None),
            "max_raw_rotation_component_norm_deg": max(input_errors, default=None),
            "restore_ok": passed}


def ik_observation(command, target, before, after, restored, capture, reference):
    cid = command["controller_id"]
    path = command["stable_path"]
    bone = capture.index[path]
    ctrl = before["controls"][cid]
    require(cid == target["controller_id"] and path == ctrl["bone_id"] == target["stable_path"], cid)
    initial = ctrl["parameters"]
    require(dist(initial["pos"], command["expected_before_pos"]) < 1e-5, cid)
    require(dist(initial["rot"], command["expected_before_rot"]) < 1e-5, cid)
    goal = command["desired_world_raw"]
    rotation_goal = command["desired_world_rotation_xyzw"]
    input_error = dist(command["readback_raw_value"], command["requested_raw_value"])
    input_ok = command["position_write"] and input_error < 0.0001
    input_angle = None
    if rotation_goal is not None:
        input_angle = angle_error(unity_euler(command["readback_raw_rotation"]),
                                  unity_euler(command["requested_raw_rotation"]))
        input_ok = input_ok and command["rotation_write"] and input_angle <= 0.5
    require(input_ok == command["input_success"], cid)
    guide = target["guide"]["target"]
    end = target["effector"]
    poses = {"guide": guide, "solver": target["solver"], "effector": end}
    position = {name: dist(goal, pose["world_position"]) for name, pose in poses.items()}
    angle = {}
    for name, pose in poses.items():
        angle[name] = None
        if rotation_goal is not None:
            angle[name] = angle_error(QUAT(rotation_goal), QUAT(pose["world_rotation_xyzw"]))
        # The publisher uses acos(dot); relative-rotation angles differ near zero.
        require(isclose(position[name], reference["position_u"][name], abs_tol=1e-10), cid)
        saved = reference["angles_deg"][name]
        if saved is None:
            require(angle[name] is None, cid)
        else:
            require(isclose(angle[name], saved, abs_tol=1e-5), cid)
    require(dist(after["world"][bone, :3, 3], end["world_position"]) < 2e-6, cid)
    require(angle_error(QUAT(after["quat"][bone]), QUAT(end["world_rotation_xyzw"])) < 1e-4, cid)

    def hit(name):
        return position[name] <= 0.002 and (angle[name] is None or angle[name] <= 0.5)

    old_position = before["world"][bone, :3, 3]
    old_rotation = QUAT(before["quat"][bone])
    old_guide = QUAT(ctrl["target_world_rotation_xyzw"])
    new_guide = QUAT(guide["world_rotation_xyzw"])
    new_rotation = QUAT(end["world_rotation_xyzw"])
    # Compare world rotation increments, retaining the original absolute test above.
    delta_angle = angle_error(new_guide * old_guide.inv(), new_rotation * old_rotation.inv())
    reverted = restored["controls"][cid]["parameters"]
    drift = dist(old_position, restored["world"][bone, :3, 3])
    drift_deg = angle_error(old_rotation, QUAT(restored["quat"][bone]))
    raw_pos = dist(initial["pos"], reverted["pos"])
    raw_rot = dist(initial["rot"], reverted["rot"])
    require(isclose(drift, reference["restored_effector_error_u"], abs_tol=2e-6), cid)
    return {
        "bone": capture.bones[bone]["name"], "controller": cid,
        "writes": {"pos": command["position_write"], "rot": command["rotation_write"]},
        "raw_input_error": {"position": input_error, "deg": input_angle},
        "position_u": position, "angles_deg": angle,
        "initial_guide_bone_gap_u": dist(ctrl["target_world_position"], old_position),
        "guide_travel_u": dist(ctrl["target_world_position"], guide["world_position"]),
        "bone_travel_u": dist(old_position, end["world_position"]),
        "initial_guide_bone_gap_deg": angle_error(old_guide, old_rotation),
        "final_guide_bone_gap_deg": angle_error(new_guide, new_rotation),
        "world_rotation_increment_difference_deg": delta_angle,
        "restoration": {"bone_u": drift, "bone_deg": drift_deg,
                        "raw_position": raw_pos, "raw_rotation_component_norm_deg": raw_rot},
        "input_ok": input_ok, "target_ok": hit("guide") and hit("solver"),
        "effector_ok": hit("effector"),
        "restore_ok": drift <= 0.002 and drift_deg <= 0.5 and raw_pos < 0.0001 and raw_rot < 0.001,
    }


def evaluate(capture, op, reference):
    key = op["operation_id"]
    require(op["capture_session"] == capture.session, key)
    snapshots = {stage: op[stage + "_snapshot"] for stage in ("before", "result", "restore")}
    frames = {stage: capture.frame(name) for stage, name in snapshots.items() if name}
    before, after = frames["before"], frames["result"]
    require(op["result_timeline"][-1]["frame_index"] == after["frame_index"], key)
    row = {"operation": key, "snapshots": snapshots,
           "frames": {stage: f["frame_index"] for stage, f in frames.items()}}
    if op["mode"] == "FK":
        entries = [fk_observation(c, before, after, capture) for c in op["commands"]]
        row["restoration"] = fk_restoration(op, before, frames.get("restore"), capture)
        stages = ("input", "target")
    else:
        row["ik_enabled"] = before["modes"]["studio_enable_ik"]
        row["final_ik_enabled"] = before["modes"]["final_ik_component_enabled"]
        entries = []
        for cmd, end in zip(op["commands"], op["final_targets"], strict=True):
            ref = reference[key, cmd["controller_id"]]
            entry = ik_observation(cmd, end, before, after, frames["restore"], capture, ref)
            entries.append(entry)
        stages = ("input", "target", "effector", "restore")
    require(entries, key)
    for stage in stages:
        passed = all(r[stage + "_ok"] for r in entries)
        require(passed == op[stage + "_success"], f"{key} {stage}")
        row[stage + "_ok"] = passed
    row["observations"] = entries
    return row


def main():
    capture = MasterCapture(SOURCE)
    hashes = capture.verify_hashes()
    calibration = read_json(capture.directory, "calibration.json")
    require(calibration["position_tolerance_u"] == 0.002 and
            calibration["rotation_tolerance_deg"] == 0.5, "calibration tolerances")
    saved = read_json(SOURCE, "validation/closed_loop_metrics.json")["ik"]
    reference = {(item["operation_id"], item["controller_id"]): item for item in saved}
    groups = {"FK": [], "IK": []}
    for op in capture.operations:
        if op["priority"] == "P0":
            groups[op["mode"]].append(evaluate(capture, op, reference))
    fk, ik = groups["FK"], groups["IK"]
    observed = [(case["operation"], item["controller"]) for case in ik for item in case["observations"]]
    require(len(reference) == len(saved) == len(observed) and set(observed) == reference.keys(),
            "unmatched or duplicate IK observation")
    observations = [item for case in ik for item in case["observations"]]
    rotations = [x["angles_deg"]["effector"] for x in observations if x["angles_deg"]["effector"] is not None]
    fk_restored = [x["restoration"] for x in fk if x["restoration"] is not None]
    stages = ("input", "target", "effector", "restore")
    ik_pass = {stage: sum(case[stage + "_ok"] for case in ik) for stage in stages}
    fk_pass = sum(case["target_ok"] for case in fk)
    counts = calibration["counts"]
    require(len(fk) == counts["p0_fk_trials"] and fk_pass == counts["p0_fk_target_success"], "FK total")
    require(len(ik) == counts["p0_ik_trials"], "IK total")
    for stage in stages:
        require(ik_pass[stage] == counts[f"p0_ik_{stage}_success"], stage)
    by_path = [item["bone_id"] for name, item in capture.registry.items() if name.startswith("fk:")]
    spine = {bone["id"]: by_path.count(bone["id"]) for bone in capture.bones
             if bone["name"] in ("cf_j_spine01", "cf_j_spine02", "cf_j_spine03")}
    summary = {
        "verified_capture_files": hashes,
        "fk_trials": len(fk), "fk_pass": fk_pass,
        "fk_restore_snapshots": len(fk_restored),
        "fk_restore_with_controls_pass": sum(x["restore_ok"] and x["controls"] > 0 for x in fk_restored),
        "fk_command_status": dict(Counter(x["status"] for t in fk for x in t["observations"])),
        "fk_controllers": len(by_path), "direct_fk_by_spine_path": spine,
        "ik_trials": len(ik), "ik_trials_pass": ik_pass,
        "ik_observations": len(observations),
        "ik_observations_pass": {stage: sum(x[stage + "_ok"] for x in observations) for stage in stages},
        "ik_rotation_requests": len(rotations), "ik_effector_rotation_pass": sum(a <= 0.5 for a in rotations),
        "ik_effector_position_pass": sum(x["position_u"]["effector"] <= 0.002 for x in observations),
    }
    record = {"capture_session": capture.session, "source": SOURCE.relative_to(ROOT).as_posix(),
              "position_tolerance_u": 0.002, "rotation_tolerance_deg": 0.5,
              "summary": summary, "FK": fk, "IK": ik}
    raw = json.dumps(record, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(mode="w", encoding="utf8", dir=OUT, delete=False) as tmp:
        tmp.write(raw)
    Path(tmp.name).replace(OUT / "residuals.json")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
