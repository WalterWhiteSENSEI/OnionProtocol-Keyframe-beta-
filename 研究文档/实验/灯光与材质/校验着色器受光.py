"""复核同一渲染器的 ME 着色器绑定、聚光灯掩码和线性测光。"""
from math import isclose

from 复算掩码与贴图撤销 import require, stages


REQUESTED = "Az/StandardItemCutout"
PACKAGE = "[Acezen][KK] Az.Shader.Standard v5.6.0.zipmod"
BINDING = ("renderer", "material", "shader", "shader_id", "supported", "color", "base_color")


def gray(color):
    return color is not None and len(color) == 4 and color[3] == 1 and all(
        isclose(channel, .18, abs_tol=1e-6) for channel in color[:3])


def registration(rows):
    registry, = [r for r in rows if r["event"] == "shader_registry"]
    missing = [r for r in rows if r["event"] == "shader_missing"]
    require(registry["requested"] == REQUESTED and
            (REQUESTED in registry["az_names"]) == registry["registered"], "ME 注册名或清单不符")
    if registry["loaded"]:
        require(registry["registered"] and registry["shader"] and registry["shader_id"] and
                type(registry["supported"]) is bool, "着色器加载记录不完整")
    else:
        require(all(registry[k] is None for k in ("shader", "shader_id", "supported")), "未加载却有着色器读数")

    reason = None
    if registry["controller"] is None:
        reason = "controller_missing"
    elif not registry["registered"]:
        reason = "unregistered"
    elif not registry["loaded"]:
        reason = "unloaded"
    elif registry["shader"] != REQUESTED:
        reason = "name_mismatch"
    elif not registry["supported"]:
        reason = "unsupported"
    elif missing:
        reason = "binding_mismatch"
    require([(r["requested"], r["reason"]) for r in missing] ==
            ([(REQUESTED, reason)] if reason else []), "缺失原因与注册表不符")
    return registry, reason


def measure(patch):
    n = patch["n"]
    require((patch["x"], patch["y"], n) == (42, 42, 144), "测光区域变化")
    clipped = patch["clipped"]
    sums = patch["rgb_sum"]
    require(type(clipped) is int and 0 <= clipped <= n and len(sums) == 3 and
            all(type(c) is int and 0 <= c <= 254 * n + clipped for c in sums) and
            sum(sums) >= 255 * clipped, "RGB 读数或饱和计数越界")
    r, g, b = sums
    return (2126 * r + 7152 * g + 722 * b) / (10000 * n)


def meter_passes(rows, states, bound):
    groups = {name: states[name] for name in ("initial", "native") if name in states}
    if bound:
        groups["az"] = states["applied"]
    groups["restored"] = states["restored"]
    order = " ".join(f"{group}_mask_{step}" for group in groups for step in ("base", "include", "restore"))
    meters = stages(rows, "meter", order)
    lights = stages(rows, "scene_light", order)
    source = next(iter(groups))
    first = meters[source + "_mask_base"]
    spot = lights[source + "_mask_base"]
    bit = 1 << first["layer"]
    native = first["native_mask"]
    masks = [native, native | bit, native]
    require(not native & bit and spot["type"] == "Spot" and spot["active"] and
            spot["target"] == first["studio_target"] == "All" and
            first["color_space"] == "Linear" and not first["srgb"], "初始光照条件不符")
    settings = dict(enabled=True, shadow=False, intensity=1.4, range=6, angle=42, color=[1] * 4)
    for side in ("studio", "unity"):
        require(all(spot[side][k] == v for k, v in settings.items()), side + " 聚光灯设置不符")
    require(abs(first["distance"] - 1) < 1e-5 and abs(first["angle"]) < .01, "测光点偏离灯轴")
    controls = ("renderer", "layer", "native_mask", "target", "studio_target", "studio_target_id",
                "draw_target", "view", "projection", "distance", "angle", "color_space", "srgb")
    light_fields = ("key", "component", "type", "active", "target", "world", "studio", "unity")
    result = {}
    for group, state in groups.items():
        patches = []
        previous = state["frame"]
        for step, expected in zip(("base", "include", "restore"), masks, strict=True):
            name = f"{group}_mask_{step}"
            meter, light = meters[name], lights[name]
            require(previous < meter["frame"] == light["frame"] and meter["mask"] == light["mask"] == expected
                    and meter["target_bit"] == meter["meter_mask"] == bit, name + " 错帧或掩码错误")
            previous = meter["frame"]
            require(all(meter[k] == first[k] for k in controls) and
                    all(light[k] == spot[k] for k in light_fields), name + " 灯或测光条件变化")
            require(all(meter[k] == state[k] for k in BINDING), name + " 渲染器绑定与材质快照不一致")
            patches.append(meter["patch"])
        require(patches[0] == patches[2], group + " 掩码恢复后读数变化")
        values = [measure(p) for p in patches]
        clipped = [p["clipped"] for p in patches]
        # 饱和会截断亮度，保留观测值，但不把相同的截顶值判成无响应。
        result[group] = dict(shader=state["shader"], shader_id=state["shader_id"], color=state["color"],
                             base_color=state["base_color"], linear_luma_8bit=values, clipped=clipped,
                             gain=None if any(clipped) else values[1] - values[0])
    for step in ("base", "include", "restore"):
        require(meters[source + "_mask_" + step]["patch"] == meters["restored_mask_" + step]["patch"],
                "恢复材质后 RGB 或饱和计数变化")
    return dict(layer=first["layer"], studio_target=first["studio_target"], masks=masks, passes=result)


