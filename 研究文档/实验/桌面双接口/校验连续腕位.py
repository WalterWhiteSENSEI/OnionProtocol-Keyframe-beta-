"""从原卡、草稿、另存卡和隔离工作室回执复算多时刻腕位与镜头。"""
import argparse
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from 校验双预设 import base, digest, distance, events, read_session, require, timeline, wrist
from 校验实播 import angle
from 腕位补键对照 import ease


class Key(NamedTuple):
    time: float
    values: tuple
    curve: tuple


def singles(node, fields):
    # Timeline 原生序列化按 Single 存值，文本精度和科学计数法可能变化。
    values = np.array([node.attrib[k] for k in fields], dtype=np.float32)
    require(np.isfinite(values).all(), "键值或切线不是有限数")
    return tuple(values.tolist())


def tracks(xml, rigs):
    root = ET.fromstring(xml)
    require(float(root.attrib["duration"]) == 1.25 and float(root.attrib["timeScale"]) == 1
            and len(root) == 5, "轨数、时长或播放倍率不符")
    result = {}
    for node in root:
        a = node.attrib
        require(a["owner"] == "Timeline" and a["enabled"] == "true", "轨道未启用")
        if a["id"] == "cameraFOV":
            require("objectIndex" not in a and "guideObjectPath" not in a, "镜头轨绑定到人物")
            role, channels = "fov", ["value"]
        else:
            person = int(a["objectIndex"])
            require(a["id"] == "guideObjectRot" and person in (0, 1), "旋转轨绑定无效")
            joint = rigs[person]["paths"][:2].index(a["guideObjectPath"])
            role = 2*person + joint
            channels = ["value" + axis for axis in "XYZW"]
        require(role not in result, "轨道重复")
        keys = {}
        for key in node:
            t, = singles(key, ["time"])
            values = singles(key, channels)
            if role != "fov":
                require(abs(np.linalg.norm(values)-1) < 1e-5, "非单位四元数")
            curve = tuple(singles(c, ["time", "value", "inTangent", "outTangent"]) for c in key)
            require(curve[0][:2] == (0, 0) and curve[-1][:2] == (1, 1)
                    and all(a[0] < b[0] for a, b in zip(curve, curve[1:])), "归一化曲线时间或端值异常")
            require(t not in keys, "关键帧时刻重复")
            keys[t] = Key(t, values, curve)
        result[role] = dict(sorted(keys.items()))
    return result


def hermite(curve, u):
    i = bisect_right([c[0] for c in curve], u)
    if i == 0:
        return curve[0][1]
    if i == len(curve):
        return curve[-1][1]
    x0, y0, _, outgoing = curve[i-1]
    x1, y1, incoming, _ = curve[i]
    span = x1-x0
    v = (u-x0)/span
    return y0 + ease(v)*(y1-y0) + span*v*(1-v)*((1-v)*outgoing-v*incoming)


def sample(keys, t):
    times = list(keys)
    i = bisect_right(times, t)
    if i in (0, len(times)):
        return np.array(keys[times[0 if i == 0 else -1]].values)
    left, right = keys[times[i-1]], keys[times[i]]
    w = hermite(left.curve, (t-left.time)/(right.time-left.time))
    a, b = np.array(left.values), np.array(right.values)
    if len(a) == 1:
        return a + w*(b-a)
    # Guide 与 XML 中的相反符号四元数代表同一旋转。
    if a @ b < 0:
        b = -b
    q = a + w*(b-a)
    return q/np.linalg.norm(q)


def progress(t, peak):
    return ease(t/peak if t <= peak else max(0., (1-t)/(1-peak)))


def target(rig, shot, t):
    return rig["wrist"] + np.array(shot["worldDelta"])*progress(t, shot["peak"])


