# -*- coding: utf-8 -*-
"""第 22 批单侧调整：在旧校验器之上做跨样本统计与精简负例。

旧校验器负责逐 case：校验联合实验.audit -> 校验骨长交接.reload_study/check_isolation。
本脚本只新增：14 组汇总；左右×正负、环境、预设、骨长对照；下一帧达标；
未修正侧 isolation 统计；重载配对统计；原始 auto_hint 极简重计。

默认：python -B -X utf8 研究文档\\实验\\人体控制误差\\校验单侧隔离.py
负例：python -B -X utf8 研究文档\\实验\\人体控制误差\\校验单侧隔离.py --tamper

口径：4,296 帧 = 140 个 case 的 play 阶段帧总和（调肘 3,439 + 直接 857）。
未修正侧骨点漂移取旧 audit 的 case.isolation：仅 112 个调肘 case 的未修正侧，
以写入调肘的当帧预检为参照，比较到实播结束；位置/旋转均为肩、肘、腕三根骨点，
左腕 play 帧由旋转轨曲线另行验收。完整复算与压力测试见证据目录。
"""
import argparse
import copy
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
DATA = (PROJECT / "研究文档" / "实验数据" / "实机采集"
        / "22 单侧隔离与双人物回退" / "单侧调整")
sys.path.insert(0, str(PROJECT / "研究文档" / "实验" / "时间轴实机"))
sys.path.insert(0, str(PROJECT / "研究文档" / "实验" / "人体控制误差"))

from 校验实播 import ANGLE_DEG, one, require  # noqa: E402
import 校验骨长交接 as 骨长  # noqa: E402
import 校验联合实验 as 联合  # noqa: E402

ENVS = ("精简", "ABMX", "ABMX与FKIK", "骨骼插件与Az")
PRESETS = ("女预设", "男预设")
SCALES = ("默认", "伸长", "缩短")
PRESET_NAMES = {"女预设": "ill_Default_Female", "男预设": "ill_Default_Male"}
CORR_KEYS = ("right_positive", "right_negative", "left_positive", "left_negative")
META = {"auto_only_rp": ("right", "positive"), "auto_only_rn": ("right", "negative"),
        "auto_only_lp": ("left", "positive"), "auto_only_ln": ("left", "negative")}
DOC_POS = 1.754e-6
DOC_ANG = 0.000557


def label(entry):
    return f'{entry["preset"]}/{entry["scale"]}/{entry["environment"]}'


def key(entry):
    return (entry["preset"], entry["scale"], entry["environment"])


def expected_labels():
    out = []
    for preset in PRESETS:
        out.append((preset, "默认", "精简"))
        for scale in ("伸长", "缩短"):
            for env in ENVS[1:]:
                out.append((preset, scale, env))
    return out


def expected_study(entry):
    if entry["environment"] == "精简":
        require(entry["scale"] == "默认", f"精简环境骨长错误: {label(entry)}")
        scale = "plain"
    elif entry["scale"] == "伸长":
        scale = "long"
    elif entry["scale"] == "缩短":
        scale = "short"
    else:
        raise ValueError(f"未知骨长: {label(entry)}")
    return f'selective-{scale}-{"play" if entry["preset"] == "女预设" else "male"}'


def validate_inventory(entries):
    labels = [key(e) for e in entries]
    expected = expected_labels()
    require(len(entries) == 14 and len(set(labels)) == 14,
            f"组数/重复错误: {len(entries)} / {len(set(labels))}")
    require(set(labels) == set(expected), f"组别不符: 缺 {set(expected) - set(labels)}，"
                                         f"多 {set(labels) - set(expected)}")


def discover():
    entries = []
    for log in sorted(DATA.rglob("observations.jsonl")):
        rel = log.relative_to(DATA).parts
        require(len(rel) == 5 and rel[3] == "骨长交接", f"意外日志路径: {log}")
        preset, scale, env, _, _ = rel
        entries.append({"path": log, "preset": preset, "scale": scale,
                        "environment": env})
    validate_inventory(entries)
    order = {k: i for i, k in enumerate(expected_labels())}
    entries.sort(key=lambda e: order[key(e)])
    return entries


