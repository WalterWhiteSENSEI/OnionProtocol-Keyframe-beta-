"""一次调度四套已就绪的隔离工作室。只复制独立人物卡到各自临时任务目录。"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import uuid

import 常驻工作室 as host

PROFILES = ("精简", "ABMX", "ABMX与FKIK", "骨骼插件与Az")
COUNTS = {"arm": 8, "body": 24, "contact": 20, "compat": 8}


FULL_COUNTS = {"whole": 10, "lower": 18, "interact": 16, "native": 8}


def full_schedule(profile):
    # 同一动作跨环境配对，早期先跑容易出现骨长误差的两张卡。
    cards_order = (4, 5, 1, 0, 2, 3)
    if profile in ("ABMX", "ABMX与FKIK"):
        return [(n, part) for part in ("lower", "interact") for n in cards_order]
    return ([(n, "whole") for n in cards_order] +
            [(n, part) for part in ("lower", "interact") for n in (4, 5)] +
            [(n, "native") for n in cards_order])


def candidates(root):
    for sex in ("female", "male"):
        files = (root / sex).rglob("*.png")
        for path in sorted(files, key=lambda p: (p.stat().st_size, p.as_posix())):
            if path.stat().st_size > 10 * 1024**2:
                continue
            with path.open("rb") as stream:
                data = stream.read(2 * 1024**2)
            marker = b"shapeValueBody\xdc\x00,"
            pos = data.find(marker)
            if pos < 0 or "【KoiKatuChara】".encode() not in data[:pos]:
                continue
            pos += len(marker)
            if len(data) < pos + 220 or not all(data[i] == 202 for i in range(pos, pos + 220, 5)):
                continue
            shape = [struct.unpack_from(">f", data, i + 1)[0] for i in range(pos, pos + 220, 5)]
            if all(-.5 < v < 1.6 for v in shape):
                yield sex, path, shape


def cards(root, manifest):
    pool = list(candidates(root))
    if manifest:
        hashes = json.loads(manifest.read_bytes())["cards"]
        available = {host.digest(path): (sex, path, shape) for sex, path, shape in pool}
        if len(hashes) != 6 or not set(hashes).issubset(available):
            raise ValueError("清单中的六张原始人物卡未在本机全部找到")
        return [available[h] for h in hashes]
    chosen = []
    for i, height in enumerate((.1, .3, .5, .6, .8, .92)):
        sex = "male" if i == 5 else "female"
        choices = [c for c in pool if c[0] == sex and c not in chosen]
        if not choices:
            raise ValueError("原生恋活人物卡不足，请检查卡库目录")
        chosen.append(min(choices, key=lambda c: abs(c[2][0] - height) + c[1].stat().st_size / 1e8))
    return chosen


def schedule(profile):
    if profile == "ABMX":
        return [(n, "body") for n in range(1, 6)]
    if profile == "ABMX与FKIK":
        return [(n, "contact") for n in range(6)]
    jobs = [(n, part) for n in range(6) for part in ("arm", "compat")]
    if profile == "精简":
        jobs.insert(1, (0, "body"))
    return jobs


def evidence(log, profile, person, part, people):
    expected = [people[person]]
    if part in ("contact", "interact", "replay"):
        expected.append(people[(person + 1) % 6])
    actors = 0
    frames = groups = 0
    with log.open(encoding="utf8") as stream:
        build = json.loads(next(stream))
        start = json.loads(next(stream))
        if (build["profile"], build["person"], build["part"]) != (profile, person, part):
            raise RuntimeError("作业来源和预期任务不一致")
        for field, (_, path, _) in zip(("source", "partner"), expected):
            if build[field] != host.digest(path):
                raise RuntimeError("人物卡与作业来源不符")
        if start["assembly"] != build["assembly"] or start["pid"] != build["pid"]:
            raise RuntimeError("任务与工作室不匹配")
        previous = None
        for line in stream:
            row = json.loads(line)
            event = row["event"]
            if event in ("failure", "cleanup_failure", "incomplete"):
                raise RuntimeError(row.get("error", event))
            if event == "bulk_actor":
                shape = expected[actors][2]
                if len(row["shape"]) != len(shape) or any(
                    not math.isclose(value, min(1, max(0, source)), abs_tol=1e-5)
                    for value, source in zip(row["shape"], shape)
                ):
                    raise RuntimeError("实载身形与源卡不符，检查卡片版本、插件或默认人物回退")
                actors += 1
            if event == "bulk_end":
                groups += 1
                frames += row["frames"]
            if event == "complete":
                if (previous and previous.get("empty") and previous["event"] == "cleanup"
                        and groups == ({"sync": 1, "refine": 7, "shoulder": 7, "replay": 8, **COUNTS, **FULL_COUNTS}[part]) and actors == len(expected)):
                    return groups, frames
            previous = row
    raise RuntimeError("任务不完整")


def stage_feedback(folder, profile, person, out, build):
    # Once per actor/environment. Measure error with the original target kept
    # fixed. Do not train feedback on the deliberately unreachable example.
    path = out / profile / f"P{person:02d}" / "native" / "observations.jsonl"
    rows = []
    names = set()
    with path.open("rb") as stream:
        origin = json.loads(next(stream))
        if any(origin[k] != build[k] for k in ("source", "profile", "person")) or origin["part"] != "native":
            raise ValueError("原生求解来源不一致")
        for line in stream:
            event = json.loads(line)
            if event["event"] == "bulk_begin":
                name = event["name"]
                tracks, samples = {}, []
            if event["event"] == "bulk_position":
                tracks[event["index"]] = event
            if event["event"] == "bulk_sample":
                if event["stage"] == "start":
                    base = event["actors"][0]["ik"]
                elif event["stage"] == "playing":
                    samples.append(event)
            if event["event"] != "bulk_end" or name == "beyond_reach":
                continue
            if set(tracks) != set(range(13)) or name in names or len(samples) != event["frames"]:
                raise ValueError("原生轨不完整")
            names.add(name)
            nearest = [min(samples, key=lambda r: abs(r["clock"] - t))["actors"][0]["ik"] for t in (.5, 1, 1.5)]
            for i, track in sorted(tracks.items()):
                keys = [k["delta"] for k in track["keys"]]
                if i in (3, 6, 9, 12) or (build["part"] == "shoulder" and 1 <= i <= 6):
                    endpoint = 3 if i <= 3 else 6 if i <= 6 else i
                    for k, state in enumerate(nearest, 1):
                        anchor = state[endpoint][1] if endpoint in (3, 6) else base[endpoint][3]
                        keys[k] = [d+a-b for d,a,b in zip(keys[k], anchor, state[endpoint][3], strict=True)]
                xyz = [v for point in keys for v in point]
                if len(xyz) != 15 or not all(math.isfinite(v) and abs(v) < 4 for v in xyz):
                    raise ValueError("错误补偿值")
                rows.append(" ".join(map(str, [name, 0, i, track["bone"], track["path"], *xyz])))
    if len(names) != 7:
        raise ValueError("补偿动作缺失")
    build["basis_sha256"] = host.digest(path)
    (folder / "tracks.txt").write_text("\n".join(rows), encoding="ascii")


def stage_selection(folder, source, profile, person, out, build):
    items = json.loads(source.read_bytes())
    job = f"{profile}/P{person:02d}/interact"
    item = items["jobs"][job]
    origin = out / job / "observations.jsonl"
    if (host.digest(origin) != item["sha256"] or items["times_s"] != [0, .5, 1, 1.5, 2]
            or len(item["motions"]) != 8):
        raise ValueError("选择结果或时钟与采集记录不同")
    with origin.open("rb") as stream:
        earlier = json.loads(next(stream))
    if any(earlier[k] != build[k] for k in ("source", "partner", "profile", "person")):
        raise ValueError("角色或实机环境与原始交互不符")
    rows = []
    for motion in item["motions"]:
        name = motion["name"] + "_" + motion["variant"]
        for track in motion["tracks"]:
            xyz = [float(x) for v in track["delta"] for x in v]
            if len(xyz) != 15 or not all(math.isfinite(x) and abs(x) < 4 for x in xyz):
                raise ValueError("重放键无效")
            rows.append(" ".join(map(str, [name, track["slot"], track["index"], track["bone"], track["path"], *xyz])))
    (folder / "tracks.txt").write_text("\n".join(rows), encoding="ascii")
    build["selection_sha256"] = host.digest(source)
    build["basis_sha256"] = item["sha256"]


def submit(work, profile, people, person, part, out, solver=None):
    jobs = work / "jobs"
    pid = int((work / "ready").read_text("ascii"))
    if (work.resolve() != work or (work / ".kkai-test").read_text("ascii") != host.MARKER
            or (work / "stop").exists()):
        raise RuntimeError("隔离目录未就绪")
    name = "KkaiBatch" + uuid.uuid4().hex
    batch = jobs / name
    folder = batch / "body"
    folder.mkdir(parents=True)
    labels = [str(person), part]
    sources = host.probe_sources()
    build = dict(event="build", assembly=name, pid=pid, profile=profile, person=person, part=part,
                 hashes={p.name: host.digest(p) for p in [*sources, work / "BepInEx/plugins/KkaiSession.dll",
                         work / "BepInEx/plugins/Timeline.dll", Path(__file__)]})
    if part in ("native", "sync"):
        import 全身求解 as native
        if solver is None:
            raise ValueError("需要原生求解器")
        build["hashes"].update({p.name: host.digest(p) for p in (
            native.SOURCE, Path(native.__file__), native.DEFAULT, solver)})
        build["goals"] = json.loads(native.DEFAULT.read_bytes())
    for slot, index in [("primary", person), ("partner", (person + 1) % 6)]:
        if slot == "partner" and part not in ("contact", "interact", "replay"):
            break
        sex, path, shape = people[index]
        dest = folder / "UserData/chara" / sex / (slot + ".png")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        build["source" if slot == "primary" else "partner"] = host.digest(dest)
        build[slot + "_height"] = shape[0]
        labels.append(sex)
    if part in ("refine", "shoulder"):
        stage_feedback(folder, profile, person, out, build)
    if part == "replay":
        stage_selection(folder, solver, profile, person, out, build)
    (folder / "bulk.txt").write_text("\n".join(labels), encoding="ascii")
    (batch / "tasks.txt").write_text("body", encoding="ascii")
    probe = batch / (name + ".dll")
    host.compile_cs(work, probe, [host.recorder(batch), *sources], session=True)
    probe.rename(batch / "probe.dll")
    log = folder / "observations.jsonl"
    log.write_text(json.dumps(build, ensure_ascii=False) + "\n", encoding="utf8")
    if int((work / "ready").read_text("ascii")) != pid:
        raise RuntimeError("工作室 PID 改变")
    batch.with_suffix(".ready").touch(exist_ok=False)
    print("start", profile, person, part, name, flush=True)
    if part in ("native", "sync"):
        host.wait_until(lambda: (folder / "pose.txt").exists() or (batch / "error.txt").exists()
                        or batch.with_suffix(".done").exists() or batch.with_suffix(".interrupted").exists(),
                        90, "未收到实机初始姿态 " + name, interval=.08)
        if (folder / "pose.txt").exists():
            native.respond(folder, solver, build["goals"])
    host.wait_until(lambda: batch.with_suffix(".done").exists() or batch.with_suffix(".interrupted").exists(),
                    300, "工作室超时 " + name, interval=.4)
    if (batch / "error.txt").exists():
        raise RuntimeError((batch / "error.txt").read_text("utf-8-sig")[:400])
    groups, frames = evidence(log, profile, person, part, people)
    dest = out / profile / ("P%02d" % person) / part
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / (part + ".jsonl" if part in ("replay", "refine", "sync", "shoulder") else log.name)
    if target.exists():
        raise FileExistsError(target)
    staged = dest / (name + ".partial")
    shutil.copyfile(log, staged)
    if host.digest(staged) != host.digest(log):
        raise RuntimeError("日志复制失败")
    staged.rename(target)
    print("done", profile, person, part, groups, frames, flush=True)
    if batch.resolve() == batch and batch.parent == jobs and batch.with_suffix(".done").exists():
        shutil.rmtree(batch)
        batch.with_suffix(".done").unlink()


def capture(work, profile, people, out, queue=None, solver=None):
    if work not in host.PROFILES or not (work / "ready").is_file():
        raise RuntimeError("请先启动对应的常驻工作室")
    failed = []
    for person, part in (schedule(profile) if queue is None else queue):
        log = out / profile / ("P%02d" % person) / part / (part + ".jsonl" if part in ("replay", "refine", "sync", "shoulder") else "observations.jsonl")
        if log.is_file():
            evidence(log, profile, person, part, people)
            continue
        try:
            submit(work, profile, people, person, part, out, solver)
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
            failed.append((person, part))
            print("采集失败", profile, person, part, str(exc)[:400], flush=True)
    if failed:
        raise RuntimeError(f"未完成任务 {failed}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("E:/H/Koikatu/UserData/chara"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, action="append")
    parser.add_argument("--full", type=Path, help="用第25批清单指定六卡，运行第26批")
    parser.add_argument("--part", action="append", choices=FULL_COUNTS)
    parser.add_argument("--binary", type=Path, help="预先编译的全身求解程序，原生动作必需")
    parser.add_argument("--replay", type=Path, help="仅重放已校验的交互选轨，沿用第26批目录")
    parser.add_argument("--refine", action="store_true", help="用实测骨点校正原生 7 组动作")
    parser.add_argument("--sync", action="store_true", help="原生求解首动作帧末复验")
    parser.add_argument("--shoulder", action="store_true", help="插件 P04/P05 肩肘腕共同平移对照")
    args = parser.parse_args()
    if args.shoulder:
        if args.refine or args.profile or args.sync:
            parser.error("--shoulder 单独使用")
        args.profile = ["骨骼插件与Az"]
        args.refine = True
    if args.sync:
        if not args.full or args.part or args.refine or args.replay:
            parser.error("--sync 仅与 --full 和 --binary 同用")
        args.part = ["native"]
    if args.refine:
        if not args.full or args.part or args.binary or args.replay:
            parser.error("--refine 与 --full 同用，单独执行实测补偿")
        args.part = ["native"]
    if args.replay:
        if not args.full or args.part or args.binary:
            parser.error("--replay 与 --full 同用，单独执行选轨重放")
        args.part = ["interact"]
        args.binary = args.replay
    if args.full and not args.refine and (not args.part or "native" in args.part) and (not args.binary or not args.binary.is_file()):
        parser.error("原生动作需要 --binary 指定全身求解程序")
    if args.part and not args.full:
        parser.error("--part 仅适用于 --full")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "批次清单.json"
    people = cards(args.root, manifest if manifest.exists() else args.full)
    hashes = [host.digest(c[1]) for c in people]
    if len(set(hashes)) != 6:
        raise RuntimeError("需要六张独立人物卡")
    tasks = full_schedule if args.full else schedule
    counts = FULL_COUNTS if args.full else COUNTS
    bound = Path(__file__).resolve().parents[2] / "实验数据/实机采集/25 参数化动作批采/批次清单.json"
    if args.full and (hashes != json.loads(args.full.read_bytes())["cards"]
                      or hashes != json.loads(bound.read_bytes())["cards"]):
        raise ValueError("本批下肢标定与人物卡绑定不同")
    if manifest.exists():
        current = json.loads(manifest.read_bytes())
        if current["counts"] != counts or current["jobs"] != {p: [list(j) for j in tasks(p)] for p in PROFILES}:
            raise ValueError("目录中的任务清单与本轮不一致")
    if not manifest.exists():
        data = dict(cards=hashes, heights=[c[2][0] for c in people],
                    jobs={k: tasks(k) for k in PROFILES}, counts=counts)
        with manifest.open("x", encoding="utf8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    def queue(profile):
        if args.shoulder:
            return [(i, "shoulder") for i in (4, 5)]
        override = "sync" if args.sync else "refine" if args.refine else "replay" if args.replay else None
        return [(n, override or part) for n, part in tasks(profile) if not args.part or part in args.part]

    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(capture, work, profile, people, out,
                               queue(profile), args.binary): profile
                   for work, (profile, _) in host.PROFILES.items() if profile in (args.profile or PROFILES)}
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                errors.append(futures[future])
                print("failed", futures[future], str(exc)[:600], flush=True)
    if errors:
        raise RuntimeError("需补采 " + ", ".join(errors))


if __name__ == "__main__":
    main()
