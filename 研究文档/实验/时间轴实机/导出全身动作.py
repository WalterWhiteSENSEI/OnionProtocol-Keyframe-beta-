"""第 26 批同环境同卡实测选轨。无 --clip 时输出目录，有 --clip 时导出原始五键。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from 校验批采 import require


def rank(measure):
    # 先按双腕定位最差侧，再按全段跟踪和踝漂移。入围前按左右侧逐项检查。
    return tuple(max(measure[key]) for key in ("wrist_request_u", "full_wrist_gap_u", "ankle_drift_u"))


def catalog(results):
    def doc(name):
        return json.loads((results / (name + ".json")).read_bytes())
    index = doc("综合验收")["jobs"]
    hands = doc("交互选轨")["jobs"]
    feet = doc("下肢对照")["jobs"]
    body = doc("全身与手势")["jobs"]
    regular, shoulder = doc("实骨补偿")["pairs"], doc("肩肘联动")["pairs"]
    clips = {}
    choices = Counter()

    def add(job, name, version, actual=None):
        parts = job.split("/")
        key = job + "/" + name
        if parts[2] == "native":
            parts[2] = version
        source = "/".join(parts)
        require(key not in clips and source in index, key)
        item = index[source]
        clips[key] = dict(job=source, file=item["file"], sha256=item["sha256"], name=actual or name, version=version)
        choices[version] += 1

    for job, entry in body.items():
        for motion in entry["groups"]:
            add(job, motion.split("/")[-1], "fk")
    for job, entry in hands.items():
        for m in entry["motions"]:
            add(job, m["name"], m["variant"], m["name"] + "_" + m["variant"])
    for job, entry in feet.items():
        for name, pair in entry["pairs"].items():
            better = pair["ankle_key_change_max_u"] > 0 and all(
                pair["fix"][k] < pair["raw"][k] for k in ("ankle_rmse_u", "measured_peak_u"))
            variant = "fix" if better else "raw"
            add(job, name, variant, name + "_" + variant)
    for key, pair in regular.items():
        profile, person, _, name = key.split("/")
        other = shoulder.get(key.replace("/refine/", "/shoulder/"))
        candidates = {"native": pair["native"]}
        if pair["strict"] == "refine":
            candidates["refine"] = pair["refine"]
        if other and other["strict"] == "shoulder":
            candidates["shoulder"] = other["shoulder"]
        mode = min(candidates, key=lambda k: rank(candidates[k]))
        add(f"{profile}/{person}/native", name, mode)
    require(len(clips) == 476, "目录缺项")
    return dict(scope="只对本批次实测的环境、角色、姿态与目标有效。双人 IK 同时依赖伙伴。",
                variants=choices, clips=clips)


def export(batch, key, entry):
    path = batch / entry["job"] / entry["file"]
    h = hashlib.sha256()
    tracks, cast, matched = [], [], 0
    active = False
    with path.open("rb") as stream:
        for line in stream:
            h.update(line)
            if b'"bulk_sample"' in line:
                continue
            row = json.loads(line)
            kind = row["event"]
            if kind == "build":
                build = row
            elif kind == "bulk_actor":
                cast.append(row["person"])
            elif kind == "bulk_begin":
                active = row["name"] == entry["name"]
                if active:
                    count = row["tracks"]
                    matched += 1
            elif kind == "bulk_end":
                active = False
            elif active and kind in ("bulk_rotation", "bulk_position"):
                require([k["t"] for k in row["keys"]] == [0,.5,1,1.5,2], "键时间错误")
                slot = cast.index(row["person"])
                track = dict(slot=slot, bone=row["bone"], model=row["model"], initial=row["initial"], keys=row["keys"])
                if kind == "bulk_position":
                    track.update(index=row["index"], path=row["path"], target=row["target"], parent=row["parent"])
                tracks.append(track)
    require(h.hexdigest()==entry["sha256"] and matched==1 and len(tracks)==count, "原件或轨数不符 " + key)
    return dict(clip=key, version=entry["version"], source=build["source"], partner=build.get("partner"),
                unit="U", rotation="xyzw", duration_s=2, tracks=tracks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--check-exports",action="store_true",help="逐条核对目录、键与原件哈希")
    parser.add_argument("--clip", help="目录中的完整路径，包括环境、人物、类别、动作")
    args = parser.parse_args()
    data = catalog(args.results)
    if args.check_exports:
        totals = Counter()
        for key, entry in data["clips"].items():
            sample = export(args.batch,key,entry)
            tracks = sample["tracks"]
            require(len(tracks)==len({(r["slot"],r["bone"]) for r in tracks}), "重复导引 " + key)
            totals.update(groups=1,tracks=len(tracks),keys=5*len(tracks))
        data["exported"] = totals
    if args.clip:
        data = export(args.batch, args.clip, data["clips"][args.clip])
    print(json.dumps(data,ensure_ascii=False,allow_nan=False))
