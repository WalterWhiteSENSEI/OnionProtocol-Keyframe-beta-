"""核对第 26 批交互候选的独立重放。峰值比较使用各自实播时钟。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

from 校验交互 import ANCHORS, DUO, TRANSFER, measure
from 校验批采 import check_group, read_events, require
from 选择交互轨 import select


def check_motion(rows, actors, plan, pair):
    name, variant = plan["name"], plan["variant"]
    audit = check_group(rows, actors, len(plan["tracks"]))
    planned = {(actors[t["slot"]]["person"], t["index"]): t for t in plan["tracks"]}
    for track in rows:
        if track["event"] != "bulk_position":
            continue
        expected = planned.pop((track["person"], track["index"]), None)
        require(expected and (track["bone"], track["path"]) == (expected["bone"], expected["path"]),
                name + " IK 轨道绑定错误")
        delta = np.asarray([key["delta"] for key in track["keys"]], dtype=np.float32)
        require(np.array_equal(delta, np.asarray(expected["delta"], dtype=np.float32)),
                name + " 世界增量与预选轨道不符")
    require(not planned, name + " 缺少预选轨道")
    reference = np.asarray(pair["raw_goal"])
    measured, goal = measure(rows, actors, name, variant, reference)
    require(np.allclose(goal, reference, atol=2e-6, rtol=0), name + " 原始传递点变化")
    comparison = {}
    for field in ("placement", "contact"):
        selected = pair[variant][field]["u"]
        raw = pair["raw"][field]["u"]
        replay = measured[field]["u"]
        comparison[field] = dict(selected_u=selected, raw_u=raw, replay_u=replay,
                                 vs_selected_u=replay - selected, vs_raw_u=replay - raw)
    return dict(variant=variant, **audit, window=measured, comparison=comparison)


def inspect(root, source, plan, proof, selection_sha):
    job = source.replace("/interact", "/replay")
    with (root / source / "observations.jsonl").open("rb") as f:
        original = map(json.loads, f)
        original_build = next(original)
        shapes = [next(r["shape"] for r in original if r["event"] == "bulk_actor") for _ in range(2)]
    digest = hashlib.sha256()
    events = read_events(root / job / "replay.jsonl", digest)
    build, start, scene = next(events), next(events), next(events)
    require((build["event"], start["event"], scene["event"]) == ("build", "start", "scene")
            and build["part"] == "replay" and build["selection_sha256"] == selection_sha
            and build["basis_sha256"] == proof["sha256"]
            and all(build[k] == original_build[k] for k in ("profile", "person", "source", "partner"))
            and build["assembly"] == start["assembly"] and build["pid"] == start["pid"],
            job + " 重放配置、来源或选轨摘要不符")
    require(start["session"] == scene["session"] != proof["session"] and not scene["playing"]
            and scene["tracks"] == scene["objects"] == 0, job + " 初态或会话错误")
    expected = {m["name"] + "_" + m["variant"]: m for m in plan["motions"]}
    actors, pending, groups = [], [], {}
    previous = scene
    for row in events:
        event = row["event"]
        require(row["session"] == start["session"] and row["frame"] >= previous["frame"], job + " 时序错误")
        if event == "bulk_actor":
            require(not pending and not groups and len(actors) < 2 and row["shape"] == shapes[len(actors)]
                    and row["ik_enabled"] and not row["fk_enabled"] and len(row["targets"]) == 13,
                    job + " 人物槽位、体型或 IK 模式不符")
            actors.append(row)
        elif event == "bulk_begin":
            require(not pending and len({a["person"] for a in actors}) == 2 and row["group"] == "interact"
                    and row["name"] in expected, job + " 重放组缺失、重复或非选定版本")
            pending = [row]
        elif event == "bulk_end":
            require(pending, job + " 缺少开始事件")
            motion = expected.pop(pending[0]["name"])
            name = motion["name"]
            groups[name] = check_motion(pending + [row], actors, motion, proof["pairs"][name])
            pending = []
        elif event == "cleanup":
            require(not pending and not expected and row["empty"] and row["selected"] == 0
                    and all(row[k] == scene[k] for k in ("clock", "duration", "objects", "tracks", "playing")),
                    job + " 清场未通过或有漏项")
        elif event == "complete":
            require(previous["event"] == "cleanup" and next(events, None) is None, job + " 未完整结束")
        elif event != "selection_recovery":
            require(pending and event in ("bulk_position", "bulk_sample", "register_request", "registered"),
                    job + " 意外事件 " + event)
            pending.append(row)
        previous = row
    require(previous["event"] == "complete", job + " 日志中断")
    counts = Counter(groups=len(groups))
    for group in groups.values():
        counts.update(frames=group["frames"], tracks=group["tracks"], keys=group["keys"],
                      used=group["window"]["used"])
    return dict(session=start["session"], sha256=digest.hexdigest(), source_sha256=proof["sha256"],
                cleanup=True, counts=counts, motions=groups)


def compare(items, field):
    peaks = []
    for job, name, group in items:
        m = group["comparison"][field]
        peaks.append(dict(job=job, name=name, variant=group["variant"], **m,
                          clock_s=group["window"][field]["clock_s"], frame=group["window"][field]["frame"]))
    result = dict(count=len(peaks), worst=max(peaks, key=lambda p: p["replay_u"]))
    for score in ("raw_u", "selected_u", "replay_u"):
        result[score] = dict(median=median(p[score] for p in peaks), maximum=max(p[score] for p in peaks))
    for key in ("vs_selected_u", "vs_raw_u"):
        result[key] = dict(improved=sum(p[key] < 0 for p in peaks), worsened=sum(p[key] > 0 for p in peaks),
                           unchanged=sum(p[key] == 0 for p in peaks), median=median(p[key] for p in peaks),
                           worst=max(peaks, key=lambda p: p[key]))
    return result


def analyze(root, metrics_path, selection_path):
    raw_metrics = metrics_path.read_bytes()
    metrics = json.loads(raw_metrics)
    raw_selection = selection_path.read_bytes()
    selection_sha = hashlib.sha256(raw_selection).hexdigest()
    selected = json.loads(raw_selection)
    regenerated = select(root, metrics)
    require(all(regenerated[k] == selected[k] for k in ("jobs", "times_s", "curve", "space")),
            "原日志、指标与选轨记录不符")
    plans = {source.replace("/interact", "/replay"): source for source in selected["jobs"]}
    found = {p.parent.relative_to(root).as_posix() for p in root.glob("*/P*/replay/replay.jsonl")}
    require(found and found <= plans.keys(), "无重放日志或有计划外任务")
    jobs, totals, items = {}, Counter(), []
    for job in sorted(found):
        source = plans[job]
        record = inspect(root, source, selected["jobs"][source], metrics["jobs"][source], selection_sha)
        jobs[job] = record
        totals.update(record["counts"])
        items.extend((job, name, g) for name, g in record["motions"].items())
    require(len({v["session"] for v in jobs.values()}) == len(jobs), "重复的重放会话")
    restore = {key: max(actor[key] for _, _, g in items for actor in g["actors"])
               for key in ("restore_bone_u", "restore_bone_deg", "restore_input_u", "restore_target_u")}
    summary = {"placement": compare(items, "placement")}
    for kind, names in (("touch", ANCHORS), ("duo", DUO), ("transfer", TRANSFER)):
        subset = [item for item in items if item[1] in names]
        summary[kind] = compare(subset, "contact")
        if kind == "duo":
            summary["duo_placement"] = compare(subset, "placement")
    for baseline in ("selected", "raw"):
        summary["worsened_vs_" + baseline] = sum(
            any(g["comparison"][field]["vs_" + baseline + "_u"] > 0
                for field in (("placement", "contact") if name in DUO else ("placement",)))
            for _, name, g in items)
    return dict(complete=found == plans.keys(), missing=sorted(plans.keys() - found),
                metrics_sha256=hashlib.sha256(raw_metrics).hexdigest(), selection_sha256=selection_sha,
                conventions=["对比重放、原选版本及未补偿 raw 的 1–1.5 秒实播峰值。各自时钟独立，微小正差也计作退化。",
                             "touch 为实际腕到目标骨，duo 为双腕间距，placement 为腕到原目标。单人按定位，双人任一指标增加即计退化。",
                             "逐轨核对角色槽位、IK 索引、导引路径、骨名和五个 float32 世界坐标增量。恢复量对比每组 before 和 restored。"],
                totals=totals, restore_max=restore, summary=summary, jobs=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.root, args.metrics, args.selection), ensure_ascii=False,
                     allow_nan=False, separators=(",", ":")))
