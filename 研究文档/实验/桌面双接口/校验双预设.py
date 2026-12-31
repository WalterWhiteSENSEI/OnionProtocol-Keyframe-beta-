"""独立复算双人肩肘、变焦、撤销和重试。只读归档卡和日志。"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from 校验桌面执行 import base, timeline, events, distance, require, digest, check_draft


def read_session(folder, cancelled=False):
    rows = [json.loads(line) for line in (folder / "observations.jsonl").read_bytes().splitlines()]
    build, start = rows[:2]
    require(build["event"] == "build" and start["event"] == "start"
            and all(start[k] == build[k] for k in ("pid", "assembly", "task"))
            and all(r["session"] == start["session"] for r in rows[1:]), "实机会话混用")
    before, = events(rows, "scene_before")
    after, = events(rows, "scene_restore")
    require(all(before[k] == after[k] for k in ("keys", "root_keys", "slots", "current", "tracks",
                                               "camera_id", "fov_deg")), "相机或层级未恢复")
    first, last = events(rows, "persistence_state")
    require(all(first[k] == last[k] for k in ("selected", "map", "saved_view", "light_count",
                                             "clock", "duration", "playing")), "场景状态未恢复")
    clean, = events(rows, "cleanup")
    require(clean["empty"] and clean["tracks"] == clean["objects"] == clean["selected"] == 0
            and not clean["playing"] and not events(rows, "cleanup_failure")
            and clean["duration"] == first["duration"] and clean["clock"] == first["clock"], "清理异常")
    if cancelled:
        failure, = events(rows, "failure")
        undo, = events(rows, "rollback")
        require("OperationCanceledException" in failure["error"] and rows[-1]["event"] == "incomplete"
                and undo["keys"] == undo["tracks"] == 5 and undo["restored"]
                and len(events(rows, "persistence_card")) == 1 and not (folder / "edited.png").exists(),
                "取消后未撤销或意外另存")
    else:
        require(rows[-1]["event"] == "complete" and not events(rows, "failure"), "任务未完成")
    return rows


def tracks(xml, rigs):
    root = ET.fromstring(xml)
    require(float(root.attrib["duration"]) == 1.25 and len(root) == 5, "轨数或时长错误")
    result = {}
    for node in root:
        a = node.attrib
        require(a["owner"] == "Timeline" and a["enabled"] == "true", "轨道未启用")
        if a["id"] == "cameraFOV":
            require("objectIndex" not in a and "guideObjectPath" not in a, "全局镜头绑到对象")
            role, channels = "fov", ["value"]
        else:
            person = int(a["objectIndex"])
            require(a["id"] == "guideObjectRot" and person in (0, 1), "人物旋转轨无效")
            joint = rigs[person]["paths"][:2].index(a["guideObjectPath"])
            role, channels = 2*person + joint, ["value"+axis for axis in "XYZW"]
        require(role not in result and [float(k.attrib["time"]) for k in node] == [0, .5, 1], "重复或错时")
        for key in node:
            curve = [[float(c.attrib[v]) for v in ("time", "value", "inTangent", "outTangent")] for c in key]
            require(curve == [[0, 0, 0, 0], [1, 1, 0, 0]], "缓入缓出曲线变化")
        result[role] = np.array([[k.attrib[c] for c in channels] for k in node], dtype=np.float32)
    return result


def wrist(rig, guides):
    arm, elbow = Rotation.from_quat(guides)
    hand = rig["shoulder"] + arm.apply(rig["upper"] + elbow.apply(rig["lower"]))
    return (np.array(rig["parent"]) @ [*hand, 1])[:3]


def motion(rows, rigs, saved, delta, cancelled):
    camera, = events(rows, "desktop_camera")
    view = np.array(camera["world_to_camera"])
    rect = np.array(camera["pixel_rect"])
    frames = events(rows, "desktop_frame")
    original, edited, start, *playing = frames
    require([r["stage"] for r in frames[:3]] == ["original", "edited", "start"]
            and original["clock"] == edited["clock"] == .5 and start["clock"] == 0
            and original["wrists"] == [rig["wrist"] for rig in rigs], "缺少中立与中点对照")
    if cancelled:
        rollback = playing.pop()
        require(rollback["stage"] == "rollback" and not rollback["playing"]
                and all(rollback[k] == original[k] for k in ("clock", "guides", "wrists", "fov",
                                                            "controller_fov", "pixel", "second_pixel")),
                "回滚到中点后与原卡不符")
        require(playing[-1]["fov"] != original["fov"] and all(
            distance(a, b) > .001 for a, b in zip(playing[-1]["wrists"], original["wrists"], strict=True)),
            "取消前未观察到动作和变焦")
    times = [r["clock"] for r in playing]
    require(all(r["stage"] == "playing" and r["playing"] for r in playing)
            and 0 <= times[0] < .1 and times[-1] < 1.25 and (times[-1] < 1) == cancelled
            and np.all(np.diff(times) > 0) and np.all(np.diff([r["frame"] for r in playing]) == 1),
            "播放时间或帧号异常")
    # 两段曲线互为时间反向，原始和回滚帧均取中立值。
    u = np.array([max(0, 1-abs(2*r["clock"]-1)) if r["stage"] in ("edited", "playing")
                  else 0 for r in frames])
    weight = u*u*(3-2*u)
    angles, spherical = [], []
    for j in range(4):
        a, b = saved[j][:2].astype(float)
        if a @ b < 0:
            b = -b
        expected = Rotation.from_quat(a + weight[:, None]*(b-a))
        slerp = Slerp([0, 1], Rotation.from_quat([a, b]))(weight)
        observed = Rotation.from_quat([r["guides"][j] for r in frames])
        angles.append(float(np.degrees((expected.inv()*observed).magnitude()).max()))
        spherical.append(float(np.degrees((slerp.inv()*observed).magnitude()).max()))
    fov = saved["fov"][:, 0]
    expected_fov = fov[0] + (fov[1]-fov[0])*weight
    fk, pixels, fov_errors = [], [], []
    path_error = [0., 0.]
    for r, expected, w in zip(frames, expected_fov, weight, strict=True):
        require(r["active"] and r["camera"] == camera["camera"] and r["tracks"] == 5, "轨道或相机异常")
        projection = np.array(r["projection"])
        matrix_fov = np.degrees(2*np.arctan(1/projection[1, 1]))
        fov_errors.extend(abs(expected-v) for v in (r["fov"], r["controller_fov"], matrix_fov))
        for i, key in enumerate(("pixel", "second_pixel")):
            measured = r["wrists"][i]
            fk.append(distance(wrist(rigs[i], r["guides"][2*i:2*i+2]), measured))
            if r["stage"] == "playing":
                straight = rigs[i]["wrist"] + w*np.array(delta)
                path_error[i] = max(path_error[i], distance(measured, straight))
            clip = projection @ view @ [*measured, 1]
            require(clip[3] > 0, "腕位落在镜后")
            pixels.append(distance(rect[:2] + rect[2:]*(1+clip[:2]/clip[3])/2, r[key][:2]))
    stats = dict(frames=len(playing), last_s=times[-1], last_fov_deg=playing[-1]["fov"],
                 max_nlerp_deg=max(angles), max_slerp_deg=max(spherical),
                 max_fk_u=max(fk), max_pixel_px=max(pixels),
                 max_fov_deg=float(max(fov_errors)), max_eased_line_deviation_u=path_error, clean=True)
    require(max(angles) < .001 and max(fk) < 1e-5 and max(pixels) < .001
            and max(fov_errors) < .001, str(stats))
    if cancelled:
        stats.update(restored_keys=5, rollback_fov_deg=rollback["fov"], saved=False)
    return stats


def audit(folder):
    report = json.loads((folder / "执行回执.json").read_bytes())
    draft, reply, shot = report["draft"], report["embedded"], report["shot"]
    receipt, = reply["executions"]
    mcp = report["mcp"]
    require(reply["drafts"] == [draft] and reply["calls"] == ["kkai_shot", "kkai_execute"]
            and (mcp["successes"], mcp["rejections"], mcp["exit"]) == (5, 7, 0), "双入口结果异常")
    source, saved = folder / "原卡/pair.png", folder / "重试/edited.png"
    raw, edited = timeline(source), timeline(saved)
    creation = read_session(folder / "原卡")
    cancel = read_session(folder / "取消", True)
    retry = read_session(folder / "重试")
    sessions = [creation, cancel, retry]
    require(len({rows[1]["session"] for rows in sessions}) == 3 and len({rows[0]["pid"] for rows in sessions}) == 1
            and cancel[0]["assembly"] == retry[0]["assembly"] and cancel[0]["hashes"] == retry[0]["hashes"]
            and len({r["instance"] for rows in sessions for r in events(rows, "pair_rig")}) == 6,
            "进程、探针或实例异常")
    require(digest(source) == events(creation, "persistence_card")[0]["sha256"] == receipt["sourceSHA256"]
            and digest(saved) == events(retry, "persistence_card")[1]["sha256"] == receipt["cardSHA256"]
            and sha256(edited).hexdigest() == receipt["savedTimelineSHA256"]
            and sha256(raw).hexdigest() == report["scene"]["timelineSHA256"] == draft["timelineSHA256"]
            and receipt["session"] == retry[1]["session"] and receipt["batch"] == retry[0]["batch"]
            and receipt["clean"] and receipt["keys"] == 15, "卡片与回执不匹配")
    rigs = events(creation, "pair_rig")
    presets = events(creation, "pair_preset")
    objects = sorted(report["objects"], key=lambda obj: obj["dictKey"])
    require([p["name"] for p in presets] == ["ill_Default_Female", "ill_Default_Male"]
            and [b["active_fk"] for b in events(creation, "binding")] == [[1], [1]]
            and [r["key"] for r in rigs] == [p["key"] for p in presets] == [o["dictKey"] for o in objects]
            and len(rigs) == 2, "预设或人物标识不符")
    for rig, chain in zip(rigs, events(creation, "chain"), strict=True):
        require(np.allclose(np.array(rig["parent"]) @ rig["inverse"], np.eye(4), atol=1e-6)
                and rig["parent"] == chain["parent"] and np.allclose(
                    [rig[k] for k in ("shoulder", "upper", "lower")],
                    [np.array(n["local"])[:3, 3] for n in chain["nodes"]]), "骨向量或矩阵异常")
    for change in draft["changes"]:
        target = change["target"]
        require(target == report["tracks"][target["track"]] and change["key"] == 1, "草稿轨道错误")
        if target["model"] == "guideObjectRot":
            obj = objects[int(target["parameters"]["objectIndex"])]
            require(obj["treeIndex"] == target["treeIndex"], "树序与字典序混用")
    before, expected, after = [tracks(xml, rigs) for xml in (raw, check_draft(raw, draft), edited)]
    for role, values in before.items():
        neutral = [32] if role == "fov" else [0, 0, 0, 1]
        require(np.all(values == neutral) and np.array_equal(expected[role], after[role])
                and np.where(np.any(values != after[role], axis=1))[0].tolist() == [1], "改键范围异常")
    require(len(draft["changes"]) == 5 and after["fov"][1, 0] == shot["fov"], "中点请求不符")
    result = {}
    for label, job, rows in [("取消", "cancel", cancel), ("重试", "retry", retry)]:
        build, start = rows[:2]
        require(build["batch"] == "desktop-" + build["assembly"] + "-" + job
                and build["source"] == receipt["sourceSHA256"] == events(rows, "persistence_card")[0]["sha256"]
                and all(build[k] == draft[k] == receipt[k] for k in ("timelineSHA256", "draftSHA256")),
                "任务摘要不符")
        timing = report["timings"][job]
        ns = (int(start["utc_ticks"]) - 621355968000000000)*100
        require(ns == timing["probe_start_ns"] and (ns-timing["published_ns"])//1000 == timing["queue_us"] >= 0,
                "队列时钟异常")
        for rig, loaded in zip(rigs, events(rows, "pair_rig"), strict=True):
            require(all(rig[k] == loaded[k] for k in ("key", "paths", "height", "parent", "inverse",
                                                      "shoulder", "upper", "lower", "wrist")), "重载骨链变化")
        result[label] = motion(rows, rigs, after, shot["worldDelta"], rows is cancel)
        result[label]["queue_us"] = timing["queue_us"]
    original, mid = events(retry, "desktop_frame")[:2]
    require(mid["wrists"] == receipt["wrists"] and mid["pixel"] == receipt["pixel"]
            and mid["fov"] == receipt["fov"] and mid["camera"] == receipt["camera"]
            and original["wrists"][0] == receipt["original"] and receipt["frames"] == result["重试"]["frames"]
            and round((retry[-1]["real"] - retry[1]["real"])*1000) == receipt["studioMs"], "回执读数异常")
    result["重试"].update(keys=15, changed=5, studio_ms=receipt["studioMs"])
    for i, rig in enumerate(rigs):
        goal = np.add(rig["wrist"], shot["worldDelta"])
        error = distance(mid["wrists"][i], goal)
        require(error < 1e-5 and abs(error-receipt["errorsU"][i]) < 1e-12, "中点目标偏差")
        other = 2*(1-i)
        copied = wrist(rig, mid["guides"][other:other+2])
        # 在世界坐标中独立核对肘点面向，剔除沿肩腕轴的分量。
        parent = np.array(rig["parent"])
        shoulder = (parent @ [*rig["shoulder"], 1])[:3]
        axis = goal - shoulder
        plane = np.eye(3) - np.outer(axis, axis)/(axis @ axis)
        elbow = Rotation.from_quat(mid["guides"][2*i]).apply(rig["upper"])
        actual = plane @ parent[:3, :3] @ elbow
        pole = plane @ shot["worldPole"]
        require(np.linalg.norm(actual) > 1e-8 and np.linalg.norm(pole) > 1e-8, "屈肘面退化")
        pole_error = float(np.degrees(np.arctan2(np.linalg.norm(np.cross(actual, pole)), actual @ pole)))
        require(pole_error < .001, "屈肘方向错误")
        result[presets[i]["name"]] = dict(key=rig["key"], height=rig["height"],
            parent_scale=np.linalg.norm(np.array(rig["parent"])[:3, :3], axis=0).tolist(),
            goal_error_u=error, pole_error_deg=pole_error, offline_other_rotations_error_u=distance(copied, goal))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("校验需要启用断言")
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else base / "09 双预设混合轨"
    print(json.dumps(audit(folder), ensure_ascii=False, indent=2, allow_nan=False))
