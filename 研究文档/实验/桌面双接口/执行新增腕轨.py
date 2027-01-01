"""第 22 批双人物卡的腕轨新增、冲突和中途取消。内置接口使用本地模拟模型。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import uuid
import sys

from 执行联合卡 import ask_fixture, base, collect, release_jobs, save
from 校验双接口 import exe, here, session
from 常驻工作室 import (HOST, JOBS, ME, WORK, compile_cs, digest, isolated, probe_sources,
                   recorder, running, wait_until)

DEFAULT_CARD = base / "22 单侧隔离与双人物回退/双人物回退/女预设/精简/腕轨冲突/已有腕轨.png"
TOOL = "kkai_add_wrists"


def prepare(card):
    isolated()
    pid = running()
    if not pid or (WORK / "ready").read_text("ascii") != str(pid) or (WORK / "stop").exists():
        raise RuntimeError("请先启动精简常驻工作室")
    identity = "KkaiBatch" + uuid.uuid4().hex
    folder = WORK / identity
    folder.mkdir()
    sources = [recorder(folder), *probe_sources()]
    probe = folder / (identity + ".dll")
    compile_cs(WORK, probe, sources, session=True)
    probe = probe.rename(folder / "probe.dll")
    files = [*sources, HOST, WORK / ME, WORK / "CharaStudio.exe", WORK / "BepInEx/plugins/Timeline.dll",
             WORK / "CharaStudio_Data/Managed/Assembly-CSharp.dll", probe, exe, Path(__file__),
             here / "执行联合卡.py", here / "校验双接口.py"]
    files.extend(p for p in here.glob("kkai_*.go") if not p.name.endswith("_test.go"))
    save(folder / "run.json", dict(pid=pid, assembly=identity, wristSource=digest(card),
                                   hashes={p.name: digest(p) for p in files}))
    os.environ["KKAI_STUDIO_RUN"] = str(folder)
    return folder


def embedded(card, requests):
    def steps(replies):
        if len(replies) < len(requests):
            return TOOL, requests[len(replies)]

    reply = ask_fixture(card, "请在隔离工作室执行指定腕轨请求，同一任务直接复读回执。",
                        steps, tool_count=10)
    assert reply["calls"] == [TOOL] * len(requests)
    assert len(reply.get("executions", [])) == len(requests), reply
    return reply


def cancel_playback(call, batch, request, at=0):
    log = batch / "rebind/observations.jsonl"

    def reached():
        if not log.is_file():
            return False
        # 只读已换行的帧，工作室可能正在写下一条。
        for line in reversed(log.read_bytes().split(b"\n")[:-1]):
            if b'"wrist_frame"' in line:
                return json.loads(line)["clock"] >= at
        return False

    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(call, TOOL, reject=True, **request)
        wait_until(lambda: job.done() or reached(), 60, "等待新增轨实播", interval=.025)
        if not job.done():
            call.cancel()
        job.result()
    wait_until(lambda: batch.with_suffix(".done").exists(), 95, "等待取消回退")
    assert (batch / "rebind/cancel").is_file()


def standard(call, card, verify, prefix, right, quick):
    left = dict(right[0], guideObjectPath="cf_t_hand_L(work)")
    assert call("kkai_preflight", targets=right)["canAddAll"]
    assert not call("kkai_preflight", targets=[right[0], left])["canAddAll"]
    primary = dict(right[0], degrees=8)
    copy = dict(id="copy", targets=[primary])
    pair = dict(id="pair", targets=[primary, dict(right[1], degrees=-6)])
    if not quick:
        for targets in ([], [primary, primary], [dict(primary, guideObjectPath="cf_t_hand_R")]):
            call(TOOL, reject=True, id="bad", targets=targets)
        assert not list(JOBS.glob(prefix + "*"))
    receipt = call(TOOL, **copy)
    verify(copy, "外部调用", "saved", receipt)
    call(TOOL, reject=True, id="copy", targets=[dict(primary, degrees=7)])
    reply = embedded(card, [copy] if quick else [copy, pair])
    assert reply["executions"][0] == receipt
    if not quick:
        second = reply["executions"][1]
        verify(pair, "内置调用", "saved", second)
        assert call(TOOL, **pair) == second
        conflict = dict(id="conflict", targets=[primary, dict(left, degrees=4)])
        verify(conflict, "已有轨冲突", "rolled_back", call(TOOL, **conflict))
        cancel = dict(pair, id="cancel")
        cancel_playback(call, JOBS / (prefix + "cancel"), cancel)
        verify(cancel, "中途取消", "cancelled", call(TOOL, **cancel))
        retry = dict(cancel, id="retry")
        verify(retry, "取消后重试", "saved", call(TOOL, **retry))
    return reply


def run(card, out, quick, resume_card=False):
    if out.exists() or out.is_relative_to(WORK):
        raise ValueError("请指定隔离目录外的新证据目录")
    folder = prepare(card)
    run_info = json.loads((folder / "run.json").read_bytes())
    prefix = "desktop-" + folder.name + "-"
    out.mkdir(parents=True)
    print("Studio", folder.name, flush=True)
    mcp = dict(successes=0, rejections=0)
    receipts = {}
    outputs = {}

    def verify(request, label, expected, receipt):
        name = request["id"]
        batch = JOBS / (prefix + name)
        dest = out / label
        collect(folder, name, dest)
        rows = [json.loads(line) for line in (dest / "observations.jsonl").read_bytes().splitlines()]
        assert receipt["id"] == name and receipt["batch"] == batch.name
        assert receipt["status"] == expected and receipt["clean"] is True, receipt
        assert receipt["session"] == rows[1]["session"] and receipt["session"]
        assert receipt["sourceSHA256"] == run_info["wristSource"] == rows[0]["source"]
        assert rows[0]["batch"] == batch.name and rows[0]["pid"] == run_info["pid"]
        assert rows[-2]["event"] == "cleanup" and rows[-2]["empty"] and rows[-1]["event"] == "complete"
        saved = dest / "edited.png"
        if expected == "saved":
            assert digest(saved) == receipt["cardSHA256"] != receipt["sourceSHA256"]
            assert receipt["keys"] == scene["keys"] + 3 * len(request["targets"])
        else:
            assert not saved.exists() and not receipt.get("cardSHA256")
        receipts[name] = dict(request=request, receipt=receipt, logSHA256=digest(dest / "observations.jsonl"))
        outputs[batch] = dest
        print(name, expected, receipt["session"], flush=True)

    with session(card, mcp, studio=True, tool_count=10) as call:
        assert TOOL in mcp["tools"]
        scene = call("kkai_scene")
        keys = sorted(p["dictKey"] for p in call("kkai_objects", kind=0)["objects"])
        assert len(keys) == 2
        right = [dict(dictKey=k, guideObjectPath="cf_t_hand_R(work)") for k in keys]
        if resume_card:
            assert scene["tracks"] == 3 and scene["keys"] == 9
            assert not call("kkai_preflight", targets=right[:1])["canAddAll"]
            assert call("kkai_preflight", targets=right[1:])["canAddAll"]
            cancel = dict(id="cancel", targets=[dict(right[1], degrees=-6)])
            cancel_playback(call, JOBS / (prefix + "cancel"), cancel, at=.48)
            verify(cancel, "中途取消", "cancelled", call(TOOL, **cancel))
            retry = dict(cancel, id="retry")
            reply = embedded(card, [retry])
            saved = reply["executions"][0]
            verify(retry, "取消后重试", "saved", saved)
            assert call(TOOL, **retry) == saved
        else:
            reply = standard(call, card, verify, prefix, right, quick)
        assert call("kkai_scene") == scene

    other = dict(successes=0, rejections=0)
    label = "取消后重试" if resume_card else "外部调用"
    with session(out / label / "edited.png", other) as read:
        assert TOOL not in other["tools"]
        if resume_card:
            other["scene"] = read("kkai_scene")
            assert other["scene"]["tracks"] == 4 and other["scene"]["keys"] == 12
            assert other["scene"]["timelineSHA256"] == saved["savedTimelineSHA256"]
            other["preflight"] = read("kkai_preflight", targets=right)
            assert all(len(c["existingTracks"]) == 1 for c in other["preflight"]["checks"])
    assert {p.stem for p in JOBS.glob(prefix + "*.done")} == {b.name for b in outputs}
    assert len({r["receipt"]["session"] for r in receipts.values()}) == len(receipts)
    assert digest(card) == run_info["wristSource"] and running() == run_info["pid"]
    save(out / "执行回执.json", dict(mcp=mcp, embedded=reply, scene=scene, jobs=receipts,
                                   otherCard=other, sourceUnchanged=True))
    release_jobs(outputs, folder)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("校验需要启用断言")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--card", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-only", action="store_true", help="只为指定卡准备隔离执行目录，供 MCP 或内置接口使用")
    mode.add_argument("--resume-card", action="store_true", help="重新载入三轨另存卡，中段取消，再从内置入口重试")
    mode.add_argument("--quick", action="store_true", help="仅实机另存一次并从内置入口复读")
    args = parser.parse_args()
    if args.prepare_only:
        if not args.card or not args.card.is_file() or args.output:
            parser.error("--prepare-only 需要 --card 指定原卡，结果保存在隔离工作室的任务目录中")
        print(prepare(args.card.resolve()))
        sys.exit(0)
    if not args.output:
        parser.error("回归采集需要 --output 指定新目录")
    if args.resume_card and not args.card:
        parser.error("--resume-card 需要 --card 指定三轨另存卡")
    run((args.card or DEFAULT_CARD).resolve(), args.output.resolve(), args.quick, args.resume_card)
