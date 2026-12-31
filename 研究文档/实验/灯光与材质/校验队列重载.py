"""核对 ME 队列、贴图 UV 的跨重载还原及 ShaderSwapper 对照。"""
from pathlib import Path
import sys

from 复算掩码与贴图撤销 import ME_SHA256, require, stages
from 校验着色器受光 import PACKAGE, REQUESTED

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "场景持久化"))
from 校验场景持久化 import card_audit, check_cleanup

PLUS = "xukmi/MainItemStudioAlphaPlus"


def uv_submeshes_study(rows):
    from 校验联合实验 import pattern

    require(rows[0]["profile"] == "精简" and rows[0]["sha256"]["KK_MaterialEditor.dll"] == ME_SHA256,
            "多子网格 ME 环境不符")
    fixture, = [r for r in rows if r["event"] == "uv_submeshes"]
    require(fixture["bundle"] == "studio/00.unity3d" and fixture["asset"] == "p_koi_stu_con08_00" and
            fixture["mesh"] == "o_koi_stu_con08_00" and fixture["indices"] == [582, 21, 6] and
            fixture["resource"] == [5, 24, 258] and fixture["mesh_id"],
            "原生资源或三子网格索引不符")
    modes = "native slot0 slot1 slot2"
    passes = stages(rows, "uv_submesh_pass", modes)
    restored = stages(rows, "uv_submesh_restore", modes)
    steps = ("before", "changed", "removed", "repaired", "restored")
    order = [mode + "_" + step for mode in passes for step in steps]
    states = stages(rows, "uv_state", " ".join(["initial", *order]))
    initial = states["initial"]
    slots = initial["slots"]
    require(len(slots) == 6 and not initial["records"] and initial["frame"] == fixture["frame"],
            "原生材质初值不符")
    materials = [s["appearance"] for s in slots]
    ids = [m["instance"] for m in materials]
    names = [m["name"].replace(" (Instance)", "") for m in materials]
    keys = [m["key"] for m in materials]
    require(ids[:3] == fixture["materials"] and set(ids[:3]).isdisjoint(ids[3:]) and
            ids[0] != ids[1] != ids[2] and keys == [keys[0]] * 3 + [keys[3]] * 3 and keys[0] != keys[3] and
            names == ["m_koi_stu_con00_00", "m_koi_stu_con01_00", "m_koi_stu_con00_00"] * 2 and
            [m["slot"] for m in materials] == [0, 1, 2] * 2 and
            [s["position"][0] for s in slots] == [-2] * 3 + [2] * 3 and
            all(s["resource"] == fixture["resource"] for s in slots) and slots[0]["renderer"] == fixture["renderer"],
            "道具键、原生槽位或材质绑定异常")
    for field in ("object", "renderer"):
        require(slots[0][field] != slots[3][field] and
                [s[field] for s in slots] == [slots[0][field]] * 3 + [slots[3][field]] * 3,
                "原生道具或渲染器绑定异常")
    textures = [m["texture"] for m in materials]
    require(all(m["texture"] and not pattern(m["texture"]) and m["me_texture"] is None for m in materials) and
            textures[:3] == textures[3:] and textures[0] == textures[2] and textures[0]["id"] != textures[1]["id"] and
            all(s["offset"] == [0, 0] and s["scale"] == [1, 1] and
                all(s[k] is None for k in ("me_offset", "me_offset_original", "me_scale", "me_scale_original"))
                for s in slots), "原生材质或 UV 已有覆盖")
    results = {}
    previous = initial["frame"]
    for mode, index, affected in (("native", 0, [0, 2]), ("slot0", 0, [0]), ("slot1", 1, [1]), ("slot2", 2, [2])):
        call = passes[mode]
        rename = mode != "native" and names[:3].count(names[index]) > 1
        copied = rename and ids[:3].count(ids[index]) > 1
        require(call["index"] == index and call["renamed"] is rename and call["copied"] is copied and
                (call["material"] not in ids if copied else call["material"] == ids[index]) and
                previous == call["frame"] == states[mode + "_before"]["frame"], mode + " 目标槽或临时材质错误")
        changed = states[mode + "_changed"]
        edited = changed["slots"][index]["appearance"]["texture"]
        record, = changed["records"]
        name = "KKAI_Submesh_" + str(index) if rename else names[index]
        uv = dict(offset=[.125, -.25], scale=[1.5, .75], offset_original=[0, 0], scale_original=[1, 1])
        require(pattern(edited) and edited["id"] not in {t["id"] for t in textures} and type(record["tex_id"]) is int and
                record == dict(key=keys[index], material=name, property="MainTex", tex_id=record["tex_id"], **uv),
                mode + " 测试贴图或 ME 记录不符")
        for step in steps:
            state = states[mode + "_" + step]
            require((step == "before" or previous < state["frame"]) and
                    (step == "changed" or not state["records"]), mode + " 采样顺序或 ME 撤销异常")
            previous = state["frame"]
            for j, (base, actual) in enumerate(zip(slots, state["slots"], strict=True)):
                expected = base.copy()
                appearance = materials[j].copy()
                if step != "restored" and j == index and rename:
                    appearance.update(name=name, instance=call["material"])
                if j in affected and step in ("changed", "removed"):
                    appearance["texture"] = edited
                    if step == "changed":
                        appearance["me_texture"] = edited
                        expected.update(offset=uv["offset"], scale=uv["scale"])
                        expected.update({"me_" + k: v for k, v in uv.items()})
                require(actual == dict(expected, appearance=appearance),
                        f"{mode} {step} 第 {j} 个材质的纹理、UV 或绑定错误")
        final = restored[mode]
        require(final["frame"] == previous and final["mesh_id"] == fixture["mesh_id"] and
                final["materials"] == ids[:3] and not final["copy_alive"] and not final["temporary_alive"],
                mode + " 原网格或材质数组未恢复")
        results[mode] = dict(target=index, changed=affected, renamed=rename, copied=copied)
    cleanup, = [r for r in rows if r["event"] == "texture_cleanup"]
    require(not cleanup["records"] and previous < cleanup["frame"], "多子网格清理失败")
    return dict(profile=rows[0]["profile"], asset=fixture["asset"], resource=fixture["resource"],
                submesh_indices=fixture["indices"], native_materials=names[:3], passes=results,
                removed_still_bound=True, original_bindings_restored=True, control_unchanged=True, remaining_records=0)


