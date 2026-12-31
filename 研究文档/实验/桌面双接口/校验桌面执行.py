"""只用原卡、原生另存卡和日志复算桌面执行，无需启动工作室。"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from 校验双接口 import check_draft, here, digest

sys.path.insert(0, str(here.parent / "时间轴实机"))
from 校验实播 import angle, distance, interpolator, require
from 校验联合实验 import events, stages, tracks_by_role, pattern, equal, local_matrix

base = here.parents[1] / "实验数据/实机采集"
source = base / "07 联合标定/多人物整场景/联合场景.png"


def timeline(card):
    raw = card.read_bytes()
    require(raw.count(b"<root") == 1 and raw.count(b"</root>") == 1, "无法唯一定位 Timeline")
    return raw[raw.index(b"<root"):raw.index(b"</root>") + 7]


def keys(xml, actors):
    root = ET.fromstring(xml)
    require(float(root.attrib["duration"]) == 1.25, "时长错误")
    result = {}
    for node in root:
        a = node.attrib
        require(a["owner"] == "Timeline" and a["id"] == "guideObjectRot" and a["enabled"] == "true", "轨道错误")
        person = int(a["objectIndex"])
        joint, = [j for j, item in enumerate(actors[person]["joints"]) if item["path"] == a["guideObjectPath"]]
        role = person, joint
        require(role not in result, "重复轨道")
        result[role] = [dict(t=float(k.attrib["time"]), q=[float(k.attrib["value" + axis]) for axis in "XYZW"],
                             curve=[[float(c.attrib[v]) for v in ("time", "value", "inTangent", "outTangent")]
                                    for c in k]) for k in node]
    require({k: len(v) for k, v in result.items()} == {(0, 0): 33, (0, 1): 33, (1, 1): 1}, "轨道归属错误")
    return result


def same(a, b):
    return all(np.array_equal(np.float32(a[k]), np.float32(b[k])) for k in ("t", "q", "curve"))


def validate_scene(rows):
    before, after = stages(rows, "joint", "source edited")
    require(before["camera"] == after["camera"] and before["materials"] == after["materials"], "镜头或材质变化")
    target, control = after["materials"]
    equal(target["color"], [.375, .625, .875, 1], "父道具颜色")
    require(pattern(target["texture"]) and target["me_texture"] == target["texture"]
            and control["override"] is None and control["color"] == [1]*4
            and control["me_texture"] is None and not pattern(control["texture"]), "贴图或对照材质异常")
    pairs = stages(rows, "scene_item", "source edited")
    lights = stages(rows, "scene_light", "source edited")
    require(lights[0]["unity"] == lights[1]["unity"], "灯光变化")
    for pair, lamp, state in zip(pairs, lights, (before, after), strict=True):
        parent, child, spot = state["outer"], pair["cube"], pair["spot"]
        require(child["parent_key"] == parent["key"] and spot["parent_key"] == child["key"]
                and spot["key"] == lamp["key"] and len(pair["keys"]) == 5, "层级错配")
        equal(child["parent_world"], state["outer_child"], "子道具")
        equal(spot["parent_world"], pair["child_root"], "挂灯")
        for obj in (parent, child, spot):
            equal(np.array(obj["parent_world"]) @ local_matrix(obj), obj["world"], "世界变换")
    for obj in ("cube", "spot"):
        equal(pairs[0][obj]["world"], pairs[1][obj]["world"], "道具或灯光偏移")
    for name in ("slots", "current", "keys", "tracks", "camera_id"):
        require(events(rows, "scene_before")[0][name] == events(rows, "scene_restore")[0][name], "场景恢复失败")


def motion(rows, before, after, delta):
    original, edited, start, *playing = events(rows, "desktop_frame")
    require([r["stage"] for r in (original, edited, start)] == ["original", "edited", "start"]
            and original["clock"] == edited["clock"] == .5 and start["clock"] == 0, "缺少定点对照")
    times = np.array([r["clock"] for r in playing])
    require(len(times) >= 3 and 0 <= times[0] < .1 and 1 <= times[-1] < 1.25
            and np.all(np.diff(times) > 0) and np.all(np.diff([r["frame"] for r in playing]) == 1)
            and all(r["stage"] == "playing" and r["playing"] for r in playing), "实播不连续")
    t = times.clip(0, 1)
    u = t[t < 1/32]*32
    t[t < 1/32] = u*u*(3-2*u)/32
    errors = []
    for j in (0, 1):
        track = after[0, j]
        curve = interpolator(dict(keys=track), np.linspace(0, 1, 33), [k["q"] for k in track])
        actual = Rotation.from_quat([r["guides"][j] for r in playing])
        errors.append(float(np.degrees((curve(t).inv()*actual).magnitude()).max()))
        for pose, tracks in [(original, before), (edited, after)]:
            require(angle(pose["guides"][j], tracks[0, j][16]["q"]) < .001, "中点与关键帧不符")
    chain, = events(rows, "chain")
    parent = np.array(chain["parent"])
    shoulder, upper, lower = [np.array(n["local"])[:3, 3] for n in chain["nodes"]]
    camera, = events(rows, "desktop_camera")
    view = np.array(camera["world_to_camera"])
    projection = np.array(camera["projection"])
    rect = np.array(camera["pixel_rect"])
    fk, pixels, drift = [], [], []
    for r in events(rows, "desktop_frame"):
        require(r["tracks"] == 3 and r["camera"] == camera["camera"] and r["active"]
                and np.allclose(r["guides"][2:], [0, 0, 0, 1]), "非目标人物或相机变化")
        arm, elbow = Rotation.from_quat(r["guides"][:2])
        hand = shoulder + arm.apply(upper + elbow.apply(lower))
        measured, peer = r["wrists"]
        fk.append(distance((parent @ [*hand, 1])[:3], measured))
        drift.append(distance(original["wrists"][1], peer))
        clip = projection @ view @ [*measured, 1]
        pixels.append(distance(rect[:2] + rect[2:]*(1+clip[:2]/clip[3])/2, r["pixel"][:2]))
    require(max(errors) < .5 and max(fk) < 1e-5 and max(drift) < 1e-5 and max(pixels) < .001, "实播误差超限")
    result = dict(frames=len(playing), max_angle_deg=max(errors), max_fk_u=max(fk), max_pixel_px=max(pixels),
                  peer_drift_u=max(drift), midpoint_change_u=distance(original["wrists"][0], edited["wrists"][0]))
    if delta is not None:
        goal = (parent @ [*(shoulder + upper + lower + delta), 1])[:3]
        result["goal_error_u"] = distance(goal, edited["wrists"][0])
        require(result["goal_error_u"] < 1e-5, "腕位目标误差超限")
    return result


def audit(folder):
    report = json.loads((folder / "执行回执.json").read_bytes())
    reply = report["embedded"]
    require(report["receipt"] == reply["executions"][0] and report["mcp"]["rejections"] == 10
            and report["mcp"]["exit"] == 0, "跨入口重复请求或拒绝计数不符")
    result = {}
    sessions = set()
    builds = set()
    for name, draft, receipt, delta in [
            ("外部调用", report["copy"], report["receipt"], None),
            ("内置调用", reply["drafts"][0], reply["executions"][1], report["wrist"]["delta"]),
            ("中途取消", reply["drafts"][0], None, None)]:
        path = folder / name
        rows = [json.loads(line) for line in (path / "observations.jsonl").read_bytes().splitlines()]
        build, start = rows[:2]
        builds.add((build["pid"], build["assembly"]))
        sessions.add(start["session"])
        require(build["event"] == "build" and start["event"] == "start"
                and all(start[k] == build[k] for k in ("pid", "assembly", "task"))
                and all(r["session"] == start["session"] for r in rows[1:]), "任务会话异常")
        require(build["source"] == digest(source) == events(rows, "persistence_card")[0]["sha256"]
                and build["timelineSHA256"] == draft["timelineSHA256"] == sha256(timeline(source)).hexdigest()
                and build["draftSHA256"] == draft["draftSHA256"], "输入校验失败")
        cleanup, = events(rows, "cleanup")
        require(cleanup["empty"] and not cleanup["playing"] and not events(rows, "cleanup_failure")
                and cleanup["selected"] == cleanup["objects"] == cleanup["tracks"] == 0, "清理失败")
        card = path / "edited.png"
        if receipt is None:
            failure, = events(rows, "failure")
            partial = [r for r in events(rows, "desktop_frame") if r["stage"] == "playing"]
            require("OperationCanceledException" in failure["error"] and rows[-1]["event"] == "incomplete"
                    and partial and partial[-1]["clock"] < 1 and not card.exists()
                    and len(events(rows, "persistence_card")) == 1, "取消未生效")
            result[name] = dict(partial_frames=len(partial), clean=True, saved=False)
            continue
        require(rows[-1]["event"] == "complete" and not events(rows, "failure")
                and receipt["session"] == start["session"] and receipt["batch"] == build["batch"]
                and receipt["clean"] and receipt["draftSHA256"] == build["draftSHA256"]
                and digest(card) == receipt["cardSHA256"] == events(rows, "persistence_card")[1]["sha256"]
                and sha256(timeline(card)).hexdigest() == receipt["savedTimelineSHA256"], "另存卡回执异常")
        validate_scene(rows)
        original, edited = stages(rows, "mixed", "source edited")
        actors = original["actors"]
        require([p["key"] for p in actors] == [0, 136] and events(rows, "binding")[0]["active_fk"] == [1],
                "人物或 FK 组错误")
        raw = timeline(source)
        before, expected, after = [keys(xml, actors) for xml in (raw, check_draft(raw, draft), timeline(card))]
        for tracks, snapshot in [(before, original), (expected, edited), (after, edited)]:
            registered = tracks_by_role(snapshot)
            for role, track in tracks.items():
                require(all(same(a, b) for a, b in zip(track, registered[role], strict=True)), "原生键与 XML 不符")
        changed = [(role, j) for role, track in before.items() for j, key in enumerate(track)
                   if not same(key, after[role][j])]
        require(sorted(changed) == [((0, 0), 16), ((0, 1), 16)], "改键范围异常")
        stats = motion(rows, before, after, delta)
        first, second = events(rows, "desktop_frame")[:2]
        require(stats["frames"] == receipt["frames"] and receipt["keys"] == 67
                and first["wrists"][0] == receipt["original"] and second["wrists"][0] == receipt["edited"]
                and second["pixel"] == receipt["pixel"], "回执与实测不符")
        result[name] = dict(keys=67, changed=2, clean=True, **stats)
    require(len(builds) == 1 and len(sessions) == 3, "重复执行或更换进程")
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("校验需要启用断言")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else base / "08 桌面执行"
    print(json.dumps(audit(out), indent=2, ensure_ascii=False, allow_nan=False))
