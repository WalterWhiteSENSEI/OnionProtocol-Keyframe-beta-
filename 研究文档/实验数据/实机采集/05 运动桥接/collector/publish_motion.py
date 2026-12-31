"""Verify the evidence already written by the runtime and package the observed status."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
from scipy.spatial.transform import Rotation

parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("archive", type=Path)
parser.add_argument("--project", type=Path, default=Path(r"D:\Code\KKAI"))
args = parser.parse_args()
root = args.root
sys.path.insert(0, str(args.project / "src/python"))
sys.path.insert(0, str(args.project / "GameDate/step1/collector"))
from kkai.game_master import MasterCapture, sha
from kkai.game_control import unity_euler
from validate_capture import validate


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(name, data):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


capture = MasterCapture(root / "capture")
verified_files = capture.verify_hashes()
runtime_frame = capture.frame("motion_baseline")
raw_validation = validate(capture.directory)
relative_session = capture.directory.relative_to(root).as_posix()
canonical_ref = relative_session + "/snapshots/motion_baseline.json"
assert len(raw_validation) == 1 and raw_validation[0]["snapshot_id"] == "motion_baseline"
assert runtime_frame["modes"]["studio_enable_fk"] and runtime_frame["modes"]["fk_component_enabled"]
assert not runtime_frame["modes"]["studio_enable_ik"] and not runtime_frame["modes"]["final_ik_component_enabled"]
source = read(root / "inventory/installed.json")
runtime = read(root / "inventory/runtime.json")
models = read(root / "inventory/timeline_live_models.json")
exe_process = runtime["process_id"]
assert models["session"] == capture.session
live = {r["guid"]: r for r in runtime["plugins"]}
joined = []
for plugin in source["plugins"]:
    declared = plugin["bepinex"]
    matched = [live[x["guid"]] for x in declared if x["guid"] in live]
    joined.append({"installed_relative_path": plugin["path"], "sha256": plugin["sha256"],
                   "declared_guids": [x["guid"] for x in declared], "current_process_plugins": matched,
                   "runtime_instantiated": any(x["instantiated"] for x in matched) if declared else None})
write("inventory/load_comparison.json", {"process_id": exe_process, "unity": runtime["unity"],
                                       "studio": runtime["studio"], "known_installations": joined,
                                       "registered_track_models": len(models["models"])})
ops = capture.operations
registry = capture.registry
fk_groups = Counter(r["group"]["name"] for cid,r in registry.items() if cid.startswith("fk:"))
finger_names = ("index", "middle", "ring", "little", "thumb")
def named_bone(row):
    return row["bone_id"].rsplit("/", 1)[-1].split("[", 1)[0] if row["bone_id"] else None
finger_trials = [row for row in ops if any(row["name"].startswith("cf_j_" + n) for n in finger_names)]
assert len(finger_trials) == 30 and all(x["target_success"] for x in finger_trials)
assert {row["stable_path"] for row in ops if row["target_success"]} == capture.verified
cosmetic = [r for cid, r in registry.items() if cid.startswith("fk:") and r["group"]["name"] in {"Skirt", "Hair", "Breast"}]
assert not set(r["bone_id"] for r in cosmetic) & capture.verified
earlier_root = root / "evidence/attempt-02/capture"
earlier = MasterCapture(earlier_root)
earlier_files = earlier.verify_hashes()
skirt_trials = [r for r in earlier.operations if earlier.registry[r["controller_id"]]["group"]["name"] == "Skirt"]
write("anatomy/fk_response_index.json", {"session": capture.session,
    "baseline": canonical_ref, "operation_log": relative_session + "/operations.json",
    "verified_paths": sorted(capture.verified), "verified_finger_count": len(finger_trials),
    "fk_counts_by_native_group": dict(fk_groups),
    "secondary_groups": [{"controller_id": r["id"], "stable_path": r["bone_id"],
                          "bone_name": named_bone(r), "group": r["group"], "enabled_at_body_baseline": r["enabled"]}
                         for r in cosmetic],
    "earlier_session": {"session": earlier.session, "hashes_verified": earlier_files,
        "skirt_path_responses_verified": sum(x["target_success"] for x in skirt_trials),
        "hair_path_responses_verified": sum(earlier.registry[x["controller_id"]]["group"]["name"] == "Hair" and
                                            x["target_success"] for x in earlier.operations),
        "note": "Controller IDs are scoped separately. The prior finished calibration includes secondary-group writes.",
        "operations": earlier.directory.relative_to(root).as_posix() + "/operations.json"},
    "anatomical_joint_limits": None, "unresolved_geometry": ["signed palm normals", "skin tip", "sole contact plane", "J694"]})

raw = read(capture.directory / capture.refs["motion_baseline"])
collider_types = Counter(x["component_type"] for x in read(capture.directory / "colliders.json")["colliders"])
for r in raw["colliders"]:
    assert r["id"] in capture.collider_ids
write("geometry/collider_evidence.json", {"session": capture.session, "baseline": canonical_ref,
    "registry": relative_session + "/colliders.json", "counts": dict(collider_types),
    "runtime_motion_probe": None, "runtime_motion_probe_reason": "No actual replay frames were captured.",
    "metres_per_unity_unit": None, "j694_association": None, "self_collision_observed": None})

candidate = read(root / "generated/game_motion.json")
offline = read(root / "generated/offline_validation.json")
seen = read(root / "execution/candidate_seen.json")
assert candidate["executable"] is False and candidate["rig"]["session"] == seen["session"] == capture.session
assert candidate["rig"]["snapshot_sha256"] == sha(root / canonical_ref)
assert offline["candidate_sha256"] == sha(root / "generated/game_motion.json")
handoff = root / "generated" / seen["file"]
lines = [line.split("\t") for line in handoff.read_text(encoding="utf-8").splitlines()]
assert lines[0][1:5] == [capture.session, "motion_baseline", sha(root / canonical_ref), capture.manifest["anonymous_character"]]
tracks = [x for x in lines if x[0] == "CTRL"]
keys = [x for x in lines if x[0] == "KEY"]
assert len(tracks) == 3 and len(keys) == len(candidate["times_s"])
for row in tracks:
    assert registry[row[1]]["bone_id"] == row[2]
    assert row[2] in capture.verified
    np.testing.assert_allclose(runtime_frame["controls"][row[1]]["parameters"]["rot"], np.array(row[3:], dtype=float), atol=1e-7, rtol=0)
indices = [candidate["rig"]["channels"].index(row[1] + "." + axis) for row in tracks for axis in "xyz"]
np.testing.assert_allclose([float(x[1]) for x in keys], candidate["times_s"], atol=1e-7, rtol=0)
np.testing.assert_allclose(np.array([x[2:] for x in keys], dtype=float), np.array(candidate["parameters"])[:, indices], atol=1e-7, rtol=0)

probe = read(root / "execution/timeline_delegate_witness.json")
assert probe["session"] == capture.session and len(probe["results"]) == 12
assert all(row["before_accepted"] and row["after_accepted"] for row in probe["results"])
rotation_rows = [row for row in probe["results"] if row["model"] == "guideObjectRot"]
angles = []
for row in rotation_rows:
    raw_ref = unity_euler(row["raw_linear_xyz"])
    observed = unity_euler(row["observed_raw_xyz"])
    local = Rotation.from_quat(row["observed_target"]["local_rotation_xyzw"])
    error = float(np.degrees((raw_ref.inv() * observed).magnitude()))
    realized = float(np.degrees((observed.inv() * local).magnitude()))
    angles.append({"fraction": row["factor"], "quaternion_vs_raw_euler_deg": error,
                   "observed_vs_realized_local_deg": realized,
                   "quaternion_model_error_deg": row["quaternion_model_error_deg"]})
feedback = root / "execution/feedback.jsonl"
feedback_rows = sum(bool(x.strip()) for x in feedback.read_text(encoding="utf-8").splitlines()) if feedback.exists() else 0
assert feedback_rows == 0, "New live feedback found. Evaluate it before invoking this partial-result publisher."
first_cleanup = read(root / "evidence/attempt-01/cleanup.json")
config_before = (root / "evidence/runtime-editor-before.sha256").read_text(encoding="utf-8-sig").strip().lower()
config_after = (root / "evidence/runtime-editor-after.sha256").read_text(encoding="utf-8-sig").strip().lower()
write("execution/validation.json", {"session": capture.session, "raw": raw_validation, "hashes_verified": verified_files,
    "body_fk_verified": len(capture.verified), "motions": {"offline_keyframes": len(keys), "live_feedback_frames": feedback_rows,
        "offline_wrist_goal_error_u": offline["stats"]["max_wrist_path_error_u"], "live_wrist_goal_error_u": None,
        "live_timing_error_s": None, "live_parameter_error_deg": None, "candidate_received_frame": seen["frame_index"]},
    "timeline_delegate_witness": {"cases": len(probe["results"]), "rotation": angles, "restore_inputs": probe["input_restore"]},
    "cleanup": {"runtime_editor_hash_matched": config_before == config_after,
        "first_attempt_copy_removed": first_cleanup["test_copy_removed"], "first_attempt_keys_restored": first_cleanup["object_keys_restored"],
        "last_attempt_cleanup_observed": (root / "execution/cleanup.json").is_file(), "process_exited": True,
        "scene_or_card_save_called": False}})

statuses = [
    ("P0.1", "done", ["inventory/load_comparison.json", "inventory/timeline_live_models.json", "api/README.md"],
     "Installed binaries and live registered models reconciled. Native clock and persistence are evidenced by IL."),
    ("P0.2.baseline", "done", [canonical_ref, "execution/validation.json"],
     "Pure FK baseline, full affine state and MasterCapture.verify_hashes passed."),
    ("P0.2.offline_candidate", "done", ["generated/game_motion.json", "generated/offline_validation.json"],
     "Fresh same-session solver output, explicitly offline-only."),
    ("P0.2.live_replay", "blocked", ["execution/candidate_seen.json", "evidence/runtime-exit-last-matching-lines.txt"],
     "Studio terminated after observing the candidate and before preflight snapshot or feedback. Cause is unresolved."),
    ("P0.3.A_B_G_H", "partial", ["execution/timeline_delegate_witness.json"],
     "Detached real delegates sampled. Registered tracks, native real-time clock and all timeline endpoints remain unmeasured."),
    ("P0.3.C_D_E_F_I_J_K_M", "blocked", ["api/README.md", "execution/candidate_seen.json"],
     "No completed registered-track playback. Actual frame timing, key conflicts, IK coverage and pause/seek were not measured."),
    ("P0.3.L", "blocked", ["api/README.md"],
     "Scene persistence independently scoped to a separate authorized test scene. No scene was saved or loaded by this collector."),
    ("P1.fk", "partial", ["anatomy/fk_response_index.json"],
     "54 body and finger controls verified. Skirt/Hair tracked separately. This run did not verify affected descendant matrices at each signed input."),
    ("P1.geometry", "partial", ["geometry/collider_evidence.json"],
     "Baseline collider matrices and registrations collected. Need motion evidence for deforming geometry and signed surface landmarks."),
    ("P2", "blocked", ["execution/validation.json"], "No real replay feedback available for a motion dataset."),
]
write("task_status.json", [{"task_id": k, "status": s, "evidence": v, "reason": why} for k,s,v,why in statuses])
assert all((root / file).is_file() for _,_, files,_ in statuses for file in files)
assert config_before == config_after

keep = [p for p in root.rglob("*") if p.is_file() and
        not {".staging","__pycache__"}.intersection(p.relative_to(root).parts) and p != root / "manifest.json"]
keep.sort()
entries = [{"path": p.relative_to(root).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)} for p in keep]
write("manifest.json", {"schema": "kkai.motion_bridge_master.v1", "status": "partial",
    "session": capture.session, "game": "Koikatu CharaStudio", "unity": runtime["unity"], "studio": runtime["studio"],
    "runtime_pid": exe_process, "capture_ingest": "capture/manifest.json",
    "task_status": "task_status.json", "files": entries})
if args.archive.exists():
    raise FileExistsError(args.archive)
pending = root / ".staging/pack.tmp"
with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for path in keep + [root / "manifest.json"]:
        z.write(path, root.name + "/" + path.relative_to(root).as_posix())
with zipfile.ZipFile(pending) as z:
    assert len(z.namelist()) == len(entries) + 1 and z.testzip() is None
    for row in entries:
        assert hashlib.sha256(z.read(root.name + "/" + row["path"])).hexdigest() == row["sha256"]
pending.replace(args.archive)
print(json.dumps({"archive_bytes": args.archive.stat().st_size, "archive_sha256": sha(args.archive),
                  "timeline_rotation_difference_deg": angles, "tracks": len(models["models"]),
                  "files_verified": len(entries), "live_feedback": feedback_rows}, ensure_ascii=False))
