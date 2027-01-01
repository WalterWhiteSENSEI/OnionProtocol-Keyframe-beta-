"""从相机回调矩阵与小框 RGB24 独立复算双镜头前景遮挡。"""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "时间轴实机"))
from 校验实播 import angle, distance, one, require
from kkai.timeline_native import guide_rotation


def classify_rgb(camera):
    x, y, w, h = camera["roi"]
    rect = np.array(camera["pixel_rect"])
    require(0 < w <= 512 and 0 < h <= 512 and x >= rect[0] and y >= rect[1]
            and x+w <= rect[0]+rect[2] and y+h <= rect[1]+rect[3], "采样框超出当前画幅")
    pixels = np.frombuffer(b64decode(camera["rgb24"], validate=True), np.uint8).reshape(h, w, 3).astype(np.int16)
    red, green, blue = pixels.transpose(2, 0, 1)
    target = blue - np.maximum(red, green) > 24
    front = red - np.maximum(green, blue) > 24
    require(target.sum() == camera["blue"] and front.sum() == camera["red"]
            and (~target & ~front).sum() == camera["other"], "独立 RGB 分类与采集计数不符")
    return target, front, pixels


def classify(camera):
    return classify_rgb(camera)[:2]


def footprint(row, label, camera):
    """把世界角点投影到画幅，按像素中心是否位于投影凸包内估算轮廓。"""
    obj = row[label]
    require(camera["mask"] & (1 << obj["layer"]), "渲染层被相机剔除")
    corners = np.array(obj["corners"])
    require(corners.shape == (8, 3) and distance(corners.mean(axis=0), obj["center"]) < 1e-5,
            "包围盒与世界中心不符")
    world = np.vstack([obj["center"], corners])
    view, projection = np.array(camera["view"]), np.array(camera["projection"])
    eye = view @ np.c_[world, np.ones(len(world))].T
    clip = projection @ eye
    rect = np.array(camera["pixel_rect"])
    depth = -eye[2]
    require(np.all((camera["near"] <= depth) & (depth <= camera["far"])), "存在镜后或深度裁剪")
    require(np.all(np.abs(clip[2]) <= clip[3]) and np.allclose(clip[3], depth, atol=1e-6, rtol=0),
            "投影矩阵与深度不符")
    ndc = (clip[:2]/clip[3]).T
    xy = rect[:2] + (ndc+1)*rect[2:]/2
    px_error = distance(xy[0], camera[label][:2])
    require(px_error < .002 and abs(depth[0] - camera[label][2]) < 1e-5, "投影像素或深度复算超差")
    x, y, w, h = camera["roi"]
    if label == "target":
        require(np.all(np.abs(ndc) < 1) and np.all(xy >= [x, y]) and np.all(xy <= [x+w, y+h]),
                "目标投影越出画幅或采样框")
    yy, xx = np.ogrid[y:y+h, x:x+w]
    mask = np.ones((h, w), dtype=bool)
    for a, b, c in ConvexHull(xy[1:]).equations:
        mask &= a*(xx+.5) + b*(yy+.5) + c <= 0
    return mask, dict(depth_u=depth[0], min_depth_u=depth.min(), max_depth_u=depth.max(),
                      outside_xy=bool(np.any(np.abs(ndc) > 1)), projection_error_px=px_error)


def measure(frames, name):
    initial = frames[0][name]
    base, _ = classify(initial)
    count = int(base.sum())
    require(count > 0, f"{name} 没有测得蓝色目标")
    stages = {}
    for row in frames:
        camera = row[name]
        require(row["frame"] == camera["post_frame"] and all(
            camera[k] == initial[k] for k in ("id", "view", "projection", "pixel_rect", "roi", "near", "far", "mask")),
            "相机参数改变或使用异帧读数")
        target, t = footprint(row, "target", camera)
        blocker, b = footprint(row, "block", camera)
        require(b["max_depth_u"] < t["min_depth_u"], "遮挡体未处于目标之前")
        blue, red = classify(camera)
        visible = int((base & blue).sum())
        covered = int((base & red).sum())
        predicted = target & ~blocker
        require(target.any() and np.count_nonzero(blue ^ predicted) <= .10*target.sum(),
                f"{name} {row['stage']} 蓝色轮廓与独立投影不符")
        stages[row["stage"]] = dict(
            frame=row["frame"], target=t, block=b, blue=camera["blue"], red=camera["red"], other=camera["other"],
            visible_px=visible, covered_px=covered, unclassified_px=count-visible-covered,
            visible_fraction=visible/count, covered_fraction=covered/count,
            predicted_visible_px=int(predicted.sum()), predicted_visible_fraction=float(predicted.sum()/target.sum()),
            silhouette_difference_px=int((blue ^ predicted).sum()))
    require(stages["open"]["predicted_visible_fraction"] == 1
            and stages["blocked"]["predicted_visible_px"] == 0
            and .2 < stages["partial"]["predicted_visible_fraction"] < .8,
            "包围盒独立投影未形成完整对照")
    require(stages["partial"]["covered_fraction"] > .2 and .2 < stages["partial"]["visible_fraction"] < .8
            and stages["blocked"]["visible_fraction"] < .05 and stages["blocked"]["covered_fraction"] > .95
            and stages["reopen"]["visible_fraction"] > .95,
            f"{name} 可见、部分、完全和恢复的像素分类异常")
    return dict(id=initial["id"], roi=initial["roi"], baseline_px=count, stages=stages)


def wrist_source(build):
    path = Path(__file__).resolve().parents[2] / "实验数据/实机采集/11 镜头跟随/重试/observations.jsonl"
    raw = path.read_bytes()
    records = [json.loads(line) for line in raw.splitlines()]
    require(records[-1]["event"] == "complete" and
            sha256(raw).hexdigest() == build["sha256"]["wrist-source.jsonl"], "第 11 批腕轨来源不符")
    rows = [r for r in records if r["event"] == "desktop_frame" and r["stage"] == "playing"]
    data = "".join(",".join(map(str, (r["frame"], r["clock"], *r["wrists"][0]))) + "\n" for r in rows)
    require(sha256(data.encode("ascii")).hexdigest() == build["sha256"]["wrist.csv"]
            and len(rows) == 60 and np.all(np.diff([r["frame"] for r in rows]) == 1)
            and np.all(np.diff([r["clock"] for r in rows]) > 0), "实播帧序或交接 CSV 不符")
    return rows


def remap_reference(main, control, blue):
    """同光心下从主画面像素中心反推世界射线，找出控制画面的无前景像素。"""
    x, y, w, h = main["roi"]
    yy, xx = np.mgrid[y:y+h, x:x+w]
    left, bottom, width, height = main["pixel_rect"]
    u = 2*(xx+.5-left)/width-1
    v = 2*(yy+.5-bottom)/height-1
    clip = np.stack([u, v, np.zeros_like(u), np.ones_like(u)], axis=0).reshape(4, -1)
    rays = np.linalg.solve(main["projection"], clip)
    rays[3] = 0
    other = np.asarray(control["projection"]) @ control["view"] @ np.linalg.solve(main["view"], rays)
    require(np.all(other[3] > 0), "基准射线在控制镜头后方")
    rect = np.array(control["pixel_rect"])
    pixels = rect[:2] + (other[:2]/other[3]+1).T*rect[2:]/2
    x, y, w, h = control["roi"]
    i, j = (np.floor(pixels).astype(int)-[x, y]).T
    valid = (i >= 0) & (i < w) & (j >= 0) & (j < h)
    mapped = np.zeros_like(valid)
    mapped[valid] = blue[j[valid], i[valid]]
    return mapped.reshape(xx.shape)


