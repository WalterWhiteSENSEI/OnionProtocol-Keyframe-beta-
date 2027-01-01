"""按第 25 批的真实播放时钟比较双腕，单位为 Unity 世界单位和秒。"""
import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from 校验批采 import planned, read_events, require


PROFILES = ("精简", "骨骼插件与Az")
WRISTS = ("cf_j_hand_R", "cf_j_hand_L")


@dataclass
class Series:
    job: str
    clock: np.ndarray
    delta: np.ndarray
    driven: tuple


def load_job(root, profile, person, part, accepted, keys, shapes):
    job = f"{profile}/P{person:02d}/{part}"
    proof = accepted[job]
    digest = hashlib.sha256()
    rows = read_events(root / job / "observations.jsonl", digest)
    build, start = next(rows), next(rows)
    require((build["profile"], build["person"], build["part"]) == (profile, person, part)
            and start["session"] == proof["session"], job + " 任务或会话错配")
    actor = next(r for r in rows if r["event"] == "bulk_actor")
    require(shapes.setdefault(person, actor["shape"]) == actor["shape"], job + " 同卡体型不同")
    bones = {b["name"]: (i, b["path"]) for i, b in enumerate(actor["bones"])}
    require(len(bones) == len(actor["bones"]), job + " 骨名重复")
    # Resolve each file's own bone order. A finger track is not an ancestor of the wrist.
    indices = [bones[w][0] for w in WRISTS]
    paths = [set(bones[w][1].split("/")) for w in WRISTS]
    result = {}
    for r in rows:
        if r["event"] == "bulk_begin":
            name = r["group"] + "/" + r["name"]
            tracks, times, positions = {}, [], []
        elif r["event"] == "bulk_rotation":
            tracks[r["bone"]] = r["keys"]
        elif r["event"] == "bulk_sample" and r["stage"] in ("start", "playing"):
            subject, = r["actors"]
            require(subject["person"] == actor["person"], job + " 人物错配")
            positions.append([subject["fk"][i][1] for i in indices])
            times.append(r["clock"])
        elif r["event"] == "bulk_end":
            reason = job + "/" + name
            require(name not in result and len(times) == proof["groups"][name]["frames"] + 1, reason)
            require(keys.setdefault(name, tracks) == tracks, reason + " 同名动作输入不同")
            clock = np.asarray(times[1:], dtype=float)
            xyz = np.asarray(positions, dtype=float)
            require(times[0] == 0 and np.all(np.diff(clock) > 0) and np.isfinite(xyz).all(), reason)
            driven = tuple(bool(path.intersection(tracks)) for path in paths)
            require(any(driven), reason + " 没有手臂驱动")
            result[name] = Series(job, clock, xyz[1:] - xyz[0], driven)
    require(digest.hexdigest() == proof["sha256"], job + " 日志 SHA-256 与验收不符")
    require(result.keys() == planned(part, person).keys(), job + " 动作清单不符")
    return result


def peak(clock, delta):
    norms = np.linalg.norm(delta, axis=-1)
    i = int(np.argmax(norms))
    return {"u": float(norms[i]), "clock_s": float(clock[i])}


def reference(clock, xyz):
    # Hold out one interior observation at a time, using the true nonuniform intervals.
    fraction = (clock[1:-1] - clock[:-2]) / (clock[2:] - clock[:-2])
    estimate = xyz[:-2] + fraction[:, None] * (xyz[2:] - xyz[:-2])
    return peak(clock[1:-1], estimate - xyz[1:-1])


def aligned(a, b):
    lo, hi = max(a[0], b[0]), min(a[-1], b[-1])
    require(lo < hi, "没有重叠的实播区间")
    # The norm of the difference of two linear segments attains a maximum at an endpoint.
    knots = np.union1d(a, b)
    return knots[(knots >= lo) & (knots <= hi)]


def interpolate(clock, xyz, times):
    return np.column_stack([np.interp(times, clock, axis) for axis in xyz.T])


