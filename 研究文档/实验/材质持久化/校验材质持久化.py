"""核对两件同款道具在原生场景重载前后的 Cutoff 和 ME 覆盖记录。"""
import hashlib
import json
from pathlib import Path
import sys

EXPERIMENTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EXPERIMENTS / "场景持久化"))
from 校验场景持久化 import card_audit, check_cleanup, require


def read_pair(sample):
    left, right = sample["objects"]
    require(left["key"] != right["key"] and
            sample["roots"] == sorted([left["key"], right["key"]]), "两个独立道具的根对象不匹配")
    for item, x in ((left, -.5), (right, .5)):
        slot = item["slot"]
        require(item["position"] == [x, 1, 0] and item["resource"] == [0, 0, 1] and
                slot["key"] == item["key"] and slot["value"] is not None, "材质槽或空间位置错误")
    for field in ("path", "index", "shader"):
        require(left["slot"][field] == right["slot"][field], "道具槽位不一致")
    require(left["slot"]["instance"] != right["slot"]["instance"], "两个道具共用材质实例")
    return left, right


def values(item):
    slot = item["slot"]
    return [slot[k] for k in ("value", "override", "original")]


def matches(sample, item, requested, baseline):
    if len(sample["records"]) != 1:
        return False
    record = sample["records"][0]
    return (record["key"] == item["key"] and record["property"] == "Cutoff"
            and float(record["value"]) == requested and float(record["original"]) == baseline)


def audit(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    build, start = rows[:2]
    require(build["event"] == "build" and start["event"] == "start" and
            rows[-1]["event"] == "complete" and start["task"] == "material" and
            all(start[k] == build[k] for k in ("task", "pid", "assembly")) and
            all(r["session"] == start["session"] for r in rows[1:]), "任务未完成或混入其他会话")

    def select(event):
        return [r for r in rows if r["event"] == event]

    cleanup = check_cleanup(rows, select("persistence_state"))
    empty = select("me_empty")
    require([r["stage"] for r in empty] == ["before", "cleared", "restore"] and
            all(not r["records"] for r in empty), "清空前后存在 ME 残留")
    card = card_audit(select("persistence_card"), path, "材质对照.png")
    samples = select("me_pair")
    require([s["stage"] for s in samples] == ["before", "changed", "loaded", "removed"] and
            all(s["property"] == "Cutoff" and s["requested"] == .625 for s in samples), "对照工况错误")
    frames = [s["frame"] for s in samples]
    require(cleanup["frames"][0] < frames[0] < frames[1] == card["frames"][0] < cleanup["frames"][1]
            < card["frames"][1] == frames[2] < frames[3] < cleanup["frames"][2], "清空或重载顺序错误")
    before, changed, loaded, removed = samples
    pairs = [read_pair(s) for s in samples]
    for old, edited, new, final in zip(*pairs, strict=True):
        require(old["instance"] == edited["instance"] != new["instance"] == final["instance"] and
                old["slot"]["renderer"] != new["slot"]["renderer"], "未重建道具和渲染器")
        require(all(old["slot"][k] == new["slot"][k] for k in ("path", "shader", "index")),
                "重载后材质槽位变更")
    baseline = [.5, None, None]
    edited = [.625, .625, .5]
    require(not before["records"] and all(values(item) == baseline for item in pairs[0]), "初始值异常")
    require(values(pairs[1][0]) == edited and pairs[0][1] == pairs[1][1] and
            matches(changed, pairs[1][0], .625, .5), "保存前的写入或旁观实例异常")
    require(not removed["records"] and all(values(item) == baseline for item in pairs[3]), "移除覆盖失败")
    target, control = pairs[2]
    return {"session": start["session"], "sha256": hashlib.sha256(data).hexdigest(),
            "property": "Cutoff", "card": card, "frames": frames,
            "target_values": [values(pair[0])[0] for pair in pairs],
            "control_values": [values(pair[1])[0] for pair in pairs],
            "reloaded_records": loaded["records"],
            "target_persisted": values(target) == edited and matches(loaded, target, .625, .5),
            "control_untouched": values(control) == baseline, "restored": cleanup}


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, allow_nan=False))
