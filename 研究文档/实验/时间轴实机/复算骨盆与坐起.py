"""第 25 批双脚固定的平移、下蹲与回升。所有距离均为世界单位 U。"""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

from 校验批采 import check_group, planned, read_events, require


def norm(v):
    return np.linalg.norm(v, axis=-1)


def evaluate(rows, cast, receipt):
    require(check_group(rows, cast, 13) == receipt, "实播数据与逐组验收不一致")
    tracks = {r["index"]: r for r in rows if r["event"] == "bulk_position"}
    require(set(tracks) == set(range(13)) and
            [tracks[i]["bone"] for i in (0, 9, 12)] == ["cf_j_hips", "cf_j_leg03_L", "cf_j_leg03_R"],
            "骨盆或踝骨绑定不符")
    for i in (9, 12):
        require(all(k["delta"] == [0, 0, 0] for k in tracks[i]["keys"]), "双踝目标有位移键")
    samples = [r for r in rows if r["event"] == "bulk_sample" and r["stage"] in ("start", "playing")]
    play = samples[1:]
    clock = np.array([r["clock"] for r in play])
    # 五键间隔 0.5 秒，各段两端切线为零，末键之后钳位。
    u = np.clip(2 * clock, 0, 4)
    i = np.minimum(u.astype(int), 3)
    x = (u - i)[:, None]
    keys = np.array([k["delta"] for k in tracks[0]["keys"]])
    plan = keys[i] + x*x*(3 - 2*x) * (keys[i+1] - keys[i])
    ik = [r["actors"][0]["ik"] for r in samples]
    target, bone = [np.array([[a[j][c] for j in (0, 9, 12)] for a in ik]) for c in (1, 3)]
    dt, db = target[1:] - target[0], bone[1:] - bone[0]
    hips_t, hips_b = dt[:, 0], db[:, 0]
    tracking = hips_b - hips_t
    # 股根、膝、踝实测折线可随姿态变化。仅用 start 的两段长度检验固定长度模型。
    legs = np.array([[[a[j][3] for j in (s, s+1, s+2)] for s in (7, 10)] for a in ik])
    segments = norm(np.diff(legs, axis=2))
    lengths = segments.sum(axis=2)
    reach = norm(target[1:, 1:] - legs[1:, :, 0])
    outer = lengths[0]
    inner = np.abs(segments[0, :, 0] - segments[0, :, 1])
    metrics = {
        "chain_length_change": np.abs(lengths[1:] - outer),
        "outside_start_reach": np.maximum(0, np.maximum(reach - outer, inner - reach)),
        "plan_target_error": norm(hips_t - plan),
        "target_horizontal": norm(hips_t[:, [0, 2]]),
        "bone_horizontal": norm(hips_b[:, [0, 2]]),
        "target_drop": -hips_t[:, 1],
        "bone_drop": -hips_b[:, 1],
        "raw_gap": norm(bone[1:, 0] - target[1:, 0]),
        "displacement_error": norm(tracking),
        "horizontal_error": norm(tracking[:, [0, 2]]),
        "vertical_error": np.abs(tracking[:, 1]),
        "ankle_target_drift": norm(dt[:, 1:]),
        "ankle_horizontal": norm(db[:, 1:, [0, 2]]),
        "ankle_vertical": np.abs(db[:, 1:, 1]),
    }

    def peak(values):
        at = np.unravel_index(values.argmax(), values.shape)
        f = at[0]
        point = dict(u=float(values[at]), frame=play[f]["frame"], clock_s=play[f]["clock"])
        if len(at) == 2:
            side = at[1]
            point.update(side=("L", "R")[side], start_length_u=float(outer[side]),
                         length_u=float(lengths[f+1, side]), hip_to_target_u=float(reach[f, side]),
                         ankle_delta_u=db[f, side+1].tolist())
        return point

    return dict(frames=len(play), start_frame=samples[0]["frame"],
                initial_offset_u=(bone[0, 0] - target[0, 0]).tolist(),
                peaks={k: peak(v) for k, v in metrics.items()},
                final_bone_shift_u=float(norm(hips_b[-1])))


def summarize(clips):
    stats = {}
    for metric in next(iter(clips.values()))["peaks"]:
        peaks = {k: v["peaks"][metric] for k, v in clips.items()}
        worst = max(peaks, key=lambda k: peaks[k]["u"])
        stats[metric] = dict(median_u=median(v["u"] for v in peaks.values()),
                             worst=dict(clip=worst, **peaks[worst]))
    return dict(groups=len(clips), frames=sum(v["frames"] for v in clips.values()), peaks=stats)


def analyze(batch):
    receipt = (batch / "采集验收.json").read_bytes()
    report = json.loads(receipt)
    require(report["complete"], "采集未完")
    clips, sources = {}, {}
    for person in range(6):
        job = f"ABMX与FKIK/P{person:02}/contact"
        item = report["jobs"][job]
        expected = {k for k in planned("contact", person) if k.startswith(("weight/", "sit/"))}
        digest = hashlib.sha256()
        cast, rows = [], []
        for r in read_events(batch / job / "observations.jsonl", digest):
            event = r["event"]
            if event == "build":
                require(r["person"] == person and r["source"] == item["actors"][0]["source"], job)
                continue
            require(r["session"] == item["session"], job)
            if event == "bulk_actor":
                cast.append(r)
            if event == "bulk_begin" and r["group"] in ("weight", "sit"):
                require(not rows and [a["person"] for a in cast] == [a["person"] for a in item["actors"]], job)
                key = r["group"] + "/" + r["name"]
                expected.remove(key)
                rows.append(r)
            elif rows:
                rows.append(r)
                if event == "bulk_end":
                    clips[job + "/" + key] = evaluate(rows, cast, item["groups"][key])
                    rows = []
        require(not rows and not expected and digest.hexdigest() == item["sha256"], job)
        sources[job] = digest.hexdigest()
    return dict(acceptance_sha256=hashlib.sha256(receipt).hexdigest(), sources=sources,
                convention="世界坐标 U。各自扣 start 后统计 playing，下降为 -Y，双踝取两侧最大。raw_gap 保留初始偏差。chain 为股根到膝再到踝的折线，outside_start_reach 按初始两段长计算到可达区间的距离。骨盆不代表质心，场景无椅面。",
                by_group={k: summarize({p: v for p, v in clips.items() if p.split('/')[3] == k})
                          for k in ("weight", "sit")}, clips=clips)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    print(json.dumps(analyze(parser.parse_args().batch), ensure_ascii=False, allow_nan=False))