def uv_slots_study(rows):
    from 校验联合实验 import pattern

    require(rows[0]["profile"] == "精简" and rows[0]["sha256"]["KK_MaterialEditor.dll"] == ME_SHA256,
            "同名槽位 ME 环境不符")
    fixture, = [r for r in rows if r["event"] == "uv_slots"]
    released, = [r for r in rows if r["event"] == "uv_slots_cleanup"]
    cleanup, = [r for r in rows if r["event"] == "texture_cleanup"]
    steps = ("before", "uv", "changed", "removed", "repaired", "undo", "restored")
    order = [mode + "_" + step for mode in ("same", "isolated") for step in steps]
    states = stages(rows, "uv_state", " ".join(["initial", *order, "final"]))
    first, control = states["initial"]["slots"]
    left, sibling, right = states["same_before"]["slots"]
    base, copy, peer = (slot["appearance"] for slot in (first, sibling, control))
    require(first == left and control == right and first["position"][0] < 0 < control["position"][0] and
            first["resource"] == control["resource"] and first["object"] != control["object"] and
            fixture["renderer"] == first["renderer"] != control["renderer"] and
            fixture["key"] == base["key"] != peer["key"] and fixture["native_slots"] == fixture["submeshes"] == 1
            and fixture["target_slot"] == base["slot"] == 0 and fixture["temporary_slot"] == copy["slot"] == 1
            and fixture["copy"] == copy["instance"] and len({s["instance"] for s in (base, copy, peer)}) == 3,
            "临时双槽或旁观对象的原生绑定异常")
    name = base["name"].replace(" (Instance)", "")
    red = dict(id=fixture["temporary_texture"], size=[8, 8], left=[1, 0, 0, 1], right=[1, 0, 0, 1])
    require(copy["name"].replace(" (Instance)", "") == name == peer["name"].replace(" (Instance)", "") and
            copy == dict(base, name=copy["name"], instance=fixture["copy"], slot=1, texture=red) and
            sibling == dict(first, appearance=copy, offset=[-.375, .25], scale=[.5, 1.25]) and
            first["offset"] == [0, 0] and first["scale"] == [1, 1] and
            base["texture"] == peer["texture"] and base["texture"]["id"] != red["id"] and
            all(s["appearance"]["me_texture"] is None and all(s[k] is None for k in
                ("me_offset", "me_offset_original", "me_scale", "me_scale_original")) for s in (first, control)),
            "同名材质、独立底图或 UV 基线不符")
    require(not states["initial"]["records"] and states["initial"]["frame"] == fixture["frame"] and
            all(a["frame"] < b["frame"] for a, b in zip(states.values(), list(states.values())[1:])),
            "双槽初始记录或帧序异常")
    for mode in ("same", "isolated"):
        changed = states[mode + "_changed"]
        edited = changed["slots"][0]["appearance"]["texture"]
        record, = changed["records"]
        require(pattern(edited) and edited["id"] not in (red["id"], base["texture"]["id"]) and
                type(record["tex_id"]) is int, mode + " 缺少绿蓝测试图或 TexID")
        for step in steps:
            stage = mode + "_" + step
            target, other, observer = states[stage]["slots"]
            active = step in ("uv", "changed", "removed", "repaired")
            renamed = mode == "isolated" and step != "restored"
            material = "KKAI_UV_Target_0" if renamed else name
            fields = dict(offset=[.125, -.25], scale=[1.5, .75],
                          offset_original=first["offset"], scale_original=first["scale"])
            expected = [dict(key=base["key"], material=material, property="MainTex",
                             tex_id=record["tex_id"] if step == "changed" else None, **fields)] if active else []
            require(states[stage]["records"] == expected and observer == control, stage + " ME 记录或旁观对象变化")
            for index, (original, actual) in enumerate(((first, target), (sibling, other))):
                if index == 1 and mode == "isolated":
                    require(actual == sibling, stage + " 独立名称未隔离副槽")
                    continue
                appearance = original["appearance"].copy()
                if renamed:
                    appearance["name"] = material
                if step in ("changed", "removed") or (index == 1 and step in ("repaired", "undo")):
                    appearance["texture"] = edited
                if step == "changed":
                    appearance["me_texture"] = edited
                expected_slot = dict(original, appearance=appearance)
                if active:
                    expected_slot.update(offset=fields["offset"], scale=fields["scale"])
                    expected_slot.update({"me_" + k: v for k, v in fields.items()})
                if step == "undo":
                    expected_slot.update(offset=first["offset"], scale=first["scale"])
                require(actual == expected_slot, stage + " 实材、UV 或 ME 查询不符，槽 " + str(index))
    require(states["final"]["slots"] == [first, control] and not states["final"]["records"] and
            states["final"]["frame"] == released["frame"] < cleanup["frame"] and not cleanup["records"] and
            released["slots"] == [base["instance"]] and
            not any(released[k] for k in ("sibling_alive", "copy_alive", "texture_alive")), "原始槽位或清场未恢复")
    return dict(profile=rows[0]["profile"], native_slots=fixture["native_slots"], submeshes=fixture["submeshes"],
                temporary_slot=fixture["temporary_slot"], target_slot=fixture["target_slot"],
                same_name_changed_slots=[0, 1], same_name_undo_restored_sibling=False,
                sibling_uv_before=[sibling["offset"], sibling["scale"]],
                sibling_uv_after_undo=[states["same_undo"]["slots"][1][k] for k in ("offset", "scale")],
                snapshot_restored=True, isolated_changed_slots=[0], isolated_undo_restored=True,
                control_unchanged=True, native_slots_restored=True, remaining_records=0)


