"""复算双臂 FK → CopyBone → IK → FK 交接，分别检查插件写入、控制目标和实测骨点。"""
import numpy as np
from scipy.spatial.transform import Rotation

from 校验实播 import ANGLE_DEG, POSITION_U, angle, distance, guide_rotation, interpolator, one, require


ARMS = [f"cf_j_{part}_{side}" for side in ("R", "L") for part in ("arm00", "forearm01", "hand")]
SPARSE_WAITS = (1, 15, 45, 90)
DENSE_WAITS = (*range(1, 16), 45, 90)
PLUGINS = ("KKABMX.Core", "com.deathweasel.bepinex.fkik", "orange.spork.advikplugin")
FILES = ("KKABMX.dll", "KK_FKIK.dll", "KK_AdvIKPlugin.dll")
PROFILES = ("精简", "ABMX", "ABMX与FKIK", "骨骼插件与Az")


def arm_geometry(joints):
    shoulder, elbow, wrist = [np.asarray(j["world"]["p"]) for j in joints]
    upper, lower = elbow - shoulder, wrist - elbow
    bend = np.arctan2(np.linalg.norm(np.cross(upper, lower)), upper @ lower)
    return dict(upper_u=distance(shoulder, elbow), lower_u=distance(elbow, wrist),
                span_u=distance(shoulder, wrist), bend_deg=float(np.degrees(bend)))


def gap(reference, actual, source="world", target="world"):
    pairs = [(first[source], last[target]) for first, last in zip(reference, actual, strict=True)]
    return dict(position_u=[distance(a["p"], b["p"]) for a, b in pairs],
                angle_deg=[angle(a["q"], b["q"]) for a, b in pairs])


SHOULDER_GROUPS = {"full": 31, "arms": 24, "arms_body": 25, "arms_legs": 30, "feedback": 31}


BEND_GROUPS = {"both_z": 30, "left_y": 30, "right_y": 30}
OBLIQUE = {f"oblique_{a}": a for a in (0, .25, .75, 30, -30, 135)}
BOUNDARY = {0: (0,), 1: (.35, .49, .5, .51, .56, 135), 60: (.35, .41, .415, .42, .47, -30)}
DIRECTIONS = {**OBLIQUE, **{f"oblique_{a}": a for angles in BOUNDARY.values() for a in angles}}
MIRRORED = {**BEND_GROUPS, **dict.fromkeys(DIRECTIONS, 30)}
RELOAD_POLICIES = ("asymmetric", "edge", "reverse", "retry")
RELOAD_BOTH = ("asymmetric", "edge", "edge_left", "reverse", "retry")
PROTECTED_POLICIES = ("asymmetric", "edge", "edge_left", "fine", "fine_left", "retry")
RESCUE_POLICIES = ("edge_left", "hint_left")
AUTO_ANGLES = {"auto_pass": .47, "auto_pos_left": .5, "auto_neg_left": -.52, "auto_pos": .55,
               "auto_neg": -.49, "auto_drop_left": .5, "auto_retry_left": .5}
ADAPT_ANGLES = {**AUTO_ANGLES, "auto_outer_left": -.535, "auto_outer": -.50}
BILATERAL_ANGLES = {
    "auto_pair_pass": (.47, -.52), "auto_pair_pp": (.55, .50), "auto_pair_pn": (.55, -.535),
    "auto_pair_np": (-.50, .50), "auto_pair_nn": (-.50, -.535),
    "auto_pair_drop_left": (.55, .50), "auto_pair_retry": (.55, .50),
    "auto_pair_drop_right": (-.50, -.535), "auto_pair_retry_nn": (-.50, -.535),
}
SELECTIVE_ANGLES = {
    "auto_pair_pass": BILATERAL_ANGLES["auto_pair_pass"],
    "auto_only_rp": (.55, -.52), "auto_only_rn": (-.50, -.52),
    "auto_only_lp": (.47, .50), "auto_only_ln": (.47, -.535),
}
PAIR_ANGLES = {**BILATERAL_ANGLES, **SELECTIVE_ANGLES}
FEEDBACK_POLICIES = ADAPT_ANGLES.keys() | PAIR_ANGLES.keys()
TRACK_POLICIES = {"protected": PROTECTED_POLICIES, "rescue": RESCUE_POLICIES,
                  "auto": tuple(AUTO_ANGLES), "adapt": tuple(ADAPT_ANGLES), "bilateral": tuple(BILATERAL_ANGLES),
                  "selective": tuple(SELECTIVE_ANGLES)}
RELOAD_ANGLES = {"edge": .5, "edge_left": .5, "fine": .47, "fine_left": .47, "hint_left": .5, **ADAPT_ANGLES}
RELOAD_GROUPS = dict.fromkeys((*RELOAD_BOTH, *RELOAD_ANGLES, *PAIR_ANGLES), 30)
ANGLE_GROUPS = {**MIRRORED, **RELOAD_GROUPS}


def check_bindings(poses, shoulders):
    first = poses[0]
    keys = ("bone", "path", "instance", "fk_key", "ik_key")
    joints = first["joints"]
    require([j["bone"] for j in joints] == ARMS and all(j["path"].endswith("/" + j["bone"]) for j in joints)
            and all(len({j[k] for j in joints}) == 6 for k in keys), "双臂骨点或控制器绑定重复")
    for row in poses:
        require(row["actor"] == first["actor"] and row["height"] == first["height"] and
                all(old[k] == new[k] for old, new in zip(joints, row["joints"], strict=True) for k in keys),
                "人物、身高或控制器实例变化")
        ik = row["stage"] in ("ik", "preplay", "play")
        require(row["ik"] == row["solver"] == ik and row["fk"] == row["fk_component"] == (not ik)
                and ((shoulders or all(row["active_ik"])) if ik else row["active_fk"] == [1]), "身体运动学模式错误")
        for joint in row["joints"]:
            for field in ("world", "solver", "guide"):
                value = joint[field]
                require(len(value["p"]) == 3 and np.isfinite(value["p"]).all() and
                        len(value["q"]) == 4 and abs(np.linalg.norm(value["q"]) - 1) < 1e-5,
                        "位置或四元数不完整")


def modifier(rows, plugin, before, reset, ready):
    records = [r for r in rows if r["event"] == "bone_modifier"]
    if plugin["controller"] is None:
        require(len(records) == 1 and records[0]["stage"] == "missing" and records[0]["bone"] == ARMS[4],
                "缺少插件缺失记录")
        return dict(status="missing")
    modes = ["short", "long"] if ready else ["long"]
    require(len(records) == 2 * len(modes), "骨长修改或撤销次数错误")
    results = {}
    for index, mode in enumerate(modes):
        applied, removed = records[2 * index:2 * index + 2]
        following = before["long"] if mode == "short" else reset
        results[mode] = check_modifier(plugin, before, mode, applied, removed, following)
    return results if ready else results["long"]


def check_modifier(plugin, before, mode, applied, removed, following):
    base = before["default"]["joints"]
    changed = before[mode]["joints"]
    ratio = .9 if mode == "short" else 1.1
    require(plugin["registered"] and plugin["assembly"].startswith("KKABMX,") and
            applied["stage"] == "applied" and applied["location"] == "BodyTop" and
            applied["bone"] == removed["bone"] == ARMS[4] and
            applied["instance"] == removed["instance"] == base[4]["instance"] and
            applied["registered"] and applied["original"] == 1 and
            abs(applied["requested"] - ratio) < 1e-6 and applied["requested"] == applied["readback"],
            "骨长修改对象或插件读回不符")
    require(applied["frame"] == before[mode]["frame"] < removed["frame"] < following["frame"] and
            removed["stage"] == "removed" and not removed["registered"] and
            distance(base[4]["local_pos"], applied["baseline"]) < 1e-6 and
            distance(changed[4]["local_pos"], applied["actual"]) < 1e-6 and
            distance(removed["actual"], applied["baseline"]) < 1e-6, "骨长修改或撤销时序错误")
    local = np.array(applied["baseline"])
    actual = np.array(applied["actual"])
    left = arm_geometry(changed[3:])["upper_u"] / arm_geometry(base[3:])["upper_u"]
    right = arm_geometry(changed[:3])["upper_u"] / arm_geometry(base[:3])["upper_u"]
    residual = distance(local * applied["readback"], actual)
    return dict(status="applied" if residual < 1e-6 else "readback_only", requested=applied["requested"],
                readback=applied["readback"], local_ratio=float(np.linalg.norm(actual) / np.linalg.norm(local)),
                local_error_u=residual, upper_ratio=left, right_upper_ratio=right, removed=True)


