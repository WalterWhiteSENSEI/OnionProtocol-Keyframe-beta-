"""只读复算双人镜头跟随、同帧固定机位和误跟另一人物的反事实对照。"""
import argparse
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "桌面双接口"))
import 校验连续腕位 as motion
from 校验双预设 import base, digest, distance, events, read_session, require, timeline
from 校验实播 import angle


def project(view, projection, rect, point):
    clip = projection @ view @ [*point, 1]
    require(abs(clip[3]) > 1e-9, "腕位在投影平面上，无法透视除法")
    return np.r_[rect[:2] + rect[2:]*(1 + clip[:2]/clip[3])/2, clip[3]]


def shift(view, projection, rect, point, anchor):
    """从参考视图求成像面平移，固定视轴深度。"""
    ndc = 2*(anchor-rect[:2])/rect[2:] - 1
    camera = view @ [*point, 1]
    delta = camera[:2] + camera[2]*ndc/projection.diagonal()[:2]
    return np.linalg.solve(view[:3, :3], [*delta, 0])


def screen_stats(rows, pixels, rect, anchor):
    t = np.array([r["clock"] for r in rows])
    require(len(t) >= 3 and np.all(np.diff(t) > 0), "连续播放样本不足或时钟倒退")
    pixels = np.asarray(pixels)
    xy, depth = pixels[:, :2], pixels[:, 2]
    error = np.linalg.norm(xy - anchor, axis=1)
    # 用真实时钟插值两邻帧，残差包含曲率，不单独归因于噪声。
    u = ((t[1:-1]-t[:-2])/(t[2:]-t[:-2]))[:, None]
    residual = xy[1:-1] - ((1-u)*xy[:-2] + u*xy[2:])
    # 仅判断几何视锥。镜后、深度裁剪和出画互斥，日志没有遮挡测试。
    z = np.array([r["projection"][2] for r in rows])
    clipped = np.abs(-depth*z[:, 2] + z[:, 3]) > depth
    outside = np.any((xy < rect[:2]) | (xy >= rect[:2] + rect[2:]), axis=1)
    front = depth > 0
    return dict(max_px=error.max(), rms_px=np.sqrt(np.mean(error**2)), worst_s=t[error.argmax()],
                jitter_rms_px=np.sqrt(np.mean(np.sum(residual**2, axis=1))),
                depth_u=[depth.min(), depth.max()], behind=int(sum(~front)),
                clipped_depth=int(sum(front & clipped)), outside_xy=int(sum(front & ~clipped & outside)))


def compare(rows, camera, baseline=False):
    """只更换机位，保留各帧原始世界腕位、播放时钟和投影。"""
    _, mid, start = events(rows, "desktop_frame")[:3]
    playing = [r for r in events(rows, "desktop_frame") if r["stage"] == "playing"]
    rect = np.array(camera["pixel_rect"])
    view = np.array(camera["world_to_camera"])
    anchor = np.array(start["pixel"][:2])
    other = np.array(start["second_pixel"][:2])
    peak = shift(view, np.array(mid["projection"]), rect, mid["wrists"][0], anchor)
    fixed, wrong, one_key = [], [], []
    for row in playing:
        p = np.array(row["projection"])
        arm, control = np.array(row["wrists"])
        fixed.append(project(view, p, rect, arm))
        offset = shift(view, p, rect, control, other)
        wrong.append(project(view, p, rect, arm-offset))
        if baseline:
            offset = peak*motion.progress(row["clock"], mid["clock"])
            one_key.append(project(view, p, rect, arm-offset))
    observed = np.array([r["pixel"] for r in playing])
    result = dict(frames=len(playing), anchor_px=anchor.tolist(), rect=rect.tolist(),
                  observed=screen_stats(playing, observed, rect, anchor),
                  second_observed=screen_stats(playing, [r["second_pixel"] for r in playing], rect, other),
                  fixed_prediction=screen_stats(playing, fixed, rect, anchor),
                  wrong_person_prediction=screen_stats(playing, wrong, rect, anchor),
                  peak_delta_u=peak.tolist(), peak_length_u=np.linalg.norm(peak))
    if baseline:
        result["single_peak_prediction"] = screen_stats(playing, one_key, rect, anchor)
        result["max_fixed_reprojection_px"] = np.linalg.norm((observed-fixed)[:, :2], axis=1).max()
        require(result["max_fixed_reprojection_px"] < .001, "固定机位复投影不一致")
    return result


