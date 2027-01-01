"""由双入口的原始日志和第 22 批原卡独立复算四只手腕的角度、时钟和回退。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "时间轴实机"))
from 校验实播 import angle, guide_rotation, one, require
from 校验联合实验 import check_wrist_keys, events

SOURCE = HERE.parents[1] / "实验数据/实机采集/22 单侧隔离与双人物回退/双人物回退"
TOLERANCE_DEG = .01  # 沿用第 22 批双人物腕轨标准


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline(sha):
    card, = [p for p in SOURCE.glob("*/*/腕轨冲突/已有腕轨.png") if digest(p) == sha]
    log = card.with_name("observations.jsonl")
    summary = json.loads(card.with_name("summary.json").read_bytes())
    require(summary["sha256"] == digest(log) and summary["card"]["sha256"] == sha, "原卡和归档记录不符")
    rows = [json.loads(line) for line in log.read_bytes().splitlines()]
    ref = next(r for r in events(rows, "duo_sample") if r["mode"] == "reloaded" and r["stage"] == "paused")
    left = {}
    for role, peak in (("primary", 8), ("observer", -6)):
        check_wrist_keys(ref[role], peak)
        left[ref[role]["actor"]] = peak
    return left


def rotations(samples, index):
    hands = [s["hands"][index] for s in samples]
    values = {"input": guide_rotation([h["input"] for h in hands])}
    for field in ("target", "bone"):
        q = np.array([h[field] for h in hands])
        require(q.shape == (len(samples), 4) and np.max(abs(np.linalg.norm(q, axis=1) - 1)) < 1e-5,
                "目标或骨点四元数异常")
        values[field] = Rotation.from_quat(q)
    return values


def motion(paused, frames, result, left, right, inherited):
    samples = [paused, *frames, result]
    guides = [h["guide"] for h in paused["hands"]]
    require(len(set(guides)) == len(guides) == 4 and paused["owners"] == sorted(left) and
            all([h["guide"] for h in s["hands"]] == guides for s in samples), "手腕顺序或身份改变")
    times = np.array([s["clock"] for s in samples])
    u = np.maximum(0., 1 - abs(2 * times - 1))
    ease = u * u * (3 - 2 * u)
    restored = result["status"] != "saved"
    peak = 1 + int(np.argmin(abs(times[1:-1] - .5))) if frames and times[-2] >= .48 else None
    report = {}
    for i, person in enumerate(paused["owners"]):
        for side, axis, degrees, index in (("R", "x", right.get(person, 0), i * 2),
                                            ("L", "z", left[person], i * 2 + 1)):
            values = rotations(samples, index)
            predicted = ease * degrees
            if side == "R" and person not in inherited:
                predicted[0] = 0
                if restored:
                    predicted[-1] = 0
            expected = Rotation.from_euler(axis, predicted[:, None], degrees=True)
            errors = {k: float(np.degrees((expected.inv() * v).magnitude()).max()) for k, v in values.items()}
            name = f"{person}_{side}"
            require(max(errors.values()) < TOLERANCE_DEG, f"{name} 逐帧角差超限 {errors}")
            item = dict(axis=axis, requestedPeakDeg=degrees, maxErrorDeg=errors)
            if restored:
                drift = {k: angle(v[0].as_quat(), v[-1].as_quat()) for k, v in values.items()}
                require(max(drift.values()) < TOLERANCE_DEG, f"{name} 回退后角差超限 {drift}")
                item["rollbackDeltaDeg"] = drift
            if peak is not None:
                item["nearPeakDeg"] = {k: float(v[peak].as_rotvec(degrees=True)["xyz".index(axis)])
                                       for k, v in values.items()}
            report[name] = item
    return report


def audit_job(path, job, left, inherited):
    receipt = job["receipt"]
    targets = job["request"]["targets"]
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == job["logSHA256"], "日志摘要不符")
    rows = [json.loads(line) for line in data.splitlines()]
    build, start = rows[:2]
    require(build["event"] == "build" and start["event"] == "start" and
            build["pid"] == start["pid"] and build["assembly"] == start["assembly"] and
            build["batch"] == receipt["batch"] and build["source"] == receipt["sourceSHA256"] and
            build["timelineSHA256"] == receipt["timelineSHA256"] and build["draftSHA256"] == receipt["draftSHA256"] and
            all(r["session"] == receipt["session"] for r in rows[1:]) and
            all(a["frame"] <= b["frame"] for a, b in zip(rows[1:], rows[2:])), "会话、卡片或程序集不符")
    paused = one(rows, "event", "wrist_paused")
    result = one(rows, "event", "wrist_result")
    status = result["status"]
    saved = status == "saved"
    require(receipt["status"] == {"saved": "saved", "conflict": "rolled_back", "cancelled": "cancelled"}[status]
            and receipt["clean"] and rows[-2]["event"] == "cleanup" and rows[-2]["empty"] and
            rows[-1]["event"] == "complete", "回执状态或清场异常")
    before = len(left) + len(inherited)
    require(paused["clock"] == result["clock"] == .25 and paused["duration"] == result["duration"] > 1 and
            paused["tracks"] == result["before"] == before and result["protected"] and
            result["restored"] == (not saved), "暂停时间、原轨或时长未恢复")
    cards = events(rows, "persistence_card")
    require(cards[0]["sha256"] == build["source"] and cards[0]["stage"] == "source", "源卡不符")
    card = path.with_name("edited.png")
    if saved:
        require(len(cards) == 2 and cards[1]["stage"] == "saved" and
                cards[1]["sha256"] == digest(card) == receipt["cardSHA256"], "另存卡不符")
    else:
        require(len(cards) == 1 and not card.exists(), "回退时意外另存")

    regs = events(rows, "registered")
    added = events(rows, "wrist_added")
    removed = events(rows, "wrist_removing")
    expected = targets
    if status == "conflict":
        require(targets[-1]["guideObjectPath"] == "cf_t_hand_L(work)" and
                targets[-1]["dictKey"] in left, "冲突目标不在原卡")
        expected = targets[:-1]
    require(len(added) == result["added"] == len(expected) > 0 and
            len(added) == receipt["added"] and len(removed) == receipt["removed"] and
            result["tracks"] == (before + len(added) if saved else before) and
            [r["hash"] for r in removed] == ([] if saved else [r["hash"] for r in reversed(regs)]),
            "注册数量或撤销顺序异常")
    right = dict(inherited)
    for target, reg, edit in zip(expected, regs, added, strict=True):
        owner = edit["person"]
        require(owner == reg["actor"] == target["dictKey"] and owner not in right and
                edit["path"] == target["guideObjectPath"] == "cf_t_hand_R(work)" and
                reg["guide"] == paused["hands"][2 * paused["owners"].index(owner)]["guide"] and
                edit["degrees"] == target["degrees"], "右腕绑定或角度错误")
        right[owner] = edit["degrees"]
        require([k["t"] for k in edit["keys"]] == [0, .5, 1], "新增键时间错误")
        for key, x in zip(edit["keys"], [0, edit["degrees"], 0], strict=True):
            require(key["curve"] == [[0, 0, 0, 0], [1, 1, 0, 0]] and
                    angle(key["q"], Rotation.from_euler("x", x, degrees=True).as_quat()) < .001,
                    "新增旋转键或切线错误")
    frames = events(rows, "wrist_frame")
    times = np.array([r["clock"] for r in frames])
    require(len(frames) == result["frames"] == receipt["frames"] and bool(frames) == (status != "conflict") and
            all(r["playing"] and r["tracks"] == before + len(added) for r in frames) and
            all(a["frame"] + 1 == b["frame"] for a, b in zip(frames, frames[1:])), "实播帧不连续")
    steps = np.diff(np.r_[0., times])
    require(np.all((steps > 0) & (steps < .1)), "播放时钟中断")
    if saved:
        require(len(frames) > 2 and times[-2] < 1 <= times[-1], "播放未覆盖完整往返")
    if inherited and status == "cancelled":
        require(.48 <= times[-1] < 1, "未在中段取消")
    return dict(status=status, frames=len(frames), added=len(added), removed=len(removed),
                pausedSeconds=paused["clock"], maxStepSeconds=float(steps.max()) if frames else None,
                lastPlaybackSeconds=float(times[-1]) if frames else None,
                nearPeakSeconds=float(times[np.argmin(abs(times - .5))]) if frames and times[-1] >= .48 else None,
                hands=motion(paused, frames, result, left, right, inherited))


def resume_baseline(parent, report):
    previous = json.loads((parent / "执行回执.json").read_bytes())["jobs"]["copy"]
    original = previous["receipt"]
    left = baseline(original["sourceSHA256"])
    audit_job(parent / "外部调用/observations.jsonl", previous, left, {})
    first, second = sorted(left)
    existing, = previous["request"]["targets"]
    retry = report["jobs"]["retry"]
    new, = retry["request"]["targets"]
    require(existing["dictKey"] == first and existing["degrees"] == 8 and
            new["dictKey"] == second and new["degrees"] == -6, "前后两次编辑人物或峰值不符")
    before = report["scene"]
    after = report["otherCard"]["scene"]
    require(before["timelineSHA256"] == original["savedTimelineSHA256"] and
            before["keys"] == original["keys"] == 9 and before["tracks"] == 3 and
            after["timelineSHA256"] == retry["receipt"]["savedTimelineSHA256"] and
            after["keys"] == retry["receipt"]["keys"] == 12 and after["tracks"] == 4,
            "重读另存卡时轨道或键数不符")
    checks = report["otherCard"]["preflight"]["checks"]
    require([c["dictKey"] for c in checks] == [first, second] and
            all(c["guideObjectPath"] == "cf_t_hand_R(work)" and len(c["existingTracks"]) == 1 for c in checks)
            and checks[0]["existingTracks"] != checks[1]["existingTracks"], "另存后右腕轨道绑定不唯一")
    return original["cardSHA256"], left, {first: existing["degrees"]}


def audit(directory, parent=None):
    report = json.loads((directory / "执行回执.json").read_bytes())
    jobs = report["jobs"]
    if parent is not None:
        expected = {"cancel": "cancelled", "retry": "saved"}
        embedded = ["retry"]
        source, left, inherited = resume_baseline(parent, report)
    else:
        expected = {"copy": "saved"}
        embedded = ["copy"]
        source = jobs["copy"]["receipt"]["sourceSHA256"]
        left = baseline(source)
        inherited = {}
        if len(jobs) > 1:
            expected.update(pair="saved", conflict="rolled_back", cancel="cancelled", retry="saved")
            embedded.append("pair")
    if len(jobs) > 1:
        require(jobs["cancel"]["request"]["targets"] == jobs["retry"]["request"]["targets"],
                "取消与重试请求不一致")
    require(jobs.keys() == expected.keys() and
            all(k == j["request"]["id"] == j["receipt"]["id"] and j["receipt"]["status"] == expected[k]
                for k, j in jobs.items()), "作业集合、任务编号或预期结果不符")
    require(report["embedded"]["executions"] == [jobs[k]["receipt"] for k in embedded],
            "双入口执行回执不符")
    results = {}
    by_hash = {j["logSHA256"]: k for k, j in jobs.items()}
    for path in sorted(directory.glob("*/observations.jsonl")):
        name = by_hash[digest(path)]
        require(name not in results and jobs[name]["receipt"]["sourceSHA256"] == source, "重复作业或混入其他卡")
        results[name] = audit_job(path, jobs[name], left, inherited)
    require(results.keys() == jobs.keys() and report["sourceUnchanged"], "缺少作业或原卡发生变化")
    return dict(sourceSHA256=source, toleranceDeg=TOLERANCE_DEG, jobs=results,
                frames=sum(r["frames"] for r in results.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--parent", type=Path, help="接续三轨卡时指定上次执行回执所在目录")
    args = parser.parse_args()
    print(json.dumps(audit(args.directory, args.parent), ensure_ascii=False, indent=2, allow_nan=False))