def segment_rotation(fk, ik, index):
    """以 FK 世界近端→远端为正轴，先扭转再摆动。独立核对实测骨段方向。"""
    def direction(joints):
        start, end = joints[index:index + 2]
        vector = np.asarray(end["world"]["p"]) - start["world"]["p"]
        length = np.linalg.norm(vector)
        require(length > 1e-8, "骨段过短，无法确定扭转轴")
        return vector / length

    axis = direction(fk)
    initial = Rotation.from_quat(fk[index]["world"]["q"])
    final = Rotation.from_quat(ik[index]["world"]["q"])
    delta = final * initial.inv()
    q = delta.as_quat()
    # 将相对旋转的四元数向量部投影到原骨段轴，统一到最短有符号角。
    if q[3] < 0:
        q = -q
    axial = q[:3] @ axis
    require(np.hypot(axial, q[3]) > 1e-8, "骨段反向，扭转分解不唯一")
    twist_rad = 2 * np.arctan2(axial, q[3])
    twist = Rotation.from_rotvec(axis * twist_rad)
    # 按方向变化独立构造最短摆动，避免用分解的逆运算自证重建。
    rotated = delta.apply(axis)
    swing = Rotation.from_quat(np.r_[np.cross(axis, rotated), 1 + axis @ rotated])
    error = angle((swing * twist * initial).as_quat(), final.as_quat())
    require(error < 1e-6, "摆动与扭转重建失败")
    measured = direction(ik)
    discrepancy = np.arctan2(np.linalg.norm(np.cross(rotated, measured)), rotated @ measured)
    return dict(axis_fk_world=axis.tolist(), twist_deg=float(np.degrees(twist_rad)),
                swing_deg=float(np.degrees(swing.magnitude())), reconstruction_error_deg=error,
                measured_axis_error_deg=float(np.degrees(discrepancy)))


def settling(geometry, samples, joints):
    """只报告前 15 帧内首次满足条件且后续所有采样均保持的时刻。"""
    def first_sustained(flags):
        for i, wait in enumerate(DENSE_WAITS[:15]):
            if all(flags[i:]):
                return wait
        return None

    settled, exact, reached = [], [], []
    for sample, pose in zip(samples, joints, strict=True):
        sample["elbow_world"] = pose[1]["world"]["p"]
        sample["wrist_world"] = pose[2]["world"]["p"]
        change = gap(joints[-1], pose)
        sample["vs_90"] = change
        length_error = abs(sample["geometry"]["upper_u"] - geometry["upper_u"])
        sample["upper_error_u"] = length_error
        settled.append(max(change["position_u"]) <= POSITION_U and max(change["angle_deg"]) <= ANGLE_DEG
                       and abs(sample["geometry"]["upper_u"] - samples[-1]["geometry"]["upper_u"]) <= POSITION_U)
        exact.append(all(a["world"] == b["world"] for a, b in zip(pose, joints[-1], strict=True)))
        reached.append(length_error <= POSITION_U and all(sample["position_met"][1:]) and sample["wrist_rotation_met"])
    return dict(position_u=POSITION_U, angle_deg=ANGLE_DEG, reference_wait=90,
                stable_wait=first_sustained(settled), exact_world_wait=first_sustained(exact),
                length_elbow_wrist_met_wait=first_sustained(reached))


def arm_case(group, side, dense):
    fk, copied, *samples, returned = [row["joints"][side] for row in group]
    geometry = arm_geometry(fk)
    require(gap(fk, copied)["position_u"] == [0] * 3, "复制目标时 FK 骨点变化")
    result = []
    for row, joints in zip(group[2:-1], samples, strict=True):
        delta = gap(fk, joints)
        delta["upper"] = segment_rotation(fk, joints, 0)
        delta["lower"] = segment_rotation(fk, joints, 1)
        solver = gap(joints, joints, "solver", "world")
        result.append(dict(wait=row["wait"], frame=row["frame"], geometry=arm_geometry(joints),
                           fk_delta=delta, guide_solver=gap(joints, joints, "guide", "solver"),
                           copy_target_drift=gap(copied, joints, "solver", "solver"), solver_to_bone=solver,
                           position_met=[v <= POSITION_U for v in solver["position_u"]],
                           wrist_rotation_met=solver["angle_deg"][2] <= ANGLE_DEG))
    arm = dict(fk=geometry, copy=gap(fk, copied, "world", "solver"), samples=result, returned=gap(fk, returned))
    if dense:
        arm["settling"] = settling(geometry, result, samples)
    return arm


def check_pose(reference, bend, policy, fk, *others):
    expected = np.array([j["input"] for j in reference["joints"]], dtype=float)
    if policy == "reload_base":
        left = fk["left_bend_deg"]
        expected[[0, 1, 3, 4], 1] += [6., -12., -.5 * left, left]
        if "raised_wrist" in fk:
            expected[[0, 3], 2] += [15., -10.]
    elif policy in RELOAD_ANGLES or policy in PAIR_ANGLES:
        if policy in PAIR_ANGLES:
            changes = zip((0, 3), PAIR_ANGLES[policy], strict=True)
        else:
            changes = [(3 if policy.endswith("_left") else 0, RELOAD_ANGLES[policy])]
        for shoulder, degrees in changes:
            radians = np.deg2rad(degrees)
            direction = np.array([0., np.cos(radians), np.sin(radians)])
            delta = (direction - [0., reference["left_bend_deg"], 0.] if shoulder == 3
                     else [0., 12., 0.] - direction)
            expected[shoulder] -= .5 * delta
            expected[shoulder + 1] += delta
    elif policy == "reverse":
        expected[[3, 4], 1] += [42., -84.]
    elif policy not in RELOAD_GROUPS:
        if policy in DIRECTIONS:
            radians = np.deg2rad(DIRECTIONS[policy])
            delta = bend * np.array([0., np.cos(radians), np.sin(radians)])
        elif policy in ("left_y", "right_y"):
            delta = np.array([0., bend if policy == "left_y" else -bend, 0.])
        else:
            delta = np.array([0., 0., bend])
        expected[3] -= .5 * delta
        expected[4] += delta
        if policy in MIRRORED:
            expected[0] += .5 * delta
            expected[1] -= delta
    for state in (fk, *others):
        inputs = np.array([j["input"] for j in state["joints"]])
        require(np.max(np.abs((inputs - expected + 180) % 360 - 180)) < .001, "肩肘 FK 写入或返回值变化")
    local_errors = [angle(q, j["local_q"]) for q, j in
                    zip(guide_rotation(expected).as_quat(), fk["joints"], strict=True)]
    if policy in DIRECTIONS or policy in RELOAD_GROUPS or policy == "reload_base":
        require(max(local_errors) < .001, "起姿的实际局部旋转与 FK 输入不符")
    return local_errors


def handoff(group, reference, mode, bend, phases, dense, policy=None):
    require([(p["stage"], p["wait"]) for p in group] == phases and
            all(p["mode"] == mode and p["bend"] == bend for p in group), "交接顺序错误")
    fk, copy, *ik, returned = group
    elapsed = [p["wait"] for p in ik] if ik[0]["stage"] == "ik" else range(1, len(ik) + 1)
    require(copy["frame"] == fk["frame"] and all(p["frame"] == fk["frame"] + i for i, p in zip(elapsed, ik, strict=True))
            and returned["frame"] == ik[-1]["frame"] + returned["wait"], "交接采样帧错误")
    local_errors = check_pose(reference, bend, policy, fk, copy, returned)
    return dict(mode=mode, bend_deg=bend, fk_local_error_deg=local_errors,
                left=arm_case(group, slice(3, 6), dense), right=arm_case(group, slice(0, 3), dense))


def ready_sample(case, index, gate=None):
    passed = True
    for side in ("left", "right"):
        arm = case[side]
        sample = arm["samples"][index]
        upper = abs(sample["geometry"]["upper_u"] - arm["fk"]["upper_u"])
        lower = abs(sample["geometry"]["lower_u"] - arm["fk"]["lower_u"])
        solver = sample["solver_to_bone"]
        errors = [upper, lower, *solver["position_u"][1:], solver["angle_deg"][2]]
        if gate is not None:
            require(len(gate[side]) == 5 and np.allclose(errors, gate[side], rtol=0, atol=[1e-6]*4 + [1e-4]),
                    "实机双臂误差与独立复算不一致")
        sample["upper_error_u"] = upper
        sample["lower_error_u"] = lower
        sample["ready"] = max(errors[:4]) <= POSITION_U and errors[4] <= ANGLE_DEG
        passed = passed and sample["ready"]
    return passed