def check_actors(creation, report):
    rigs = events(creation, "pair_rig")
    presets = events(creation, "pair_preset")
    objects = sorted(report["objects"], key=lambda o: o["dictKey"])
    require([p["name"] for p in presets] == ["ill_Default_Female", "ill_Default_Male"]
            and [r["key"] for r in rigs] == [p["key"] for p in presets] == [o["dictKey"] for o in objects]
            and [b["active_fk"] for b in events(creation, "binding")] == [[1], [1]]
            and all(r["paths"][2].endswith("/cf_j_hand_R") for r in rigs), "预设、字典键或右腕绑定不符")
    return rigs


def baseline():
    folder = base / "10 连续腕位/弯肘"
    report = json.loads((folder / "执行回执.json").read_bytes())
    check_actors(read_session(folder / "原卡"), report)
    rows = read_session(folder / "重试")
    camera, = events(rows, "desktop_camera")
    result = compare(rows, camera, baseline=True)
    require(result["frames"] == report["embedded"]["executions"][0]["frames"]
            and result["observed"]["max_px"] > 1 and result["single_peak_prediction"]["max_px"] < 1,
            "第 10 批固定机位基线或单键预测异常")
    return result


POS, ROT = "cameraOPos", "cameraORot"
OUTSIDE = 1.125


def tracks(xml, rigs):
    """沿用第 10 批的完整肩肘路径与 FOV 解析，另行解析两条镜头轨。"""
    root = ET.fromstring(xml)
    extra = {}
    for node in list(root):
        role = node.attrib["id"]
        if role not in (POS, ROT):
            continue
        require(role not in extra and node.attrib["owner"] == "Timeline" and node.attrib["enabled"] == "true"
                and not {"objectIndex", "guideObjectPath"}.intersection(node.attrib), "机位或旋转轨绑定错误")
        channels = ["value"+axis for axis in ("XYZ" if role == POS else "XYZW")]
        keys = {}
        for key in node:
            t, = motion.singles(key, ["time"])
            value = motion.singles(key, channels)
            curve = tuple(motion.singles(c, ["time", "value", "inTangent", "outTangent"]) for c in key)
            require(t not in keys and curve[0][:2] == (0, 0) and curve[-1][:2] == (1, 1)
                    and all(a[0] < b[0] for a, b in zip(curve, curve[1:])), "镜头键重复或曲线端点异常")
            keys[t] = motion.Key(t, value, curve)
        require(list(keys) == sorted(keys), "镜头键顺序错误")
        extra[role] = keys
        root.remove(node)
    require(set(extra) == {POS, ROT}, "缺少机位或旋转轨")
    return motion.tracks(ET.tostring(root), rigs), extra


def sample_position(keys, t):
    times = list(keys)
    i = bisect_right(times, t)
    if i == 0 or i == len(times):
        return np.array(keys[times[0 if i == 0 else -1]].values)
    left, right = keys[times[i-1]], keys[times[i]]
    weight = motion.hermite(left.curve, (t-left.time)/(right.time-left.time))
    return left.values + weight*np.subtract(right.values, left.values)


