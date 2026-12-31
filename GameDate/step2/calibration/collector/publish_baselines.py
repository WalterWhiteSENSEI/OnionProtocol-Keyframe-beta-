"""Publish and validate two read-only calibration observations."""
import argparse
import json
import math
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory


NAMES = ("baseline", "baseline_repeat")
DESCRIPTIONS = (
    "Selected character's pose at the start of the read-only observation.",
    "Same Studio object after 45 frames without a control edit.",
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
                    encoding="utf-8")


def index(rows):
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate ID")
    return result


def maximum_position_change(before, after):
    return max((math.dist(before[key]["world_position"], after[key]["world_position"]), key) for key in before)


def publish(session, destination):
    validator = destination.parent / "step1" / "collector" / "validate_capture.py"
    validate = runpy.run_path(str(validator))["validate"]
    if (session / "ready").read_text(encoding="utf-8").strip() != session.name:
        raise ValueError("Staged capture has no completion marker")
    source = [session / name for name in NAMES]
    for directory in source:
        validate(directory)

    manifests = [read(directory / "manifest.json") for directory in source]
    skeletons = [read(directory / "skeleton.json") for directory in source]
    colliders = [read(directory / "colliders.json") for directory in source]
    frames = [read(directory / "snapshots/initial.json") for directory in source]
    observations = [read(directory / "observation.json") for directory in source]
    if skeletons[0] != skeletons[1] or index(colliders[0]["colliders"]).keys() != index(colliders[1]["colliders"]).keys():
        raise ValueError("Hierarchy or collider IDs changed across the observed frames")
    for field in ("session_id", "studio_process_id", "character_top_instance_id"):
        if observations[0][field] != observations[1][field]:
            raise ValueError(f"Capture identity changed: {field}")
    for name, frame, observed in zip(NAMES, frames, observations, strict=True):
        if (observed["session_id"] != session.name or observed["snapshot_id"] != name
                or frame["frame_index"] != observed["frame_index"]):
            raise ValueError(f"Incomplete frame-matched observation: {name}")
    if frames[1]["frame_index"] - frames[0]["frame_index"] != 45:
        raise ValueError("Unexpected baseline frame interval")

    first_bones, last_bones = (index(frame["bones"]) for frame in frames)
    drift, drift_id = maximum_position_change(first_bones, last_bones)
    root_id, = (key for key in first_bones if key.rsplit("/", 1)[-1].startswith("@character["))
    root_shift = math.dist(first_bones[root_id]["world_position"], last_bones[root_id]["world_position"])
    guides = [observed.get("root_guide") for observed in observations]
    raw_fields = ("position_raw", "rotation_raw", "scale_raw")
    inputs = [{field: guide[field] for field in raw_fields} if guide else None for guide in guides]
    if inputs[0] != inputs[1] or root_shift > 1e-6 or frames[0]["kinematic_modes"] != frames[1]["kinematic_modes"]:
        raise ValueError("Measured root state or kinematic modes changed during the no-op control")
    modes = frames[0]["kinematic_modes"]

    manifest = manifests[0]
    manifest["capture_session"] = session.name
    manifest["source"] = "Same selected OCIChar, phase-one collector called twice via Runtime Unity Editor."
    manifest["frames"] = []
    for name, description, frame in zip(NAMES, DESCRIPTIONS, frames, strict=True):
        relative = f"snapshots/{name}.json"
        frame.update(snapshot_id=name, description=description)
        manifest["frames"].append({"snapshot_id": name, "file": relative, "description": description})

    evidence = [f"evidence/{name}-observation.json" for name in NAMES]
    calibration = {
        "schema": "kkai.calibration.v1",
        "capture_session": session.name,
        "basis_raw_to_kkai": None,
        "metres_per_unit": None,
        "basis_evidence": [],
        "scale_evidence": [],
        "verified_landmarks": [],
        "anatomical_axes": {},
        "controller_calibration": [],
        "operations": [{
            "baseline_snapshot": NAMES[0], "result_snapshot": NAMES[1],
            "controlled_field": None, "before_input": inputs[0], "after_input": inputs[1],
            "units": {"position_raw": "Unity unit", "rotation_raw": "degree", "scale_raw": "dimensionless"},
            "coordinate_frame": "Studio GuideObject raw input",
            "affected_bone_id": root_id, "evidence_paths": evidence,
            "operator_action": "Observed the same selected object without editing any controls.",
            "restored": None, "restoration_required": False,
        }],
        "baseline_repeat_measurements": {
            "frame_interval": frames[1]["frame_index"] - frames[0]["frame_index"],
            "elapsed_unscaled_seconds": observations[1]["realtime_seconds"] - observations[0]["realtime_seconds"],
            "root_world_displacement": root_shift,
            "root_guide_inputs_observed": inputs[0] is not None,
            "maximum_bone_world_displacement": drift,
            "maximum_bone_world_displacement_id": drift_id,
            "kinematic_modes": modes,
        },
        "unresolved": [
            {"item": "World translation and rotation, right shoulder/elbow/wrist FK, right-hand IK", "reason": "Awaiting user authorization to change the pose or controls."},
            {"item": "World-to-KKAI basis, anatomical axes and forward direction", "reason": "Read-only samples do not establish these conventions."},
            {"item": "Metres per unit", "reason": "No verified physical reference."},
            {"item": "Model rest-local pose, scaling experiments and J694", "reason": "No verified rest source, independent scale intervention or confirmed mapping."},
        ],
    }
    if inputs[0] is None:
        calibration["unresolved"].append({
            "item": "Baseline root GuideObject raw input for this pair",
            "reason": "The initial companion JSON omitted nested objects. The snapshot still contains the complete Transform and FK/IK data.",
        })
    with TemporaryDirectory(dir=destination / ".staging") as stage:
        staged = Path(stage)
        (staged / "snapshots").mkdir()
        (staged / "evidence").mkdir()
        for path, value in (
            ("manifest.json", manifest), ("skeleton.json", skeletons[0]), ("colliders.json", colliders[0]),
            ("calibration.json", calibration),
            *((item["file"], frame) for item, frame in zip(manifest["frames"], frames, strict=True)),
            *zip(evidence, observations, strict=True),
        ):
            write(staged / path, value)
        report_path = "evidence/capture-validation.json"
        write(staged / report_path, validate(staged))
        items = [*(item for item in staged.rglob("*.json") if item.name != "manifest.json"), staged / "manifest.json"]
        if any((destination / item.relative_to(staged)).exists() for item in items):
            raise FileExistsError("Calibration output already exists.")
        for item in items:
            target = destination / item.relative_to(staged)
            target.parent.mkdir(parents=True, exist_ok=True)
            item.replace(target)
    print(json.dumps({"validation": validate(destination), "repeat": calibration["baseline_repeat_measurements"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    publish(arguments.session.resolve(), arguments.destination.resolve())

