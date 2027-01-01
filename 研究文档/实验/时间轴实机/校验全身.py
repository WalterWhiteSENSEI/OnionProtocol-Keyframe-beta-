"""按实测体型、原始输入与骨点，独立复算 whole 组。仅输出 JSON。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from 校验批采 import angle, distance, inspect, require

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "研究脚本/算法库"))
from kkai.timeline_native import guide_rotation


COUNTS = {f"whole/{kind}_{side}": n for kind, n in (("scan", 5), ("point", 21), ("grip", 30))
          for side in ("L", "R")}
COUNTS.update({"whole/handoff_LR": 43, "whole/handoff_RL": 43, "whole/bow_recover": 11, "whole/lift_both": 49})


def proportions(names, initial):
    def length(a, b):
        return np.linalg.norm(initial[names.index(a)] - initial[names.index(b)])

    torso = length("hips", "neck")
    arms = [length("arm00_" + s, "forearm01_" + s) + length("forearm01_" + s, "hand_" + s)
            for s in "LR"]
    require(min(torso, *arms) > 0, "骨段长度为零")
    gains = np.clip([.2828 / torso, .4628 / arms[0], .4628 / arms[1]], .9, 1.1)
    return dict(hip_neck_u=float(torso), left_arm_u=float(arms[0]), right_arm_u=float(arms[1]),
                gain=dict(zip(("torso", "L", "R"), gains.tolist())))


def expected_offsets(name, gain):
    """按登记的动作设计复算每个骨骼五键的相对局部欧拉角（度）。"""
    offsets = {}

    def add(bone, axis, degrees, weights):
        values = np.zeros((5, 3))
        values[1:4, axis] = np.clip(degrees, -30, 30) * np.asarray(weights)
        offsets[bone] = values

    kind, suffix = name.split("_", 1)
    if kind in ("bow", "grip", "lift"):
        scale = gain["torso"] * {"bow": 1, "grip": .35, "lift": .55}[kind]
        for bone, amount in (("spine01", 10), ("spine02", 6), ("neck", -5), ("head", -8)):
            add(bone, 0, amount * scale, (.35, 1, .55))
        add("waist01", 0, 13 * scale, (.7, 1, .3))
        for side in "LR":
            for bone, amount in (("thigh00", -12), ("leg01", 21), ("leg03", -9)):
                add(bone + "_" + side, 0, amount * scale, (.7, 1, .3))
    else:
        scale = gain["torso"] * (1 if suffix[-1] == "R" else -1)
        add("head", 1, 17 * scale, (1, .85, .25))
        add("neck", 1, 9 * scale, (1, .85, .25))
        add("spine02", 1, 8 * scale, (.25, 1, .55))
        add("spine01", 1, 5 * scale, (.25, 1, .55))
        add("waist01", 1, 4 * scale, (.1, .8, .6))
    sides = {"lift": "LR", "scan": "", "bow": ""}.get(kind, suffix)
    for i, side in enumerate(sides):
        sign = 1 if side == "R" else -1
        scale = sign * gain[side]
        lift, curl = (.6, 1, .45), (.1, 1, .75)
        if kind == "handoff":
            lift = ((1, .8, .2), (.2, .8, 1))[i]
            curl = ((1, .5, 0), (0, .5, 1))[i]
        add("shoulder_" + side, 2, 6 * scale, lift)
        if kind == "point":
            # 先对联合输入向量限幅，随后按 Studio 的 ZXY 顺序再转四元数。
            reach = scale * np.array([0., -22., 19.])
            reach *= min(1., 30. / np.linalg.norm(reach))
            offsets["arm00_" + side] = np.outer((0, *lift, 0), reach)
        else:
            add("arm00_" + side, 2, 17 * scale, lift)
        add("forearm01_" + side, 1, (-7 if kind == "point" else -29) * scale, lift)
        add("hand_" + side, 2, -6 * scale, curl)
        for finger in ("thumb", "index", "middle", "ring", "little"):
            if kind == "point" and finger == "index":
                continue
            for j in range(1, 4):
                amount = 12 if finger == "thumb" else (-28 if j == 2 else -19)
                add(f"{finger}0{j}_{side}", 1 if finger == "thumb" else 2, sign * amount, curl)
    return offsets


def playback(keys, seconds):
    """独立比较归一化四元数线性插值与球面插值，两者使用相同的实测时刻和缓动。"""
    step = np.clip(2 * seconds, 0, 4)
    left = np.minimum(step.astype(int), 3)
    u = step - left
    phase = u * u * (3 - 2 * u)
    a, b = keys[left], keys[left + 1]
    b = np.where(np.sum(a * b, axis=-1, keepdims=True) < 0, -b, b)
    linear = a + phase[:, None, None] * (b - a)
    linear /= np.linalg.norm(linear, axis=-1, keepdims=True)
    spherical = [Slerp(range(5), Rotation.from_quat(track))(left + phase).as_quat()
                 for track in keys.transpose(1, 0, 2)]
    return linear, np.stack(spherical, axis=1)


def measure(rows, bones):
    name = rows[0]["name"]
    samples = [r for r in rows if r["event"] == "bulk_sample"]
    tracks = [r for r in rows if r["event"] == "bulk_rotation"]
    names = [b["name"].removeprefix("cf_j_") for b in bones]
    frames = [s["actors"][0]["fk"] for s in samples]
    position = np.array([[b[1] for b in frame] for frame in frames])
    local = np.array([[b[3] for b in frame] for frame in frames])
    local /= np.linalg.norm(local, axis=-1, keepdims=True)
    euler = np.array([[b[0] for b in frame] for frame in frames])
    inputs = guide_rotation(euler.reshape(-1, 3)).as_quat().reshape(local.shape)
    body = proportions(names, position[0])
    offsets = expected_offsets(name, body["gain"])
    driven = [names.index(t["bone"].removeprefix("cf_j_")) for t in tracks]
    require({names[i] for i in driven} == offsets.keys(), name + " 驱动骨骼集合变化")
    idle = sorted(set(range(len(names))) - set(driven))
    # 未写轨子骨可以随父级运动。只对没有驱动祖先的骨点检查世界位移。
    ancestors = tuple(bones[i]["path"] + "/" for i in driven)
    fixed = [i for i in idle if not bones[i]["path"].startswith(ancestors)]

    initial = Rotation.from_quat(inputs[0, driven])
    registered = np.array([t["initial"] for t in tracks])
    require(angle(registered, inputs[0, driven]) < .001, name + " 注册时起姿变化")
    keys = np.array([[k["q"] for k in t["keys"]] for t in tracks]).transpose(1, 0, 2)
    keys /= np.linalg.norm(keys, axis=-1, keepdims=True)
    wanted = np.stack([offsets[names[i]] for i in driven], axis=1)
    target = np.stack([(initial * guide_rotation(v)).as_quat() for v in wanted])
    key_error = angle(keys, target)
    require(key_error < .001 and angle(keys, inputs[0, driven]) < 30.001, name + " 键偏转或限幅不符")

    times = np.array([s["clock"] for s in samples[2:-2]])
    linear, spherical = playback(keys, times)
    actual = inputs[2:-2, driven]
    anchors = np.abs(times[:, None] - np.array([.5, 1, 1.5])).argmin(axis=0)
    steps = np.diff(times)
    chord = np.linalg.norm(np.diff(local[2:-2, driven], axis=0), axis=-1)
    reverse = np.linalg.norm(local[3:-2, driven] + local[2:-3, driven], axis=-1)
    jump = np.degrees(4 * np.arcsin(np.minimum(chord, reverse) / 2))
    result = dict(key_error_deg=key_error, nlerp_input_deg=angle(actual, linear),
                  slerp_input_deg=angle(actual, spherical),
                  input_to_local_deg=angle(actual, local[2:-2, driven]),
                  nearest_key_time_s=float(np.max(np.abs(times[anchors] - [.5, 1, 1.5]))),
                  nearest_key_error_deg=angle(local[2:-2, driven][anchors], target[1:4]),
                  idle_input_deg=angle(inputs[:, idle], inputs[0, idle]),
                  idle_local_deg=angle(local[:, idle], local[0, idle]),
                  step_deg=float(jump.max()), speed_deg_s=float((jump / steps[:, None]).max()),
                  closed_local_deg=angle(local[-2], local[0]), closed_world_u=distance(position[-2], position[0]))
    if fixed:
        result["fixed_world_u"] = distance(position[:, fixed], position[0, fixed])
    excursions = {bone: distance(position[2:-2, names.index(bone)], position[0, names.index(bone)])
                  for bone in ("head", "hand_L", "hand_R")}
    # 以起姿中的双手左右轴、两脚踝到脚趾的水平投影确定本组的正方向。
    origin = position[0]
    right = origin[names.index("hand_R")] - origin[names.index("hand_L")]
    forward = sum(origin[names.index("toes_" + s)] - origin[names.index("leg03_" + s)] for s in "LR")
    right[1] = forward[1] = 0.
    right /= np.linalg.norm(right)
    forward /= np.linalg.norm(forward)
    kind, suffix = name.split("_", 1)
    if kind in ("scan", "point", "handoff"):
        for bone in ("head", "neck"):
            index = names.index(bone)
            q = Rotation.from_quat([frame[index][2] for frame in frames])
            facing = (q[2 + anchors[1]] * q[0].inv()).apply(forward)
            yaw = np.degrees(np.arctan2(facing @ right, facing @ forward))
            result[bone + "_toward_deg"] = float(yaw if suffix[-1] == "R" else -yaw)
            require(result[bone + "_toward_deg"] > 0, name + " 头颈转向与设计相反")
    if kind == "bow":
        head = names.index("head")
        result["bow_forward_u"] = float((position[2 + anchors[1], head] - origin[head]) @ forward)
        require(result["bow_forward_u"] > 0, "弯腰方向与设计相反")
    hands = {}
    for side in "LR":
        if "hand_" + side not in offsets:
            continue
        wrist = position[:, names.index("hand_" + side)]
        rise = wrist[2:-2, 1] - wrist[0, 1]
        # 这里量的是第三指节骨点到腕的距离，不代表指尖接触或握力。
        hands[side] = dict(rise_u=float(rise.max()), rise_time_s=float(times[rise.argmax()]))
        phase = anchors[1] if kind != "handoff" else anchors[0 if side == suffix[0] else 2]
        reach = wrist[2 + phase] - wrist[0]
        hands[side]["forward_at_grip_u"] = float(reach @ forward)
        require(reach[1] > 0, name + " 腕部未抬高")
        if kind == "point":
            finger = position[2 + phase, names.index("index03_" + side)] - wrist[2 + phase]
            hands[side]["index_forward_u"] = float(finger @ forward)
            hands[side]["index_side_u"] = float(finger @ right * (1 if side == "R" else -1))
            require(reach @ forward > 0 and finger @ forward > 0 and hands[side]["index_side_u"] > 0,
                    name + " 未向同侧前方指向")
        span = np.linalg.norm(position[:, names.index("thumb03_" + side)] -
                              position[:, names.index("middle03_" + side)], axis=1)
        hands[side]["thumb_middle_closure_u"] = float(span[0] - span[2 + phase])
        require(hands[side]["thumb_middle_closure_u"] > 0, name + " 拇指未向中指收拢")
        # 以两帧各自的腕部坐标系去除整体抬手，再看指节朝局部 -Y 的位移。
        selected = [0, 2 + phase]
        inverse = Rotation.from_quat([frames[j][names.index("hand_" + side)][2] for j in selected]).inv()
        bend = {}
        for digit in ("index", "middle", "ring", "little"):
            base = position[selected, names.index(digit + "01_" + side)]
            tip = position[selected, names.index(digit + "03_" + side)]
            old, new = inverse.apply(tip - base)[:, 1]
            bend[digit] = float(old - new)
            if kind != "point" or digit != "index":
                require(old > new, name + " 指节屈曲方向错误 " + digit + side)
        hands[side]["wrist_negative_y_u"] = bend
        for digit in ("index", "middle"):
            span = np.linalg.norm(position[:, names.index(digit + "03_" + side)] - wrist, axis=1)
            hands[side][digit + "_closure_u"] = float(span[0] - span[2:-2].min())
            if digit == "middle":
                hands[side]["closure_time_s"] = float(times[span[2:-2].argmin()])
    return body, dict(metrics=result, fixed_bones=len(fixed), excursion_u=excursions, hands=hands)


def analyze(path, manifest, task):
    # 先按通用协议核对原始事件、绑定、曲线、实播连续性和恢复，再从同一份日志复算。
    checked = inspect(path, manifest, task, COUNTS, None)
    require(checked["groups"].keys() == COUNTS.keys(), "全身动作组不完整")
    previous = None
    with path.open("rb") as stream:
        checked["capture_sha256"] = json.loads(next(stream))["hashes"]["批采全身.cs"]
        for line in stream:
            row = json.loads(line)
            if row["event"] == "bulk_actor":
                bones = row["bones"]
            if row["event"] == "bulk_begin":
                group = [row]
            elif row["event"] in ("bulk_rotation", "bulk_sample"):
                group.append(row)
            elif row["event"] == "bulk_end":
                body, values = measure(group, bones)
                checked.setdefault("body", body)
                summary = checked["groups"]["whole/" + row["name"]]
                summary.update(values)
                # 用实播前后的 start/after 比较衔接，不能让重置后的 restored 掩盖终态误差。
                first, last = [s["actors"][0]["fk"] for s in group if s.get("stage") in ("start", "after")]
                if previous is not None:
                    summary["metrics"]["join_world_u"] = distance(np.array([b[1] for b in first]),
                                                                   np.array([b[1] for b in previous]))
                    summary["metrics"]["join_local_deg"] = angle(np.array([b[3] for b in first]),
                                                                  np.array([b[3] for b in previous]))
                previous = last
    return checked


def verify(root):
    manifest = json.loads((root / "批次清单.json").read_bytes())
    jobs = [(p, part, profile) for profile, items in manifest["jobs"].items()
            for p, part in items if part == "whole"]
    require(len(set(jobs)) == len(jobs) and {n for n, _, _ in jobs} == set(range(6)), "人物不全或重复调度")
    reports, missing, errors = {}, [], {}
    maxima, totals = Counter(), Counter()
    ranges = {}
    for task in jobs:
        n, part, profile = task
        job = f"{profile}/P{n:02d}/{part}"
        path = root / job / "observations.jsonl"
        if not path.is_file():
            missing.append(job)
            continue
        try:
            result = analyze(path, manifest, task)
        except (OSError, KeyError, ValueError, TypeError, IndexError, StopIteration) as exc:
            errors[job] = f"{type(exc).__name__}: {exc}"
            continue
        reports[job] = result
        for group in result["groups"].values():
            m = group["metrics"]
            totals.update(groups=1, frames=group["frames"], tracks=group["tracks"], keys=group["keys"],
                          nlerp_smaller=int(m["nlerp_input_deg"] < m["slerp_input_deg"]))
            for name, value in m.items():
                maxima[name] = max(maxima[name], value)
                if name in ("head_toward_deg", "neck_toward_deg", "bow_forward_u"):
                    ranges.setdefault(name, []).append(value)
            for hand in group["hands"].values():
                for field in ("rise_u", "thumb_middle_closure_u", "index_forward_u", "index_side_u"):
                    if field in hand:
                        ranges.setdefault(field, []).append(hand[field])
                if "index_forward_u" in hand:
                    ranges.setdefault("point_wrist_forward_u", []).append(hand["forward_at_grip_u"])
                for digit, value in hand["wrist_negative_y_u"].items():
                    if digit != "index" or "index_forward_u" not in hand:
                        ranges.setdefault("curl_wrist_negative_y_u", []).append(value)
    if len({job["capture_sha256"] for job in reports.values()}) > 1:
        errors["批采全身.cs"] = "采集动作版本不一致"
    directions = {field: dict(n=len(vals), minimum=min(vals), maximum=max(vals))
                  for field, vals in ranges.items()}
    return dict(complete=not missing and not errors, expected_jobs=len(jobs), checked_jobs=len(reports),
                missing=missing, errors=errors, totals=totals, maxima=maxima, directions=directions, jobs=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    result = verify(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    sys.exit(0 if result["complete"] else 1)
