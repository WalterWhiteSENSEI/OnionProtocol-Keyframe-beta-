"""按同环境、同人物、同目标的实播峰值进行测后选轨，输出局部实验的世界坐标增量。"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from 校验交互 import CASES, DUO, expected
from 校验批采 import check_keys, require


def choose(name, pair):
    fields = ("placement", "contact") if name in DUO else ("placement",)
    gains = []
    for field in fields:
        raw, adjusted = [pair[v][field]["u"] for v in ("raw", "adjusted")]
        require(all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in (raw, adjusted)),
                name + " 非法峰值")
        gains.append(raw - adjusted)
    # Keep raw on ties, or if closing the wrists pulls them away from the planned point.
    return "adjusted" if min(gains) >= 0 and max(gains) > 0 else "raw"


def extract(root, job, proof, manifest):
    profile, card, _ = job.split("/")
    person = int(card[1:])
    digest = hashlib.sha256()
    actors, motions = {}, {}
    with (root / job / "observations.jsonl").open("rb") as stream:
        for line in stream:
            digest.update(line)
            # The measurements were already made on the full stream. Decode only metadata and tracks.
            if b'"actors":' in line and b'"bulk_sample"' in line:
                continue
            row = json.loads(line)
            event = row["event"]
            if event == "build":
                require((row["profile"], row["person"], row["part"]) == (profile, person, "interact")
                        and row["source"] == manifest["cards"][person]
                        and row["partner"] == manifest["cards"][(person + 1) % 6], job + " 来源错配")
            else:
                require(row["session"] == proof["session"], job + " 会话不符")
            if event == "bulk_actor":
                actors[row["person"]] = (len(actors), row["targets"])
            elif event == "bulk_begin":
                key = row["name"]
                require(row["group"] == "interact" and key not in motions, job + " 组别重复")
                motions[key] = []
            elif event == "bulk_position":
                slot, bindings = actors[row["person"]]
                index = row["index"]
                binding = bindings[index]
                require(0 <= index < 13 and row["model"] == "guideObjectPos" and
                        all(binding[k] == row[k] for k in ("bone", "path", "guide")), job + " 目标绑定变化")
                check_keys(row)
                motions[key].append(dict(slot=slot, index=index, bone=row["bone"], path=row["path"],
                                         delta=[k["delta"] for k in row["keys"]]))
    require(digest.hexdigest() == proof["sha256"], job + " 原日志 SHA-256 与指标不符")
    require(len(actors) == 2 and {k: len(v) for k, v in motions.items()} == expected()
            and set(proof["pairs"]) == set(CASES), job + " 缺少配对或轨道")
    selected = []
    for name in CASES:
        variant = choose(name, proof["pairs"][name])
        selected.append(dict(name=name, variant=variant, tracks=motions[name + "_" + variant]))
    return dict(sha256=proof["sha256"], session=proof["session"], motions=selected)


def select(root, metrics):
    manifest = json.loads((root / "批次清单.json").read_bytes())
    jobs = {f"{profile}/P{n:02d}/interact" for profile, tasks in manifest["jobs"].items()
            for n, part in tasks if part == "interact"}
    require(metrics["complete"] and jobs and jobs == metrics["jobs"].keys(), "批次清单与交互验收范围不一致")
    selected = {job: extract(root, job, metrics["jobs"][job], manifest) for job in sorted(jobs)}
    counts = Counter()
    regressions = []
    for job, record in selected.items():
        for motion in record["motions"]:
            name = motion["name"]
            counts[motion["variant"]] += 1
            pair = metrics["jobs"][job]["pairs"][name]
            for field in (("placement", "contact") if name in DUO else ("placement",)):
                increase = pair["adjusted"][field]["u"] - pair["raw"][field]["u"]
                if increase > 0:
                    regressions.append(dict(job=job, name=name, metric=field, increase_u=increase))
    return dict(summary=dict(variants=counts, worsened_pairs=len({(r["job"], r["name"]) for r in regressions}),
                             worst=max(regressions, key=lambda r: r["increase_u"], default=None)),
                scope="测后候选，仅反映已测人物、环境与目标。双腕同时比较传递点误差和腕间距，单人比较原目标定位误差。未见场景待验证。",
                times_s=[0, .5, 1, 1.5, 2], curve="smoothstep", space="world_delta_u",
                jobs=selected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--metrics", type=Path, required=True)
    args = parser.parse_args()
    report = select(args.root, json.loads(args.metrics.read_bytes()))
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