def uv_rebind(previous, loaded, reference):
    # 每次加载只从新对象取得绑定 ID，材质属性仍以原场景为准。
    appearance = loaded["appearance"]
    base = dict(previous["appearance"], key=appearance["key"], instance=appearance["instance"], texture=reference)
    return dict(previous, object=loaded["object"], renderer=loaded["renderer"], appearance=base)


def uv_donor_evidence(rows, states, source, generations):
    donor, = [r for r in rows if r["event"] == "uv_donor"]
    deleted, = [r for r in rows if r["event"] == "uv_donor_deleted"]
    target, peer = states["removed"]["slots"]
    appearance = donor["appearance"]
    control = peer["appearance"]
    keys = sorted([target["appearance"]["key"], control["key"]])
    require(states["removed"]["frame"] < donor["frame"] == source["frame"] < states["borrowed"]["frame"]
            < deleted["frame"] < states["repaired"]["frame"] and
            donor["keys"] == sorted(keys + [appearance["key"]]) and appearance["key"] not in keys and
            donor["resource"] == target["resource"] and donor["position"][0] > peer["position"][0] and
            all(donor[k] == peer[k] for k in ("offset", "scale")) and
            all(donor[k] not in {s[k] for s in generations} for k in ("object", "renderer")) and
            appearance["instance"] not in {s["appearance"]["instance"] for s in generations},
            "供体并非重载后独立新建的同款道具")
    require(appearance == dict(control, key=source["key"], instance=source["material"], texture=source["texture"])
            and source["renderer"] == donor["renderer"] and source["target"] == target["appearance"]["key"]
            and source["texture"] == dict(control["texture"], id=source["texture"]["id"])
            and source["texture"] == states["borrowed"]["slots"][0]["appearance"]["texture"]
            and source["texture"] == states["repaired"]["slots"][0]["appearance"]["texture"],
            "供体实材、原图签名或目标修复来源错误")
    record, = states["removed"]["records"]
    require(donor["records"] == [{k: record[k] for k in ("key", "material", "property", "tex_id")}] and
            deleted["key"] == appearance["key"] and not deleted["object_alive"] and not deleted["renderer_alive"]
            and deleted["keys"] == deleted["roots"] == keys, "供体有额外记录或删除后残留")
    patches = stages(rows, "uv_patch", " ".join(states))
    for stage, sample in patches.items():
        slot = states[stage]["slots"][0]
        require(sample["frame"] == states[stage]["frame"] and sample["renderer"] == slot["renderer"] and
                sample["material"] == slot["appearance"]["instance"] and
                all(sample[k] == patches["initial"][k] for k in ("view", "projection")) and
                sample["patch"]["x"] == sample["patch"]["y"] == 32 and
                sample["patch"]["n"] == sample["patch"]["clipped"] == 1024, stage + " 取景或渲染绑定错误")
    rgb = {stage: sample["patch"]["rgb_sum"] for stage, sample in patches.items()}
    full = 1024 * 255
    for stage, channels in rgb.items():
        expected = [0, 0, full] if stage in ("changed", "reloaded", "removed") else [full] * 3
        require(channels == expected, stage + " 中心采样未呈现预期的蓝色测试图或白色原图")
    return dict(source="temporary_donor", donor_deleted=True, rendered_rgb_sum=rgb)


