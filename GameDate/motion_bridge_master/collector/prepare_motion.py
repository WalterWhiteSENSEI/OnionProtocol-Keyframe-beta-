"""Solve a current runtime baseline and publish a bounded handoff for the waiting coroutine."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

import numpy as np


def prepare(root, project, wait_s):
    sys.path.insert(0, str(project / "src/python"))
    from kkai.game_master import MasterCapture, sha
    from kkai.motion_model import GameRig
    from kkai.motion_timeline import Motion
    from kkai.game_control import B
    sys.path.insert(0, str(project / "scripts"))
    from demo_motion import game_case, write
    capture_root = root / "capture"
    runtime_manifest = capture_root / "manifest.json"
    deadline = time.monotonic() + wait_s
    while not runtime_manifest.is_file() and time.monotonic() < deadline:
        time.sleep(0.5)
    if not runtime_manifest.is_file():
        raise FileNotFoundError("No same-session runtime capture. Historical data are ineligible.")
    capture = MasterCapture(capture_root)
    integrity = capture.verify_hashes()
    frame = capture.frame("motion_baseline")
    rig, _, motion, stats, export, trace, _ = game_case(capture_root, "motion_baseline")
    for key in ("right_shoulder", "right_elbow", "right_wrist"):
        assert rig.control_for_landmark(key) in rig.controls
    assert export["schema"] == "kkai.motion.v1" and export["executable"] is False
    meta = export["rig"]
    assert meta["session"] == capture.session and meta["snapshot"] == "motion_baseline"
    before_file = capture.directory / capture.refs["motion_baseline"]
    assert meta["snapshot_sha256"] == sha(before_file)
    assert meta["channel_units"] == ["deg"] * len(meta["channels"])
    keyframes = Motion(export["times_s"], export["parameters"], [], export["interpolation"])
    assert np.max(np.abs(keyframes.q - rig.initial)) <= 30.00001
    out = root / "generated"
    write(out / "game_motion.json", export)
    write(out / "tool_trace.json", trace)
    write(out / "offline_validation.json", {
        "stats": stats, "integrity_files": integrity, "frame_index": frame["frame_index"],
        "candidate_file": "generated/game_motion.json", "candidate_sha256": sha(out / "game_motion.json"),
        "session": capture.session, "solver_entry_point": "scripts/demo_motion.py:game_case",
        "other_demo_cases_run": False, "basis_kkai_from_unity": B.tolist(),
        "wrist_predictions": [
            {"time_s": float(t), "kkai_u": rig.pose(keyframes.sample(t)).positions["right_wrist"].tolist()}
            for t in keyframes.times
        ],
    })
    controls = meta["controls"]
    requested = [(c["id"], c["bone_id"], c["expected_before"]) for c in controls]
    assert meta["channels"] == [f"{cid}.{axis}" for cid, _, _ in requested for axis in "xyz"]
    format_num = lambda n: format(float(n), ".10g")
    rows = [("MOTION1", capture.session, "motion_baseline", meta["snapshot_sha256"],
             capture.manifest["anonymous_character"], export["interpolation"])]
    allowed = {rig.control_for_landmark(n) for n in ("right_shoulder", "right_elbow", "right_wrist")}
    changed = np.any(np.abs(keyframes.q - rig.initial) > 1e-7, axis=0).reshape(-1, 3).any(axis=1)
    if any(changed[i] and cid not in allowed for i, (cid, _, _) in enumerate(requested)):
        raise ValueError("Unexpected motion outside the authorized shoulder/elbow/wrist set")
    rows.extend(("CTRL", cid, path, *map(format_num, expected))
                for cid, path, expected in requested if cid in allowed)
    indices = [3 * i + axis for i, (cid, _, _) in enumerate(requested) if cid in allowed for axis in range(3)]
    rows.extend(("KEY", format_num(t), *map(format_num, q[indices])) for t, q in zip(keyframes.times, keyframes.q, strict=True))
    pending = out / f".handoff-{capture.session}.tmp"
    final = out / f"handoff-{capture.session}.tsv"
    pending.write_text("\n".join("\t".join(row) for row in rows) + "\n", encoding="utf-8")
    os.replace(pending, final)
    print(json.dumps({"session": capture.session, "integrity_files": integrity,
                      "parameters": len(meta["channels"]), "keyframes": len(keyframes.times),
                      "offline_max_wrist_error_u": stats["max_wrist_path_error_u"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--project", type=Path, default=Path(r"D:\Code\KKAI"))
    parser.add_argument("--wait", type=float, default=0)
    args = parser.parse_args()
    prepare(args.root, args.project, args.wait)