def moving_frame(row, ref):
    main, control = row["main"], row["control"]
    require(main["block_enabled"] and not control["block_enabled"] and row["block_restored"]
            and main["target_enabled"] and control["target_enabled"], "前景开关或目标渲染状态错误")
    require(row["block"] == ref["block"] and row["target"]["renderer"] == ref["target"]["renderer"]
            and np.allclose(np.subtract(row["target"]["corners"], row["target"]["center"]),
                            np.subtract(ref["target"]["corners"], ref["target"]["center"]), atol=1e-5, rtol=0),
            "前景移动或目标形状改变")
    errors = []
    for name in ("main", "control"):
        camera = row[name]
        require(camera["post_frame"] == row["frame"] and all(
            camera[k] == ref[name][k] for k in ("id", "view", "projection", "pixel_rect", "mask", "near", "far")),
            "采样跨帧或镜头参数漂移")
        shape, t = footprint(row, "target", camera)
        cover, b = footprint(row, "block", camera)
        require(b["max_depth_u"] < t["min_depth_u"] and shape.any(), "动态场景深度或可见范围异常")
        errors.extend([t["projection_error_px"], b["projection_error_px"]])
        blue, red = classify(camera)
        if name == "main":
            target, blocked = shape, cover
            observed, foreground = blue, red
        else:
            require(not red.any() and blue.any(), "无前景对照被污染或目标消失")
            reference = remap_reference(main, control, blue)
    require(reference.any(), "控制镜头的目标未映射到主画幅")
    expected = target & ~blocked
    total = int(reference.sum())
    visible = int((reference & observed).sum())
    covered = int((reference & foreground).sum())
    return dict(frame=row["frame"], source_frame=row["source_frame"], source_clock_s=row["source_clock"],
                target_px=main["target"], main_blue_px=main["blue"], clear_px=total, visible_px=visible, red_px=covered,
                unclassified_px=total-visible-covered, control_blue_px=control["blue"],
                visible_fraction=visible/total, predicted_fraction=float(expected.sum()/target.sum()),
                reference_difference=float(np.sum(reference ^ target)/target.sum()),
                silhouette_difference=float(np.sum(observed ^ expected)/target.sum()),
                projection_error_px=max(errors))


def moving_study(rows, frames):
    driver = one(rows, "event", "occlusion_motion")
    source = wrist_source(rows[0])
    require(len(frames) == driver["count"] == len(source) and np.all(np.diff([r["frame"] for r in frames]) == 1),
            "运动采样漏帧或重复")
    points = np.array([r["wrists"][0] for r in source])
    peak = int(np.linalg.norm(points-points[0], axis=1).argmax())
    midpoint = (points[peak]+points[0])/2
    span = points[peak]-points[0]
    first = frames[0]
    main = first["main"]
    view = np.array(main["view"])
    center = np.array(driver["center"])
    depth = -(view @ [*center, 1])[2]
    gain = .92*2*depth/(np.linalg.norm(span)*main["projection"][1][1])
    rotation = Rotation.from_quat(driver["rotation"])
    require(driver["peak_frame"] == source[peak]["frame"] and distance(midpoint, driver["midpoint"]) < 1e-6
            and abs(driver["gain"]-gain) < .001
            and distance(rotation.apply(span/np.linalg.norm(span)), view[0, :3]) < 1e-5,
            "腕轨起止点和代理变换不符")
    metrics, deviation = [], []
    for row, sample, point in zip(frames, source, points, strict=True):
        require(row["stage"] == "moving" and row["source_frame"] == sample["frame"]
                and abs(row["source_clock"]-sample["clock"]) < 1e-6 and distance(row["source_wrist"], point) < 1e-6,
                "腕轨来源或采样时间不符")
        predicted = center + gain*rotation.apply(point-midpoint)
        deviation.append(max(distance(predicted, row["requested"]), distance(predicted, row["target"]["center"])))
        metrics.append(moving_frame(row, first))
    require(max(deviation) < 1e-5, "目标中心未跟随腕轨代理")
    measured = np.array([m["visible_fraction"] for m in metrics])
    predicted = np.array([m["predicted_fraction"] for m in metrics])
    error = np.abs(measured-predicted)
    # 沿用静态试验的轮廓差与双镜头可见率误差限。控制镜头分辨率较低，保留未分类边缘。
    ref_error = max(m["reference_difference"] for m in metrics)
    shape_error = max(m["silhouette_difference"] for m in metrics)
    require(max(ref_error, shape_error) <= .10 and error.max() < .05, "动态轮廓或可见率超差")
    hidden = measured == 0
    require(np.array_equal(hidden, predicted == 0) and all(
            m["main_blue_px"] == 0 and m["red_px"] > .95*m["clear_px"]
            for m in metrics if m["visible_px"] == 0), "全遮挡帧与轮廓或红色覆盖率不符")
    intervals = []
    for i, occluded in enumerate(hidden):
        if occluded:
            if i == 0 or not hidden[i-1]:
                intervals.append([i, i])
            else:
                intervals[-1][1] = i
    require(len(intervals) == 2 and 0 < intervals[0][1] < peak < intervals[1][0] < len(frames)-1
            and min(measured[[0, peak, -1]]) > .90, "未观测到往返两次遮挡与重现")
    partial = (measured > .1) & (measured < .9)
    for (start, end), left, right in zip(intervals, (0, peak), (peak, len(frames)-1), strict=True):
        require(partial[left:start].any() and partial[end+1:right].any(), "缺少进入或离开前景的部分遮挡")
    return dict(mode="moving", samples=len(metrics), gain=driver["gain"], max_proxy_error_u=max(deviation),
                full_occlusion_intervals=[dict(start=frames[a]["frame"], end=frames[b]["frame"],
                                               reentry=frames[b+1]["frame"]) for a, b in intervals],
                fully_hidden=int(hidden.sum()), partial_10_90=int(partial.sum()),
                max_reference_difference=ref_error, max_silhouette_difference=shape_error,
                max_projection_error_px=max(m["projection_error_px"] for m in metrics),
                max_fraction_error=error.max(), rms_fraction_error=np.sqrt(np.mean(error**2)), frames=metrics)


def wrist_camera(row, ref, name, width):
    camera = row[name]
    base = ref["main" if name == "main" else "control"]
    enabled = name in ("main", "control", "reference")
    require(camera["post_frame"] == row["frame"] and camera["target_enabled"]
            and camera["block_enabled"] == enabled and all(camera[key] == base[key] for key in
            ("id", "view", "projection", "pixel_rect", "roi", "mask", "near", "far")),
            "腕部采样跨帧、机位漂移或前景开关不符")
    if name != "main":
        background = [1, 1, 1, 1] if name == "white" else [0, 0, 0, 1]
        require(camera["background"] == background, "控制镜头底色错误")
    cover, block = footprint(row, "block", camera)
    view = np.asarray(camera["view"])
    projection = np.asarray(camera["projection"])
    rect = np.asarray(camera["pixel_rect"])
    eye = view @ [*row["wrist"], 1]
    clip = projection @ eye
    xy = rect[:2] + (1 + clip[:2]/clip[3])*rect[2:]/2
    x, y, w, h = camera["roi"]
    depth = -eye[2]
    error = distance(xy, camera["target"][:2])
    require(block["max_depth_u"] < depth < camera["far"] and abs(depth-camera["target"][2]) < 1e-5
            and error < .002 and np.all(np.abs(xy-[x+w/2, y+h/2]) <= .501)
            and w == h == 2*round(width*rect[3]*projection[1, 1]/(4*depth)) and w >= 8,
            "腕骨投影、前景深度或区域尺寸不符")
    _, _, pixels = classify_rgb(camera)
    return pixels, cover, max(error, block["projection_error_px"])