def verify_ready(rows, poses, cases):
    clock = one(rows, "event", "scene")["clock"]
    gates = [r for r in rows if r["event"] == "bone_gate"]
    decisions = [r for r in rows if r["event"] == "bone_ready"]
    require(len(gates) == len(cases) * len(DENSE_WAITS) and len(decisions) == len(cases), "就绪记录数量错误")
    require(all(not r["playing"] and r["clock"] == clock for r in poses + gates + decisions), "交接期间时间轴前进")
    samples = iter(gates)
    for case, decision in zip(cases, decisions, strict=True):
        first, rebounds = None, []
        for index, wait in enumerate(DENSE_WAITS):
            gate = next(samples)
            frame = case["left"]["samples"][index]["frame"]
            require((gate["mode"], gate["bend"], gate["wait"], gate["frame"]) ==
                    (case["mode"], case["bend_deg"], wait, frame), "实机判定采样与骨点不同步")
            passed = ready_sample(case, index, gate)
            if passed and first is None and wait <= 15:
                first = wait
            if not passed and first is not None:
                rebounds.append(wait)
            require(gate["passed"] == passed and gate["first_wait"] == first, "逐帧就绪判定不符")
        summary = dict(first_wait=first, timeout=first is None, rebounds=rebounds,
                       passed=first is not None and not rebounds, clock=clock, playing=False)
        require((decision["mode"], decision["bend"], decision["frame"]) ==
                (case["mode"], case["bend_deg"], frame) and
                all(decision[k] == value for k, value in summary.items()), "就绪、超时或反跳统计不符")
        case["readiness"] = summary


def check_parent_poses(poses):
    for index in (0, 3):
        first = poses[0]["joints"][index]["parent"]
        for pose in poses:
            joint = pose["joints"][index]
            parent = joint["parent"]
            matrix = np.asarray(parent["matrix"])
            require(parent["instance"] == first["instance"] and
                    parent["path"] == first["path"] == joint["path"].rsplit("/", 1)[0] and
                    matrix.shape == (4, 4) and np.isfinite(matrix).all() and
                    distance(matrix[:3, 3], parent["world"]["p"]) < 1e-6 and
                    distance(matrix[:3] @ np.r_[joint["local_pos"], 1], joint["world"]["p"]) < 1e-5,
                    "肩父节点绑定或位置重建错误")
            world = Rotation.from_quat(parent["world"]["q"]) * Rotation.from_quat(joint["local_q"])
            require(angle(world.as_quat(), joint["world"]["q"]) < .001, "肩父旋转重建错误")


def shoulder_change(before, after):
    """以 FK 局部位置为基点，分解父级平移、线性部分及局部位移。"""
    a, b = before["parent"], after["parent"]
    first, last = np.asarray(a["matrix"]), np.asarray(b["matrix"])
    origin = last[:3, 3] - first[:3, 3]
    linear = (last[:3, :3] - first[:3, :3]) @ before["local_pos"]
    local = last[:3, :3] @ np.subtract(after["local_pos"], before["local_pos"])
    observed = np.subtract(after["world"]["p"], before["world"]["p"])
    error = distance(origin + linear + local, observed)
    require(error < 1e-5, "肩位置变化重建失败")
    return dict(parent_translation_u=float(np.linalg.norm(origin)), parent_linear_u=float(np.linalg.norm(linear)),
                local_displacement_u=float(np.linalg.norm(local)), residual_u=error,
                parent_angle_deg=angle(a["world"]["q"], b["world"]["q"]),
                local_angle_deg=angle(before["local_q"], after["local_q"]))


def support_change(fk, pose):
    reference, actual = fk["support"], pose["support"]
    names = ["cf_j_hips", *[f"cf_j_{part}_{side}" for side in ("L", "R")
                            for part in ("thigh00", "leg01", "leg03")]]
    require(len(reference) == len(names) and {j["bone"] for j in reference} == set(names)
            and all((j["bone"], j["instance"]) == (k["bone"], k["instance"])
                    for j, k in zip(reference, actual, strict=True)), "下肢或骨盆绑定变化")
    delta = gap(reference, actual)
    require(np.isfinite(delta["position_u"] + delta["angle_deg"]).all(), "下肢或骨盆数据无效")
    return dict(max_position_u=max(delta["position_u"]), max_angle_deg=max(delta["angle_deg"]))


def check_support_return(fk, returned):
    change = support_change(fk, returned)
    require(change["max_position_u"] <= POSITION_U and change["max_angle_deg"] <= ANGLE_DEG,
            "骨盆或下肢未恢复")
    return change


def check_adjustment(events, policy, samples, fk, copied, returned, adjustment):
    records = [r for r in events if r["event"] == "shoulder_adjust"]
    require(len(records) == (2 if adjustment is not None else 0), "肩目标调整记录数量异常")
    for index in (0, 3):
        original = copied["joints"][index]
        target = original["guide"]["p"]
        for i, pose in enumerate(samples):
            joint = pose["joints"][index]
            require(distance(target, joint["guide"]["p"]) < 1e-6 and
                    distance(target, joint["solver"]["p"]) < 1e-6, "肩目标与预期不符")
            if i == adjustment:
                record = one(records, "bone", joint["bone"])
                error = np.subtract(fk["joints"][index]["world"]["p"], joint["world"]["p"])
                target = np.add(target, error * (.004 / max(.004, np.linalg.norm(error))))
                require(policy == "feedback" and record["key"] == joint["ik_key"] and
                        record["frame"] == pose["frame"] and distance(error, record["error"]) < 1e-6 and
                        distance(target, record["goal"]) < 1e-6 and
                        distance(record["input"], samples[i + 1]["joints"][index]["raw_pos"]) < 1e-6,
                        "肩目标反馈与实测偏差不符")
        require(returned["joints"][index]["raw_pos"] == original["raw_pos"], "肩输入未还原")


def wrist_track(track, registration, copied, wrist):
    hand = copied["joints"][wrist]
    require(registration["frame"] == track["frame"] == copied["frame"] and
            registration["actor"] == copied["actor"] and registration["owner"] == "Timeline" and
            registration["model"] == "guideObjectRot" and registration["tracks"] == copied["tracks"] + 1 and
            registration["guide"] == track["guide"] == hand["ik_key"] and registration["hash"] == track["hash"],
            "腕部 IK 旋转轨绑定错误")
    angles = np.asarray(hand["raw_rot"])
    return interpolator(track, [0, .5], [angles, angles + [0, 0, 6]])


def elbow_geometry(fk, index):
    shoulder, point, wrist = [np.asarray(j["world"]["p"], dtype=float) for j in fk["joints"][index:index + 3]]
    axis = wrist - shoulder
    require(np.linalg.norm(axis) > 1e-8, "肩腕轴退化")
    return shoulder, point, axis / np.linalg.norm(axis)


def auto_goal(fk, pose, index):
    shoulder, point, axis = elbow_geometry(fk, index)
    reference = Rotation.from_quat(fk["joints"][index]["world"]["q"])
    current = Rotation.from_quat(pose["joints"][index]["world"]["q"])
    q = (reference * current.inv()).as_quat()
    if q[3] < 0:
        q = -q
    twist = float(np.degrees(2 * np.arctan2(q[:3] @ axis, q[3])))
    degrees = float(np.sign(twist) * min(.2, max(0., abs(twist) - .4)))
    if degrees == 0:
        return None
    goal = shoulder + Rotation.from_rotvec(axis * np.deg2rad(degrees)).apply(point - shoulder)
    return index, point, axis, twist, degrees, goal