def compare(name, a, b, include_equal):
    require(a.driven == b.driven, name + " 驱动侧不符")
    clock = aligned(a.clock, b.clock)
    row = dict(action=name, jobs=[a.job, b.job], overlap_s=[clock[0], clock[-1]], grid=len(clock))
    if include_equal:
        same, ia, ib = np.intersect1d(a.clock, b.clock, return_indices=True)
        row["equal_clocks"] = len(same)
    for i, bone in enumerate(WRISTS):
        x, y = a.delta[:, i], b.delta[:, i]
        diff = interpolate(a.clock, x, clock) - interpolate(b.clock, y, clock)
        row[bone] = dict(driven=a.driven[i], difference=peak(clock, diff))
        if include_equal and len(same):
            row[bone]["equal_only"] = peak(same, x[ia] - y[ib])
    return row


def summary(rows, field, driven=True):
    # Each group has one vote. For bilateral motion take the larger of its two wrist peaks.
    peaks = []
    for row in rows:
        candidates = [dict(row[bone][field], wrist=bone) for bone in WRISTS
                      if row[bone]["driven"] == driven and field in row[bone]]
        if candidates:
            peaks.append(dict(max(candidates, key=lambda x: x["u"]), action=row["action"], jobs=row["jobs"]))
    if not peaks:
        return {"count": 0}
    return dict(count=len(peaks), median_u=float(np.median([p["u"] for p in peaks])),
                worst=max(peaks, key=lambda x: x["u"]))


def analyze(root):
    raw = (root / "采集验收.json").read_bytes()
    acceptance = json.loads(raw)
    require(acceptance["complete"] and acceptance["source_shapes_checked"], "采集验收未完成")
    cases = defaultdict(dict)
    outputs, hashes, shapes, keys = [], {}, {}, {}
    for profile in PROFILES:
        for person in range(6):
            for part in ("arm", "compat"):
                groups = load_job(root, profile, person, part, acceptance["jobs"], keys, shapes)
                for name, trace in groups.items():
                    cases[name][profile, person] = trace
                    hashes[trace.job] = acceptance["jobs"][trace.job]["sha256"]
                    row = dict(action=name, jobs=[trace.job], frames=len(trace.clock))
                    for i, bone in enumerate(WRISTS):
                        xyz = trace.delta[:, i]
                        row[bone] = dict(driven=trace.driven[i], motion=peak(trace.clock, xyz),
                                         holdout=reference(trace.clock, xyz))
                    outputs.append(row)
    require(len({tuple(s) for s in shapes.values()}) == 6, "体型重复")
    profiles, cards = [], []
    for name, traces in sorted(cases.items()):
        for p in range(6):
            profiles.append(compare(name, traces[PROFILES[0], p], traces[PROFILES[1], p], True))
        for profile in PROFILES:
            for a, b in combinations(range(6), 2):
                cards.append(compare(name, traces[profile, a], traces[profile, b], False))
    stats = dict(
        driven_motion=summary(outputs, "motion"),
        opposite_motion=summary(outputs, "motion", False),
        interpolation_holdout=summary(outputs, "holdout"),
        between_profiles=summary(profiles, "difference"),
        equal_clock_observations=sum(r["equal_clocks"] for r in profiles),
        equal_clock_pairs=summary(profiles, "equal_only"),
        between_cards=summary(cards, "difference"),
    )
    return dict(acceptance_sha256=hashlib.sha256(raw).hexdigest(), logs=hashes,
                conventions=[
                    "每腕取世界坐标减该组 start 坐标。峰值取实播点的欧氏范数，单位 U。手腕自身或祖先有轨即计作驱动。",
                    "两次实播仅比较公共时段。在双方 clock 并集分段线性插值，取位移向量差的范数峰值。另列原时钟完全相同的实测子集。",
                    "插值参照为逐一留出实播内点后，用相邻两帧插回的误差。跨度大于常规插值，数值仅作参照。",
                    "汇总每组取对应侧较大的峰值。跨卡为每环境同名动作六人两两对照，体型差异含多个参数。"],
                stats=stats, samples=outputs, profile_pairs=profiles, card_pairs=cards)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.root), ensure_ascii=False, allow_nan=False, separators=(",", ":")))
