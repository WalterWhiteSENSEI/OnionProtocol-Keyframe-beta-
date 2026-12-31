"""Compare native height changes and the same right arm FK input in one Studio session."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from check_live import ANGLE_DEG, POSITION_U, angle, distance, guide_rotation, one, require

NAMES = ["cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R"]
OFFSETS = np.array([[8, -7, 12], [0, 0, 16]])
POSES = ("neutral", "fk", "reset")


def positions(row):
    return np.array([j["world_position"] for j in row["joints"]])


def lengths(row):
    shoulder, elbow, wrist = positions(row)
    measured = {"upper_u": distance(shoulder, elbow), "lower_u": distance(elbow, wrist),
                "span_u": distance(shoulder, wrist)}
    for field, value in measured.items():
        require(value > 0 and abs(row[field] - value) < 1e-6, "Wrong segment length " + field)
    return measured


def predict(neutral, row):
    """Hold the neutral translations, scales and parent fixed. Drive only the two local rotations."""
    world = np.asarray(neutral["parent_world"])
    errors = []
    angles = []
    for index, (rest, observed) in enumerate(zip(neutral["joints"], row["joints"], strict=True)):
        if index < 2:
            command = np.asarray(rest["input"])
            if row["pose"] == "fk":
                command = command + OFFSETS[index]
            rotation = guide_rotation(command)
            require(angle(rotation.as_quat(), guide_rotation(observed["input"]).as_quat()) < .001,
                    "FK command readback mismatch")
        else:
            rotation = Rotation.from_quat(rest["local_rotation"])
            require(rest["input"] == observed["input"], "Wrist input changed")
        angles.append(angle(rotation.as_quat(), observed["local_rotation"]))
        local = np.eye(4)
        local[:3, :3] = rotation.as_matrix() @ np.diag(rest["local_scale"])
        local[:3, 3] = rest["local_position"]
        world = world @ local
        require(np.allclose(np.asarray(observed["world_matrix"])[:3, 3], observed["world_position"],
                            rtol=0, atol=1e-6), "World matrix and joint point disagree")
        errors.append(distance(world[:3, 3], observed["world_position"]))
    require(max(angles) <= ANGLE_DEG and max(errors) <= POSITION_U, "FK prediction outside tolerance")
    return {"pose": row["pose"], "max_angle_deg": max(angles), "max_joint_error_u": max(errors),
            "wrist_error_u": errors[-1]}


def compare_stage(rows, default):
    neutral, fk, reset = rows
    baseline, posed, _ = default
    errors = [predict(neutral, row) for row in rows]
    reset_error = float(np.max(np.linalg.norm(positions(reset) - positions(neutral), axis=1)))
    require(reset_error <= POSITION_U and all(a["input"] == b["input"]
            for a, b in zip(neutral["joints"], reset["joints"], strict=True)), "FK reset failed")
    wrist_move = positions(fk)[2] - positions(neutral)[2]
    default_move = positions(posed)[2] - positions(baseline)[2]
    local = [float(np.linalg.norm(j["local_position"])) for j in neutral["joints"][1:]]
    return {
        "frames": [r["frame"] for r in rows], "height": neutral["readback"],
        "height_category": neutral["height_category"], "height_scale": neutral["height_scale"],
        "local_offset_norms": local, "lengths": {r["pose"]: lengths(r) for r in rows},
        "wrist_delta_u": wrist_move.tolist(),
        "default_wrist_delta_error_u": distance(wrist_move, default_move),
        "fk_check": errors, "max_reset_drift_u": reset_error,
    }


def audit(path):
    data = path.read_bytes()
    events = [json.loads(line) for line in data.splitlines()]
    session = one(events, "event", "start")["session"]
    require(events[0]["event"] == "build" and events[-1]["event"] == "complete" and
            all(r["session"] == session for r in events[1:]), "Incomplete or mixed capture")
    scene, cleanup = (one(events, "event", name) for name in ("scene", "cleanup"))
    require(cleanup["empty"] and all(scene[k] == cleanup[k] for k in
            ("objects", "tracks", "clock", "duration", "playing")), "Scene cleanup failed")
    require(one(events, "event", "preset")["name"] == "ill_Default_Female", "Wrong preset")
    rows = [r for r in events if r["event"] == "body_shape"]
    require(len(rows) == 12, "Expected four height stages with three poses each")
    first = rows[0]
    binding = next(r for r in events if r["event"] == "binding")
    arm = first["joints"]
    require([j["native_name"] for j in arm] == NAMES and len({j["guide"] for j in arm}) == 3 and
            binding["path"] == arm[0]["path"] and binding["guide"] == arm[0]["guide"] and
            arm[1]["path"] == arm[0]["path"] + "/" + NAMES[1] and
            arm[2]["path"] == arm[1]["path"] + "/" + NAMES[2] and
            all(j["mask"] & 1 for j in arm[:2]), "Wrong arm chain")
    initial = first["original"]
    heights = {"base": initial, "low": .2, "high": .8, "restored": initial}
    require([(r["stage"], r["pose"]) for r in rows] == [(s, p) for s in heights for p in POSES]
            and np.all(np.diff([r["frame"] for r in rows]) > 0), "Missing or unordered poses")
    for row in rows:
        require(row["shape_index"] == 0 and row["shape_label"] == "身長" and
                row["original"] == initial and row["requested"] == row["readback"] and
                abs(row["readback"] - heights[row["stage"]]) < 1e-6, "Height mismatch")
        require(row["actor"] == binding["actor"] and row["active_fk"] == [1] and
                row["fk"] and not row["ik"] and row["root_world"] == first["root_world"],
                "Actor, mode or root changed")
        for joint, base in zip(row["joints"], arm, strict=True):
            require(all(joint[key] == base[key] for key in ("guide", "native_name", "path", "mask")),
                    "Joint binding changed")
            if row["pose"] != "fk":
                require(base["input"] == joint["input"], "Neutral Guide input changed")
    cases = {s: [r for r in rows if r["stage"] == s] for s in heights}
    results = {s: compare_stage(group, cases["base"]) for s, group in cases.items()}
    restore = max(distance(a["world_position"], b["world_position"])
                  for old, new in zip(cases["base"], cases["restored"], strict=True)
                  for a, b in zip(old["joints"], new["joints"], strict=True))
    require(restore <= POSITION_U and results["base"]["height_scale"] == results["restored"]["height_scale"],
            "Initial shape not restored")
    delta = {k: results["high"]["lengths"]["neutral"][k] - results["low"]["lengths"]["neutral"][k]
             for k in ("upper_u", "lower_u", "span_u")}
    return {"session": session, "sha256": hashlib.sha256(data).hexdigest(),
            "actor": first["actor"], "guides": [j["guide"] for j in arm],
            "shape_index": 0, "shape_label": first["shape_label"], "root_unchanged": True,
            "fk_offsets_deg": OFFSETS.tolist(), "stages": results, "high_minus_low_u": delta,
            "max_restoration_drift_u": restore, "cleanup": cleanup["empty"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    print(json.dumps(audit(parser.parse_args().observations), indent=2, allow_nan=False))
