"""从操作前的实测骨点预测左肘目标到固定肩腕交圆的最短距离，对照第 90 帧。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "实验数据/实机采集"
sys.path.insert(0, str(HERE.parent / "时间轴实机"))
from 校验实播 import POSITION_U, distance, require

EPS = 1e-12
WAITS = [1, 15, 45, 90]
COMMANDS = [(0, 1), (90, 1), (180, 1), (270, 1), (0, .5), (0, 1.5)]


def source(folder):
    file = BASE / folder / "observations.jsonl"
    raw = file.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    session = rows[1]["session"]
    require(rows[0]["event"] == "build" and rows[1]["event"] == "start"
            and rows[-1]["event"] == "complete" and rows[-2]["empty"]
            and all(r["session"] == session for r in rows[1:]), "实机会话不完整")
    starts = [i for i, r in enumerate(rows) if r["event"] == "initial_pose"]
    require([(rows[i]["height"], rows[i]["offset"]) for i in starts] ==
            [(.2, 0), (.2, 1), (.8, 0), (.8, 1)], "身高或起姿缺失")
    groups = []
    for i, stop in zip(starts, starts[1:] + [len(rows)], strict=True):
        pose, sync = rows[i], rows[i-1]
        mode, = [r for r in rows[i:stop] if r["event"] == "ik_mode"]
        require(sync["event"] == "sync_ik" and all(sync[k] == pose[k] for k in ("height", "offset"))
                and {"cf_j_arm00_L", "cf_j_forearm01_L", "cf_j_hand_L"} <= set(sync["targets"])
                and mode["ik"] and mode["solver"] and not mode["fk"] and all(mode["active"]), "IK 状态不符")
        records = [r for r in rows[i:stop] if r.get("bone") == "cf_j_forearm01_L"]
        groups.append((dict(height=pose["height"], offset=pose["offset"]), records))
    return dict(file=file.relative_to(BASE).as_posix(), sha256=sha256(raw).hexdigest(), session=session), groups


def bones(row):
    return np.array([row["left_shoulder"], row["effector"]["p"], row["left_wrist"]], dtype=float)


def circle(row):
    """两球心为实测肩腕，半径由同帧实测肘点给出，因此必有交点。"""
    shoulder, elbow, wrist = bones(row)
    upper, lower, span = distance(shoulder, elbow), distance(elbow, wrist), distance(wrist, shoulder)
    if span <= EPS:
        return shoulder, None, upper
    axis = (wrist-shoulder)/span
    center = shoulder + axis*((span*span + upper*upper - lower*lower)/(2*span))
    # 近伸直时直接使用已知交点到圆心的距离，避免相近的两个平方相减。
    return center, axis, distance(elbow, center)


def forecast(geometry, target):
    center, axis, radius = geometry
    delta = target - center
    if axis is None:
        # 肩腕重合且半径相同，交集为球面。没有唯一的肩腕轴。
        norm = np.linalg.norm(delta)
        nearest = center if radius <= EPS else None
        if norm > EPS:
            nearest = center + radius*delta/norm
        return dict(status="coincident_centers", axial_u=None, radial_u=None, radius_u=radius,
                    min_u=abs(norm-radius)), nearest
    axial = delta @ axis
    transverse = delta - axial*axis
    norm = np.linalg.norm(transverse)
    radial = norm-radius
    if radius <= EPS:
        status, nearest = "point", center
    elif norm <= EPS:
        status, nearest = "nonunique_direction", None
    else:
        status, nearest = "circle", center + radius*transverse/norm
    return dict(status=status, axial_u=axial, radial_u=radial, radius_u=radius,
                min_u=np.hypot(axial, radial)), nearest


def command(geometry, degrees, scale):
    """按第 13 批预定方向和倍率还原指令，独立于探针记录的圆心和采样结果。"""
    center, axis, radius = geometry
    require(axis is not None and radius > EPS, "基准交圆退化，无法还原角度指令")
    down = np.array([0., -1., 0.])
    u = down - (down @ axis)*axis
    require(np.linalg.norm(u) > EPS, "竖直肩腕轴的角度参考退化")
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    theta = np.deg2rad(degrees)
    return center + scale*radius*(np.cos(theta)*u + np.sin(theta)*v)


def trial(meta, start, target, samples, start_frame):
    # 预测到此只使用原始 before 或 base 和指令。其余帧只用于验证。
    model, nearest = forecast(circle(start), target)
    require([s["frame"]-start_frame for s in samples] == WAITS and all(
        s["stage"] == "sample" and s["key"] == start["key"]
        and s["requested_pos"] == samples[0]["requested_pos"] for s in samples), "采样时间、绑定或指令发生变化")
    final = samples[-1]
    requested = final["requested_pos"]
    shoulder, elbow, wrist = bones(final)
    receipt = max(distance(final[k]["p"], requested) for k in ("guide", "solver"))
    actual = distance(elbow, requested)
    measured = dict(frame=final["frame"], error_u=actual, guide_solver_error_u=receipt,
                    shoulder_drift_u=distance(shoulder, start["left_shoulder"]),
                    wrist_drift_u=distance(wrist, start["left_wrist"]))
    comparison = dict(command_delta_u=distance(target, requested), actual_minus_min_u=actual-model["min_u"],
                      elbow_to_nearest_u=None if nearest is None else distance(elbow, nearest),
                      geometrically_possible=bool(model["min_u"] <= POSITION_U), passed=bool(actual <= POSITION_U))
    require(receipt < 1e-6 and comparison["command_delta_u"] < 1e-6, "目标重建或 Guide / solver 读回超差")
    return dict(**meta, input_frame=start["frame"], prediction=model, observed_90=measured, comparison=comparison)


def previous():
    info, groups = source("07 联合标定/骨点同步")
    results = []
    for meta, rows in groups:
        require(len(rows) == 18 and all(r["event"] == "ik" for r in rows), "07 左肘记录缺失")
        for name in ("arm_0", "arm_-1", "arm_1"):
            before, *samples, restore = [r for r in rows if r["case"] == name]
            require(before["stage"] == "before" and restore["stage"] == "restore"
                    and before["requested_pos"] == samples[0]["requested_pos"], "07 对照组错误")
            results.append(trial(dict(**meta, case=name), before, np.array(before["requested_pos"]),
                                 samples, before["frame"]))
    centered = [r for r in results if r["case"] == "arm_0"]
    shifted = [r for r in results if r["case"] != "arm_0"]
    breakdown = dict(
        zero_input_neutral_min_u=[r["prediction"]["min_u"] for r in centered if r["offset"] == 0],
        zero_input_rotated_radial_u=[r["prediction"]["radial_u"] for r in centered if r["offset"] == 1],
        shifted_count=len(shifted),
        shifted_min_abs_axial_u=min(abs(r["prediction"]["axial_u"]) for r in shifted))
    return dict(source=info, summary=summarize(results), breakdown=breakdown, trials=results)


def cross_validate():
    info, groups = source("13 肘部约束/肘部可达圆")
    results = []
    for meta, rows in groups:
        require(len(rows) == 54 and all(r["event"] == "elbow_sample" and r["height"] == meta["height"]
                and r["offset"] == meta["offset"] for r in rows), "13 左肘记录不完整")
        for retract in (.02, .06):
            before, base, *samples, restore = [r for r in rows if r["retract"] == retract]
            require([before["stage"], base["stage"], restore["stage"]] == ["before", "base", "restore"]
                    and base["frame"]-before["frame"] == 45 and len(samples) == 24, "13 基准帧缺失")
            geometry = circle(base)
            for j, (degrees, scale) in enumerate(COMMANDS):
                target = command(geometry, degrees, scale)
                group = samples[4*j:4*j+4]
                require([s["wait"] for s in group] == WAITS and all(
                    s["angle_deg"] == degrees and s["scale"] == scale and s["wrist_goal"] == base["wrist_goal"]
                    for s in group), "13 目标顺序或腕部目标不符")
                case = dict(**meta, retract_u=retract, angle_deg=degrees, scale=scale)
                results.append(trial(case, base, target, group, base["frame"]+90*j))
    by_scale = {}
    for scale in (.5, 1, 1.5):
        group = [r for r in results if r["scale"] == scale]
        by_scale[str(scale)] = dict(count=len(group), passed=sum(r["comparison"]["passed"] for r in group),
                                    possible=sum(r["comparison"]["geometrically_possible"] for r in group))
    return dict(source=info, summary=summarize(results), by_scale=by_scale, trials=results)


def summarize(rows):
    bounds = np.array([r["prediction"]["min_u"] for r in rows])
    measured = np.array([r["observed_90"]["error_u"] for r in rows])
    possible, passed = bounds <= POSITION_U, measured <= POSITION_U
    residual = measured-bounds
    return dict(count=len(rows), status=dict(Counter(r["prediction"]["status"] for r in rows)),
                radius_below_tolerance=sum(int(r["prediction"]["radius_u"] < POSITION_U) for r in rows),
                possible=int(sum(possible)), passed=int(sum(passed)), agreement=int(sum(possible == passed)),
                largest_pass_error_u=measured[passed].max() if passed.any() else None,
                smallest_failure_bound_u=bounds[~passed].min() if not passed.all() else None,
                actual_minus_min_range_u=[residual.min(), residual.max()],
                max_prediction_distance_u=max((r["comparison"]["elbow_to_nearest_u"] for r in rows
                    if r["comparison"]["elbow_to_nearest_u"] is not None), default=None),
                max_command_delta_u=max(r["comparison"]["command_delta_u"] for r in rows),
                max_wrist_drift_u=max(r["observed_90"]["wrist_drift_u"] for r in rows),
                max_shoulder_drift_u=max(r["observed_90"]["shoulder_drift_u"] for r in rows))


def compare_profiles():
    clean = "13 肘部约束/肘部可达圆"
    mod = "14 插件对照/骨骼插件与Az/肘部可达圆"
    logs = []
    for folder in (clean, mod):
        root = BASE / folder
        raw = (root / "observations.jsonl").read_bytes()
        rows = [json.loads(line) for line in raw.splitlines()]
        summary = json.loads((root / "summary.json").read_bytes())
        require(sha256(raw).hexdigest() == summary["sha256"] and summary["cleanup"]
                and rows[1]["session"] == summary["session"], "会话或清理记录异常")
        logs.append(rows)
    a, b = logs
    extra = {"orange.spork.advikplugin", "KKABMX.Core", "com.deathweasel.bepinex.fkik"}
    require(a[0]["pid"] != b[0]["pid"] and set(a[1]["plugins"]).isdisjoint(extra)
            and set(a[1]["plugins"]) | extra == set(b[1]["plugins"]), "插件组别不符")
    for key in ("肩腿初值.cs", "时间轴探针.cs", "Assembly-CSharp.dll", "CharaStudio.exe", "Timeline.dll"):
        require(a[0]["sha256"][key] == b[0]["sha256"][key], "探针或运行库有变化 " + key)
    inventory = json.loads((HERE.parent / "灯光与材质/环境对照.json").read_bytes())
    modded = inventory["插件对照版"]
    diff = inventory["插件对照版差异"]
    hashes = b[0]["sha256"]
    for plugin in modded["重点插件"]:
        name = plugin["DLL"]
        if name in diff["相对隔离版新增重点插件"]:
            require(all(diff["相对隔离版新增重点插件"][name].values()) and hashes[name] == plugin["SHA256"],
                    "插件版本或摘要不符 " + name)
    for name in ("KKABMX.Core.cfg", "orange.spork.advikplugin.cfg"):
        require(diff["相关配置与原版文件一致"][name] and hashes[name] == modded["相关配置"][name]["SHA256"],
                "骨骼配置不符 " + name)
    package, = modded["着色器"]["重点包"]
    require(diff["重点包与原版文件一致"]["Az.Shader.Standard"]
            and package["包SHA256"] == hashes["[Acezen][KK] Az.Shader.Standard v5.6.0.zipmod"], "Az 包摘要异常")
    counts = Counter()
    for left, right in zip(a, b, strict=True):
        event = left["event"]
        require(event == right["event"], "跨环境事件顺序变化")
        if event in ("elbow_sample", "elbow_circle", "initial_pose", "initial_reset"):
            excluded = {"session", "frame", "time", "real"}
            require(all(left[k] == right[k] for k in (left.keys() | right.keys()) - excluded),
                    f"跨环境读回不同 {event} {left['frame']} {right['frame']}")
            counts[event] += 1
    require(counts == dict(elbow_sample=216, elbow_circle=8, initial_pose=4, initial_reset=1), "跨环境记录缺失")
    return dict(sessions=[log[1]["session"] for log in logs], added_plugins=sorted(extra),
                matched_events=dict(counts), scope="默认人物，配置已加载，未写入自定义骨骼参数")


def check_native(exe):
    """同一批实测骨点，C++ 正交投影与 Python 两球交圆相互核验。"""
    import subprocess

    inputs = []
    for folder in ("07 联合标定/骨点同步", "13 肘部约束/肘部可达圆", "14 插件对照/骨骼插件与Az/肘部可达圆"):
        _, groups = source(folder)
        for _, rows in groups:
            for r in rows:
                if r["stage"] in ("before", "base"):
                    start = r
                if r["stage"] == "sample" and r.get("wait", r["frame"] - start["frame"]) == 90:
                    inputs.append((*bones(start), np.array(r["requested_pos"])))
    require(len(inputs) == 108, "实测样本不全")
    # Fully extended, hint on axis, coincident endpoints, sphere-center ambiguity.
    inputs.extend(np.array([
        [[0,0,0], [1,0,0], [2,0,0], [0,1,0]],
        [[0,0,0], [1,1,0], [2,0,0], [1,0,0]],
        [[0,0,0], [1,0,0], [0,0,0], [0,2,0]],
        [[0,0,0], [1,0,0], [0,0,0], [0,0,0]],
    ], dtype=float))
    data = "".join(" ".join(map(str, np.ravel(row))) + "\n" for row in inputs)
    output = subprocess.run([exe, "--elbow-check"], input=data, text=True, capture_output=True,
                            check=True, timeout=15)
    errors = []
    for (s, e, w, hint), line in zip(inputs, output.stdout.splitlines(), strict=True):
        model, point = forecast(circle(dict(left_shoulder=s, effector={"p": e}, left_wrist=w)), hint)
        status, gap, *values = line.split()
        errors.append(abs(float(gap) - model["min_u"]))
        if point is None:
            require(status == "AMBIGUOUS" and not values, "方向不唯一")
        else:
            require(status == "POINT" and len(values) == 3, "投影点缺失")
            errors.append(distance(point, np.array(values, dtype=float)))
    require(all(error < 1e-10 for error in errors), "原生投影与两球交圆不一致")
    return dict(measured=108, synthetic=4, max_difference_u=max(errors))


def audit():
    return dict(
        tolerance_u=POSITION_U, numerical_zero_u=EPS,
        method=[
            "07 只用每组 before 的肩、肘、腕世界位置和 requested_pos。13 只用收腕后的 base 骨点和预定方向、倍率重建目标。",
            "prediction 假设肩腕位置和两段骨长固定。axial_u 沿肩到腕为正，radial_u 为目标离轴距离减去交圆半径。两项平方和开根得最短距离 min_u。",
            "observed_90 为第 90 帧实测。comparison 记录实测误差减去冻结下界及肘点到预测最近点的距离。端点漂移、指令重建和数值舍入可产生微小负残差。",
            "圆半径低于位置容差仍保留实际值。退化为点、肩腕重合和方向不唯一分别标记为 point、coincident_centers 和 nonunique_direction。"
        ],
        batch_07=previous(), batch_13=cross_validate(), profiles=compare_profiles())


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, help="可选，传入已编译的手臂逆解程序")
    exe = parser.parse_args().native
    result = audit()
    if exe:
        print("C++", check_native(exe.resolve()))
    output = HERE / "肘部可达性.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for batch in ("batch_07", "batch_13"):
        print(batch, result[batch]["summary"])
