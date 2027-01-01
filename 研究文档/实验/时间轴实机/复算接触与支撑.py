"""从第 25 批 contact 原始逐帧采样复算 88 组接触与支撑指标。"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from 校验批采 import planned, read_events, require, schedule


CLASSES = ("touch", "duo", "plant", "walk")
EXPECTED_COUNTS = {"touch": 24, "duo": 24, "plant": 16, "walk": 24}
SIDE_INDEX = {"L": 9, "R": 12}
TARGET_NAMES = {
    1: "cf_j_arm00_L", 3: "cf_j_hand_L", 4: "cf_j_arm00_R", 6: "cf_j_hand_R",
    7: "cf_j_thigh00_L", 9: "cf_j_leg03_L", 10: "cf_j_thigh00_R", 12: "cf_j_leg03_R",
}
METRICS = {
    "touch": ("wrist_to_target_bone_u", "target_to_target_u", "wrist_ik_tracking_error_u"),
    "duo": ("wrist_to_partner_wrist_u", "target_to_target_u",
            "main_wrist_ik_tracking_error_u", "partner_wrist_ik_tracking_error_u"),
    "plant": ("support_xz_drift_u", "support_y_drift_u", "support_target_drift_u"),
    "walk": ("support_xz_drift_u", "support_y_drift_u", "support_target_drift_u"),
}
PRIMARY = {"touch": "wrist_to_target_bone_u", "duo": "wrist_to_partner_wrist_u",
           "plant": "support_xz_drift_u", "walk": "support_xz_drift_u"}
CONVENTIONS = [
    "单位均为 Unity 世界单位 U；clock 为 Timeline 秒。touch/duo 只取 playing 且 1.0<=clock<=1.5 的帧（双闭）；plant/walk 取全部 playing 帧，start 只作参考。",
    "touch 实际腕骨到目标骨：左腕 IK 3 对准对侧肩 IK 4 或同侧股根 IK 7，右腕 IK 6 对准肩 IK 1 或股根 IK 10；骨点取 actor0 的 ik[i][3]。",
    "duo 取主 actor0 右腕 IK 6 与 partner actor1 左腕 IK 3；实际腕到对方腕取两者 ik[3]，目标间距离取两者 ik[1]。",
    "touch 目标间距离取 actor0 腕 IK 目标 ik[腕][1] 与目标骨自身 IK 目标 ik[目标][1]；腕 IK 跟踪误差取实际腕骨 ik[腕][3] 到自己的目标 ik[腕][1]。duo 另分别报告两腕跟踪误差。",
    "支撑侧：plant/stand 的名称后缀是支撑侧，both_fixed 两侧；walk/step 与 walk/turn 的名称后缀是摆动侧，支撑侧取对侧。踝骨取 cf_j_leg03_L/R（IK 9/12）的 [3]，IK 目标取同索引 [1]。",
    "支撑漂移以该组 start 为参考：水平 XZ 为仅 x,z 差范数，垂直 Y 为 |dy|，IK 目标漂移为三维范数。both_fixed 两侧都算，组峰值取两侧较大并记录侧。",
    "所有统计只取每组峰值的实际最大值；缺失或非有限值直接报错，不插值、不填充、不设通过/失败阈值。",
    "同类组峰值并列最大时，按日志采集顺序（P00→P05，组内出现顺序）取首项，并报告并列组数。",
]


def selected_plan(person):
    return {name: tracks for name, tracks in planned("contact", person).items()
            if name.split("/", 1)[0] in CLASSES}


def expect_target(actor, index, note):
    require(index in TARGET_NAMES and len(actor["targets"]) > index and
            actor["targets"][index]["bone"] == TARGET_NAMES[index], note + " 目标骨命名不符")


def actor_vectors(actor, index, component, note):
    require(isinstance(actor.get("ik"), list) and len(actor["ik"]) == 13, note + " IK 目标数不符")
    item = actor["ik"][index]
    require(isinstance(item, list) and len(item) >= 5, note + " IK 采样不完整")
    value = np.asarray(item[component], dtype=float)
    require(value.shape == (3,) and np.isfinite(value).all(), note + " 非有限三维值")
    return value


def check_samples(samples, actors, expected):
    require(len(actors) == 2, "contact 必须有两名人物")
    for sample in samples:
        require(len(sample["actors"]) == 2, "采样人物数不符")
        for slot, actor in enumerate(actors):
            require(sample["actors"][slot]["person"] == actor["person"], "人物顺序或字典键变化")


def group_samples(rows, action, expected):
    begin, end = rows[0], rows[-1]
    require(begin["event"] == "bulk_begin" and end["event"] == "bulk_end" and
            begin["group"] + "/" + begin["name"] == action == end["group"] + "/" + end["name"] and
            begin["tracks"] == expected and end["tracks"] == 0, action + " 组边界或轨数不符")
    samples = [r for r in rows if r["event"] == "bulk_sample"]
    frames = end["frames"]
    require([s["stage"] for s in samples] ==
            ["before", "start"] + ["playing"] * frames + ["after", "restored"], action + " 采样阶段不完整")
    require(all(s["tracks"] == (0 if s["stage"] in ("before", "restored") else expected) and
                s["playing"] == (s["stage"] == "playing") for s in samples), action + " 采样轨数或播放状态不符")
    return samples, begin, end


def peak(series, payload, frames, clocks):
    values = np.asarray(series, dtype=float)
    require(len(values) > 0 and len(values) == len(payload) == len(frames) == len(clocks), "峰值序列长度不符")
    require(np.isfinite(values).all(), "非有限距离")
    index = int(np.argmax(values))
    return {"u": float(values[index]), "frame": int(frames[index]), "clock_s": float(clocks[index]), **payload[index]}


def get_peak(series, payload, samples):
    return peak(series, payload, [s["frame"] for s in samples], [s["clock"] for s in samples])


def touch_mapping(name):
    right = name.endswith("_R")
    wrist = 6 if right else 3
    if name.startswith("cross_shoulder"):
        target, kind = (1 if right else 4), "cross_shoulder"
    elif name.startswith("same_hip"):
        target, kind = (10 if right else 7), "same_hip"
    else:
        raise ValueError("未知 touch 动作 " + name)
    return right, wrist, target, kind


def measure_touch(rows, actors, action, expected, person, job, session):
    samples, begin, end = group_samples(rows, action, expected)
    check_samples(samples, actors, expected)
    _, name = action.split("/", 1)
    right, wrist, target, kind = touch_mapping(name)
    for index in (wrist, target):
        expect_target(actors[0], index, action)
    used = [s for s in samples if s["stage"] == "playing" and 1.0 <= s["clock"] <= 1.5]
    require(used, action + " 没有窗口帧")
    bone_gap, target_gap, ik_error, payload = [], [], [], []
    for sample in used:
        actor = sample["actors"][0]
        wb = actor_vectors(actor, wrist, 3, action)
        tb = actor_vectors(actor, target, 3, action)
        wt = actor_vectors(actor, wrist, 1, action)
        tt = actor_vectors(actor, target, 1, action)
        bone_gap.append(np.linalg.norm(wb - tb))
        target_gap.append(np.linalg.norm(wt - tt))
        ik_error.append(np.linalg.norm(wb - wt))
        payload.append({"wrist_bone": wb.tolist(), "target_bone": tb.tolist(),
                        "wrist_target": wt.tolist(), "target_bone_target": tt.tolist()})
    peaks = {
        "wrist_to_target_bone_u": get_peak(bone_gap, payload, used),
        "target_to_target_u": get_peak(target_gap, payload, used),
        "wrist_ik_tracking_error_u": get_peak(ik_error, payload, used),
    }
    return {
        "person": person, "action": action, "group": "touch", "name": name, "log": job,
        "session": session, "expected_tracks": expected, "group_frames": end["frames"],
        "begin_frame": begin["frame"], "end_frame": end["frame"], "start_frame": samples[1]["frame"],
        "samples_used": len(used), "first_clock_s": used[0]["clock"], "last_clock_s": used[-1]["clock"],
        "window_s": [1.0, 1.5],
        "mapping": {"wrist_index": wrist, "wrist_bone": TARGET_NAMES[wrist],
                    "target_bone_index": target, "target_bone": TARGET_NAMES[target],
                    "side": "R" if right else "L", "kind": kind},
        "peaks": peaks,
    }


def measure_duo(rows, actors, action, expected, person, job, session):
    samples, begin, end = group_samples(rows, action, expected)
    check_samples(samples, actors, expected)
    _, name = action.split("/", 1)
    for actor, index in ((actors[0], 6), (actors[1], 3)):
        expect_target(actor, index, action)
    used = [s for s in samples if s["stage"] == "playing" and 1.0 <= s["clock"] <= 1.5]
    require(used, action + " 没有窗口帧")
    bone_gap, target_gap, main_error, partner_error, payload = [], [], [], [], []
    for sample in used:
        main, partner = sample["actors"][0], sample["actors"][1]
        mwb = actor_vectors(main, 6, 3, action)
        pwb = actor_vectors(partner, 3, 3, action)
        mwt = actor_vectors(main, 6, 1, action)
        pwt = actor_vectors(partner, 3, 1, action)
        bone_gap.append(np.linalg.norm(mwb - pwb))
        target_gap.append(np.linalg.norm(mwt - pwt))
        main_error.append(np.linalg.norm(mwb - mwt))
        partner_error.append(np.linalg.norm(pwb - pwt))
        payload.append({"main_wrist_bone": mwb.tolist(), "partner_wrist_bone": pwb.tolist(),
                        "main_wrist_target": mwt.tolist(), "partner_wrist_target": pwt.tolist()})
    peaks = {
        "wrist_to_partner_wrist_u": get_peak(bone_gap, payload, used),
        "target_to_target_u": get_peak(target_gap, payload, used),
        "main_wrist_ik_tracking_error_u": get_peak(main_error, payload, used),
        "partner_wrist_ik_tracking_error_u": get_peak(partner_error, payload, used),
    }
    return {
        "person": person, "action": action, "group": "duo", "name": name, "log": job,
        "session": session, "expected_tracks": expected, "group_frames": end["frames"],
        "begin_frame": begin["frame"], "end_frame": end["frame"], "start_frame": samples[1]["frame"],
        "samples_used": len(used), "first_clock_s": used[0]["clock"], "last_clock_s": used[-1]["clock"],
        "window_s": [1.0, 1.5],
        "mapping": {"main_actor": 0, "main_wrist_index": 6, "main_wrist_bone": TARGET_NAMES[6],
                    "partner_actor": 1, "partner_wrist_index": 3, "partner_wrist_bone": TARGET_NAMES[3]},
        "peaks": peaks,
    }


def support_mapping(group, name):
    if group == "plant":
        if name == "both_fixed":
            return ["L", "R"], [], "both_fixed 两侧支撑"
        side = name[-1]
        require(side in SIDE_INDEX, name + " 支撑后缀无效")
        swing = "R" if side == "L" else "L"
        return [side], [swing], "stand 后缀即支撑侧"
    if group == "walk":
        swing = name[-1]
        require(swing in SIDE_INDEX, name + " 摆动后缀无效")
        support = "R" if swing == "L" else "L"
        return [support], [swing], "step/turn 后缀为摆动侧，支撑取对侧"
    raise ValueError("未知 support group " + group)


def measure_support(rows, actors, action, expected, person, job, session):
    samples, begin, end = group_samples(rows, action, expected)
    check_samples(samples, actors, expected)
    group, name = action.split("/", 1)
    support, swing, rule = support_mapping(group, name)
    for side in support:
        expect_target(actors[0], SIDE_INDEX[side], action)
    start = samples[1]
    playing = [s for s in samples if s["stage"] == "playing"]
    require(playing, action + " 没有实播帧")
    side_peaks = {}
    for side in support:
        index = SIDE_INDEX[side]
        start_actor = start["actors"][0]
        start_bone = actor_vectors(start_actor, index, 3, action)
        start_target = actor_vectors(start_actor, index, 1, action)
        xz, y_drift, target_drift, payload = [], [], [], []
        for sample in playing:
            actor = sample["actors"][0]
            bone = actor_vectors(actor, index, 3, action)
            target = actor_vectors(actor, index, 1, action)
            xz.append(float(np.linalg.norm(bone[[0, 2]] - start_bone[[0, 2]])))
            y_drift.append(abs(float(bone[1] - start_bone[1])))
            target_drift.append(float(np.linalg.norm(target - start_target)))
            payload.append({"support_side": side, "support_index": index,
                            "bone": bone.tolist(), "start_bone": start_bone.tolist(),
                            "target": target.tolist(), "start_target": start_target.tolist()})
        side_peaks[side] = {
            "support_xz_drift_u": get_peak(xz, payload, playing),
            "support_y_drift_u": get_peak(y_drift, payload, playing),
            "support_target_drift_u": get_peak(target_drift, payload, playing),
        }
    peaks = {}
    for metric in METRICS[group]:
        best = None
        for side in support:
            candidate = side_peaks[side][metric]
            if best is None or candidate["u"] > best["u"]:
                best = candidate
        peaks[metric] = best
    return {
        "person": person, "action": action, "group": group, "name": name, "log": job,
        "session": session, "expected_tracks": expected, "group_frames": end["frames"],
        "begin_frame": begin["frame"], "end_frame": end["frame"], "start_frame": start["frame"],
        "samples_used": len(playing), "first_clock_s": playing[0]["clock"], "last_clock_s": playing[-1]["clock"],
        "reference_stage": "start",
        "mapping": {"support_sides": support, "swing_sides": swing,
                    "support_indices": {side: SIDE_INDEX[side] for side in support}, "rule": rule},
        "peaks": peaks, "support_side_peaks": side_peaks,
    }


def measure(rows, actors, action, expected, person, job, session):
    group = action.split("/", 1)[0]
    if group == "touch":
        return measure_touch(rows, actors, action, expected, person, job, session)
    if group == "duo":
        return measure_duo(rows, actors, action, expected, person, job, session)
    return measure_support(rows, actors, action, expected, person, job, session)


def read_job(root, person, profile, accepted):
    job = f"{profile}/P{person:02d}/contact"
    proof = accepted["jobs"][job]
    path = root / job / "observations.jsonl"
    digest = hashlib.sha256()
    events = read_events(path, digest)
    build, start = next(events), next(events)
    require((build["profile"], build["person"], build["part"]) == (profile, person, "contact") and
            build["assembly"] == start["assembly"] and build["pid"] == start["pid"] and
            start["session"] == proof["session"], job + " 任务或会话不匹配")
    require(len(proof["actors"]) == 2, job + " 验收人物数不符")
    for slot, (key, height) in enumerate((("source", "primary_height"), ("partner", "partner_height"))):
        actor = proof["actors"][slot]
        require(actor["card"] == (person + slot) % 6 and build[key] == actor["source"] and
                abs(build[height] - actor["source_height"]) < 1e-9, job + " 输入卡哈希或身高不符")
    plan = selected_plan(person)
    actors, clips, pending, pending_name = [], {}, None, None
    for event in events:
        kind = event["event"]
        if kind == "bulk_actor":
            actors.append(event)
        elif kind == "bulk_begin":
            name = event["group"] + "/" + event["name"]
            require(pending is None, job + " 组事件交叠")
            if name in plan:
                pending, pending_name = [event], name
        elif kind == "bulk_end":
            if pending is not None:
                require(event["group"] + "/" + event["name"] == pending_name, pending_name + " 组边界错配")
                pending.append(event)
                require(pending_name not in clips, pending_name + " 重复采集")
                clips[pending_name] = measure(pending, actors, pending_name,
                                              plan[pending_name], f"P{person:02d}", job, start["session"])
                pending, pending_name = None, None
        elif pending is not None:
            pending.append(event)
    require(pending is None and len(actors) == 2, job + " 未结束组或人物数不符")
    require([a["person"] for a in actors] == [a["person"] for a in proof["actors"]], job + " 人物身份不符")
    for slot, actor in enumerate(actors):
        require(len(actor["bones"]) == proof["actors"][slot]["bones"] and
                len(actor["targets"]) == proof["actors"][slot]["targets"] == 13,
                job + " 人体绑定数量不符")
        for index in TARGET_NAMES:
            expect_target(actor, index, job)
    require(digest.hexdigest() == proof["sha256"], job + " 日志 SHA-256 与采集验收不符")
    require(set(clips) == set(plan), job + " 88 组中的动作清单不完整")
    for action, clip in clips.items():
        accepted = proof["groups"].get(action)
        require(accepted is not None and accepted["frames"] == clip["group_frames"] and
                accepted["tracks"] == clip["expected_tracks"], action + " 验收帧数或轨数不符")
    info = {
        "job": job, "path": path.relative_to(root).as_posix(), "sha256": digest.hexdigest(),
        "acceptance_sha256": proof["sha256"], "hash_match": True, "session": start["session"],
        "assembly": build["assembly"], "pid": build["pid"], "primary_card": proof["actors"][0]["card"],
        "partner_card": proof["actors"][1]["card"], "primary_source": build["source"],
        "partner_source": build["partner"], "source_hash_match": True, "height_match": True,
    }
    return clips, info


def summarize(clips, group):
    items = sorted((clip for clip in clips if clip["group"] == group),
                   key=lambda clip: (int(clip["person"][1:]), clip["begin_frame"]))
    result = {"groups": len(items), "frames_used": sum(item["samples_used"] for item in items),
              "primary_metric": PRIMARY[group], "metrics": {}}
    for metric in METRICS[group]:
        peaks = [item["peaks"][metric] for item in items]
        values = [peak["u"] for peak in peaks]
        max_u = float(np.max(values))
        best_item, best_peak = None, None
        for item in items:
            current = item["peaks"][metric]
            if best_peak is None or current["u"] > best_peak["u"]:
                best_item, best_peak = item, current
        result["metrics"][metric] = {
            "group_peaks": len(values),
            "group_peak_median_u": float(np.median(values)),
            "group_peak_max_u": max_u,
            "worst_tied_groups": sum(value == max_u for value in values),
            "worst": {"person": best_item["person"], "action": best_item["action"], **best_peak},
        }
    primary = result["metrics"][PRIMARY[group]]
    result.update(group_peak_median_u=primary["group_peak_median_u"],
                  group_peak_max_u=primary["group_peak_max_u"],
                  worst_tied_groups=primary["worst_tied_groups"], worst=primary["worst"])
    return result


def audit(root):
    root = Path(root)
    raw = (root / "采集验收.json").read_bytes()
    accepted = json.loads(raw)
    require(accepted["complete"] and not accepted["errors"] and not accepted["missing"], "采集验收未完成")
    jobs = sorted((person, profile) for (person, part, profile) in schedule() if part == "contact")
    require(len(jobs) == 6, "contact 任务数不符")
    clips, logs, expected_counts, observed_counts = [], {}, {name: 0 for name in CLASSES}, {name: 0 for name in CLASSES}
    for person, profile in jobs:
        for action in selected_plan(person):
            expected_counts[action.split("/", 1)[0]] += 1
        groups, info = read_job(root, person, profile, accepted)
        logs[info["job"]] = info
        clips.extend(groups.values())
    for group in CLASSES:
        observed_counts[group] = sum(clip["group"] == group for clip in clips)
    require(expected_counts == observed_counts == EXPECTED_COUNTS, "88 组类别数量与设计不符")
    clips.sort(key=lambda clip: (clip["person"], CLASSES.index(clip["group"]), clip["name"]))
    by_person = {}
    for person in range(6):
        name = f"P{person:02d}"
        by_person[name] = {clip["action"]: clip for clip in clips if clip["person"] == name}
    summary = {group: summarize(clips, group) for group in CLASSES}
    return {
        "schema": "kkai.contact_support.v1", "unit": "U", "batch": root.name,
        "input": {"acceptance_sha256": hashlib.sha256(raw).hexdigest(),
                  "acceptance_complete": True, "logs_verified": len(logs), "logs": logs},
        "scope": {"classes": list(CLASSES), "expected_counts": EXPECTED_COUNTS,
                  "observed_counts": observed_counts, "groups": len(clips),
                  "expected_groups": sum(EXPECTED_COUNTS.values()), "missing": [], "filled": []},
        "conventions": CONVENTIONS, "clips": by_person, "summary": summary,
        "complete": True, "errors": [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        report = audit(args.root)
        code = 0
    except (OSError, KeyError, ValueError, TypeError, IndexError, StopIteration, OverflowError) as exc:
        report = {"schema": "kkai.contact_support.v1", "unit": "U", "complete": False,
                  "errors": {"batch": f"{type(exc).__name__}: {exc}"}}
        code = 1
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
