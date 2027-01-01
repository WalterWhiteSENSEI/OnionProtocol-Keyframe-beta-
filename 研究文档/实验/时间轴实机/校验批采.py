"""离线核对第 25 批原始事件。传入批次目录，仅向标准输出写 JSON。"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def planned(part, person):
    """独立列出采集设计中的动作与轨数，避免重复动作抵消缺样。"""
    if part in ("arm", "compat"):
        tracks = ({"single_R": 4, "single_L": 4, "paired": 8, "alternating": 8}
                  if part == "arm" else {"same_R": 12, "same_L": 12, "cross_R": 12, "cross_L": 12})
        return {f"{part}/{name}_{start}": n for name, n in tracks.items()
                for start in ("neutral", "raised")}
    if part == "body":
        cases = {name: 2 for name in (
            "head/nod", "head/turn", "spine/bend", "spine/turn", "spine/lean", "spine/counter_turn",
            "pelvis/pitch", "pelvis/yaw", "pelvis/roll", "pelvis/diagonal",
            "leg/opposite_swing" if person % 3 == 2 else "head/tilt")}
        cases["leg/bilateral_bend"] = 4
        sides = {"leg/lift": 2, "leg/outward": 2, "foot/pitch": 2, "foot/roll": 2,
                 "finger/thumb_index": 6, "finger/four_digit_wave": 12}
    else:
        cases = {"sit/lower_rise": 13, "sit/deep_rise": 13}
        cases.update({name: 13 for i, name in enumerate(("weight/rock", "sit/seat_hold", "plant/both_fixed"))
                      if i != person % 3})
        cases.update({"duo/" + name: 4 for name in ("meet", "raise", "lower", "sweep")})
        sides = {"weight/shift": 13, "walk/step": 13, "walk/turn": 13, "plant/stand": 13,
                 "touch/cross_shoulder": 2, "touch/same_hip": 2}
    cases.update({name + side: n for name, n in sides.items() for side in ("_R", "_L")})
    return cases


def full_plan(part):
    if part == "whole":
        items = {"bow_recover": 11, "lift_both": 49, "handoff_LR": 43, "handoff_RL": 43}
        items.update({name + side: count for name, count in (("scan", 5), ("point", 21), ("grip", 30))
                      for side in ("_L", "_R")})
    elif part == "lower":
        items = {label + version: 13 for label in ("sit", "squat", "stand_L", "stand_R", "turn_L", "turn_R",
                 "side_L", "side_R", "forward_stop") for version in ("_raw", "_fix")}
    elif part == "interact":
        items = {label + version: count * (2 if label in ("shake", "pass") else 1)
                 for label in ("shoulder_L", "shoulder_R", "hip_L", "hip_R", "shake", "pass", "point_R", "grasp_L")
                 for version, count in (("_raw", 2), ("_adjusted", 3))}
    elif part == "native":
        items = {label: 13 for label in ("reach_left", "reach_right", "lift_pair", "carry_pair", "pick_low",
                                        "cross_body", "extend_pair", "beyond_reach")}
    else:
        raise ValueError("未知动作类别")
    return {part + "/" + label: count for label, count in items.items()}


def full_schedule():
    tasks = {}
    for n in range(6):
        for profile in ("精简", "骨骼插件与Az", "ABMX", "ABMX与FKIK"):
            extra = profile in ("精简", "骨骼插件与Az")
            if extra:
                for part in ("whole", "native"):
                    tasks[n, part, profile] = full_plan(part)
            if not extra or n in (4, 5):
                for part in ("lower", "interact"):
                    tasks[n, part, profile] = full_plan(part)
    return tasks


def schedule():
    tasks = {}
    for person in range(6):
        for profile in ("精简", "骨骼插件与Az"):
            for part in ("arm", "compat"):
                tasks[person, part, profile] = planned(part, person)
        tasks[person, "body", "ABMX" if person else "精简"] = planned("body", person)
        tasks[person, "contact", "ABMX与FKIK"] = planned("contact", person)
    return tasks


def vector(v, size):
    require(isinstance(v, list) and len(v) == size and
            all(type(x) in (float, int) and math.isfinite(x) for x in v), f"无效的 {size} 维向量")
    return v


def check_keys(track, closed=True):
    keys = track["keys"]
    require([k["t"] for k in keys] == [0, .5, 1, 1.5, 2], "五键时间不符")
    channel = "q" if track["event"] == "bulk_rotation" else "p"
    if closed:
        require(keys[0][channel] == keys[-1][channel], "起止键不闭合")
    for key in keys:
        require(key["curve"] == [[0, 0, 0, 0], [1, 1, 0, 0]], "缓动切线变化")
        if channel == "q":
            require(abs(math.hypot(*vector(key["q"], 4)) - 1) < 1e-5, "非单位旋转")
        else:
            p, initial = vector(key["p"], 3), vector(track["initial"], 3)
            delta = vector(key["delta"], 3)
            parent = track["parent"]
            require(len(parent) == 4 and parent[3] == [0, 0, 0, 1], "父级矩阵错误")
            world = [sum(k * (v - b) for k, v, b in zip(vector(row, 4)[:3], p, initial, strict=True))
                     for row in parent[:3]]
            require(math.dist(world, delta) < 2e-5, "位置键未还原世界增量")


def distance(a, b):
    return float(np.linalg.norm(a - b, axis=-1).max())


def angle(a, b):
    # 四元数正负号等价。使用弦长避免小角度 arccos 舍入。
    chord = np.minimum(np.linalg.norm(a - b, axis=-1), np.linalg.norm(a + b, axis=-1))
    return math.degrees(4 * math.asin(min(1, float(chord.max()) / 2)))


def actor_motion(samples, slot, actor, tracks):
    states = [s["actors"][slot] for s in samples]
    require(all(s["person"] == actor["person"] for s in states), "人物字典键变化")
    roots = np.asarray([s["root"] for s in states], dtype=float)
    require(roots.shape == (len(states), 4, 4) and np.isfinite(roots).all(), "根节点矩阵异常")
    ik = bool(actor["targets"])
    field = "ik" if ik else "fk"
    bindings = actor["targets"] if ik else actor["bones"]
    driven = []
    for t in tracks:
        if t["person"] != actor["person"]:
            continue
        index, = [i for i, b in enumerate(bindings) if b["guide"] == t["guide"]]
        if ik:
            require(t["index"] == index and bindings[index]["path"] == t["path"]
                    and bindings[index]["bone"] == t["bone"], "IK 目标不符")
        else:
            require(bindings[index]["active"] and bindings[index]["name"] == t["bone"], "FK 骨骼不符")
        driven.append(index)

    def series(name, channel, width, count):
        v = np.asarray([[bone[channel] for bone in s[name]] for s in states], dtype=float)
        require(v.shape == (len(states), count, width) and np.isfinite(v).all(), name + " 采样维度错误或非有限值")
        if width == 4:
            require(np.all(np.abs(np.linalg.norm(v, axis=-1) - 1) < 1e-4), name + " 骨骼四元数无效")
            v /= np.linalg.norm(v, axis=-1, keepdims=True)
        return v

    n = len(actor["bones"])
    require(n > 0 and all(len(s["ik"]) == len(actor["targets"]) for s in states), "骨骼或目标缺失")
    pos = series("fk", 1, 3, n)
    rot = series("fk", 2, 4, n)
    series("fk", 3, 4, n)
    result = {"person": actor["person"], "driven": len(driven),
              "restore_bone_u": distance(pos[-1], pos[0]), "restore_bone_deg": angle(rot[-1], rot[0])}
    inputs = series(field, 0, 3, len(bindings))
    if ik:
        series("fk", 0, 3, n)
        goals = series("ik", 1, 3, len(bindings))
        series("ik", 2, 4, len(bindings))
        result.update(restore_target_u=distance(goals[-1], goals[0]),
                      restore_input_u=distance(inputs[-1], inputs[0]))
        pos = series("ik", 3, 3, len(bindings))
        rot = series("ik", 4, 4, len(bindings))
    else:
        delta = (inputs[-1] - inputs[0] + 180) % 360 - 180
        result["restore_input_deg"] = float(np.abs(delta).max())
    if driven:
        shift = distance(pos[2:-2, driven], pos[1, driven])
        turn = angle(rot[2:-2, driven], rot[1, driven])
        result.update(motion_u=shift, motion_deg=turn)
        require(shift > 1e-6 or turn > .001, "驱动骨骼无实测运动")
    return result


def check_group(rows, cast, expected):
    begin, end = rows[0], rows[-1]
    require((begin["group"], begin["name"]) == (end["group"], end["name"]), "动作首尾不对应")
    frames = end["frames"]
    require(frames >= 3 and end["tracks"] == 0 and begin["tracks"] == expected, "帧数、轨数或回收不符")
    samples = [r for r in rows if r["event"] == "bulk_sample"]
    require([r["stage"] for r in samples] == ["before", "start"] + ["playing"] * frames + ["after", "restored"],
            "采样阶段有缺失或重复")
    for r in samples:
        active = r["stage"] not in ("before", "restored")
        require(math.isfinite(r["clock"]) and r["tracks"] == (expected if active else 0)
                and r["playing"] == (r["stage"] == "playing")
                and len(r["actors"]) == len(cast), "采样轨数、播放状态或人物数不符")
    play = samples[2:-2]
    require(all(b["frame"] == a["frame"] + 1 and b["clock"] > a["clock"]
                for a, b in zip(play, play[1:])), "实播跳帧或时钟未递增")
    require(samples[1]["clock"] == 0 and 0 <= play[0]["clock"] and play[-2]["clock"] < 2 <= play[-1]["clock"]
            and samples[-2]["clock"] == play[-1]["clock"] and samples[-1]["clock"] == samples[0]["clock"],
            "播放起止时钟或恢复时钟不符")
    ik = bool(cast[0]["targets"])
    event, model = ("bulk_position", "guideObjectPos") if ik else ("bulk_rotation", "guideObjectRot")
    tracks = [r for r in rows if r["event"] in ("bulk_rotation", "bulk_position")]
    require(len(tracks) == len({(t["person"], t["guide"]) for t in tracks}) == expected, "写入轨道重复或不完整")
    if not ik:
        requests = [r for r in rows if r["event"] == "register_request"]
        registered = [r for r in rows if r["event"] == "registered"]
        for i, (req, reg, t) in enumerate(zip(requests, registered, tracks, strict=True), 1):
            require(req["selected"] and req["guide"] == reg["guide"] == t["guide"]
                    and reg["actor"] == t["person"] and reg["tracks"] == i and reg["model"] == model
                    and reg["owner"] == "Timeline", "轨道注册与写入不符")
    for t in tracks:
        require(t["event"] == event and t["model"] == model and samples[0]["frame"] <= t["frame"] < samples[1]["frame"],
                "写轨类型或时序不符")
        travels = begin["group"] == "lower" and begin["name"].startswith(("side_", "forward_stop_"))
        check_keys(t, closed=not travels)
    actors = [actor_motion(samples, i, a, tracks) for i, a in enumerate(cast)]
    require(sum(a["driven"] for a in actors) == expected and
            sum(a["driven"] > 0 for a in actors) == (2 if begin["group"] == "duo" or
                (begin["group"] == "interact" and begin["name"].startswith(("shake_", "pass_"))) else 1), "驱动人物有误")
    return dict(frames=frames, tracks=expected, keys=expected * 5, actors=actors,
                first_s=play[0]["clock"], last_s=play[-1]["clock"],
                max_step_s=max(b["clock"] - a["clock"] for a, b in zip(play, play[1:])))


def read_events(path, digest):
    with path.open("rb") as stream:
        for line in stream:
            digest.update(line)
            yield json.loads(line)


def inspect(path, manifest, task, plan, sources):
    person, part, profile = task
    contact = part in ("contact", "interact")
    ik_mode = contact or part in ("lower", "native", "sync", "refine", "shoulder")
    digest = hashlib.sha256()
    events = read_events(path, digest)
    build, start, scene = next(events), next(events), next(events)
    require((build["event"], start["event"], scene["event"]) == ("build", "start", "scene"), "缺少启动事件")
    require((build["person"], build["part"], build["profile"]) == task and
            start["assembly"] == build["assembly"] and start["pid"] == build["pid"], "任务与工作室不匹配")
    require(scene["objects"] == scene["tracks"] == 0 and not scene["playing"], "工作室初态非空")
    cast, actors, groups, pending = [], [], {}, []
    last = scene
    for row in events:
        event = row["event"]
        require(row["session"] == start["session"] == scene["session"] and row["frame"] >= last["frame"],
                "日志混入另一会话或帧号回退")
        if event == "bulk_actor":
            slot = len(cast)
            require(slot <= int(contact) and not groups and not pending, "额外人物或人物描述时序错误")
            card = (person + slot) % 6
            source = build["partner" if slot else "source"]
            height = manifest["heights"][card]
            require(source == manifest["cards"][card] and
                    build["partner_height" if slot else "primary_height"] == height, "人物卡来源不符")
            require(row["ik_enabled"] == ik_mode and row["fk_enabled"] != ik_mode and
                    len(row["targets"]) == (13 if ik_mode else 0) and row["bones"], "人体绑定或模式不符")
            shape = vector(row["shape"], 44)
            require(abs(shape[0] - height) < 1e-6, f"P{card:02d} 身高不符：{height} → {shape[0]}")
            actors.append(dict(card=card, person=row["person"], source=source, source_height=height,
                               loaded_height=shape[0], bones=len(row["bones"]), targets=len(row["targets"]),
                               shape_sha256=hashlib.sha256(json.dumps(shape).encode()).hexdigest()))
            if sources is not None:
                raw = np.asarray(sources[card][2])
                clipped = raw.clip(0, 1)
                error = float(np.max(np.abs(clipped - shape)))
                require(error < 1e-6, f"P{card:02d} 实载身形与源卡钳制值不符，最大差 {error}")
                actors[-1].update(clamped=int((clipped != raw).sum()), shape_max_error=error)
            cast.append(row)
        elif event == "bulk_begin":
            require(len({a["person"] for a in cast}) == 1 + int(contact) and not pending, "人物不足或前组未结束")
            pending = [row]
        elif event == "bulk_end":
            name = row["group"] + "/" + row["name"]
            require(pending and name in plan and name not in groups, name + " 缺少开始事件、计划外或重复")
            try:
                groups[name] = check_group(pending + [row], cast, plan[name])
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
            pending = []
        elif event == "cleanup":
            require(row["empty"] and row["selected"] == 0 and not pending and
                    all(row[k] == scene[k] for k in ("objects", "tracks", "clock", "duration", "playing")),
                    "清理后工作室未还原")
        elif event == "complete":
            require(last["event"] == "cleanup" and next(events, None) is None, "结束事件异常")
        elif event != "selection_recovery":
            require(pending and event in ("bulk_sample", "bulk_rotation", "bulk_position",
                                          "registered", "register_request"), row.get("error", event))
            pending.append(row)
        last = row
    require(last["event"] == "complete", "日志未完整结束")
    return dict(session=start["session"], sha256=digest.hexdigest(), actors=actors, groups=groups)


def verify(root, cards=None):
    index = root / "批次清单.json"
    manifest = json.loads(index.read_bytes())
    tasks = full_schedule() if "whole" in manifest["counts"] else schedule()
    jobs = [(n, part, profile) for profile, seq in manifest["jobs"].items() for n, part in seq]
    require(len(jobs) == len(tasks) and set(jobs) == set(tasks) and
            all(len(plan) == manifest["counts"][part] for (_, part, _), plan in tasks.items()), "清单任务变化")
    require(len(manifest["cards"]) == len(set(manifest["cards"])) == len(manifest["heights"]) == 6 and
            all(re.fullmatch("[0-9a-f]{64}", h) for h in manifest["cards"]), "清单的六张独立人物卡不完整")
    sources = None
    if cards is not None:
        from 批量采集 import cards as find_cards
        sources = find_cards(cards, index)
    files = set(root.rglob("observations.jsonl"))
    reports, missing, errors = {}, {}, {}
    sessions = set()
    shapes = {}
    totals, maxima = Counter(), Counter()
    by_person = {i: Counter() for i in range(6)}
    by_group = {}
    for task, plan in tasks.items():
        n, part, profile = task
        job = f"{profile}/P{n:02d}/{part}"
        path = root / job / "observations.jsonl"
        if path not in files:
            missing[job] = sorted(plan)
            continue
        files.remove(path)
        try:
            result = inspect(path, manifest, task, plan, sources)
            require(result["session"] not in sessions, "重用会话")
            for actor in result["actors"]:
                card, shape = actor["card"], actor["shape_sha256"]
                require(shapes.setdefault(card, shape) == shape, f"P{card:02d} 的实载身形在不同任务中变化")
        except (OSError, KeyError, ValueError, TypeError, IndexError, StopIteration, OverflowError) as exc:
            errors[job] = f"{type(exc).__name__}: {exc}"
            continue
        sessions.add(result["session"])
        reports[job] = result
        absent = plan.keys() - result["groups"].keys()
        if absent:
            missing[job] = sorted(absent)
        for name, group in result["groups"].items():
            counts = dict(groups=1, frames=group["frames"], tracks=group["tracks"], keys=group["keys"])
            totals.update(counts)
            by_person[n].update(counts)
            by_group.setdefault(name.split("/")[0], Counter()).update(counts)
            for actor in group["actors"]:
                for field, value in actor.items():
                    if field.startswith("restore_"):
                        maxima[field] = max(maxima[field], value)
    for path in files:
        errors[path.relative_to(root).as_posix()] = "清单外日志"
    return dict(complete=not errors and not missing, source_shapes_checked=sources is not None,
                distinct_loaded_shapes=len(set(shapes.values())), expected_jobs=len(tasks),
                expected_groups=sum(map(len, tasks.values())), checked_jobs=len(reports),
                totals=totals, by_person=by_person, by_group=by_group, maxima=maxima, missing=missing,
                errors=errors, jobs=reports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--cards", type=Path, help="可选人物卡根目录，按清单哈希核对源卡 44 个身形值钳制后的结果")
    args = parser.parse_args()
    try:
        report = verify(args.root, args.cards)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        report = dict(complete=False, errors={"批次清单": str(exc)})
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
