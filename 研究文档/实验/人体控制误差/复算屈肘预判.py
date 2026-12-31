"""在 FK 局部数据上预判屈肘方向，再与开播前最后一帧的世界骨段扭转交叉核验。"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from scipy.spatial.transform import Rotation


ARCHIVE = Path(__file__).resolve().parents[2] / "实验数据/实机采集"
BATCH16 = Path("16 交接与实播/屈肘")
BATCH17 = Path("17 屈肘预判与兼容性")
ARMS = (("R", 0), ("L", 3))
ANGLE_LIMIT = .5


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def wrapped(degrees):
    return (np.asarray(degrees) + 180) % 360 - 180


def reference(side, upper, lower, q):
    """独立用两个局部切平面中的弯曲方向，核对 C++ 的平面法线算法。"""
    require(side in ("L", "R"), "左右侧标记应为 L 或 R")
    upper = np.array(upper, dtype=float)
    lower = np.array(lower, dtype=float)
    if min(np.linalg.norm(upper), np.linalg.norm(lower)) <= 1e-9:
        return "LENGTH"
    if abs(np.linalg.norm(q) - 1) >= 1e-4:
        return "ROTATION"
    upper /= np.linalg.norm(upper)
    lower /= np.linalg.norm(lower)
    rotation = Rotation.from_quat(q)
    forearm = rotation.apply(lower)
    if np.linalg.norm(np.cross(upper, forearm)) <= np.linalg.norm(np.cross(upper, lower)) + 1e-7:
        return "PLANE"
    normal = [0, 1 if side == "L" else -1, 0]
    result = []
    for axis, other in ((upper, forearm), (lower, -rotation.inv().apply(upper))):
        neutral = np.cross(normal, axis)
        if np.linalg.norm(neutral) <= 1e-7:
            return "REFERENCE"
        radial = other - axis * (other @ axis)
        result.append(float(np.degrees(np.arctan2(axis @ np.cross(neutral, radial), neutral @ radial))))
    return result


def predict(exe, orders):
    lines = [" ".join(map(str, [side, *upper, *lower, *q])) for side, upper, lower, q in orders]
    proc = subprocess.run([exe, "--bend-predict"], input="\n".join(lines) + "\n",
                          text=True, capture_output=True, check=True, timeout=15)
    answers = []
    peak = 0.
    for order, line in zip(orders, proc.stdout.splitlines(), strict=True):
        expected = reference(*order)
        if isinstance(expected, str):
            require(line == "UNKNOWN " + expected, "退化输入未正确返回未知")
            answers.append(expected)
            continue
        label, a, b, flip_a, flip_b = line.split()
        angles = [float(a), float(b)]
        require(label == "TWIST" and [int(flip_a), int(flip_b)] == [abs(t) > 90 for t in angles],
                "预判输出或翻转标志错误")
        error = float(max(abs(wrapped(np.subtract(expected, angles)))))
        require(error < 1e-7, "C++ 与独立局部切平面算法结果不符")
        peak = max(peak, error)
        answers.append(angles)
    return answers, peak


def measured(fk, sample):
    """只用两个时刻的实测世界位置和旋转，绕初始近端→远端轴投影。"""
    twist, angles = [], []
    for _, start in ARMS:
        for i in (start, start + 1):
            a, b = fk[i]["world"], fk[i + 1]["world"]
            axis = np.subtract(b["p"], a["p"])
            require(np.linalg.norm(axis) > 1e-9, "实测世界骨段退化")
            axis /= np.linalg.norm(axis)
            delta = Rotation.from_quat(sample[i]["world"]["q"]) * Rotation.from_quat(a["q"]).inv()
            q = delta.as_quat()
            axial = q[:3] @ axis
            require(np.hypot(axial, q[3]) > 1e-8, "实测扭转不唯一")
            twist.append(float(wrapped(2 * np.degrees(np.arctan2(axial, q[3])))))
            angles.append(float(np.degrees(delta.magnitude())))
    return twist, angles


def evaluate(fk, sample, launch, predictions):
    actual, angles = measured(fk["joints"], sample["joints"])
    predicted = []
    unknown = {}
    for (side, _), prediction in zip(ARMS, predictions, strict=True):
        if isinstance(prediction, str):
            unknown[side] = prediction
            predicted.extend([None, None])
        else:
            predicted.extend(prediction)
    errors = [None if p is None else abs(float(wrapped(p - a))) for p, a in zip(predicted, actual, strict=True)]
    return dict(fk_frame=fk["frame"], precheck_wait=sample["wait"], mode=fk["mode"], bend=fk["bend"],
                policy=launch["policy"], unknown=unknown, predicted_deg=predicted, measured_deg=actual,
                absolute_error_deg=errors, max_arm_rotation_deg=max(angles),
                predicted_within_limit=None if unknown else max(map(abs, predicted)) <= ANGLE_LIMIT,
                measured_within_limit=max(angles) <= ANGLE_LIMIT, launched=not launch["timeout"])


def analyze(exe, path, relative):
    data = path.read_bytes()
    lines = data.splitlines()
    # 首轮只解析原始 FK 行。预判程序看不到实测结果、策略名、预设或播放状态。
    fk_stage = re.compile(rb'"stage"\s*:\s*"fk"')
    fk = []
    for line in lines:
        if fk_stage.search(line):
            row = json.loads(line)
            if row["event"] == "bone_pose":
                fk.append(row)
    orders = []
    for pose in fk:
        for side, start in ARMS:
            shoulder, elbow, wrist = pose["joints"][start:start + 3]
            require([j["bone"] for j in (shoulder, elbow, wrist)] ==
                    [f"cf_j_{part}_{side}" for part in ("arm00", "forearm01", "hand")], "双臂骨段绑定错误")
            orders.append((side, elbow["local_pos"], wrist["local_pos"], elbow["local_q"]))
    predictions, peak = predict(exe, orders)

    # 预判完成后才关联工况标签、IK 骨点、超时与开播记录。
    rows = [json.loads(line) for line in lines]
    plugin, = [r for r in rows if r["event"] == "bone_plugin"]
    preset, = [r for r in rows if r["event"] == "preset"]
    require(fk and plugin["bend_study"] and plugin.get("oblique", False) == relative.is_relative_to(BATCH17)
            and rows[-1]["event"] == "complete" and
            all(r["session"] == plugin["session"] for r in rows[1:]), "屈肘实测会话不完整")
    launches = [r for r in rows if r["event"] == "bone_launch"]
    stops = [r for r in rows if r["event"] == "bone_stop"]
    samples = [r for r in rows if r["event"] == "bone_pose" and r["stage"] in ("preplay", "play")]
    by_frame = {r["frame"]: r for r in samples}
    require(len(by_frame) == len(samples), "重复的交接采样帧")
    cases = []
    for i, (pose, launch, stop) in enumerate(zip(fk, launches, stops, strict=True)):
        sample = by_frame[launch["frame"]]
        require(pose["frame"] + launch["delay"] == sample["frame"] and sample["wait"] == launch["delay"]
                and all(pose[k] == sample[k] == launch[k] == stop[k] for k in ("mode", "bend"))
                and pose["fk"] and not pose["ik"] and sample["stage"] == "preplay"
                and sample["ik"] and not sample["playing"] and launch["policy"] == stop["policy"],
                "预判输入与预检终帧未对齐")
        played = stop["frame"] - launch["frame"]
        require(played >= 0 and (played == 0) == launch["timeout"] and
                all(by_frame[t]["stage"] == "play" and by_frame[t]["playing"] and by_frame[t]["clock"] > 0
                    for t in range(launch["frame"] + 1, stop["frame"] + 1)), "开播状态与时钟不符")
        cases.append(evaluate(pose, sample, launch, predictions[2 * i:2 * i + 2]))
    return dict(path=relative.as_posix(), sha256=hashlib.sha256(data).hexdigest(),
                preset=preset["name"], profile=rows[0]["profile"], max_cpp_python_deg=peak, cases=cases)


def boundary(pairs, threshold):
    """记录两侧最近的实测覆盖，按本批最大偏差统计靠近边界的预测。"""
    if not pairs:
        return None
    predicted, actual = zip(*pairs)
    peak = max(abs(p - a) for p, a in pairs)
    return dict(threshold_deg=threshold, max_abs_difference_deg=peak,
                predicted_below_or_at_deg=max((p for p in predicted if p <= threshold), default=None),
                predicted_above_deg=min((p for p in predicted if p > threshold), default=None),
                measured_below_or_at_deg=max((a for a in actual if a <= threshold), default=None),
                measured_above_deg=min((a for a in actual if a > threshold), default=None),
                predictions_within_max_difference=sum(abs(p - threshold) <= peak for p in predicted))


def summarize(cases):
    known = [c for c in cases if not c["unknown"]]
    pairs = [(p, a) for c in cases for p, a in zip(c["predicted_deg"], c["measured_deg"], strict=True)
             if p is not None]
    errors = [e for c in cases for e in c["absolute_error_deg"] if e is not None]
    maxima = [(max(map(abs, c["predicted_deg"])), c["max_arm_rotation_deg"]) for c in known]
    return dict(cases=len(cases), unknown_cases=len(cases) - len(known), segments=len(pairs),
                max_error_deg=max(errors, default=None), median_error_deg=float(np.median(errors)) if errors else None,
                angle_boundary=boundary(maxima, ANGLE_LIMIT),
                flip_boundary=boundary([(abs(p), abs(a)) for p, a in pairs], 90),
                measured_flips=sum(abs(a) > 90 for _, a in pairs),
                flip_disagreements=sum((abs(p) > 90) != (abs(a) > 90) for p, a in pairs),
                predicted_within_limit=sum(c["predicted_within_limit"] for c in known),
                angle_disagreements=sum(c["predicted_within_limit"] != c["measured_within_limit"] for c in known),
                launch_disagreements=sum(c["predicted_within_limit"] != c["launched"] for c in known),
                false_launches=sum(c["predicted_within_limit"] and not c["launched"] for c in known),
                missed_launches=sum(not c["predicted_within_limit"] and c["launched"] for c in known),
                launches=sum(c["launched"] for c in cases))


def compare_boundary(exe, batch17):
    """按预设、环境、骨长和方向配对，跳过组的 IK 真值只取自直接切换对照。"""
    pattern = "*预设/*/骨长交接/observations.jsonl"
    direct = batch17 / "边界对照"
    guarded = batch17 / "边界"
    files = sorted(path.relative_to(direct) for path in direct.glob(pattern))
    require(len(files) == 8 and files == sorted(path.relative_to(guarded) for path in guarded.glob(pattern)),
            "临界角对照日志不完整")
    sources, cases = [], []
    waits = defaultdict(list)
    builds = set()
    for path in files:
        baseline = analyze(exe, direct / path, BATCH17 / "边界对照" / path)
        data = (guarded / path).read_bytes()
        rows = [json.loads(line) for line in data.splitlines()]
        preview = [r for r in rows if r.get("stage") == "preview"]
        poses = [json.loads(line) for line in (direct / path).read_bytes().splitlines()
                 if re.search(rb'"stage"\s*:\s*"fk"', line)]
        responses = [r for r in rows if r["event"] == "bend_prediction"]
        launches = iter(r for r in rows if r["event"] == "bone_launch")
        require(rows[-1]["event"] == "complete" and rows[0]["profile"] == baseline["profile"] and
                next(r["name"] for r in rows if r["event"] == "preset") == baseline["preset"] and
                len(rows[0]["sha256"]["arm.exe"]) == 64,
                "预判程序或人物环境不匹配")
        builds.add(tuple(rows[0]["sha256"][name] for name in ("arm.exe", "手臂逆解.cpp")))
        for case, fk, pose, reply in zip(baseline["cases"], poses, preview, responses, strict=True):
            key = ("mode", "bend", "policy")
            require(all(case[k] == reply[k] for k in key) and
                    all(a[k] == b[k] for a, b in zip(fk["joints"], pose["joints"], strict=True)
                        for k in ("bone", "input", "local_pos", "local_q")), "临界角对照的 FK 输入不同")
            peak = None if case["unknown"] else max(map(abs, case["predicted_deg"]))
            skip = peak is None or peak > .53
            require(reply["skip"] == skip, "实机拦截与离线重放不符")
            if skip:
                case["guard_launch"] = False
            else:
                launch = next(launches)
                require(all(case[k] == launch[k] for k in key), "放行前复查错位")
                case["guard_launch"] = not launch["timeout"]
            case["guard_skip"] = skip
            case["guard_elapsed"] = reply["elapsed"]
            waits[rows[0]["sha256"]["常驻工作室.py"]].append(reply["elapsed"])
            cases.append(case)
        require(next(launches, None) is None, "放行次数不一致")
        baseline.update(guard_path=(BATCH17 / "边界" / path).as_posix(),
                        guard_sha256=hashlib.sha256(data).hexdigest())
        sources.append(baseline)
    require(len(builds) == 1, "各组预判程序版本不一致")
    return dict(control=summarize(cases), skip_limit_deg=.53,
                skipped=sum(c["guard_skip"] for c in cases),
                skipped_but_playable=sum(c["guard_skip"] and c["launched"] for c in cases),
                guarded_launches=sum(c["guard_launch"] for c in cases),
                launch_disagreements=sum(c["guard_launch"] != c["launched"] for c in cases),
                reply_frames={k: dict(count=len(v), minimum=min(v), median=float(np.median(v)), maximum=max(v))
                              for k, v in waits.items()}, sources=sources)


def report(exe, batch17):
    sources = []
    grouped = defaultdict(list)
    for directory, prefix, pattern in [(ARCHIVE / BATCH16, BATCH16, "*/骨长交接/observations.jsonl"),
                                       (batch17, BATCH17, "*预设/*/骨长交接/observations.jsonl")]:
        for path in sorted(directory.glob(pattern)):
            source = analyze(exe, path, prefix / path.relative_to(directory))
            sources.append(source)
            group = "17" if prefix == BATCH17 else "16"
            grouped["all"].extend(source["cases"])
            grouped[group].extend(source["cases"])
            grouped[group + "/" + source["preset"]].extend(source["cases"])
            for case in source["cases"]:
                grouped[case["policy"]].append(case)
                grouped[f"{group}/bend_{case['bend']}"].append(case)
    require(sources, "未找到屈肘实测日志")
    return dict(order=["R_upper", "R_lower", "L_upper", "L_lower"], angle_limit_deg=ANGLE_LIMIT,
                flip_abs_gt_deg=90, measurement="last_preplay", max_cpp_python_deg=max(s["max_cpp_python_deg"] for s in sources),
                groups={name: summarize(cases) for name, cases in grouped.items()}, sources=sources,
                boundary_pairs=compare_boundary(exe, batch17))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--batch17", type=Path, default=ARCHIVE / BATCH17)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(report(args.exe.resolve(), args.batch17), ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)