def check_keys(before, after, rigs, shot):
    peak, n = shot["peak"], shot["segments"]
    require(0 < peak < 1 and n >= 1, "目标时刻或分段数错误")
    arm_times = set(np.float32(np.r_[np.linspace(0, peak, n+1), np.linspace(peak, 1, n+1)]).tolist())
    added = changed = 0
    for role, keys in after.items():
        original = before[role]
        expected = {float(np.float32(peak))} if role == "fov" else arm_times
        require(set(original) == {0, .5, 1} and set(keys) == expected.union(original), "插键时刻与请求不符")
        require(keys[0].values == original[0].values and keys[1] == original[1], "起止值或末键曲线变化")
        added += len(keys)-len(original)
        changed += sum(keys[t] != k for t, k in original.items())
        # 在每个曲线分段的端点和内点核对缓动。不依赖生成器提供的切线。
        for left, right in zip(list(keys.values()), list(keys.values())[1:]):
            start, end = progress(left.time, peak), progress(right.time, peak)
            for c0, c1 in zip(left.curve, left.curve[1:]):
                for u in np.linspace(c0[0], c1[0], 4):
                    t = left.time + u*(right.time-left.time)
                    w = start + hermite(left.curve, u)*(end-start)
                    require(abs(w-progress(t, peak)) < 1e-5, f"轨 {role} 的 {t} 秒切线不符")
    errors = []
    for t in after[0]:
        for i, rig in enumerate(rigs):
            q = [after[2*i+j][t].values for j in range(2)]
            errors.append(distance(wrist(rig, q), target(rig, shot, t)))
    require(max(errors) < 1e-5, f"关键帧腕位误差 {max(errors)} U")
    fov = before["fov"][0].values[0]
    for t, k in after["fov"].items():
        require(abs(k.values[0] - fov - (shot["fov"]-fov)*progress(t, peak)) < .001, "镜头键值错误")
    return dict(keys=sum(map(len, after.values())), added=added, changed=changed, max_key_error_u=max(errors))


def check_changes(report, before, after, rigs):
    """按原轨位次、完整路径和键时刻核对回执里的增改明细。"""
    actual = {(role, t) for role, keys in after.items() for t, k in keys.items() if before[role].get(t) != k}
    roles = list(before)
    objects = sorted(report["objects"], key=lambda obj: obj["dictKey"])
    require([r["key"] for r in rigs] == [o["dictKey"] for o in objects], "人物字典键异常")
    for change in report["draft"]["changes"]:
        binding = change["target"]
        role = roles[binding["track"]]
        require(binding == report["tracks"][binding["track"]], "回执与轨道列表不符")
        if role == "fov":
            require(binding["model"] == "cameraFOV" and binding["treeIndex"] is None, "镜头归属异常")
        else:
            person, joint = divmod(role, 2)
            params = binding["parameters"]
            require(binding["model"] == "guideObjectRot" and int(params["objectIndex"]) == person
                    and binding["treeIndex"] == objects[person]["treeIndex"]
                    and params["guideObjectPath"] == rigs[person]["paths"][joint], "人物或轨道错绑")
        t = float(np.float32(change["time"]))
        require((role, t) in actual and list(after[role])[change["key"]] == t, "回执有重复增改或时刻错误")
        actual.remove((role, t))
        old = before[role].get(t)
        previous = tuple(np.float32(change["before"] or []))
        require(previous == (old.values if old else ()) and tuple(np.float32(change["after"])) == after[role][t].values,
                "回执前后值与原卡或草稿不符")
    require(not actual, "回执遗漏已修改的关键帧")


def pole_error(rig, guide, measured, pole):
    parent = np.asarray(rig["parent"])
    shoulder = (parent @ [*rig["shoulder"], 1])[:3]
    axis = measured - shoulder
    plane = np.eye(3) - np.outer(axis, axis)/(axis @ axis)
    actual = plane @ parent[:3, :3] @ Rotation.from_quat(guide).apply(rig["upper"])
    desired = plane @ pole
    require(min(np.linalg.norm(actual), np.linalg.norm(desired)) > 1e-8, "屈肘方向退化")
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(actual, desired)), actual @ desired)))


