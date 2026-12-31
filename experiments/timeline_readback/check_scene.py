"""Recompute native Studio slot, spotlight and parent-transform observations."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from check_live import angle, distance, guide_rotation, one, project, require


def equal(a, b, label, tolerance=1e-5):
    error = float(np.max(np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float))))
    require(error <= tolerance, f"{label} differs by {error}")
    return error


def camera_audit(shots, before, root):
    require([(s["stage"], s["slot"]) for s in shots] ==
            [("save_a", 0), ("save_b", 1), ("load", 0), ("load", 1), ("load", 0)],
            "Camera save/recall sequence changed")
    a, b = [s["saved"] for s in shots[:2]]
    require(a == before["current"], "First slot differs from initial view")
    equal(b["pos"], a["pos"], "Camera target")
    equal(b["rotate"], np.add(a["rotate"], [4, 13, 2]), "Camera rotation", 5e-5)
    equal(b["distance"], np.subtract(a["distance"], [0, 0, .35]), "Camera distance")
    equal(b["parse"], a["parse"] + 7, "Camera FOV")
    results = []
    recalls = []
    position_errors = []
    rotation_errors = []
    for shot in shots:
        view = shot["current"]
        ref = shots[shot["slot"]]
        require(view == shot["saved"] == ref["saved"] and shot["camera_id"] == before["camera_id"] and
                shot["same_camera"] and not shot["orthographic"], "Unexpected view or render camera")
        equal(shot["item_world"], root["world"], "Stationary cube moved")
        require(shot["item_key"] == root["key"], "Wrong landmark owner")
        equal(shot["fov_deg"], view["parse"], "Rendered FOV")
        equal(shot["projection"][1][1], 1 / np.tan(np.deg2rad(view["parse"] / 2)), "FOV scale")
        base = np.eye(4) if shot["base"] is None else np.asarray(shot["base"])
        rotation = Rotation.from_matrix(base[:3, :3]) * guide_rotation(view["rotate"])
        target = (base @ [*view["pos"], 1])[:3]
        position = target + rotation.apply(view["distance"])
        position_errors.append(distance(position, shot["position"]))
        rotation_errors.append(angle(rotation.as_quat(), shot["rotation"]))
        pose = np.eye(4)
        pose[:3, :3] = rotation.as_matrix()
        pose[:3, 3] = position
        equal(shot["world_to_camera"], np.diag([1, 1, -1, 1]) @ np.linalg.inv(pose),
              "World-to-camera from native slot", 5e-5)
        require(len(shot["points"]) == 4, "Missing cube landmarks")
        offsets = [[0, 0, 0], [.1, 0, 0], [0, .1, 0], [0, 0, .1]]
        for index, point in enumerate(shot["points"]):
            offset = offsets[index]
            equal(point["offset"], offset, "Landmark offset")
            equal(point["world_position"], (np.asarray(root["world"]) @ [*offset, 1])[:3], "Marker placement")
            # Reuse the prior projection formula and adapt the landmark name for its input schema.
            result, _ = project(dict(shot, snapshot_id=shot["stage"], frame_index=shot["frame"]),
                                dict(point, native_bone_name=f"cube_point_{index}"))
            results.append(result)
            recalls.append(distance(point["pixel_xy_depth"][:2], ref["points"][index]["pixel_xy_depth"][:2]))
        for key in ("projection", "world_to_camera", "pixel_rect"):
            equal(shot[key], ref[key], "Recall " + key)
    peak = float(max(p["error_px"] for p in results))
    depth = float(max(max(p["error_screen_depth_u"], p["error_viewport_depth_u"]) for p in results))
    uv = float(max(p["error_viewport"] for p in results))
    require(peak < .01 and depth < 1e-5 and uv < 1e-5 and max(recalls) < .01, "Projection or recall drift")
    require(max(position_errors) < 5e-5 and max(rotation_errors) < .001, "Slot-to-camera pose mismatch")
    movement = distance(shots[0]["points"][0]["pixel_xy_depth"][:2], shots[1]["points"][0]["pixel_xy_depth"][:2])
    require(movement > .01, "Slots produced indistinguishable projected origins")
    return dict(slots=[a, b], recalled=[s["slot"] for s in shots[2:]], frames=len(shots), points=len(results),
                max_position_u=max(position_errors), max_rotation_deg=max(rotation_errors),
                max_px=peak, max_viewport=uv, max_depth_u=depth, max_recall_px=max(recalls),
                cube_origin_shift_px=movement, outside_xy=sum(p["outside_xy"] for p in results))


def light_audit(samples, key):
    order = ["initial", "intensity", "range", "angle", "color", "shadow", "enabled", "restored"]
    require([r["stage"] for r in samples] == order, "Missing light command or restore")
    base = samples[0]["studio"]
    inputs = {"intensity": base["intensity"] + .25, "range": base["range"] + 1.5,
              "angle": base["angle"] + (-7 if base["angle"] > 90 else 7),
              "color": [.25, .5, .75, 1], "shadow": not base["shadow"], "enabled": not base["enabled"]}
    expected = base.copy()
    errors = []
    for sample in samples:
        stage = sample["stage"]
        require(sample["key"] == key and sample["type"] == "Spot" and sample["active"] and
                all(sample[k] == samples[0][k] for k in ("component", "target", "mask", "world")),
                "Spotlight identity, target or placement changed")
        if stage in inputs:
            require(expected[stage] != inputs[stage], f"Missing intervention for {stage}")
            expected[stage] = inputs[stage]
        if stage == "restored":
            expected = base
        for field, value in expected.items():
            equal(sample["studio"][field], value, stage + " / Studio " + field)
            errors.append(equal(sample["unity"][field], sample["studio"][field], stage + " / Unity " + field))
        require(sample["unity"]["shadows"] == ("Soft" if expected["shadow"] else "None"),
                "Unexpected Unity shadow setting")
    require(samples[0]["unity"] == samples[-1]["unity"], "Spotlight restore failed")
    return dict(type=samples[0]["type"], target=samples[0]["target"], mask=samples[0]["mask"],
                frames=len(samples), before=base, requested=inputs, max_component_error=max(errors),
                restored=True)


def local_matrix(node):
    local = np.eye(4)
    local[:3, :3] = Rotation.from_quat(node["local_q"]).as_matrix() @ np.diag(node["local_scale"])
    local[:3, 3] = node["local_pos"]
    return local


def hierarchy_audit(samples, assets):
    order = ["root", "attach", "translate", "rotate", "scale", "reset", "detach"]
    require([s["stage"] for s in samples] == order, "Unexpected hierarchy stages")
    root, attached, translated, rotated, scaled, reset, detached = samples
    cube_key, spot_key = assets["item"]["key"], assets["light"]["key"]
    keys = sorted([cube_key, spot_key])
    require(cube_key != spot_key and assets["item"]["scale_enabled"], "Duplicate ID or disabled cube scaling")
    light_offset = np.linalg.solve(root["spot"]["world"], root["light_world"])
    child_offset = np.linalg.solve(root["cube"]["world"], root["child_root"])
    local_spot = local_matrix(attached["spot"])
    matrix_errors = []
    angle_errors = []
    light_errors = []
    for sample in samples:
        linked = sample["stage"] not in ("root", "detach")
        require(sample["keys"] == keys and sample["root_keys"] == ([cube_key] if linked else keys) and
                sample["child_info"] == sample["child_transform"] == linked and
                sample["cube"]["parent_key"] is None and sample["spot"]["parent_key"] == (cube_key if linked else None),
                "Studio root list or child link mismatch")
        for name, key in (("cube", cube_key), ("spot", spot_key)):
            node = sample[name]
            require(node["key"] == node["guide_key"] == key and node["tree_parent_matches"],
                    f"Tree or Guide differs from {name} controller")
            equal(node["guide_pos"], node["local_pos"], name + " position")
            angle_errors.append(angle(guide_rotation(node["guide_rot"]).as_quat(), node["local_q"]))
            matrix_errors.append(equal(np.asarray(node["parent_world"]) @ local_matrix(node),
                                       node["world"], name + " transform"))
            equal(node["world_pos"], np.asarray(node["world"])[:3, 3], name + " world translation")
        cube, spot = sample["cube"], sample["spot"]
        equal(cube["guide_scale"], cube["local_scale"], "Cube scale")
        child_world = np.asarray(cube["world"]) @ child_offset
        equal(sample["child_root"], child_world, "Item child root")
        if linked:
            equal(spot["parent_world"], child_world, "Light parent transform")
            # GuideObject.LateUpdate sets localScale = localScale / lossyScale * desired.
            # This trial has positive uniform scales. The orbit radius follows the
            # cube, while a disabled scale control targets a world scale of one.
            relative = local_spot.copy()
            if spot["calc_scale"]:
                target = spot["guide_scale"] if spot["scale_enabled"] else np.ones(3)
                inherited = np.linalg.norm((child_world @ relative)[:3, :3], axis=0)
                relative[:3, :3] *= target / inherited
                equal(spot["world_scale"], target, "Spotlight scale compensation")
            equal(local_matrix(spot), relative, "Attached light local transform")
            expected = child_world @ relative
        else:
            expected = np.asarray(root["spot"]["world"])
        matrix_errors.append(equal(spot["world"], expected, "Inherited transform"))
        light_errors.append(equal(sample["light_world"], expected @ light_offset, "Light component transform"))
    require(max(angle_errors) < .001, "Guide-to-local rotation mismatch")
    equal(translated["cube"]["guide_pos"], np.add(root["cube"]["guide_pos"], [.1, .2, -.15]), "Cube translation")
    equal(rotated["cube"]["guide_rot"], np.add(root["cube"]["guide_rot"], [7, 18, 3]), "Cube rotation")
    equal(scaled["cube"]["guide_scale"], np.multiply(root["cube"]["guide_scale"], 1.25), "Cube scale")
    for label in ("spot", "cube"):
        for sample in (attached, reset, detached):
            equal(sample[label]["world"], root[label]["world"], label + " preserve world")
    shifts = {s["stage"]: distance(s["spot"]["world_pos"], p["spot"]["world_pos"])
              for p, s in zip(samples[1:4], samples[2:5])}
    require(min(shifts.values()) > 1e-4, "Missing parent influence")
    return dict(frames=len(samples), keys=keys, attached_root_keys=attached["root_keys"],
                light_displacements_u=shifts, max_matrix_entry_error=max(matrix_errors),
                max_guide_angle_deg=max(angle_errors), max_light_matrix_entry_error=max(light_errors),
                scaled_cube_world=scaled["cube"]["world_scale"], scaled_light_local=scaled["spot"]["local_scale"],
                scaled_light_world=scaled["spot"]["world_scale"], detached=True)


def audit(path):
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    require(rows and rows[0]["event"] == "build" and rows[0].get("task") == "scene" and
            rows[-1]["event"] == "complete", "Expected a complete Studio scene trial")
    start = one(rows, "event", "start")
    require(start["pid"] == rows[0]["pid"] and all(r["session"] == start["session"] for r in rows[1:]),
            "Mixed sessions")
    require(all(a["frame"] <= b["frame"] for a, b in zip(rows[1:], rows[2:])), "Frame order changed")
    before = one(rows, "event", "scene_before")
    after = one(rows, "event", "scene_restore")
    scene, cleanup = (one(rows, "event", name) for name in ("scene", "cleanup"))
    require(cleanup["empty"] and all(scene[k] == cleanup[k] for k in
            ("objects", "tracks", "clock", "duration", "playing")), "Scene cleanup failed")
    require(not before["keys"] and not before["root_keys"] and before["tracks"] == 0,
            "Scene has persistent objects or tracks")
    for field in ("keys", "root_keys", "tracks", "slots", "current", "camera_id"):
        require(after[field] == before[field], "Scene restore mismatch for " + field)
    for field in ("fov_deg", "world_to_camera", "projection", "position", "rotation"):
        equal(after[field], before[field], "Restored " + field)
    assets = one(rows, "event", "scene_assets")
    require(assets["item"]["asset"] == "p_koi_stu_cube01_02" and assets["light"]["asset"] == "p_stneo_Spotlight" and
            assets["item"]["bundle"] == assets["light"]["bundle"] == "studio/00.unity3d", "Unexpected assets")

    def series(name):
        subset = [r for r in rows if r["event"] == name]
        require(all(a["frame"] < b["frame"] for a, b in zip(subset, subset[1:])), "Repeated frame for " + name)
        return subset

    items = series("scene_item")
    result = dict(session=start["session"], sha256=hashlib.sha256(raw).hexdigest(), cleanup=cleanup["empty"],
                  item=assets["item"], light=assets["light"], hierarchy=hierarchy_audit(items, assets),
                  camera=camera_audit(series("scene_camera"), before, items[0]["cube"]),
                  spotlight=light_audit(series("scene_light"), assets["light"]["key"]),
                  restored=dict(objects=after["keys"], tracks=after["tracks"], slots=len(after["slots"]),
                                clock=cleanup["clock"], duration=cleanup["duration"], playing=cleanup["playing"]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.observations), indent=2, allow_nan=False))