def check_auto_hint(events, group, gates, policy, trigger, gate_angles, wrist):
    fk, copied, *samples, _ = group
    records = [r for r in events if r["event"] == "auto_hint"]
    bilateral = policy in PAIR_ANGLES
    expected = []
    if trigger is not None:
        angles = gate_angles[trigger]
        if bilateral:
            indices = [j for j in (0, 3) if max(angles[j:j + 2]) > ANGLE_DEG]
        else:
            indices = [0 if max(angles[:2]) > max(angles[3:5]) else 3]
        for index in indices:
            correction = auto_goal(fk, samples[trigger], index)
            if correction is not None:
                expected.append(correction)
    require(len(records) == len(expected), "自动调肘未在首次越界时触发或发生重复调整")
    result = dict(attempted=bool(records), dropped=False, peak_last_deg=max(gate_angles[-1]))
    adjustments, corrections = [], []
    for record, correction in zip(records, expected, strict=True):
        index, point, axis, twist, degrees, goal = correction
        elbow = index + 1
        gate = gates[trigger]
        dropped = ((index == 3 and policy in ("auto_drop_left", "auto_pair_drop_left")) or
                   (index == 0 and policy == "auto_pair_drop_right"))
        require((record["mode"], record["policy"], record["frame"], record["wait"]) ==
                (fk["mode"], policy, gate["frame"], trigger + 1) and
                events.index(samples[trigger]) < events.index(gate) < events.index(record) and
                record["index"] == index and record["key"] == fk["joints"][elbow]["ik_key"] and
                record["dropped"] is dropped and trigger + 1 < len(gates), "自动调肘时序、对象或丢写标志不符")
        error = distance(goal, record["goal"])
        require(distance(axis, record["axis"]) < 1e-6 and abs(twist - record["twist"]) < 1e-4 and
                abs(degrees - record["degrees"]) < 1e-4 and error < 2e-7, "自动调肘扭转量或目标位置不符")
        if dropped:
            require(record["input"] == copied["joints"][elbow]["raw_pos"], "丢写组的肘输入被修改")
            result["dropped"] = True
        else:
            adjustments.append((elbow, record["input"], goal))
        item = dict(index=index, side="right" if index == 0 else "left", dropped=dropped,
                    twist_deg=twist, degrees=degrees, shift_u=distance(goal, point), goal_error_u=error)
        if bilateral:
            arm_peaks = [max(a[index:index + 3]) for a in gate_angles]
            item.update(peak_before_deg=arm_peaks[trigger], peak_after_deg=arm_peaks[trigger + 1],
                        peak_last_deg=arm_peaks[-1])
        corrections.append(item)
    if records:
        result.update(wait=trigger + 1, peak_before_deg=max(gate_angles[trigger]),
                      peak_after_deg=max(gate_angles[trigger + 1]))
    # 当帧预检之后才写入，下一帧起验证实际目标，腕轨仅可改动所选手腕旋转。
    drift = {1: 0., 4: 0.}
    inputs = [j["raw_pos"] for j in copied["joints"]]
    targets = [j["world"]["p"] for j in fk["joints"]]
    for i, pose in enumerate([copied, *samples], start=-1):
        if trigger is not None and i == trigger + 1:
            for elbow, raw, goal in adjustments:
                inputs[elbow] = raw
                targets[elbow] = goal
        for j, (original, actual) in enumerate(zip(copied["joints"], pose["joints"], strict=True)):
            require(actual["raw_pos"] == inputs[j] and
                    ((j == wrist and pose["stage"] == "play") or actual["raw_rot"] == original["raw_rot"]),
                    "自动调肘前后出现意外 IK 输入")
            if j in (1, 4):
                drift[j] = max(drift[j], distance(targets[j], actual["guide"]["p"]),
                               distance(targets[j], actual["solver"]["p"]))
    require(max(drift.values()) < 2e-7, "自动调肘后的 guide 或求解器目标与预期不符")
    result["max_target_error_u"] = max(drift.values())
    if bilateral:
        for item in corrections:
            item["max_target_error_u"] = drift[item["index"] + 1]
        result["corrections"] = corrections
    elif corrections:
        result.update(corrections[0])
    return result


def check_isolation(case, group, gate_angles, wrist_side):
    """以预检写入前的同一帧为参照，核对未调肘的手臂。"""
    _, copied, *samples, returned = group
    feedback = case["feedback"]
    changed = {item["index"] for item in feedback["corrections"]}
    start = feedback.get("wait", len(gate_angles)) - 1
    result = {}
    for side, index in (("right", 0), ("left", 3)):
        if index in changed:
            continue
        elbow = copied["joints"][index + 1]
        controls = [pose["joints"][index + 1] for pose in (*samples, returned)]
        input_u = max(distance(elbow["raw_pos"], j["raw_pos"]) for j in controls)
        input_deg = max(distance(elbow["raw_rot"], j["raw_rot"]) for j in controls)
        guide = max(distance(elbow["guide"]["p"], j["guide"]["p"]) for j in controls)
        solver = max(distance(elbow["solver"]["p"], j["solver"]["p"]) for j in controls)
        require(input_u == input_deg == 0 and max(guide, solver) < 2e-7,
                "未调肘一侧的 IK 输入或目标发生变化")
        arm = slice(index, index + 3)
        reference = samples[start]["joints"][arm]
        position, rotation, wrist = 0., 0., 0.
        for i, pose in enumerate(samples[start + 1:], start=start + 1):
            delta = gap(reference, pose["joints"][arm])
            position = max(position, *delta["position_u"])
            if side == wrist_side and pose["stage"] == "play":
                # 播放侧腕跟随旋转轨，肩肘仍与预检姿态逐帧比较。
                wrist = max(wrist, case[side]["samples"][i]["wrist_track_error_deg"]["bone"])
                rotation = max(rotation, *delta["angle_deg"][:2])
            else:
                rotation = max(rotation, *delta["angle_deg"])
        require(position <= POSITION_U and max(rotation, wrist) <= ANGLE_DEG,
                "未调肘一侧骨点变化或腕部跟轨误差超限")
        peaks = [max(angles[arm]) for angles in gate_angles]
        result[side] = dict(input_u=input_u, input_deg=input_deg, guide_u=guide, solver_u=solver,
                            max_position_u=position, max_angle_deg=rotation, max_wrist_error_deg=wrist,
                            peak_before_deg=peaks[start], peak_after_deg=peaks[start + 1] if start + 1 < len(peaks) else None,
                            peak_last_deg=peaks[-1])
    return result