def read_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def empty_bucket():
    return {"groups": 0, "cases": 0, "direct": 0, "adjusted": 0, "next_ok": 0,
            "frames": 0, "frames_adj": 0,
            "corrections": Counter(), "mx": {"input_u": 0.0, "input_deg": 0.0,
            "guide_u": 0.0, "solver_u": 0.0, "pos": 0.0, "ang": 0.0, "wrist": 0.0},
            "wrist_track": 0.0, "track_cases": 0}


def merge(bucket, st):
    for k in ("cases", "direct", "adjusted", "next_ok", "frames", "frames_adj"):
        bucket[k] += st[k]
    bucket["corrections"].update(st["corrections"])
    for k, v in st["mx"].items():
        if v > bucket["mx"][k]:
            bucket["mx"][k] = v
    bucket["wrist_track"] = max(bucket["wrist_track"], st["wrist_track"])
    bucket["track_cases"] += st["track_cases"]


def stats(cases, tag, side_filter=None):
    """从旧校验结果汇总修正计数、下一帧、帧数与未修正侧 isolation。"""
    bucket = empty_bucket()
    for case in cases:
        fb, pb = case["feedback"], case["playback"]
        if side_filter is not None:
            if not fb["attempted"]:
                continue
            item0 = fb["corrections"][0]
            if ("right" if item0["index"] == 0 else "left") != side_filter:
                continue
        bucket["cases"] += 1
        bucket["frames"] += pb["frames"]
        tracked = pb.get("max_track_error_deg")
        if tracked:
            bucket["track_cases"] += 1
            bucket["wrist_track"] = max(bucket["wrist_track"], max(tracked.values()))
        if not fb["attempted"]:
            bucket["direct"] += 1
            continue
        bucket["adjusted"] += 1
        bucket["frames_adj"] += pb["frames"]
        require(len(fb["corrections"]) == 1,
                f"[{tag}] {case['mode']}/{pb['policy']} 修正记录数异常")
        item = fb["corrections"][0]
        side = "right" if item["index"] == 0 else "left"
        direction = "positive" if pb["policy"] in ("auto_only_rp", "auto_only_lp") else "negative"
        require(item["side"] == side, f"[{tag}] {case['mode']}/{pb['policy']} 修正侧不符")
        bucket["corrections"][f"{side}_{direction}"] += 1
        next_ok = (not fb["dropped"] and not pb["timeout"]
                   and pb["delay"] == fb["wait"] + 1
                   and item["peak_after_deg"] <= ANGLE_DEG)
        bucket["next_ok"] += int(next_ok)
        # audit.isolation 只含未修正侧；不含直接开播的两侧对照，因此这里只取调肘 case。
        for iso_side, iso in case["isolation"].items():
            for name, field in (("input_u", "input_u"), ("input_deg", "input_deg"),
                                ("guide_u", "guide_u"), ("solver_u", "solver_u"),
                                ("pos", "max_position_u"), ("ang", "max_angle_deg"),
                                ("wrist", "max_wrist_error_deg")):
                value = iso[field]
                if value > bucket["mx"][name]:
                    bucket["mx"][name] = value
    return bucket


def raw_hint_counts(rows):
    counts = Counter()
    for row in rows:
        if row["event"] != "auto_hint":
            continue
        require(not row["dropped"], "原始 auto_hint 出现 dropped")
        side = "right" if row["index"] == 0 else "left" if row["index"] == 3 else None
        require(side is not None and row["policy"] in META,
                f"auto_hint 对象异常: {row.get('index')} {row.get('policy')}")
        require(META[row["policy"]][0] == side, "auto_hint 侧别与 policy 不符")
        counts[f'{side}_{META[row["policy"]][1]}'] += 1
    return counts


def load_group(entry):
    rows = read_rows(entry["path"])
    require(rows[-1]["event"] == "complete", f"{label(entry)} 日志末尾不是 complete")
    require(rows[0]["experiment"] == "骨长交接"
            and rows[0]["study"] == expected_study(entry)
            and rows[0]["profile"] == entry["environment"],
            f"{label(entry)} build 标签不符")
    audit = 联合.audit(entry["path"])
    require(audit["profile"] == entry["environment"]
            and audit["preset"] == PRESET_NAMES[entry["preset"]]
            and len(audit["cases"]) == 10, f"{label(entry)} audit 顶层字段不符")
    return rows, audit


