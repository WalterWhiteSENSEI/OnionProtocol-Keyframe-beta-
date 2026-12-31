"""隔离工作室内用桌面双入口执行联合卡草稿。HTTP 端只返回预设工具调用。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import uuid

from 校验双接口 import here, exe, session

timeline = here.parent / "时间轴实机"
sys.path.insert(0, str(timeline))
from 常驻工作室 import WORK, JOBS, ME, HOST, isolated, running, compile_cs, recorder, digest, probe_sources, wait_until

base = here.parents[1] / "实验数据/实机采集"
fixture = base / "07 联合标定/多人物整场景"
card = fixture / "联合场景.png"
wrist = dict(delta=[-.026, .098, .06], pole=[0, -1, .4])


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def prepare(cxx):
    isolated()
    pid = running()
    if not pid or (WORK / "ready").read_text("ascii") != str(pid) or (WORK / "stop").exists():
        raise RuntimeError("请先启动常驻工作室")
    rows = [json.loads(line) for line in (fixture / "observations.jsonl").read_bytes().splitlines()]
    assert next(r for r in rows if r["event"] == "persistence_card")["sha256"] == digest(card)
    chain = next(r["nodes"] for r in rows if r["event"] == "chain")
    assert [n["name"] for n in chain] == ["cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R"]
    upper, lower = [[row[3] for row in n["local"][:3]] for n in chain[1:]]
    identity = "KkaiBatch" + uuid.uuid4().hex
    folder = WORK / identity
    folder.mkdir()
    sources = probe_sources()
    cpp = timeline / "手臂逆解.cpp"
    env = dict(os.environ, PATH=str(cxx.parent) + os.pathsep + os.environ["PATH"], TEMP=str(folder), TMP=str(folder))
    with ThreadPoolExecutor(max_workers=2) as pool:
        compiler = pool.submit(subprocess.run, [cxx, "-std=c++14", "-O3", "-ffp-contract=off", "-static",
                               cpp, "-o", folder / "arm.exe"], env=env, cwd=folder, check=True)
        probe = folder / (identity + ".dll")
        compile_cs(WORK, probe, [recorder(folder), *sources], session=True)
        probe = probe.rename(folder / "probe.dll")
        compiler.result()
    files = [*sources, HOST, WORK / ME, WORK / "CharaStudio.exe", WORK / "BepInEx/plugins/Timeline.dll",
             WORK / "CharaStudio_Data/Managed/Assembly-CSharp.dll", folder / "Recorder.cs", probe, cpp,
             folder / "arm.exe", exe, here / "kkai_studio.go", Path(__file__), fixture / "observations.jsonl"]
    save(folder / "run.json", dict(pid=pid, assembly=identity, upper=upper, lower=lower,
                                   hashes={p.name: digest(p) for p in files}))
    os.environ["KKAI_STUDIO_RUN"] = str(folder)
    return folder


def request(name, draft):
    return dict(id=name, **{k: draft[k] for k in ("timelineSHA256", "draftSHA256", "request")})


def embedded(prior):
    # Pass the previous tool result back into the next request, including its exact digests.
    class Model(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert len(body["tools"]) == 9 and "Authorization" not in self.headers
            replies = [m["content"] for m in body["messages"] if m["role"] == "tool"]
            msg = dict(role="assistant", content="")
            if len(replies) == 0:
                tool, args = "kkai_execute", request("copy", prior)
            elif len(replies) == 1:
                tool, args = "kkai_wrist", wrist
            elif len(replies) == 2:
                tool, args = "kkai_execute", request("wrist", json.loads(replies[-1]))
            else:
                msg["content"] = "收到工具回执"
            if not msg["content"]:
                function = dict(name=tool, arguments=json.dumps(args))
                msg["tool_calls"] = [dict(id=str(len(replies)), type="function", function=function)]
            data = json.dumps(dict(choices=[dict(message=msg)])).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), Model) as server:
        env = dict(os.environ, KKAI_LLM_MODEL="fixture", KKAI_LLM_API_KEY="",
                   KKAI_LLM_ENDPOINT="http://127.0.0.1:" + str(server.server_port))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = subprocess.run([exe, "--kkai-ask", card], capture_output=True, env=env, timeout=130,
                                    input=json.dumps("实机复查 copy 回执，再用指定腕位求解并执行 wrist").encode())
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace"))
            reply = json.loads(result.stdout)
            assert reply["calls"] == ["kkai_execute", "kkai_wrist", "kkai_execute"]
            assert len(reply.get("executions", [])) == 2, reply
            return reply
        finally:
            server.shutdown()
            thread.join()


def collect(folder, name, dest):
    batch = JOBS / ("desktop-" + folder.name + "-" + name)
    wait_until(lambda: batch.with_suffix(".done").exists(), 95, "执行未结束")
    dest.mkdir()
    for file in ("observations.jsonl", "edited.png"):
        src = batch / "rebind" / file
        if file != "edited.png" or src.exists():
            shutil.copyfile(src, dest / file)


def run(out, cxx):
    if out.exists() or out.is_relative_to(WORK):
        raise ValueError("请指定隔离目录之外的新证据目录")
    folder = prepare(cxx)
    out.mkdir(parents=True)
    print("Studio", folder.name, flush=True)
    rec = dict(successes=0, rejections=0)
    old = json.loads((here / "双接口验证.json").read_bytes())["jointCard"]
    assert digest(card) == old["cardSHA256"]
    with session(card, rec, studio=True) as call:
        first = call("kkai_draft", changes=old["edits"])
        assert first["draftSHA256"] == old["draftSHA256"]
        args = request("copy", first)
        for patch in [dict(timelineSHA256="0"*64), dict(draftSHA256="0"*64), dict(id="../bad")]:
            call("kkai_execute", reject=True, **(args | patch))
        for patch in [dict(track=0, key=0), dict(key=14), dict(values=[0, 0, 1, 0])]:
            edits = [old["edits"][0] | patch, old["edits"][1]]
            other = call("kkai_draft", changes=edits)
            call("kkai_execute", reject=True, **request("copy", other))
        for patch in [dict(delta=[1, 0, 0]), dict(pole=[0, 0, 0])]:
            call("kkai_wrist", reject=True, **(wrist | patch))
        assert not list(JOBS.glob("desktop-" + folder.name + "-*"))
        receipt = call("kkai_execute", **args)
        collect(folder, "copy", out / "外部调用")
        print("MCP", receipt, flush=True)
        second = call("kkai_wrist", **wrist)
        call("kkai_execute", reject=True, **request("copy", second))
        reply = embedded(first)
        assert reply["executions"][0] == receipt and reply["drafts"] == [second]
        collect(folder, "wrist", out / "内置调用")
        print("API", reply["executions"][1], flush=True)
        assert call("kkai_execute", **request("wrist", second)) == reply["executions"][1]
        batch = JOBS / ("desktop-" + folder.name + "-cancel")
        log = batch / "rebind/observations.jsonl"
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(call, "kkai_execute", reject=True, **request("cancel", second))
            wait_until(lambda: log.exists() and b'"stage":"playing"' in log.read_bytes().replace(b' ', b''), 40, "等待播放")
            call.cancel()
            job.result()
        collect(folder, "cancel", out / "中途取消")
        assert (batch / "rebind/cancel").exists()
        assert len(list(JOBS.glob("desktop-" + folder.name + "-*.done"))) == 3
    assert digest(card) == old["cardSHA256"] and running() == json.loads((folder / "run.json").read_bytes())["pid"]
    save(out / "执行回执.json", dict(mcp=rec, copy=first, receipt=receipt, wrist=wrist, embedded=reply))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("校验需要启用断言")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cxx", type=Path, default=shutil.which("g++"))
    args = parser.parse_args()
    if not args.cxx:
        parser.error("请指定 --cxx")
    run(args.output.resolve(), args.cxx.resolve())