def playback_case(rows, group, reference, mode, bend, policy, existing_tracks=0):
    fk, copied, *samples, returned = group
    wrist = reference.get("raised_wrist", 5)
    wrist_side = "right" if wrist == 2 else "left"
    events = [r for r in rows[1:] if fk["frame"] <= r["frame"] <= returned["frame"]]
    track = one(events, "event", "bone_track")
    launch = one(events, "event", "bone_launch")
    stop = one(events, "event", "bone_stop")
    gates = [r for r in events if r["event"] == "bone_precheck"]
    initial = one(rows, "event", "scene")
    duration = initial["duration"] if existing_tracks else 8
    delay = len(gates)
    played = samples[delay:]
    require(all((r["mode"], r["bend"], r["policy"]) == (mode, bend, policy) for r in (track, launch, stop))
            and launch["delay"] == delay and launch["frame"] == fk["frame"] + delay
            and ((policy == "direct" and delay == 0) or (policy != "direct" and 1 <= delay <= 15))
            and (not launch["timeout"] or delay == 15), "开播条件或等待帧数错误")
    require(all(not r["playing"] and r["clock"] == initial["clock"] for r in
                [fk, copied, track, launch, stop, returned, *samples[:delay]]) and
            all(r["tracks"] == existing_tracks and r["duration"] == initial["duration"]
                for r in [fk, copied, stop, returned])
            and stop["frame"] == samples[-1]["frame"] and stop["selection"] and
            stop["hand"] == copied["joints"][wrist]["raw_rot"], "开播前时钟变化或停止后未复原")
    require(all(r["tracks"] == existing_tracks + 1 and r["duration"] == duration for r in samples) and
            (not played if launch["timeout"] else len(played) >= 15 and played[-1]["clock"] >= .5),
            "未覆盖连续播放或超时后仍播放")
    phases = [("fk", 15), ("copy", 0)]
    phases.extend(("preplay", i + 1) for i in range(delay))
    phases.extend(("play", i + 1) for i in range(len(played)))
    phases.append(("return", 30))
    case = handoff(group, reference, mode, bend, phases, False, policy)
    for side in ("left", "right"):
        restored = case[side]["returned"]
        require(max(restored["position_u"]) <= POSITION_U and max(restored["angle_deg"]) <= ANGLE_DEG,
                "实播后 FK 骨点未恢复")
    curve = wrist_track(track, one(events, "event", "registered"), copied, wrist)
    previous = launch["clock"]
    clock_errors = []
    passed = []
    adjustment = None
    trigger = None
    gate_angles = []
    mask = (SHOULDER_GROUPS | ANGLE_GROUPS).get(policy)
    strict = mask is not None
    if strict:
        expected = [bool(mask & (1 << i)) for i in range(5)]
        require(all(s["active_ik"] == expected for s in samples), "IK 组开关错误")
        case["support"] = [support_change(fk, pose) for pose in samples]
        case["support_return"] = check_support_return(fk, returned)
    for i, pose in enumerate(samples):
        gate = gates[i] if i < delay else None
        met = ready_sample(case, i, gate)
        for side, index in (("left", 3), ("right", 0)):
            sample = case[side]["samples"][i]
            sample.update(stage=pose["stage"], clock=pose["clock"],
                          shoulder=shoulder_change(fk["joints"][index], pose["joints"][index]))
        if strict:
            shoulders_met = all(case[side]["samples"][i]["fk_delta"]["position_u"][0] <= POSITION_U
                                for side in ("left", "right"))
            if policy == "feedback" and gate and met and not shoulders_met and adjustment is None and i < 14:
                adjustment = i
            met = met and shoulders_met
        if policy in ANGLE_GROUPS:
            angles = [a for side in ("right", "left") for a in case[side]["samples"][i]["fk_delta"]["angle_deg"]]
            if gate is not None:
                require(len(gate["angles"]) == 6 and np.allclose(gate["angles"], angles, rtol=0, atol=1e-4),
                        "双臂世界角差与预检不符")
                if policy in FEEDBACK_POLICIES:
                    gate_angles.append(angles)
                    if trigger is None and met and ANGLE_DEG < max(angles) <= .7 and i < 14:
                        trigger = i
            else:
                # The selected wrist follows the moving track once the clock starts.
                angles[wrist] = angle(curve(min(pose["clock"], .5)).as_quat(), pose["joints"][wrist]["world"]["q"])
            met = met and max(angles) <= ANGLE_DEG
        for side in ("left", "right"):
            case[side]["samples"][i]["both_arms_met"] = met
        if gate is not None:
            require((gate["mode"], gate["bend"], gate["wait"], gate["frame"]) == (mode, bend, i + 1, pose["frame"])
                    and gate["passed"] == met == (i + 1 == delay and not launch["timeout"]), "前置判定或开播时刻错误")
            continue
        t = pose["clock"]
        if policy in PAIR_ANGLES:
            # Unity Time.time 的 JSON 数字支持单精度往返，先还原时间戳再计算帧间时差。
            elapsed = float(np.float32(pose["time"]) - np.float32(launch["time"]))
        else:
            elapsed = pose["time"] - launch["time"]
        clock_errors.append(abs(t - elapsed))
        require(pose["playing"] and previous < t < duration and clock_errors[-1] < .001,
                "播放时钟未连续推进")
        previous = t
        hand = pose["joints"][wrist]
        expected = curve(min(t, .5)).as_quat()
        sample = case[wrist_side]["samples"][i]
        sample["wrist_track_error_deg"] = dict(input=angle(expected, guide_rotation(hand["raw_rot"]).as_quat()),
                                              guide=angle(expected, hand["guide"]["q"]),
                                              target=angle(expected, hand["solver"]["q"]),
                                              bone=angle(expected, hand["world"]["q"]))
        passed.append(met)
    if strict:
        check_adjustment(events, policy, samples, fk, copied, returned, adjustment)
    if policy in FEEDBACK_POLICIES:
        case["feedback"] = check_auto_hint(events, group, gates, policy, trigger, gate_angles, wrist)
        if rows[0]["study"].startswith("selective-"):
            case["isolation"] = check_isolation(case, group, gate_angles, wrist_side)
    errors = [s["wrist_track_error_deg"] for s in case[wrist_side]["samples"][delay:]]
    maxima = {key: max(r[key] for r in errors) for key in errors[0]} if errors else None
    first = next((i + 1 for i, ok in enumerate(passed) if ok), None)
    travel = case[wrist_side]["samples"][-1]["fk_delta"]["angle_deg"][2] if played else None
    driven = bool(played) and max(maxima.values()) <= ANGLE_DEG and abs(travel - 6) <= ANGLE_DEG
    case["playback"] = dict(policy=policy, delay=delay, timeout=launch["timeout"], frames=len(played),
                            end_clock=previous, first_ready_frame=first,
                            failed_frames=[i + 1 for i, ok in enumerate(passed) if not ok],
                            max_clock_error_s=max(clock_errors, default=None), max_track_error_deg=maxima,
                            wrist_travel_deg=travel, wrist_driven=driven, restored=True)
    if "raised_wrist" in reference:
        case["playback"]["wrist_side"] = wrist_side
        require(not played or (driven and all(passed)), "非中立肩位实播中腕轨或双臂误差超限")
    return case


def check_prediction(preview, after, record, base, mode, bend, policy, existing_tracks=0):
    from 复算屈肘预判 import ARMS as SIDES, reference, wrapped

    require(preview["stage"] == "preview" and
            all((r["mode"], r["bend"], r["session"]) == (mode, bend, base["session"])
                for r in (preview, record, after)) and
            record["policy"] == policy and record["token"] == f'{preview["session"]}-{preview["frame"]}' and
            record["frame"] == after["frame"] and record["elapsed"] == after["frame"] - preview["frame"] > 0,
            "FK 预判请求与回包错配")
    check_pose(base, bend, policy, preview, after)
    require(all(not p["playing"] and p["clock"] == base["clock"] and p["tracks"] == existing_tracks and
                p["duration"] == base["duration"] and p["wait"] == 15 for p in (preview, after))
            and all(a[k] == b[k] for a, b in zip(preview["joints"], after["joints"], strict=True)
                    for k in ("input", "local_q", "local_pos", "raw_pos", "raw_rot")),
            "预判期间 FK 起姿、IK 输入或时钟改变")
    check_support_return(preview, after)
    predicted = []
    for (side, i), line in zip(SIDES, record["reply"], strict=True):
        elbow, wrist = preview["joints"][i + 1:i + 3]
        expected = reference(side, elbow["local_pos"], wrist["local_pos"], elbow["local_q"])
        if isinstance(expected, str):
            require(line == "UNKNOWN " + expected, "退化方向未标记未知")
            predicted.extend([None, None])
            continue
        label, a, b, flip_a, flip_b = line.split()
        values = [float(a), float(b)]
        require(label == "TWIST" and max(map(abs, values)) <= 180 and
                [int(flip_a), int(flip_b)] == [abs(v) > 90 for v in values] and
                max(abs(wrapped(np.subtract(values, expected)))) < 1e-5, "实机扭转预判与独立复算不符")
        predicted.extend(values)
    peak = None if None in predicted else max(map(abs, predicted))
    skip = peak is None or peak > .53
    require(record["skip"] is skip and after["stage"] == ("skip" if skip else "fk"), "预判分支错误")
    return dict(mode=mode, bend_deg=bend, policy=policy, predicted_deg=predicted, peak_deg=peak,
                elapsed=record["elapsed"], skip=skip)


def check_playback_counts(rows, cases):
    for event in ("bone_launch", "bone_stop", "bone_track", "registered"):
        require(sum(r["event"] == event for r in rows) == len(cases), "实播轨道或开停记录数量异常")
    require(sum(r["event"] == "bone_precheck" for r in rows) == sum(c["playback"]["delay"] for c in cases),
            "前置检查次数异常")


def reload_difference(original, loaded, actors):
    def instances(pose, actor):
        ids = [actor["instance"], *(j["instance"] for j in pose["joints"] + pose["support"]),
               *(pose["joints"][i]["parent"]["instance"] for i in (0, 3))]
        require(len(set(ids)) == len(ids) and all(ids), "人物或骨点实例重复或缺失")
        return set(ids)

    first, last = original["joints"], loaded["joints"]
    require(instances(original, actors[0]).isdisjoint(instances(loaded, actors[1])) and
            original["height"] == loaded["height"] and
            [j["path"] for j in first] == [j["path"] for j in last] and
            [j["bone"] for j in original["support"]] == [j["bone"] for j in loaded["support"]],
            "重载实例未更新或骨点路径、身高变化")
    require(original["active_ik"] == loaded["active_ik"] and
            all(a[k] == b[k] for a, b in zip(first, last, strict=True) for k in ("input", "raw_pos", "raw_rot")),
            "场景重载后 FK、IK 输入或组开关改变")
    arms = gap(first, last)
    support = gap(original["support"], loaded["support"])
    require(all(max(d["position_u"]) <= POSITION_U and max(d["angle_deg"]) <= ANGLE_DEG
                for d in (arms, support)), "重载后非对称起姿偏差超限")
    return dict(arms=arms, support=support, actor_key_reused=original["actor"] == loaded["actor"],
                fk_keys_reused=sum(a["fk_key"] == b["fk_key"] for a, b in zip(first, last, strict=True)),
                ik_keys_reused=sum(a["ik_key"] == b["ik_key"] for a, b in zip(first, last, strict=True)),
                instances_rebuilt=True)


