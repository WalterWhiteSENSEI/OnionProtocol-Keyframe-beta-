"""跨卡核对右臂绑定、另存动作复现及失效条件。只读实机归档，写入同目录 JSON。"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "相机投影"))
from 校验镜头跟随 import tracks as camera_tracks
from 校验连续腕位 import sample, tracks
from 校验双预设 import base, digest, events, read_session, timeline, wrist
from 校验实播 import ANGLE_DEG, POSITION_U, angle, distance, require


# 对照项目实播的姿态容差，另用更紧的阈值核对同一份数据的数值复算。
FK_U, GUIDE_DEG, MATRIX = 1e-5, .001, 1e-6
NEUTRAL = base / "09 双预设混合轨"
BENT = base / "10 连续腕位/弯肘"
FOLLOW = base / "11 镜头跟随"


def arm_tracks(raw, rigs):
    if any(n.get("id") == "cameraOPos" for n in ET.fromstring(raw)):
        parsed = camera_tracks(raw, rigs)[0]
    else:
        parsed = tracks(raw, rigs)
    return [parsed[j] for j in range(4)]


def pose(curves, index, clock):
    return np.array([sample(curves[2*index+j], clock) for j in range(2)])


def joint_error(a, b):
    return max(angle(x, y) for x, y in zip(a, b, strict=True))


def validate_identity(report, raw, creation):
    objects = sorted(report["objects"], key=lambda obj: obj["dictKey"])
    rigs = events(creation, "pair_rig")
    require(len(rigs) == len(objects) == 2 and rigs[0]["key"] < rigs[1]["key"]
            and [r["key"] for r in rigs] == [o["dictKey"] for o in objects]
            and rigs[0]["paths"] == rigs[1]["paths"], "样本缺少同路径双人物")
    mapping = {}
    for n, (node, track) in enumerate(zip(ET.fromstring(raw), report["tracks"], strict=True)):
        if node.get("id") != "guideObjectRot":
            continue
        i = int(node.attrib["objectIndex"])
        path = node.attrib["guideObjectPath"]
        params = track["parameters"]
        require(i in (0, 1) and track["track"] == n and track["model"] == "guideObjectRot"
                and params["objectIndex"] == str(i) and params["guideObjectPath"] == path
                and track["treeIndex"] == objects[i]["treeIndex"], "字典位次、树序或路径不符")
        guide = rigs[i]["guides"][rigs[i]["paths"][:2].index(path)]
        require((i, path) not in mapping, "同一人物路径命中多条旋转轨")
        mapping[i, path] = (objects[i]["dictKey"], guide)
    registered = [(r["actor"], r["guide"]) for r in events(creation, "registered")]
    require(len(mapping) == 4 and sorted(mapping.values()) == sorted(registered), "Guide 未对应到原卡注册记录")
    for rig, chain, binding in zip(rigs, events(creation, "chain"), events(creation, "binding"), strict=True):
        require(binding["actor"] == rig["key"] and binding["active_fk"] == [1]
                and not binding["ik"] and binding["path"] == rig["paths"][0]
                and chain["parent"] == rig["parent"], "原卡身体 FK 或肩父级错误")
        for field, path, node in zip(("shoulder", "upper", "lower"), rig["paths"], chain["nodes"], strict=True):
            require(path.endswith("/"+node["name"]) and distance(rig[field], np.array(node["local"])[:3, 3]) < MATRIX,
                    "骨段与局部矩阵不一致")
    return rigs, [obj["treeIndex"] for obj in objects]


def binding_errors(source, live, expected, measured):
    """由已解析的场景字典键和完整骨链检验缓存。实例号只在当次会话中使用。"""
    errors = []
    if source["key"] != live["key"] or source["paths"] != live["paths"]:
        errors.append("actor_or_path")
    if any(source[k] != live[k] for k in ("session", "instance", "guides")):
        errors.append("runtime_handle")
    if any(not np.allclose(source[k], live[k], atol=MATRIX, rtol=0)
           for k in ("shoulder", "upper", "lower", "parent", "inverse")):
        errors.append("geometry")
    if joint_error(expected, measured) >= GUIDE_DEG:
        errors.append("initial_rotation")
    if distance(wrist(source, expected), live["wrist"]) >= FK_U:
        errors.append("initial_fk")
    return errors


def load(folder, label="重试"):
    fixture = folder / "原卡"
    if not fixture.exists():
        require(folder == base / "10 连续腕位/中立", "缺少本批原卡")
        fixture = NEUTRAL / "原卡"
    report = json.loads((folder / "执行回执.json").read_bytes())
    receipt, = report["embedded"]["executions"]
    if label != "重试":
        receipt = json.loads((folder / label / "执行回执.json").read_bytes())["receipt"]
    creation, rows = read_session(fixture), read_session(folder / label)
    src, dst = fixture / "pair.png", folder / label / "edited.png"
    raw, edited = timeline(src), timeline(dst)
    first, last = events(rows, "persistence_card")
    require(digest(src) == first["sha256"] == receipt["sourceSHA256"] == events(creation, "persistence_card")[0]["sha256"]
            and digest(dst) == last["sha256"] == receipt["cardSHA256"]
            and sha256(raw).hexdigest() == receipt["timelineSHA256"]
            and sha256(edited).hexdigest() == receipt["savedTimelineSHA256"]
            and receipt["session"] == rows[1]["session"], "卡片、时间轴和执行会话不匹配")
    rigs, tree = validate_identity(report, raw, creation)
    original, saved = arm_tracks(raw, rigs), arm_tracks(edited, rigs)
    live = events(rows, "pair_rig")
    original_frame, edited_frame, start, *playing = events(rows, "desktop_frame")
    require([f["stage"] for f in (original_frame, edited_frame, start)] == ["original", "edited", "start"]
            and start["clock"] == 0 and len(playing) == receipt["frames"]
            and all(r["stage"] == "playing" and r["playing"] for r in playing)
            and np.all(np.diff([r["clock"] for r in playing]) > 0), "实播帧不完整")
    reloads = events(rows, "reload_pose")
    require(len(reloads) == int(receipt.get("reloaded", False))
            and all(r["stage"] == "reloaded" and not r["playing"] and r["clock"] == edited_frame["clock"]
                    and r["frame"] > last["frame"] for r in reloads), "原生重载记录不符")
    actors = []
    for i, (rig, loaded) in enumerate(zip(rigs, live, strict=True)):
        expected = pose(original, i, 0)
        chain = events(creation, "chain")[i]
        original_angles = [node["rotation"] for node in chain["nodes"][:2]]
        require(joint_error(expected, original_angles) < GUIDE_DEG
                and all(joint_error(expected, pose(original, i, t)) < GUIDE_DEG for t in original[2*i]),
                "原卡肩肘轨与骨链局部旋转不符")
        # 09 的 pair_rig 未记录 initial，使用原卡定点的两条实测 Guide。
        measured = loaded.get("initial", original_frame["guides"][2*i:2*i+2])
        require(binding_errors(rig, loaded, expected, measured) == ["runtime_handle"]
                and loaded["instance"] != rig["instance"] and rig["guides"] == loaded["guides"]
                and np.allclose(np.array(loaded["parent"]) @ loaded["inverse"], np.eye(4), atol=MATRIX, rtol=0)
                and joint_error(expected, pose(saved, i, 0)) < GUIDE_DEG
                and joint_error(expected, start["guides"][2*i:2*i+2]) < GUIDE_DEG, "原卡重绑后骨链或起姿不一致")
        actors.append(dict(dict_key=rig["key"], object_index=i, tree_index=tree[i], guide_ids=loaded["guides"],
                           original_instance=rig["instance"], loaded_instance=loaded["instance"],
                           initial_source="pair_rig.initial" if "initial" in loaded else "desktop_frame.original.guides",
                           initial_deg=joint_error(expected, measured),
                           sign_flips=sum(int(np.dot(a, b) < 0) for a, b in zip(expected, measured, strict=True)),
                           parent_scale=np.linalg.norm(np.array(loaded["parent"])[:3, :3], axis=0).tolist()))
    evidence = dict(path=(folder / label).relative_to(base).as_posix(), source=src.relative_to(base).as_posix(),
                    source_sha256=digest(src), saved_timeline_sha256=sha256(edited).hexdigest(),
                    pid=rows[0]["pid"], session=rows[1]["session"], frames=len(playing), actors=actors)
    return dict(rigs=live, initial=original, saved=saved, playing=playing, tree=tree, reloads=reloads, evidence=evidence)


def cases():
    return {"09": load(NEUTRAL), "10 中立": load(base / "10 连续腕位/中立"),
            "10 弯肘": load(BENT), "11 跟随": load(FOLLOW), "11 固定": load(FOLLOW, "固定机位")}


def summarize(samples):
    """每行是一名人物在一次实播中的一个采样点，避免跨时钟逐帧下标配对。"""
    peak = max(samples, key=lambda entry: entry[3])
    position = np.array([s[3] for s in samples])
    result = dict(samples=len(samples), max_u=position.max(), rms_u=np.sqrt(np.mean(position**2)),
                  over_position=int(np.sum(position > POSITION_U)),
                  worst=dict(run=peak[0], key=peak[1], clock_s=peak[2]))
    if samples[0][4] is not None:
        angles = np.array([s[4] for s in samples])
        result.update(max_deg=angles.max(), over_rotation=int(np.sum(angles > ANGLE_DEG)),
                      position_pass_rotation_fail=int(np.sum((position <= POSITION_U) & (angles > ANGLE_DEG))),
                      position_and_rotation_pass=int(np.sum((position <= POSITION_U) & (angles <= ANGLE_DEG))))
    return result


def compare_runs(runs):
    results = {}
    for label, run in runs.items():
        neutral = label in ("09", "10 中立")
        other_start = runs["10 弯肘" if neutral else "10 中立"]
        for i, rig in enumerate(run["rigs"]):
            peer_index = run["tree"].index(i)
            require(peer_index != i, "样本要求树序与字典位次不同")
            peer = run["rigs"][peer_index]
            q0 = pose(run["initial"], i, 0)
            old_q0 = pose(other_start["initial"], i, 0)
            # 控制变量，先只换肩父级，再把错误预测在 0 秒平移对齐，留下父级线性部分带来的误差。
            wrong_parent = rig | dict(parent=peer["parent"], inverse=peer["inverse"])
            offset = np.subtract(rig["wrist"], wrist(wrong_parent, q0))
            for row in run["playing"] + run["reloads"]:
                t = row["clock"]
                guides = row["guides"][2*i:2*i+2]
                measured = row["wrists"][i]
                q = pose(run["saved"], i, t)

                def record(name, point, angles=None):
                    error = joint_error(angles, guides) if angles is not None else None
                    results.setdefault(name, []).append((label, rig["key"], t, distance(point, measured), error))

                if row["event"] == "reload_pose":
                    record("native_reload", wrist(rig, q), q)
                    continue
                record("observed_guide_fk", wrist(rig, guides))
                record("saved_timeline_fk", wrist(rig, q), q)
                wrong = pose(run["saved"], peer_index, t)
                record("tree_as_dictionary", wrist(rig, wrong), wrong)
                displaced = wrist(wrong_parent, guides)
                record("peer_parent", displaced)
                record("peer_parent_after_origin_alignment", displaced+offset)
                delta = Rotation.from_quat(guides)*Rotation.from_quat(q0).inv()
                stale = (delta*Rotation.from_quat(old_q0)).as_quat()
                record("stale_initial_pose", wrist(rig, stale), stale)
                if label == "10 中立":
                    previous = pose(runs["09"]["saved"], i, t)
                    record("stale_09_motion_on_10", wrist(rig, previous), previous)
                if label in ("11 跟随", "11 固定"):
                    previous = pose(runs["10 弯肘"]["saved"], i, t)
                    record("rebound_10_motion_on_11", wrist(rig, previous), previous)

    metrics = {k: summarize(v) for k, v in results.items()}
    for key in ("observed_guide_fk", "saved_timeline_fk", "native_reload", "rebound_10_motion_on_11"):
        require(metrics[key]["max_u"] < FK_U and metrics[key].get("max_deg", 0) < GUIDE_DEG,
                f"{key} 复算偏差异常")
    for key in ("tree_as_dictionary", "peer_parent", "peer_parent_after_origin_alignment",
                "stale_initial_pose", "stale_09_motion_on_10"):
        require(metrics[key]["over_position"] > 0, f"{key} 未形成有效对照")
    return metrics


def controls(runs):
    neutral, bent = runs["10 中立"], runs["10 弯肘"]
    require(runs["09"]["evidence"]["source_sha256"] == neutral["evidence"]["source_sha256"]
            and runs["09"]["initial"] == neutral["initial"] and runs["09"]["saved"] != neutral["saved"],
            "同原卡不同动作的对照条件不成立")
    require(bent["evidence"]["source_sha256"] != runs["11 跟随"]["evidence"]["source_sha256"]
            and bent["saved"] == runs["11 跟随"]["saved"] == runs["11 固定"]["saved"],
            "跨卡复用动作的四条肩肘轨不相同")
    checks = []
    for i, live in enumerate(bent["rigs"]):
        peer = bent["rigs"][1-i]
        other = neutral["rigs"][i]
        q = pose(bent["initial"], i, 0)
        old = pose(neutral["initial"], i, 0)
        measured = np.array(live["initial"])
        parent = live | dict(parent=peer["parent"], inverse=peer["inverse"])
        checks.append(dict(key=live["key"], correct=binding_errors(live, live, q, measured),
                           opposite_sign=binding_errors(live, live, q, -measured),
                           other_person=binding_errors(peer, live, pose(bent["initial"], 1-i, 0), measured),
                           cached_handle=binding_errors(runs["11 跟随"]["rigs"][i], live, q, measured),
                           wrong_parent=binding_errors(parent, live, q, measured),
                           wrong_pose=binding_errors(live, live, old, measured),
                           neutral_to_bent_deg=joint_error(old, q),
                           neutral_to_bent_u=distance(other["wrist"], live["wrist"])))
        test = checks[-1]
        require(not test["correct"] and not test["opposite_sign"] and "actor_or_path" in test["other_person"]
                and test["cached_handle"] == ["runtime_handle"] and "geometry" in test["wrong_parent"]
                and "initial_rotation" in test["wrong_pose"], "绑定失效判据未区分对照组")
    return checks


def audit():
    runs = cases()
    checks = controls(runs)
    metrics = compare_runs(runs)
    evidence = {label: run["evidence"] for label, run in runs.items()}
    handles = [r for run in runs.values() for r in run["rigs"]]
    return dict(
        scope="双默认预设、右肩肘和右腕。各帧使用本次时钟，09 原卡由 10 中立复用。仅按日志和卡片离线复算。",
        limits=dict(position_u=POSITION_U, rotation_deg=ANGLE_DEG, same_data_fk_u=FK_U,
                    same_data_rotation_deg=GUIDE_DEG, geometry_abs=MATRIX),
        binding_rules=[
            "Timeline objectIndex 按场景对象字典键升序解析，再核对 treeIndex 与完整路径。人物内该路径应唯一。",
            "会话、实例或 Guide 改变后重新解析运行时句柄。跨卡复用动作前重新核对骨段、肩父级、初始旋转和腕位 FK。",
            "初始旋转用四元数相对角差，接受 q 与 -q。每条轨的动画缓存要核对时刻、键值和曲线，原卡摘要只能定位输入。",
        ],
        paths=runs["09"]["rigs"][0]["paths"],
        loaded_instances=len({r["instance"] for r in handles}),
        distinct_guide_triplets=len({tuple(r["guides"]) for r in handles}),
        runs=evidence, binding_controls=checks,
        observed={k: metrics[k] for k in ("observed_guide_fk", "saved_timeline_fk", "native_reload")},
        cross_card=dict(description="10 弯肘与 11 的四条另存轨逐键相同，取 11 的实播时钟和骨链，用 10 弯肘的轨迹复算。",
                        rebound_10_motion_on_11=metrics["rebound_10_motion_on_11"]),
        counterfactual=dict(
            description="以下均为离线反事实，误差对照同帧实测世界腕位。角差取肩肘较大值，样本数按人物帧计。",
            tree_as_dictionary=dict(method="把 XML objectIndex 当成树序，将该位置的旋转轨作用于当前人物。",
                                    **metrics["tree_as_dictionary"]),
            peer_parent=metrics["peer_parent"],
            peer_parent_after_origin_alignment=dict(
                method="沿用实测 Guide，换用另一人物肩父级，再加常量平移使起始腕位对齐。",
                **metrics["peer_parent_after_origin_alignment"]),
            stale_initial_pose=dict(method="按关节以 q(t)·q(0)⁻¹ 左乘同人物另一原卡的起姿，中立和弯肘互换。",
                                    **metrics["stale_initial_pose"]),
            stale_09_motion_on_10=dict(method="09 与 10 中立原卡相同，按 10 中立时钟复播 09 已另存的旧肩肘轨。",
                                       **metrics["stale_09_motion_on_10"])))


if __name__ == "__main__":
    report = audit()
    output = HERE / "跨人物绑定.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(output)
