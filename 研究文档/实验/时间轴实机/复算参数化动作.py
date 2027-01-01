"""并行复算第 25 批。写入新目录前先核对四份复算与一份诊断结果与原始采集的逐组对应关系。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from 校验批采 import require, schedule


TASKS = ("上肢对照", "身体曲线", "骨盆与坐起", "接触与支撑")


def run(batch, task):
    prefix = "诊断" if task == "踝骨漂移" else "复算"
    script = Path(__file__).with_name(prefix + task + ".py")
    data = subprocess.check_output([sys.executable, "-B", "-X", "utf8", str(script), str(batch)],
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return json.loads(data)


def contact_rows(data):
    require(data["complete"], "接触与支撑未完成")
    sources = {k: v["sha256"] for k, v in data["input"]["logs"].items()}
    rows = []
    for person, actions in data["clips"].items():
        for key, item in actions.items():
            job = item["log"]
            require(job.split("/")[1] == item["person"] == person and item["action"] == key and
                    0 < item["samples_used"] <= item["group_frames"], job + "/" + key)
            rows.append((job + "/" + key, item["group_frames"]))
    return rows, sources


def check(receipt, results):
    report = json.loads(receipt)
    fingerprint = hashlib.sha256(receipt).hexdigest()
    plan = {f"{profile}/P{i:02}/{part}": group for (i, part, profile), group in schedule().items()}
    require(report["complete"] and set(report["jobs"]) == set(plan), "任务列表不符")
    expected = {}
    for job, actions in plan.items():
        records = report["jobs"][job]["groups"]
        require(records.keys() == actions.keys(), job + " 验收动作不符")
        for action, tracks in actions.items():
            r = records[action]
            require(r["tracks"] == tracks and r["keys"] == 5 * tracks, job + "/" + action)
            expected[job + "/" + action] = r["frames"]

    seen = set()
    counts = {}
    for task in TASKS:
        data = results[task]
        if task == "上肢对照":
            rows = []
            for sample in data["samples"]:
                job, = sample["jobs"]
                rows.append((job + "/" + sample["action"], sample["frames"]))
            sources = data["logs"]
            require(len(data["profile_pairs"]) == 96 and len(data["card_pairs"]) == 480, "上肢配对不全")
        elif task == "接触与支撑":
            rows, sources = contact_rows(data)
        else:
            rows = [(k, v["frames"]) for k, v in data["clips"].items()]
            sources = data["sources"]
        identity = data["input"] if task == "接触与支撑" else data
        require(identity["acceptance_sha256"] == fingerprint, task + " 验收版本不符")
        jobs = {key.rsplit("/", 2)[0] for key, _ in rows}
        require(sources == {k: report["jobs"][k]["sha256"] for k in jobs}, task + " 日志校验不符")
        for key, frames in rows:
            require(key not in seen and key in expected and expected[key] == frames, "重复、缺失或帧数不符 " + key)
            seen.add(key)
        counts[task] = dict(groups=len(rows), frames=sum(n for _, n in rows))
    require(seen == set(expected) and len(seen) == report["totals"]["groups"] == 456 and
            sum(expected.values()) == report["totals"]["frames"] == 55016, "复算覆盖范围不完整")
    diagnostic = results["踝骨漂移"]
    require(diagnostic["acceptance_sha256"] == fingerprint and
            {job: card["sha256"] for job, card in diagnostic["cards"].items()} == results["骨盆与坐起"]["sources"],
            "诊断使用的实测数据不符")
    for job, card in diagnostic["cards"].items():
        cases = card["cases"]
        for key, r in cases.items():
            require(r["frames"] == expected[job + "/" + key.rsplit("/", 1)[0]], "诊断帧数有误")
        require({k.rsplit("/", 1)[0] for k in cases} ==
                {k for k in plan[job] if k.startswith(("plant/", "walk/", "sit/deep_", "sit/seat_"))},
                "诊断动作缺失")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--output", type=Path, help="新建结果目录。省略时只复算并打印核对统计。")
    args = parser.parse_args()
    receipt = (args.batch / "采集验收.json").read_bytes()
    tasks = (*TASKS, "踝骨漂移")
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        results = dict(zip(tasks, pool.map(lambda task: run(args.batch, task), tasks), strict=True))
    counts = check(receipt, results)
    payload = {name: (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()
               for name, data in results.items()}
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in payload.items():
            (args.output / (name + ".json")).write_bytes(data)
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
