"""核对第 26 批单次补偿键与独立实播。传入批次目录，仅向标准输出写 JSON。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

from 校验下肢 import eased_keys
from 校验批采 import check_group, full_plan, read_events, require, vector

WRISTS, ANKLES = [3, 6], [9, 12]
NAMES = {key.split("/")[1] for key in full_plan("native")}
RESTORE = ("restore_input_u", "restore_target_u", "restore_bone_u", "restore_bone_deg", "restore_ik_bone_u",
           "start_to_restored_ik_bone_u", "start_to_restored_bone_u")
CRITERIA = ("wrist_request_u", "ankle_drift_u", "full_wrist_gap_u")


def norm(v):
    return np.linalg.norm(v, axis=-1)


def extract(rows, actor):
    audit = check_group(rows, [actor], 13)
    tracks = {r["index"]: r for r in rows if r["event"] == "bulk_position"}
    require(tracks.keys() == set(range(13)), "IK 索引缺失")
    keys = np.array([[k["delta"] for k in tracks[i]["keys"]] for i in range(13)], dtype=float)
    require(not keys[:, [0, 4]].any(), "首尾键非零")
    samples = [r for r in rows if r["event"] == "bulk_sample"]
    play = samples[2:-2]
    clock = np.array([r["clock"] for r in play])
    targets, bones = [np.array([[j[c] for j in r["actors"][0]["ik"]] for r in samples]) for c in (1, 3)]
    audit["actors"][0]["restore_ik_bone_u"] = float(norm(bones[-1] - bones[0]).max())
    audit["actors"][0]["start_to_restored_ik_bone_u"] = float(norm(bones[-1] - bones[1]).max())
    fk = np.array([[j[1] for j in r["actors"][0]["fk"]] for r in (samples[1], samples[-1])])
    audit["actors"][0]["start_to_restored_bone_u"] = float(norm(fk[0] - fk[1]).max())
    require(not any(audit["actors"][0][k] for k in RESTORE[:2]), "输入或目标未还原")
    audit["command_error_u"] = float(norm(targets[2:-2] - targets[1] - eased_keys(keys, clock)).max())
    require(audit["command_error_u"] < 2e-5, "实播目标与写入键不符")
    audit["closure_u"] = float(norm(bones[-3] - bones[1]).max())
    return dict(audit=audit, keys=keys, base=targets[1], initial=bones[1], targets=targets[2:-2],
                bones=bones[2:-2], clock=clock, frames=[r["frame"] for r in play],
                nearest=[int(np.argmin(abs(clock - t))) for t in (.5, 1., 1.5)])


def inspect(root, job, manifest, original=None):
    profile, person, part = job.split("/")
    card = int(person[1:])
    digest = hashlib.sha256()
    events = read_events(root / job / (part + ".jsonl" if original else "observations.jsonl"), digest)
    build, start, scene = next(events), next(events), next(events)
    require((build["event"], start["event"], scene["event"]) == ("build", "start", "scene")
            and (build["profile"], build["person"], build["part"]) == (profile, card, part)
            and build["source"] == manifest["cards"][card] and build["primary_height"] == manifest["heights"][card]
            and build["assembly"] == start["assembly"] and build["pid"] == start["pid"], job + " 来源不符")
    require(start["session"] == scene["session"] and scene["frame"] >= start["frame"]
            and scene["objects"] == scene["tracks"] == 0 and not scene["playing"], job + " 初态异常")
    expected = NAMES.copy()
    if original:
        expected.remove("beyond_reach")
        require(build["basis_sha256"] == original["sha256"] and start["plugins"] == original["plugins"]
                and start["session"] != original["session"], job + " 原件摘要、插件或会话不符")
    else:
        require(build["goals"].keys() == expected, job + " 原生请求不完整")
    previous = scene
    actor, pending, motions = None, [], {}
    for row in events:
        event = row["event"]
        require(row["session"] == start["session"] and row["frame"] >= previous["frame"]
                and (previous["event"] != "cleanup" or event == "complete"), job + " 时序错误")
        if event == "bulk_actor":
            require(actor is None and row["ik_enabled"] and not row["fk_enabled"] and len(row["targets"]) == 13
                    and abs(vector(row["shape"], 44)[0] - build["primary_height"]) < 1e-6, job + " 角色错误")
            actor = row
        elif event == "bulk_begin":
            require(actor and not pending and row["group"] == part and row["name"] in expected, job + " 动作错误")
            pending = [row]
        elif event == "bulk_end":
            require(pending, job + " 无开始事件")
            name = pending[0]["name"]
            motions[name] = extract(pending + [row], actor)
            expected.remove(name)
            pending = []
        elif event == "cleanup":
            require(not pending and not expected and row["empty"] and row["selected"] == 0
                    and all(row[k] == scene[k] for k in ("clock", "duration", "playing", "objects", "tracks")),
                    job + " 清场未通过或动作缺失")
        elif event == "complete":
            require(previous["event"] == "cleanup" and next(events, None) is None, job + " 未完整结束")
        elif event != "selection_recovery":
            require(pending and event in ("bulk_sample", "bulk_position"), job + " 意外事件 " + event)
            pending.append(row)
        previous = row
    require(previous["event"] == "complete", job + " 日志中断")
    identity = dict(shape=actor["shape"], targets=[(t["path"], t["bone"]) for t in actor["targets"]])
    if original:
        require(identity == original["identity"], job + " 加载体型或轨道绑定变化")
    counts = Counter(groups=len(motions))
    for m in motions.values():
        counts.update({k: m["audit"][k] for k in ("frames", "tracks", "keys")})
    record = dict(session=start["session"], sha256=digest.hexdigest(), source=build["source"],
                  identity=identity, plugins=start["plugins"], counts=counts, cleanup=True,
                  groups={name: m["audit"] for name, m in motions.items()})
    if original:
        record["basis_sha256"] = build["basis_sha256"]
    return record, motions, build.get("goals")


def measure(m, raw, request):
    clock, bones = m["clock"], m["bones"]
    reference = raw["base"] + eased_keys(raw["keys"], clock)
    wrists = norm(bones[:, WRISTS] - reference[:, WRISTS])
    ankles = norm(bones[:, ANKLES] - m["initial"][ANKLES])

    def stamp(i):
        return dict(frame=m["frames"][i], clock_s=float(clock[i]))

    at = m["nearest"][1]
    return dict(nearest=[stamp(i) for i in m["nearest"]],
                wrist_request_u=norm(bones[at, WRISTS] - request).tolist(),
                wrist_key_u=norm(bones[at, WRISTS] - (raw["base"][WRISTS] + raw["keys"][WRISTS, 2])).tolist(),
                full_wrist_gap_u=wrists.max(axis=0).tolist(), wrist_peak=[stamp(i) for i in wrists.argmax(axis=0)],
                wrist_rmse_u=np.sqrt((wrists**2).mean(axis=0)).tolist(),
                ankle_drift_u=ankles.max(axis=0).tolist(), ankle_peak=[stamp(i) for i in ankles.argmax(axis=0)])


def arm_geometry(m, request):
    """固定当帧实测肩位和两段长度，用三角不等式给出腕到原请求的误差下界。"""
    def lengths(p):
        return norm(np.diff(p[1:7].reshape(2, 3, 3), axis=1))

    pose = m["bones"][m["nearest"][1]]
    segments = lengths(pose)
    distance = norm(request - pose[[1, 4]])
    return dict(start_segments_u=lengths(m["initial"]).tolist(), nearest_segments_u=segments.tolist(),
                shoulder_to_request_u=distance.tolist(),
                wrist_lower_bound_u=np.maximum(0., distance - segments.sum(axis=1)).tolist())


def compare(raw, fixed, goal, part="refine"):
    expected = raw["keys"].copy()
    require(not expected[ANKLES].any(), "原生踝键非零")
    for k, i in enumerate(raw["nearest"], 1):
        for w in WRISTS:
            group = slice(w - 2, w + 1) if part == "shoulder" else w
            expected[group, k] = expected[group, k] + raw["targets"][i, w] - raw["bones"][i, w]
        expected[ANKLES, k] = expected[ANKLES, k] + raw["initial"][ANKLES] - raw["bones"][i, ANKLES]
    error = float(norm(expected - fixed["keys"]).max())
    require(np.array_equal(expected.astype("f4"), fixed["keys"].astype("f4")), f"补偿键复算不符 {error} U")
    base = raw["base"]
    arms = np.array([norm(np.diff(base[i:i+3], axis=0)).sum() for i in (1, 4)])
    request = base[[1, 4]] + np.asarray(goal[:2]) * arms[:, None]
    key_target = base[WRISTS] + raw["keys"][WRISTS, 2]
    require(norm(request - key_target).max() < 2e-5, "偏移键与原生请求不符")
    native, candidate = (measure(m, raw, request) for m in (raw, fixed))
    if part == "shoulder":
        native["arm_geometry"] = arm_geometry(raw, request)
        candidate["arm_geometry"] = arm_geometry(fixed, request)
    worse = {k: [s for i, s in enumerate("LR") if candidate[k][i] > native[k][i]] for k in CRITERIA}
    return dict(native=native, **{part: candidate}, requested_u=request.tolist(), key_target_u=key_target.tolist(),
                feedback_key_error_u=error, base_change_u=float(norm(base - fixed["base"]).max()),
                worse=worse, selected="native" if any(worse[k] for k in CRITERIA[:2]) else part,
                strict="native" if any(worse.values()) else part)


def summarize(pairs, policy, part):
    chosen = {k: policy if policy in ("native", part) else v[policy] for k, v in pairs.items()}
    metrics = {}
    for field in (*CRITERIA, "wrist_key_u", "wrist_rmse_u"):
        values = {k: max(pairs[k][version][field]) for k, version in chosen.items()}
        worst = max(values, key=values.get)
        version = chosen[worst]
        side = pairs[worst][version][field].index(values[worst])
        delta = {k: v - max(pairs[k]["native"][field]) for k, v in values.items()}
        metrics[field] = dict(median_u=median(values.values()), max_u=values[worst],
                              worst=worst, version=version, side="LR"[side],
                              improved=sum(d < 0 for d in delta.values()), worsened=sum(d > 0 for d in delta.values()))
    return dict(count=len(chosen), **{part: sum(v == part for v in chosen.values())}, metrics=metrics)


def analyze(root, shoulder=False):
    manifest = json.loads((root / "批次清单.json").read_bytes())
    variant = "shoulder" if shoulder else "refine"
    expected = ({f"骨骼插件与Az/P{i:02d}/shoulder" for i in (4, 5)} if shoulder else
                {f"{profile}/P{i:02d}/refine" for profile in ("精简", "骨骼插件与Az") for i in range(6)})
    found = {p.parent.relative_to(root).as_posix() for p in root.glob(f"*/P*/{variant}/{variant}.jsonl")}
    require(found and found <= expected, "无补偿日志或出现计划外任务")
    jobs, pairs = {}, {}
    totals = {k: Counter() for k in ("native", "paired_native", variant)}
    for job in sorted(found):
        source = job.replace("/" + variant, "/native")
        jobs[source], raw, goals = inspect(root, source, manifest)
        jobs[job], fixed, _ = inspect(root, job, manifest, jobs[source])
        totals["native"].update(jobs[source]["counts"])
        totals[variant].update(jobs[job]["counts"])
        for name, candidate in fixed.items():
            pairs[job + "/" + name] = compare(raw[name], candidate, goals[name], variant)
            totals["paired_native"].update(groups=1, **{k: raw[name]["audit"][k] for k in ("frames", "tracks", "keys")})
    require(len({j["session"] for j in jobs.values()}) == len(jobs), "重复会话")
    restore = {}
    for part in ("native", variant):
        actors = {job + "/" + name: g["actors"][0] for job, j in jobs.items() if job.endswith("/" + part)
                  for name, g in j["groups"].items()}
        restore[part] = {k: dict(maximum=max(a[k] for a in actors.values()),
                                 nonzero=[key for key, a in actors.items() if a[k]]) for k in RESTORE}
    return dict(complete=found == expected, missing=sorted(expected - found),
                conventions=[f"native 含越界对照，paired_native 仅计与 {variant} 对应的七组。两侧数组顺序为左、右。",
                             "同侧肩肘腕统一加腕残差，双踝按起点补偿。" if shoulder else "腕加腕残差，双踝按起点补偿。",
                             "wrist_request 为最接近 1 秒的实播腕骨至原始臂长请求，wrist_key 使用原轨 1 秒键目标。",
                             "腕全段误差以各自时钟插值原始轨道，踝漂移相对各自 start 骨点。所有峰值取实播原帧。",
                             "selected 逐侧要求 1 秒腕请求误差和全段踝峰值不增，strict 加查全段腕峰值。均属测后选择。",
                             "先取每动作两侧较大值再统计，改善退化相对 native。restore 比较 before 与 restored，start_to_restored 比较 start 与 restored。"],
                totals=totals, restore=restore,
                summary={p: summarize(pairs, p, variant) for p in ("native", variant, "selected", "strict")},
                pairs=pairs, jobs=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--shoulder", action="store_true", help="仅核对骨骼插件与Az P04、P05 的肩肘腕联动")
    args = parser.parse_args()
    print(json.dumps(analyze(args.root, args.shoulder), ensure_ascii=False, allow_nan=False, separators=(",", ":")))
