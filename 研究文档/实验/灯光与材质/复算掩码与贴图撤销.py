"""只读复核 06、07 实机原始事件。运行时 ID 仅在同一实例存活期内比较。"""
import hashlib
import json
from pathlib import Path


DATA = Path(__file__).resolve().parents[2] / "实验数据" / "实机采集"
ME_SHA256 = "03a848eb008133c911c3bf8093ca766ff000586cd832aa2994ea46370a2c93f3"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_events(folder):
    path = DATA / folder
    raw = (path / "observations.jsonl").read_bytes()
    meta = json.loads((path / "summary.json").read_text(encoding="utf-8-sig"))
    require(hashlib.sha256(raw).hexdigest() == meta["sha256"], folder + " 原始事件哈希变化")
    rows = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines()]
    require(rows[0]["sha256"]["KK_MaterialEditor.dll"] == ME_SHA256, folder + " 插件版本变化")
    require(rows[1]["unity"] == "5.6.2f1", folder + " 引擎版本变化")
    require(all(r["session"] == meta["session"] for r in rows[1:]), folder + " 会话混杂")
    return rows


def stages(rows, event, names):
    selected = [r for r in rows if r["event"] == event]
    require([r["stage"] for r in selected] == names.split(), event + " 阶段不符")
    return {r["stage"]: r for r in selected}


def check_light(scene, joint, meter):
    reload_lights = stages(scene, "scene_light", "prepared loaded follow")
    require(reload_lights["prepared"]["component"] != reload_lights["loaded"]["component"],
            "重载后灯组件未重建")
    joint_lights = stages(joint, "scene_light", "original prepared loaded midpoint removed")
    names = "native_off native_on off low high far away repeat off_end"
    lights = stages(meter, "scene_light", names)
    patches = stages(meter, "meter", names)
    samples = [*reload_lights.values(), *joint_lights.values(), *lights.values()]
    settings = {(r["type"], r["target"], r["mask"]) for r in samples}
    require(settings == {("Spot", "All", 2064)}, "聚光灯目标或掩码变化")
    mask = lights["high"]["mask"]
    layers = [i for i in range(32) if mask & (1 << i)]
    print(f"聚光灯 {len(samples)} 条，掩码 {mask}，包含层 {layers}")

    luminance = {}
    for name, row in patches.items():
        light = lights[name]
        state = light["unity"]
        patch = row["patch"]
        require(row["frame"] == light["frame"] and light["active"], name + " 采样错帧或灯失活")
        require(row["color_space"] == "Linear" and not row["srgb"] and
                row["shader"] == "Legacy Shaders/Diffuse", name + " 采样条件变化")
        require(patch["n"] == 144 and patch["clipped"] == 0, name + " 区域大小或饱和变化")
        r, g, b = patch["rgb_sum"]
        luminance[name] = (0.2126 * r + 0.7152 * g + 0.0722 * b) / patch["n"]
        included = row["layer"] in layers
        in_cone = row["angle"] <= state["angle"] / 2 and row["distance"] <= state["range"]
        expected = state["enabled"] and included and in_cone
        baseline = "native_off" if name.startswith("native") else "off"
        require(row["layer"] == patches[baseline]["layer"], name + " 基线跨层")
        gain = luminance[name] - luminance[baseline]
        require(gain > 0 if expected else gain == 0, name + " 受光判定与增量不符")
        print(f"{name:12} layer={row['layer']}  Y={luminance[name]:.4f}  ΔY={gain:.4f}")

    require(luminance["high"] == luminance["repeat"], "重复测量变化")
    require(lights["high"]["unity"] == lights["far"]["unity"], "远近光参数不一致")
    ratio = (luminance["far"] - luminance["off"]) / (luminance["high"] - luminance["off"])
    ideal = (patches["high"]["distance"] / patches["far"]["distance"]) ** 2
    print(f"远近净响应比 {ratio:.6f}，理想点光参考 {ideal:.6f}")


def check_material(cutoff, joint, repair):
    pairs = stages(cutoff, "me_pair", "before changed loaded removed")
    for name, row in pairs.items():
        left, right = sorted(row["objects"], key=lambda obj: obj["position"][0])
        value = 0.625 if name in {"changed", "loaded"} else 0.5
        require(row["property"] == "Cutoff" and left["slot"]["value"] == value and
                right["slot"]["value"] == 0.5, name + " 浮点属性或对照变化")

    slots = stages(joint, "slot_control", "before changed removed")["changed"]["slots"]
    a, b = slots
    require(a["key"] == b["key"] and a["instance"] != b["instance"] and
            a["slot"] != b["slot"] and a["color"] == b["color"] and
            a["override"] == b["override"] == [0.25, 0.75, 0.5, 1], "同名槽颜色联动变化")

    cases = stages(joint, "joint", "original prepared loaded midpoint removed")
    trial = stages(repair, "texture_restore", "initial changed removed repaired")
    for label, events, field, first, changed in (
        ("重载后", cases, "materials", "original", "loaded"),
        ("同场景", trial, "slots", "initial", "changed"),
    ):
        target = {name: row[field][0] for name, row in events.items()}
        original = target[first]["texture"]
        edited = target[changed]["texture"]
        removed = target["removed"]
        require(target[first]["me_texture"] is None and edited == target[changed]["me_texture"],
                label + " ME 写入异常")
        require(edited["left"] != original["left"] and edited["right"] != original["right"],
                label + " 贴图采样缺少对比")
        require(removed["instance"] == target[changed]["instance"] and
                removed["me_texture"] is None and removed["texture"] == edited, label + " 撤销行为变化")
        require(all(row[field][1]["texture"] == original and row[field][1]["me_texture"] is None
                    for row in events.values()), label + " 对照贴图变化")
        print(f"{label}移除覆盖，ME 为空，材质仍引用 {edited['id']}，左右样本与编辑后相同")

    require(trial["initial"]["slots"] == trial["repaired"]["slots"], "修复后两槽与初始值不符")
    print("原纹理回写后两对象记录与初始一致。Cutoff 独立恢复，同名双槽颜色联动。")


if __name__ == "__main__":
    scene = read_events("06 场景重载/场景持久化")
    cutoff = read_events("06 场景重载/材质持久化")
    meter = read_events("07 联合标定/切镜与光照")
    joint = read_events("07 联合标定/多人物整场景")
    repair = read_events("07 联合标定/贴图恢复")
    check_light(scene, joint, meter)
    check_material(cutoff, joint, repair)