def group_stats(entry, rows, audit):
    tag = label(entry)
    a_stats = stats(audit["cases"], tag)
    raw = raw_hint_counts(rows)
    require(raw == Counter(a_stats["corrections"]),
            f"{tag} auto_hint 重计与 audit 修正计数不符: {dict(raw)} vs {a_stats['corrections']}")
    pairs = audit["paired"]
    require(len(pairs) == 5, f"{tag} 配对 policy 数异常")
    same = sum(1 for v in pairs.values() if v["same_outcome"])
    require(same == 5, f"{tag} 重载配对一致数应为 5: {same}")
    return {
        "label": tag, "cases": a_stats["cases"], "direct": a_stats["direct"],
        "adjusted": a_stats["adjusted"], "next_ok": a_stats["next_ok"],
        "corrections": a_stats["corrections"],
        "frames": a_stats["frames"], "frames_adj": a_stats["frames_adj"],
        "raw_hint_counts": dict(raw), "maxima": a_stats["mx"],
        "wrist_track": a_stats["wrist_track"], "track_cases": a_stats["track_cases"],
        "pairs_same": same,
    }, a_stats


def table_rows(buckets, key_name):
    rows = []
    for name, b in buckets.items():
        rows.append({
            key_name: name, "groups": b["groups"], "cases": b["cases"],
            "direct": b["direct"], "adjusted": b["adjusted"],
            "next_ok": b["next_ok"],
            "corrections": {k: b["corrections"].get(k, 0) for k in CORR_KEYS},
            "frames": b["frames"], "frames_adj": b["frames_adj"],
            "frames_direct": b["frames"] - b["frames_adj"],
            "maxima": b["mx"],
            "wrist_track": b["wrist_track"], "track_cases": b["track_cases"],
        })
    return rows