def check_frame(r, camera, rigs, curves):
    require(r["tracks"] == 5 and r["active"] and r["camera"] == camera["camera"], "镜头或轨道异常")
    t = r["clock"]
    q = [sample(curves[j], t) for j in range(4)]
    angular = max(angle(a, b) for a, b in zip(q, r["guides"], strict=True))
    projection = np.array(r["projection"])
    rect = np.array(camera["pixel_rect"])
    view = np.array(camera["world_to_camera"])
    matrix_fov = float(np.degrees(2*np.arctan(1/projection[1, 1])))
    expected = float(sample(curves["fov"], t)[0])
    fov = max(abs(v-expected) for v in (r["fov"], r["controller_fov"], matrix_fov))
    fk, pixels, predicted = [], [], []
    for i, key in enumerate(("pixel", "second_pixel")):
        measured = r["wrists"][i]
        fk.append(distance(wrist(rigs[i], r["guides"][2*i:2*i+2]), measured))
        predicted.append(distance(wrist(rigs[i], q[2*i:2*i+2]), measured))
        clip = projection @ view @ [*measured, 1]
        require(clip[3] > 0 and abs(clip[3]-r[key][2]) < 1e-4, "腕位深度异常")
        pixels.append(distance(rect[:2] + rect[2:]*(1+clip[:2]/clip[3])/2, r[key][:2]))
    return dict(max_nlerp_deg=angular, max_fov_deg=fov, max_fk_u=max(fk),
                max_timeline_u=max(predicted), max_pixel_px=max(pixels))


def motion(rows, rigs, before, after, shot, cancelled):
    camera, = events(rows, "desktop_camera")
    frames = events(rows, "desktop_frame")
    original, edited, start, *playing = frames
    require([r["stage"] for r in frames[:3]] == ["original", "edited", "start"]
            and abs(original["clock"]-shot["peak"]) < 1e-6 and original["clock"] == edited["clock"]
            and start["clock"] == 0 and all(not r["playing"] for r in frames[:3]), "缺少定点对照")
    if cancelled:
        rollback = playing.pop()
        require(rollback["stage"] == "rollback" and not rollback["playing"]
                and rollback["clock"] == original["clock"] and rollback["fov"] == original["fov"]
                and distance(rollback["wrists"], original["wrists"]) < 1e-5, "回滚后原键姿态或镜头错误")
        require(playing[-1]["fov"] != original["fov"] and all(
            distance(a, b) > .001 for a, b in zip(playing[-1]["wrists"], start["wrists"], strict=True)),
            "取消前未发生动作和变焦")
    times = [r["clock"] for r in playing]
    require(all(r["stage"] == "playing" and r["playing"] for r in playing)
            and 0 <= times[0] < .1 and times[-1] < 1.25 and (times[-1] < 1) == cancelled
            and np.all(np.diff(times) > 0) and np.all(np.diff([r["frame"] for r in playing]) == 1),
            "播放时间或帧号异常")
    checks = [check_frame(r, camera, rigs, before if r["stage"] in ("original", "rollback") else after)
              for r in frames]
    stats = {k: max(row[k] for row in checks) for k in checks[0]}
    require(stats["max_nlerp_deg"] < .001 and stats["max_fov_deg"] < .001 and stats["max_fk_u"] < 1e-5
            and stats["max_timeline_u"] < 1e-5 and stats["max_pixel_px"] < .001, str(stats))
    deviation = np.array([[distance(r["wrists"][i], target(rig, shot, r["clock"]))
                           for i, rig in enumerate(rigs)] for r in playing])
    elbow_steps = []
    for i in (1, 3):
        rotations = Rotation.from_quat([r["guides"][i] for r in [start, *playing]])
        elbow_steps.append(float(np.degrees((rotations[:-1].inv()*rotations[1:]).magnitude()).max()))
    stats.update(frames=len(playing), last_s=times[-1], last_fov_deg=playing[-1]["fov"],
                 max_eased_line_deviation_u=deviation.max(axis=0).tolist(),
                 worst_s=[times[i] for i in deviation.argmax(axis=0)],
                 max_elbow_step_deg=elbow_steps, clean=True)
    return stats

