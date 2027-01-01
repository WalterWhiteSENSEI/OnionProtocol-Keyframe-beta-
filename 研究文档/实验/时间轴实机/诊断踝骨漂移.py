"""第 25 批探索性踝骨 Y 漂移模型。固定公式后再测试支撑、迈步与转身。"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from 校验批采 import planned, read_events, require


def motions(path, job):
    digest = hashlib.sha256()
    name = None
    for row in read_events(path, digest):
        if row["event"] == "bulk_begin" and row["group"] in ("weight", "sit", "plant", "walk"):
            name = row["group"] + "/" + row["name"]
            frames = []
        if name and row["event"] == "bulk_sample" and row["stage"] in ("start", "playing"):
            require(row["actors"][0]["person"] == job["actors"][0]["person"], name)
            frames.append(row)
        if name and row["event"] == "bulk_end":
            require(len(frames) == job["groups"][name]["frames"] + 1 and frames[0]["stage"] == "start", name)
            yield name, frames
            name = None
    require(digest.hexdigest() == job["sha256"], "实测文件摘要不符")


def transverse(u, v, length):
    y = v[:, 1] - np.sum(u * v, axis=1) * u[:, 1]
    return length * (y - y[0])


def signals(frames, index):
    states = [f["actors"][0]["ik"] for f in frames]

    def series(i, field):
        return np.asarray([s[index + i][field] for s in states])

    hip, knee, goal = [series(i, 1) for i in range(3)]
    require(np.all(goal == goal[0]), "支撑踝目标移动")
    a = np.linalg.norm(hip[0] - knee[0])
    b = np.linalg.norm(knee[0] - goal[0])
    length = a + b
    reach = goal - hip
    distance = np.linalg.norm(reach, axis=1)
    require(min(a, b) > 0 and np.all(distance > 0), "退化的腿链")
    axis = reach / distance[:, None]
    pole = np.array([0., 0., 1.]) - axis * axis[:, 2:3]
    require(np.all(np.linalg.norm(pole, axis=1) > 0), "极向量退化")
    pole /= np.linalg.norm(pole, axis=1)[:, None]
    along = (distance**2 + a*a - b*b) / (2*distance)
    radius = np.sqrt(np.maximum(0., a*a - along**2))
    thigh = along[:, None] * axis + radius[:, None] * pole
    target = transverse(thigh/a, (reach-thigh)/b, length)
    # 使用同一帧的实测旋转作事后对照，不能作为事前预测。
    u, v = [Rotation.from_quat(series(i, 4)).apply([0, -1, 0]) for i in (0, 1)]
    measured = transverse(u, v, length)
    ankle = series(2, 3)
    y = ankle[:, 1] - ankle[0, 1]
    outside = (distance > length) | (distance < abs(a-b))
    return np.column_stack([y, target, measured])[1:], int(outside.sum())


def scores(samples):
    y = samples[:, 0]
    residual = np.column_stack([y, y[:, None] - samples[:, 1:]])
    return {name: dict(rmse_u=float(np.sqrt(np.mean(e*e))), max_abs_u=float(np.max(abs(e))))
            for name, e in zip(("zero", "target_only", "measured_axes"), residual.T, strict=True)}


def split(name):
    if name in ("sit/deep_rise", "sit/seat_hold"):
        return "sit"
    if name.startswith("plant/"):
        return "plant"
    if name.startswith("walk/"):
        return "turn" if name.startswith("walk/turn") else "step"
    return "train"


def support(name):
    if name.startswith("plant/stand"):
        return name[-1]
    if name.startswith("walk/"):
        return "R" if name.endswith("_L") else "L"
    return "LR"


def summarize(parts):
    samples = np.concatenate(parts)
    return dict(ankle_frames=len(samples), scores=scores(samples))


def audit(root):
    raw = (root / "采集验收.json").read_bytes()
    meta = json.loads(raw)
    require(meta["complete"], "采集不完整")
    cards = {}
    pooled = {key: [] for key in ("sit", "plant", "step", "turn")}
    for i in range(6):
        key = f"ABMX与FKIK/P{i:02}/contact"
        job = meta["jobs"][key]
        expected = {a for a in planned("contact", i) if not a.startswith(("touch/", "duo/"))}
        train, tests = [], {}
        for name, frames in motions(root / key / "observations.jsonl", job):
            expected.remove(name)
            for side in support(name):
                data, outside = signals(frames, 7 if side == "L" else 10)
                require(not outside, key + "/" + name + " 超出起始 IK 段长可达范围")
                if split(name) == "train":
                    train.append(data)
                else:
                    tests[name, side] = data
        require(not expected, key + " 缺少动作")
        train = np.concatenate(train)
        x, y = train[:, 1:], train[:, 0]
        gain = x.T @ y / (x*x).sum(axis=0)
        by_set = {s: [] for s in pooled}
        cases = {}
        for (name, side), data in tests.items():
            predicted = data * np.r_[1., gain]
            by_set[split(name)].append(predicted)
            pooled[split(name)].append(predicted)
            peak = np.argmax(abs(data[:, 0]))
            cases[name + "/" + side] = dict(frames=len(data), actual_peak_y=float(data[peak, 0]),
                                             predicted_at_peak=float(predicted[peak, 1]), scores=scores(predicted))
        cards[key] = dict(sha256=job["sha256"], target_gain=float(gain[0]), axes_gain=float(gain[1]),
                          train_ankle_frames=len(train), tests={k: summarize(v) for k, v in by_set.items()}, cases=cases)
    pooled["support"] = pooled["plant"] + pooled["step"] + pooled["turn"]
    return dict(acceptance_sha256=hashlib.sha256(raw).hexdigest(),
                scope="每卡双侧共用系数。weight 与 lower_rise 拟合，deep_rise 与 seat_hold 留出，选模型时已查看结果。固定公式后再对支撑、迈步与转身检验。转身仍取 +Z。",
                formula="a,b 为初始 IK 目标段长。沿髋踝目标轴、+Z 极向解析两段单位方向 u,v。f=(v-dot(u,v)u).y，dy=k(a+b)(f-f0)。实测轴对照用大腿和小腿世界旋转乘局部 -Y。",
                units="世界 Y 相对 start 位移，U。每行一个踝的一个 playing 帧，按帧加权，双侧相关。",
                pooled={k: summarize(v) for k, v in pooled.items()}, cards=cards)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    print(json.dumps(audit(parser.parse_args().batch), ensure_ascii=False, allow_nan=False))