def compare_runs(first, second):
    """对齐预判跳过、预检超时或末键完成这三个终点，避免按渲染帧序号硬配。"""
    first_outcome, a = first
    second_outcome, b = second
    result = dict(original=first_outcome, repeated=second_outcome, same_outcome=first_outcome == second_outcome)
    if not result["same_outcome"]:
        return result
    change = gap(a["joints"] + a["support"], b["joints"] + b["support"])
    result.update(max_position_u=max(change["position_u"]), max_angle_deg=max(change["angle_deg"]))
    return result


def protected_lengths(rows, neutral, bases, scale):
    ratio = {"plain": 1., "short": .9, "long": 1.1}[scale]
    records = [r for r in rows if r["event"] == "protected_length"]
    baseline = neutral["joints"]
    result = {}
    if scale != "plain":
        require(len({r["controller"] for r in records}) == 2, "场景重载后 ABMX 控制器实例未更新")
    for record, base in zip(records, bases, strict=True):
        joints = base["joints"]
        elbow = joints[4]
        require(record["mode"] == base["mode"] and record["frame"] == base["frame"] and
                record["bone"] == elbow["bone"] == ARMS[4] and record["instance"] == elbow["instance"] and
                abs(record["requested"] - ratio) < 1e-6 and distance(record["actual"], elbow["local_pos"]) < 1e-6,
                "骨长回执、对象或时序不符")
        if scale == "plain":
            require(record["controller"] is None and record["readback"] is None and record["bound"] is False,
                    "精简环境中发现意外骨长控制器")
        else:
            require(record["controller"] is not None and record["bound"] is True and
                    abs(record["readback"] - ratio) < 1e-6, "ABMX 重载后绑定或倍率读回错误")
        error = distance(elbow["local_pos"], np.multiply(baseline[4]["local_pos"], ratio))
        left = arm_geometry(joints[3:])["upper_u"] / arm_geometry(baseline[3:])["upper_u"]
        right = arm_geometry(joints[:3])["upper_u"] / arm_geometry(baseline[:3])["upper_u"]
        require(error < 1e-6 and abs(left - ratio) < 1e-5 and abs(right - 1) < 1e-5,
                "左上臂实测倍率不符或右侧对照发生变化")
        result[base["mode"]] = dict(controller=record["controller"], readback=record["readback"], local_error_u=error,
                                    upper_ratio=left, right_upper_ratio=right)
    return dict(scale=scale, requested=ratio, **result)


def protected_camera(rows, poses):
    tracks = [r for r in rows if r["event"] == "protected_track"]
    checkpoints = [r for r in rows if r["event"] in ("reload_actor", "reload_reset")]
    require(len(tracks) == len(checkpoints), "原镜头轨绑定或复位检查次数不符")
    initial = poses[0]["fov"]
    keys = tracks[0]["keys"]
    require([k["t"] for k in keys] == [0, .5, 1] and
            all(k["curve"] == [[0, 0, 0, 0], [1, 1, 0, 0]] for k in keys) and
            np.allclose([k["value"] for k in keys], [initial, initial + 5, initial], atol=1e-5, rtol=0),
            "原镜头轨的时间、视野或缓入缓出曲线错误")
    hashes = {}
    for track, checkpoint in zip(tracks, checkpoints, strict=True):
        mode = checkpoint["mode"]
        stage = "bound" if checkpoint["event"] == "reload_actor" else "restored"
        if stage == "bound":
            hashes[mode] = track["hash"]
        require((track["mode"], track["stage"], track["frame"]) == (mode, stage, checkpoint["frame"]) and
                track["owner"] == "Timeline" and track["model"] == "cameraFOV" and track["tracks"] == 1 and
                track["global"] is True and track["enabled"] is True and track["same"] is True and
                track["reused"] is (mode == "original") and track["keys"] == keys and
                track["hash"] == hashes[mode] and abs(track["fov"] - initial) < .001,
                "原镜头轨实例、关键帧或复位视野异常")
    require(all(r["hash"] != hashes[r["mode"]] for r in rows if r["event"] == "bone_track"),
            "临时腕轨与已有镜头轨冲突")
    # 两段 EaseInOut 对称，末键后保持初始视野。
    u = np.maximum(0., 1 - np.abs(2 * np.array([p["clock"] for p in poses]) - 1))
    expected = initial + 5 * u * u * (3 - 2 * u)
    errors = np.abs(expected - np.array([p["fov"] for p in poses]))
    require(np.max(errors) < .001, "实测视野与原轨的 EaseInOut 插值不符")
    return dict(checkpoints=len(tracks), keys=keys, hashes=hashes, initial_fov_deg=initial,
                max_fov_error_deg=float(np.max(errors)), played_frames=sum(p["stage"] == "play" for p in poses))


def check_elbow_hint(rows, group, base):
    mode = base["mode"]
    hint = one([r for r in rows if r["event"] == "elbow_hint"], "mode", mode)
    control, fk = [p for p in group if p["stage"] == "fk"]
    before, copied = [p for p in group if p["stage"] == "copy"]
    elbow = copied["joints"][4]
    require(hint["frame"] == fk["frame"] == copied["frame"] and
            rows.index(fk) < rows.index(hint) < rows.index(copied) and
            hint["key"] == elbow["ik_key"] and abs(hint["degrees"] - .1) < 1e-6,
            "左肘提示的写入对象、时序或角度不符")
    initial_gap = gap(control["joints"], fk["joints"])
    require(max(initial_gap["position_u"]) < 2e-7 and max(initial_gap["angle_deg"]) < .001 and
            all(a[k] == b[k] for a, b in zip(control["joints"], fk["joints"], strict=True)
                for k in ("input", "local_pos", "local_q", "raw_pos", "raw_rot")) and
            all(a["raw_rot"] == b["raw_rot"] and (i == 4 or a["raw_pos"] == b["raw_pos"])
                for i, (a, b) in enumerate(zip(before["joints"], copied["joints"], strict=True))),
            "对照与补救的 FK 起姿不同或额外修改了其他 IK 输入")
    shoulder, point, axis = elbow_geometry(fk, 3)
    goal = shoulder + Rotation.from_rotvec(axis * np.deg2rad(hint["degrees"])).apply(point - shoulder)
    error = distance(goal, hint["goal"])
    shift = distance(goal, point)
    require(distance(axis, hint["axis"]) < 1e-6 and error < 2e-7 and shift > 2e-7 and
            all(distance(point, before["joints"][4][key]["p"]) < 2e-7 for key in ("guide", "solver")),
            "左肘提示的世界旋转几何或对照落点错误")
    samples = [p["joints"][4] for p in group if p["frame"] >= copied["frame"]
               and p["stage"] in ("copy", "preplay", "play")]
    drift = max(distance(goal, j[k]["p"]) for j in samples for k in ("guide", "solver"))
    require(drift < 2e-7 and all(j["raw_pos"] == hint["input"] for j in samples),
            "左肘提示未到达 guide、求解器目标或连续采样中丢失")
    reset_error = max(distance(p["joints"][4][k]["p"], base["joints"][4][k]["p"])
                      for p in group if p["stage"] == "restored" for k in ("guide", "solver"))
    require(reset_error < 2e-7, "复位后左肘提示仍有残留")
    return dict(degrees=hint["degrees"], shift_u=shift, goal_error_u=error, max_target_error_u=drift,
                final_bone_error_u=distance(goal, samples[-1]["world"]["p"]), reset_error_u=reset_error)