def read_cancel(folder, counts):
    rows = [json.loads(line) for line in (folder / "observations.jsonl").read_bytes().splitlines()]
    rollback, = events(rows, "rollback")
    failure, = events(rows, "failure")
    require(rollback["restored"] and rollback["keys"] == counts["keys"]-counts["added"]
            and rollback["added"] == counts["added"] and rollback["tracks"] == 5
            and "OperationCanceledException" in failure["error"] and rows[-1]["event"] == "incomplete"
            and not (folder / "edited.png").exists() and len(events(rows, "persistence_card")) == 1
            and not events(rows, "reload_pose"), "取消后轨道未恢复或意外另存")
    before, = events(rows, "scene_before")
    after, = events(rows, "scene_restore")
    require(all(before[k] == after[k] for k in ("keys", "root_keys", "slots", "current", "tracks",
                                               "camera_id", "fov_deg")), "取消后相机或层级错误")
    first, last = events(rows, "persistence_state")
    require(all(first[k] == last[k] for k in ("selected", "map", "saved_view", "light_count",
                                             "clock", "duration", "playing")), "取消后场景状态错误")
    clean, = events(rows, "cleanup")
    require(clean["empty"] and clean["tracks"] == clean["objects"] == clean["selected"] == 0
            and not clean["playing"] and not events(rows, "cleanup_failure")
            and clean["duration"] == first["duration"] and clean["clock"] == first["clock"], "取消后清理失败")
    return rows


