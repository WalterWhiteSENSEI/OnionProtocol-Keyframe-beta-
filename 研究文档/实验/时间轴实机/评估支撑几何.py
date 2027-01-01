"""离线估计第25批接触动作和第26批 lower 动作的支撑几何与运动变化。"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys

import numpy as np

from 校验批采 import planned, read_events, require


CENTER_WEIGHTS = [
    ("head_neck", 0.081, ("cf_j_neck", "cf_j_head")),
    ("trunk", 0.497, ("cf_j_hips", "cf_j_spine02")),
]
for side in ("_L", "_R"):
    CENTER_WEIGHTS.extend([
        ("upper_arm" + side, 0.028, ("cf_j_arm00" + side, "cf_j_forearm01" + side)),
        ("forearm" + side, 0.016, ("cf_j_forearm01" + side, "cf_j_hand" + side)),
        ("hand" + side, 0.006, ("cf_j_hand" + side,)),
        ("thigh" + side, 0.100, ("cf_j_thigh00" + side, "cf_j_leg01" + side)),
        ("shank" + side, 0.0465, ("cf_j_leg01" + side, "cf_j_leg03" + side)),
        ("foot" + side, 0.0145, ("cf_j_leg03" + side, "cf_j_toes" + side)),
    ])
FOOT_BONES = {"L": ("cf_j_leg03_L", "cf_j_toes_L"), "R": ("cf_j_leg03_R", "cf_j_toes_R")}
CONTACT_GROUPS = ("weight", "sit", "walk", "plant")
GROUP_ORDER = {"weight": 0, "sit": 1, "walk": 2, "plant": 3, "lower": 4}
LOWER_ACTIONS = ("sit", "squat", "stand_L", "stand_R", "turn_L", "turn_R",
                 "forward_stop", "side_L", "side_R")
LOWER_GROUPS = {f"{action}_{variant}": 13
                for action in LOWER_ACTIONS for variant in ("raw", "fix")}
METRICS = ("support_span_u", "support_lateral_u", "min_support_radius_u",
           "support_segment_distance_u", "geometric_center_speed_u_s")
METRIC_UNITS = {"support_span_u": "U", "support_lateral_u": "U",
                "min_support_radius_u": "U", "support_segment_distance_u": "U",
                "geometric_center_speed_u_s": "U/s"}
CONVENTIONS = [
    "中心为分段几何近似，不是质量质心；权重是实验假设，不代表真实人体质量分布。各段取末定义骨点的几何中点，手取手骨点；权重合计 1。",
    "支撑点取各支撑侧 cf_j_leg03 与 cf_j_toes 中点；单支撑退化为点，双支撑为两点线段。所有支撑几何先投影到世界 XZ 平面。",
    "支撑线段横向距离：双支撑时中心投影到支撑线（无限延长线）的水平垂直距离；单支撑时取到支撑点的距离。支撑跨度：支撑线段本身在 XZ 平面的长度。",
    "最小所需支撑半径：以几何中心投影为圆心、包含全部支撑点的最小圆半径（双支撑取中心到最远支撑点的距离；单支撑取中心到支撑点的距离）。另列支撑线段胶囊半径：中心投影到有限支撑线段的最短水平距离，用于区分“圆覆盖支撑点”和“中心离开支撑线段”的两种口径。",
    "第25批 weight/sit 及 plant/both_fixed 为双支撑；plant/stand_L/R 取同名侧；walk/step 与 walk/turn 的后缀是摆动侧，支撑取对侧。",
    "第26批 lower 按 批采下肢.cs：sit/squat 双支撑；stand_L/R 同名支撑；turn_L/R 取对侧；side_L、side_R、forward_stop 的 lead/trail 由 StepAndStop 的 9/12 索引决定，0<=clock<1.0 由 trail 支撑，clock>=1.0 由 lead 支撑。落地瞬间不另列双支撑相位。",
    "速度用几何中心三维位移除以相邻样本实际 clock 差，start 作为首帧的前一个样本；不插值、不填充、不设通过/失败阈值。",
    "支撑切换为相邻采样帧之间支撑侧集合发生变化的次数；start 也作为首个参考。最坏组并列时按 P00→P05、同人按日志读取顺序取首项。",
]


def opposite(side):
    return "R" if side == "L" else "L"


def phase(start, end, support, swing, rule):
    return {"clock_from_s": start, "clock_to_s": end,
            "support": list(support), "swing": list(swing), "rule": rule}


def support_phases(group, name):
    if group in ("weight", "sit"):
        return [phase(0.0, 2.0, ("L", "R"), (), "双腿固定支撑")]
    if group == "plant":
        if name == "both_fixed":
            return [phase(0.0, 2.0, ("L", "R"), (), "both_fixed 双侧支撑")]
        require(name in ("stand_L", "stand_R"), name + " 支撑侧无法识别")
        side = name[-1]
        return [phase(0.0, 2.0, (side,), (opposite(side),), "stand 后缀为支撑侧")]
    if group == "walk":
        require(name.startswith(("step_", "turn_")) and name[-1] in ("L", "R"),
                name + " 摆动侧无法识别")
        swing = name[-1]
        support = opposite(swing)
        return [phase(0.0, 2.0, (support,), (swing,), "step/turn 后缀为摆动侧")]
    if group == "lower":
        require(name.endswith(("_raw", "_fix")), name + " 变体后缀无效")
        base = name[:-4]
        if base in ("sit", "squat"):
            return [phase(0.0, 2.0, ("L", "R"), (), "sit/squat 双腿支撑")]
        if base.startswith("stand_"):
            require(base[-1] in ("L", "R"), base + " 支撑侧无法识别")
            return [phase(0.0, 2.0, (base[-1],), (opposite(base[-1]),), "stand 后缀为支撑侧")]
        if base.startswith("turn_"):
            require(base[-1] in ("L", "R"), base + " 摆动侧无法识别")
            return [phase(0.0, 2.0, (opposite(base[-1]),), (base[-1],), "turn 后缀为摆动侧")]
        if base in ("side_L", "side_R", "forward_stop"):
            lead = "R" if base == "forward_stop" else base[-1]
            trail = opposite(lead)
            return [phase(0.0, 1.0, (trail,), (lead,), "StepAndStop 前段：后脚支撑"),
                    phase(1.0, 2.0, (lead,), (trail,), "StepAndStop 后段：前脚支撑")]
        raise ValueError("未知 lower 动作 " + base)
    raise ValueError("未知支撑组 " + group + "/" + name)


def support_at(phases, clock):
    for item in phases:
        if clock < item["clock_to_s"]:
            return tuple(item["support"])
    return tuple(phases[-1]["support"])


def validate_model():
    require(abs(sum(weight for _, weight, _ in CENTER_WEIGHTS) - 1.0) < 1e-12, "中心权重和不为 1")
    require(len(CENTER_WEIGHTS) == 14, "中心模型段数异常")


def model_description():
    return {
        "kind": "segmented_geometric_center_approximation",
        "is_true_center_of_mass": False,
        "weights_are_experimental_assumptions": True,
        "warning": "这些权重只是可复现的实验假设，不是人体实测质量或真实质心。",
        "weight_sum": sum(weight for _, weight, _ in CENTER_WEIGHTS),
        "segments": [{"name": name, "weight": weight, "bones": list(bones),
                      "segment_center": "bone midpoint" if len(bones) > 1 else "bone point"}
                     for name, weight, bones in CENTER_WEIGHTS],
    }


def support_description():
    return {
        "support_point": "midpoint of cf_j_leg03 and cf_j_toes for each support side",
        "segment": "one support side is a point; two sides form a horizontal XZ line segment",
        "line_lateral": "distance from center XZ projection to the infinite support line; point distance for single support",
        "minimum_radius": "smallest radius about the center XZ projection containing all selected support points",
        "segment_distance": "distance from center XZ projection to the finite support segment or point",
        "phase_source": "第25批按批采接触.cs；第26批 lower 按批采下肢.cs 的 Stance/StepAndStop",
        "phase_assumption": "只列主要支撑相位；落地瞬间不另列双支撑。support_phases 给出区间。",
    }


def bone_indices(actor):
    names = [bone["name"] for bone in actor["bones"]]
    require(len(names) == len(set(names)), "主角骨名重复")
    required = {bone for _, _, bones in CENTER_WEIGHTS for bone in bones}
    require(required <= set(names), "主角缺少中心模型骨点")
    return {name: names.index(name) for name in names}


def primary_weights(actor):
    indices = bone_indices(actor)
    weights = np.zeros(len(actor["bones"]), dtype=float)
    for _, weight, bones in CENTER_WEIGHTS:
        share = weight / len(bones)
        for name in bones:
            weights[indices[name]] += share
    require(abs(float(weights.sum()) - 1.0) < 1e-12, "主角中心权重和不为 1")
    return weights


def frame_geometry(sample_actor, weights, indices):
    fk = sample_actor["fk"]
    require(len(fk) == len(weights), "FK 骨点数与主角不符")
    points = np.asarray([item[1] for item in fk], dtype=float)
    require(points.shape == (len(weights), 3) and np.isfinite(points).all(), "FK 骨点非有限")
    center = weights @ points
    feet = {side: (points[indices[bones[0]]] + points[indices[bones[1]]]) * 0.5
            for side, bones in FOOT_BONES.items()}
    return center, feet


def group_rows(rows, action, expected_tracks):
    begin, end = rows[0], rows[-1]
    require(begin["event"] == "bulk_begin" and end["event"] == "bulk_end" and
            begin["group"] + "/" + begin["name"] == action == end["group"] + "/" + end["name"] and
            begin["tracks"] == expected_tracks and end["tracks"] == 0, action + " 组边界或轨数不符")
    samples = [row for row in rows if row["event"] == "bulk_sample"]
    frames = end["frames"]
    require([sample["stage"] for sample in samples] ==
            ["before", "start"] + ["playing"] * frames + ["after", "restored"], action + " 阶段不完整")
    require(all(sample["tracks"] == (0 if sample["stage"] in ("before", "restored") else expected_tracks) and
                sample["playing"] == (sample["stage"] == "playing") for sample in samples), action + " 轨数或播放状态不符")
    return samples, begin, end


def center_speed(sequence, centers, label):
    clock = np.asarray([sample["clock"] for sample in sequence], dtype=float)
    require(np.isfinite(clock).all() and np.all(np.diff(clock) > 0), label + " 时钟不递增")
    centers = np.asarray(centers, dtype=float)
    require(centers.shape == (len(sequence), 3) and np.isfinite(centers).all(), label + " 中心非有限")
    speed = np.linalg.norm(np.diff(centers, axis=0), axis=1) / np.diff(clock)
    require(np.isfinite(speed).all(), label + " 速度非有限")
    return speed, clock, centers


def support_line(center, points):
    center_xz = center[[0, 2]]
    distances = [float(np.linalg.norm(center_xz - point)) for point in points]
    if len(points) == 1:
        return 0.0, distances[0], distances[0], distances[0]
    p0, p1 = points
    delta = p1 - p0
    span = float(np.linalg.norm(delta))
    if span < 1e-12:
        return 0.0, distances[0], distances[0], distances[0]
    lateral = abs(float(delta[0] * (center_xz[1] - p0[1]) - delta[1] * (center_xz[0] - p0[0]))) / span
    envelope = max(distances)
    t = float(np.clip(np.dot(center_xz - p0, delta) / np.dot(delta, delta), 0.0, 1.0))
    closest = p0 + t * delta
    segment_distance = float(np.linalg.norm(center_xz - closest))
    return span, lateral, envelope, segment_distance


def metric_peak(values, samples, evidence):
    values = np.asarray(values, dtype=float)
    require(len(values) > 0 and len(values) == len(samples) == len(evidence), "指标长度不符")
    require(np.isfinite(values).all(), "指标出现非有限值")
    index = int(np.argmax(values))
    return {"peak": float(values[index]), "frame": int(samples[index]["frame"]),
            "clock_s": float(samples[index]["clock"]), **evidence[index]}


def measure_group(rows, actor, action, expected_tracks, suffix=""):
    samples, begin, end = group_rows(rows, action, expected_tracks)
    playing = [sample for sample in samples if sample["stage"] == "playing"]
    start = samples[1]
    require(playing and start["clock"] == 0, action + " 缺少实播帧或 start 时钟不为 0")
    for sample in samples:
        require(len(sample["actors"]) >= 1 and sample["actors"][0]["person"] == actor["person"],
                action + " 主角顺序变化")
    group, name = action.split("/", 1)
    phases = support_phases(group, name)
    weights = primary_weights(actor)
    indices = bone_indices(actor)
    sequence = [start] + playing
    centers, feet = [], []
    for sample in sequence:
        center, foot = frame_geometry(sample["actors"][0], weights, indices)
        centers.append(center)
        feet.append(foot)
    speed, clocks, _ = center_speed(sequence, centers, action)
    speed_samples = playing
    speed_evidence = [
        {"geometric_center": centers[index + 1].tolist(),
         "previous_geometric_center": centers[index].tolist(),
         "previous_frame": int(sequence[index]["frame"]),
         "previous_clock_s": float(sequence[index]["clock"]),
         "delta_clock_s": float(clocks[index + 1] - clocks[index])}
        for index in range(len(playing))
    ]
    span, lateral, radius, segment, geometry = [], [], [], [], []
    support_sets = []
    for index, sample in enumerate(playing):
        sides = support_at(phases, float(sample["clock"]))
        require(sides, action + " 没有支撑侧")
        points = np.asarray([feet[index + 1][side][[0, 2]] for side in sides], dtype=float)
        require(len(points) == len(sides), action + " 支撑足数不符")
        s, l, r, d = support_line(centers[index + 1], points)
        span.append(s)
        lateral.append(l)
        radius.append(r)
        segment.append(d)
        support_sets.append(sides)
        geometry.append({
            "support_sides": list(sides),
            "support_points": {side: feet[index + 1][side].tolist() for side in sides},
            "geometric_center": centers[index + 1].tolist(),
            "support_span_u": s,
        })
    metrics = {
        "support_span_u": metric_peak(span, playing, geometry),
        "support_lateral_u": metric_peak(lateral, playing, geometry),
        "min_support_radius_u": metric_peak(radius, playing, geometry),
        "support_segment_distance_u": metric_peak(segment, playing, geometry),
        "geometric_center_speed_u_s": metric_peak(speed, speed_samples, speed_evidence),
    }
    switches = []
    previous = support_at(phases, float(start["clock"]))
    for sample, sides in zip(playing, support_sets, strict=True):
        if set(sides) != set(previous):
            switches.append({"frame": int(sample["frame"]), "clock_s": float(sample["clock"]),
                             "from": list(previous), "to": list(sides)})
        previous = sides
    require(len(switches) <= 1, action + " 支撑相位多于预期")
    return {
        "profile": suffix, "action": action, "group": group, "name": name,
        "playing_frames": len(playing), "group_frames": end["frames"],
        "begin_frame": begin["frame"], "end_frame": end["frame"], "start_frame": start["frame"],
        "support_phases": phases, "support_switch_count": len(switches),
        "support_switches": switches, "metrics": metrics,
    }


def summarize(clips):
    result = {"groups": len(clips), "frames": sum(clip["playing_frames"] for clip in clips),
              "metrics": {}, "support_switches": {}}
    for metric in METRICS:
        peaks = [(clip, clip["metrics"][metric]) for clip in clips]
        values = [peak["peak"] for _, peak in peaks]
        worst_clip, worst_peak = max(peaks, key=lambda item: item[1]["peak"])
        result["metrics"][metric] = {
            "unit": METRIC_UNITS[metric], "groups": len(values),
            "median_peak": float(statistics.median(values)),
            "max_peak": float(max(values)),
            "worst": {"person": worst_clip.get("person"), "profile": worst_clip.get("profile"),
                      "action": worst_clip["action"], **worst_peak},
        }
    counts = [clip["support_switch_count"] for clip in clips]
    worst = max(clips, key=lambda clip: clip["support_switch_count"])
    result["support_switches"] = {
        "total": sum(counts), "median": float(statistics.median(counts)), "max": max(counts),
        "clips_with_switch": sum(count > 0 for count in counts),
        "worst": {"person": worst.get("person"), "profile": worst.get("profile"),
                  "action": worst["action"], "count": worst["support_switch_count"],
                  "switches": worst["support_switches"]},
    }
    return result


def load_log(root, path, accepted, acceptance_path):
    job = path.parent.relative_to(root).as_posix()
    part = path.parent.name
    digest = hashlib.sha256()
    events = read_events(path, digest)
    build, start = next(events), next(events)
    require(build["part"] == part and build["profile"] == path.parent.parent.parent.name and
            path.parent.parent.name == f"P{build['person']:02d}", job + " 路径与 build 不符")
    require(start["assembly"] == build["assembly"] and start["pid"] == build["pid"],
            job + " assembly/pid 不一致")
    proof = accepted.get("jobs", {}).get(job) if accepted else None
    if proof is not None:
        require(proof["session"] == start["session"], job + " 会话与验收不符")
    if part == "contact":
        expected = {key: tracks for key, tracks in planned("contact", build["person"]).items()
                    if key.split("/", 1)[0] in CONTACT_GROUPS}
        lower = False
    elif part == "lower":
        expected = {f"lower/{name}": tracks for name, tracks in LOWER_GROUPS.items()}
    else:
        raise ValueError("不支持的任务 " + part)
    actors, clips, pending, pending_name = [], {}, None, None
    for event in events:
        kind = event["event"]
        if kind == "bulk_actor":
            actors.append(event)
        elif kind == "bulk_begin":
            name = event["group"] + "/" + event["name"]
            require(pending is None, job + " 组事件交叠")
            if name in expected:
                pending, pending_name = [event], name
        elif kind == "bulk_end":
            if pending is not None:
                require(event["group"] + "/" + event["name"] == pending_name, pending_name + " 组边界错配")
                pending.append(event)
                require(pending_name not in clips, pending_name + " 重复组")
                clip = measure_group(pending, actors[0], pending_name, expected[pending_name],
                                     suffix=build["profile"])
                clips[pending_name] = clip
                pending, pending_name = None, None
        elif pending is not None:
            pending.append(event)
    require(pending is None and actors, job + " 未结束组或缺少主角")
    require(set(clips) == set(expected), job + " 组不完整")
    require(digest.hexdigest() == (proof or {"sha256": digest.hexdigest()})["sha256"],
            job + " 日志 SHA-256 与验收不符")
    for clip in clips.values():
        clip["job"] = job
        clip["person"] = f"P{build['person']:02d}"
        clip["part"] = part
    info = {"job": job, "path": str(path.relative_to(root)).replace("\\", "/"),
            "part": part, "profile": build["profile"], "person": f"P{build['person']:02d}",
            "sha256": digest.hexdigest(), "session": start["session"]}
    if proof is not None:
        info["acceptance_sha256"] = proof["sha256"]
    return clips, info


def audit(root):
    root = Path(root)
    validate_model()
    acceptance_path = root / "采集验收.json"
    accepted = None
    if acceptance_path.is_file():
        accepted = json.loads(acceptance_path.read_bytes())
    logs = []
    clips = []
    for part in ("contact", "lower"):
        for path in sorted(root.glob(f"**/{part}/observations.jsonl")):
            found, info = load_log(root, path, accepted, acceptance_path)
            logs.append(info)
            clips.extend(found.values())
    require(clips, "未发现 contact 或 lower 日志")
    clips.sort(key=lambda clip: (clip["person"], clip["profile"], clip["start_frame"]))
    observed = sorted({clip["person"] for clip in clips})
    missing = [f"P{person:02d}" for person in range(6) if f"P{person:02d}" not in observed]
    by_person = {}
    for person in sorted(observed):
        person_clips = [clip for clip in clips if clip["person"] == person]
        actions = {}
        for action in dict.fromkeys(clip["action"] for clip in person_clips):
            actions[action] = summarize([clip for clip in person_clips if clip["action"] == action])
        by_person[person] = actions
    summary = {}
    for group in sorted({clip["group"] for clip in clips}, key=lambda item: GROUP_ORDER.get(item, 99)):
        summary[group] = summarize([clip for clip in clips if clip["group"] == group])
    acceptance = {"sha256": hashlib.sha256(acceptance_path.read_bytes()).hexdigest()} if accepted else {}
    return {
        "schema": "kkai.support_geometry.v1", "unit": "U", "time_unit": "s", "speed_unit": "U/s",
        "batch": root.name,
        "center_model": model_description(), "support_model": support_description(),
        "inputs": {"acceptance": acceptance, "logs": logs},
        "scope": {"expected_persons": [f"P{person:02d}" for person in range(6)],
                  "observed_persons": observed, "missing_persons": missing,
                  "groups": len(clips), "contact_groups": sum(clip["part"] == "contact" for clip in clips)},
        "conventions": CONVENTIONS, "clips": clips, "by_person": by_person,
        "summary": summary, "complete": not missing,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        report = audit(args.batch)
        code = 0
    except (OSError, KeyError, ValueError, TypeError, IndexError, StopIteration) as exc:
        report = {"schema": "kkai.support_geometry.v1", "complete": False,
                  "errors": [f"{type(exc).__name__}: {str(exc).replace(str(args.batch.resolve()), args.batch.name)}"]}
        code = 1
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