def check_camera_keys(before, after, arms, camera, rig, shot):
    times = {0, .5, 1, OUTSIDE}
    for role, keys in before.items():
        require(set(keys) == times and len({k.values for k in keys.values()}) == 1
                and all(k.curve == ((0, 0, 0, 0), (1, 1, 0, 0)) for k in keys.values()), "相机原键不符")
    keys = after[POS]
    require(after[ROT] == before[ROT] and set(keys) == set(arms[0]) | {OUTSIDE}
            and keys[0].values == before[POS][0].values and keys[1] == before[POS][1]
            and keys[OUTSIDE] == before[POS][OUTSIDE], "旁观轨、端点或区间外原键变化")
    require(distance(camera["origin"], keys[0].values) < 1e-6
            and angle(camera["rotation"], after[ROT][0].values) < .001, "实机原始机位或旋转与原卡不符")
    view = np.array(camera["world_to_camera"])
    projection = np.array(camera["projection"])
    rect = np.array(camera["pixel_rect"])
    anchor = project(view, projection, rect, rig["wrist"])[:2]
    errors = []
    for t, key in keys.items():
        if t > 1:
            continue
        fov, = motion.sample(arms["fov"], t)
        p = projection.copy()
        p[1, 1] = 1/np.tan(np.deg2rad(fov)/2)
        p[0, 0] = p[1, 1]*rect[3]/rect[2]
        expected = shift(view, p, rect, motion.target(rig, shot, t), anchor)
        errors.append(distance(expected, np.subtract(key.values, camera["origin"])))
        require(key.curve == arms[0][t].curve, f"{t} 秒机位和肩肘缓动不一致")
    require(max(errors) < 1e-5, f"机位键独立求解偏差 {max(errors)} U")
    return max(errors)


def check_changes(report, before, after, rigs, raw):
    arms, extra = before
    saved, camera = after
    # 用实际 XML 顺序核对桌面 API 的 track 索引，逐一比对原值、增改后的键值和时刻。
    roles = []
    objects = sorted(report["objects"], key=lambda o: o["dictKey"])
    for index, (track, node) in enumerate(zip(report["tracks"], ET.fromstring(raw), strict=True)):
        model, params = track["model"], track["parameters"]
        require(track["track"] == index and track["owner"] == "Timeline" and track["enabled"]
                and model == node.attrib["id"] and track["keys"] == len(node)
                and all(node.attrib[k] == v for k, v in params.items()), "回执轨序、标识或开关错误")
        if model == "guideObjectRot":
            person = int(params["objectIndex"])
            require(person in (0, 1) and track["treeIndex"] == objects[person]["treeIndex"], "人物绑定不符")
            roles.append(2*person + rigs[person]["paths"][:2].index(params["guideObjectPath"]))
        else:
            require(track["treeIndex"] is None and not params, "镜头轨绑定到人物")
            roles.append("fov" if model == "cameraFOV" else model)
    original, final = arms | extra, saved | camera
    require(len(roles) == len(set(roles)) == 7 and set(roles) == set(original), "轨列表不符")
    changes = {(role, t) for role, keys in final.items() for t, k in keys.items() if original[role].get(t) != k}
    added = sum(t not in original[role] for role, t in changes)
    changed = len(changes)-added
    for change in report["draft"]["changes"]:
        binding = change["target"]
        index = binding["track"]
        role = roles[index]
        t = float(np.float32(change["time"]))
        require(binding == report["tracks"][index] and (role, t) in changes
                and list(final[role])[change["key"]] == t, "回执增改重复或时刻不符")
        changes.remove((role, t))
        old = original[role].get(t)
        require(tuple(np.float32(change["before"] or [])) == (old.values if old else ())
                and tuple(np.float32(change["after"])) == final[role][t].values, "回执前后值不符")
    require(not changes, "回执遗漏增改")
    return dict(keys=sum(map(len, final.values())), added=added, changed=changed)


