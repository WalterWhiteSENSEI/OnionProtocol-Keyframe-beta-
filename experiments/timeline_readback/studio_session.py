"""Keep one isolated Windows CharaStudio open for batches of research probes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import uuid

from run_studio import HERE, MARKER, ROOT, compile_cs, prepare, recorder

WORK = HERE / ".studio-session"
JOBS = WORK / "jobs"
ME = Path("BepInEx/plugins/KK_Plugins/KK_MaterialEditor.dll")
HOST = WORK / "BepInEx/plugins/KkaiSession.dll"
TASKS = ("scene", "material", "body", "rebind")


def isolated():
    if WORK.resolve() != WORK or (WORK / ".kkai-test").read_text("ascii") != MARKER:
        raise RuntimeError("Expected the isolated KKAI session directory")


def running():
    # Check executable path as well as PID, including during start and shutdown.
    query = ("[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)\n"
             "Get-Process CharaStudio -ErrorAction SilentlyContinue | Select-Object Id,Path | ConvertTo-Json -Compress")
    result = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.stderr:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    processes = json.loads(result.stdout or b"[]")
    if isinstance(processes, dict):
        processes = [processes]
    for item in processes:
        if item["Path"] and Path(item["Path"]) == WORK / "CharaStudio.exe":
            return item["Id"]
    return None


def wait_until(predicate, timeout, description):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(description)
        time.sleep(.25)


def start(game):
    if not WORK.exists():
        # Publish only a complete installation. Failed copies can be retried.
        with TemporaryDirectory(prefix=".studio-prepare-", dir=HERE) as temp:
            stage = Path(temp)
            prepare(game, stage)
            (stage / ME).parent.mkdir(exist_ok=True)
            shutil.copy2(game / ME, stage / ME)
            stage.rename(WORK)
    isolated()
    pid = running()
    if not pid:
        JOBS.mkdir(exist_ok=True)
        for marker in JOBS.glob("*.*"):
            if marker.suffix in (".ready", ".running"):
                marker.rename(marker.with_suffix(".interrupted"))
                print("Interrupted batch retained", marker.stem)
        for name in ("stop", "ready"):
            (WORK / name).unlink(missing_ok=True)
        compile_cs(WORK, HOST, [HERE / "StudioSession.cs"])
        proc = subprocess.Popen([WORK / "CharaStudio.exe", "--novr", "-vrmode", "None", "--kkai-session"],
                                cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        pid = proc.pid
    ready = WORK / "ready"
    wait_until(lambda: ready.exists() and ready.read_text("ascii").strip() == str(pid),
               100, "Studio host startup failed, inspect .studio-session/BepInEx/LogOutput.log")
    print("Studio ready", pid)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def queue(tasks, out):
    isolated()
    pid = running()
    if not pid or (WORK / "stop").exists() or (WORK / "ready").read_text("ascii") != str(pid):
        raise RuntimeError("Start the isolated Studio session first")
    if len(set(tasks)) != len(tasks):
        raise ValueError("Duplicate task in one batch")
    if out.is_relative_to(WORK):
        raise ValueError("Save observations outside the disposable installation")
    for task in tasks:
        if (out / task).exists():
            raise FileExistsError(out / task)
    batch = JOBS / (str(time.time_ns()) + "-" + uuid.uuid4().hex)
    batch.mkdir()
    sources = [HERE / name for name in ("TimelineProbe.cs", "ReloadProbe.cs", "SceneProbe.cs",
                                        "MaterialProbe.cs", "BodyProbe.cs", "RebindProbe.cs")]
    # Mono may resolve two assemblies with identical names to the first loaded
    # version. Build with a unique assembly identity, keeping the host filename.
    identity = "KkaiBatch" + uuid.uuid4().hex
    probe = batch / (identity + ".dll")
    compile_cs(WORK, probe, [recorder(batch), *sources], session=True)
    probe = probe.rename(batch / "probe.dll")
    files = [*sources, HERE / "studio_session.py", HERE / "run_studio.py", HERE / "StudioSession.cs",
             ROOT / "GameDate/step1/collector/KkaiReadOnlyCapture.cs", HOST, probe, WORK / ME,
             WORK / "CharaStudio.exe", WORK / "CharaStudio_Data/Managed/Assembly-CSharp.dll",
             WORK / "BepInEx/plugins/Timeline.dll"]
    hashes = {p.name: digest(p) for p in files}
    out.mkdir(parents=True, exist_ok=True)
    for task in tasks:
        (out / task).mkdir()
        folder = batch / task
        folder.mkdir()
        task_hashes = hashes.copy()
        if task == "rebind":
            xml = folder / "arm-single.xml"
            shutil.copyfile(HERE / "card" / xml.name, xml)
            task_hashes[xml.name] = digest(xml)
        build = dict(event="build", batch=batch.name, assembly=identity, pid=pid, task=task, sha256=task_hashes)
        (folder / "observations.jsonl").write_text(json.dumps(build) + "\n", encoding="utf-8")
    (batch / "tasks.txt").write_text("\n".join(tasks), encoding="ascii")
    (batch / "collecting").touch()
    batch.with_suffix(".ready").touch(exist_ok=False)
    print("Queued", batch.name, "PID", pid, *tasks, flush=True)
    def finished():
        if batch.with_suffix(".done").exists():
            return True
        if batch.with_suffix(".interrupted").exists() or running() != pid:
            raise RuntimeError("Studio exited during " + str(batch))
        return False

    try:
        wait_until(finished, 180 * len(tasks), str(batch))
    finally:
        for task in tasks:
            target = out / task
            shutil.copyfile(batch / task / "observations.jsonl", target / "observations.jsonl")
        (batch / "collecting").unlink()
    if (batch / "error.txt").exists():
        raise RuntimeError((batch / "error.txt").read_text("utf-8-sig"))
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        results = list(pool.map(lambda task: verify(out, task), tasks))
    if not all(results):
        raise RuntimeError("Review failed checks in " + str(out))


def verify(out, task):
    folder = out / task
    log = folder / "observations.jsonl"
    with log.open(encoding="utf-8") as stream:
        build, start = json.loads(next(stream)), json.loads(next(stream))
    if (start.get("assembly") != build["assembly"] or start.get("pid") != build["pid"]
            or start.get("task") != task):
        print(task, "Unexpected probe, Studio process or task", file=sys.stderr)
        return False
    check = subprocess.run([sys.executable, "-B", HERE / ("check_" + task + ".py"), log],
                           capture_output=True)
    if check.returncode:
        print(task, check.stderr.decode(errors="replace"), file=sys.stderr)
        return False
    summary = json.loads(check.stdout)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False,
                                                    allow_nan=False) + "\n", encoding="utf-8")
    print(task, "verified")
    return True


def stop():
    isolated()
    if any(JOBS.glob("*/collecting")) or any(p.suffix in (".running", ".ready") for p in JOBS.glob("*.*")):
        raise RuntimeError("Wait for active tasks to finish before stopping Studio")
    if running():
        (WORK / "stop").touch()
        wait_until(lambda: not running(), 90, "Waiting for Studio shutdown")
    if any(JOBS.glob("*/collecting")) or any(p.suffix in (".ready", ".running") for p in JOBS.glob("*.*")):
        raise RuntimeError("Retained interrupted jobs in " + str(JOBS))
    isolated()
    shutil.rmtree(WORK)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="action", required=True)
    action.add_parser("start").add_argument("--game", type=Path, default=Path("E:/H/Koikatu"))
    submit = action.add_parser("run")
    submit.add_argument("tasks", nargs="+", choices=TASKS)
    submit.add_argument("--output", required=True, type=Path)
    action.add_parser("status")
    action.add_parser("stop")
    args = parser.parse_args()
    if args.action == "start":
        start(args.game.resolve())
    elif args.action == "run":
        queue(args.tasks, args.output.resolve())
    elif args.action == "stop":
        stop()
    else:
        print("PID", running(), "pending", [p.name for p in JOBS.glob("*.*") if p.suffix in (".ready", ".running")])
