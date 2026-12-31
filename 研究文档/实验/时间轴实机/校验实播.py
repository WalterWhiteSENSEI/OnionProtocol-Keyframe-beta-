"""Recompute the Studio probe from its raw observations using NumPy and SciPy."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "研究脚本/算法库"))
sys.path.insert(0, str(HERE.parent / "相机投影"))
from kkai.timeline_native import guide_rotation
from 复算投影 import aggregate, project

POSITION_U = 0.002
ANGLE_DEG = 0.5


def require(ok, why):
    if not ok:
        raise ValueError(why)


def angle(a, b):
    return float(np.degrees((Rotation.from_quat(a).inv() * Rotation.from_quat(b)).magnitude()))


def distance(a, b):
    return float(np.linalg.norm(np.subtract(a, b)))


def one(rows, key, value):
    result, = [r for r in rows if r[key] == value]
    return result


def interpolator(row, times, angles):
    keys = row["keys"]
    require([k["t"] for k in keys] == list(times), "Different key times")
    curve = [[0, 0, 0, 1], [1, 1, 1, 0]]
    spatial = np.shape(angles)[-1] == 4
    ease = [[0, 0, 0, 0], [1, 1, 0, 0]]
    require(all(k["curve"] == (ease if spatial and i == 0 else curve)
                for i, k in enumerate(keys)), "Unexpected key curve")
    q = np.array([k["q"] for k in keys])
    require(np.allclose(np.linalg.norm(q, axis=1), 1, atol=1e-6, rtol=0), "Invalid key rotation")
    reference = Rotation.from_quat(angles) if spatial else guide_rotation(angles)
    difference = (reference.inv() * Rotation.from_quat(q)).magnitude()
    require(np.degrees(difference.max()) < .001, "Unexpected registered value")
    return Slerp(times, Rotation.from_quat(q))


def check_motion(poses, chain, tracks, batch=None, original_scene=None):
    dual = batch is not None
    spatial = dual and "pole" in batch[0]
    nodes = chain["nodes"]
    require([n["name"] for n in nodes] == ["cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R"],
            "Unexpected chain")
    parent = np.asarray(chain["parent"])
    rest = np.asarray([n["local"] for n in nodes])
    neutral = one(poses, "stage", "baseline")
    if dual:
        request, response = batch
        values = np.array(response["keys"])
        times = np.linspace(0, 1, request["segments"] + 1)
        require(np.array_equal(times, values[:, 0]), "Timing grid differs")
        require([r["guide"] for r in tracks] == [request["shoulder"], request["elbow"]], "Wrong guide")
        require(response["rejection"] == "UNREACHABLE_OR_OUT_OF_RANGE", "Partial batch acceptance")
        require(np.allclose(rest[1:, :3, 3], [request["upper"], request["lower"]], rtol=0, atol=1e-8),
                "Solver limb offsets differ from capture")
        inputs = (np.split(values[:, 1:], 2, axis=1) if spatial else
                  [values[:, j + 1, None] * [0, 0, 1] for j in range(2)])
        rotation = [interpolator(row, times, v) for row, v in zip(tracks, inputs)]
        prefix = "arm_"
        expected_seeks = list(times)
    else:
        rotation = [interpolator(tracks[0], [0, .5], [[0, 0, 0], [8, -7, 12]])]
        prefix = ""
        expected_seeks = [0, .125, .25, .375, .5, .25, 0]

    seek = [p for p in poses if p["stage"] == prefix + "seek"]
    play = [p for p in poses if p["stage"] == prefix + "play"]
    require([p["requested"] for p in seek] == expected_seeks and
            all(p["clock"] == p["requested"] and not p["playing"] for p in seek), "Seek mismatch")
    require(len(play) > 2 and all(p["playing"] for p in play), "Insufficient playback")
    require(all(p["tracks"] == len(rotation) for p in seek + play), "Missing native track")
    times = np.array([p["clock"] for p in play])
    frames = np.array([p["frame"] for p in play])
    duration = play[0]["duration"]
    wraps = int(np.count_nonzero(np.diff(times) < 0))
    require(wraps == (0 if dual else 1), "Unexpected wraps")
    require(np.all(np.diff(frames) == 1), "Missed a playback frame")
    require(all(r["duration"] == duration for r in seek + play) and
            duration == (1.25 if dual else .75), "Unexpected clip duration")
    start = one(poses, "stage", "arm_start") if dual else seek[-1]
    require(frames[0] == start["frame"] + 1, "First playback frame missing")
    elapsed = np.array([p["time"] - start["time"] for p in play])
    clock_error = (times - elapsed + duration / 2) % duration - duration / 2
    require(np.max(np.abs(clock_error)) < .0001, "Timeline clock drift")
    if dual:
        require(times[-1] >= 1, "Incomplete arm movement")
    else:
        pause, paused = [one(poses, "stage", s) for s in ("pause", "paused")]
        require(pause["frame"] == frames[-1] and not pause["playing"] and not paused["playing"] and
                paused["frame"] > pause["frame"] and
                pause["clock"] == paused["clock"] and pause["wrist"] == paused["wrist"], "Pause drift")
        stopped = one(poses, "stage", "stop")
        require(stopped["clock"] == 0 and not stopped["playing"] and
                distance(stopped["wrist"], neutral["wrist"]) < POSITION_U, "Stop failed")
    restored = one(poses, "stage", prefix + "restored")
    if dual:
        require(restored["frame"] == frames[-1] + 1, "Last playback frame missing")
    original = original_scene if original_scene is not None else neutral
    require(restored["tracks"] == 0 and not restored["playing"] and
            restored["clock"] == original["clock"] and restored["duration"] == original["duration"] and
            restored["guide"] == neutral["guide"] and distance(restored["wrist"], neutral["wrist"]) < POSITION_U,
            "Track, wrist or clock restoration failed")

    def compare(row):
        # Reconstruct the whole chain from the same session, independently of Studio readback.
        require(distance(np.array(row["wrist_matrix"])[:3, 3], row["wrist"]) < 1e-6,
                "Recorded wrist matrix and position differ")
        local = rest.copy()
        errors = []
        for joint, slerp in enumerate(rotation):
            t = np.clip(row["clock"], slerp.times[0], slerp.times[-1])
            if spatial and t < slerp.times[1]:
                u = t / slerp.times[1]
                t = slerp.times[1] * u * u * (3 - 2 * u)
            expected = slerp(float(t))
            key = "elbow_" if joint else ""
            guide = guide_rotation(row[key + "guide"])
            final = Rotation.from_quat(row[key + "local"])
            errors.extend([np.degrees((expected.inv() * actual).magnitude()) for actual in (guide, final)])
            local[joint, :3, :3] = expected.as_matrix() * nodes[joint]["scale"]
        upper = parent @ local[0]
        forearm = upper @ local[1]
        wrist = (forearm @ local[2])[:3, 3]
        result = {"angle_deg": float(max(errors)), "fk_u": distance(wrist, row["wrist"])}
        if dual:
            phase = min(row["clock"], 1.0)
            weight = (1 - np.cos(2 * np.pi * phase)) / 2
            delta = (np.asarray(request["delta"]) if spatial else np.r_[request["delta"], 0]) * weight
            target = np.asarray(neutral["wrist"]) + parent[:3, :3] @ delta
            result["elbow_fk_u"] = distance(forearm[:3, 3], row["elbow_position"])
            result["goal_u"] = distance(target, row["wrist"])
        return result

    def summarize(rows):
        samples = [compare(p) for p in rows]
        maxima = {name: max(v[name] for v in samples) for name in samples[0]}
        require(all(v <= (ANGLE_DEG if k == "angle_deg" else POSITION_U) for k, v in maxima.items()),
                "Over tolerance: " + str(maxima))
        worst = "goal_u" if dual else "fk_u"
        peak = np.argmax([v[worst] for v in samples])
        return {"count": len(rows), "max": maxima, "peak_frame": rows[peak]["frame"],
                "peak_clock": rows[peak]["clock"]}

    result = {"seek": summarize(seek), "play": summarize(play), "wraps": wraps,
              "first_frame": int(frames[0]), "last_frame": int(frames[-1]),
              "clock_max_error_s": float(np.max(np.abs(clock_error))),
              "wrist_restored_u": distance(restored["wrist"], neutral["wrist"])}
    if dual:
        elbow_delta = distance(restored["elbow_guide"], [0, 0, 0])
        require(elbow_delta <= 1e-6, "Elbow not restored")
        result.update(elbow_restored_deg=elbow_delta, exchange_us=response["exchange_us"] or None,
                      keys_per_track=len(expected_seeks), rejected_batch=response["rejection"])
    return result


def check_camera(rows):
    fixed, zoom, back, shift, final = rows
    require([r["snapshot_id"] for r in rows] ==
            ["fixed", "zoom", "zoom_restore", "translate", "translate_restore"], "Camera observations missing")
    require(zoom["fov_deg"] == fixed["fov_deg"] + 5 and zoom["position"] == fixed["position"] and
            shift["fov_deg"] == fixed["fov_deg"] and
            distance(np.subtract(shift["position"], fixed["position"]), [.1, 0, 0]) < 1e-5,
            "Expected separate FOV and position experiments")
    for r in rows:
        require(r["rotation"] == fixed["rotation"] and len(r["bones"]) == 12, "Camera direction changed")
        require([(b["native_bone_name"], b["world_position"]) for b in r["bones"]] ==
                [(b["native_bone_name"], b["world_position"]) for b in fixed["bones"]], "Subject moved")
    require(all(r[k] == fixed[k] for r in (back, final) for k in ("projection", "world_to_camera", "bones")),
            "Camera restoration failed")
    points = [project(r, b)[0] for r in rows for b in r["bones"]]
    stats = aggregate(points)
    groups = {}
    for r in rows:
        key = r["snapshot_id"]
        metrics = aggregate([p for p in points if p["snapshot_id"] == key])
        groups[key] = {k: float(metrics[k]) for k in ("median_px", "p95_px", "max_px")}
        groups[key]["outside"] = int(metrics["outside_xy"])
    return {"points": len(points), "by_stage": groups,
            "median_px": float(stats["median_px"]), "p95_px": float(stats["p95_px"]),
            "max_px": float(stats["max_px"]), "restored": True, "behind": stats["behind"],
            "outside": stats["outside_xy"], "fov_deg": [r["fov_deg"] for r in rows],
            "wrist_px": [one(r["bones"], "native_bone_name", "cf_j_hand_R")["pixel_xy_depth"][:2] for r in rows]}


def bend_geometry(row):
    shoulder = np.asarray(row["left_shoulder"])
    axis = np.subtract(row["left_wrist"], shoulder)
    axis /= np.linalg.norm(axis)

    def transverse(point):
        direction = np.subtract(point, shoulder)
        return direction - axis * (direction @ axis)

    guide = transverse(row["guide"]["p"])
    actual = transverse(row["effector"]["p"])
    rg = float(np.linalg.norm(guide))
    ra = float(np.linalg.norm(actual))
    separation = None
    if min(rg, ra) > 1e-6:
        separation = float(np.degrees(np.arctan2(np.linalg.norm(np.cross(guide, actual)), guide @ actual)))
    return {"guide_radius_u": rg, "elbow_radius_u": ra, "direction_error_deg": separation,
            "wrist_gap_u": distance(row["left_wrist"], row["left_wrist_target"]),
            "wrist_guide_gap_u": distance(row["left_wrist_target"], row["left_wrist_guide"])}


def check_ik(rows):
    results = {}
    for name in ("leg_x", "leg_y", "leg_z", "arm_0", "arm_-1", "arm_1"):
        group = [r for r in rows if r["case"] == name]
        before, *samples, restored = group
        require(before["stage"] == "before" and restored["stage"] == "restore" and
                all(s["stage"] == "sample" for s in samples), "Incomplete IK samples")
        last = samples[-1]
        leg = name.startswith("leg")
        delays = [s["frame"] - before["frame"] for s in samples]
        require(delays in ([1, 15, 45], [1, 15, 45, 90]) and restored["frame"] - last["frame"] == 30,
                "IK sample or restoration frame missing")
        require(before["key"] == last["key"] == restored["key"] and
                before["raw_pos"] == restored["raw_pos"] and before["raw_rot"] == restored["raw_rot"],
                "IK input restore failed")
        for field in ("guide", "solver", "effector"):
            require(distance(before[field]["p"], restored[field]["p"]) < POSITION_U and
                    angle(before[field]["q"], restored[field]["q"]) < ANGLE_DEG, "IK restore failed")
        pos = {k: distance(last[k]["p"], last["requested_pos"]) for k in ("guide", "solver", "effector")}
        rot = {k: angle(last[k]["q"], last["requested_q"]) for k in pos} if leg else None
        actual = np.subtract(last["effector"]["p"], before["effector"]["p"])
        desired = np.subtract(last["requested_pos"], before["guide"]["p"])
        result = {"frame": last["frame"], "wait_frames": last["frame"] - before["frame"],
                  "position_u": pos, "angle_deg": rot,
                  "effector_met": pos["effector"] <= POSITION_U and (not leg or rot["effector"] <= ANGLE_DEG),
                  "initial_gap_u": distance(before["effector"]["p"], before["guide"]["p"]),
                  "delta_residual_u": distance(actual, desired), "restored": True}
        if leg:
            def delta(a, b):
                return (Rotation.from_quat(a) * Rotation.from_quat(b).inv()).as_quat()
            result["initial_angle_deg"] = angle(before["guide"]["q"], before["effector"]["q"])
            result["delta_angle_deg"] = angle(delta(last["effector"]["q"], before["effector"]["q"]),
                                              delta(last["requested_q"], before["guide"]["q"]))
        if not leg and "left_wrist" in last:
            result["transverse"] = bend_geometry(last)
            result["wrist_delta_u"] = distance(last["left_wrist"], before["left_wrist"])
            result["wrist_target_delta_u"] = distance(last["left_wrist_target"], before["left_wrist_target"])
        results[name] = result
    return results


def audit(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    def select(event):
        return [r for r in rows if r["event"] == event]
    session = one(rows, "event", "start")["session"]
    require(rows[-1]["event"] == "complete" and all(r["session"] == session for r in rows[1:]),
            "Incomplete or mixed session")
    scene = one(rows, "event", "scene")
    cleanup = one(rows, "event", "cleanup")
    require(cleanup["empty"] and all(scene[k] == cleanup[k] for k in
            ("objects", "tracks", "playing", "duration", "clock")), "Scene cleanup failed")
    binding = one(rows, "event", "binding")
    require(binding["active_fk"] == [1] and binding["mask"] == 9 and binding["bone_active"]
            and binding["fk"] and binding["fk_component"] and not binding["ik"] and not binding["ik_component"]
            and binding["path"].endswith("/cf_j_arm00_R"), "Wrong FK target")
    mode = one(rows, "event", "ik_mode")
    require(mode["ik"] and mode["solver"] and not mode["fk"] and all(mode["active"]), "Invalid IK mode")
    chain = one(rows, "event", "chain")
    tracks = select("keys")
    registered = select("registered")
    # In the single-track pilot the Guide key is logged only in the registration event.
    require(len(registered) == len(tracks) and registered[0]["guide"] == binding["guide"] and
            all(t.get("guide", r["guide"]) == r["guide"] for t, r in zip(tracks, registered)) and
            all(r["actor"] == binding["actor"] and r["model"] == "guideObjectRot" and
                r["owner"] == "Timeline" for r in select("registered")), "Wrong model")
    result = {"session": session, "sha256": hashlib.sha256(data).hexdigest(),
              "single": check_motion(select("pose"), chain, tracks[:1]), "cleanup": cleanup["empty"],
              "camera": check_camera(select("camera")), "ik": check_ik(select("ik")),
              "spine03": [binding["spine03_nodes"], binding["spine03_fk"]]}
    native = bool({"arm.cpp", "手臂逆解.cpp"}.intersection(rows[0]["sha256"]))
    require(len(tracks) == (3 if native else 1) and len(select("native_request")) == int(native),
            "Expected native arm request and tracks for this build")
    if native:
        req = one(rows, "event", "native_request")
        response = one(rows, "event", "native_received")
        require(len(tracks) == 3 and req["request"]["session"] == session and
                req["request"]["actor"] == binding["actor"] and req["request"]["shoulder"] == binding["guide"],
                "Cross-session handoff")
        result["dual"] = check_motion(select("pose"), chain, tracks[1:], (req["request"], response))
        result["dual"]["request_to_seen_ms"] = (one(rows, "event", "native_seen")["real"] - req["real"]) * 1000
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path, nargs="+")
    files = parser.parse_args().observations
    records = {}
    for path in files:
        name = path.resolve().relative_to(HERE).as_posix() if path.resolve().is_relative_to(HERE) else path.as_posix()
        records[name] = audit(path)
    print(json.dumps(records, indent=2, allow_nan=False))