def analyze():
    entries = discover()
    env_b = {e: empty_bucket() for e in ENVS}
    pre_b = {p: empty_bucket() for p in PRESETS}
    scale_b = {s: empty_bucket() for s in SCALES}
    lr_b = {"left": empty_bucket(), "right": empty_bucket()}
    total = empty_bucket()
    groups = []
    raw_total = Counter()
    pair_same = 0
    for entry in entries:
        rows, audit = load_group(entry)
        group, a_stats = group_stats(entry, rows, audit)
        groups.append(group)
        raw_total.update(group["raw_hint_counts"])
        pair_same += group["pairs_same"]
        for bucket in (env_b[entry["environment"]], pre_b[entry["preset"]],
                       scale_b[entry["scale"]], total):
            merge(bucket, a_stats)
            if bucket is not total:
                bucket["groups"] += 1
        for side in ("left", "right"):
            st = stats(audit["cases"], label(entry), side)
            merge(lr_b[side], st)
            lr_b[side]["groups"] += 1
        del audit
    env_table = table_rows(env_b, "environment")
    preset_table = table_rows(pre_b, "preset")
    scale_table = table_rows(scale_b, "scale")
    lr_table = table_rows(lr_b, "adjusted_side")
    for row in lr_table:
        row["unadjusted_side"] = "right" if row["adjusted_side"] == "left" else "left"

    totals = {
        "groups": len(groups), "cases": total["cases"], "pairs": len(groups) * 5,
        "pair_same_outcome": pair_same,
        "direct": total["direct"], "adjusted": total["adjusted"],
        "next_ok": total["next_ok"],
        "corrections": dict(total["corrections"]),
        "frames": total["frames"], "frames_adj": total["frames_adj"],
        "frames_direct": total["frames"] - total["frames_adj"],
        "raw_hints": sum(raw_total.values()), "raw_hint_counts": dict(raw_total),
        "maxima": total["mx"], "wrist_track": total["wrist_track"],
        "track_cases": total["track_cases"],
    }
    facts = [
        ("groups", "14 组", totals["groups"], totals["groups"] == 14),
        ("cases", "140 case（14 × 2 × 5）", totals["cases"], totals["cases"] == 140),
        ("pairs", "70 对，重载一致 70", [totals["pairs"], pair_same],
         totals["pairs"] == pair_same == 70),
        ("direct", "28 次直接开播", totals["direct"], totals["direct"] == 28),
        ("adjusted", "112 次调肘", totals["adjusted"], totals["adjusted"] == 112),
        ("next_frame", "112/112 下一帧达标", totals["next_ok"], totals["next_ok"] == 112),
        ("corrections", "左/右 × 正/负各 28", totals["corrections"],
         totals["corrections"] == dict(zip(CORR_KEYS, [28] * 4))),
        ("raw_hints", "原始 auto_hint 112 且与 audit 计数一致",
         [totals["raw_hints"], dict(raw_total)],
         totals["raw_hints"] == 112 and dict(raw_total) == totals["corrections"]),
        ("frames", "4,296 个 play 帧", totals["frames"], totals["frames"] == 4296),
        ("frames_split", "调肘 3,439 + 直接 857",
         [totals["frames_adj"], totals["frames_direct"]],
         totals["frames_adj"] == 3439 and totals["frames_direct"] == 857),
        ("input_drift", "未修正侧输入最大漂移为 0",
         [totals["maxima"]["input_u"], totals["maxima"]["input_deg"]],
         totals["maxima"]["input_u"] == totals["maxima"]["input_deg"] == 0.0),
        ("target_drift", "未修正侧 guide/solver 最大漂移为 0",
         [totals["maxima"]["guide_u"], totals["maxima"]["solver_u"]],
         totals["maxima"]["guide_u"] == totals["maxima"]["solver_u"] == 0.0),
        ("max_position", "约 1.754e-6 U", totals["maxima"]["pos"],
         abs(totals["maxima"]["pos"] - DOC_POS) <= 5e-10),
        ("max_angle", "约 0.000557°（交接近似值）", totals["maxima"]["ang"],
         abs(totals["maxima"]["ang"] - DOC_ANG) <= 1e-6),
        ("wrist_track", "左腕旋转轨 140 case，最大曲线误差 ≤0.5°",
         [totals["track_cases"], totals["wrist_track"]],
         totals["track_cases"] == 140 and totals["wrist_track"] <= ANGLE_DEG),
    ]
    for name, expected, actual, ok in facts:
        require(ok, f"断言失败 {name}: 期望 {expected}，实际 {actual}")
    result = {
        "meta": {
            "title": "第 22 批单侧调整 · 单侧隔离跨样本统计",
            "dataset": str(DATA.relative_to(PROJECT)).replace("\\", "/"),
        },
        "totals": totals,
        "groups": groups,
        "environment_table": env_table,
        "left_right_table": lr_table,
        "preset_table": preset_table,
        "scale_table": scale_table,
        "assertions": [{"id": n, "expected": e, "actual": a, "ok": bool(o)}
                       for n, e, a, o in facts],
        "notes": [
            "4,296 帧是全部 140 个 case 的 play 帧；未修正侧 isolation 只统计 112 个调肘 case。"
            "原始事件口径下骨点漂移 3,551 行（112 个下一帧预检 + 3,439 play）见专项压力测试证据。",
            "未修正侧最大旋转漂移实际为 0.000556290345°；交接写 0.000557° 是近似值，"
            "6 位小数下实际为 0.000556°，两者差 7.10e-7°；以 audit 复算值为准。",
            "本精简版复用 audit 的 cases/isolation/playback/feedback；"
            "完整逐帧独立复算、summary 全树核对和 18 例压力测试保存在证据目录。",
        ],
    }
    return result


# ---------------------------------------------------------------------------
# 精简负例：只在内存深拷贝上改原始行/旧结果，逐条让旧 reload_study 或汇总核对报错。
# ---------------------------------------------------------------------------

def case_group(rows, mode, policy):
    """负例定位用：只取该 case 的 fk..return 原始行。"""
    track = one([r for r in rows if r["event"] == "bone_track" and r["mode"] == mode],
                "policy", policy)
    stop = one([r for r in rows if r["event"] == "bone_stop" and r["mode"] == mode],
               "policy", policy)
    poses = [r for r in rows if r["event"] == "bone_pose" and r["mode"] == mode]
    fk = one([r for r in poses if r["frame"] == track["frame"]], "stage", "fk")
    start = poses.index(fk)
    stop_index = next(i for i, r in enumerate(poses)
                      if r["frame"] == stop["frame"] and r["stage"] == "play")
    return poses[start:next(i for i, r in enumerate(poses)
                            if i > stop_index and r["stage"] == "return") + 1]