def audit(folder, fixture):
    folder, fixture = Path(folder), Path(fixture)
    report = json.loads((folder / "执行回执.json").read_bytes())
    draft, reply = report["draft"], report["embedded"]
    shot = {**report["shot"], "peak": float(np.float32(report["shot"]["peak"]))}
    receipt, = reply["executions"]
    mcp = report["mcp"]
    require(reply["drafts"] == [draft] and reply["calls"] == ["kkai_shot", "kkai_execute"]
            and (mcp["successes"], mcp["rejections"], mcp["exit"]) == (5, 9, 0)
            and mcp["replayed"] == receipt and mcp["jobs"] == 2 and receipt["id"] == "retry"
            and draft["motion"] == shot and report["scene"]["timelineSHA256"] == draft["timelineSHA256"]
            and receipt["peak"] == shot["peak"] and receipt["reloaded"], "双入口草稿或执行序列异常")
    creation = read_session(fixture)
    rigs = events(creation, "pair_rig")
    require(len(rigs) == 2 and rigs[0]["key"] < rigs[1]["key"]
            and [b["active_fk"] for b in events(creation, "binding")] == [[1], [1]], "人物顺序或 FK 组错误")
    source, saved = fixture / "pair.png", folder / "重试/edited.png"
    raw, edited = timeline(source), timeline(saved)
    proposed = (folder / "重试/draft.xml").read_bytes()
    require(digest(source) == events(creation, "persistence_card")[0]["sha256"] == receipt["sourceSHA256"]
            and digest(saved) == receipt["cardSHA256"]
            and sha256(edited).hexdigest() == receipt["savedTimelineSHA256"]
            and sha256(raw).hexdigest() == draft["timelineSHA256"]
            and sha256(proposed).hexdigest() == draft["draftSHA256"], "原卡、草稿、另存卡摘要不符")
    before, expected, after = [tracks(xml, rigs) for xml in (raw, proposed, edited)]
    require(expected == after, "另存卡的时刻、值或曲线与草稿不符")
    counts = check_keys(before, after, rigs, shot)
    check_changes(report, before, after, rigs)
    cancel, retry = read_cancel(folder / "取消", counts), read_session(folder / "重试")
    require(cancel[0]["pid"] == retry[0]["pid"] and cancel[0]["assembly"] == retry[0]["assembly"]
            and cancel[0]["hashes"] == retry[0]["hashes"] and cancel[1]["session"] != retry[1]["session"]
            and len({r["instance"] for rows in (cancel, retry) for r in events(rows, "pair_rig")}) == 4,
            "执行会话、探针或人物实例不符")
    require(receipt["session"] == retry[1]["session"] and receipt["batch"] == retry[0]["batch"]
            and receipt["clean"] and receipt["keys"] == counts["keys"]
            and events(retry, "persistence_card")[1]["sha256"] == receipt["cardSHA256"], "重试回执异常")
    result = {}
    for label, job, rows in [("取消", "cancel", cancel), ("重试", "retry", retry)]:
        build, start = rows[:2]
        require(build["event"] == "build" and start["event"] == "start"
                and all(start[k] == build[k] for k in ("pid", "assembly", "task"))
                and build["batch"] == "desktop-" + build["assembly"] + "-" + job
                and all(r["session"] == start["session"] for r in rows[1:])
                and build["source"] == receipt["sourceSHA256"] == events(rows, "persistence_card")[0]["sha256"]
                and all(build[k] == draft[k] == receipt[k] for k in ("timelineSHA256", "draftSHA256")),
                "实机会话或任务摘要不符")
        for i, (rig, loaded) in enumerate(zip(rigs, events(rows, "pair_rig"), strict=True)):
            require(loaded["stage"] == "loaded" and rig["key"] == loaded["key"] and rig["paths"] == loaded["paths"]
                    and all(np.allclose(rig[k], loaded[k], atol=1e-6, rtol=0)
                            for k in ("height", "parent", "inverse", "shoulder", "upper", "lower", "wrist"))
                    and np.allclose(np.array(loaded["parent"]) @ loaded["inverse"], np.eye(4), atol=1e-6),
                    "加载后骨链或肩父级变化")
            for j, q in enumerate(loaded["initial"]):
                require(angle(q, before[2*i+j][0].values) < .001, "加载起姿与原卡首键不符")
        stats = motion(rows, rigs, before, after, shot, rows is cancel)
        elapsed = report["timings"][job]
        probe_ns = (int(start["utc_ticks"])-621355968000000000)*100
        require(probe_ns == elapsed["probe_start_ns"]
                and (probe_ns-elapsed["published_ns"])//1000 == elapsed["queue_us"] >= 0, "宿主排队计时不符")
        stats["queue_us"] = elapsed["queue_us"]
        require(max(stats["max_eased_line_deviation_u"]) < .002, f"{label}腕位轨迹超差 {stats}")
        result[label] = stats
    result["取消"].update(restored_keys=counts["keys"]-counts["added"], removed=counts["added"], saved=False)
    original, mid = events(retry, "desktop_frame")[:2]
    require(mid["wrists"] == receipt["wrists"] and mid["pixel"] == receipt["pixel"]
            and mid["fov"] == receipt["fov"] and mid["camera"] == receipt["camera"]
            and original["wrists"][0] == receipt["original"] and receipt["frames"] == result["重试"]["frames"]
            and round((retry[-1]["real"] - retry[1]["real"])*1000) == receipt["studioMs"], "回执读数异常")
    loaded, = events(retry, "reload_pose")
    require(loaded["stage"] == "reloaded" and not loaded["playing"] and loaded["clock"] == mid["clock"]
            and loaded["frame"] > events(retry, "persistence_card")[1]["frame"]
            and distance(loaded["wrists"], mid["wrists"]) < 1e-5, "原生重载后腕位或时刻变化")
    camera, = events(retry, "desktop_camera")
    reload_stats = check_frame(loaded, camera, rigs, after)
    require(reload_stats["max_nlerp_deg"] < .001 and reload_stats["max_fk_u"] < 1e-5
            and reload_stats["max_pixel_px"] < .001 and reload_stats["max_fov_deg"] < .001,
            f"重载后镜头或姿态不符 {reload_stats}")
    goal_errors = [distance(pos, target(rig, shot, shot["peak"])) for pos, rig in zip(mid["wrists"], rigs, strict=True)]
    require(max(goal_errors) < 1e-5 and np.allclose(goal_errors, receipt["errorsU"], atol=1e-10), "峰值腕位超差")
    poles = [pole_error(rig, mid["guides"][2*i], mid["wrists"][i], shot["worldPole"])
             for i, rig in enumerate(rigs)]
    require(max(poles) < .001, f"峰值屈肘方向偏差 {poles} 度")
    result["重试"].update(**counts, peak_s=shot["peak"], goal_error_u=goal_errors, pole_error_deg=poles,
                         studio_ms=receipt["studioMs"], reload=reload_stats)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="含执行回执、取消和重试的批次目录")
    parser.add_argument("--fixture", type=Path, help="原卡目录，默认先查批次内原卡，再复用 09 原卡")
    args = parser.parse_args()
    fixture = args.folder / "原卡"
    if not fixture.is_dir():
        fixture = base / "09 双预设混合轨/原卡"
    print(json.dumps(audit(args.folder, args.fixture or fixture), ensure_ascii=False, indent=2, allow_nan=False))
