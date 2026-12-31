"""Validate a KKAI runtime export without changing it."""
import argparse
import json
import math
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(root, relative):
    file = (root / relative).resolve()
    require(file.is_relative_to(root), f"File outside export directory: {relative}")
    return json.loads(file.read_text(encoding="utf-8-sig"))


def index(items, label):
    require(isinstance(items, list), f"{label}: expected an array")
    result = {}
    for item in items:
        item_id = item["id"]
        require(isinstance(item_id, str) and item_id and item_id not in result,
                f"{label}: missing, invalid, or duplicate ID {item_id!r}")
        result[item_id] = item
    return result


def vector(value, size, label):
    require(isinstance(value, list) and len(value) == size, f"{label}: wrong vector length")
    require(all(type(part) in (int, float) and math.isfinite(part) for part in value),
            f"{label}: invalid or non-finite value")


def matrix(value, label):
    require(isinstance(value, list) and len(value) == 4, f"{label}: expected four rows")
    for row in value:
        vector(row, 4, label)
    close(value[3], [0, 0, 0, 1], f"{label}: affine bottom row")


def close(actual, expected, label):
    require(all(math.isclose(a, b, rel_tol=5e-4, abs_tol=5e-4)
                for a, b in zip(actual, expected, strict=True)), f"{label}: values disagree")


def product(a, b):
    return [[sum(a[row][i] * b[i][col] for i in range(4)) for col in range(4)] for row in range(4)]


def det3(m):
    a, b, c = (row[:3] for row in m[:3])
    return (a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0]))


def validate(root):
    root = root.resolve()
    manifest = read(root, "manifest.json")
    require(manifest["schema"] == "kkai.game.raw.v1", "Unexpected schema")
    char_id = manifest["character_id"]
    require(isinstance(char_id, str) and char_id, "Missing anonymous character ID")
    skeleton = read(root, manifest["skeleton_file"])
    collider_data = read(root, manifest["colliders_file"])
    require(char_id == skeleton["character_id"] == collider_data["character_id"], "Character IDs disagree")
    bones = index(skeleton["bones"], "skeleton bones")
    colliders = index(collider_data["colliders"], "static colliders")
    require(bones and any("SkinnedMeshRenderer.bones" in bone["source"] for bone in bones.values()),
            "No skinning bones")
    for item in bones.values():
        seen = {item["id"]}
        parent = item["parent_id"]
        while parent is not None:
            require(parent in bones and parent not in seen, f"{item['id']}: missing parent or cycle")
            seen.add(parent)
            parent = bones[parent]["parent_id"]
    for item in [*colliders.values(), *skeleton["semantic_landmarks"].values()]:
        require(item["bone_id"] is None or item["bone_id"] in bones, f"Unknown referenced bone: {item['bone_id']}")

    for item in skeleton["semantic_landmarks"].values():
        deform = item.get("deform_bone_id")
        if deform is not None:
            require(deform in bones and "SkinnedMeshRenderer.bones" in bones[deform]["source"],
                    f"Unverified deformation bone: {deform}")

    frames = manifest["frames"]
    require(isinstance(frames, list) and frames, "No runtime snapshots")
    require(len({frame["snapshot_id"] for frame in frames}) == len(frames), "Duplicate snapshot ID")
    stats = []
    for frame in frames:
        snapshot = read(root, frame["file"])
        require(snapshot["character_id"] == char_id and snapshot["snapshot_id"] == frame["snapshot_id"],
                f"{frame['file']}: character or snapshot ID mismatch")
        require(type(snapshot["frame_index"]) is int and snapshot["frame_index"] >= 0 and snapshot["capture_stage"],
                f"{frame['file']}: no reliable frame index or stage")
        poses = index(snapshot["bones"], "frame bones")
        motions = index(snapshot["colliders"], "frame colliders")
        require(poses.keys() == bones.keys(), f"{frame['file']}: skeleton coverage mismatch")
        require(motions.keys() == colliders.keys(), f"{frame['file']}: collider coverage mismatch")
        mirrored = 0
        nonuniform = 0
        for item_id, pose in poses.items():
            for field in ("local_position", "local_scale", "world_position", "lossy_scale"):
                vector(pose[field], 3, f"{item_id} {field}")
            for field in ("local_rotation_xyzw", "world_rotation_xyzw"):
                vector(pose[field], 4, f"{item_id} {field}")
                require(abs(math.hypot(*pose[field]) - 1) < 0.002, f"{item_id} {field}: non-unit quaternion")
            world, local = pose["world_matrix"], pose["local_matrix"]
            matrix(world, f"{item_id} world_matrix")
            matrix(local, f"{item_id} local_matrix")
            close([row[3] for row in world[:3]], pose["world_position"], f"{item_id} world translation")
            close([row[3] for row in local[:3]], pose["local_position"], f"{item_id} local translation")
            parent = bones[item_id]["parent_id"]
            expected = product(poses[parent]["world_matrix"], local) if parent else local
            for actual_row, expected_row in zip(world, expected, strict=True):
                close(actual_row, expected_row, f"{item_id} parent composition")
            mirrored += det3(world) < 0
            scales = [abs(value) for value in pose["lossy_scale"]]
            nonuniform += not math.isclose(min(scales), max(scales), rel_tol=5e-4, abs_tol=5e-4)
        for item_id, pose in motions.items():
            matrix(pose["world_matrix"], f"{item_id} world_matrix")
            if pose["center_local_raw"] is not None:
                vector(pose["center_local_raw"], 3, f"{item_id} center_local_raw")
            require(all(type(pose[field]) is bool for field in ("enabled", "active")), f"{item_id} missing states")
            if frame is frames[0]:
                raw = ("enabled", "active", "center_local_raw", "direction_raw",
                       "radius_raw", "height_raw", "bound_raw")
                require(all(pose[field] == colliders[item_id][field] for field in raw),
                        f"{item_id}: first-frame raw fields differ from static component data")
        controllers = snapshot["controllers"]
        if controllers is not None:
            for item_id, item in index(controllers, "controllers").items():
                require(item["bone_id"] is None or item["bone_id"] in bones, f"{item_id} references an absent bone")
                if item["target_world_position"] is not None:
                    vector(item["target_world_position"], 3, f"{item_id} target position")
                    vector(item["target_world_rotation_xyzw"], 4, f"{item_id} target rotation")

        stats.append({
            "snapshot_id": frame["snapshot_id"], "frame_index": snapshot["frame_index"],
            "bones": len(poses), "bone_coverage": len(poses) / len(bones),
            "skinning_bones": sum("SkinnedMeshRenderer.bones" in bone["source"] for bone in bones.values()),
            "mirrored_bone_world_matrices": mirrored, "nonuniform_bone_lossy_scales": nonuniform,
            "colliders": len(motions), "controllers": None if controllers is None else len(controllers),
            "unmapped_landmarks": sum(item["bone_id"] is None for item in skeleton["semantic_landmarks"].values()),
            "bones_with_unknown_rest": sum(bone["rest_local_matrix"] is None for bone in bones.values()),
        })
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(validate(args.directory), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Validation failed: {error}\n")

