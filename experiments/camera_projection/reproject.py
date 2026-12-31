"""Reproject the archived step4 Unity bone observations without running Studio."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
CAPTURE = ROOT / "GameDate/step4/master_capture"


def load_observations():
    manifest = json.loads((CAPTURE / "manifest.json").read_bytes())
    name = f"sessions/{manifest['session']}/evidence/projection.json"
    entry = next(item for item in manifest["files"] if item["path"] == name)
    source = CAPTURE / name
    raw = source.read_bytes()
    if len(raw) != entry["bytes"] or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError(f"Capture differs from manifest: {name}")
    return json.loads(raw), source.relative_to(ROOT).as_posix(), entry["sha256"]


def project(frame, bone):
    # Unity matrices were serialized row by row. Points are column vectors.
    view = np.asarray(frame["world_to_camera"], dtype=float)
    projection = np.asarray(frame["projection"], dtype=float)
    origin_x, origin_y, width, height = frame["pixel_rect"]
    camera = view @ np.array([*bone["world_position"], 1.0])
    clip = projection @ camera
    if clip[3] == 0:
        raise ValueError(f"Undefined perspective divide: {frame['snapshot_id']} {bone['native_bone_name']}")
    ndc = clip[:3] / clip[3]
    uv = (ndc[:2] + 1) / 2
    pixel = uv * [width, height] + [origin_x, origin_y]
    depth = -camera[2]
    observed_uv = np.array(bone["viewport_xy_depth"])
    observed_px = np.array(bone["pixel_xy_depth"])
    point = {
        "snapshot_id": frame["snapshot_id"],
        "frame_index": frame["frame_index"],
        "native_bone_name": bone["native_bone_name"],
        "u": uv[0], "v": uv[1],
        "x_px": pixel[0], "y_px": pixel[1], "depth_u": depth,
        "observed_x_px": observed_px[0], "observed_y_px": observed_px[1],
        "observed_depth_u": observed_px[2],
        "error_px": np.linalg.norm(pixel - observed_px[:2]),
        "flipped_y_error_px": abs(origin_y + (1 - uv[1]) * height - observed_px[1]),
        "error_viewport": np.linalg.norm(uv - observed_uv[:2]),
        "error_screen_depth_u": abs(depth - observed_px[2]),
        "error_viewport_depth_u": abs(depth - observed_uv[2]),
        "outside_xy": bool(np.any((uv < 0) | (uv > 1))),
        "behind": bool(depth < 0),
        "outside_depth": not frame["near_u"] <= depth <= frame["far_u"],
    }
    stages = {
        "world_u": bone["world_position"], "camera_xyzw": camera.tolist(),
        "clip_xyzw": clip.tolist(), "ndc_xyz": ndc.tolist(),
        "pixel_rect": frame["pixel_rect"], "observed_viewport": observed_uv.tolist(),
    }
    return point, stages


def aggregate(points):
    errors = [p["error_px"] for p in points]
    peak = max(points, key=lambda p: p["error_px"])
    return {
        "points": len(points),
        "median_px": np.median(errors),
        "p95_px": np.percentile(errors, 95, method="linear"),
        "max_px": peak["error_px"],
        "max_bone": peak["native_bone_name"],
        "median_flipped_y_error_px": np.median([p["flipped_y_error_px"] for p in points]),
        "max_viewport": max(p["error_viewport"] for p in points),
        "max_screen_depth_u": max(p["error_screen_depth_u"] for p in points),
        "max_viewport_depth_u": max(p["error_viewport_depth_u"] for p in points),
        "outside_xy": sum(p["outside_xy"] for p in points),
        "behind": sum(p["behind"] for p in points),
        "outside_depth": sum(p["outside_depth"] for p in points),
    }


def audit(frames):
    points = []
    by_frame = []
    example = None
    for frame in frames:
        group = []
        for bone in frame["bones"]:
            point, stages = project(frame, bone)
            group.append(point)
            if point["snapshot_id"] == "master_baseline" and point["native_bone_name"] == "cf_j_hand_R":
                example = {**point, **stages}
        by_frame.append({
            "snapshot_id": frame["snapshot_id"], "frame_index": frame["frame_index"],
            **aggregate(group),
        })
        points.extend(group)

    keys = {(p["snapshot_id"], p["frame_index"], p["native_bone_name"]) for p in points}
    if len(keys) != len(points) or example is None:
        raise ValueError("Duplicate observation or missing master_baseline right wrist")
    distinct = {}
    for field in ("snapshot_id", "frame_index", "camera_pose", "world_to_camera",
                  "projection", "pixel_rect", "fov_deg", "orthographic", "near_u", "far_u"):
        distinct[field] = len({json.dumps(f[field], sort_keys=True) for f in frames})
    distinct["bone_position_sets"] = len({
        tuple(sorted((b["native_bone_name"], *b["world_position"]) for b in f["bones"]))
        for f in frames
    })
    outside = [p for p in points if p["outside_xy"]]
    summary = {
        "frames": len(frames), "distinct": distinct, "overall": aggregate(points),
        "worst": max(points, key=lambda p: p["error_px"]),
        "frames_with_outside_xy": sum(f["outside_xy"] > 0 for f in by_frame),
        "outside_by_bone": dict(Counter(p["native_bone_name"] for p in outside)),
        "below_bottom": sum(float(p["v"]) < 0 for p in points),
        "example": example,
    }
    return points, by_frame, summary


def main():
    frames, source, sha = load_observations()
    points, by_frame, summary = audit(frames)
    report = {"source": source, "sha256": sha, **summary}
    with TemporaryDirectory(dir=OUT) as staging:
        folder = Path(staging)
        for name, records in [("points.csv", points), ("frames.csv", by_frame)]:
            with (folder / name).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(records[0]))
                writer.writeheader()
                writer.writerows(records)
        (folder / "summary.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        for name in ("points.csv", "frames.csv", "summary.json"):
            (folder / name).replace(OUT / name)
    print(json.dumps(report["overall"]))


if __name__ == "__main__":
    main()
