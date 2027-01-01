"""核对第26批正式采集、交互选轨重放、实骨补偿及首帧复验，按会话去重。"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from 校验批采 import inspect, require


def load(p):
    return json.loads(p.read_bytes())


def compare_sync(path, baseline):
    def keys(p):
        result = {}
        with p.open("rb") as f:
            for row in map(json.loads, f):
                if row["event"] == "bulk_position":
                    result[row["index"]] = row["keys"]
                if row["event"] == "bulk_end":
                    break
        return result
    require(len(keys(path)) == 13 and keys(path) == keys(baseline), "复验动作键与原始采集不同")


def check_switches(batch, support, jobs):
    # The two plays have separate clocks. Validate each switch on its own
    # nearest pair of sampled frames, then compare sides across both versions.
    clips = {(r["job"],r["name"]):r for r in support["clips"]}
    pairs = {}
    for job, row in jobs.items():
        if not job.endswith("/lower"):
            continue
        require(support["inputs"]["logs"] and any(
            r["job"] == job and r["sha256"] == row["sha256"] for r in support["inputs"]["logs"]), job)
        with (batch / job / row["file"]).open("rb") as stream:
            for line in stream:
                if b'"bulk_begin"' in line:
                    name = json.loads(line)["name"]
                    action, variant = name.rsplit("_",1)
                    lead = {"side_L":"L","side_R":"R","forward_stop":"R"}.get(action)
                    switches = clips[job,name]["support_switches"]
                    require(len(switches)==int(bool(lead)), "支撑切换次数不符")
                    previous = None
                elif b'"bulk_sample"' in line and lead:
                    r = json.loads(line)
                    if r["stage"]!="playing":
                        continue
                    if r["clock"]>=1:
                        s, = switches
                        trail = "R" if lead=="L" else "L"
                        require(previous is not None and previous < 1 <= s["clock_s"]==r["clock"] and
                                r["frame"]==s["frame"] and s["from"]==[trail] and s["to"]==[lead],
                                "支撑切换与实播相位不符")
                        pairs.setdefault(job+"/"+action,{})[variant] = s["clock_s"]
                        lead = None
                    previous = r["clock"]
    require(len(pairs)==48, "步态配对不全")
    delta = {k:abs(v["raw"]-v["fix"]) for k,v in pairs.items()}
    return dict(pairs=len(pairs), different_sample_clocks=sum(v!=0 for v in delta.values()),
                max_clock_gap_s=max(delta.values()), switch_s=pairs)


def audit(batch, results):
    main = load(batch / "采集验收.json")
    manifest = load(batch / "批次清单.json")
    require(main["complete"] and main["distinct_loaded_shapes"] == 6 and main["source_shapes_checked"],
            "缺少六人身形与主采集验收")
    replay = load(results / "交互重放.json")
    refine = load(results / "实骨补偿.json")
    shoulder = load(results / "肩肘联动.json")
    require(all(r["complete"] for r in (replay,refine,shoulder)), "追加动作不完整")
    rows, sessions, sync = {}, set(), {}
    totals = Counter()
    by_part = {}

    def record(job, entry, counts):
        part = job.split("/")[-1]
        filename = part + ".jsonl" if part in ("sync","refine","shoulder","replay") else "observations.jsonl"
        path = batch / job / filename
        require(entry["session"] not in sessions and job not in rows, "重复会话 " + job)
        sessions.add(entry["session"])
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        require(digest == entry["sha256"], "日志变化 " + job)
        c = {k: counts[k] for k in ("groups", "frames", "tracks", "keys")}
        require(c["tracks"]*5 == c["keys"], "非五键")
        totals.update(c)
        by_part.setdefault(part, Counter()).update(c)
        rows[job] = dict(file=filename, sha256=digest, session=entry["session"], **c)

    links = {part:load(results / (name + ".json")) for part,name in [
        ("native","原生实播"),("whole","全身与手势"),("lower","下肢对照"),("interact","交互轨迹")]}
    for job, entry in main["jobs"].items():
        part = job.split("/")[-1]
        require(links[part]["jobs"][job]["sha256"] == entry["sha256"], "分项报告来源不符 " + job)
        groups = entry["groups"]
        counts = dict(groups=len(groups))
        counts.update({k:sum(r[k] for r in groups.values()) for k in ("frames","tracks","keys")})
        record(job,entry,counts)
    require(dict(totals)==main["totals"], "主采集统计不符")
    for job in main["jobs"]:
        profile, code, part = job.split("/")
        prefix = profile + "/" + code + "/"
        if part == "interact":
            r = replay["jobs"][prefix+"replay"]
            require(r["cleanup"] and r["source_sha256"] == rows[job]["sha256"], "重放来源或清场异常")
            record(prefix+"replay",r,r["counts"])
        if part != "native":
            continue
        for key, data in (("refine",refine),("shoulder",shoulder)):
            if key == "shoulder" and not (profile=="骨骼插件与Az" and code in ("P04","P05")):
                continue
            r = data["jobs"][prefix+key]
            require(r["cleanup"] and data["jobs"][job]["sha256"]==rows[job]["sha256"],"补偿来源或清场异常")
            record(prefix+key,r,r["counts"])
        name = prefix+"sync"
        path = batch / name / "sync.jsonl"
        trial = inspect(path,manifest,(int(code[1:]),"sync",profile),{"native/reach_left":13},None)
        compare_sync(path,batch / job / "observations.jsonl")
        first = "native/reach_left"
        group = trial["groups"][first]
        old = main["jobs"][job]
        require(trial["actors"][0]["shape_sha256"] == old["actors"][0]["shape_sha256"], "复验角色变化")
        sync[name] = dict(before_fix=old["groups"][first]["actors"][0], after_fix=group["actors"][0])
        record(name,trial,dict(groups=1,**group))
    require({(batch / k / r["file"]) for k,r in rows.items()} == set(batch.rglob("*.jsonl")), "清单外日志")
    require(len(rows)==98 and totals["groups"]==998, "第26批完整性不符")
    require(all(v["after_fix"]["restore_bone_u"] == v["after_fix"]["restore_bone_deg"] == 0
                for v in sync.values()), "帧末复验恢复差非零")
    switches = check_switches(batch, load(results / "支撑几何.json"), rows)
    return dict(switches=switches, scope="98 个独立会话。主采集中的首动作 before 在帧末修复前后分列。额外重放与复验不计入动作种类。",
                complete=True, sessions=len(rows), totals=totals, by_part=by_part, sync=sync, jobs=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("--results",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(audit(args.batch,args.results),ensure_ascii=False,allow_nan=False))
