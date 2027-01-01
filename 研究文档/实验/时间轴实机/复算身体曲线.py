"""由第 25 批 body 原始逐帧采样复算主动 FK 控制器和骨骼局部旋转。"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from 校验实播 import guide_rotation
from 校验批采 import read_events, require, schedule


def expected_rotation(keys, times):
    """按出发键的 Hermite 曲线重映射段内时钟，再沿相邻四元数的短弧插值。"""
    grid = np.array([k["t"] for k in keys])
    q = np.array([k["q"] for k in keys])
    require(np.array_equal(grid, [0, .5, 1, 1.5, 2]) and q.shape == (5, 4) and
            np.all(abs(np.linalg.norm(q, axis=1) - 1) < 1e-5), "旋转键时刻或四元数异常")
    segment = np.searchsorted(grid, times, side="right").clip(1, len(grid) - 1) - 1
    start = grid[segment]
    duration = grid[segment + 1] - start
    u = ((times - start) / duration).clip(0, 1)
    curves = np.array([k["curve"] for k in keys])
    require(curves.shape == (5, 2, 4) and np.isfinite(curves).all() and
            np.all(curves[:, :, :2] == [[0, 0], [1, 1]]), "只支持两端为 (0,0) 和 (1,1) 的段内曲线")
    # [time, value, inTangent, outTangent]
    outgoing = curves[segment, 0, 3]
    incoming = curves[segment, 1, 2]
    ease = u*u*(3 - 2*u) + outgoing*u*(1 - u)**2 + incoming*u*u*(u - 1)
    require(np.all((0 <= ease) & (ease <= 1)), "曲线权重超出区间")
    spherical = Slerp(grid, Rotation.from_quat(q))(start + duration * ease)
    # 与双预设实验一致，再用同四元数半球的归一化线性插值作对照。
    a, b = q[segment], q[segment + 1]
    b[np.sum(a * b, axis=1) < 0] *= -1
    linear = Rotation.from_quat(a + ease[:, None] * (b - a))
    return spherical, linear


def angle(a, b):
    # 相对旋转的主角度属于 [0,180]，q 和 -q 给出同一结果。
    return np.degrees((a.inv() * b).magnitude())


def track_metrics(track, index, samples, clocks):
    values = [sample["actors"][0]["fk"][index] for sample in samples]
    inputs = guide_rotation([v[0] for v in values])
    local = Rotation.from_quat([v[3] for v in values])
    spherical, linear = expected_rotation(track["keys"], clocks[1:])
    dt = np.diff(clocks)
    input_step = angle(inputs[:-1], inputs[1:])
    local_step = angle(local[:-1], local[1:])
    input_delta = inputs[0].inv() * inputs[1:]
    local_delta = local[0].inv() * local[1:]
    return {
        "slerp_error_deg": angle(spherical, inputs[1:]),
        "nlerp_error_deg": angle(linear, inputs[1:]),
        "local_delta_error_deg": angle(input_delta, local_delta),
        "input_excursion_deg": np.degrees(input_delta.magnitude()),
        "local_excursion_deg": np.degrees(local_delta.magnitude()),
        "input_step_deg": input_step,
        "local_step_deg": local_step,
        "input_speed_deg_s": input_step / dt,
        "local_speed_deg_s": local_step / dt,
        "input_closure_deg": angle(inputs[:1], inputs[-1:]),
        "local_closure_deg": angle(local[:1], local[-1:]),
    }


def measure(rows, actor, verified):
    first, last = rows[0], rows[-1]
    tracks = [r for r in rows if r["event"] == "bulk_rotation"]
    samples = [r for r in rows if r["event"] == "bulk_sample" and r["stage"] in ("start", "playing")]
    times = np.array([s["clock"] for s in samples])
    frames = np.array([s["frame"] for s in samples])
    dt = np.diff(times)
    require(len(tracks) == first["tracks"] == verified["tracks"] and
            len(dt) == last["frames"] == verified["frames"] and
            samples[0]["stage"] == "start" and times[0] == 0 and times[-2] < 2 <= times[-1] and
            np.all(dt > 0) and np.all(np.diff(frames) == 1), "轨数、采样时钟或帧序异常")
    require(all(len(s["actors"]) == 1 and s["actors"][0]["person"] == actor["person"] for s in samples),
            "人物身份变化")
    peaks = {}
    for track in tracks:
        index, = [i for i, bone in enumerate(actor["bones"]) if bone["guide"] == track["guide"]]
        bone = actor["bones"][index]
        require(track["person"] == actor["person"] and bone["active"] and bone["name"] == track["bone"] and
                track["model"] == "guideObjectRot", "控制器绑定错误")
        for metric, series in track_metrics(track, index, samples, times).items():
            require(np.isfinite(series).all(), "非有限值 " + metric)
            i = int(np.argmax(series))
            value = float(series[i])
            if metric in peaks and value <= peaks[metric]["value"]:
                continue
            # 每个步进量对应终点帧，闭合误差仅比较末帧和 start。
            end = len(dt) if "closure" in metric else i + 1
            peak = dict(value=value, bone=track["bone"], guide=track["guide"],
                        frame=int(frames[end]), clock_s=float(times[end]))
            if "step" in metric or "speed" in metric:
                peak["dt_s"] = float(dt[end - 1])
            peaks[metric] = peak
    return dict(group=first["group"], frames=len(dt), tracks=len(tracks),
                track_samples=len(dt) * len(tracks), max_dt_s=float(dt.max()), peaks=peaks)


def read_job(path, accepted, plan):
    checksum = hashlib.sha256()
    rows = read_events(path, checksum)
    build, start = next(rows), next(rows)
    require(build["part"] == "body" and start["session"] == accepted["session"], "验收会话不符")
    pending, groups = [], {}
    actor = None
    for row in rows:
        if row["event"] == "bulk_actor":
            actor = row
        elif row["event"] == "bulk_begin":
            pending = [row]
        elif row["event"] == "bulk_end":
            name = row["group"] + "/" + row["name"]
            require(name not in groups and name in plan and pending[0]["tracks"] == plan[name], "组别或轨数错误")
            groups[name] = measure(pending + [row], actor, accepted["groups"][name])
            pending = []
        elif pending:
            pending.append(row)
    require(checksum.hexdigest() == accepted["sha256"], str(path) + " 与采集验收 SHA-256 不符")
    require(groups.keys() == plan.keys() == accepted["groups"].keys(), "动作组不完整")
    return groups


def summarize(clips):
    peaks = {}
    for name, clip in clips.items():
        for metric, peak in clip["peaks"].items():
            if metric not in peaks or peak["value"] > peaks[metric]["value"]:
                peaks[metric] = dict(peak, clip=name)
    return dict(groups=len(clips), frames=sum(c["frames"] for c in clips.values()),
                tracks=sum(c["tracks"] for c in clips.values()),
                track_samples=sum(c["track_samples"] for c in clips.values()),
                max_dt_s=max(c["max_dt_s"] for c in clips.values()), peaks=peaks)


def audit(root):
    raw = (root / "采集验收.json").read_bytes()
    accepted = json.loads(raw)
    require(accepted["complete"], "批次采集验收未完成")
    clips, hashes = {}, {}
    for (person, part, profile), plan in schedule().items():
        if part != "body":
            continue
        job = f"{profile}/P{person:02d}/{part}"
        info = accepted["jobs"][job]
        groups = read_job(root / job / "observations.jsonl", info, plan)
        hashes[job] = info["sha256"]
        clips.update({job + "/" + name: clip for name, clip in groups.items()})
    require(len(clips) == 144 and len(hashes) == 6, "身体动作数量异常")
    by_group = {}
    for group in sorted({c["group"] for c in clips.values()}):
        total = summarize({k: c for k, c in clips.items() if c["group"] == group})
        require(all(total[k] == accepted["by_group"][group][k] for k in ("groups", "frames", "tracks")),
                group + " 分组统计与验收不符")
        by_group[group] = total
    return dict(acceptance_sha256=hashlib.sha256(raw).hexdigest(), sources=hashes,
                scope="body 主动轨，start 为参考，统计 playing 帧。步进角除以相邻 Timeline 时差，末键后取末值。",
                convention="Unity ZXY，段内 Hermite + 短弧 Slerp 与 Nlerp 对照，局部变化 q(start)^-1 q(t)，角差取主角度。",
                summary=summarize(clips), by_group=by_group, clips=clips)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(audit(parser.parse_args().root), ensure_ascii=False, allow_nan=False, indent=2))