def uv_reload_evidence(rows, path, states):
    cards = queue_cards(rows, path, states, uv=True)
    generations = [slot for stage in ("initial", "reloaded", "verified") for slot in states[stage]["slots"]]
    require(all(len({s[k] for s in generations}) == 6 for k in ("object", "renderer")) and
            len({s["appearance"]["instance"] for s in generations}) == 6, "两次重载未重建所有对象、渲染器和材质")
    source, = [r for r in rows if r["event"] == "uv_source"]
    result = dict(cards=cards, generations=3, source_texture_id=source["texture"]["id"],
                  restored_after_reload=True, uv_after_reload=True)
    if "borrowed" in states:
        return result | uv_donor_evidence(rows, states, source, generations)
    target, peer = states["removed"]["slots"]
    control = peer["appearance"]
    require(states["removed"]["frame"] == source["frame"] < states["repaired"]["frame"] and
            source["target"] == target["appearance"]["key"] and source["key"] == control["key"] and
            source["renderer"] == peer["renderer"] and source["material"] == control["instance"] and
            source["texture"] == control["texture"] == states["repaired"]["slots"][0]["appearance"]["texture"],
            "修复来源与当前场景旁观方块不符")
    return result | dict(source="reloaded_peer")


def uv_study(rows, path=None):
    from 校验联合实验 import pattern

    require(rows[0]["sha256"]["KK_MaterialEditor.dll"] == ME_SHA256, "ME 版本不符")
    with_swap = rows[0]["profile"] == "ShaderSwapper"
    order = "initial existing changed " + ("swapped restored " if with_swap else "") + "removed repaired offset_removed final"
    reload = any(r["event"] == "persistence_card" or
                 (r["event"] == "uv_state" and r["stage"] == "reloaded") for r in rows)
    if reload:
        require(not with_swap and path is not None, "UV 重载需要精简环境及两张场景卡")
        donor = any(r["event"] == "uv_donor" for r in rows)
        order = ("initial existing changed reloaded removed " + ("borrowed " if donor else "") +
                 "repaired verified offset_removed final")
    states = stages(rows, "uv_state", order)
    initial, peer = states["initial"]["slots"]
    base = initial["appearance"]
    control = peer["appearance"]
    original = base["texture"]
    require(initial["position"][0] < 0 < peer["position"][0] and initial["resource"] == peer["resource"] and
            all(initial[k] != peer[k] for k in ("object", "renderer")) and
            all(base[k] != control[k] for k in ("key", "instance")) and
            all(base[k] == control[k] for k in ("slot", "name", "shader", "texture")) and
            base["texture"] and not pattern(base["texture"]) and control["me_texture"] is None,
            "方块、材质槽或共同原图不符")
    offset, scale = [0.125, -0.25], [1.5, 0.75]
    fields = ("offset", "offset_original", "scale", "scale_original")
    require(all(initial[k] == peer[k] != value for k, value in (("offset", offset), ("scale", scale))) and
            all(peer["me_" + k] is None for k in fields), "UV 对照初值不符")
    edited = states["changed"]["slots"][0]["appearance"]["texture"]
    require(pattern(edited) and edited["id"] != base["texture"]["id"], "缺少绿蓝测试纹理")
    changed_record, = states["changed"]["records"]
    require(type(changed_record["tex_id"]) is int, "测试纹理缺少 ME TexID")
    removed = states["removed"]["slots"][0]["appearance"]["texture"]
    previous_frame = rows[1]["frame"]
    for stage, row in states.items():
        target, other = row["slots"]
        if stage in ("reloaded", "verified"):
            reference = other["appearance"]["texture"]
            require(reference == dict(original, id=reference["id"]) and
                    target["appearance"]["key"] != other["appearance"]["key"], stage + " 旁观原图或对象键错误")
            initial = uv_rebind(initial, target, reference)
            peer = uv_rebind(peer, other, reference)
            base = initial["appearance"]
            if stage == "reloaded":
                edited = target["appearance"]["texture"]
                changed_record, = row["records"]
                require(pattern(edited) and edited["id"] != reference["id"] and
                        type(changed_record["tex_id"]) is int, "第一张卡未恢复测试纹理")
        if stage == "removed":
            require(removed in (edited, base["texture"]), "移除后出现未知贴图")
        if stage == "borrowed":
            base = dict(base, texture=target["appearance"]["texture"])
        require(row["frame"] > previous_frame and other == peer, stage + " 采样帧或旁观方块不符")
        previous_frame = row["frame"]
        has_scale = stage not in ("initial", "final")
        has_offset = has_scale and stage != "offset_removed"
        uv = dict(offset=offset if has_offset else None, offset_original=initial["offset"] if has_offset else None,
                  scale=scale if has_scale else None, scale_original=initial["scale"] if has_scale else None)
        overridden = stage in ("changed", "swapped", "restored", "reloaded")
        current = removed if stage == "removed" else edited if overridden else base["texture"]
        appearance = dict(base, texture=current, me_texture=edited if overridden else None,
                          shader=PLUS if stage == "swapped" else base["shader"])
        expected = dict(initial, appearance=appearance, offset=uv["offset"] or initial["offset"],
                        scale=uv["scale"] or initial["scale"])
        expected.update({"me_" + k: value for k, value in uv.items()})
        require(target == expected, stage + " 渲染器材质、实际 UV 或 ME 查询不符")
        records = []
        if has_scale:
            records.append(dict(key=base["key"], material=base["name"].replace(" (Instance)", ""),
                                property="MainTex", tex_id=changed_record["tex_id"] if overridden else None,
                                **uv))
        require(row["records"] == records, stage + " ME 贴图、UV 及其底值记录不符")
    cleanup, = [r for r in rows if r["event"] == "texture_cleanup"]
    require(cleanup["frame"] > previous_frame and not cleanup["records"], "ME 贴图或 UV 残留")
    restored = states["repaired"]["slots"][0]["appearance"]["texture"]
    result = dict(profile=rows[0]["profile"], original_offset=initial["offset"], original_scale=initial["scale"],
                  existing_offset=offset, existing_scale=scale, removed_still_visible=removed == edited,
                  original_id=original["id"], restored_id=restored["id"],
                  uv_preserved=True, independent_undo=True, control_unchanged=True, remaining_records=0)
    if with_swap:
        result["swapper"] = swapper_study(rows, states)
    if reload:
        result.update(uv_reload_evidence(rows, path, states))
    return result


