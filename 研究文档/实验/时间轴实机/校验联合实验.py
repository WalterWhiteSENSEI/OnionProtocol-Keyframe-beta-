"""从联合标定的原始事件复算轨道、场景、渲染和人体读数。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from 校验实播 import angle, check_ik, distance, guide_rotation, interpolator, one, project, require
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


def elbow_group(rows, initial):
    from 复算肘部可达性 import COMMANDS, WAITS, bones, circle, command, summarize, trial
    from 校验实播 import ANGLE_DEG, POSITION_U, bend_geometry

    circles = events(rows, "elbow_circle")
    samples = events(rows, "elbow_sample")
    dims = ("height", "offset")
    require(len(samples) == 54 and [c["retract"] for c in circles] == [.02, .06]
            and all(all(r[k] == initial[k] for k in dims) for r in circles + samples), "肘部组别错误")
    require(len({(r["key"], r["wrist_key"]) for r in samples}) == 1
            and all(r["bone"] == "cf_j_forearm01_L" and r["key"] != r["wrist_key"] for r in samples),
            "肘腕绑定异常")
    cases = []
    for c in circles:
        retract = c["retract"]
        before, base, *points, restore = [r for r in samples if r["retract"] == retract]
        require([before["stage"], base["stage"], restore["stage"]] == ["before", "base", "restore"]
                and base["frame"] == c["frame"] == before["frame"] + 45 and len(points) == 24
                and restore["frame"] == points[-1]["frame"] + 45, "收腕或恢复帧错误")
        require(all(before[k] == restore[k] for k in ("raw_pos", "raw_wrist", "requested_pos", "wrist_goal"))
                and before["raw_pos"] == base["raw_pos"], "肘腕输入未恢复")
        for k in ("guide", "solver", "effector"):
            require(angle(before[k]["q"], restore[k]["q"]) <= ANGLE_DEG, "肘部旋转未恢复")
        require(max(distance(a, b) for a, b in zip(bones(before), bones(restore))) <= POSITION_U,
                "肩肘腕位置未恢复")
        wrist = np.array(before["left_wrist_guide"])
        direction = before["left_shoulder"] - wrist
        goal = wrist + retract * direction / np.linalg.norm(direction)
        equal(c["initial_wrist"], wrist, "初始腕位")
        equal(c["goal"], goal, "收腕目标")
        for r in [before, base, *points, restore]:
            expected = goal if r["stage"] in ("sample", "base") else wrist
            for k in ("left_wrist_target", "left_wrist_guide", "wrist_goal"):
                equal(r[k], expected, k, 1e-6)
            for k in ("solver", "guide"):
                equal(r[k]["p"], r["requested_pos"], k, 1e-6)
        shoulder, elbow, hand = bones(base)
        upper, lower = distance(shoulder, elbow), distance(elbow, hand)
        geometry = circle(base)
        center, axis, radius = geometry
        equal([c["shoulder"], c["elbow"], c["wrist"]], bones(base), "建圆骨点")
        equal([c["radius"], c["upper"], c["lower"]], [radius, upper, lower], "半径及骨长")
        equal([c["axis"], c["center"]], [axis, center], "圆轴与圆心")
        for k, deg in (("u", 0), ("v", 90)):
            equal(c[k], (command(geometry, deg, 1) - center) / radius, "圆平面基向量")
        trials, lengths, directions, wrist_gaps = [], [], [], []
        for j, (deg, scale) in enumerate(COMMANDS):
            group = points[4*j:4*j+4]
            require([r["wait"] for r in group] == WAITS and all(
                r["scale"] == scale and r["angle_deg"] == deg and r["raw_wrist"] == base["raw_wrist"]
                and r["raw_pos"] == group[0]["raw_pos"] for r in group), "指令或采样时刻异常")
            trials.append(trial(dict(angle_deg=deg, scale=scale), base, command(geometry, deg, scale),
                                group, base["frame"] + 90*j))
            for r in group:
                s, e, w = bones(r)
                lengths.extend([abs(distance(s, e) - upper), abs(distance(w, e) - lower)])
                metrics = bend_geometry(r)
                require(metrics["direction_error_deg"] is not None, "肘方向退化")
                directions.append(metrics["direction_error_deg"])
                wrist_gaps.append(metrics["wrist_gap_u"])
        cases.append(dict(retract_u=retract, radius_u=radius, upper_u=upper, lower_u=lower,
                          max_length_drift_u=max(lengths), max_direction_deg=max(directions),
                          max_wrist_gap_u=max(wrist_gaps), restored=True, summary=summarize(trials),
                          trials=trials))
    return dict(height=initial["height"], offset=initial["offset"], circles=cases)


def pose(rows):
    elbow = rows[0]["experiment"] == "肘部可达圆"
    synced = elbow or rows[0]["experiment"] == "骨点同步"
    require(len(events(rows, "sync_ik")) == (4 if synced else 0), "同步次数异常")
    starts = [i for i, r in enumerate(rows) if r["event"] == "initial_pose"]
    require([(rows[i]["height"], rows[i]["offset"]) for i in starts] ==
            [(.2, 0), (.2, 1), (.8, 0), (.8, 1)], "身高或姿态对照缺失")
    reset = one(rows, "event", "initial_reset")
    require(reset["shape"] and reset["inputs"], "人体输入未恢复")
    if elbow:
        sys.path.insert(0, str(HERE.parent / "人体控制误差"))
        require(reset["ik_inputs"] and reset["ik_groups"] and reset["body_only"], "IK 恢复或身体组异常")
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
        if elbow:
            cases.append(elbow_group(rows[i:stop], initial))
            continue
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
    if elbow:
        from 复算肘部可达性 import summarize
        trials = [trial for case in cases for c in case["circles"] for trial in c["trials"]]
        return dict(synced=True, cases=cases, summary=summarize(trials), samples=len(trials)*4,
                    profile=rows[0].get("profile", "精简"), plugins=rows[1]["plugins"])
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


def light_mask(rows):
    before, after = [one(rows, "event", "scene_" + stage) for stage in ("before", "restore")]
    for key in ("camera_id", "slots", "current", "keys", "root_keys"):
        require(before[key] == after[key], "镜头状态变化 " + key)
    order = "mask_base mask_include mask_restore"
    meters = stages(rows, "meter", order)
    lights = stages(rows, "scene_light", order)
    first = meters[0]
    bit = 1 << first["layer"]
    native = first["native_mask"]
    require(not native & bit, "原始掩码已包含目标")
    values = []
    for meter, light, expected in zip(meters, lights, [native, native | bit, native], strict=True):
        require(meter["frame"] == light["frame"] and meter["mask"] == light["mask"] == expected
                and meter["target_bit"] == meter["meter_mask"] == bit, "灯与相机的掩码异常")
        for k in ("renderer", "native_mask", "layer", "target", "shader", "studio_target", "studio_target_id",
                  "draw_target", "view", "projection", "distance", "angle"):
            require(meter[k] == first[k], "测光控制变量变化 " + k)
        for k in ("key", "component", "type", "target", "world", "studio", "unity"):
            require(light[k] == lights[0][k], "聚光灯参数变化 " + k)
        require(light["target"] == meter["studio_target"] and light["active"] and light["unity"]["enabled"]
                and meter["color_space"] == "Linear" and not meter["srgb"] and not meter["patch"]["clipped"],
                "灯状态或读数异常")
        values.append(float(rgb(meter["patch"]) @ [.2126, .7152, .0722]))
    require(values[0] == values[2], "恢复掩码后读数变化")
    return dict(layer=first["layer"], studio_target=first["studio_target"], masks=[r["mask"] for r in meters],
                linear_luma_8bit=values, gain=values[1]-values[0], restored=True)


def texture_reload(rows, path):
    states = stages(rows, "texture_restore", "initial changed reloaded removed repaired verified")
    receipts = stages(rows, "persistence_card", "edited_saved edited_loaded restored_saved restored_loaded")
    recovery = stages(rows, "persistence_state", "before edited_cleared restored_cleared restore")
    cards = {}
    for i, name in enumerate(("贴图改动.png", "贴图还原.png")):
        saved, loaded = receipts[2*i:2*i+2]
        require(path.with_name(name).is_file() and saved["frame"] < recovery[i+1]["frame"] < loaded["frame"]
                and loaded["frame"] == states[2+i*3]["frame"], "缺少清场和原生重载证据")
        cards[name] = card_audit([saved | {"stage":"saved"}, loaded | {"stage":"loaded"}], path, name)
    require(all(recovery[0][k] == recovery[-1][k] for k in ("map", "saved_view", "duration", "clock")),
            "原场景状态未恢复")
    require(not one(rows, "event", "texture_cleanup")["records"], "ME 记录残留")
    def signature(texture):
        return [texture[k] for k in ("size", "left", "right")]
    base = signature(states[0]["slots"][0]["texture"])
    instances = []
    for state in states:
        target, peer = state["slots"]
        objs = state["objects"]
        require(target["instance"] != peer["instance"] and objs[0]["resource"] == objs[1]["resource"]
                and objs[0]["position"][0] < objs[1]["position"][0]
                and all(obj["key"] == slot["key"] for obj, slot in zip(objs, state["slots"], strict=True)),
                "同款道具身份或材质绑定错误")
        instances.append([obj["instance"] for obj in objs])
        require(peer["me_texture"] is None and signature(peer["texture"]) == base, "旁观贴图被修改")
        if state["stage"] in ("changed", "reloaded"):
            record, = state["records"]
            require(record["key"] == target["key"] and record["property"] == "MainTex"
                    and pattern(target["texture"]) and target["texture"] == target["me_texture"], "编辑纹理不符")
        else:
            require(not state["records"] and target["me_texture"] is None, "覆盖未撤销")
            if state["stage"] != "removed":
                require(target["texture"] == peer["texture"], "原纹理未恢复")
    require(instances[0] == instances[1] and instances[2] == instances[3] == instances[4]
            and len({v for pair in instances for v in pair}) == 6, "对象未重建或中途发生变化")
    return dict(cards=cards, removed_still_visible=pattern(states[3]["slots"][0]["texture"]),
                control_unchanged=True, restored_after_reload=True, remaining_records=0)


def check_wrist_keys(track, middle):
    keys = track["keys"]
    require([k["t"] for k in keys] == [0, .5, 1], "腕轨键时刻异常")
    for key, z in zip(keys, [0, middle, 0], strict=True):
        expected_q = Rotation.from_euler("z", z, degrees=True).as_quat()
        require(key["curve"] == [[0, 0, 0, 0], [1, 1, 0, 0]] and
                abs(np.linalg.norm(key["q"]) - 1) < 1e-6 and angle(expected_q, key["q"]) < .001,
                "腕轨角度或切线改变")

def duo_conflict(rows, path):
    build = rows[0]
    preset = one(rows, "event", "preset")
    initial = one(rows, "event", "scene")
    clear = one(rows, "event", "wrist_clear")
    saved, loaded = events(rows, "persistence_card")
    expected = {"duo-male": "ill_Default_Male", "duo-play": "ill_Default_Female"}
    require(expected[build["study"]] == preset["name"] and initial["clock"] == initial["tracks"] ==
            clear["objects"] == clear["tracks"] == 0 and saved["frame"] < clear["frame"] < loaded["frame"],
            "双人物预设、清场或重载异常")
    samples = events(rows, "duo_sample")
    additions = events(rows, "batch_added")
    requests = events(rows, "register_request")
    registered = events(rows, "registered")
    require(len(additions) == 6 and len(requests) == len(registered) == 8, "双人物注册数异常")
    setup = ["register_request", "registered"]
    append = ["request", *setup, "batch_added"]
    attempt = ["before", *append, "request", "removing", "rollback", "next"]
    cycle = ["paused", *attempt, *attempt, *append, "retried", "zero", "stopped"]
    order = [*setup, *setup, *cycle, "persistence_card", "wrist_clear", "persistence_card", *cycle]
    actual = [r["stage"] if r["event"] == "duo_sample" else r["event"] for r in rows
              if r["event"] in (*setup, "batch_added", "persistence_card", "wrist_clear", "duo_sample")]
    require([stage for stage in actual if stage != "play"] == order, "冲突和撤回事件顺序异常")
    first = samples[0]
    require(first["primary"]["actor"] == preset["key"], "主角绑定异常")
    for i, (request, reg) in enumerate(zip(requests, registered, strict=True)):
        target = (first["observer"], first["primary"])[i] if i < 2 else additions[i-2]
        require(request["selected"] and request["guide"] == reg["guide"] == target["guide"] and
                reg["owner"] == "Timeline" and reg["model"] == "guideObjectRot" and
                request["frame"] == reg["frame"] and reg["hash"] == target["hash"] and
                reg["tracks"] == min(i+1, 3), "注册身份或时间不符")
        if i < 2:
            require(reg["actor"] == target["actor"], "原轨人物错误")
    runs = {}
    identity = ("actor", "person", "instance", "guide", "hash")
    for i, mode in enumerate(("original", "reloaded")):
        group = [x for x in samples if x["mode"] == mode]
        base = group[0]
        primary, observer = base["primary"], base["observer"]
        require(all(primary[k] != observer[k] for k in identity) and
                base["right"] not in (primary["guide"], observer["guide"]), "同名腕轨重复绑定")
        if i:
            for k in ("person", "instance"):
                require({primary[k], observer[k]}.isdisjoint({first["primary"][k], first["observer"][k]}),
                        "读卡沿用旧实例")
            require(base["frame"] == loaded["frame"] + 10, "重载后尚未完成绑定")
        else:
            require(group[-1]["frame"] == saved["frame"], "存卡时刻错误")
        for j in range(3):
            n = i * 3 + j
            added, reg = additions[n], registered[n+2]
            require(added["guide"] == base["right"] and added["bound"] and added["tracks"] == 3 and
                    reg["actor"] == primary["actor"] and added["frame"] == reg["frame"] == base["frame"] + j and
                    added["hash"] not in (primary["hash"], observer["hash"]), "新增右腕误绑")
            check_wrist_keys(added, 0)
        paused = group[:15]
        require(len(group) >= 32 and group[15]["stage"] == "zero" and group[-1]["stage"] == "stopped" and
                group[15]["frame"] == base["frame"] + 7, "暂停、归零或停止采样缺失")
        for j, x in enumerate(paused):
            during = j in (3, 4, 9, 10)
            require(x["clock"] == .25 and not x["playing"] and x["selected"] == (not during) and
                    x["tracks"] == x["owned"] == (3 if during else 2) and
                    x["primary"]["enabled"] == (not 7 <= j <= 11) and
                    x["frame"] == base["frame"] + int(j >= 6) + int(j >= 12), "回退过程改变暂停状态")
        frames = group[16:-1]
        times = np.array([x["clock"] for x in frames])
        require(all(x["stage"] == "play" and x["playing"] for x in frames) and
                [x["frame"] for x in frames] == list(range(group[15]["frame"]+1, group[-1]["frame"]-9)) and
                times[0] > 0 and times[-2] < 1 <= times[-1] and np.all(np.diff(times) > 0) and
                np.max(np.diff(np.r_[0., times])) < .1, "双轨实播中断")
        require(all(x["clock"] == 0 and not x["playing"] for x in (group[15], group[-1])) and
                all(x["owned"] == x["tracks"] == 2 and x["primary"]["enabled"] for x in group[15:]),
                "重试后未复原双轨")
        require(all(x["right"] == base["right"] and x["duration"] == initial["duration"] and
                    distance(x["input"], [0, 0, 0]) < .001 and angle(x["bone"], [0, 0, 0, 1]) < .01
                    for x in group), "右腕残留或时长改变")
        u = np.maximum(0, 1 - np.abs(2 * np.array([x["clock"] for x in group]) - 1))
        errors = {}
        for role, peak, root_x in (("primary", 8, 0), ("observer", -6, 1.25)):
            arm = [x[role] for x in group]
            check_wrist_keys(arm[0], peak)
            require(all(w["bound"] and w["same"] and w["bone"] == "cf_j_hand_L" and
                        (role == "primary" or w["enabled"]) and distance(w["root"], [root_x, 0, 0]) < .001 and
                        all(w[k] == arm[0][k] for k in identity) and
                        w["keys"] == (None if x["playing"] else first[role]["keys"])
                        for w, x in zip(arm, group, strict=True)), "人物身份或原轨键、切线异常")
            predicted = Rotation.from_euler("z", (peak*u*u*(3-2*u))[:, None], degrees=True)
            angles = [guide_rotation([w["input"] for w in arm])]
            angles.extend(Rotation.from_quat([w[k] for w in arm]) for k in ("target", "rotation"))
            errors[role] = max(float(np.degrees((predicted.inv()*value).magnitude()).max()) for value in angles)
        require(max(errors.values()) < .01, "暂停或播放时腕轨角差异常")
        runs[mode] = dict(frames=len(frames), rolled_back=2, paused_samples=len(paused), max_error_deg=errors)
    require(sum(v["frames"] + 17 for v in runs.values()) == len(samples), "双人物样本归组异常")
    return dict(profile=build["profile"], preset=preset["name"], runs=runs, preserved=True,
                card=card_audit([saved, loaded], path, "已有腕轨.png"))


def wrist_conflict(rows, path):
    if rows[0]["study"].startswith("duo-"):
        return duo_conflict(rows, path)
    build = rows[0]
    preset = one(rows, "event", "preset")
    scene = one(rows, "event", "scene")
    rollback = build["study"].startswith("rollback-")
    expected = {f"{trial}-{preset}": f"ill_Default_{sex}"
                for trial in ("conflict", "rollback") for preset, sex in (("play", "Female"), ("male", "Male"))}
    require(expected[build["study"]] == preset["name"] and scene["clock"] == scene["tracks"] == 0,
            "腕轨冲突预设或初始场景不符")
    markers = events(rows, "wrist_checkpoint")
    clashes = events(rows, "wrist_conflict")
    peers = events(rows, "wrist_peer")
    registrations = events(rows, "registered")
    requests = events(rows, "register_request")
    saved, loaded = events(rows, "persistence_card")
    clear = one(rows, "event", "wrist_clear")
    additions = events(rows, "batch_added")
    undos = events(rows, "batch_rollback")
    require(len(additions) == len(undos) == (4 if rollback else 0), "批量撤销数量不符")
    require(len(markers) == 10 and len(clashes) == 4 and len(peers) == 2 and
            len(requests) == len(registrations) == 3 + len(additions) and clear["tracks"] == clear["objects"] == 0 and
            markers[4]["frame"] == saved["frame"] < clear["frame"] < loaded["frame"] == markers[5]["frame"] - 5,
            "冲突次数、轨道注册次数或重载时序不符")
    require(markers[0]["actor"] == preset["key"] and
            all(markers[0][k] != markers[5][k] for k in ("actor_instance", "instance")),
            "原人物或腕部实例未重新绑定")
    if rollback:
        step = ["register_request", "registered", "batch_added", "batch_rollback", "wrist_conflict", "wrist_checkpoint"]
        cycle = ["wrist_checkpoint"] + step * 2 + ["register_request", "registered", "wrist_peer",
                                                  "wrist_checkpoint", "wrist_checkpoint"]
        order = ["register_request", "registered"] + cycle * 2
        tracked_events = set(order)
        require([row["event"] for row in rows if row["event"] in tracked_events] == order,
                "新增、回退、重试的事件顺序异常")
    targets = [markers[0]]
    for i, peer in enumerate(peers):
        targets.extend(additions[2*i:2*i+2])
        targets.append(peer)
    for i, (request, reg, target) in enumerate(zip(requests, registrations, targets, strict=True)):
        count = 1 if i == 0 else 2
        require(request["selected"] and request["guide"] == reg["guide"] == target["guide"] and
                reg["hash"] == target["hash"] and reg["tracks"] == count and
                reg["model"] == "guideObjectRot" and reg["owner"] == "Timeline" and
                reg["frame"] == request["frame"] == target["frame"], "新增轨道的绑定对象异常")

    runs = {}
    all_frames = events(rows, "wrist_frame")
    check_wrist_keys(markers[0], 8)
    for i, mode in enumerate(("original", "reloaded")):
        group = markers[5*i:5*i+5]
        first = group[0]
        peer = peers[i]
        require([x["stage"] for x in group] == ["before", "active", "muted", "peer_removed", "stopped"] and
                all(x["mode"] == mode and x["enabled"] and x["bound"] and x["same"] and x["ik"] and
                    x["owner"] == "Timeline" and x["model"] == "guideObjectRot" and x["bone"] == "cf_j_hand_L" and
                    x["keys"] == markers[0]["keys"] and x["tracks"] == 1 and x["clock"] == 0 and
                    not x["playing"] and x["duration"] == scene["duration"] and
                    distance(x["input"], [0, 0, 0]) < .001 and
                    all(x[k] == first[k] for k in ("guide", "hash", "actor", "actor_instance", "instance"))
                    for x in group), "原左腕键、实例或停止状态变化")
        offset = 1 + i * (3 if rollback else 1)
        for j, enabled in enumerate((True, False)):
            clash = clashes[2*i+j]
            if rollback:
                added, undo = additions[2*i+j], undos[2*i+j]
                reg = registrations[offset+j]
                require(added["bound"] and added["tracks"] == 2 and added["guide"] == peer["guide"] and
                        added["hash"] == peer["hash"] and reg["actor"] == first["actor"] and
                        added["frame"] == undo["frame"] == first["frame"],
                        "批量首轨注册或回退顺序不符")
                check_wrist_keys(added, 0)
                require(undo["mode"] == mode and undo["enabled"] is enabled and undo["selected"] and
                        undo["owned"] == undo["tracks"] == 1 and undo["original"] and
                        undo["clock"] == 0 and undo["duration"] == scene["duration"] and not undo["playing"] and
                        distance(undo["right_input"], [0, 0, 0]) < .001, "批量冲突后状态未复原")
            require(clash["mode"] == mode and clash["rejected"] is True and clash["enabled"] is enabled and
                    clash["guide"] == first["guide"] and clash["tracks"] == 1 and clash["frame"] == first["frame"],
                    "同目标启用轨或禁用轨未拦截")
        require(peer["mode"] == mode and peer["guide"] != first["guide"] and peer["hash"] != first["hash"] and
                peer["frame"] == first["frame"] and peer["tracks"] == 2 and peer["bone"] == "cf_j_hand_R" and
                registrations[offset + (2 if rollback else 0)]["actor"] == first["actor"], "不同目标的同模型轨道误判")
        check_wrist_keys(peer, 0)
        frames = [x for x in all_frames if x["mode"] == mode]
        times = np.array([x["clock"] for x in frames])
        require(len(frames) >= 15 and all(x["tracks"] == 1 for x in frames) and
                [x["frame"] for x in frames] == list(range(group[3]["frame"]+1, group[4]["frame"]-9)) and
                times[0] > 0 and times[-2] < 1 <= times[-1] and np.all(np.diff(times) > 0) and
                np.max(np.diff(np.r_[0., times])) < .1, "原腕轨未连续覆盖往返两段")
        u = np.maximum(0, 1 - np.abs(2 * times - 1))
        expected_rot = Rotation.from_euler("z", (8 * u * u * (3 - 2*u))[:, None], degrees=True)
        readings = {k: Rotation.from_quat([x[k] for x in frames]) for k in ("target", "bone", "right")}
        readings["input"] = guide_rotation([x["input"] for x in frames])
        errors = {}
        for key, actual in readings.items():
            delta = actual if key == "right" else expected_rot.inv() * actual
            errors[key] = float(np.degrees(delta.magnitude()).max())
        require(max(errors.values()) < .01, "左腕轨道播放偏离或右腕发生联动")
        runs[mode] = dict(frames=len(frames), max_error_deg=errors, rejected=2, peer_removed=True)
        if rollback:
            runs[mode]["rolled_back"] = 2
    require(sum(run["frames"] for run in runs.values()) == len(all_frames), "腕轨采样未归组")
    return dict(profile=build["profile"], preset=preset["name"], runs=runs, preserved=True,
                card=card_audit(events(rows, "persistence_card"), path, "已有腕轨.png"))


def audit(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    build, start = rows[:2]
    tasks = {"多人物整场景": "rebind", "切镜与光照": "scene", "贴图恢复": "material", "肩腿初值": "body", "骨点同步": "body"}
    tasks.update({"灯光掩码": "scene", "贴图跨重载": "material"})
    tasks.update({"肘部可达圆": "body", "着色器受光": "scene"})
    tasks.update({"骨长交接": "body", "遮挡面积": "scene", "队列重载": "material"})
    tasks["腕轨冲突"] = "body"
    task = tasks[build["experiment"]]
    require(build["event"] == "build" and start["event"] == "start" and rows[-1]["event"] == "complete" and
            start["assembly"] == build["assembly"] and start["pid"] == build["pid"] and
            build["task"] == start["task"] == task and all(r["session"] == start["session"] for r in rows[1:]) and
            all(a["frame"] <= b["frame"] for a, b in zip(rows[1:], rows[2:])), "会话或程序集不符")
    final = one(rows, "event", "cleanup")
    initial = one(rows, "event", "scene")
    require(final["empty"] and final["selected"] == 0 and all(initial[k] == final[k] for k in
            ("clock", "tracks", "duration", "objects", "playing")), "工作室清理失败")
    if build["experiment"] == "腕轨冲突":
        result = wrist_conflict(rows, path)
    elif build["experiment"] == "骨长交接":
        sys.path.insert(0, str(HERE.parent / "人体控制误差"))
        from 校验骨长交接 import bone_study
        protected = (build.get("study") or "").startswith(("protected-", "rescue-", "auto-", "adapt-", "bilateral-", "selective-"))
        if protected or build.get("study") in ("reload-play", "reload-male", "reload-both-play", "reload-both-male"):
            from 校验骨长交接 import reload_study
            result = reload_study(rows)
            card = "骨长与原轨.png" if protected else "非对称起姿.png"
            require(path.with_name(card).is_file(), f"缺少场景卡 {card}")
            result["card"] = card_audit(events(rows, "persistence_card"), path, card)
        else:
            result = bone_study(rows)
    elif build["experiment"] == "遮挡面积":
        sys.path.insert(0, str(HERE.parent / "相机投影"))
        from 校验遮挡 import occlusion_study
        result = occlusion_study(rows)
    elif build["experiment"] == "队列重载":
        sys.path.insert(0, str(HERE.parent / "灯光与材质"))
        from 校验队列重载 import queue_study
        result = queue_study(rows, path)
    elif build["experiment"] == "着色器受光":
        sys.path.insert(0, str(HERE.parent / "灯光与材质"))
        from 校验着色器受光 import shader_study
        result = shader_study(rows)
    elif build["experiment"] == "贴图跨重载":
        result = texture_reload(rows, path)
    elif build["experiment"] == "灯光掩码":
        result = light_mask(rows)
    elif task == "rebind":
        result = joint(rows, path)
    else:
        result = {"scene": optics, "body": pose, "material": texture_restore}[task](rows)
    return dict(session=start["session"], sha256=hashlib.sha256(data).hexdigest(), cleanup=True, **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    print(json.dumps(audit(parser.parse_args().observations), indent=2, allow_nan=False))
