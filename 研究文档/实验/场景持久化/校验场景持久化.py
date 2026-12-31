"""核对新建场景卡的挂接关系、聚光灯参数、重建身份和移动跟随。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "时间轴实机"))
from 校验实播 import angle, distance, guide_rotation, one, require
from 校验镜头与层级 import equal, local_matrix


STAGES = ["prepared", "loaded", "follow"]
SHIFT = np.array([.075, -.035, .055])
SPOT = {"intensity": 1.375, "range": 12.5, "angle": 41, "color": [.375, .625, .875, 1],
        "shadow": False, "enabled": False}


def card_audit(receipts, path, filename="挂接与灯光.png"):
    require([r["stage"] for r in receipts] == ["saved", "loaded"], "缺少保存或重载回执")
    saved, loaded = receipts
    require(all(saved[k] == loaded[k] for k in ("name", "bytes", "sha256")) and
            saved["name"] == filename and saved["bytes"] > 8 and
            re.fullmatch("[0-9a-f]{64}", saved["sha256"]), "卡片内容或文件名发生变化")
    # 归档保留原卡时，额外核对文件字节与保存、重载两个时刻的回执。
    card = path.with_name(saved["name"])
    if card.is_file():
        require(card.stat().st_size == saved["bytes"] and
                hashlib.sha256(card.read_bytes()).hexdigest() == saved["sha256"], "隔离区场景卡校验失败")
    return {"sha256": saved["sha256"], "bytes": saved["bytes"], "frames": [saved["frame"], loaded["frame"]]}


def check_cleanup(rows, states):
    require([s["stage"] for s in states] == ["before", "cleared", "restore"], "清理回执顺序异常")
    before, cleared, after = [one(rows, "event", "scene_" + state["stage"]) for state in states]
    for state, scene in zip(states, (before, cleared, after), strict=True):
        require(state["frame"] == scene["frame"] and scene["tracks"] == 0 and
                not scene["keys"] and not scene["root_keys"] and state["selected"] == 0 and
                state["light_count"] == 0 and not state["playing"], "旧实例、挂接根、灯、选择或轨道残留")
    for key in ("map", "saved_view", "duration", "clock"):
        require(states[0][key] == states[-1][key], "恢复状态不一致 " + key)
    for key in ("camera_id", "current", "slots"):
        require(before[key] == after[key], "相机或槽位恢复失败 " + key)
    for key in ("position", "rotation", "world_to_camera", "projection", "fov_deg"):
        equal(before[key], after[key], key)
    initial, final = (one(rows, "event", key) for key in ("scene", "cleanup"))
    require(final["empty"] and final["selected"] == 0 and all(
        initial[key] == final[key] for key in ("objects", "tracks", "clock", "duration", "playing")),
        "宿主最终清理失败")
    return {"frames": [s["frame"] for s in states], "camera_slots": len(after["slots"]),
            "objects": final["objects"], "lights": states[-1]["light_count"], "tracks": final["tracks"],
            "selected": final["selected"], "clock": final["clock"], "duration": final["duration"],
            "playing": final["playing"]}


def check_pair(binding, pair, lamp):
    cube, spot = pair["cube"], pair["spot"]
    require(binding["frame"] == pair["frame"] == lamp["frame"] and not binding["playing"] and
            binding["tracks"] == 0, "读回跨帧或出现其他轨道")
    require(binding["cube_asset"] == ["studio/00.unity3d", "p_koi_stu_cube01_02"] and
            binding["spot_asset"] == ["studio/00.unity3d", "p_stneo_Spotlight"], "道具或灯光资源不符")
    require(cube["key"] != spot["key"] and spot["key"] == lamp["key"] and
            pair["keys"] == sorted([cube["key"], spot["key"]])
            and pair["root_keys"] == [cube["key"]] and binding["child_keys"] == [spot["key"]] and
            cube["parent_key"] is None and spot["parent_key"] == cube["key"] and
            binding["guide_parent"] and binding["parent_matches"] and pair["child_info"] and
            pair["child_transform"], "字典、场景树或 Guide 父子引用不一致")
    errors = []
    degrees = []
    for node, position, rotation in ((cube, [.24, 1.17, -.135], [9, 28, 3]),
                                     (spot, [.35, .6, -.4], [17, 23, 11])):
        if node is cube and pair["stage"] == "follow":
            position = np.add(position, SHIFT)
        require(node["tree_parent_matches"] and node["key"] == node["guide_key"], "树节点或 Guide 绑定错误")
        equal(node["guide_pos"], position, "Guide 位置")
        equal(node["local_pos"], position, "局部位置")
        expected = guide_rotation(rotation).as_quat()
        degrees.extend([angle(expected, node["local_q"]), angle(expected, guide_rotation(node["guide_rot"]).as_quat())])
        errors.append(equal(np.asarray(node["parent_world"]) @ local_matrix(node), node["world"], "世界矩阵"))
        equal(node["world_pos"], np.asarray(node["world"])[:3, 3], "世界坐标")
    require(max(degrees) < .001, "旋转写入或读回异常")
    equal(cube["guide_scale"], [1.25] * 3, "父级缩放")
    equal(spot["parent_world"], pair["child_root"], "挂接矩阵")
    equal(spot["world_scale"], [1, 1, 1], "灯光世界缩放")
    equal(spot["local_scale"], [.8] * 3, "灯光局部缩放补偿")
    equal(pair["light_world"], lamp["world"], "光源组件矩阵")
    require(lamp["type"] == "Spot" and lamp["active"] and lamp["unity"]["shadows"] == "None",
            "灯光组件或阴影类型不符")
    light_errors = []
    for field, target in SPOT.items():
        equal(lamp["studio"][field], target, "Studio " + field)
        light_errors.append(equal(lamp["unity"][field], lamp["studio"][field], "Unity " + field))
    return max(errors), max(degrees), max(light_errors)


def audit(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    require(rows and rows[0]["event"] == "build" and rows[-1]["event"] == "complete", "场景任务未完成")
    build, start = rows[:2]
    require(start["event"] == "start" and build.get("task") == start.get("task") == "scene" and
            build["pid"] == start["pid"] and build.get("assembly") and build["assembly"] == start.get("assembly") and
            all(r["session"] == start["session"] for r in rows[1:]), "任务、进程或程序集与回执不符")
    require(all(a["frame"] <= b["frame"] for a, b in zip(rows[1:], rows[2:])), "帧序错误")

    def select(event):
        return [r for r in rows if r["event"] == event]

    card = card_audit(select("persistence_card"), path)
    cleanup = check_cleanup(rows, select("persistence_state"))
    bindings, pairs, lamps = map(select, ("persistence_pair", "scene_item", "scene_light"))
    require(all([s["stage"] for s in series] == STAGES for series in (bindings, pairs, lamps)), "缺少对照组")
    before, loaded, follow = pairs
    start_frame, cleared_frame, end_frame = cleanup["frames"]
    require(start_frame < before["frame"] <= card["frames"][0] < cleared_frame < card["frames"][1] ==
            loaded["frame"] < follow["frame"] < end_frame, "未完成原实例清空、重载及跟随顺序")
    checks = [check_pair(*stage) for stage in zip(bindings, pairs, lamps, strict=True)]
    for series, keys in ((bindings, ("cube_instance", "spot_instance")), (lamps, ("component",))):
        for key in keys:
            require(series[0][key] != series[1][key] == series[2][key], "组件未重建或发生串绑 " + key)
    for series, keys in ((bindings, ("cube_id", "spot_id", "draw_target")), (lamps, ("target", "mask"))):
        for key in keys:
            require(series[0][key] == series[1][key] == series[2][key], "资源或灯光属性改变 " + key)
    require(loaded["keys"] == follow["keys"], "跟随期间对象键改变")
    shifts = {}
    world_errors = []
    for name in ("cube", "spot"):
        world_errors.append(equal(before[name]["world"], loaded[name]["world"], name + " 重载世界矩阵"))
        shifts[name] = np.subtract(follow[name]["world_pos"], loaded[name]["world_pos"])
    light_world, moved_world = [np.asarray(s["world"]) for s in lamps[1:]]
    world_errors.append(equal(lamps[0]["world"], light_world, "重载光源世界矩阵"))
    shifts["component"] = moved_world[:3, 3] - light_world[:3, 3]
    expected = np.asarray(loaded["cube"]["parent_world"])[:3, :3] @ SHIFT
    follow_error = max(distance(delta, expected) for delta in shifts.values())
    require(follow_error < 1e-5, "重载后的灯光未跟随道具")
    return {"session": start["session"], "sha256": hashlib.sha256(data).hexdigest(), "card": card,
            "frames": [p["frame"] for p in pairs], "cube_id": bindings[0]["cube_id"],
            "spot_id": bindings[0]["spot_id"], "controllers_recreated": True,
            "keys_before_after": [[p["cube"]["key"], p["spot"]["key"]] for p in pairs[:2]],
            "light_component_before_after": [s["component"] for s in lamps[:2]],
            "local_scale": loaded["spot"]["local_scale"], "world_scale": loaded["spot"]["world_scale"],
            "spotlight": lamps[1]["unity"], "max_light_component_error": max(x[2] for x in checks),
            "max_guide_rotation_error_deg": max(x[1] for x in checks),
            "max_transform_entry_error": max(x[0] for x in checks),
            "max_reload_matrix_entry_delta": max(world_errors),
            "follow_delta_u": {k: v.tolist() for k, v in shifts.items()}, "max_follow_error_u": follow_error,
            "restored": cleanup, "cleanup": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    print(json.dumps(audit(parser.parse_args().observations), indent=2, allow_nan=False))