def check_raised_shoulders(record, base, neutral):
    joints = base["joints"]
    hand = joints[base["raised_wrist"]]
    require((record["mode"], record["frame"], record["actor"]) == (base["mode"], base["frame"], base["actor"])
            and (record["right_z"], record["left_z"]) == (15., -10.)
            and (record["wrist"], record["guide"]) == (hand["bone"], hand["ik_key"])
            and record["right_input"] == joints[0]["input"] and record["left_input"] == joints[3]["input"],
            "抬肩起姿、驱动腕或绑定回执不符")
    result = dict(wrist=hand["bone"], guide=hand["ik_key"])
    for name, index in (("right", 0), ("left", 3)):
        shoulder, elbow, wrist = joints[index:index + 3]
        origin = neutral["joints"][index:index + 3]
        rise = [joint["world"]["p"][1] - old["world"]["p"][1]
                for joint, old in zip((elbow, wrist), origin[1:], strict=True)]
        require(rise[1] > rise[0] > 0, "抬肩后肘腕世界高度未增加")
        result[name] = dict(z_deg=record[name + "_z"], elbow_rise_u=rise[0], wrist_rise_u=rise[1],
                            local_delta_deg=angle(origin[0]["local_q"], shoulder["local_q"]))
    return result


def reload_study(rows):
    build, start = rows[:2]
    profile = build["profile"]
    count = PROFILES.index(profile)
    require(set(PLUGINS).intersection(start["plugins"]) == set(PLUGINS[:count]) and
            set(FILES).intersection(build["sha256"]) == set(FILES[:count]) and
            {"arm.exe", "手臂逆解.cpp"} <= build["sha256"].keys() and
            not any(r["event"] in ("bone_plugin", "bone_modifier", "shoulder_adjust") for r in rows),
            "重载实验环境、预判程序或默认骨长配置不符")
    preset = one(rows, "event", "preset")
    scene = one(rows, "event", "scene")
    actors = [r for r in rows if r["event"] == "reload_actor"]
    bindings = [r for r in rows if r["event"] == "binding"]
    study = build["study"].rsplit("-", 1)[0]
    protocol, _, scale = study.partition("-")
    scale, _, variant = scale.partition("-")
    raised = [r for r in rows if r["event"] == "raised_shoulders"]
    raised_wrist = {"raisedleft": 5, "raisedright": 2}.get(variant)
    require((not variant and not raised) or
            (protocol == "selective" and raised_wrist is not None and len(raised) == 2),
            "非中立肩位分组或回执数量错误")
    rescue = protocol == "rescue"
    automatic = protocol in ("auto", "adapt", "bilateral", "selective")
    protected = protocol in TRACK_POLICIES
    existing_tracks = int(protected)
    if protected:
        require(scale in (("plain",) if count == 0 else ("short", "long")), "骨长组与插件环境不符")
        policies = TRACK_POLICIES[protocol]
    else:
        require(study in ("reload", "reload-both"), "未知的重载实验")
        policies = RELOAD_BOTH if study == "reload-both" else RELOAD_POLICIES
    presets = {study + "-play": ("ill_Default_Female", "custom/presets_f_00.unity3d", 1),
               study + "-male": ("ill_Default_Male", "custom/presets_m_00.unity3d", 0)}
    require([a["mode"] for a in actors] == ["original", "reloaded"] and
            preset["key"] == actors[0]["actor"] and all(
                presets.get(build["study"]) == (preset["name"], preset["bundle"], a["sex"]) for a in actors),
            "预设、重载顺序或性别与人物不匹配")
    saved, loaded = [r for r in rows if r["event"] == "persistence_card"]
    clear = one(rows, "event", "reload_clear")
    require(saved["stage"] == "saved" and loaded["stage"] == "loaded" and
            saved["frame"] < clear["frame"] < loaded["frame"] == actors[1]["frame"] and
            clear["destroyed"] is True and clear["objects"] == clear["tracks"] == clear["selected"] == 0,
            "重载前旧实例或轨道未清空，或场景卡顺序异常")
    poses = [r for r in rows if r["event"] == "bone_pose"]
    neutral = poses[0]
    require((neutral["mode"], neutral["stage"], neutral["wait"]) == ("original", "neutral", 0) and
            neutral["frame"] == actors[0]["frame"] and all(p["bend"] == 0 for p in poses) and
            all(not p["playing"] and p["clock"] == scene["clock"] and p["duration"] == scene["duration"]
                and p["tracks"] == existing_tracks for p in poses if p["stage"] not in ("play", "preplay")),
            "中立姿态、屈肘参数或静止时钟不符")
    responses = [r for r in rows if r["event"] == "bend_prediction"]
    resets = [r for r in rows if r["event"] == "reload_reset"]
    hint_modes = [r["mode"] for r in rows if r["event"] == "elbow_hint"]
    require(hint_modes == (["original", "reloaded"] if rescue else []), "左肘提示记录数量或分组不符")
    require(len(responses) == len(resets) == 2 * len(policies), "预判或复位回执次数不符")
    sequence = ["binding", "reload_actor", *(["bend_prediction", "reload_reset"] * len(policies))]
    lifecycle = [*sequence, "persistence_card", "reload_clear", "persistence_card", *sequence]
    require([r["event"] for r in rows if r["event"] in lifecycle] == lifecycle, "重载、绑定、预判或复位顺序不符")
    cases, predictions, restorations, bases = [], [], [], []
    endpoints, hints = {}, {}
    elevations = {}
    index = 1
    for actor, binding in zip(actors, bindings, strict=True):
        mode = actor["mode"]
        base = poses[index] | {"left_bend_deg": 12. if protected else 42.}
        bases.append(base)
        initial = neutral if mode == "original" else base
        shoulder = initial["joints"][0]
        wait = 75 if protected and mode == "original" else 30
        require((base["stage"], base["wait"], base["frame"]) == ("before", wait, actor["frame"] + wait) and
                binding["actor"] == actor["actor"] == base["actor"] and
                binding["frame"] == actor["frame"] and binding["rot_enabled"] and binding["bone_active"] and
                binding["fk"] and binding["fk_component"] and not binding["ik"] and not binding["ik_component"] and
                binding["active_fk"] == [1] and
                binding["guide"] == shoulder["fk_key"] and binding["path"] == shoulder["path"] and
                binding["initial"] == shoulder["input"] and
                len({j[k] for j in base["joints"] for k in ("fk_key", "ik_key")}) == 12,
                "非对称起姿或重绑对象不符")
        if raised_wrist is not None:
            base["raised_wrist"] = raised_wrist
            elevations[mode] = check_raised_shoulders(raised[len(bases) - 1], base, neutral)
        check_pose(neutral, 0, "reload_base", base)
        begin = index - 1 if mode == "original" else index
        index += 1
        for policy in policies:
            preview = poses[index]
            require(preview["frame"] == poses[index - 1]["frame"] + 15 and
                    preview["active_ik"] == base["active_ik"] and
                    all(a[k] == b[k] for a, b in zip(base["joints"], preview["joints"], strict=True)
                        for k in ("raw_pos", "raw_rot")), "预判前 IK 输入、组开关或等待帧数不符")
            prediction = check_prediction(preview, poses[index + 1], responses[len(predictions)],
                                          base, mode, 0, policy, existing_tracks)
            predictions.append(prediction)
            index += 1
            if not prediction["skip"]:
                end = next(i for i in range(index, len(poses)) if poses[i]["stage"] == "return")
                case = playback_case(rows, poses[index:end + 1], base, mode, 0, policy, existing_tracks)
                cases.append(case)
                outcome = "timeout" if case["playback"]["timeout"] else "played"
                endpoints[mode, policy] = outcome, poses[end - 1]
                index = end
            else:
                endpoints[mode, policy] = "skipped", poses[index]
            receipt = resets[len(restorations)]
            restored = poses[index + 1]
            require((restored["stage"], restored["wait"], restored["frame"]) ==
                    ("restored", 30, poses[index]["frame"] + 30) and
                    (receipt["mode"], receipt["policy"], receipt["frame"]) == (mode, policy, restored["frame"]) and
                    all(receipt[k] is True for k in ("inputs", "ik_groups", "ik_inputs")) and
                    restored["active_ik"] == base["active_ik"] and
                    all(a[k] == b[k] for a, b in zip(base["joints"], restored["joints"], strict=True)
                        for k in ("input", "raw_pos", "raw_rot")), "独立试验后 FK、IK 输入或组开关未复原")
            arms = gap(base["joints"], restored["joints"])
            require(max(arms["position_u"]) <= POSITION_U and max(arms["angle_deg"]) <= ANGLE_DEG,
                    "独立试验后双臂未复原")
            if automatic:
                reset_error = max(distance(base["joints"][j][k]["p"], restored["joints"][j][k]["p"])
                                  for j in (1, 4) for k in ("guide", "solver"))
                require(reset_error < 2e-7, "自动调肘复位后目标残留")
                if not prediction["skip"]:
                    case["feedback"]["reset_error_u"] = reset_error
            restorations.append(dict(mode=mode, policy=policy, arms=arms, support=check_support_return(base, restored)))
            index += 2
        group = poses[begin:index]
        require(all(p["mode"] == mode for p in group) and
                (mode != "original" or group[-1]["frame"] == saved["frame"]), "重载分组或存卡时序不符")
        check_bindings(group, True)
        check_parent_poses(group)
        if rescue:
            hints[mode] = check_elbow_hint(rows, group, base)
        if automatic:
            controls = {}
            previews = (p for p in group if p["stage"] == "preview")
            for policy, preview in zip(policies, previews, strict=True):
                if policy in PAIR_ANGLES:
                    key = PAIR_ANGLES[policy]
                else:
                    key = (policy.endswith("_left"), ADAPT_ANGLES[policy])
                repeat = preview["joints"]
                if key not in controls:
                    controls[key] = repeat
                    continue
                control = controls[key]
                delta = gap(control, repeat)
                require(all(a[k] == b[k] for a, b in zip(control, repeat, strict=True)
                            for k in ("input", "local_pos", "local_q", "raw_pos", "raw_rot")) and
                        max(delta["position_u"]) < 2e-7 and max(delta["angle_deg"]) < .001,
                        "丢写或重试时的起姿与同角度对照不符")
        # 已有实播和复位检查覆盖其余帧，此处将各次起姿与同一组基准绑定。
        for pose in group:
            if pose["stage"] in ("neutral", "preview", "copy"):
                support_change(base, pose)
    require(index == len(poses), "存在额外重载姿态")
    check_playback_counts(rows, cases)
    feedback = [c["feedback"] for c in cases if "feedback" in c]
    hint_count = sum(len(f["corrections"]) if "corrections" in f else int(f["attempted"]) for f in feedback)
    require(sum(r["event"] == "auto_hint" for r in rows) == hint_count, "自动调肘记录次数异常")
    paired = {policy: compare_runs(endpoints["original", policy], endpoints["reloaded", policy])
              for policy in policies}
    retries = {}
    if "retry" in policies:
        retries = {mode: compare_runs(endpoints[mode, "asymmetric"], endpoints[mode, "retry"])
                   for mode in ("original", "reloaded")}
    result = dict(profile=profile, preset=preset["name"], actors=actors, cases=cases, predictions=predictions,
                  restorations=restorations, restored=True, reload=reload_difference(*bases, actors),
                  paired=paired, retries=retries)
    if protected:
        result["length"] = protected_lengths(rows, neutral, bases, scale)
        result["protected_track"] = protected_camera(rows, poses)
    if elevations:
        result["raised_shoulders"] = elevations
    if rescue:
        result["hints"] = hints
    return result


