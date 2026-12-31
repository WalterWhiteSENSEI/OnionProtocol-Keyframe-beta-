"""用双预设实测骨链研究加键位置。输出仅为离线预测。"""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.spatial.transform import Rotation

from 校验双预设 import base, read_session, events, digest, require


def ease(t):
    return t*t*(3-2*t)


def solve(binary, rig, shot, grid):
    inverse = np.asarray(rig["inverse"])[:3, :3]
    upper, lower = np.asarray(rig["upper"]), np.asarray(rig["lower"])
    header = np.r_[upper, lower, inverse @ shot["worldPole"]]
    targets = upper + lower + ease(grid[:, None])*(inverse @ shot["worldDelta"])
    request = " ".join(map(str, header)) + "\n" + str(len(grid)) + " " + " ".join(map(str, targets.flat))
    result = subprocess.run([binary, "--spatial"], input=request, capture_output=True,
                            text=True, check=True, timeout=10).stdout.split()
    require(result[:2] == ["READY", str(len(grid))], "求解失败")
    q = np.asarray(result[2:], dtype=float).reshape(len(grid), 2, 4)
    require(np.isfinite(q).all() and np.all(q[:, :, 3] > .95), "四元数超限")
    q[0] = [0, 0, 0, 1]  # 保留实测中立位，时间反向复用回程。
    return q.astype(np.float32).astype(float)


def errors(rigs, rotations, delta, keys, times, curve):
    # 在每一段重映射原缓动曲线。另测线性时间插值，区分曲线与加键位置的影响。
    segment = np.searchsorted(keys, times, side="right").clip(1, len(keys)-1)
    lo, hi = keys[segment-1], keys[segment]
    w = (times-lo)/(hi-lo)
    if curve == "ease":
        steps = len(rotations[0])-1
        start, end = ease(lo/steps), ease(hi/steps)
        w = (ease(times/steps)-start)/(end-start)
    result = []
    for rig, q in zip(rigs, rotations, strict=True):
        a, b = q[lo], q[hi]
        interpolated = a + w[:, None, None]*(b-a)
        arm, forearm = [Rotation.from_quat(interpolated[:, j]) for j in range(2)]
        local = rig["shoulder"] + arm.apply(rig["upper"] + forearm.apply(rig["lower"]))
        parent = np.asarray(rig["parent"])
        world = local @ parent[:3, :3].T + parent[:3, 3]
        goal = rig["wrist"] + ease(times[:, None]/(len(q)-1))*delta
        result.append(np.linalg.norm(world-goal, axis=1))
    return np.asarray(result)


def compare(binary, folder):
    rows = read_session(folder / "重试")
    rigs = events(rows, "pair_rig")
    shot = json.loads((folder / "执行回执.json").read_bytes())["shot"]
    steps = 512
    grid = np.linspace(0, 1, steps+1)
    rotations = [solve(binary, rig, shot, grid) for rig in rigs]
    # 每个小区间中点只参与评估。选键时仅访问整数网格。
    validation = np.arange(steps*8, dtype=float)/8 + 1/16
    delta = np.asarray(shot["worldDelta"])
    trials = []
    for curve in ("ease", "linear"):
        choices = [0, steps]
        for count in range(2, 18):
            if count in (2, 3, 5, 9, 17):
                options = {"uniform": np.linspace(0, steps, count, dtype=int)}
                if count > 2:
                    options["adaptive"] = np.asarray(choices)
                for method, keys in options.items():
                    deviation = errors(rigs, rotations, delta, keys, validation, curve)
                    trials.append(dict(method=method, curve=curve, arm_keys_per_track=2*count-1,
                                       total_keys=4*(2*count-1)+3, outward_seconds=(keys/(2*steps)).tolist(),
                                       max_deviation_u=deviation.max(axis=1).tolist()))
            if count < 17:
                e = errors(rigs, rotations, delta, np.asarray(choices), np.arange(steps+1), curve).max(axis=0)
                e[choices] = -1
                choices.append(int(e.argmax()))
                choices.sort()
    return dict(mode="offline", solver_sha256=digest(binary), source_sha256=digest(folder / "重试/observations.jsonl"),
                training_points=len(grid), validation_points=len(validation), trials=trials)


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1]).resolve(), base / "09 双预设混合轨"),
                     indent=2, ensure_ascii=False, allow_nan=False))
