"""独立核对第26批 C++ 四肢求解的目标、关键帧和实际骨点。"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

from 全身求解 import DEFAULT, SOURCE, solve, editable
from 校验批采 import read_events, full_plan, require


def norm(x):
    return np.linalg.norm(x, axis=-1)


def measure(rows, request, prediction):
    playing = [r for r in rows if r.get("stage") == "playing"]
    start, = [r for r in rows if r.get("stage") == "start"]
    base = np.array([j[1] for j in start["actors"][0]["ik"]])
    tracks = {r["index"]: r for r in rows if r["event"] == "bulk_position"}
    require(set(tracks) == set(range(13)), "13 轨不完整")
    deltas = np.array([[k["delta"] for k in tracks[i]["keys"]] for i in range(13)]).transpose(1,0,2)
    replay = np.array([prediction["world_delta_u"][str(i)] for i in range(13)]).transpose(1,0,2)
    reproduction = float(norm(deltas - replay).max())
    require(np.isfinite(reproduction) and reproduction < 2e-5, f"原生键复算不符 {reproduction}")
    poses = base + deltas
    require(not np.any(deltas[:, [9,12]]), "支撑目标变化")
    lengths = np.array([[norm(base[i+1]-base[i]), norm(base[i+2]-base[i+1])] for i in (1,4,7,10)])
    segment_errors = []
    for i, ref in zip((1,4,7,10), lengths, strict=True):
        segment_errors.append(np.abs(norm(np.diff(poses[:, i:i+3], axis=1))-ref))
    segment_error = float(np.max(segment_errors))
    require(segment_error < 2e-5, "关键帧改变段长")
    desired = base[[1,4]] + np.asarray(request[:2])*lengths[:2].sum(axis=1)[:,None]
    peak = float(norm(poses[2,[3,6]]-desired).max())
    require(abs(peak-prediction["wrist_residual_u"][1]) < 2e-5, "请求与残差不符")
    times = np.array([r["clock"] for r in playing])
    index = np.minimum((2*times).astype(int), 3)
    x = np.minimum(2*times - index, 1)[:, None, None]
    interpolated = poses[index] + x*x*(3-2*x)*(poses[index+1]-poses[index])
    ik = [r["actors"][0]["ik"] for r in playing]
    targets, bones = [np.array([[j[f] for j in r] for r in ik]) for f in (1,3)]
    initial = np.array([j[3] for j in start["actors"][0]["ik"]])
    at = int(np.argmin(abs(times - 1)))
    axes = [3,6]
    def maximum(values):
        a,b = np.unravel_index(np.argmax(values), values.shape)
        return dict(u=float(values[a,b]), side=("L","R")[b],
                    frame=playing[a]["frame"], clock_s=playing[a]["clock"])
    return dict(frames=len(times), replay_u=reproduction, key_segment_error_u=segment_error,
                command_error_u=float(norm(interpolated-targets).max()),
                initial_outside_u=prediction["before_u"][1], adjusted_outside_u=peak,
                pelvis_delta_u=deltas[2,0].tolist(), requested_u=desired.tolist(),
                actual_nearest_frame=playing[at]["frame"], clock_s=float(times[at]),
                wrist_request_u=float(norm(bones[at,axes]-desired).max()),
                wrist_target_u=float(norm(bones[at,axes]-targets[at,axes]).max()),
                full_wrist_gap=maximum(norm(bones[:,axes]-targets[:,axes])),
                ankle_drift=maximum(norm(bones[:,[9,12]]-initial[[9,12]])),
                closure_u=float(norm(bones[-1]-initial).max()))


def evaluate(path, binary, goals):
    digest = hashlib.sha256()
    events = read_events(path, digest)
    build = next(events)
    require(build["goals"] == goals and build["hashes"][SOURCE.name] == hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "目标或原生源码变化")
    groups, rows = {}, []
    prediction = None
    for row in events:
        if row["event"] == "bulk_begin":
            rows = [row]
        elif rows:
            rows.append(row)
            if prediction is None and row.get("stage") == "before":
                initial = [j[1] for j in row["actors"][0]["ik"]]
                prediction = dict(editable(solve(binary, initial, goals)))
            if row["event"] == "bulk_end":
                name = row["name"]
                require(name not in groups and name in goals, "未知或重复目标")
                groups[name] = measure(rows, goals[name], prediction[name])
                rows = []
    require(groups.keys()==goals.keys() and not rows, "目标缺项")
    return dict(sha256=digest.hexdigest(), binary_sha256=build["hashes"]["solve.exe"], groups=groups)


def summary(samples):
    fields = ("initial_outside_u", "adjusted_outside_u", "wrist_request_u", "wrist_target_u",
              "replay_u", "key_segment_error_u", "command_error_u", "closure_u", "full_wrist_gap", "ankle_drift")
    metrics = {}
    for field in fields:
        def value(d):
            v = d[field]
            return v["u"] if isinstance(v,dict) else v
        k = max(samples, key=lambda name: value(samples[name]))
        metrics[field] = dict(median_u=float(np.median([value(v) for v in samples.values()])),
                              max_u=value(samples[k]), worst=k)
    return dict(groups=len(samples), frames=sum(v["frames"] for v in samples.values()), metrics=metrics)


def audit(batch, binary):
    goals = json.loads(DEFAULT.read_bytes())
    require({"native/"+k for k in goals} == full_plan("native").keys(), "原生动作清单不一致")
    jobs = {p.parent.relative_to(batch).as_posix(): evaluate(p,binary,goals)
            for p in sorted(batch.glob("*/*/native/observations.jsonl"))}
    require(jobs, "没有原生实播")
    cases = {k+"/"+name: g for k,job in jobs.items() for name,g in job["groups"].items()}
    return dict(scope="目标在本卡初始肩位置上按左右臂长分别缩放。实播采用最接近1秒的原帧，保留时钟。故意越界组单列。",
                goals_sha256=hashlib.sha256(DEFAULT.read_bytes()).hexdigest(),
                by_class={kind: summary({k:v for k,v in cases.items() if k.endswith("/beyond_reach")==outside})
                          for kind,outside in [("normal",False),("beyond_reach",True)]}, jobs=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("--binary",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(audit(args.batch,args.binary),ensure_ascii=False,allow_nan=False))