def bone_study(rows):
    build, start = rows[:2]
    profile = build["profile"]
    count = PROFILES.index(profile)
    plugin = one(rows, "event", "bone_plugin")
    dense = plugin.get("dense", False)
    ready = plugin.get("ready", False)
    play = plugin.get("play", False)
    require(isinstance(play, bool) and (not play or ready), "实播缺少前置判定配置")
    has_controller = plugin["controller"] is not None
    require(isinstance(dense, bool) and isinstance(ready, bool) and (not dense or ready or has_controller)
            and (not ready or (dense and has_controller == (count > 0))), "采样模式或 ABMX 配置错误")
    waits = DENSE_WAITS if dense else SPARSE_WAITS
    phases = [("fk", 15), ("copy", 0), *(("ik", wait) for wait in waits), ("return", 30)]
    require(set(PLUGINS).intersection(start["plugins"]) == set(PLUGINS[:count]) and
            set(FILES).intersection(build["sha256"]) == set(FILES[:count]) and
            plugin["registered"] == ("KKABMX.Core" in start["plugins"]) and
            set(ARMS) <= set(plugin["targets"]), "插件配置或身体目标不符")
    poses = [r for r in rows if r["event"] == "bone_pose"]
    shoulders = plugin.get("shoulders", False)
    require(isinstance(shoulders, bool) and (not shoulders or play), "肩部实验缺少实播配置")
    bend_study = plugin.get("bend_study", False)
    require(isinstance(bend_study, bool) and (not bend_study or shoulders), "缺少双侧屈肘配置")
    policies = SHOULDER_GROUPS if shoulders else ("direct", "gated")
    if bend_study:
        policies = BEND_GROUPS
    oblique = plugin.get("oblique", False)
    require(isinstance(oblique, bool) and (not oblique or bend_study), "斜向屈肘配置不符")
    guard = plugin.get("guard", False)
    boundary = plugin.get("boundary", False)
    require(isinstance(guard, bool) and isinstance(boundary, bool) and (not guard or boundary)
            and (not boundary or oblique), "临界角实验配置不符")
    if oblique:
        study = "guard" if guard else "boundary" if boundary else "oblique"
        presets = {study + "-play": ("ill_Default_Female", "custom/presets_f_00.unity3d"),
                   study + "-male": ("ill_Default_Male", "custom/presets_m_00.unity3d")}
        preset = one(rows, "event", "preset")
        require(presets.get(build.get("study")) == (preset["name"], preset["bundle"])
                and preset["key"] == poses[0]["actor"], "预设与控制对象不匹配")
        policies = tuple(OBLIQUE)
    check_bindings(poses, shoulders)
    if play:
        check_parent_poses(poses)
    modes = ["default"]
    if has_controller:
        modes.extend(["short", "long"] if ready else ["long"])
    responses = [r for r in rows if r["event"] == "bend_prediction"]
    predictions = []
    if guard:
        require({"arm.exe", "手臂逆解.cpp"} <= build["sha256"].keys(), "未记录预判程序来源")
    before, cases = {}, []
    index = 0
    for mode in modes:
        base = poses[index]
        require((base["mode"], base["stage"], base["bend"]) == (mode, "before", 0), "缺少骨长基准")
        before[mode] = base
        index += 1
        if dense and has_controller and mode == "default":
            continue
        bends = (0, 1, 18, 60) if oblique else (2, 36)
        for bend in BOUNDARY if boundary else bends:
            if play:
                directions = [f"oblique_{a}" for a in BOUNDARY[bend]] if boundary else policies
                for policy in (directions[:1] if bend == 0 else directions):
                    if guard:
                        prediction = check_prediction(poses[index], poses[index + 1], responses[len(predictions)],
                                                      base, mode, bend, policy)
                        predictions.append(prediction)
                        index += 1
                        if prediction["skip"]:
                            index += 1
                            continue
                    end = next(i for i in range(index, len(poses)) if poses[i]["stage"] == "return")
                    cases.append(playback_case(rows, poses[index:end + 1], base, mode, bend, policy))
                    index = end + 1
                continue
            group = poses[index:index + len(phases)]
            cases.append(handoff(group, base, mode, bend, phases, dense))
            index += len(phases)
    reset, = poses[index:]
    receipt = one(rows, "event", "bone_reset")
    require(reset["stage"] == "reset" and reset["frame"] == receipt["frame"] and
            all(receipt[k] for k in ("shape", "inputs", "ik_inputs", "ik_groups", "body_only")), "控制器未复原")
    first, final = poses[0]["joints"], reset["joints"]
    restoration = gap(first, final)
    require(max(restoration["position_u"]) <= POSITION_U and max(restoration["angle_deg"]) <= ANGLE_DEG and
            all(a[k] == b[k] for a, b in zip(first, final, strict=True) for k in ("input", "raw_pos", "raw_rot")),
            "复原后的实测骨点或输入变化")
    info = {k: plugin[k] for k in ("registered", "controller", "assembly")}
    if dense:
        info["dense"] = True
    if ready:
        info["ready"] = True
    if play:
        check_playback_counts(rows, cases)
    if bend_study:
        info["bend_study"] = True
    require(len(responses) == len(predictions), "预判次数不符")
    if guard:
        info.update(guard=True, predictions=predictions)
    if boundary:
        info["boundary"] = True
    if oblique:
        info.update(oblique=True, preset=preset["name"])
    if play:
        info["play"] = True
        if shoulders:
            info["shoulders"] = True
            info["support_reset"] = check_support_return(poses[0], reset)
    elif ready:
        verify_ready(rows, poses, cases)
    return dict(profile=profile, plugin=info,
                modifier=modifier(rows, plugin, before, reset, ready), cases=cases, restored=True, restoration=restoration)
