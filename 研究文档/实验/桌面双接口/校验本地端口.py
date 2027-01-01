"""用编译版核对 Streamable HTTP、stdio 和内置模型工具回执。无需游戏和模型账号。"""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
import secrets
import subprocess
import threading
from urllib.parse import urlsplit

from 校验双接口 import digest, exe, here, session
from 执行联合卡 import ask_fixture, timeline, base
from 全身求解 import solve, DEFAULT

card = timeline / "双人物卡/arm-card.png"
native = exe.with_name("kkai-fullbody.exe")


def compare(args, draft, numbers):
    assert draft["request"] == args and draft["curve"] == "smoothstep"
    assert draft["times"] == [0, .5, 1, 1.5, 2] and len(draft["tracks"]) == 13
    assert len(draft["residuals"]) == 3
    values = []
    for k, row in enumerate(draft["residuals"], 1):
        assert row["time"] == k * .5
        values.extend(row[s] for s in ("beforeU", "wristU", "ankleU"))
        for i, track in enumerate(draft["tracks"]):
            assert track["index"] == i and track["start"] == args["pose"][i]
            assert len(track["delta"]) == 5 and track["delta"][0] == track["delta"][4] == [0]*3
            values.extend(track["delta"][k])
    assert len(values) == 126 and values == numbers
    return {k: v for k, v in draft.items() if k != "elapsedMs"}


def samples():
    goals = json.loads(DEFAULT.read_bytes())
    for log in sorted((base/"26 参数化全身动作").glob("*/*/native/observations.jsonl")):
        with log.open(encoding="utf-8-sig") as f:
            start = next(r for r in map(json.loads, f) if r.get("stage") == "start")
        pose = [v[1] for v in start["actors"][0]["ik"]]
        for line in solve(native, pose, goals).splitlines():
            name, *numbers = line.split()
            left, right, turn, drop = goals[name]
            yield dict(pose=pose, left=left, right=right, turn=turn, drop=drop), list(map(float, numbers))


def run():
    token = secrets.token_hex(32)
    cmd = [exe, "--kkai-http", card]
    env = dict(os.environ, KKAI_MCP_TOKEN=token)
    for suffix, key in [([], ""), (["65536"], token)]:
        bad = subprocess.run(cmd+suffix, env=dict(env, KKAI_MCP_TOKEN=key), capture_output=True, timeout=10)
        assert bad.returncode and not bad.stdout and token.encode() not in bad.stderr
    source = digest(card)
    cases = list(samples())
    assert len(cases) == 96
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    timer = threading.Timer(120, proc.kill)
    timer.start()
    try:
        line = proc.stdout.readline()
        assert token.encode() not in line and line, proc.stderr.read(300)
        ready = json.loads(line)
        url = urlsplit(ready["endpoint"])
        assert ready["readOnly"] and url.hostname == "127.0.0.1" and url.port and url.path == "/mcp"

        def rpc(method, params, status=200, **extra):
            headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                       "Authorization": "Bearer " + token, **extra}
            body = dict(jsonrpc="2.0", method=method, params=params)
            if not method.startswith("notifications/"):
                body["id"] = 1
            client = HTTPConnection(url.hostname, url.port, timeout=12)
            try:
                client.request("POST", url.path, json.dumps(body), headers)
                response = client.getresponse()
                raw = response.read()
                assert response.status == status, (response.status, raw[:240])
                return json.loads(raw) if status == 200 else None
            finally:
                client.close()

        rpc("tools/list", {}, 401, Authorization="")
        rpc("tools/list", {}, 401, Authorization="Bearer " + token[::-1])
        rpc("tools/list", {}, 403, Origin="https://example.invalid")
        rpc("tools/list", {}, 403, Host="example.invalid")
        init = rpc("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="kkai-http-check", version="1")))["result"]
        rpc("notifications/initialized", {}, 202)
        tools = rpc("tools/list", {})["result"]["tools"]
        names = sorted(t["name"] for t in tools)
        assert len(names) == 9 and all(t["annotations"]["readOnlyHint"] for t in tools)
        assert "error" in rpc("tools/call", dict(name="kkai_execute", arguments={}))
        scene = rpc("tools/call", dict(name="kkai_scene", arguments={}))["result"]["structuredContent"]

        def body(req):
            return rpc("tools/call", dict(name="kkai_fullbody", arguments=req))["result"]

        args, expected = cases[0]
        assert body(dict(args, pose=args["pose"][:-1]))["isError"]
        assert body(dict(args, turn=61))["isError"]

        def check(pair):
            req, numbers = pair
            return compare(req, body(req)["structuredContent"], numbers)

        with ThreadPoolExecutor(4) as pool:
            drafts = list(pool.map(check, cases))
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)
        assert token.encode() not in proc.stderr.read()
    record = dict(successes=0, rejections=0)
    with session(card, record) as call:
        assert sorted(record["tools"]) == names and scene == call("kkai_scene")
        assert compare(args, call("kkai_fullbody", **args), expected) == drafts[0]
    reply = ask_fixture(card, "根据提供的初姿返回全身草稿",
                        lambda history: None if history else ("kkai_fullbody", args), studio=False)
    assert reply["calls"] == ["kkai_fullbody"] and not reply["drafts"] and not reply.get("executions")
    assert compare(args, reply["fullBody"][0], expected) == drafts[0]
    assert digest(card) == source
    return dict(desktopSHA256=digest(exe), solverSHA256=digest(native), sceneSHA256=source,
                protocol=init["protocolVersion"], readOnlyTools=names, httpGroups=len(drafts),
                tracks=len(drafts)*13, keys=len(drafts)*65, residualValues=len(drafts)*9,
                comparedAgainst="全身求解.py → same C++ executable", parallelClients=4,
                firstDraftEqual=["streamable-http", "stdio", "embedded-fixture"],
                rejected=["missing token config", "invalid port", "empty bearer", "wrong bearer",
                          "origin", "host", "studio write", "incomplete pose", "turn out of range"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("校验时请勿使用 -O")
    result = run()
    (here/"本地端口验证.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n",
                                       encoding="utf-8", newline="\n")
    print(result)
