"""从联合标定的原始事件复算轨道、场景、渲染和人体读数。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from 校验实播 import angle, check_ik, distance, interpolator, one, project, require
from 校验镜头与层级 import equal, local_matrix

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "场景持久化"))
from 校验场景持久化 import card_audit, check_cleanup


def events(rows, name):
    return [r for r in rows if r["event"] == name]


def stages(rows, name, expected):
    result = events(rows, name)
    require([r["stage"] for r in result] == expected.split(), name + " 对照组不完整")
    return result


def pose(rows):
    synced = rows[0]["experiment"] == "骨点同步"
    require(len(events(rows, "sync_ik")) == (4 if synced else 0), "同步次数异常")
    starts = [i for i, r in enumerate(rows) if r["event"] == "initial_pose"]
    require([(rows[i]["height"], rows[i]["offset"]) for i in starts] ==
            [(.2, 0), (.2, 1), (.8, 0), (.8, 1)], "身高或姿态对照缺失")
    reset = one(rows, "event", "initial_reset")
    require(reset["shape"] and reset["inputs"], "人体输入未恢复")
    cases = []
    for i, stop in zip(starts, starts[1:] + [len(rows)], strict=True):
        initial = rows[i]
        require(initial["shape_rest_same"], "其他体型参数改变")
        if synced:
            sync = rows[i-1]
            require(sync["event"] == "sync_ik" and sync["height"] == initial["height"] and
                    sync["offset"] == initial["offset"] and
                    {"cf_j_forearm01_L", "cf_j_hand_L", "cf_j_leg03_R"} <= set(sync["targets"]), "骨点同步缺失")
        for b, delta in zip(initial["bones"], ([7, -9, 12], [4, 6, -3]), strict=True):
            equal(b["input"], np.multiply(initial["offset"], delta), "初始姿态")
        mode = one(rows[i:stop], "event", "ik_mode")
        require(mode["ik"] and mode["solver"] and not mode["fk"] and all(mode["active"]), "IK 模式错误")
        group = events(rows[i:stop], "ik")
        require(len(group) == 36, "采样数异常")
        result = check_ik(group)
        legs = [r for k, r in result.items() if k.startswith("leg")]
        arms = [r for k, r in result.items() if k.startswith("arm")]
        cases.append(dict(height=initial["height"], offset=initial["offset"],
                          leg_pass=sum(r["effector_met"] for r in legs),
                          leg_gap_u=max(r["position_u"]["effector"] for r in legs),
                          leg_initial_deg=max(r["initial_angle_deg"] for r in legs),
                          initial_ankle_to_ik_deg=angle(initial["bones"][1]["world"]["q"], group[0]["guide"]["q"]),
                          arm_pass=sum(r["effector_met"] for r in arms),
                          max_elbow_gap_u=max(r["position_u"]["effector"] for r in arms),
                          max_direction_deg=max((r["transverse"]["direction_error_deg"] for r in arms
                                                 if r["transverse"]["direction_error_deg"] is not None), default=None),
                          wrist_start=group[0]["left_wrist"], trials=result))
    return dict(synced=synced, cases=cases)


def rgb(patch):
    require(patch["n"] == 144, "采样区域改变")
    return np.asarray(patch["rgb_sum"]) / patch["n"]


def optics(rows):
    before, after = [one(rows, "event", "scene_" + stage) for stage in ("before", "restore")]
    require(all(before[k] == after[k] for k in ("camera_id", "slots", "current", "keys", "root_keys")),
            "镜头恢复异常")
    images = events(rows, "scene_camera")
    require([s["stage"] for s in images] == ["save_a", "save_b"] + ["requested", "render", "render", "render"]*3,
            "切换序列异常")
    receipts = events(rows, "render_receipt")
    require(len(receipts) == 9, "缺少渲染回调")
    errors = []
    for i, index in enumerate([0, 1, 0]):
        request, *frames = images[2+i*4:6+i*4]
        ref = images[index]
        require(request["slot"] == index and request["fov_deg"] == ref["fov_deg"], "切镜 FOV 未更新")
        equal(request["position"], images[1-index]["position"], "请求帧旧机位")
        for j, item in enumerate(frames):
            receipt = receipts[3*i+j]
            require(item["frame"] == receipt["post_frame"] == receipt["frame"] == request["frame"]+j+1 and
                    receipt["request_frame"] == request["frame"] and item["slot"] == receipt["slot"] == index and
                    item["camera_id"] == receipt["id"] == before["camera_id"] and item["same_camera"] and
                    receipt["enabled"] and item["current"] == ref["saved"], "活动镜头或切换帧不符")
            for k, field in (("world_to_camera", "view"), ("projection", "projection")):
                equal(item[k], ref[k], k)
                equal(item[k], receipt[field], field)
            for p in item["points"]:
                result, _ = project(dict(item, snapshot_id=index, frame_index=item["frame"]),
                                    dict(p, native_bone_name="cube"))
                errors.append(result["error_px"])
    require(len(errors) == 36 and max(errors) < .001, "像素投影偏差过大")
    occ = stages(rows, "occlusion", "open blocked reopen")
    for i, row in enumerate(occ):
        equal(row["target"], occ[0]["target"], "遮挡时目标漂移")
        require(row["frame"] == row["post_frame"] and row["id"] == before["camera_id"], "遮挡机位错误")
        control = rgb(row["control"])
        require(control[0 if i == 1 else 2] > 120 and control[2 if i == 1 else 0] < 10, "遮挡颜色不符")
    require(0 < occ[1]["block"][2] < occ[1]["target"][2] and
            distance(occ[1]["target"][:2], occ[1]["block"][:2]) < .01, "遮挡深度或屏幕位置不符")
    screen = [rgb(r["patch"]) for r in occ]
    require(distance(screen[0], screen[1]) > 5 and distance(screen[0], screen[2]) < 2, "主画面未恢复")
    order = "native_off native_on off low high far away repeat off_end"
    meters = stages(rows, "meter", order)
    lights = stages(rows, "scene_light", order)
    values = {}
    for meter, light in zip(meters, lights, strict=True):
        name = meter["stage"]
        require(meter["frame"] == light["frame"] and not meter["srgb"] and meter["color_space"] == "Linear" and
                meter["shader"] == meters[0]["shader"] and not meter["patch"]["clipped"], "测光条件异常")
        for key in ("target", "view", "projection"):
            equal(meter[key], meters[0][key], key)
        require(bool(light["mask"] & (1 << meter["layer"])) == (not name.startswith("native")), "灯光掩码异常")
        for key, target in dict(enabled=name not in ("native_off", "off", "off_end"),
                                intensity=.35 if name == "low" else 1.4, angle=42, range=6, shadow=False).items():
            for side in ("studio", "unity"):
                equal(light[side][key], target, key)
        equal(meter["distance"], 2 if name == "far" else 1, "灯距")
        equal(meter["angle"], 60 if name == "away" else 0, "光轴")
        values[name] = float(rgb(meter["patch"]) @ [.2126, .7152, .0722])
    require(values["high"] > values["far"] > values["low"] > values["off"] and
            values["native_off"] == values["native_on"] and values["repeat"] == values["high"] and
            values["away"] == values["off"] == values["off_end"], "光照对照不符")
    return dict(render_frames=9, first_render_delay_frames=[1]*3, max_error_px=max(errors),
                screen_rgb=[v.tolist() for v in screen], control_rgb=[rgb(r["control"]).tolist() for r in occ],
                native_layer=meters[0]["layer"], receiver_layer=meters[-1]["layer"], mask=lights[0]["mask"],
                linear_luma_8bit=values)


def pattern(texture):
    return texture is not None and texture["size"] == [16, 16] and texture["left"] == [0, 1, 0, 1] and \
        texture["right"] == [0, 0, 1, 1]


def texture_restore(rows):
    records = stages(rows, "texture_restore", "initial changed removed repaired")
    initial, changed, removed, repaired = [r["slots"][0] for r in records]
    require(all(r["slots"][1] == records[0]["slots"][1] for r in records), "对照材质被改写")
    require(initial == repaired and pattern(changed["texture"]) and changed["texture"] == changed["me_texture"]
            and removed["me_texture"] is None, "贴图恢复失败")
    return dict(removed_still_visible=pattern(removed["texture"]), original_id=initial["texture"]["id"],
                restored_id=repaired["texture"]["id"], control_unchanged=True)


def tracks_by_role(state):
    mapped = {}
    for t in state["tracks"]:
        person = one(state["actors"], "key", t["actor"])
        joint = one(person["joints"], "guide", t["guide"])
        role = (state["actors"].index(person), person["joints"].index(joint))
        require(t["enabled"] and t["model"] == "guideObjectRot" and role not in mapped, "轨道重复或失效")
        mapped[role] = t["keys"]
    return mapped


def playback(rows, loaded, tracks):
    xml = (HERE / "双人物卡/arm-single.xml").read_bytes()
    require(hashlib.sha256(xml).hexdigest() == rows[0]["sha256"]["arm-single.xml"], "源 XML 变化")
    source = ET.fromstring(xml)
    rotations = []
    for j, joint in enumerate(loaded["actors"][0]["joints"][:2]):
        node, = [n for n in source if n.attrib["guideObjectPath"] == joint["path"]]
        angles = [[float(k.attrib["value" + axis]) for axis in "XYZW"] for k in node]
        rotations.append(interpolator({"keys": tracks[0, j]}, np.linspace(0, 1, 33), angles))
    require(tracks[1, 1][0]["q"] == [0, 0, 0, 1], "旁观轨道非中立")
    frames = events(rows, "joint_play")
    times = np.asarray([r["clock"] for r in frames])
    require(len(times) > 2 and 0 <= times[0] < .1 and 1 <= times[-1] < 1.25 and
            np.all(np.diff(times) > 0) and np.all(np.diff([r["frame"] for r in frames]) == 1) and
            all(r["tracks"] == 3 for r in frames), "实播不连续")
    t = times.clip(0, 1)
    u = t[t < 1/32] * 32
    t[t < 1/32] = u*u*(3 - 2*u)/32
    actual = np.array([r["guides"] for r in frames])
    errors = [float(np.degrees((s(t).inv() * Rotation.from_quat(actual[:, j])).magnitude()).max())
              for j, s in enumerate(rotations)]
    peer = loaded["actors"][1]["joints"][2]["world"]["p"]
    drift = max(distance(r["wrists"][1], peer) for r in frames)
    reach = max(distance(r["wrists"][0], loaded["actors"][0]["joints"][2]["world"]["p"]) for r in frames)
    require(max(errors) < .5 and drift < 1e-5 and reach > .05 and
            np.allclose(actual[:, 2:], [0, 0, 0, 1]), "实播误差或旁观人物漂移")
    return dict(frames=len(frames), first=frames[0]["frame"], last=frames[-1]["frame"],
                max_angle_deg=max(errors), peer_drift_u=drift, max_wrist_displacement_u=reach)


def material(rows, states):
    before, edit, reset = stages(rows, "slot_control", "before changed removed")
    require(before["slots"] == reset["slots"] and len(before["slots"]) == 2 and
            len({s["instance"] for s in before["slots"]}) == 2 and
            len({s["name"].replace(" (Instance)", "") for s in before["slots"]}) == 1,
            "双槽条件或恢复异常")
    changed = [s["slot"] for s in edit["slots"] if np.allclose(s["color"], [.25, .75, .5, 1])]
    require(0 in changed, "目标槽未响应")
    for row in states:
        target, control = row["materials"]
        require(control["override"] is None and control["me_texture"] is None and
                control["color"] == [1]*4 and not pattern(control["texture"]), "子道具被改写")
        if row["stage"] in ("prepared", "loaded", "midpoint"):
            equal(target["color"], [.375, .625, .875, 1], "颜色")
            equal(target["override"], target["color"], "ME 颜色")
            require(pattern(target["texture"]) and target["texture"] == target["me_texture"], "贴图未按预期保存")
        else:
            require(target["override"] is None and target["me_texture"] is None and
                    target["color"] == [1]*4, "覆盖未清除")
    require(states[1]["materials"][0]["instance"] != states[2]["materials"][0]["instance"],
            "重载材质未重建")
    return dict(changed_slots=changed, color_reloaded=True, texture_reloaded=True,
                texture_after_remove=pattern(states[-1]["materials"][0]["texture"]))


def joint(rows, path):
    require(path.with_name("联合场景.png").is_file(), "缺联合场景卡")
    card = card_audit(events(rows, "persistence_card"), path, "联合场景.png")
    clean = check_cleanup(rows, events(rows, "persistence_state"))
    sequence = "original prepared loaded midpoint removed"
    mixed = stages(rows, "mixed", "before missing_path occupied interrupted cancelled committed " + sequence)
    first = mixed[0]
    require([len(s["tracks"]) for s in mixed] == [1, 1, 1, 2, 1] + [3]*6, "导入事务数量异常")
    require(all(r["actors"] == first["actors"] and first["tracks"][0] in r["tracks"]
                for r in mixed[:6]), "原有轨道或人物被改写")
    missing, occupied = events(rows, "reject")
    require(missing["test"] == "missing_path" and missing["path"].endswith("/absent") and
            occupied["test"] == "occupied" and occupied["actor"] == first["actors"][1]["key"] and
            occupied["hash"] == first["tracks"][0]["hash"], "预检路径或冲突人物错误")
    target, peer = first["actors"]
    require(target["height"] != peer["height"] and all(a["path"] == b["path"] and a["guide"] != b["guide"]
            for a, b in zip(target["joints"], peer["joints"], strict=True)), "缺少同路径双人物对照")
    tracks = tracks_by_role(mixed[5])
    require({k: len(v) for k, v in tracks.items()} == {(0, 0): 33, (0, 1): 33, (1, 1): 1}
            and all(tracks_by_role(s) == tracks for s in mixed[6:]), "重载后逐键不符")
    loaded = mixed[8]
    require(all(a["instance"] != b["instance"] and a["height"] == b["height"] and a["root"] == b["root"]
                for a, b in zip(first["actors"], loaded["actors"], strict=True)), "角色未重建或错绑")
    require(card["frames"][0] < clean["frames"][1] < card["frames"][1] == loaded["frame"], "重载帧序异常")
    states = stages(rows, "joint", sequence)
    pairs = stages(rows, "scene_item", sequence)
    lights = stages(rows, "scene_light", sequence)
    matrices = []
    for state, pair, lamp, actors in zip(states, pairs, lights, mixed[6:], strict=True):
        require(state["frame"] == pair["frame"] == lamp["frame"] == actors["frame"] and
                state["camera"] == states[0]["camera"], "联合采样分帧或镜头改变")
        outer, child, spot = state["outer"], pair["cube"], pair["spot"]
        require(child["parent_key"] == outer["key"] and spot["parent_key"] == child["key"] and
                pair["child_transform"] and pair["child_info"] and len(pair["keys"]) == 5 and
                lamp["key"] == spot["key"] and lamp["unity"] == lights[0]["unity"], "挂接或聚光灯变化")
        equal(outer["guide_scale"], [1.25, .8, 1.1], "非均匀缩放")
        equal(child["parent_world"], state["outer_child"], "子道具挂接")
        equal(spot["parent_world"], pair["child_root"], "挂灯矩阵")
        for node in (outer, child, spot):
            equal(np.asarray(node["parent_world"]) @ local_matrix(node), node["world"], "世界变换")
        matrices.append(np.array([outer["world"], child["world"], spot["world"], lamp["world"]]))
    reload_error = equal(matrices[1], matrices[2], "重载矩阵")
    follow = equal(matrices[3][:, :3, 3] - matrices[2][:, :3, 3], [.075, -.035, .055], "父级平移")
    return dict(card=card, restored=clean, track_keys=[33, 33, 1], rollback=True,
                playback=playback(rows, loaded, tracks), material=material(rows, states),
                max_matrix_delta=reload_error, max_follow_component_u=follow)


def audit(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    build, start = rows[:2]
    tasks = {"多人物整场景": "rebind", "切镜与光照": "scene", "贴图恢复": "material", "肩腿初值": "body", "骨点同步": "body"}
    task = tasks[build["experiment"]]
    require(build["event"] == "build" and start["event"] == "start" and rows[-1]["event"] == "complete" and
            start["assembly"] == build["assembly"] and start["pid"] == build["pid"] and
            build["task"] == start["task"] == task and all(r["session"] == start["session"] for r in rows[1:]) and
            all(a["frame"] <= b["frame"] for a, b in zip(rows[1:], rows[2:])), "会话或程序集不符")
    final = one(rows, "event", "cleanup")
    initial = one(rows, "event", "scene")
    require(final["empty"] and final["selected"] == 0 and all(initial[k] == final[k] for k in
            ("clock", "tracks", "duration", "objects", "playing")), "工作室清理失败")
    result = joint(rows, path) if task == "rebind" else {"scene": optics, "body": pose, "material": texture_restore}[task](rows)
    return dict(session=start["session"], sha256=hashlib.sha256(data).hexdigest(), cleanup=True, **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    print(json.dumps(audit(parser.parse_args().observations), indent=2, allow_nan=False))