def check_frame(row, reference, camera, rigs, curves):
    arms, extra = curves
    view = np.array(row["world_to_camera"])
    projection = np.array(row["projection"])
    rect = np.array(row["pixel_rect"])
    require(row["tracks"] == 7 and row["pixel_rect"] == reference["pixel_rect"] == camera["pixel_rect"]
            and np.all(rect[2:] > 0), "帧轨数或画幅改变")
    # 两条额外镜头轨在下面验证，旧校验器只接收其余的四条肩肘轨和一条变焦轨。
    stats = motion.check_frame(dict(row, tracks=len(arms)), dict(camera, world_to_camera=view), rigs, arms)
    rotation = np.diag([1, 1, -1]) @ Rotation.from_quat(row["rotation"]).as_matrix().T
    expected = np.eye(4)
    expected[:3, :3] = rotation
    expected[:3, 3] = -rotation @ row["position"]
    require(np.allclose(view, expected, atol=1e-5, rtol=0) and np.allclose(
        view[:3, :3], np.array(reference["world_to_camera"])[:3, :3], atol=1e-6, rtol=0),
        "实机位姿与视图矩阵不符或镜头方向改变")
    shape = np.array(reference["projection"])
    shape[1, 1] = projection[1, 1]
    shape[0, 0] = projection[1, 1]*rect[3]/rect[2]
    require(np.allclose(shape, projection, rtol=0, atol=1e-6), "投影矩阵或画幅比异常")
    delta = np.subtract(row["position"], reference["position"])
    stats.update(max_rotation_deg=angle(row["rotation"], extra[ROT][0].values),
                 max_origin_u=distance(row["origin"], sample_position(extra[POS], row["clock"])),
                 max_translation_u=distance(delta, np.subtract(row["origin"], reference["origin"])),
                 max_axial_u=abs(view[2, :3] @ delta))
    return stats


def check_play(rows, reference, rigs, before, after, shot, cancelled):
    camera, = events(rows, "desktop_camera")
    frames = events(rows, "desktop_frame")
    original, edited, start, *playing = frames
    require([r["stage"] for r in frames[:3]] == ["original", "edited", "start"]
            and original["clock"] == edited["clock"] == shot["peak"] and start["clock"] == 0
            and all(not r["playing"] for r in frames[:3])
            and distance(camera["world_to_camera"], reference["world_to_camera"]) < 1e-5
            and distance(camera["projection"], reference["projection"]) < 1e-5
            and distance(original["pixel"], start["pixel"]) < .001, "原卡与加载机位或定点帧不符")
    if cancelled:
        rollback = playing.pop()
        require(rollback["stage"] == "rollback" and not rollback["playing"]
                and rollback["clock"] == original["clock"] and rollback["fov"] == original["fov"]
                and distance(rollback["wrists"], original["wrists"]) < 1e-5
                and distance(rollback["origin"], original["origin"]) < 1e-5
                and distance(playing[-1]["origin"], start["origin"]) > .001, "取消前未移动或回滚后与原卡不符")
    else:
        loaded, = events(rows, "reload_pose")
        require(loaded["stage"] == "reloaded" and not loaded["playing"]
                and loaded["clock"] == edited["clock"] and loaded["frame"] > events(rows, "persistence_card")[1]["frame"]
                and distance(loaded["wrists"], edited["wrists"]) < 1e-5
                and distance(loaded["origin"], edited["origin"]) < 1e-5, "重载时刻、腕位或机位异常")
        frames.append(loaded)
    times = [r["clock"] for r in playing]
    require(all(r["stage"] == "playing" and r["playing"] for r in playing)
            and 0 <= times[0] < .1 and times[-1] < 1.25 and (times[-1] < 1) == cancelled
            and np.all(np.diff([r["frame"] for r in playing]) == 1), "播放时钟或帧序异常")
    checks = [check_frame(r, reference, camera, rigs, before if r["stage"] in ("original", "rollback") else after)
              for r in frames]
    stats = {k: max(c[k] for c in checks) for k in checks[0]}
    require(all(v < (1e-5 if k.endswith("_u") else .001) for k, v in stats.items()), f"逐帧复算超差 {stats}")
    deviation = [[distance(r["wrists"][i], motion.target(rig, shot, r["clock"]))
                  for i, rig in enumerate(rigs)] for r in playing]
    require(np.max(deviation) < .002, "腕位轨迹误差超过 0.002 U")
    result = compare(rows, camera, baseline="followKey" not in shot)
    drift = max(distance(r["pixel"][:2], original["pixel"][:2]) for r in frames)
    observed = result["observed"]
    require(observed["behind"] == observed["clipped_depth"] == observed["outside_xy"] == 0,
            f"目标离开视锥 {observed}")
    if "followKey" in shot:
        require(drift < 1 and observed["max_px"] < 1, f"跟随偏差超过 1 px {observed}")
    else:
        require(observed["max_px"] > 1 and max(distance(r["origin"], start["origin"]) for r in frames) < 1e-6,
                "实测基线机位发生变化或固定机位未呈现对照差异")
    result.update(**stats, max_all_stages_px=drift, max_eased_line_deviation_u=np.max(deviation, axis=0).tolist(),
                  last_s=times[-1], peak_origin_delta_u=np.subtract(edited["origin"], start["origin"]).tolist(),
                  clean=True)
    if not cancelled:
        result["reload"] = checks[-1]
    return result


