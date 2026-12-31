"""Validate the same native shoulder/elbow XML on two height settings and a conflicting elbow."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from check_body import lengths, positions
from check_live import HERE, POSITION_U, angle, check_motion, distance, guide_rotation, one, require
from check_reload import xml_pair


def source_pair():
    directory = HERE / "card"
    source = [json.loads(line) for line in (directory / "observations.jsonl").read_bytes().splitlines()]
    export = one([e for e in source if e["event"] == "snapshot"], "stage", "export")
    request = one(source, "event", "native_request")["request"]
    reply = one(source, "event", "native_received")
    require(request["session"] == export["session"] == reply["session"] and
            request["segments"] == 32 and len(reply["keys"]) == 33, "Missing original solver batch")
    tracks = [one(export["tracks"], "guide", request[name]) for name in ("shoulder", "elbow")]
    xml = xml_pair(directory / "arm-single.xml", tracks)
    return xml["sha256"], request, reply, tracks


def check_rejection(events, snapshots, preflights, arm):
    before, = one(snapshots, "stage", "elbow_before")["tracks"]
    after, = one(snapshots, "stage", "elbow_blocked")["tracks"]
    blocked = one(preflights, "stage", "elbow_blocked")
    retained = one(events, "event", "elbow_retained")
    guide = arm[1]["guide"]
    key, = before["keys"]
    require(before == after and before["guide"] == retained["guide"] == guide and
            before["path"] == arm[1]["path"] and retained["same_instance"] and
            blocked["conflicts"] == [guide] and key["t"] == .5 and
            angle(key["q"], guide_rotation([0, 0, 7]).as_quat()) < .001, "Elbow conflict not preserved")
    poses = [r for r in events if r["event"] == "pose" and r["pass"] == "low"]
    baseline, reset = (one(poses, "stage", name) for name in ("baseline", "elbow_reset"))
    require(reset["tracks"] == 0 and not reset["playing"] and
            all(reset[k] == baseline[k] for k in ("guide", "elbow_guide", "clock", "duration")) and
            distance(reset["wrist"], baseline["wrist"]) <= POSITION_U, "Elbow trial did not reset")
    return {"blocked_guide": guide, "preserved_key_time_s": key["t"], "same_instance": True,
            "added_tracks": 0, "reset_frame": reset["frame"]}


def drift(before, after):
    require(all(a["input"] == b["input"] for a, b in zip(before["joints"], after["joints"], strict=True))
            and before["height_scale"] == after["height_scale"], "Shape or Guide not restored")
    error = float(np.max(np.linalg.norm(positions(before) - positions(after), axis=1)))
    require(error <= POSITION_U, "Arm not restored")
    return error


def audit(path):
    data = path.read_bytes()
    events = [json.loads(line) for line in data.splitlines()]

    def select(name):
        return [e for e in events if e["event"] == name]

    session = one(events, "event", "start")["session"]
    scene, cleanup = (one(events, "event", name) for name in ("scene", "cleanup"))
    require(events[0]["event"] == "build" and events[0].get("task") == "rebind" and
            events[-1]["event"] == "complete" and
            all(e["session"] == session for e in events[1:]) and cleanup["empty"] and
            all(scene[k] == cleanup[k] for k in ("objects", "tracks", "clock", "duration", "playing")),
            "Incomplete capture or cleanup")
    xml_hash, request, reply, reference = source_pair()
    require(events[0]["sha256"].get("arm-single.xml") == xml_hash, "Unexpected XML input")
    shape = select("body_shape")
    require([(r["stage"], r["pose"]) for r in shape] == [
        ("base", "neutral"), ("low", "neutral"), ("low", "reset"),
        ("high", "neutral"), ("high", "reset"), ("restored", "neutral")], "Missing shape controls")
    base, restored = shape[0], shape[-1]
    arm = base["joints"]
    guides = [b["guide"] for b in arm[:2]]
    require([t["path"] for t in reference] == [b["path"] for b in arm[:2]] and
            guides[0] != guides[1], "Wrong XML destination")
    for row in shape:
        value = {"low": .2, "high": .8}.get(row["stage"], base["original"])
        require(row["shape_index"] == 0 and row["shape_label"] == "身長" and
                row["requested"] == row["readback"] and abs(row["readback"] - value) < 1e-6 and
                row["active_fk"] == [1] and row["fk"] and not row["ik"] and
                all(row[k] == base[k] for k in ("actor", "root_world", "original")) and
                all(a[k] == b[k] for a, b in zip(row["joints"], arm, strict=True)
                    for k in ("guide", "path", "input")), "Shape, root or binding changed")
    snapshots, preflights = select("snapshot"), select("preflight")
    require(len(preflights) == 3 and all(p["actor"] == base["actor"] and
            sorted(p["guides"]) == sorted(guides) for p in preflights), "Incomplete pair preflight")
    rejection = check_rejection(events, snapshots, preflights, arm)
    stages = {}
    displacements = {}
    _, low_chain, high_chain = select("chain")
    for label, chain in (("low", low_chain), ("high", high_chain)):
        neutral, reset = [r for r in shape if r["stage"] == label]
        snapshot = one(snapshots, "stage", label)
        tracks = [one(snapshot["tracks"], "guide", g) for g in guides]
        require(not one(preflights, "stage", label)["conflicts"] and len(snapshot["tracks"]) == 2 and
                snapshot["selected"] == base["actor"] and snapshot["duration"] == scene["duration"] and
                all(t["actor"] == base["actor"] and t["enabled"] and
                    all(t[k] == original[k] for k in ("owner", "model", "path", "keys"))
                    for t, original in zip(tracks, reference)), "XML pair or destination changed")
        poses = [p for p in select("pose") if p["pass"] == label]
        require(chain["frame"] == neutral["frame"] and chain["parent"] == neutral["parent_world"] and
                all(p["actor"] == base["actor"] for p in poses), "Wrong body for playback")
        bound = dict(request, shoulder=guides[0], elbow=guides[1])
        motion = check_motion(poses, chain, tracks, (bound, reply), scene)
        # Solver latency and rejection belong to the original export session.
        del motion["exchange_us"], motion["rejected_batch"]
        shoulder = positions(neutral)[0]
        drift_u = max(distance(np.asarray(p["world"])[:3, 3], shoulder) for p in poses)
        require(drift_u <= POSITION_U, "Shoulder moved off its pivot")
        seeks = [p for p in poses if p["stage"] == "arm_seek"]
        displacements[label] = np.asarray([r["wrist"] for r in seeks]) - positions(neutral)[2]
        stages[label] = {"height": neutral["readback"], "height_scale": neutral["height_scale"],
                         "lengths": lengths(neutral), "max_shoulder_drift_u": drift_u,
                         "max_arm_reset_u": drift(neutral, reset), "motion": motion}
    differences = np.linalg.norm(displacements["high"] - displacements["low"], axis=1)
    peak = int(np.argmax(differences))
    return {"session": session, "sha256": hashlib.sha256(data).hexdigest(), "xml_sha256": xml_hash,
            "source_session": request["session"], "actor": base["actor"], "guides": guides,
            "elbow_conflict": rejection, "stages": stages,
            "max_wrist_delta_difference_u": float(differences[peak]), "peak_time_s": peak / 32,
            "max_restoration_drift_u": drift(base, restored), "cleanup": cleanup["empty"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    print(json.dumps(audit(parser.parse_args().observations), indent=2, allow_nan=False))