def swapper_study(rows, uv_states=None):
    hashes = rows[0]["sha256"]
    expected_files = {
        "KK_MaterialEditor.dll": ME_SHA256,
        "KK_ShaderSwapper.dll": "bd736615c2ac1e6f7101693856f542cd75639290e4bc185acecb768d05edb87e",
        "shader_swapper_plus_normal.xml": "c5a29595a0a6b447eb0b89587d06f46c9f2a3b2073f39a73b7db974c7610642b",
        "[xukmi][KK] Vanilla Plus v1.7.2.zipmod": "e3ca6f8244166c2dd8b5cfa193ce14ffedaff8fd1871c5844adbe951c7d3dd88",
        PACKAGE: "020113d85359e63ac01775191425316e34fb1a436a21d7467a80ae3160974787",
    }
    require(expected_files.items() <= hashes.items(), "ShaderSwapper、ME、映射表或着色器包版本不符")
    reg, = [r for r in rows if r["event"] == "swapper_registry"]
    require(reg["plugin"] == "com.deathweasel.bepinex.shaderswapper" and reg["plugin"] in rows[1]["plugins"]
            and reg["type"] == "KK_Plugins.ShaderSwapper" and reg["method"] == "UpdateItemShader"
            and reg["version"] == "1.8.1" and reg["auto"] is False and reg["tess"] in (None, 0)
            and reg["native_mapped"] and not reg["az_mapped"], "手动普通映射环境不符")
    native = "Shader Forge/main_item_studio_alpha"
    plus = PLUS
    shader_ids = {native: reg["native"], plus: reg["plus"], REQUESTED: reg["az"]}
    require(len(set(shader_ids.values())) == 3 and all(shader_ids.values()), "着色器实例不独立")
    order = (" ".join(uv_states) if uv_states else
             "initial swapped restored az az_normal az_force reset pending pending_normal pending_force final")
    states = stages(rows, "queue_state", order)
    extra = stages(rows, "swapper_state", order)
    calls = stages(rows, "swapper_call", "swapped" if uv_states else
                   "swapped az_normal az_force pending_normal pending_force")
    initial, control = states["initial"]["slots"]
    require(initial["position"][0] < 0 < control["position"][0] and
            all(initial[k] != control[k] for k in ("key", "object", "renderer", "material")) and
            all(initial[k] == control[k] for k in ("resource", "name", "slot", "shader", "render_queue")) and
            initial["shader"] == native and initial["render_queue"] == 4907 and
            initial["supported"] and control["supported"], "初始方块材质或队列异常")
    fields = ("me_shader", "me_original", "me_queue", "me_queue_original")
    require(all(control[k] is None for k in fields), "旁观材质已有覆盖")
    original_queue = states["swapped"]["slots"][0]["me_queue_original"]
    require(type(original_queue) is int, "缺少替换后 ME 队列底值")
    require(reg["frame"] <= states["initial"]["frame"], "插件登记晚于初值")
    before = rows[1]["frame"]
    queues = {}
    for stage, row in states.items():
        target, peer = row["slots"]
        if uv_states:
            uv = uv_states[stage]
            require(uv["frame"] == row["frame"], stage + " 着色器与 UV 采样帧不同")
            for slot, sample in zip(row["slots"], uv["slots"]):
                appearance = sample["appearance"]
                require(all(slot[k] == sample[k] for k in ("object", "renderer", "resource", "position", "render_queue"))
                        and all(slot[k] == appearance[k] for k in ("key", "slot", "name", "shader"))
                        and slot["material"] == appearance["instance"], stage + " 着色器与 UV 对象不是同一槽位")
        if stage in calls:
            call = calls[stage]
            require(call["force"] is stage.endswith("_force") and call["key"] == initial["key"]
                    and before <= call["frame"] < row["frame"], stage + " 调用对象、模式或帧序错误")
        require(before < row["frame"] == extra[stage]["frame"] and peer == control, stage + " 帧序或旁观对象变化")
        before = row["frame"]
        swapped = stage in ("swapped", "pending_force")
        az = stage in ("az", "az_normal", "az_force")
        pending = stage in ("pending", "pending_normal")
        actual = plus if swapped else REQUESTED if az else native
        override = plus if swapped else REQUESTED if az or pending else None
        queue = 2450 if az else initial["render_queue"]
        expected = (override, native if override else None, queue if swapped else None,
                    original_queue if swapped else None)
        require(target == dict(initial, shader=actual, render_queue=queue, **dict(zip(fields, expected))) and
                extra[stage]["shaders"] == [shader_ids[actual], reg["native"]], stage + " 渲染器绑定或 ME 查询错误")
        records = []
        if override:
            records.append(dict(key=target["key"], material=target["name"].replace(" (Instance)", ""),
                                shader=override, original_shader=native, queue=expected[2], original_queue=expected[3]))
        require(row["records"] == records, stage + " ME 列表与查询不符")
        floats = extra[stage]["floats"]
        if floats:
            edit, = floats
            require((swapped or stage == "az_force") and edit["key"] == target["key"] and
                    edit["material"] == records[0]["material"] and edit["property"] == "OutlineOn" and
                    float(edit["value"]) == 1, stage + " 额外浮点覆盖异常")
        queues[stage] = target["render_queue"]
    final, = [r for r in rows if r["event"] == "queue_cleanup"]
    require(final["frame"] > before and not final["records"] and not final["floats"], "ME 覆盖清理失败")
    if uv_states:
        return dict(version=reg["version"], auto_replace=reg["auto"], native=native, replacement=plus,
                    render_queues=queues, swap_queue_original=original_queue, texture_preserved=True,
                    uv_preserved=True, shader_restored=True)
    return dict(profile=rows[0]["profile"], version=reg["version"], auto_replace=reg["auto"],
                native=native, replacement=plus, render_queues=queues, swap_queue_original=original_queue,
                az_shader=REQUESTED, az_mapped=reg["az_mapped"], az_force_replaced=False,
                record_only_normal_replaced=False, record_only_force_replaced=True,
                float_edits={s: r["floats"] for s, r in extra.items() if r["floats"]},
                restored=True, control_unchanged=True, remaining_records=0)