def case_gates(rows, mode, policy):
    track = one([r for r in rows if r["event"] == "bone_track" and r["mode"] == mode],
                "policy", policy)
    stop = one([r for r in rows if r["event"] == "bone_stop" and r["mode"] == mode],
               "policy", policy)
    return [r for r in rows if r["event"] == "bone_precheck" and r["mode"] == mode
            and track["frame"] < r["frame"] <= stop["frame"]]


def case_hint(rows, mode, policy):
    return next(r for r in rows if r["event"] == "auto_hint"
                and r["mode"] == mode and r["policy"] == policy)


def run_tamper():
    entries = discover()
    base = next(e for e in entries if key(e) == ("女预设", "伸长", "ABMX"))
    rows = read_rows(base["path"])
    骨长.reload_study(copy.deepcopy(rows))
    results = []

    def raw_case(name, category, change, mutate):
        bad = copy.deepcopy(rows)
        mutate(bad)
        try:
            骨长.reload_study(copy.deepcopy(bad))
            results.append({"id": name, "category": category, "change": change,
                            "detected": False, "error": "未报错"})
        except Exception as exc:
            results.append({"id": name, "category": category, "change": change,
                            "detected": True,
                            "error": f"{type(exc).__name__}: {exc}"})

    def inventory_case(name, entries_):
        try:
            validate_inventory(entries_)
            results.append({"id": name, "category": "⑥ 组数缺失/重复",
                            "change": "内存中的组清单", "detected": False,
                            "error": "未报错"})
        except Exception as exc:
            results.append({"id": name, "category": "⑥ 组数缺失/重复",
                            "change": "内存中的组清单", "detected": True,
                            "error": f"{type(exc).__name__}: {exc}"})

    raw_case("next_frame_gate_false", "① 下一帧不达标",
             "original/auto_only_rp 末次预检 passed=False",
             lambda bad: case_gates(bad, "original", "auto_only_rp")[-1].__setitem__("passed", False))
    raw_case("unadjusted_input_drift", "② 未修正侧输入",
             "original/auto_only_rp 的 returned 左肘 raw_pos.x +0.001",
             lambda bad: case_group(bad, "original", "auto_only_rp")[-1]["joints"][4]["raw_pos"].__setitem__(0, 0.001))
    raw_case("unadjusted_target_drift", "② 未修正侧目标",
             "original/auto_only_rp 的 returned 左肘 guide.p.x +0.001",
             lambda bad: case_group(bad, "original", "auto_only_rp")[-1]["joints"][4]["guide"]["p"].__setitem__(0, 0.001))
    raw_case("unadjusted_bone_position_over", "③ 未修正侧骨点超限",
             "original/auto_only_lp 末个 play 的右肘 world.p.x +0.01 U",
             lambda bad: [r for r in case_group(bad, "original", "auto_only_lp")
                          if r["stage"] == "play"][-1]["joints"][1]["world"]["p"].__setitem__(0, 0.01))
    raw_case("hint_removed", "④ 左右/修正计数被改",
             "删除 original/auto_only_rp 的 auto_hint",
             lambda bad: bad.remove(case_hint(bad, "original", "auto_only_rp")))
    raw_case("hint_side_changed", "④ 左右/修正计数被改",
             "original/auto_only_rp 的 auto_hint.index 0→3",
             lambda bad: case_hint(bad, "original", "auto_only_rp").__setitem__("index", 3))
    raw_case("build_label_changed", "⑤ 跨环境标签",
             "build.profile ABMX→ABMX与FKIK",
             lambda bad: bad[0].__setitem__("profile", "ABMX与FKIK"))
    raw_case("paired_outcome_changed", "⑤ 重载配对不一致",
             "reloaded/auto_only_rp 末次预检 passed=False",
             lambda bad: case_gates(bad, "reloaded", "auto_only_rp")[-1].__setitem__("passed", False))
    inventory_case("inventory_missing", entries[:-1])
    inventory_case("inventory_duplicate", entries + [entries[0]])
    ok = all(item["detected"] for item in results)
    return {"mode": "tamper", "base_group": label(base), "baseline_ok": True,
            "all_detected": ok, "cases": results}


