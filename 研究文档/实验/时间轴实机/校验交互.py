"""第 26 批实播中的肩髋触点、两人传递点和新目标迁移。传入批次根目录。"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from 校验批采 import check_group, read_events, require


ANCHORS = {"shoulder_L": 4, "shoulder_R": 1, "hip_L": 7, "hip_R": 10}
DUO = ("shake", "pass")
TRANSFER = ("point_R", "grasp_L")
CASES = (*ANCHORS, *DUO, *TRANSFER)


def expected():
    return {name + "_" + variant: count * (2 if name in DUO else 1)
            for name in CASES for variant, count in (("raw", 2), ("adjusted", 3))}


def endpoints(track):
    return np.asarray(track["target"]) + np.asarray([key["delta"] for key in track["keys"][2:4]])


def measure(rows, cast, name, variant, reference):
    """Both versions are scored against the uncorrected goal, never against the shifted IK command."""
    double = name in DUO
    hands = [(0, 6), (1, 3)] if double else [(0, 3 if name.endswith("_L") else 6)]
    tracks = {(r["person"], r["index"]): r for r in rows if r["event"] == "bulk_position"}
    required = {(cast[slot]["person"], wrist - j) for slot, wrist in hands
                for j in range(2 if variant == "raw" else 3)}
    require(tracks.keys() == required, name + " 轨道侧别错误")
    wrist_tracks = [tracks[cast[slot]["person"], w] for slot, w in hands]
    if variant == "raw":
        reference = endpoints(wrist_tracks[0])
        if double:
            require(np.allclose(reference, endpoints(wrist_tracks[1]), atol=2e-6, rtol=0),
                    name + " 两腕传递点不一致")
    samples = [r for r in rows if r["event"] == "bulk_sample" and r["stage"] == "playing"
               and 1 <= r["clock"] <= 1.5]
    clock = np.asarray([s["clock"] for s in samples])
    require(len(clock) >= 2 and clock[0] < 1.25 <= clock[-1], name + " 缺少窗口两端样本")
    phase = 2 * (clock[:, None] - 1)
    eased = phase**2 * (3 - 2 * phase)

    def path(points):
        return points[0] + eased * (points[1] - points[0])

    def series(slot, joint, field):
        return np.asarray([r["actors"][slot]["ik"][joint][field] for r in samples])

    def peak(*differences):
        errors = np.stack([np.linalg.norm(d, axis=1) for d in differences])
        side, i = np.unravel_index(np.argmax(errors), errors.shape)
        return dict(u=float(errors[side, i]), slot=int(side), frame=samples[i]["frame"], clock_s=clock[i])

    wrists = [series(slot, wrist, 3) for slot, wrist in hands]
    target = [series(slot, wrist, 1) for slot, wrist in hands]
    requested = path(reference)
    placement = peak(*(v - requested for v in wrists))
    if name in ANCHORS:
        contact = peak(wrists[0] - series(0, ANCHORS[name], 3))
    elif double:
        contact = peak(wrists[0] - wrists[1])
    else:
        contact = placement
    command = peak(*(path(endpoints(t)) - v for t, v in zip(wrist_tracks, target, strict=True)))
    result = dict(frames=rows[-1]["frames"], used=len(clock), first_s=clock[0], last_s=clock[-1],
                  contact=contact, placement=placement, command_readback=command,
                  wrist_tracking=peak(*(w - v for w, v in zip(wrists, target, strict=True))),
                  correction=peak(*(path(endpoints(t)) - requested for t in wrist_tracks)))
    return result, reference


def inspect_job(root, job, manifest):
    profile, card, part = job.split("/")
    person = int(card[1:])
    digest = hashlib.sha256()
    events = read_events(root / job / "observations.jsonl", digest)
    build, start, scene = next(events), next(events), next(events)
    require((build["profile"], build["person"], build["part"]) == (profile, person, part)
            and build["source"] == manifest["cards"][person]
            and build["partner"] == manifest["cards"][(person + 1) % 6], job + " 人物或环境不符")
    require((build["event"], start["event"], scene["event"]) == ("build", "start", "scene")
            and build["pid"] == start["pid"] and build["assembly"] == start["assembly"], job + " 缺少启动信息")
    plan = expected()
    cast, rows, results = [], [], {}
    previous = scene
    for r in events:
        require(r["session"] == start["session"] and r["frame"] >= previous["frame"], job + " 会话不连续")
        event = r["event"]
        if event == "bulk_actor":
            require(r["ik_enabled"] and not r["fk_enabled"] and len(r["targets"]) == 13, job + " IK 未开启")
            cast.append(r)
        elif event == "bulk_begin":
            require(len(cast) == 2 and not rows and r["group"] == "interact", job + " 组边界错误")
            key = r["name"]
            require(key == next(iter(plan), None), job + " 配对次序或名称错误 " + key)
            rows = [r]
        elif event == "bulk_end":
            rows.append(r)
            check_group(rows, cast, plan.pop(key))
            name, variant = key.rsplit("_", 1)
            pair = results.setdefault(name, {})
            record, goal = measure(rows, cast, name, variant, pair.get("raw_goal"))
            pair[variant] = record
            pair["raw_goal"] = goal
            if variant == "adjusted":
                pair["raw_goal"] = goal.tolist()
            rows = []
        elif event == "cleanup":
            require(r["empty"] and not plan and not rows and not r["tracks"], job + " 工作室未恢复")
        elif event == "complete":
            require(previous["event"] == "cleanup" and next(events, None) is None, job + " 缺少结束记录")
        elif event != "selection_recovery":
            require(rows and event in ("bulk_sample", "bulk_position", "registered", "register_request"),
                    job + " 异常事件 " + event)
            rows.append(r)
        previous = r
    require(previous["event"] == "complete", job + " 未结束")
    return dict(session=start["session"], sha256=digest.hexdigest(), pairs=results)


def stats(pairs, metric):
    result = {"pairs": len(pairs)}
    for variant in ("raw", "adjusted"):
        values = [pair[variant][metric] for _, _, pair in pairs]
        peaks = [x["u"] for x in values]
        i = int(np.argmax(peaks))
        result[variant] = dict(median_u=float(np.median(peaks)),
                               worst=dict(job=pairs[i][0], name=pairs[i][1], **values[i]))
    delta = [pair["raw"][metric]["u"] - pair["adjusted"][metric]["u"] for _, _, pair in pairs]
    i = int(np.argmin(delta))
    result.update(improved=sum(d > 0 for d in delta), worsened=sum(d < 0 for d in delta),
                  median_reduction_u=float(np.median(delta)),
                  smallest_reduction=dict(job=pairs[i][0], name=pairs[i][1], u=delta[i]))
    return result


def analyze(root):
    manifest = json.loads((root / "批次清单.json").read_bytes())
    expected_jobs = {f"{profile}/P{n:02d}/interact" for profile, tasks in manifest["jobs"].items()
                     for n, part in tasks if part == "interact"}
    found = {path.parent.relative_to(root).as_posix()
             for path in root.glob("*/P*/interact/observations.jsonl")}
    require(found and found <= expected_jobs, "无交互样本或存在计划外交互任务")
    jobs = {job: inspect_job(root, job, manifest) for job in sorted(found)}
    pairs = [(job, name, pair) for job, task in jobs.items() for name, pair in task["pairs"].items()]
    records = [pair[v] for _, _, pair in pairs for v in ("raw", "adjusted")]
    summary = {}
    for category, names in (("touch", ANCHORS), ("duo", DUO), ("transfer", TRANSFER)):
        subset = [item for item in pairs if item[1] in names]
        summary[category] = stats(subset, "contact")
        if category == "duo":
            summary["duo_placement"] = stats(subset, "placement")
    return dict(complete=found == expected_jobs, missing=sorted(expected_jobs - found),
                conventions=[
                    "各自实播 1–1.5 秒闭区间，按实测帧取峰值。汇总以同人物、同环境、同动作的配对为单位，单位 U。",
                    "肩髋取腕骨到当前肩或股根骨的距离。握手、递交取双腕骨间距，另报两腕到原计划传递点距离的较大者。",
                    "伸手、抓取取腕骨到原计划点距离。只测腕部定位，无物体、持握或手指接触。新目标沿用前序校准，未使用本目标原始反馈。",
                    "raw_goal 为原轨 1、1.5 秒的世界坐标。两组按各自 clock 复算原目标缓动，调整后 IK 命令仅用于回读核对。"],
                groups=len(records), frames=sum(r["frames"] for r in records), used=sum(r["used"] for r in records),
                max_command_error_u=max(r["command_readback"]["u"] for r in records),
                summary=summary, by_action={name: stats([p for p in pairs if p[1] == name], "contact")
                                            for name in CASES}, jobs=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.root), ensure_ascii=False, allow_nan=False, separators=(",", ":")))