def read_cancel(folder, counts):
    rows = [json.loads(line) for line in (folder / "observations.jsonl").read_bytes().splitlines()]
    rollback, = events(rows, "rollback")
    failure, = events(rows, "failure")
    require(rollback["restored"] and rollback["keys"] == counts["keys"]-counts["added"] == 23
            and rollback["added"] == counts["added"] and rollback["tracks"] == 7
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


def check_session(rows, job, draft, receipt, rigs, before):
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
            require(angle(q, before[0][2*i+j][0].values) < .001, "加载起姿与原卡首键不符")


def check_receipt(retry, receipt, result):
    original, mid = events(retry, "desktop_frame")[:2]
    require(mid["wrists"] == receipt["wrists"] and mid["pixel"] == receipt["pixel"]
            and mid["fov"] == receipt["fov"] and mid["camera"] == receipt["camera"]
            and original["wrists"][0] == receipt["original"] and receipt["frames"] == result["frames"]
            and round((retry[-1]["real"] - retry[1]["real"])*1000) == receipt["studioMs"], "回执读数异常")
    require(receipt["session"] == retry[1]["session"] and receipt["batch"] == retry[0]["batch"]
            and receipt["clean"] and receipt["reloaded"]
            and events(retry, "persistence_card")[1]["sha256"] == receipt["cardSHA256"], "另存重载回执异常")
    return mid


def fixed_control(folder, report, raw, camera, rigs, before, followed):
    control = json.loads((folder / "执行回执.json").read_bytes())
    shot = {k: v for k, v in report["shot"].items() if k != "followKey"}
    draft, receipt, mcp = control["draft"], control["receipt"], control["mcp"]
    require(control["shot"] == draft["motion"] == shot and receipt["id"] == "fixed"
            and (mcp["successes"], mcp["rejections"], mcp["exit"]) == (2, 0, 0)
            and receipt["sourceSHA256"] == report["embedded"]["executions"][0]["sourceSHA256"]
            and draft["timelineSHA256"] == report["draft"]["timelineSHA256"]
            and draft["draftSHA256"] != report["draft"]["draftSHA256"], "固定机位输入或同卡对照有误")
    proposed = (folder / "draft.xml").read_bytes()
    saved = folder / "edited.png"
    edited = timeline(saved)
    require(digest(saved) == receipt["cardSHA256"] and sha256(edited).hexdigest() == receipt["savedTimelineSHA256"]
            and sha256(proposed).hexdigest() == draft["draftSHA256"], "固定机位草稿或另存卡摘要错误")
    after = tracks(edited, rigs)
    flat = {t: k._replace(values=before[1][POS][0].values) for t, k in followed[1][POS].items()}
    require(tracks(proposed, rigs) == after == (followed[0], {POS: flat, ROT: followed[1][ROT]}),
            "两份草稿和另存卡除机位平移值之外存在差异")
    counts = check_changes(dict(report, draft=draft), before, after, rigs, raw)
    require(receipt["keys"] == counts["keys"], "固定机位键数错误")
    rows = read_session(folder)
    check_session(rows, "fixed", draft, receipt, rigs, before)
    result = check_play(rows, camera, rigs, before, after, shot, cancelled=False)
    check_receipt(rows, receipt, result)
    result.update(**counts, studio_ms=receipt["studioMs"])
    return result


def audit(folder=base / "11 镜头跟随"):
    folder = Path(folder)
    fixture = folder / "原卡"
    report = json.loads((folder / "执行回执.json").read_bytes())
    draft, reply = report["draft"], report["embedded"]
    shot = {**report["shot"], "peak": float(np.float32(report["shot"]["peak"]))}
    receipt, = reply["executions"]
    mcp = report["mcp"]
    require(reply["drafts"] == [draft] and reply["calls"] == ["kkai_shot", "kkai_execute"]
            and (mcp["successes"], mcp["rejections"], mcp["exit"]) == (5, 11, 0)
            and mcp["replayed"] == receipt and mcp["jobs"] == 2 and receipt["id"] == "retry"
            and draft["motion"] == shot and report["scene"]["timelineSHA256"] == draft["timelineSHA256"]
            and receipt["peak"] == shot["peak"] and receipt["reloaded"], "双入口草稿或执行序列异常")
    creation = read_session(fixture)
    rigs = check_actors(creation, report)
    camera, = events(creation, "pair_camera")
    require(shot["followKey"] == rigs[0]["key"] == receipt["followKey"] and camera["tracks"] == 7,
            "镜头跟随人物或轨数错误")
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
    body = motion.check_keys(before[0], after[0], rigs, shot)
    error = check_camera_keys(before[1], after[1], after[0], camera, rigs[0], shot)
    counts = check_changes(report, before, after, rigs, raw)
    counts.update(max_key_error_u=body["max_key_error_u"], max_camera_key_error_u=error)
    cancel, retry = read_cancel(folder / "取消", counts), read_session(folder / "重试")
    require(cancel[0]["pid"] == retry[0]["pid"] and cancel[0]["assembly"] == retry[0]["assembly"]
            and cancel[0]["hashes"] == retry[0]["hashes"] and cancel[1]["session"] != retry[1]["session"]
            and len({r["instance"] for rows in (cancel, retry) for r in events(rows, "pair_rig")}) == 4,
            "执行会话、探针或人物实例不符")
    require(receipt["keys"] == counts["keys"], "重试键数错误")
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
                require(angle(q, before[0][2*i+j][0].values) < .001, "加载起姿与原卡首键不符")
        stats = check_play(rows, camera, rigs, before, after, shot, rows is cancel)
        elapsed = report["timings"][job]
        probe_ns = (int(start["utc_ticks"])-621355968000000000)*100
        require(probe_ns == elapsed["probe_start_ns"]
                and (probe_ns-elapsed["published_ns"])//1000 == elapsed["queue_us"] >= 0, "宿主排队计时不符")
        stats["queue_us"] = elapsed["queue_us"]
        result[label] = stats
    result["取消"].update(restored_keys=counts["keys"]-counts["added"], removed=counts["added"], saved=False)
    mid = check_receipt(retry, receipt, result["重试"])
    require(abs(receipt["maxDriftPx"] - result["重试"]["max_all_stages_px"]) < 1e-9,
            "独立复算与回执最大像素偏差不一致")
    goal_errors = [distance(pos, motion.target(rig, shot, shot["peak"])) for pos, rig in zip(mid["wrists"], rigs, strict=True)]
    require(max(goal_errors) < 1e-5 and np.allclose(goal_errors, receipt["errorsU"], atol=1e-10), "峰值腕位超差")
    poles = [motion.pole_error(rig, mid["guides"][2*i], mid["wrists"][i], shot["worldPole"])
             for i, rig in enumerate(rigs)]
    require(max(poles) < .001, f"峰值屈肘方向偏差 {poles} 度")
    result["重试"].update(**counts, peak_s=shot["peak"], goal_error_u=goal_errors, pole_error_deg=poles,
                         studio_ms=receipt["studioMs"])
    if (folder / "固定机位").is_dir():
        result["固定机位"] = fixed_control(folder / "固定机位", report, raw, camera, rigs, before, after)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=base / "11 镜头跟随")
    parser.add_argument("--baseline", action="store_true", help="仅复算第 10 批弯肘固定机位基线和预测")
    args = parser.parse_args()
    print(json.dumps(baseline() if args.baseline else audit(args.folder), ensure_ascii=False, indent=2, allow_nan=False))