def shader_study(rows):
    profile = rows[0]["profile"]
    hashes = rows[0]["sha256"]
    require(profile in ("精简", "骨骼插件与Az") and
            (PACKAGE in hashes) == ("KKABMX.dll" in hashes) == (profile == "骨骼插件与Az"), "插件与配置不符")
    registry, reason = registration(rows)
    attempted = reason in (None, "binding_mismatch")
    dim = registry.get("dim", False)
    order = "native applied removed restored" if attempted else "native restored"
    states = stages(rows, "shader_state", "initial " + order if dim else order)
    original = states["initial"] if dim else states["native"]
    require(original["supported"] and original["shader"] != REQUESTED and original["me_shader"] is None and
            original["me_original"] is None, "起始材质已有覆盖或不受支持")
    require(all(s["key"] == original["key"] and s["renderer"] == original["renderer"]
                for s in states.values()), "受光对象发生变化")
    fields = (*BINDING, "render_queue", "me_shader", "me_original")
    require(all(states["restored"][k] == original[k] for k in fields), "原始材质绑定或属性未恢复")
    if dim:
        require(original["color"] == [1] * 4 and gray(states["native"]["color"]) and
                all(states["native"][k] == original[k] for k in fields if k != "color"),
                "原生着色器的低色值对照异常")
    removed = removed_shader = removed_queue = None
    if attempted:
        applied = states["applied"]
        bound = (applied["me_shader"] == applied["shader"] == REQUESTED and applied["supported"] and
                 applied["shader_id"] == registry["shader_id"])
        require(bound == (reason is None), "ME 记录、注册表与实际着色器不符")
        if bound:
            require(applied["me_original"] == original["shader"], "ME 记录的原着色器不符")
            if dim:
                require(gray(applied["base_color"]) and gray(applied["color"]), "Az 低色值未写入")
        after = states["removed"]
        removed = after["me_shader"] is None and after["me_original"] is None
        removed_shader = all(after[k] == original[k] for k in ("shader", "shader_id"))
        removed_queue = after["render_queue"] == original["render_queue"]
    return dict(profile=profile, dim=dim, requested=REQUESTED, registered=registry["registered"], loaded=registry["loaded"],
                supported=registry["supported"], bound=reason is None, missing_reason=reason,
                az_names=registry["az_names"], me_removed=removed, removed_shader_restored=removed_shader,
                render_queues={name: state["render_queue"] for name, state in states.items()},
                removed_queue_restored=removed_queue,
                restored=True, **meter_passes(rows, states, reason is None))
