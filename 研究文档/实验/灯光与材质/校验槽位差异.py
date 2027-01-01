"""逐槽差异、内存反例和对象键重排模拟。

默认：
    python -B -X utf8 研究文档\\实验\\灯光与材质\\校验槽位差异.py
全量校验直接调用 校验联合实验.audit（其内部走 校验队列重载.cable_reload）；
本脚本只额外构建 9 阶段 / 8 转移 / 6 槽的可比较差异，并核对 summary。

--tamper：
    python -B -X utf8 研究文档\\实验\\灯光与材质\\校验槽位差异.py --tamper
运行 6 个代表性内存反例；完整 23 例压力测试留在证据目录的
专项压力测试_23例全量版.py。

--remap-test：用第 23 批同名槽实测记录离线模拟对象键重排，输出 JSON。
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOG = (ROOT / "研究文档" / "实验数据" / "实机采集" /
       "22 单侧隔离与双人物回退" / "光照与材质" / "队列重载" / "observations.jsonl")
SINGLE_LOG = LOG.parents[3] / "23 肩位与同名槽对照" / "同名槽" / "队列重载" / LOG.name
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "时间轴实机"))
from 复算掩码与贴图撤销 import require, stages  # noqa: E402
from 校验联合实验 import audit  # noqa: E402
from 校验队列重载 import cable_reload  # noqa: E402

STAGES = "initial existing changed reloaded removed repaired verified undo final".split()
FIXTURES = ("initial", "reloaded", "verified")
GREEN = ([16, 16], [0, 1, 0, 1], [0, 0, 1, 1])
RED = ([8, 8], [1, 0, 0, 1], [1, 0, 0, 1])
FIELDS = ("tex_kind", "tex_id", "me", "uv", "me_uv", "rec", "identity", "queue")
ALL = {"tex_kind", "tex_id", "me", "uv", "me_uv", "rec"}
TEX = {"tex_id", "me"}
UNDO = {"me", "uv", "me_uv", "rec"}
RESTORE = {"tex_kind", "tex_id"}
TRANSITIONS = (
    ("覆盖既有槽 0/2", "initial", "existing", {0: ALL, 2: ALL}, False),
    ("覆盖测试槽 1", "existing", "changed", {1: ALL}, False),
    ("第一次重载", "changed", "reloaded", {0: TEX, 1: TEX, 2: TEX}, True),
    ("撤销测试槽 1", "reloaded", "removed", {1: UNDO}, False),
    ("按槽恢复槽 1", "removed", "repaired", {1: RESTORE}, False),
    ("第二次重载", "repaired", "verified", {0: TEX, 2: TEX}, True),
    ("移除既有记录", "verified", "undo", {0: UNDO, 2: UNDO}, False),
    ("按槽回写 0/2", "undo", "final", {0: RESTORE, 2: RESTORE}, False),
)


def read_rows(path=LOG):
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def test_kind(texture):
    if texture is None:
        return None
    signature = [texture["size"], texture["left"], texture["right"]]
    if signature == list(GREEN):
        return "green"
    if signature == list(RED):
        return "red"
    return None


def slot_state(index, slot, records):
    appearance = slot["appearance"]
    name = appearance["name"].replace(" (Instance)", "")
    record = records.get(name) if appearance["key"] == 0 else None
    texture = appearance["texture"]
    me_texture = appearance["me_texture"]
    return {
        "slot": index,
        "name": name,
        "key": appearance["key"],
        "tex_kind": test_kind(texture),
        "tex_id": texture["id"] if texture else None,
        "me": me_texture["id"] if me_texture else None,
        "uv": [slot["offset"], slot["scale"]],
        "me_uv": [slot["me_offset"], slot["me_offset_original"],
                  slot["me_scale"], slot["me_scale_original"]],
        "rec": None if record is None else [
            record["key"], record["material"], record["property"], record["tex_id"],
            record["offset"], record["scale"],
            record["offset_original"], record["scale_original"]],
        "identity": [slot["object"], slot["renderer"], appearance["instance"]],
        "queue": slot["render_queue"],
    }


def stage_data(rows):
    states = stages(rows, "uv_state", " ".join(STAGES))
    data = {}
    for stage in STAGES:
        state = states[stage]
        records = {record["material"]: record for record in state["records"]}
        data[stage] = {
            "frame": state["frame"],
            "records": len(state["records"]),
            "slots": [slot_state(index, slot, records)
                      for index, slot in enumerate(state["slots"])],
        }
    return data


def slot_diff(before, after):
    return {field: [before[field], after[field]]
            for field in FIELDS if before[field] != after[field]}


def check_transitions(data):
    reports = []
    for name, left, right, allowed, rebuild in TRANSITIONS:
        details = []
        identity_slots = []
        for index in range(6):
            difference = slot_diff(data[left]["slots"][index],
                                   data[right]["slots"][index])
            content = {field: value for field, value in difference.items()
                       if field != "identity"}
            expected = allowed.get(index, set())
            require(set(content) == expected,
                    "%s 槽 %d 内容变化 %s，期望 %s" %
                    (name, index, sorted(content), sorted(expected)))
            if "identity" in difference:
                identity_slots.append(index)
            if difference:
                details.append({"slot": index, "changes": difference})
        require(identity_slots == (list(range(6)) if rebuild else []),
                "%s 身份变化槽 %s，期望 %s" %
                (name, identity_slots, list(range(6)) if rebuild else []))
        reports.append({
            "name": name, "from": left, "to": right,
            "content_changed": sorted(allowed),
            "content_stable": [index for index in range(6) if index not in allowed],
            "identity_rebuilt": identity_slots,
            "differences": details,
        })
    return reports


def helper_hashes():
    paths = (
        HERE / "校验队列重载.py", HERE / "复算掩码与贴图撤销.py",
        HERE.parent / "时间轴实机" / "校验联合实验.py",
        HERE.parent / "场景持久化" / "校验场景持久化.py",
    )
    return [(path.relative_to(ROOT).as_posix(),
             hashlib.sha256(path.read_bytes()).hexdigest()) for path in paths]


def check_summary(summary, legacy):
    mismatches = {key: [summary.get(key), legacy.get(key)]
                  for key in summary if summary.get(key) != legacy.get(key)}
    require(not mismatches, "summary 与旧校验器不一致: " +
            json.dumps(mismatches, ensure_ascii=False)[:1500])
    return len(summary)


def identity_stats(data):
    instances, objects, renderers = [], [], []
    for stage in FIXTURES:
        for slot in data[stage]["slots"]:
            objects.append(slot["identity"][0])
            renderers.append(slot["identity"][1])
            instances.append(slot["identity"][2])
    return len(set(instances)), len(set(objects)), len(set(renderers))


def fmt_rec(record):
    if record is None:
        return "-"
    return "[key=%s,%s,%s,tex_id=%s,uv=%s/%s,orig=%s/%s]" % (
        record[0], record[1], record[2], record[3],
        record[4], record[5], record[6], record[7])


def fmt_me_uv(values):
    if values[0] is None:
        return "-"
    return "%s/%s orig=%s/%s" % (values[0], values[2], values[1], values[3])


def render_report(legacy, data, transitions, summary_count):
    lines = [
        "第22批三槽 ME 跨重载逐槽差异（旧校验器为主 + 新增阶段转移差异）",
        "log: %s" % LOG,
        "legacy: audit(校验联合实验) ok，summary %d/%d 一致，records_by_stage=%s" %
        (summary_count, summary_count, json.dumps(legacy["records_by_stage"], ensure_ascii=False)),
        "summary: existing_slots=%s test_slot=%s generations=%s source=%s" %
        (legacy["existing_slots"], legacy["test_slot"], legacy["generations"], legacy["source"]),
        "flags: existing_override_persisted=%s removed_still_bound=%s "
        "restored_after_reload=%s original_uv_restored=%s control_unchanged=%s "
        "remaining_records=%s" %
        (legacy["existing_override_persisted"], legacy["removed_still_bound"],
         legacy["restored_after_reload"], legacy["original_uv_restored"],
         legacy["control_unchanged"], legacy["remaining_records"]),
        "material/object/renderer 不同实例: %s" % (identity_stats(data),),
        "复用校验器 sha256:",
    ]
    lines.extend("  %s  %s" % (digest, path) for path, digest in helper_hashes())
    lines.append("")
    lines.append("一、9 阶段 × 6 原生槽（配色仅显示 green/red/orig 与 id）")
    for stage in STAGES:
        state = data[stage]
        lines.append("[%s] frame=%s records=%d" %
                     (stage, state["frame"], state["records"]))
        for slot in state["slots"]:
            lines.append(
                "  %d %s key=%d tex=%s:%s me=%s uv=%s/%s me_uv=%s rec=%s id=%s/%s/%s q=%s" %
                (slot["slot"], slot["name"], slot["key"],
                 slot["tex_kind"] or "orig", slot["tex_id"], slot["me"],
                 slot["uv"][0], slot["uv"][1], fmt_me_uv(slot["me_uv"]),
                 fmt_rec(slot["rec"]),
                 slot["identity"][0], slot["identity"][1], slot["identity"][2],
                 slot["queue"]))
    lines.append("")
    lines.append("二、8 个阶段转移（应变化/不应变化）")
    for report in transitions:
        lines.append("[%s] %s→%s" %
                     (report["name"], report["from"], report["to"]))
        lines.append("  内容应变化槽=%s 内容应稳定槽=%s 身份应重建槽=%s" %
                     (report["content_changed"], report["content_stable"],
                      report["identity_rebuilt"]))
        for item in report["differences"]:
            values = "; ".join("%s: %s→%s" %
                               (field, json.dumps(value[0], ensure_ascii=False),
                                json.dumps(value[1], ensure_ascii=False))
                               for field, value in item["changes"].items())
            lines.append("  槽%d %s" % (item["slot"], values))
    return "\n".join(lines)


def state_row(rows, stage):
    selected = [row for row in rows
                if row.get("event") == "uv_state" and row.get("stage") == stage]
    require(len(selected) == 1, "缺少 uv_state 阶段 %s" % stage)
    return selected[0]


def fixture_row(rows, stage):
    selected = [row for row in rows
                if row.get("event") == "uv_submeshes" and row.get("stage") == stage]
    require(len(selected) == 1, "缺少 uv_submeshes 阶段 %s" % stage)
    return selected[0]


def source_rows(rows):
    return [row for row in rows if row.get("event") == "uv_submesh_source"]


def t_red_leak(rows):
    changed = state_row(rows, "changed")
    existing = state_row(rows, "existing")
    source = changed["slots"][1]
    for index in (0, 2):
        target = existing["slots"][index]
        target["appearance"]["texture"] = copy.deepcopy(source["appearance"]["texture"])
        target["appearance"]["me_texture"] = copy.deepcopy(source["appearance"]["me_texture"])
        target["offset"] = copy.deepcopy(source["offset"])
        target["scale"] = copy.deepcopy(source["scale"])
        for key in ("me_offset", "me_offset_original", "me_scale", "me_scale_original"):
            target[key] = copy.deepcopy(source[key])


def t_record_missing(rows):
    reloaded = state_row(rows, "reloaded")
    reloaded["records"] = [record for record in reloaded["records"]
                           if record["material"] != "m_koi_stu_con00_00"]


def t_wrong_texid(rows):
    reloaded = state_row(rows, "reloaded")
    for record in reloaded["records"]:
        if record["material"] == "m_koi_stu_con00_00":
            record["tex_id"] = 999


def t_restore_lost(rows):
    reloaded = state_row(rows, "reloaded")
    verified = state_row(rows, "verified")
    target = verified["slots"][1]
    source = reloaded["slots"][1]
    target["appearance"]["texture"] = copy.deepcopy(source["appearance"]["texture"])
    target["appearance"]["me_texture"] = copy.deepcopy(source["appearance"]["me_texture"])
    target["offset"] = copy.deepcopy(source["offset"])
    target["scale"] = copy.deepcopy(source["scale"])
    for key in ("me_offset", "me_offset_original", "me_scale", "me_scale_original"):
        target[key] = copy.deepcopy(source[key])


def t_source_slot(rows):
    source_rows(rows)[0]["index"] = 0


def t_instances_reused(rows):
    initial = state_row(rows, "initial")
    for stage in ("reloaded", "removed", "repaired"):
        state = state_row(rows, stage)
        for index in range(6):
            state["slots"][index]["object"] = initial["slots"][index]["object"]
            state["slots"][index]["renderer"] = initial["slots"][index]["renderer"]
            state["slots"][index]["appearance"]["instance"] = \
                initial["slots"][index]["appearance"]["instance"]
    fixture_reloaded = fixture_row(rows, "reloaded")
    fixture_initial = fixture_row(rows, "initial")
    fixture_reloaded["renderer"] = fixture_initial["renderer"]
    fixture_reloaded["materials"] = copy.deepcopy(fixture_initial["materials"])


TAMPERS = (
    ("red_leak_existing", "红图串到既有槽 0/2 / 丢失既有覆盖", t_red_leak),
    ("reloaded_record_missing", "reloaded 丢失槽 0/2 的 ME 记录", t_record_missing),
    ("reloaded_wrong_texid", "reloaded 的 con00 记录 TexID 改成 999", t_wrong_texid),
    ("verified_restore_lost", "verified 丢失槽 1 恢复状态（回退为红图）", t_restore_lost),
    ("source_wrong_slot", "uv_submesh_source 槽号 1 改成 0", t_source_slot),
    ("instances_not_updated", "第一次重载沿用旧对象/渲染器/材质实例", t_instances_reused),
)


def tamper_report():
    base_rows = read_rows()
    results = []
    for identifier, description, mutate in TAMPERS:
        rows = copy.deepcopy(base_rows)
        mutate(rows)
        layers, errors = [], []
        try:
            cable_reload(rows, LOG)
        except Exception as exc:
            layers.append("cable_reload")
            errors.append("%s: %s" % (type(exc).__name__, str(exc)[:160]))
        try:
            check_transitions(stage_data(rows))
        except Exception as exc:
            layers.append("槽差异断言")
            errors.append("%s: %s" % (type(exc).__name__, str(exc)[:160]))
        results.append({"id": identifier, "description": description,
                        "detected": bool(layers), "layers": layers,
                        "error": " | ".join(errors) if errors else "未检出"})
    lines = ["tamper: %d/%d detected" % (sum(item["detected"] for item in results),
                                         len(results))]
    for item in results:
        lines.append("- %s [%s] layers=%s | %s" %
                     (item["id"], "detected" if item["detected"] else "MISSED",
                      "+".join(item["layers"]) or "-", item["error"]))
    return "\n".join(lines), all(item["detected"] for item in results), results


def remap_slots(original, loaded, mapping, edits):
    """本夹具每件道具只有一个渲染器。先核对全部槽，再返回按新材质实例索引的覆盖。"""
    old_keys = {s["appearance"]["key"] for s in original}
    new_keys = {s["appearance"]["key"] for s in loaded}
    require(isinstance(mapping, dict) and set(mapping) == old_keys, "缺少完整的旧键到新键映射")
    require(all(type(k) is int for k in (*mapping, *mapping.values())) and
            len(set(mapping.values())) == len(mapping) and set(mapping.values()) == new_keys,
            "目标对象键重复、缺失或无效")
    by_slot = {}
    objects = {}
    for slot in loaded:
        a = slot["appearance"]
        address = a["key"], a.get("slot")
        require(type(address[1]) is int and address not in by_slot, "槽号缺失或同一槽存在多个候选")
        identity = slot["object"], slot["renderer"]
        require(objects.setdefault(a["key"], identity) == identity, "同一键对应多个对象或渲染器")
        by_slot[address] = slot
    require(len(by_slot) == len(original) == len({s["appearance"]["instance"] for s in loaded}),
            "槽数不符或材质实例共用")
    for slot in original:
        a = slot["appearance"]
        target = by_slot.get((mapping[a["key"]], a["slot"]))
        require(target and all(slot[k] == target[k] for k in ("resource", "offset", "scale")) and
                all(a[k] == target["appearance"][k] for k in ("name", "shader")),
                "资源、槽号、材质或 UV 底值不匹配")

    plan = {}
    for edit in edits:
        require(type(edit.get("index")) is int and type(edit.get("key")) is int and edit["key"] in mapping,
                "缺少明确的对象键或槽号")
        slot = by_slot.get((mapping[edit["key"]], edit["index"]))
        require(slot is not None, "指定槽不存在")
        instance = slot["appearance"]["instance"]
        require(instance not in plan, "重复写入同一材质")
        plan[instance] = dict(old_key=edit["key"], slot=edit["index"], png=edit["sha256"],
                              offset=edit["offset"], scale=edit["scale"])
    return plan


def remap_report():
    # audit 已从改动卡核对每条重放事件对应的内嵌 PNG 字节、哈希和 UV。
    verified = audit(SINGLE_LOG)
    check_summary(json.loads(SINGLE_LOG.with_name("summary.json").read_bytes()), verified)
    rows = read_rows(SINGLE_LOG)
    original = state_row(rows, "initial")["slots"]
    loaded = state_row(rows, "reloaded")["slots"]
    rebound = state_row(rows, "rebound")
    edits = [r for r in rows if r["event"] == "uv_single_rebind"]
    hashes = {r["tex_id"]: r["sha256"] for r in edits}
    expected = {}
    for record in rebound["records"]:
        slot, = [s for s in rebound["slots"] if s["appearance"]["key"] == record["key"]
                 and s["appearance"]["name"] == record["material"]]
        expected[slot["appearance"]["instance"]] = dict(
            old_key=record["key"], slot=slot["appearance"]["slot"],
            png=hashes[record["tex_id"]], offset=slot["offset"], scale=slot["scale"])

    # 材质实例只用于同一次重载内比对结果，绑定过程不按旧实例、左右位置或列表序号推断对象。
    def check(slots, mapping, records):
        applied = remap_slots(original, slots, mapping, records)
        require(applied == expected, "与实测重放的目标实例、PNG 或 UV 不一致")
        return applied

    def simulate(mapping, reverse):
        slots = copy.deepcopy(loaded)
        for slot in slots:
            a = slot["appearance"]
            a["key"] = mapping[a["key"]]
        if reverse:
            slots.reverse()
        return slots

    cases = []
    sparse = {0: 41, 1: 7}
    for name, mapping, reverse in (("identity", {0: 0, 1: 1}, False),
                                   ("swap", {0: 1, 1: 0}, False),
                                   ("reverse", {0: 0, 1: 1}, True),
                                   ("sparse_reverse", sparse, True)):
        slots = simulate(mapping, reverse)
        applied = check(slots, mapping, edits)
        cases.append(dict(case=name, mapping=mapping, reversed_order=reverse,
                          edited=len(applied), unchanged=len(slots) - len(applied)))

    slots = simulate(sparse, True)
    duplicate = copy.deepcopy(slots)
    duplicate[0]["appearance"]["slot"] = duplicate[1]["appearance"]["slot"]
    rejected = {}
    for name, candidates, keys, patches in (
            ("name_only", slots, None, edits),
            ("incomplete", slots, {0: 41}, edits),
            ("collision", slots, {0: 41, 1: 41}, edits),
            ("stale_key", slots, {0: 41, 1: 1}, edits),
            ("duplicate_slot", duplicate, sparse, edits),
            ("no_slot", slots, sparse, [dict(edits[0], index=None), edits[1]]),
            ("duplicate_edit", slots, sparse, [edits[0], edits[0]]),
            ("wrong_pair", slots, {0: 7, 1: 41}, edits),
            ("wrong_slot_same_name", slots, sparse, [dict(edits[0], index=2), edits[1]]),
            ("wrong_png", slots, sparse, [dict(edits[0], sha256=edits[1]["sha256"]), edits[1]]),
            ("wrong_uv", slots, sparse, [dict(edits[0], offset=edits[1]["offset"]), edits[1]])):
        try:
            check(candidates, keys, patches)
        except ValueError as exc:
            rejected[name] = str(exc)
        else:
            raise ValueError("未检出反例 " + name)
    return dict(mode="offline_simulation", log=SINGLE_LOG.relative_to(ROOT).as_posix(),
                sha256=verified["sha256"], cards=verified["cards"], expected=expected,
                cases=cases, rejected=rejected,
                limitation="错误但完整的一一映射需另有实测真值才能识别，真实导入重排与跨进程仍待验证。")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tamper", action="store_true", help="运行 6 个内存反例（不写原始数据）")
    mode.add_argument("--remap-test", action="store_true", help="用第 23 批实测记录模拟对象键重排")
    args = parser.parse_args(argv)
    if args.tamper:
        text, all_detected, _ = tamper_report()
        print(text)
        return 0 if all_detected else 1
    try:
        if args.remap_test:
            print(json.dumps(remap_report(), ensure_ascii=False, indent=2))
            return 0
        legacy = audit(LOG)
        rows = read_rows()
        data = stage_data(rows)
        transitions = check_transitions(data)
        summary = json.loads(LOG.with_name("summary.json").read_text(encoding="utf-8-sig"))
        count = check_summary(summary, legacy)
    except Exception as exc:
        print("校验失败: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    print(render_report(legacy, data, transitions, count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