def render_tamper(result):
    lines = [f"负例 · 基线 {result['base_group']} · 基线通过={result['baseline_ok']} · "
             f"全部检出={result['all_detected']}"]
    for item in result["cases"]:
        lines.append(f"[{'检出' if item['detected'] else '漏检'}] {item['id']} "
                     f"({item['category']}): {item['error']}")
    return "\n".join(lines)


def render(result):
    t = result["totals"]
    lines = ["=" * 78,
             result["meta"]["title"],
             f'数据 {result["meta"]["dataset"]}',
             "=" * 78,
             f'组 {t["groups"]}；case {t["cases"]}；配对 {t["pairs"]}（一致 {t["pair_same_outcome"]}）；'
             f'直接 {t["direct"]}；调肘 {t["adjusted"]}；下一帧 {t["next_ok"]}/{t["adjusted"]}',
             f'修正计数 {t["corrections"]}；原始 auto_hint {t["raw_hints"]}',
             f'play 帧 {t["frames"]}（调肘 {t["frames_adj"]} + 直接 {t["frames_direct"]}）',
             f'未修正侧最大输入/目标漂移: {t["maxima"]["input_u"]}/{t["maxima"]["input_deg"]}/'
             f'{t["maxima"]["guide_u"]}/{t["maxima"]["solver_u"]}',
             f'未修正侧骨点最大位置 {t["maxima"]["pos"]:.9e} U；'
             f'最大旋转 {t["maxima"]["ang"]:.9f}°；腕曲线最大 {t["wrist_track"]:.9f}°',
             f'左腕旋转轨 {t["track_cases"]} case',
             "-" * 78, "14 组："]
    for g in result["groups"]:
        m = g["maxima"]
        lines.append(f'  {g["label"]}: case{g["cases"]} 直接{g["direct"]} 调肘{g["adjusted"]} '
                     f'下一帧{g["next_ok"]} 修正{g["corrections"]} 帧{g["frames"]} '
                     f'位置{m["pos"]:.3e} 旋转{m["ang"]:.6f}')
    lines.append("环境对照：")
    for row in result["environment_table"]:
        m = row["maxima"]
        lines.append(f'  {row["environment"]}: 组{row["groups"]} case{row["cases"]} '
                     f'直接{row["direct"]} 调肘{row["adjusted"]} 下一帧{row["next_ok"]} '
                     f'修正{row["corrections"]} 帧{row["frames"]} '
                     f'位置{m["pos"]:.3e} 旋转{m["ang"]:.6f}')
    lines.append("左/右对照：")
    for row in result["left_right_table"]:
        m = row["maxima"]
        lines.append(f'  调{row["adjusted_side"]}（未修正 {row["unadjusted_side"]}）: '
                     f'case{row["cases"]} 下一帧{row["next_ok"]} 修正{row["corrections"]} '
                     f'位置{m["pos"]:.3e} 旋转{m["ang"]:.9f} 腕{m["wrist"]:.9f}')
    lines.append("预设/骨长：")
    for kind, name, field in (("preset_table", "预设", "preset"),
                              ("scale_table", "骨长", "scale")):
        for row in result[kind]:
            lines.append(f'  {name}={row[field]}: 组{row["groups"]} case{row["cases"]} '
                         f'直接{row["direct"]} 调肘{row["adjusted"]} 下一帧{row["next_ok"]} '
                         f'修正{row["corrections"]} 帧{row["frames"]}')
    lines.append("-" * 78)
    for item in result["assertions"]:
        lines.append(f'[{"OK" if item["ok"] else "FAIL"}] {item["id"]}: '
                     f'期望 {item["expected"]}；实际 {item["actual"]}')
    for note in result["notes"]:
        lines.append(f"注: {note}")
    lines.append("=" * 78)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="第 22 批单侧调整跨样本统计/精简负例")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--tamper", action="store_true", help="只在内存中跑精简负例")
    args = parser.parse_args()
    try:
        result = run_tamper() if args.tamper else analyze()
        if args.json and not args.tamper:
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(render_tamper(result) if args.tamper else render(result))
        if args.tamper and not result["all_detected"]:
            print("负例自检失败。", file=sys.stderr)
            return 1
        return 0
    except Exception as exc:
        print(f"校验失败: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