def queue_cards(rows, path, states, uv=False):
    receipts = stages(rows, "persistence_card", "edited_saved edited_loaded restored_saved restored_loaded")
    cleanup = stages(rows, "persistence_state", "before edited_cleared restored_cleared restore")
    cards = {}
    for phase, filename, before, after in (
        ("edited", "贴图改动.png" if uv else "队列切换.png", "changed" if uv else "applied", "reloaded"),
        ("restored", "贴图还原.png" if uv else "队列还原.png", "repaired", "verified"),
    ):
        saved = receipts[phase + "_saved"]
        loaded = receipts[phase + "_loaded"]
        clear = phase + "_cleared"
        require(path.with_name(filename).is_file() and
                states[before]["frame"] == saved["frame"] < cleanup[clear]["frame"] <
                loaded["frame"] == states[after]["frame"], filename + " 缺少原生保存、清场或重载证据")
        cards[filename] = card_audit([saved | {"stage": "saved"}, loaded | {"stage": "loaded"}], path, filename)
        # 复用单次重载的空场景、相机和宿主恢复检查，保留原事件。
        cleared, = [r for r in rows if r["event"] == "scene_" + clear]
        check_cleanup(rows + [cleared | {"event": "scene_cleared"}],
                      [cleanup["before"], cleanup[clear] | {"stage": "cleared"}, cleanup["restore"]])
    require(len({card["sha256"] for card in cards.values()}) == 2, "两次存卡内容相同")
    event = "texture_cleanup" if uv else "queue_cleanup"
    final, = [r for r in rows if r["event"] == event]
    require(not final["records"] and final["frame"] == cleanup["restore"]["frame"], "ME 记录残留或清场顺序错误")
    return cards