def wrist_sweep(rows, frames, info, metrics):
    spec = one(rows, "event", "wrist_sweep")
    binding = one(rows, "event", "binding")
    chain = one(rows, "event", "chain")
    poses = [r for r in rows if r["event"] == "pose"]
    nodes = chain["nodes"]
    require(binding["actor"] == info["actor"] and binding["active_fk"] == [1]
            and binding["mask"] == 9 and binding["fk"] and binding["fk_component"] and binding["rot_enabled"]
            and binding["bone_active"] and not binding["ik"] and not binding["ik_component"]
            and binding["path"] + "/cf_j_forearm01_R/cf_j_hand_R" == info["path"]
            and [n["name"] for n in nodes] == ["cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R"],
            "右上臂身体 FK 绑定不符")
    require((spec["limit_deg"], spec["step_deg"], spec["samples"], spec["yaw_deg"]) == (20, 2, 41, 8),
            "扫动实验参数不符")
    steps = [*range(-20, 21, 2), *range(18, -21, -2)]
    n = len(steps)
    require(len(poses) == len(frames) == n+3 and np.all(np.diff([r["frame"] for r in frames[:n]]) == 1)
            and np.all(np.diff([r["frame"] for r in frames[n-1:]]) > 0)
            and [r["stage"] for r in frames] == ["sweep"]*n + ["a", "b", "a_return"],
            "连续 FK 采样或机位对照缺帧")
    first = frames[0]
    rest = np.asarray([node["local"] for node in nodes])
    parent = np.asarray(chain["parent"])
    for pose, row, metric, degrees in zip(poses, frames, metrics, steps+[0]*3, strict=True):
        require(pose["stage"] == row["stage"] and pose["frame"] == row["frame"]
                and pose["actor"] == info["actor"] and pose["requested"] == degrees
                and not pose["playing"] and pose["tracks"] == 0 and pose["wrist"] == row["wrist"]
                and pose["wrist_matrix"] == row["world"] and row["block"] == first["block"],
                "姿态与采样错位、存在活动轨道或前景移动")
        # 从原始局部矩阵和请求角度重建骨链，避免用实测腕点预测自身。
        expected = guide_rotation(np.add(binding["initial"], [0, 0, degrees]))
        local = rest[0].copy()
        local[:3, :3] = expected.as_matrix()*nodes[0]["scale"]
        upper = parent @ local
        forearm = upper @ rest[1]
        wrist = forearm @ rest[2]
        fk_error = distance(wrist[:3, 3], row["wrist"])
        angle_error = max(angle(expected.as_quat(), q) for q in (pose["local"], guide_rotation(pose["guide"]).as_quat()))
        require(angle_error < .001 and fk_error < 1e-5 and distance(forearm[:3, 3], row["arm"]) < 1e-5
                and np.allclose(upper, pose["world"], atol=1e-5, rtol=0)
                and np.allclose(wrist, row["world"], atol=1e-5, rtol=0), "扫动 FK 或腕部世界矩阵不符")
        main, control = row["main"], row["control"]
        require(all(row[name][k] == first[name][k] for name in ("main", "control")
                    for k in ("id", "pixel_rect", "mask", "near", "far"))
                and main["projection"] == first["main"]["projection"]
                and (row["stage"] == "b" or main["view"] == first["main"]["view"])
                and distance(np.linalg.inv(main["view"])[:3, 3], np.linalg.inv(control["view"])[:3, 3]) < 1e-5
                and distance(control["target"][:2], np.array(control["pixel_rect"][2:])/2) < .002,
                "主镜头漂移或同光心控制镜头未对准手腕")
        metric.update(stage=row["stage"], shoulder_z_deg=degrees, fk_error_u=fk_error, angle_error_deg=angle_error)

    main_a, main_b, main_return = [np.asarray(row["main"]["view"]) for row in frames[n:]]
    delta = Rotation.from_matrix(main_b[:3, :3].T @ main_a[:3, :3]).as_rotvec(degrees=True)
    shift = distance(np.linalg.inv(main_b)[:3, 3], np.linalg.inv(main_a)[:3, 3])
    fractions = np.array([m["visible_fraction"] for m in metrics])
    predictions = np.array([m["predicted_fraction"] for m in metrics])
    require(distance(delta, [0, spec["yaw_deg"], 0]) < .001 and shift > 0
            and np.array_equal(main_return, main_a)
            and all(distance(row["wrist"], info["wrist"]) < 1e-5 for row in frames[n:])
            and fractions[n] == fractions[n+2] == 0 and fractions[n+1] > .95
            and np.array_equal(fractions == 0, predictions == 0),
            "定姿机位 A/B/A 未形成遮挡、显露、再次遮挡对照")
    for m in metrics:
        if m["main_predicted_px"] == m["main_area_px"]:
            require(m["main_red_px"] > .8*m["main_area_px"], "主画面全遮挡时未见红色前景")
        if m["main_predicted_px"] == 0:
            require(m["main_red_px"] < .5*m["main_area_px"], "主画面恢复后仍以红色为主")
    hidden = fractions[:n] == 0
    partial = (.1 < fractions[:n]) & (fractions[:n] < .9)
    intervals = []
    for left, right in ((0, 20), (20, 40)):
        indices = np.flatnonzero(hidden[left:right+1]) + left
        require(len(indices) and np.all(np.diff(indices) == 1) and min(fractions[left], fractions[right]) > .95
                and partial[left:indices[0]].any() and partial[indices[-1]+1:right].any(),
                "往返扫动缺少连续全遮挡、过渡或重现")
        start, end = indices[0], indices[-1]
        intervals.append(dict(start=frames[start]["frame"], end=frames[end]["frame"],
                              reentry=frames[end+1]["frame"], reentry_fraction=fractions[end+1]))
    return dict(mode="wrist_sweep", bone=info["bone"], width_u=info["width_u"], samples=n,
                fully_hidden=int(hidden.sum()), partial_10_90=int(partial.sum()), full_occlusion_intervals=intervals,
                view_yaw_deg=delta[1], camera_displacement_u=shift, view_fractions=fractions[n:].tolist(),
                max_fk_error_u=max(m["fk_error_u"] for m in metrics),
                max_angle_error_deg=max(m["angle_error_deg"] for m in metrics),
                max_projection_error_px=max(m["projection_error_px"] for m in metrics),
                max_fraction_error=float(np.max(np.abs(fractions-predictions))),
                max_repeat_error=float(np.max(np.abs(fractions[:n]-fractions[:n][::-1]))), frames=metrics)


def luma8(pixels):
    return float(pixels.mean(axis=0) @ [.2126, .7152, .0722])


