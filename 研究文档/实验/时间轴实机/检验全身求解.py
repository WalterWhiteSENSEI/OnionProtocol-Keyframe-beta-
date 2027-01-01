"""用第 25 批 IK 初态核查全身求解器的三个输出键。合成目标与现场样本分列。"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess

for var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[var] = "1"

import numpy as np

from 全身求解 import DEFAULT, solve
from 校验批采 import require


SEED = 20270126
FRACTIONS = np.array([.5, 1., .65])
TIMES = [.5, 1., 1.5]
ROOTS = [1, 4, 7, 10]
TOL = 1e-6


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def initial(root, proof, person):
    job = f"ABMX与FKIK/P{person:02d}/contact"
    path = root / job / "observations.jsonl"
    require(sha(path) == proof[job]["sha256"], job + " 原始事件摘要不符")
    with path.open("rb") as f:
        rows = map(json.loads, f)
        actor = next(r for r in rows if r["event"] == "bulk_actor")
        sample = next(r for r in rows if r["event"] == "bulk_sample" and r["stage"] == "start")
    subject = sample["actors"][0]
    require(sample["session"] == proof[job]["session"] and actor["person"] == subject["person"], job)
    expected = ["cf_j_hips"] + [f"cf_j_{joint}_{side}" for limb in
        (("arm00", "forearm01", "hand"), ("thigh00", "leg01", "leg03")) for side in "LR" for joint in limb]
    require([r["bone"] for r in actor["targets"]] == expected, job + " 关节顺序不符")
    pose = np.array([t[1] for t in subject["ik"]])
    return pose, dict(job=job, frame=sample["frame"], sha256=proof[job]["sha256"])


def norm(x):
    return np.linalg.norm(x, axis=-1)


def lengths(pose):
    return norm(pose[..., ROOTS, :] - pose[..., [2, 5, 8, 11], :]), norm(
        pose[..., [2, 5, 8, 11], :] - pose[..., [3, 6, 9, 12], :])


def edge_cases(pose):
    a, b = lengths(pose)
    inner = np.abs(a - b) / (a + b)
    cases = {}
    for i, r in enumerate((0, 1e-12, .999999, 1, 1.000001, 4)):
        cases[f"span_{i}"] = [[-r, 0, 0], [r, 0, 0], 0, 0]
    for i, d in enumerate((-1e-7, 0, 1e-7)):
        cases[f"fold_{i}"] = [[0, float(inner[j] + d), 0] for j in (0, 1)] + [0, 0]
    for i, yaw in enumerate((-60, 0, 60)):
        for j, drop in enumerate((0, .4)):
            cases[f"limit_{i}_{j}"] = [[0, 4, 0], [0, -4, 0], yaw, drop]
    cases["parallel_poles"] = [[-.225, -.5, 0], [.225, -.5, 0], 0, 0]
    cases["opposing_regression"] = [[-1.9332317183456054, 1.833350842563282, -1.4156730503455877],
                                    [1.3647436018785055, -1.9616044928512957, 1.0802498501192628],
                                    -49.553719562417086, .15691343742441882]
    return cases


def random_goals(rng, count, offset):
    # Equal coverage of inside, near extension, long reach and extreme requests.
    v = rng.standard_normal((count, 2, 3))
    radii = np.array([[0, 1], [.97, 1.03], [1.03, 1.8], [1.8, 4]])[np.arange(count) % 4]
    r = rng.uniform(radii[:, :1], radii[:, 1:], (count, 2))
    v *= (r / norm(v))[:, :, None]
    turns, drops = rng.uniform(-60, 60, count), rng.uniform(0, .4, count)
    return {f"rand_{i + offset}": [*v[i].tolist(), float(turns[i]), float(drops[i])]
            for i in range(count)}


def evaluate(binary, pose, goals):
    # Read deltas through the actual public bridge. Reconstruct absolute geometry
    # independently, without rerunning the native iterative translation algorithm.
    rows = solve(binary, pose.tolist(), goals)
    output = np.array([line.split()[1:] for line in rows.splitlines()], float).reshape(-1, 3, 42)
    actual = pose + output[:, :, 3:].reshape(-1, 3, 13, 3)
    a, b = lengths(pose)
    leg = (a[2:] + b[2:]).mean()
    lower, upper = np.abs(a - b), a + b
    request = list(goals.values())
    yaw = np.deg2rad(np.array([v[2] for v in request])[:, None] * FRACTIONS)
    preferred = np.zeros_like(actual[:, :, 0])
    preferred[:, :, 1] = -leg * np.array([v[3] for v in request])[:, None] * FRACTIONS
    origin = np.broadcast_to(pose[ROOTS], (*yaw.shape, 4, 3)).copy()
    for i in (0, 1):
        x, _, z = pose[ROOTS[i]] - pose[0]
        origin[:, :, i, 0] = pose[0, 0] + x*np.cos(yaw) + z*np.sin(yaw)
        origin[:, :, i, 2] = pose[0, 2] - x*np.sin(yaw) + z*np.cos(yaw)
    desired = np.broadcast_to(pose[[3, 6, 9, 12]], origin.shape).copy()
    wrist_goals = pose[[1, 4]] + np.array([v[:2] for v in request]) * upper[:2, None]
    desired[:, :, :2] += FRACTIONS[:, None, None] * (wrist_goals[:, None] - pose[[3, 6]])

    def shell(roots):
        d = norm(desired - roots)
        return np.maximum(0, np.maximum(lower - d, d - upper))

    move = actual[:, :, 0] - pose[0]
    before = shell(origin + preferred[:, :, None])
    after = shell(actual[:, :, ROOTS])
    raw = before[:, :, :2].max(axis=2)
    wrist = norm(actual[:, :, [3, 6]] - desired[:, :, :2]).max(axis=2)
    ankle = after[:, :, 2:].max(axis=2)
    expected = np.stack((raw, wrist, ankle), axis=2)
    first, second = lengths(actual)
    metrics = dict(
        segment_u=np.maximum(abs(first - a), abs(second - b)).max(axis=2),
        fixed_ankle_u=norm(actual[:, :, [9, 12]] - pose[[9, 12]]).max(axis=2),
        origin_u=norm(actual[:, :, ROOTS] - origin - move[:, :, None]).max(axis=2),
        feasible_preference_lost_u=np.where(before.max(axis=2) <= 1e-10, norm(move - preferred), 0),
        travel_excess_u=norm(move - np.clip(move, leg*np.array([-.16, -.42, -.24]), leg*np.array([.16, 0, .24]))),
        reported_gap_error_u=abs(output[:, :, :3] - expected).max(axis=2),
        nearest_wrist_error_u=abs(norm(actual[:, :, [3, 6]] - desired[:, :, :2]) - after[:, :, :2]).max(axis=2),
        stance_excess_u=ankle)
    require(all(np.isfinite(v).all() for v in metrics.values()), "出现非有限输出")
    return raw, wrist, before[:, :, 2:].max(axis=2) <= 1e-10, metrics


def stress(binary, batches):
    peaks, worst, stats, details = {}, {}, Counter(), {}
    residuals = []
    for label, pose, goals in batches:
        raw, gap, feasible, metrics = evaluate(binary, pose, goals)
        names = list(goals)
        stats.update(requests=len(goals), outputs=gap.size, preferred_stance_feasible=int(feasible.sum()),
                     wrist_within_1e_6_u=int((gap <= TOL).sum()),
                     worsened_by_over_1e_6_u=int(((gap - raw > TOL) & feasible).sum()))
        residuals.append(gap)
        for key, values in metrics.items():
            peak = float(values.max())
            if peak > peaks.get(key, -1):
                i, k = np.unravel_index(values.argmax(), values.shape)
                peaks[key] = peak
                details[key] = [label, names[i], TIMES[k]]
        penalty = np.where(feasible, gap - raw, -np.inf)
        if penalty.max() > worst.get("increase_u", 0):
            i, k = np.unravel_index(penalty.argmax(), penalty.shape)
            worst = dict(subject=label, name=names[i], time_s=TIMES[k], goal=goals[names[i]],
                         raw_u=raw[i, k], residual_u=gap[i, k], increase_u=penalty[i, k])
    all_gaps = np.concatenate(residuals)
    return dict(stats, peaks=peaks, worst_key=details, max_regression=worst if worst.get("increase_u", 0) > TOL else None,
                wrist_median_u=float(np.median(all_gaps)), wrist_max_u=float(all_gaps.max()))


def rejections(binary, pose):
    lines = [" ".join(map(str, v)) for v in pose]
    body = "\n".join(lines) + "\n"
    valid = "test 0 0 0 0 0 0 0 0\n"
    bad = dict(empty="", short_pose="0 0 0\n", nonfinite="nan 0 0\n", oversized="100000 0 0\n",
               collapsed="\n".join(lines[:2] + [lines[1]] + lines[3:]) + "\n" + valid,
               no_goals=body, trailing=body.rstrip() + " extra\n", short_goal=body + "bad 0\n",
               extra_field=body + valid.rstrip() + " 1\n", long_name=body + "x"*81 + valid[4:],
               nonfinite_goal=body + "x nan 0 0 0 0 0 0 0\n")
    for i, value in enumerate([4.01, -4.01, 4.01, -4.01, 4.01, -4.01, 60.01, .41, -.01]):
        fields = valid.split()
        fields[min(i + 1, 8)] = str(value)
        bad[f"range_{i}"] = body + " ".join(fields) + "\n"
    codes = {}
    for name, text in bad.items():
        proc = subprocess.run([binary], input=text, capture_output=True, text=True, timeout=5)
        require(proc.returncode in (2, 3, 4, 5, 6), name + " 未按预期拒绝")
        codes[name] = proc.returncode
    return codes


def analyze(root, binary):
    proof = json.loads((root / "采集验收.json").read_bytes())
    require(proof["complete"], "第 25 批未验收")
    rigs, sources = {}, {}
    for person in range(6):
        key = f"P{person:02d}"
        rigs[key], sources[key] = initial(root, proof["jobs"], person)
    digest = sha(binary)
    nominal = json.loads(DEFAULT.read_bytes())
    rng = np.random.default_rng(SEED)
    checks = dict(
        authored=stress(binary, ((k, p, nominal) for k, p in rigs.items())),
        limits=stress(binary, ((k, p, edge_cases(p)) for k, p in rigs.items())),
        random=stress(binary, ((k, p, random_goals(rng, 512, n)) for k, p in rigs.items()
                               for n in range(0, 8192, 512))))
    rejected = rejections(binary, rigs["P00"])
    require(digest == sha(binary), "测试期间程序变化")
    valid = all(max(result["peaks"].values()) <= TOL and not result["worsened_by_over_1e_6_u"]
                for result in checks.values())
    return dict(valid=valid, threshold_u=TOL, seed=SEED, binary_sha256=digest, goals_sha256=sha(DEFAULT), sources=sources,
                conventions=["第25批六卡首组 start 的13个 IK 世界目标为实测输入。以下全部为离线 C++ 输出。",
                             "authored 为项目目标文件。limits 与 random 为合成请求，按三枚输出键统计。",
                             "偏差为两腕中较大的目标距离。仅在所求下沉量下双足几何可达时统计劣化，阈值 1e-6 U。",
                             "独立几何使用真实两段臂长差作为内界，保留求解器向内界外推 1e-8 U 的差异。"],
                results=checks, rejected=rejected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.root, args.binary.resolve()), ensure_ascii=False, allow_nan=False, indent=2))