def queue_study(rows, path):
    build = rows[0]
    if any(r["event"] == "uv_submeshes" for r in rows):
        return uv_submeshes_study(rows)
    if any(r["event"] == "uv_slots" for r in rows):
        return uv_slots_study(rows)
    if build["profile"] == "精简" or (build["profile"] == "ShaderSwapper" and
                                      any(r["event"] == "uv_state" for r in rows)):
        return uv_study(rows, path)
    if build["profile"] == "ShaderSwapper":
        return swapper_study(rows)
    require(build["profile"] == "骨骼插件与Az" and PACKAGE in build["sha256"] and
            build["sha256"]["KK_MaterialEditor.dll"] == ME_SHA256, "ME 或 Az 环境不符")
    existing = any(r["event"] == "queue_state" and r["stage"] == "existing" for r in rows)
    order = ("initial existing applied reloaded removed value_only base_restored repaired verified undo_check"
             if existing else "initial applied reloaded removed repaired verified")
    states = stages(rows, "queue_state", order)
    cards = queue_cards(rows, path, states)
    initial, control = states["initial"]["slots"]
    require(initial["shader"] == control["shader"] == "Shader Forge/main_item_studio_alpha" and
            initial["render_queue"] == 4907, "原生着色器或 4907 初始队列不符")
    fields = ("me_shader", "me_original", "me_queue", "me_queue_original")
    bindings = {}
    queues = {}
    for stage, row in states.items():
        target, peer = row["slots"]
        require(target["position"][0] < 0 < peer["position"][0] and
                target["resource"] == peer["resource"] == initial["resource"] and
                target["slot"] == peer["slot"] == initial["slot"] and
                all(target[k] != peer[k] for k in ("key", "object", "renderer", "material")) and
                target["supported"] and peer["supported"], stage + " 对象或槽位异常")
        bindings[stage] = tuple((s["key"], s["object"], s["renderer"], s["material"]) for s in (target, peer))
        require(all(peer[k] == control[k] for k in ("shader", "render_queue", "position")) and
                all(peer[k] is None for k in fields), stage + " 旁观材质被改动")
        queues[stage] = target["render_queue"]
        edited = stage in ("applied", "reloaded")
        require(target["shader"] == (REQUESTED if edited else initial["shader"]), stage + " 实际着色器错误")
        if edited:
            expected = (REQUESTED, initial["shader"], None, None)
        elif stage == "existing":
            expected = (None, None, 4681, queues["initial"])
        elif stage == "value_only":
            expected = (None, None, queues["existing"], queues["removed"])
        elif stage in ("repaired", "verified"):
            expected = (None, None, queues["existing"], queues["initial"]) if existing else (
                None, None, queues["initial"], queues["removed"])
        else:
            expected = (None, None, None, None)
        require(tuple(target[k] for k in fields) == expected, stage + " ME 查询与操作不符")
        if expected[2] is not None:
            require(target["render_queue"] == expected[2], stage + " 材质与 ME 队列不同")
        if edited or expected[2] is not None:
            record, = row["records"]
            require(record["key"] == target["key"] and record["material"] == target["name"].replace(" (Instance)", "")
                    and tuple(record[k] for k in ("shader", "original_shader", "queue", "original_queue")) == expected,
                    stage + " ME 实际记录与查询不符")
        else:
            require(not row["records"], stage + " 意外的 ME 覆盖")

    require(bindings["initial"] == bindings["applied"] and
            bindings["reloaded"] == bindings["removed"] == bindings["repaired"], "同一场景绑定发生变化")
    generations = [bindings[k] for k in ("initial", "reloaded", "verified")]
    require(all(len({s[i] for pair in generations for s in pair}) == 6 for i in (1, 2, 3)), "重载未重建两件道具")
    before_switch = queues["existing"] if existing else queues["initial"]
    require(queues["applied"] == queues["reloaded"] and
            queues["repaired"] == queues["verified"] == before_switch, "切换或还原队列未持久化")
    result = dict(profile=build["profile"], requested=REQUESTED, cards=cards, render_queues=queues,
                  removed_queue_delta=queues["removed"] - before_switch,
                  removed_queue_restored=queues["removed"] == before_switch,
                  explicit_queue_persisted=True, control_queue=control["render_queue"], control_unchanged=True,
                  remaining_records=0)
    if existing:
        require(bindings["existing"] == bindings["initial"] and
                bindings["value_only"] == bindings["base_restored"] == bindings["removed"] and
                bindings["verified"] == bindings["undo_check"], "额外对照期间对象绑定变化")
        require(queues["base_restored"] == queues["undo_check"] == queues["initial"],
                "还原底值或撤销队列后的实际读数错误")
        # 重载会重新分配对象键。各阶段已核对当前键，跨场景只比较材质与覆盖内容。
        records = {stage: {k: v for k, v in states[stage]["records"][0].items() if k != "key"}
                   for stage in ("existing", "value_only", "repaired", "verified")}
        require(records["existing"] == records["repaired"] == records["verified"], "原 ME 队列记录未恢复")
        result.update(existing_override=True, queue_records=records,
                      value_only_record_restored=records["value_only"] == records["existing"],
                      original_record_persisted=True, undo_restored=True)
    return result
