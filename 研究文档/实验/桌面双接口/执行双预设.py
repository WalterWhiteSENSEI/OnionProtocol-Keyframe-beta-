"""生成原生双预设标定卡，实机执行肩肘和主相机的联合草稿。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import time
import uuid

from 执行联合卡 import (WORK, JOBS, HOST, isolated, running, compile_cs, recorder, digest, probe_sources,
                    wait_until, here, prepare, session, ask_fixture, save, collect, release_jobs)


def records(path):
    return [json.loads(line) for line in (path / "observations.jsonl").read_bytes().splitlines()]


def create(out, *, bent=False, follow=False):
    isolated()
    pid = running()
    if not pid or (WORK / "ready").read_text("ascii") != str(pid) or (WORK / "stop").exists():
        raise RuntimeError("请先启动常驻工作室")
    if out.exists() or out.is_relative_to(WORK):
        raise ValueError("请指定隔离目录外的新目录")
    identity = "KkaiBatch" + uuid.uuid4().hex
    batch = JOBS / ("pair-" + identity)
    folder = batch / "rebind"
    folder.mkdir(parents=True)
    probe = batch / (identity + ".dll")
    sources = probe_sources()
    compile_cs(WORK, probe, [recorder(batch), *sources], session=True)
    probe = probe.rename(batch / "probe.dll")
    files = [*sources, HOST, probe, Path(__file__), WORK / "BepInEx/plugins/Timeline.dll",
             WORK / "CharaStudio_Data/Managed/Assembly-CSharp.dll",
             *[WORK / f"abdata/custom/presets_{sex}_00.unity3d" for sex in ("f", "m")]]
    build = dict(event="build", batch=batch.name, task="rebind", pid=pid, assembly=identity,
                 hashes={p.name: digest(p) for p in files})
    (folder / "observations.jsonl").write_text(json.dumps(build) + "\n", encoding="utf8")
    (batch / "tasks.txt").write_text("rebind", encoding="ascii")
    (folder / "make-pair").touch()
    if bent:
        (folder / "bent").touch()
    if follow:
        (folder / "follow").touch()
    print(batch.name, flush=True)
    batch.with_suffix(".ready").touch(exist_ok=False)
    wait_until(lambda: batch.with_suffix(".done").exists(), 90, "等待原生卡")
    rows = records(folder)
    if rows[-1]["event"] != "complete":
        raise RuntimeError([r for r in rows if "error" in r] or rows[-1])
    assert rows[-2]["empty"] and rows[1]["assembly"] == identity and rows[1]["pid"] == pid
    dest = out / "原卡"
    dest.mkdir(parents=True)
    for name in ("observations.jsonl", "pair.png"):
        shutil.copyfile(folder / name, dest / name)
    release_jobs({batch: dest})
    for r in rows:
        if r["event"] in ("pair_preset", "pair_rig", "pair_camera", "persistence_card", "cleanup"):
            print(r)


def perform(out, cxx, *, fixture=None, shot=None):
    fixture = fixture or out / "原卡"
    out.mkdir(parents=True, exist_ok=True)
    card = fixture / "pair.png"
    if any((out / name).exists() for name in ("取消", "重试", "执行回执.json")):
        raise FileExistsError("已有结果，请使用新目录")
    folder = prepare(cxx, pair=fixture)
    print("Studio", folder.name, flush=True)
    rec = dict(successes=0, rejections=0)
    timings = {}
    shot = shot or dict(worldDelta=[-.021, .088, .055], worldPole=[0, -1, .4], fov=40)
    prefix = "desktop-" + folder.name + "-"

    def execute(name, proposal):
        return dict(id=name, shot=shot, timelineSHA256=proposal["timelineSHA256"],
                    draftSHA256=proposal["draftSHA256"])

    def steps(replies):
        if not replies:
            return "kkai_shot", shot
        if len(replies) == 1:
            return "kkai_execute", execute("retry", json.loads(replies[0]))

    with session(card, rec, studio=True) as call:
        assert "kkai_shot" in rec["tools"]
        summary = call("kkai_scene")
        tracks = call("kkai_tracks")["tracks"]
        objects = call("kkai_objects")["objects"]
        expected = (23, 7) if "followKey" in shot else (15, 5)
        assert (summary["keys"], summary["tracks"]) == expected and summary["objects"] == 2
        invalid = [dict(worldDelta=[1, 0, 0]), dict(worldPole=[0, 0, 0]), dict(fov=60)]
        if "peak" in shot:
            invalid.extend([dict(peak=1), dict(segments=33)])
        if "followKey" in shot:
            invalid.extend([dict(followKey=-1), dict(followKey=9999)])
        for patch in invalid:
            call("kkai_shot", reject=True, **(shot | patch))
        start = time.perf_counter_ns()
        draft = call("kkai_shot", **shot)
        timings["draft_us"] = (time.perf_counter_ns() - start) // 1000
        args = execute("cancel", draft)
        for patch in [dict(timelineSHA256="0"*64), dict(draftSHA256="0"*64), dict(shot=shot | dict(fov=41))]:
            call("kkai_execute", reject=True, **(args | patch))
        assert not list(JOBS.glob(prefix+"*"))
        batch = JOBS / (prefix + "cancel")
        log = batch / "rebind/observations.jsonl"
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(call, "kkai_execute", reject=True, **args)
            wait_until(lambda: job.done() or (log.exists() and
                       log.read_bytes().replace(b' ', b'').count(b'"stage":"playing"') >= 10), 45, "等待混合轨实播")
            if not job.done():
                call.cancel()
            job.result()
        collect(folder, "cancel", out / "取消")
        rows = records(out / "取消")
        assert (batch / "rebind/cancel").exists() and not (batch / "rebind/edited.png").exists()
        assert rows[-2]["empty"] and any(r["event"] == "rollback" and r["restored"] for r in rows)
        print("cancelled and rolled back", flush=True)
        start = time.perf_counter_ns()
        reply = ask_fixture(card, "请按给定世界位移求解两人右腕和镜头，并在隔离工作室重试执行。", steps)
        timings["embedded_us"] = (time.perf_counter_ns() - start) // 1000
        assert reply["calls"] == ["kkai_shot", "kkai_execute"] and reply["drafts"] == [draft], reply
        assert len(reply.get("executions", [])) == 1, reply
        receipt = reply["executions"][0]
        collect(folder, "retry", out / "重试")
        if "peak" in shot:
            draft_path = JOBS / (prefix + "retry") / "rebind/draft.xml"
            assert digest(draft_path) == draft["draftSHA256"] == digest(batch / "rebind/draft.xml")
            shutil.copyfile(draft_path, out / "重试/draft.xml")
        start = time.perf_counter_ns()
        replay = call("kkai_execute", **execute("retry", draft))
        assert replay == receipt
        timings["replay_receipt_us"] = (time.perf_counter_ns() - start) // 1000
        assert len(list(JOBS.glob(prefix+"*.done"))) == 2
        print(receipt, flush=True)
    for name, label in [("cancel", "取消"), ("retry", "重试")]:
        # The host renames the original ready marker twice. LastWriteTime stays at publication.
        published = (JOBS / (prefix + name + ".done")).stat().st_mtime_ns
        seen = (int(records(out / label)[1]["utc_ticks"]) - 621355968000000000) * 100
        timings[name] = dict(published_ns=published, probe_start_ns=seen, queue_us=(seen-published)//1000)
    assert digest(card) == receipt["sourceSHA256"] and running() == rows[0]["pid"]
    if "peak" in shot:
        rec["replayed"] = replay
        rec["jobs"] = len(list(JOBS.glob(prefix+"*.done")))
    save(out / "执行回执.json", dict(mcp=rec, scene=summary, objects=objects, tracks=tracks, shot=shot,
                                   draft=draft, embedded=reply, timings=timings))
    release_jobs({JOBS / (prefix + "cancel"): out / "取消", JOBS / (prefix + "retry"): out / "重试"}, folder)


def fixed_control(out, cxx):
    """同卡同动作，单独实播镜头平移量为零的草稿。"""
    dest = out / "固定机位"
    if dest.exists():
        raise FileExistsError(dest)
    original = json.loads((out / "执行回执.json").read_bytes())
    shot = dict(original["shot"])
    del shot["followKey"]
    fixture = out / "原卡"
    card = fixture / "pair.png"
    assert digest(card) == original["embedded"]["executions"][0]["sourceSHA256"]
    folder = prepare(cxx, pair=fixture)
    rec = dict(successes=0, rejections=0)
    with session(card, rec, studio=True) as call:
        draft = call("kkai_shot", **shot)
        assert draft["timelineSHA256"] == original["draft"]["timelineSHA256"]
        assert draft["draftSHA256"] != original["draft"]["draftSHA256"]
        receipt = call("kkai_execute", id="fixed", shot=shot, timelineSHA256=draft["timelineSHA256"],
                       draftSHA256=draft["draftSHA256"])
    collect(folder, "fixed", dest)
    xml = JOBS / receipt["batch"] / "rebind/draft.xml"
    assert digest(xml) == draft["draftSHA256"] and digest(dest / "edited.png") == receipt["cardSHA256"]
    shutil.copyfile(xml, dest / "draft.xml")
    save(dest / "执行回执.json", dict(mcp=rec, shot=shot, draft=draft, receipt=receipt))
    release_jobs({JOBS / receipt["batch"]: dest}, folder)
    print(receipt, flush=True)


def run_motion(out, cxx, *, posed=False, segments=4, peak=None, fixture=None, follow=False):
    if posed or follow:
        if fixture is not None:
            raise ValueError("弯肘试验需要使用本批起姿卡")
        if not (out / "原卡").exists():
            create(out, bent=True, follow=follow)
        shot = dict(worldDelta=[-.01, .065, .03], worldPole=[0, -1, 0], fov=38, peak=.375)
    else:
        fixture = fixture or here.parents[1] / "实验数据/实机采集/09 双预设混合轨/原卡"
        shot = dict(worldDelta=[-.021, .088, .055], worldPole=[0, -1, .4], fov=40, peak=.5)
    if follow:
        rows = records(out / "原卡")
        preset, = [r for r in rows if r["event"] == "pair_preset" and r["name"] == "ill_Default_Female"]
        shot["followKey"] = preset["key"]
    if peak is not None:
        shot["peak"] = peak
    shot["segments"] = segments
    perform(out, cxx, fixture=fixture, shot=shot)
    if follow:
        fixed_control(out, cxx)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("校验需要启用断言")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cxx", type=Path, default=shutil.which("g++"))
    parser.add_argument("--motion", choices=["neutral", "posed", "follow"])
    parser.add_argument("--segments", type=int, default=4)
    parser.add_argument("--peak", type=float)
    args = parser.parse_args()
    if not args.cxx:
        parser.error("请指定 --cxx")
    out = args.output.resolve()
    if out.is_relative_to(WORK):
        parser.error("请选择隔离副本之外的目录")
    if args.motion:
        run_motion(out, args.cxx.resolve(), posed=args.motion == "posed", follow=args.motion == "follow",
                   segments=args.segments, peak=args.peak)
    else:
        if not (out / "原卡").exists():
            create(out)
        perform(out, args.cxx.resolve())
