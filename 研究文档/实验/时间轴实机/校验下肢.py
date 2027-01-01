"""第 26 批下肢，按未修正计划定义支撑窗，以实测踝和趾骨起点定义地面参考。"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from 校验批采 import read_events, require
from 诊断踝骨漂移 import motions, split

PREVIOUS = Path(__file__).resolve().parents[2] / "实验数据/实机采集/25 参数化动作批采"
NAMES = ("sit", "squat", "stand_L", "stand_R", "turn_L", "turn_R", "forward_stop", "side_L", "side_R")
GRID = np.arange(1, 121) / 60  # 匹配时间，仅用于比较。保留实播原始帧数。
FEET = [9, 12]


def transverse(pose, hip, ankle, pole):
    """由髋、踝目标和弯曲方向解析膝点，取小腿在大腿垂面上的投影。"""
    a, b = np.linalg.norm(np.diff(pose, axis=0), axis=1)
    reach = ankle - hip
    d = np.linalg.norm(reach, axis=-1, keepdims=True)
    axis = reach / d
    pole = pole - np.sum(pole * axis, axis=-1, keepdims=True) * axis
    pole /= np.linalg.norm(pole, axis=-1, keepdims=True)
    along = (d*d + a*a - b*b) / (2*d)
    thigh = along * axis + np.sqrt(np.maximum(0., a*a - along*along)) * pole
    u = thigh / a
    v = (reach - thigh) / b
    return (a+b) * (v - np.sum(u*v, axis=-1, keepdims=True)*u)


def fit(person, old):
    key = f"ABMX与FKIK/P{person:02d}/contact"
    job = old["jobs"][key]
    rows = []
    for name, frames in motions(PREVIOUS / key / "observations.jsonl", job):
        if split(name) != "train":
            continue
        for foot in FEET:
            states = [f["actors"][0]["ik"] for f in frames]
            targets = np.array([[j[1] for j in state[foot-2:foot+1]] for state in states])
            hip, knee, goal = targets.transpose(1, 0, 2)
            require(np.all(goal == goal[0]), "拟合样本含移动踝")
            component = transverse(targets[0], hip, goal, knee - hip)
            actual = np.array([s[foot][3] for s in states])
            signal = np.column_stack([component, goal-hip, actual])
            rows.append(signal[1:] - signal[0])
    data = np.concatenate(rows)
    bend, reach = np.zeros(3), np.zeros(3)
    for i in (0, 1, 2):
        features = data[:, [i]] if i == 1 else data[:, [i, i+3]]
        coef = np.linalg.lstsq(features, data[:, i+6], rcond=None)[0]
        bend[i] = coef[0]
        if i != 1:
            reach[i] = coef[1]
    # 与 C# 使用相同决策：P05 仅水平平移项，P00/P02/P03 为原样复测。
    if person not in (1, 4):
        bend.fill(0)
    if person not in (1, 4, 5):
        reach.fill(0)
    return dict(source_sha256=job["sha256"], ankle_samples=len(data),
                bend=bend.round(7).tolist(), reach=reach.round(7).tolist())


def check_offsets(raw, corrected, calibration):
    """用未修正起姿、足部计划及第 25 批拟合系数重新求支撑踝的五次迭代。"""
    keys = raw["keys"]
    expected = keys.copy()
    initial = raw["start"]
    bend, reach = np.array(calibration["bend"]), np.array(calibration["reach"])
    for foot in FEET:
        pose = initial[foot-2:foot+1]
        neutral = transverse(pose, pose[0], pose[2], np.array([0., 0., 1.]))
        for k in (1, 2, 3):
            planned = keys[foot, k]
            if planned[1] > .00001:
                continue
            root = initial[foot-2] + keys[foot-2, k]
            pole = initial[foot-1] + keys[foot-1, k] - root
            offset = planned
            for _ in range(5):
                delta = transverse(pose, root, initial[foot] + offset, pole) - neutral
                offset = planned - bend*delta - reach*(offset-keys[foot-2, k])
            expected[foot, k] = offset
    checked = [i for i in range(13) if i not in (8, 11)]  # 膝极点由新踝位另解
    err = float(np.linalg.norm((expected - corrected["keys"])[checked], axis=2).max())
    require(err < 2e-5, f"补偿键复算不符 {err} U")
    return err


def eased_keys(keys, clock):
    segment = np.minimum((clock * 2).astype(int), 3)
    u = np.minimum(1., clock*2 - segment)
    eased = (u*u*(3 - 2*u))[:, None, None]
    table = keys.transpose(1, 0, 2)
    return table[segment] + eased * (table[segment + 1] - table[segment])


def aligned(clock, values):
    flat = values.reshape(len(clock), -1)
    return np.column_stack([np.interp(GRID, clock, v) for v in flat.T]).reshape((-1,) + values.shape[1:])


def sample_clip(rows, actor):
    name = rows[0]["name"]
    require(rows[-1]["name"] == name and rows[-1]["tracks"] == 0, "结束动作或清场有误")
    tracks = sorted((r for r in rows if r["event"] == "bulk_position"), key=lambda r: r["index"])
    require([r["index"] for r in tracks] == list(range(13)), name + " IK 轨不全")
    for target, track in zip(actor["targets"], tracks, strict=True):
        require(track["bone"] == target["bone"] and track["guide"] == target["guide"] and
                track["person"] == actor["person"] and track["model"] == "guideObjectPos", "角色或目标绑定错误")
        require([k["t"] for k in track["keys"]] == [0, .5, 1, 1.5, 2] and
                all(k["curve"] == [[0, 0, 0, 0], [1, 1, 0, 0]] for k in track["keys"]), "键时刻或切线异常")
    keys = np.asarray([[k["delta"] for k in t["keys"]] for t in tracks])
    # 从实际注册的局部坐标复算世界增量，防止只核对生成器记录的意图。
    for track, requested in zip(tracks, keys, strict=True):
        local = np.asarray([k["p"] for k in track["keys"]]) - track["initial"]
        world = local @ np.asarray(track["parent"])[:3, :3].T
        require(np.max(np.linalg.norm(world - requested, axis=1)) < 2e-5, "局部位置键不符")
    travel = name.startswith(("side_", "forward_stop"))
    require(np.all(keys[:, 0] == 0) and np.allclose(keys[:, -1], keys[0, -1]) and
            (np.linalg.norm(keys[0, -1]) > 1e-5) == travel, "起步或停止平移不符")
    samples = [r for r in rows if r["event"] == "bulk_sample"]
    require([s["stage"] for s in samples] == ["before", "start"] + ["playing"] * rows[-1]["frames"] +
            ["after", "restored"], "阶段缺失")
    play = samples[1:-2]
    clock = np.array([s["clock"] for s in play])
    dt = np.diff(clock)
    require(len(dt) >= 3 and clock[0] == 0 and clock[-2] < 2 <= clock[-1] and np.all(dt > 0) and
            np.all(np.diff([s["frame"] for s in play]) == 1), "播放时钟或帧序异常")
    require(all(s["playing"] and s["tracks"] == 13 for s in play[1:]), "播放轨数或播放状态异常")
    people = [s["actors"][0] for s in play]
    require(all(p["person"] == actor["person"] for p in people), "人物变化")
    bone = np.array([[j[3] for j in p["ik"]] for p in people])
    target = np.array([[j[1] for j in p["ik"]] for p in people])
    toes = [next(i for i, b in enumerate(actor["bones"]) if b["name"] == "cf_j_toes_" + side) for side in "LR"]
    toe = np.array([[p["fk"][i][1] for i in toes] for p in people])
    require(np.isfinite(bone).all() and np.isfinite(target).all() and np.isfinite(toe).all(), "非有限骨点")
    expected = eased_keys(keys, clock)
    drive_error = np.linalg.norm(target - target[0] - expected, axis=2)

    pelvis = bone[:, 0]
    trunk = bone[:, [1, 4, 7, 10]].mean(axis=1)
    actual = bone[:, FEET]
    return dict(keys=keys, start=target[0], frames=len(dt), max_dt_s=float(dt.max()),
                ankle=actual, toe=toe, clocks=clock, first_frame=play[1]["frame"],
                target_error=float(np.max(drive_error)),
                pelvis=aligned(clock, pelvis), pelvis_start=pelvis[0], trunk=aligned(clock, trunk),
                pelvis_speed=float(np.max(np.linalg.norm(np.diff(pelvis, axis=0), axis=1)/dt)),
                settle_error=float(np.linalg.norm(pelvis[-1]-pelvis[0]-keys[0, -1])))


def support_plan(original, clocks):
    # 判定支撑只使用原计划。支撑参考随两步并拢后的落脚位置平移，不读取补偿后的目标位置。
    segment = np.minimum((clocks * 2).astype(int), 3)
    foot_keys = original[FEET]
    shift = foot_keys[:, segment].transpose(1, 0, 2)
    end = foot_keys[:, segment + 1].transpose(1, 0, 2)
    support = (np.linalg.norm(shift-end, axis=2) < 1e-5) & (abs(shift[:, :, 1]) < 1e-5)
    require(np.all(support.any(axis=1)), "存在无支撑的采样段")
    return shift, support


def evaluate(clip, original):
    clock = clip["clocks"]
    ankle, toe = clip["ankle"], clip["toe"]
    actual_shift, actual_support = support_plan(original, clock[1:])
    actual_error = np.linalg.norm(ankle[1:] - ankle[0] - actual_shift, axis=2)
    measured = np.where(actual_support, actual_error, -1.)
    row, foot = np.unravel_index(np.argmax(measured), measured.shape)
    shift, support = support_plan(original, GRID)
    # 先在实际帧减原计划，再插值误差。否则跨过落脚边界时会把摆动轨迹混入支撑漂移。
    planned = eased_keys(original[FEET], clock)
    drift = aligned(clock, ankle - ankle[0] - planned)
    error = drift[support]
    toe_y = aligned(clock, (toe - toe[0] - planned)[:, :, 1])[support]
    y = error[:, 1]
    slip = np.linalg.norm(error[:, [0, 2]], axis=1)
    total = np.linalg.norm(error, axis=1)
    # 重心代理：双肩与双股根的几何中心投影至 XZ 面。单支撑取踝点，双支撑取踝连线。
    ankles = (ankle[0] + shift + drift)[:, :, [0, 2]]
    a = np.where(support[:, :1], ankles[:, 0], ankles[:, 1])
    b = np.where(support[:, 1:], ankles[:, 1], ankles[:, 0])
    line = b - a
    delta = clip["trunk"][:, [0, 2]] - a
    fraction = (line*delta).sum(axis=1) / np.maximum((line*line).sum(axis=1), 1e-12)
    gap = np.linalg.norm(delta - line*fraction.clip(0, 1)[:, None], axis=1)
    pelvis = clip["pelvis"] - clip["pelvis_start"]
    worst = int(np.argmax(total))
    i, side = np.argwhere(support)[worst]
    return dict(frames=clip["frames"], max_dt_s=clip["max_dt_s"], support_samples=len(total),
                measured_peak_u=float(measured[row, foot]), measured_frame=clip["first_frame"] + int(row),
                measured_side="LR"[foot], measured_clock_s=float(clip["clocks"][row]),
                target_curve_max_u=clip["target_error"],
                ankle_rmse_u=float(np.sqrt(np.mean(total**2))), ankle_max_u=float(max(total)),
                worst_s=float(GRID[i]), worst_side="LR"[side], worst_xyz_u=error[worst].tolist(),
                vertical_rmse_u=float(np.sqrt(np.mean(y*y))), vertical_max_u=float(max(abs(y))),
                horizontal_rmse_u=float(np.sqrt(np.mean(slip*slip))), horizontal_max_u=float(max(slip)),
                toe_y_min_u=float(min(toe_y)), toe_y_max_u=float(max(toe_y)),
                pelvis_drop_u=float(-min(pelvis[:, 1])), pelvis_end_u=pelvis[-1].tolist(),
                pelvis_speed_u_s=clip["pelvis_speed"], pelvis_stop_error_u=clip["settle_error"],
                trunk_support_gap_max_u=float(max(gap)), trunk_support_gap_mean_u=float(np.mean(gap)))


def inspect(path, profile, person, card, calibration):
    digest = hashlib.sha256()
    rows = read_events(path, digest)
    build, start = next(rows), next(rows)
    require((build["part"], build["person"], build["profile"], build["source"]) ==
            ("lower", person, profile, card) and build["assembly"] == start["assembly"] and
            build["pid"] == start["pid"], "任务身份不符")
    abmx = "KKABMX.Core" in start["plugins"]
    if not abmx:
        calibration = dict(bend=[0., 0., 0.], reach=[0., 0., 0.])
    clips, pending = {}, []
    clean = False
    for row in rows:
        event = row["event"]
        require(row["session"] == start["session"], "会话变化")
        if event == "bulk_actor":
            actor = row
        elif event == "bulk_begin":
            require(row["group"] == "lower" and not pending and row["name"] not in clips, "动作组错误")
            pending = [row]
        elif event == "bulk_end":
            clips[row["name"]] = sample_clip(pending + [row], actor)
            pending = []
        elif pending:
            pending.append(row)
        elif event == "cleanup":
            clean = row["empty"]
    require(event == "complete" and clean and set(clips) == {name + s for name in NAMES for s in ("_fix", "_raw")},
            "需要九对下肢动作和完整清场")
    pairs = {}
    for name in NAMES:
        raw, fixed = clips[name + "_raw"], clips[name + "_fix"]
        if not abmx:
            require(np.array_equal(raw["keys"], fixed["keys"]), "未加载 ABMX 时错误应用了补偿")
        ankle_change = np.linalg.norm(raw["keys"][FEET] - fixed["keys"][FEET], axis=2)
        item = dict(compensation_replay_error_u=check_offsets(raw, fixed, calibration),
                    ankle_key_change_max_u=float(ankle_change.max()))
        for label, clip in (("raw", raw), ("fix", fixed)):
            item[label] = evaluate(clip, raw["keys"])
        item["regressions"] = [k for k in ("ankle_rmse_u", "vertical_rmse_u", "horizontal_rmse_u",
                                          "ankle_max_u", "trunk_support_gap_max_u", "pelvis_stop_error_u")
                               if item["fix"][k] > item["raw"][k]]
        pairs[name] = item
    return dict(sha256=digest.hexdigest(), source=card, session=start["session"], abmx=abmx,
                implementation=build["hashes"]["批采下肢.cs"], pairs=pairs)


def pooled(pairs):
    result = dict(pairs=len(pairs), frames=sum(p[k]["frames"] for p in pairs for k in ("raw", "fix")))
    for label in ("raw", "fix"):
        cases = [p[label] for p in pairs]
        weights = [c["support_samples"] for c in cases]
        summary = {k: float(np.sqrt(np.average([c[k]**2 for c in cases], weights=weights)))
                   for k in ("ankle_rmse_u", "vertical_rmse_u", "horizontal_rmse_u")}
        summary.update({k: max(c[k] for c in cases) for k in
                        ("ankle_max_u", "measured_peak_u", "vertical_max_u", "horizontal_max_u", "trunk_support_gap_max_u",
                         "target_curve_max_u", "pelvis_speed_u_s",
                         "pelvis_stop_error_u")})
        summary["toe_y_min_u"] = min(c["toe_y_min_u"] for c in cases)
        summary["toe_y_max_u"] = max(c["toe_y_max_u"] for c in cases)
        summary["support_samples"] = sum(weights)
        result[label] = summary
    result["higher_ankle_rmse"] = sum("ankle_rmse_u" in p["regressions"] for p in pairs)
    result["max_key_replay_error_u"] = max(p["compensation_replay_error_u"] for p in pairs)
    return result


def audit(root):
    current = json.loads((root / "批次清单.json").read_bytes())
    previous = json.loads((PREVIOUS / "采集验收.json").read_bytes())
    gains, jobs = {}, {}
    for path in sorted(root.glob("*/P??/lower/observations.jsonl")):
        profile, code, part, _ = path.relative_to(root).parts
        person = int(code[1:])
        card = current["cards"][person]
        require(card == previous["jobs"][f"ABMX与FKIK/{code}/contact"]["actors"][0]["source"], "卡号与拟合样本不符")
        if code not in gains:
            gains[code] = fit(person, previous)
        jobs[f"{profile}/{code}/{part}"] = inspect(path, profile, person, card, gains[code])
    require(jobs, "没有已完成的 lower 作业")
    require(len({job["session"] for job in jobs.values()}) == len(jobs), "不同作业重复使用会话")
    scheduled = {f"{profile}/P{i:02d}/lower" for profile, tasks in current["jobs"].items()
                 for i, part in tasks if part == "lower"}
    by_card = {c: pooled([pair for key, j in jobs.items() if key.split("/")[1] == c
                          for pair in j["pairs"].values()]) for c in gains}
    pairs = [p for j in jobs.values() for p in j["pairs"].values()]
    changed = [p for p in pairs if p["ankle_key_change_max_u"] > 0]
    return dict(scope="每段 120 个 60 Hz 同时刻插值点，measured_peak 用实播原帧。原计划相邻两键不移动的踝为支撑，基准为实测起始骨点加原计划平移。",
                geometry="趾骨与踝骨高度相对各自起点。双肩与双股根的平均位置投影到 XZ，取其到实测支撑踝点或两踝连线的距离。",
                regression="相同动作同卡比较，指标严格增大即列出，含采样抖动。P00/P02/P03 和未加载 ABMX 时不改键。changed 只统计踝键发生变化的配对。",
                missing=sorted(scheduled - jobs.keys()), extra=sorted(jobs.keys() - scheduled),
                fit=gains, by_card=by_card, summary=pooled(pairs), changed=pooled(changed) if changed else None,
                by_motion={n: pooled([j["pairs"][n] for j in jobs.values()]) for n in NAMES}, jobs=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    print(json.dumps(audit(parser.parse_args().batch), ensure_ascii=False, allow_nan=False, indent=2))