def wrist_character(rows, frames, sweep=False, lighting=False):
    info = one(rows, "event", "occlusion_character")
    first = frames[0]
    width = info["width_u"]
    require(info["preset"] == "ill_Default_Female" and info["bundle"] == "custom/presets_f_00.unity3d"
            and info["bone"] == "cf_j_hand_R" and info["path"].endswith("/cf_j_forearm01_R/cf_j_hand_R")
            and info["active_fk"] == [1] and info["fk"] and not info["ik"] and info["skins"]
            and info["shader"] == "Unlit/Color" and info["color"] == [.85, 0, 0, 1]
            and abs(width-.4*distance(info["wrist"], info["arm"])) < 1e-6,
            "默认人物、身体 FK、腕部骨链或前景材质不符")
    require(all(skin["id"] != info["block"] and all(first[key]["mask"] & (1 << skin["layer"])
                for key in ("main", "control")) for skin in info["skins"]), "人物渲染层或身份不符")
    measurements = []
    for row in frames:
        require(row["block_restored"] and row["block"]["renderer"] == info["block"]
                and row["actor"] == info["actor"] and row["guide"] == info["guide"]
                and distance(np.asarray(row["world"])[:3, 3], row["wrist"]) < 1e-5,
                "腕部骨点漂移、身份异常或前景未恢复")
        ref = row if sweep else first
        main, outline, main_error = wrist_camera(row, ref, "main", width)
        masked, cover, control_error = wrist_camera(row, ref, "control", width)
        black, _, black_error = wrist_camera(row, ref, "black", width)
        white, _, white_error = wrist_camera(row, ref, "white", width)
        # 黑白底切换时颜色稳定的像素算作不透明区域，抗锯齿边缘单独列出。
        delta = np.abs(white-black)
        opaque = delta.max(axis=2) <= 8
        background = delta.min(axis=2) >= 247
        require(opaque.any() and background.any() and opaque[opaque.shape[0]//2, opaque.shape[1]//2],
                "腕骨中心缺少不透明像素或对照窗口无背景")
        same = np.abs(masked-black).max(axis=2) <= 8
        red = (masked[:, :, 0] > 100) & (masked[:, :, 1:].max(axis=2) < 25)
        visible = opaque & same
        predicted = opaque & ~cover
        control_diff = float(np.mean(red ^ cover))
        diff = float(np.sum(visible ^ predicted)/opaque.sum())
        require(control_diff <= .10 and diff < .05, "腕部前景轮廓或遮挡与独立投影不符")
        metric = dict(frame=row["frame"], main_predicted_px=int(outline.sum()), control_red_px=int(red.sum()),
            control_predicted_px=int(cover.sum()), control_difference=control_diff,
            opaque_px=int(opaque.sum()), background_px=int(background.sum()),
            edge_px=int((~opaque & ~background).sum()), visible_px=int(visible.sum()),
            visible_fraction=float(visible.sum()/opaque.sum()), predicted_visible_px=int(predicted.sum()),
            predicted_fraction=float(predicted.sum()/opaque.sum()), silhouette_difference=diff,
            projection_error_px=max(main_error, control_error, black_error, white_error))
        if sweep:
            # 主画面中人物也在移动，红色像素仅用于核对整框前景变化。
            metric.update(main_red_px=row["main"]["red"], main_area_px=outline.size)
        else:
            if row is first:
                baseline, reference, initial = main, opaque, black
            require(distance(row["arm"], info["arm"]) < 1e-5 and distance(row["wrist"], info["wrist"]) < 1e-5
                    and np.array_equal(opaque, reference) and np.max(np.abs(initial-black)) <= 8,
                    "静态人物或无前景控制画面漂移")
            changed = np.abs(main-baseline).max(axis=2) > 24
            mismatch = changed ^ outline
            metric.update(main_changed_px=int(changed.sum()), main_difference=float(np.mean(mismatch)))
            if lighting:
                # 基线和当前读数都饱和时，RGB 差分可能丢失对比。保留原始差异和受影响的数量。
                clipped = (main.max(axis=2) == 255) & (baseline.max(axis=2) == 255)
                require((~clipped).any(), "主镜头整框双帧饱和")
                metric.update(main_both_clipped_px=int(clipped.sum()),
                              main_evaluable_difference=float(np.mean(mismatch[~clipped])))
                mismatch = mismatch[~clipped]
            require(np.mean(mismatch) <= .10, "主镜头前景轮廓与独立投影不符")
        if lighting:
            metric.update(clear_luma=luma8(black[opaque]),
                          visible_luma=luma8(masked[visible]) if visible.any() else None,
                          clipped_px=int(np.count_nonzero(black[opaque].max(axis=1) == 255)),
                          main_patch_luma=luma8(main.reshape(-1, 3)))
        measurements.append(metric)
    if sweep:
        return wrist_sweep(rows, frames, info, measurements)
    stages = {row["stage"]: m for row, m in zip(frames, measurements, strict=True)}
    require(stages["open"]["visible_fraction"] > .95 and .2 < stages["partial"]["visible_fraction"] < .8
            and stages["blocked"]["visible_px"] == stages["blocked"]["predicted_visible_px"] == 0
            and stages["reopen"]["visible_fraction"] > .95
            and stages["reopen"]["main_changed_px"] <= baseline.shape[0]*baseline.shape[1]*.05,
            "腕部区域缺少部分遮挡、完全遮挡或恢复")
    return dict(mode="character", bone=info["bone"], width_u=width, main_roi=first["main"]["roi"],
                control_roi=first["control"]["roi"], stages=stages,
                max_projection_error_px=max(s["projection_error_px"] for s in stages.values()),
                max_fraction_error=max(abs(s["visible_fraction"]-s["predicted_fraction"]) for s in stages.values()))


def check_lighting_geometry(row, frames, j):
    require(row["block"] == frames[j]["block"] and row["world"] == frames[0]["world"]
            and all(row[cam][key] == frames[0][cam][key] for cam in ("main", "control")
                    for key in ("id", "view", "projection", "mask", "pixel_rect", "roi", "near", "far")),
            "跨测光条件前景、腕部姿态或机位变化")


def lighting_pixels(frames, results):
    # 用所有条件共同的不透明且未饱和像素复算，避免亮度上限掩盖差异。
    black = np.stack([classify_rgb(row["black"])[2] for row in frames[::4]])
    white = np.stack([classify_rgb(row["white"])[2] for row in frames[::4]])
    opaque = np.abs(white-black).max(axis=3) <= 8
    common = opaque.all(axis=0) & (black.max(axis=(0, 3)) < 255)
    require(common.any(), "跨条件控制画面缺少共同测量区域")
    unclipped = {k: luma8(pixels[common]) for k, pixels in zip(results, black, strict=True)}
    return black, opaque, int(common.sum()), unclipped


def character_lighting(rows, frames):
    header = one(rows, "event", "wrist_character_light")
    restore = one(rows, "event", "character_lamp_restore")
    actor = one(rows, "event", "occlusion_character")
    lamps = [r for r in rows if r["event"] == "character_lamp"]
    before = header["before"]
    require(header["color_space"] == "Linear" and not header["srgb"] and before["active"]
            and before["type"] == "Directional" and before["intensity"] == before["studio"]["intensity"]
            and before["color"] == before["studio"]["color"] and before["enabled"]
            and any(before["mask"] & (1 << r["layer"]) for r in actor["skins"]),
            "角色光初始状态、色彩空间或接收层不符")
    require(header["frame"] < frames[0]["frame"] and restore["frame"] > frames[-1]["frame"]
            and restore["after"] == before, "清场后角色光状态未恢复")
    initial = before["intensity"]
    phases = dict(native=initial, off=initial, minimum=.1, quarter=.25, half=.5, one=1, maximum=2,
                  off_return=initial, restored=initial)
    order = ["open", "partial", "blocked", "reopen"]
    require(len(lamps) == len(frames) == len(order)*len(phases)
            and [r["stage"] for r in frames] == order*len(phases)
            and np.all(np.diff([r["frame"] for r in frames]) > 0), "角色光强度或遮挡采样不完整")
    results = {}
    for i, (phase, intensity) in enumerate(phases.items()):
        offset = i*len(order)
        enabled = phase not in ("off", "off_return")
        expected = dict(before, enabled=enabled, intensity=intensity, studio=dict(before["studio"], intensity=intensity))
        group = frames[offset:offset+len(order)]
        for j, row in enumerate(group):
            lamp = lamps[offset+j]
            require(lamp["phase"] == phase and lamp["stage"] == row["stage"] and lamp["frame"] == row["frame"]
                    and lamp["state"] == expected and lamp["front_material"] == lamps[0]["front_material"],
                    "角色光身份、开关、强度、光轴、材质或帧序不符")
            check_lighting_geometry(row, frames, j)
        result = wrist_character(rows, group, lighting=True)
        results[phase] = dict(enabled=enabled, intensity=intensity, stages=result["stages"])

    return character_light_metrics(actor, before, frames, results, "wrist_character_light")


def character_light_metrics(actor, before, frames, results, mode):
    black, opaque, count, unclipped = lighting_pixels(frames, results)
    # 高强度可能使边缘像素在黑白底均饱和。统计全部像素的判据变化，另以固定交集核验。
    shared = opaque.all(axis=0)
    changed = np.sum(opaque ^ opaque[0], axis=(1, 2))
    require(changed.max() < .01*opaque[0].sum(), "腕部不透明区域漂移")
    fractions = []
    for i, result in enumerate(results.values()):
        measured = []
        for row in frames[i*4:i*4+4]:
            masked, clear = [classify_rgb(row[key])[2] for key in ("control", "black")]
            match = np.abs(masked-clear).max(axis=2) <= 8
            measured.append(float(match[shared].mean()))
        result["common_visibility"] = measured
        fractions.append([m["visible_fraction"] for m in result["stages"].values()])
    values = {name: result["stages"]["open"]["clear_luma"] for name, result in results.items()}
    require(abs(unclipped["native"]-unclipped["restored"]) <= 1
            and np.max(np.abs(black[0]-black[-1])) <= 8, "角色光初值未恢复")
    if "off_return" in results:
        require(abs(unclipped["off"]-unclipped["off_return"]) <= 1
                and np.max(np.abs(black[1]-black[-2])) <= 8, "关灯读数未恢复")
    fixed = [r["common_visibility"] for r in results.values()]
    require(np.ptp(fixed, axis=0).max() < .05, "固定腕部区域跨光照可见率超差")
    metrics = [m for r in results.values() for m in r["stages"].values()]
    return dict(mode=mode, bone=actor["bone"], width_u=actor["width_u"], samples=len(frames),
                component=before["component"], type=before["type"], mask=before["mask"],
                main_roi=frames[0]["main"]["roi"], control_roi=frames[0]["control"]["roi"],
                clear_luma=values, common_unclipped_px=count, common_unclipped_luma=unclipped,
                common_opaque_px=int(shared.sum()), max_opaque_change_px=int(changed.max()),
                max_visibility_spread=float(np.ptp(fractions, axis=0).max()),
                max_common_visibility_spread=float(np.ptp(fixed, axis=0).max()),
                max_projection_error_px=max(m["projection_error_px"] for m in metrics),
                max_fraction_error=max(abs(m["visible_fraction"]-m["predicted_fraction"]) for m in metrics),
                restored=True, phases=results)


def ambient_expected(before, phase):
    character = dict(before["character"], enabled=not phase.startswith("off_"))
    expected = dict(before, character=character)
    if phase in ("shadow_off", "shadow_on") or phase.startswith(("none_", "soft_")):
        shadow = phase == "shadow_on" or phase.startswith("soft_")
        character.update(shadows="Soft" if shadow else "None", studio=dict(character["studio"], shadow=shadow))
    elif phase.endswith(("_black", "_gray")):
        color = [0, 0, 0, 1] if phase.endswith("_black") else [.5, .5, .5, 1]
        expected.update(ambient_mode="Flat", ambient=color, sky=color)
    elif phase.endswith(("_zero", "_full")):
        depth = 0 if phase.endswith("_zero") else 1
        expected.update(shadow_depth=depth, shader_color=[*before["shadow_color"][:3], 1-depth])
    return expected


def check_shadow_geometry(rows, frames, lamps, actor, light, results):
    samples = [r for r in rows if r["event"] == "shadow_geometry"]
    require(len(samples) == len(frames) and one(rows, "event", "shadow_restore")["caster_destroyed"],
            "投影体缺少几何记录或清场后仍残留")
    base = samples[0]["caster"]
    layer = frames[0]["block"]["layer"]
    require(base["mode"] == "ShadowsOnly" and base["active"] and base["receive"]
            and base["material"] == lamps[0]["reference_material"] and 0 < base["strength"] <= 1
            and base["box"]["layer"] == layer and base["box"]["renderer"] != actor["block"]
            and all(base["box"]["renderer"] != item["id"] for item in actor["skins"]),
            "投影体、接收体或阴影强度不符")
    axes = np.array(light["world"])[:3, :3]
    eye = np.linalg.inv(frames[0]["control"]["view"])[:3, 3]
    wrist = np.array(actor["wrist"])
    target = frames[2]["block"]
    midpoint = (wrist+target["center"])/2
    width = actor["width_u"]
    side = distance(wrist, target["center"]) + 8*width
    require(np.allclose(axes.T @ axes, np.eye(3), atol=1e-5, rtol=0)
            and distance(axes[:, 2], base["forward"]) < 1e-5
            and distance(eye, wrist) < base["distance"]
            and distance(target["center"], eye+.9*(wrist-eye)) < 1e-5,
            "角色灯光轴、阴影距离或参照位置不符")
    signs = np.array([[1 if i & bit else -1 for bit in (1, 2, 4)] for i in range(8)])
    offsets = (signs * [side, side, width] / 2) @ axes.T
    # 在平行光坐标系检查投影体是否同时覆盖腕骨中心与整块漫反射参照。
    receivers = np.vstack([wrist, target["corners"]])
    for row, lamp, geom in zip(frames, lamps, samples, strict=True):
        phase = lamp["phase"]
        miss = "_miss" in phase
        hit = "_hit" in phase
        state = geom["caster"]
        box = state["box"]
        require(geom["frame"] == row["frame"] and geom["stage"] == row["stage"] and geom["phase"] == phase
                and state == dict(base, enabled=hit or miss, box=box)
                and box["renderer"] == base["box"]["renderer"] and box["layer"] == layer,
                "投影体身份、帧序、开关或阴影参数变化")
        center = midpoint - side*axes[:, 2] + (2*side if miss else 0)*axes[:, 0]
        require(distance(box["center"], center) < 1e-5
                and np.allclose(box["corners"], center+offsets, atol=1e-5, rtol=0),
                "投影体尺寸、旋转或位置不符")
        local = (receivers-box["center"]) @ axes
        inside = np.abs(local[:, :2]).max(axis=1) < side/2
        require(np.all(local[:, 2] > width/2) and np.all(inside == (not miss)),
                "投影体未在光源侧或投影范围不符")
        results[phase].update(caster_enabled=state["enabled"], ray_hit=bool(state["enabled"] and inside.all()))
    return dict(caster=base["box"]["renderer"], caster_side_u=side, shadow_strength=base["strength"],
                shadow_distance_u=base["distance"], shadow_resolution=base["resolution"], caster_destroyed=True)


def outfit_lighting(rows, frames, lamps, actor, phases):
    info = one(rows, "event", "wrist_outfit")
    samples = [r for r in rows if r["event"] == "outfit_material"]
    require(info["actor"] == actor["actor"] and info["category"] == 109 and info["slot"] == 4
            and info["id"] == min(k for k in info["choices"] if k > 0)
            and info["slots"] and len(samples) == len(phases), "手套类别、选择或采样不符")
    skins = {item["id"]: item["layer"] for item in actor["skins"]}
    for slot in info["slots"]:
        require(slot["enabled"] and slot["active"] and slot["layer"] == skins.get(slot["renderer"])
                and len(slot["materials"]) == slot["submeshes"] > 0,
                "手套蒙皮、子网格或原始材质不符")
    first = samples[0]
    flat_id = first["flat_slots"][0]["materials"][0]["id"]
    diffuse_id = lamps[0]["reference_material"]
    require(flat_id != diffuse_id and all(m["id"] not in (flat_id, diffuse_id)
            for slot in info["slots"] for m in slot["materials"]), "对照材质与原材质身份冲突")
    images = {}
    for phase, row, sample in zip(phases, frames[::4], samples, strict=True):
        require(sample["phase"] == phase and sample["frame"] == row["frame"]
                and sample["native_slots"] == sample["restored_slots"] == info["slots"]
                and sample["color"] == lamps[0]["reference_color"] and sample["tag_color"] == [1, 1, 1, 1],
                "手套记录跨帧、材质颜色不符或未恢复")
        for key, shader, material in (("flat_slots", "Unlit/Color", flat_id),
                                      ("diffuse_slots", "Legacy Shaders/Diffuse", diffuse_id)):
            require(sample[key] == first[key] and len(sample[key]) == len(info["slots"]), "手套对照槽位漂移")
            for slot, original in zip(sample[key], info["slots"], strict=True):
                require(slot == dict(original, materials=slot["materials"])
                        and len(slot["materials"]) == slot["submeshes"]
                        and all(m["id"] == material and m["shader"] == shader for m in slot["materials"]),
                        "手套几何或替代材质不符")
        pixels = {"native": classify_rgb(row["black"])[2]}
        for name in ("hidden", "diffuse", "flat", "white_tag", "restored"):
            pixels[name] = wrist_camera(dict(row, black=sample[name]), row, "black", actor["width_u"])[0]
        require(np.abs(pixels["native"]-pixels["restored"]).max() <= 8, "手套复原图像漂移")
        images[phase] = pixels
    # 双色标记取同一手套网格的完整覆盖像素，隐藏对照排除原材质透明区域。
    base = images["native"]
    tagged = (base["white_tag"]-base["flat"]).min(axis=2) > 100
    interior = tagged & (base["white_tag"].min(axis=2) == 255)
    support = interior.copy()
    modes = ("native", "diffuse", "flat")
    for row, image in zip(frames[::4], images.values(), strict=True):
        mask = (image["white_tag"]-image["flat"]).min(axis=2) > 100
        require(np.array_equal(mask, tagged) and np.array_equal(mask & (image["white_tag"].min(axis=2) == 255), interior),
                "手套标记范围变化")
        support &= np.abs(classify_rgb(row["white"])[2]-image["native"]).max(axis=2) <= 8
        support &= np.abs(image["native"]-image["hidden"]).max(axis=2) > 8
        for key in modes:
            support &= image[key].max(axis=2) < 255
    require(support.sum() >= 16, "手套缺少共同可测像素")
    luma = {key: {phase: luma8(image[key][support]) for phase, image in images.items()} for key in modes}
    require(np.ptp(list(luma["flat"].values())) <= 1, "手套无光材质随光照漂移")
    for start, end in (("native", "restored"), ("none_clear", "none_hit"), ("soft_clear", "soft_miss"),
                       ("soft_miss", "soft_miss_return"), ("soft_hit", "soft_hit_return")):
        require(all(abs(luma[k][start]-luma[k][end]) <= 1 for k in modes), "手套材料对照或复测超差")
    require(luma["diffuse"]["soft_clear"] > luma["diffuse"]["off_clear"]+1
            and luma["diffuse"]["soft_miss"] > luma["diffuse"]["soft_hit"]+1,
            "手套漫反射直接光或阴影正对照不足")
    return dict(id=info["id"], name=info["name"], slots=info["slots"], tagged_px=int(tagged.sum()),
                interior_px=int(interior.sum()), common_unclipped_px=int(support.sum()), luma=luma,
                light_gain={k: v["soft_clear"]-v["off_clear"] for k, v in luma.items()},
                shadow_delta={k: v["soft_hit"]-v["soft_miss"] for k, v in luma.items()},
                restored=True)


def ambient_lighting(rows, frames, shadow=False):
    mode = "shadow" if shadow else "ambient"
    header = one(rows, "event", "wrist_"+mode)
    restore = one(rows, "event", mode+"_restore")
    actor = one(rows, "event", "occlusion_character")
    before = header["before"]
    light = before["character"]
    require(header["color_space"] == "Linear" and not header["srgb"] and light["active"] and light["enabled"]
            and light["type"] == "Directional" and light["intensity"] == light["studio"]["intensity"]
            and light["color"] == light["studio"]["color"]
            and light["shadows"] == ("Soft" if light["studio"]["shadow"] else "None")
            and any(light["mask"] & (1 << r["layer"]) for r in actor["skins"])
            and light["mask"] & (1 << frames[0]["block"]["layer"]), "角色光、色彩空间或接收层不符")
    require(before["scene_shadows"] and before["quality_shadows"] != "Disable"
            and 0 <= before["shadow_depth"] <= 1
            and np.allclose(before["shader_color"], [*before["shadow_color"][:3], 1-before["shadow_depth"]],
                            atol=1e-6, rtol=0), "阴影开关或全局阴影颜色初值不符")
    require(header["frame"] < frames[0]["frame"] and restore["frame"] > frames[-1]["frame"]
            and restore["after"] == before, "清场后角色光、环境或阴影未恢复")
    lamps = [r for r in rows if r["event"] == mode+"_lamp"]
    outfit = any(r["event"] == "wrist_outfit" for r in rows)
    require(outfit == (rows[0].get("study") == "wrist-outfit") and (not outfit or shadow),
            "着装实验与采集类型不符")
    if shadow:
        phases = ["native", "none_clear", "none_hit", "soft_clear", "soft_miss", "soft_hit",
                  "soft_miss_return", "soft_hit_return", "restored"]
        if outfit:
            phases.insert(1, "off_clear")
    else:
        phases = ["native", "shadow_off", "shadow_on", "shade_zero", "shade_full", "on_black",
                  "on_gray", "off_black", "off_gray", "off_zero", "off_full", "restored"]
    order = ["open", "partial", "blocked", "reopen"]
    require(len(lamps) == len(frames) == len(order)*len(phases)
            and [r["stage"] for r in frames] == order*len(phases)
            and np.all(np.diff([r["frame"] for r in frames]) > 0), "环境与阴影采样不完整")
    results, reference, clear = {}, {}, {}
    for i, phase in enumerate(phases):
        offset = i*len(order)
        group = frames[offset:offset+len(order)]
        expected = ambient_expected(before, phase)
        for j, row in enumerate(group):
            lamp = lamps[offset+j]
            require(lamp["phase"] == phase and lamp["stage"] == row["stage"] and lamp["frame"] == row["frame"]
                    and lamp["state"] == expected, "角色光、环境、阴影或帧序不符")
            require(lamp["front_material"] == lamps[0]["front_material"] != lamp["reference_material"]
                    and lamp["reference_material"] == lamps[0]["reference_material"]
                    and lamp["reference_shader"] == "Legacy Shaders/Diffuse"
                    and np.allclose(lamp["reference_color"], [.32, .32, .32, 1], atol=1e-6, rtol=0),
                    "前景或漫反射对照材质漂移")
            check_lighting_geometry(row, frames, j)
            if row["stage"] == "blocked":
                require(isinstance(lamp["reference"], dict), "缺少漫反射对照")
                pixels, cover, _ = wrist_camera(dict(row, reference=lamp["reference"]), row, "reference", actor["width_u"])
                require(cover.all() and pixels.max() < 255, "漫反射对照未覆盖采样框或饱和")
                reference[phase] = luma8(pixels.reshape(-1, 3))
            else:
                require(lamp["reference"] is None, "非全遮挡阶段误用漫反射对照")
        result = wrist_character(rows, group, lighting=True)
        clear[phase] = classify_rgb(group[0]["black"])[2]
        results[phase] = dict(enabled=expected["character"]["enabled"], shadows=expected["character"]["shadows"],
                              shadow_depth=expected["shadow_depth"], ambient_mode=expected["ambient_mode"],
                              ambient=expected["ambient"], stages=result["stages"])
    require(abs(reference["native"]-reference["restored"]) <= 1, "漫反射对照未恢复")
    summary = character_light_metrics(actor, light, frames, results, "wrist_"+mode)
    common = summary["common_unclipped_luma"]
    if shadow:
        summary.update(check_shadow_geometry(rows, frames, lamps, actor, light, results))
        if outfit:
            summary.update(mode="wrist_outfit", outfit=outfit_lighting(rows, frames, lamps, actor, phases))
        for start, end in (("none_clear", "none_hit"), ("soft_clear", "soft_miss"),
                           ("soft_miss", "soft_miss_return"), ("soft_hit", "soft_hit_return")):
            require(abs(reference[start]-reference[end]) <= 1 and abs(common[start]-common[end]) <= 1
                    and np.max(np.abs(clear[start]-clear[end])) <= 8, "阴影空白对照或重复采样超差")
        require(max(reference["soft_hit"], reference["soft_hit_return"]) + 1 <
                min(reference["soft_miss"], reference["soft_miss_return"], reference["soft_clear"]),
                "软阴影未在漫反射参照上形成可复测的正对照")
        pairs = (("none_clear", "none_hit"), ("soft_clear", "soft_miss"), ("soft_miss", "soft_hit"),
                 ("soft_miss_return", "soft_hit_return"), ("none_hit", "soft_hit"))
    else:
        require(reference["on_gray"] > reference["on_black"] and reference["off_gray"] > reference["off_black"],
                "漫反射对照未响应环境色")
        pairs = (("shadow_off", "shadow_on"), ("shade_zero", "shade_full"), ("off_zero", "off_full"),
                 ("on_black", "on_gray"), ("off_black", "off_gray"))
    comparisons = {}
    for start, end in pairs:
        comparisons[start+"_to_"+end] = dict(common_luma_delta=common[end]-common[start],
            reference_luma_delta=reference[end]-reference[start],
            max_clear_channel_change=int(np.abs(clear[end]-clear[start]).max()),
            max_visibility_delta=float(np.max(np.abs(np.subtract(results[end]["common_visibility"],
                                                                 results[start]["common_visibility"])))))
    return dict(summary, reference_luma=reference, comparisons=comparisons)


def wrist_lighting(rows, frames):
    info = one(rows, "event", "wrist_light")
    actor = one(rows, "event", "occlusion_character")
    lamps = [r for r in rows if r["event"] == "wrist_lamp"]
    readings = [r for r in rows if r["event"] == "scene_light"]
    require(info["color_space"] == "Linear" and not info["srgb"] and info["reference_shader"] == "Legacy Shaders/Diffuse"
            and np.allclose(info["reference_color"], [.32, .32, .32, 1], atol=1e-6, rtol=0)
            and info["reference_material"] != info["front_material"], "漫反射对照材质或色彩空间异常")
    require([(r["id"], r["layer"]) for r in info["receivers"]] == [(r["id"], r["layer"]) for r in actor["skins"]]
            and {r["layer"] for r in info["receivers"]} == {10, 11}
            and frames[0]["block"]["layer"] == 10, "蒙皮或正对照层不符")
    native = info["native_mask"]
    layer10, layer11 = 1 << 10, 1 << 11
    neither = native & ~(layer10 | layer11)
    require(native == (neither | layer11), "默认聚光灯掩码未构成单独第 11 层对照")
    cycle = dict(native=native, neither=neither, layer10=neither | layer10, both=native | layer10, restored=native)
    extended = "dim_intensity" in info
    masks = cycle
    if extended:
        require(info["dim_intensity"] == .35, "弱光设置不符")
        masks = dict(off=native, **cycle, **{"dim_"+name: mask for name, mask in cycle.items()}, off_return=native)
    stages = ["open", "partial", "blocked", "reopen"]
    require(len(lamps) == len(readings) == len(frames) == len(masks)*len(stages)
            and [r["stage"] for r in frames] == stages*len(masks)
            and np.all(np.diff([r["frame"] for r in frames]) > 0), "灯光和遮挡样本不完整")
    require(all(readings[0][key][attr] == value for key in ("studio", "unity")
                for attr, value in (("range", 6), ("angle", 42), ("shadow", False), ("color", [1, 1, 1, 1]))),
            "聚光灯范围、锥角、阴影或颜色不符")
    results = {}
    for i, (name, mask) in enumerate(masks.items()):
        offset = i*len(stages)
        group = frames[offset:offset+len(stages)]
        result = wrist_character(rows, group, lighting=True)
        enabled = not name.startswith("off")
        intensity = .35 if name.startswith("dim_") else 1.4
        for j, row in enumerate(group):
            lamp = lamps[offset+j]
            light = readings[offset+j]
            stage = row["stage"]
            require(lamp["phase"] == name and lamp["stage"] == stage and light["stage"] == name + "_" + stage
                    and lamp["frame"] == light["frame"] == row["frame"] and lamp["mask"] == light["mask"] == mask
                    and lamp["lamp"] == light["component"] == info["lamp"]
                    and lamp["front_material"] == info["front_material"], "灯、前景材质、帧序或掩码不符")
            require(light["active"] and light["type"] == "Spot" and light["target"] == "All"
                    and all(light[k] == readings[0][k] for k in ("key", "world"))
                    and all(light[key] == dict(readings[0][key], enabled=enabled, intensity=intensity)
                            for key in ("studio", "unity")),
                    "聚光灯状态或机位变化")
            world = np.array(light["world"])
            to_wrist = np.subtract(row["wrist"], lamp["position"])
            require(distance(world[:3, 3], lamp["position"]) < 1e-5
                    and distance(world[:3, 2]/np.linalg.norm(world[:3, 2]), lamp["forward"]) < 1e-5
                    and distance(to_wrist, np.multiply(lamp["forward"], 1.65)) < 1e-5,
                    "聚光灯光轴或距离不符")
            check_lighting_geometry(row, frames, j)
            if stage == "blocked":
                require(isinstance(lamp["reference"], dict), "缺少漫反射对照")
                pixels, cover, _ = wrist_camera(dict(row, reference=lamp["reference"]), row, "reference", actor["width_u"])
                require(cover.all() and pixels.max() < 255, "漫反射对照未覆盖采样框或饱和")
                positive = luma8(pixels.reshape(-1, 3))
            else:
                require(lamp["reference"] is None, "非全遮挡阶段误用漫反射对照")
        results[name] = dict(mask=mask, enabled=enabled, intensity=intensity, reference_luma=positive, stages=result["stages"])
    black, opaque, count, unclipped = lighting_pixels(frames, results)
    require(np.all(opaque == opaque[0]), "掩码切换时腕部不透明区域漂移")
    max_channel_change = int(np.abs(black - black[0]).max())
    values = {k: r["stages"]["open"]["clear_luma"] for k, r in results.items()}
    control = {k: r["reference_luma"] for k, r in results.items()}
    gains = {}
    for prefix in (["", "dim_"] if extended else [""]):
        start, off, ten, both, end = [prefix+k for k in cycle]
        require(min(control[ten], control[both]) > max(control[start], control[off], control[end])
                and abs(control[start]-control[end]) <= 1 and abs(values[start]-values[end]) <= 1,
                "漫反射正对照未受光或恢复亮度超差")
        gains[prefix+"mask"] = dict(layer10=values[ten]-values[off], layer11=values[start]-values[off],
                                    both=values[both]-values[off], reference=control[ten]-control[off])
    if extended:
        require(abs(values["off"]-values["off_return"]) <= 1 and abs(control["off"]-control["off_return"]) <= 1,
                "关灯基线未恢复")
        gains["from_off"] = dict(native=values["native"]-values["off"], dim=values["dim_native"]-values["off"])
    visible = np.array([[row["visible_fraction"] for row in r["stages"].values()] for r in results.values()])
    require(np.max(np.abs(visible[0]-visible[-1])) < .01, "恢复灯光后可见率超差")
    metrics = [m for r in results.values() for m in r["stages"].values()]
    return dict(mode="wrist_light", bone=actor["bone"], width_u=actor["width_u"], samples=len(frames),
                main_roi=frames[0]["main"]["roi"], control_roi=frames[0]["control"]["roi"],
                masks=masks, clear_luma=values, reference_luma=control, gains=gains,
                common_unclipped_px=count, common_unclipped_luma=unclipped,
                max_clear_channel_change=max_channel_change,
                max_visibility_spread=float(np.ptp(visible, axis=0).max()),
                max_projection_error_px=max(m["projection_error_px"] for m in metrics),
                max_fraction_error=max(abs(m["visible_fraction"]-m["predicted_fraction"]) for m in metrics),
                phases=results)


def occlusion_study(rows):
    before = one(rows, "event", "scene_before")
    after = one(rows, "event", "scene_restore")
    require(all(before[k] == after[k] for k in ("keys", "root_keys", "slots", "current", "tracks", "camera_id", "fov_deg"))
            and all(np.allclose(before[k], after[k], atol=1e-5, rtol=0) for k in ("world_to_camera", "projection")),
            "场景或机位没有恢复")
    frames = [r for r in rows if r["event"] == "occlusion_area"]
    require(frames, "缺少遮挡采样")
    ref = frames[0]
    main, control = ref["main"], ref["control"]
    centers = [np.linalg.inv(cam["view"])[:3, 3] for cam in (main, control)]
    require(main["id"] == before["camera_id"] != control["id"] and distance(*centers) < 1e-5,
            "主镜头与控制镜头身份或光心不符")
    character = any(r["event"] == "occlusion_character" for r in rows)
    moving = any(r["event"] == "occlusion_motion" for r in rows)
    require(not (character and moving), "遮挡试验类型冲突")
    environment = [r for r in rows if r["event"] in ("wrist_ambient", "wrist_shadow")]
    if environment:
        require(character and len(environment) == 1
                and not any(r["event"] in ("wrist_sweep", "wrist_light", "wrist_character_light")
                            for r in rows), "环境与腕部实验冲突")
        return ambient_lighting(rows, frames, shadow=environment[0]["event"] == "wrist_shadow")
    if any(r["event"] == "wrist_character_light" for r in rows):
        require(character and not any(r["event"] in ("wrist_sweep", "wrist_light") for r in rows),
                "角色光与腕部实验冲突")
        return character_lighting(rows, frames)
    if any(r["event"] == "wrist_light" for r in rows):
        require(character and not any(r["event"] == "wrist_sweep" for r in rows), "腕部测光与人物实验冲突")
        return wrist_lighting(rows, frames)
    if any(r["event"] == "wrist_sweep" for r in rows):
        require(character, "腕部运动缺失人物绑定")
        return wrist_character(rows, frames, sweep=True)
    if not character:
        require(ref["target"]["renderer"] != ref["block"]["renderer"] and
                abs(main["projection"][1][1]-control["projection"][1][1]) < 1e-5, "渲染器或垂直视角不符")
        if moving:
            return moving_study(rows, frames)
    require([r["stage"] for r in frames] == ["open", "partial", "blocked", "reopen"]
            and np.all(np.diff([r["frame"] for r in frames]) > 0), "采样阶段不完整")
    for row in frames:
        require((character or row["target"] == ref["target"]) and row["block"]["renderer"] == ref["block"]["renderer"]
                and np.allclose(np.subtract(row["block"]["corners"], row["block"]["center"]),
                                np.subtract(ref["block"]["corners"], ref["block"]["center"]), atol=1e-5, rtol=0),
                "目标或前景几何变化")
    require(distance(ref["block"]["center"], frames[-1]["block"]["center"]) < 1e-5, "前景未归位")
    if character:
        return wrist_character(rows, frames)
    result = {key: measure(frames, key) for key in ("main", "control")}
    result["max_camera_difference"] = max(abs(result["main"]["stages"][stage]["visible_fraction"]
                                               - result["control"]["stages"][stage]["visible_fraction"])
                                          for stage in result["main"]["stages"])
    require(result["max_camera_difference"] < .05, "双相机可见率相差超过 5 个百分点")
    return result


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_bytes().splitlines()]
    print(json.dumps(occlusion_study(rows), ensure_ascii=False, indent=2, allow_nan=False))
