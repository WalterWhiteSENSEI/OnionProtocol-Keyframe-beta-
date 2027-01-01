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

from 单次工作室 import HERE, MARKER, ROOT, STUDIO_ROOT, compile_cs, installation, prepare, recorder

CLEAN_WORK = installation(".studio-session")
WORK = CLEAN_WORK
JOBS = WORK / "jobs"
ME = Path("BepInEx/plugins/KK_Plugins/KK_MaterialEditor.dll")
HOST = WORK / "BepInEx/plugins/KkaiSession.dll"
TASKS = {"scene": "镜头与层级", "material": "材质", "body": "体型", "rebind": "轨道重绑"}
CARDS = {"scene": ("场景持久化", "挂接与灯光.png"), "material": ("材质持久化", "材质对照.png")}
JOINT = {"rebind": "多人物整场景", "scene": "切镜与光照", "body": "肩腿初值", "material": "贴图恢复"}


MOD_WORK = installation(".studio-mod-test")
MOD_FILES = (
    "BepInEx/plugins/KKABMX.dll",
    "BepInEx/plugins/KK_AdvIKPlugin.dll",
    "BepInEx/plugins/KK_Plugins/KK_FKIK.dll",
    "BepInEx/config/KKABMX.Core.cfg",
    "BepInEx/config/orange.spork.advikplugin.cfg",
    "mods/Sideloader Modpack - KK_MaterialEditor/[Acezen][KK] Az.Shader.Standard v5.6.0.zipmod",
)


ABMX_FILES = ("BepInEx/plugins/KKABMX.dll", "BepInEx/config/KKABMX.Core.cfg")
SWAPPER_WORK = STUDIO_ROOT / "ShaderSwapper"
SWAPPER_FILES = (
    "BepInEx/plugins/KK_Plugins/KK_ShaderSwapper.dll",
    "BepInEx/plugins/KK_BepisPlugins/Screencap.dll",
    "BepInEx/config/com.deathweasel.bepinex.shaderswapper.cfg",
    "UserData/config/shader_swapper_plus_normal.xml",
    "UserData/config/shader_swapper_plus_tess.xml",
    "mods/Sideloader Modpack - KK_MaterialEditor/[xukmi][KK] Vanilla Plus v1.7.2.zipmod",
    MOD_FILES[-1],  # Az.Standard 对照材质
)
PROFILES = {
    SWAPPER_WORK: ("ShaderSwapper", SWAPPER_FILES),
    CLEAN_WORK: ("精简", ()),
    STUDIO_ROOT / "ABMX": ("ABMX", ABMX_FILES),
    STUDIO_ROOT / "ABMX与FKIK": ("ABMX与FKIK", (*ABMX_FILES, "BepInEx/plugins/KK_Plugins/KK_FKIK.dll")),
    MOD_WORK: ("骨骼插件与Az", MOD_FILES),
}


def isolated():
    if WORK not in PROFILES or WORK.resolve() != WORK or (WORK / ".kkai-test").read_text("ascii") != MARKER:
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


def wait_until(predicate, timeout, description, interval=.25):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(description)
        time.sleep(interval)


def start(game):
    if not WORK.exists():
        # Publish only a complete installation. Failed copies can be retried.
        STUDIO_ROOT.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".studio-prepare-", dir=STUDIO_ROOT) as temp:
            stage = Path(temp)
            assets = CLEAN_WORK / "abdata"
            prepare(game, stage, shared_assets=assets if WORK != CLEAN_WORK and assets.is_dir() else None)
            for name in PROFILES[WORK][1]:
                (stage / name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(game / name, stage / name)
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
        compile_cs(WORK, HOST, [HERE / "常驻宿主.cs"])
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


def probe_sources():
    sources = [HERE / name for name in ("时间轴探针.cs", "重载探针.cs", "场景探针.cs",
                                        "材质探针.cs", "体型探针.cs", "轨道重绑探针.cs", "桌面执行.cs", "腕轨执行.cs",
                                        "双预设混合轨.cs", "批采调度.cs", "批采身体.cs", "批采接触.cs", "批采定位.cs",
                                        "批采全身.cs", "批采下肢.cs", "批采交互.cs", "批采原生求解.cs")]
    sources.extend(HERE.parent / label / (label + ".cs") for label, _ in CARDS.values())
    sources.extend(HERE / (label + ".cs") for label in JOINT.values())
    return sources


LIGHTING_ME = {"scene": "灯光掩码", "material": "贴图跨重载"}


STUDIES = {
    "bone-study": ("body", "骨长交接"),
    "bone-dense": ("body", "骨长交接"),
    "bone-ready": ("body", "骨长交接"),
    "occlusion-study": ("scene", "遮挡面积"),
    "queue-study": ("material", "队列重载"),
    "bone-play": ("body", "骨长交接"),
    "shoulder-play": ("body", "骨长交接"),
    "bend-play": ("body", "骨长交接"),
    "oblique-play": ("body", "骨长交接"),
    "oblique-male": ("body", "骨长交接"),
    "boundary-play": ("body", "骨长交接"),
    "boundary-male": ("body", "骨长交接"),
    "reload-play": ("body", "骨长交接"),
    "reload-both-play": ("body", "骨长交接"),
    "reload-both-male": ("body", "骨长交接"),
    "reload-male": ("body", "骨长交接"),
    **{f"{trial}-{scale}-{preset}": ("body", "骨长交接")
       for trial in ("protected", "rescue", "auto", "adapt", "bilateral", "selective")
       for scale in ("plain", "short", "long") for preset in ("play", "male")},
    **{f"selective-{scale}-raised{side}-{preset}": ("body", "骨长交接")
       for scale in ("plain", "short", "long")
       for side in ("left", "right") for preset in ("play", "male")},
    "conflict-play": ("body", "腕轨冲突"),
    "conflict-male": ("body", "腕轨冲突"),
    "duo-play": ("body", "腕轨冲突"),
    "duo-male": ("body", "腕轨冲突"),
    "wrist-outfit": ("scene", "遮挡面积"),
    "uv-single-reload": ("material", "队列重载"),
    "wrist-shadow": ("scene", "遮挡面积"),
    "uv-submesh-reload": ("material", "队列重载"),
    "rollback-play": ("body", "腕轨冲突"),
    "rollback-male": ("body", "腕轨冲突"),
    "uv-submeshes": ("material", "队列重载"),
    "wrist-ambient": ("scene", "遮挡面积"),
    "uv-slots": ("material", "队列重载"),
    "wrist-character-light": ("scene", "遮挡面积"),
    "uv-donor": ("material", "队列重载"),
    "uv-reload": ("material", "队列重载"),
    "wrist-light": ("scene", "遮挡面积"),
    "wrist-occlusion": ("scene", "遮挡面积"),
    "uv-study": ("material", "队列重载"),
    "uv-swap": ("material", "队列重载"),
    "guard-play": ("body", "骨长交接"),
    "guard-male": ("body", "骨长交接"),
    "character-occlusion": ("scene", "遮挡面积"),
    "swapper-study": ("material", "队列重载"),
    "moving-occlusion": ("scene", "遮挡面积"),
    "queue-existing": ("material", "队列重载"),
}


def wrist_input():
    source = ROOT / "研究文档/实验数据/实机采集/11 镜头跟随/重试/observations.jsonl"
    raw = source.read_bytes()
    frames = [r for r in map(json.loads, raw.splitlines())
              if r["event"] == "desktop_frame" and r["stage"] == "playing"]
    if len(frames) != 60:
        raise ValueError("Expected 60 playing frames from batch 11")
    lines = [",".join(map(str, [r["frame"], r["clock"], *r["wrists"][0]])) for r in frames]
    return ("\n".join(lines) + "\n").encode("ascii"), hashlib.sha256(raw).hexdigest()


def predict_bend(folder, exe):
    request = folder / "bend.request"
    if not request.exists():
        return
    lines = request.read_text("ascii").splitlines()
    reply = folder / "bend.reply"
    try:
        token, right, left = lines
        proc = subprocess.run([exe, "--bend-predict"], input=right + "\n" + left + "\n",
                              text=True, capture_output=True, timeout=4, check=True,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        first, second = proc.stdout.splitlines()
        answer = "\n".join([token, first, second])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("Bend predictor failed", exc, file=sys.stderr)
        answer = "ERROR"
    pending = folder / "bend.pending"
    pending.write_text(answer, encoding="ascii")
    request.unlink()
    pending.rename(reply)


def queue(tasks, out, persistence=False, joint=False, sync_ik=False, lighting_me=False,
          elbow_study=False, shader_study=False, shader_dim=False, *, studies=(), predictor=None):
    isolated()
    pid = running()
    if not pid or (WORK / "stop").exists() or (WORK / "ready").read_text("ascii") != str(pid):
        raise RuntimeError("Start the isolated Studio session first")
    if len(set(tasks)) != len(tasks):
        raise ValueError("Duplicate task in one batch")
    if persistence and not set(tasks).intersection(CARDS):
        raise ValueError("--persistence requires scene or material")
    labels = dict(TASKS)
    if sync_ik and not (joint and "body" in tasks):
        raise ValueError("--sync-ik requires --joint and body")
    if elbow_study and not sync_ik:
        raise ValueError("--elbow-study requires --joint --sync-ik and body")
    if shader_dim and not shader_study:
        raise ValueError("--shader-dim requires --shader-study")
    if shader_study and not (joint and "scene" in tasks and not lighting_me):
        raise ValueError("--shader-study requires --joint and scene, without --lighting-me")
    if lighting_me and (not joint or not set(tasks).issubset(LIGHTING_ME)):
        raise ValueError("--lighting-me requires --joint with scene or material")
    if joint:
        if persistence:
            raise ValueError("Use one experiment mode per batch")
        labels.update(JOINT)
        if lighting_me:
            labels.update(LIGHTING_ME)
        if shader_study:
            labels["scene"] = "着色器受光"
        if sync_ik:
            labels["body"] = "肘部可达圆" if elbow_study else "骨点同步"
    if persistence:
        labels.update({task: label for task, (label, _) in CARDS.items()})
    if "bone-dense" in studies and "BepInEx/plugins/KKABMX.dll" not in PROFILES[WORK][1]:
        raise ValueError("--bone-dense requires an ABMX profile")
    if {"swapper-study", "uv-swap"}.intersection(studies) and WORK != SWAPPER_WORK:
        raise ValueError("ShaderSwapper experiments require --swapper")
    if WORK == SWAPPER_WORK and "body" in tasks:
        raise ValueError("Use a calibrated body profile for body experiments")
    markers = {}
    for study in studies:
        task, label = STUDIES[study]
        if not joint or task not in tasks or labels[task] != JOINT[task]:
            raise ValueError(f"--{study} requires --joint {task} without another {task} study")
        labels[task] = label
        markers[task] = study
    reload_pose = markers.get("body") in ("reload-play", "reload-male", "reload-both-play", "reload-both-male")
    protected = markers.get("body", "").startswith(("protected-", "rescue-", "auto-", "adapt-", "bilateral-", "selective-"))
    if protected and ("-plain-" in markers["body"]) == ("BepInEx/plugins/KKABMX.dll" in PROFILES[WORK][1]):
        raise ValueError("Use plain without ABMX and short/long with ABMX")
    reload_pose = reload_pose or protected
    guarded = reload_pose or markers.get("body") in ("guard-play", "guard-male")
    if guarded != (predictor is not None) or (guarded and not predictor.is_file()):
        raise ValueError("Supply --predictor arm.exe only with a guard or reload body study")
    if out.is_relative_to(WORK):
        raise ValueError("Save observations outside the disposable installation")
    for task in tasks:
        if (out / labels[task]).exists():
            raise FileExistsError(out / labels[task])
    queue_cards = markers.get("material") in ("queue-study", "queue-existing")
    if markers.get("scene") == "moving-occlusion":
        wrist, wrist_source = wrist_input()
    batch = JOBS / (str(time.time_ns()) + "-" + uuid.uuid4().hex)
    batch.mkdir()
    sources = probe_sources()
    # Mono may resolve two assemblies with identical names to the first loaded
    # version. Build with a unique assembly identity, keeping the host filename.
    identity = "KkaiBatch" + uuid.uuid4().hex
    probe = batch / (identity + ".dll")
    try:
        compile_cs(WORK, probe, [recorder(batch), *sources], session=True)
    except Exception:
        if batch.parent == JOBS and batch.resolve() == batch:
            shutil.rmtree(batch)
        raise
    probe = probe.rename(batch / "probe.dll")
    files = [*sources, HERE / "常驻工作室.py", HERE / "单次工作室.py", HERE / "常驻宿主.cs",
             ROOT / "研究文档/实验数据/实机采集/01 骨架与碰撞体/collector/KkaiReadOnlyCapture.cs", HOST, probe, WORK / ME,
             WORK / "CharaStudio.exe", WORK / "CharaStudio_Data/Managed/Assembly-CSharp.dll",
             WORK / "BepInEx/plugins/Timeline.dll"]
    profile, extras = PROFILES[WORK]
    files.extend(WORK / name for name in extras)
    if guarded:
        files.append(HERE / "手臂逆解.cpp")
        predictor = Path(shutil.copyfile(predictor, batch / "arm.exe"))
        files.append(predictor)
    hashes = {p.name: digest(p) for p in files}
    out.mkdir(parents=True, exist_ok=True)
    for task in tasks:
        (out / labels[task]).mkdir()
        folder = batch / task
        folder.mkdir()
        task_hashes = hashes.copy()
        if joint:
            (folder / "joint").touch()
        if task in markers:
            (folder / markers[task]).touch()
        if markers.get(task) == "moving-occlusion":
            csv = folder / "wrist.csv"
            csv.write_bytes(wrist)
            task_hashes[csv.name] = digest(csv)
            task_hashes["wrist-source.jsonl"] = wrist_source
        if lighting_me:
            (folder / "lighting-me").touch()
        if shader_study and task == "scene":
            (folder / "shader-study").touch()
            if shader_dim:
                (folder / "shader-dim").touch()
        if sync_ik and task == "body":
            (folder / "sync-ik").touch()
            if elbow_study:
                (folder / "elbow-study").touch()
        if task in CARDS and persistence:
            (folder / "persistence").touch()
        if task == "rebind":
            xml = folder / "arm-single.xml"
            shutil.copyfile(HERE / "双人物卡" / xml.name, xml)
            task_hashes[xml.name] = digest(xml)
        build = dict(event="build", batch=batch.name, assembly=identity, pid=pid, task=task,
                     experiment=labels[task], sha256=task_hashes,
                     profile=profile)
        if task in markers:
            build["study"] = markers[task]
        (folder / "observations.jsonl").write_text(json.dumps(build) + "\n", encoding="utf-8")
    (batch / "tasks.txt").write_text("\n".join(tasks), encoding="ascii")
    # Keep a handle to this verified process. Launching PowerShell in the reply
    # loop can stall the FK probe for several frames and cannot detect PID reuse.
    import _winapi
    studio = _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, pid)

    def finished():
        if guarded:
            predict_bend(batch / "body", predictor)
        if batch.with_suffix(".done").exists():
            return True
        if batch.with_suffix(".interrupted").exists() or _winapi.WaitForSingleObject(studio, 0) != _winapi.WAIT_TIMEOUT:
            raise RuntimeError("Studio exited during " + str(batch))
        return False

    try:
        (batch / "collecting").touch()
        batch.with_suffix(".ready").touch(exist_ok=False)
        print("Queued", batch.name, "PID", pid, *tasks, flush=True)
        wait_until(finished, 180 * len(tasks) + (1200 if elbow_study else 0), str(batch),
                   interval=.01 if guarded else .25)
    finally:
        _winapi.CloseHandle(studio)
        for task in tasks:
            target = out / labels[task]
            shutil.copyfile(batch / task / "observations.jsonl", target / "observations.jsonl")
            if task == "material" and (lighting_me or queue_cards or markers.get("material") in ("uv-reload", "uv-donor", "uv-submesh-reload", "uv-single-reload")):
                cards = ("队列切换.png", "队列还原.png") if queue_cards else ("贴图改动.png", "贴图还原.png")
                for name in cards:
                    card = batch / task / name
                    if card.is_file():
                        shutil.copyfile(card, target / name)
            if labels[task] == "腕轨冲突":
                card = batch / task / "已有腕轨.png"
                if card.is_file():
                    shutil.copyfile(card, target / card.name)
            if reload_pose and task == "body":
                card = batch / task / ("骨长与原轨.png" if protected else "非对称起姿.png")
                if card.is_file():
                    shutil.copyfile(card, target / card.name)
            if joint and task == "rebind":
                card = batch / task / "联合场景.png"
                if card.is_file():
                    shutil.copyfile(card, target / card.name)
            if task in CARDS and persistence:
                card = batch / task / CARDS[task][1]
                if card.is_file():
                    shutil.copyfile(card, target / card.name)
        (batch / "collecting").unlink()
    try:
        if (batch / "error.txt").exists():
            raise RuntimeError((batch / "error.txt").read_text("utf-8-sig"))
        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            results = list(pool.map(lambda task: verify(out / labels[task], task), tasks))
        if not all(results):
            raise RuntimeError("Review failed checks in " + str(out))
        for task in tasks:
            for source in (batch / task).iterdir():
                if source.suffix in (".jsonl", ".png") and digest(source) != digest(out / labels[task] / source.name):
                    raise RuntimeError("Incomplete capture: " + str(source))
    except Exception:
        failed = STUDIO_ROOT.parent / "工作室诊断" / profile / batch.name
        failed.parent.mkdir(parents=True, exist_ok=True)
        batch.rename(failed)
        batch.with_suffix(".done").unlink()
        print("Retained failed job", failed, file=sys.stderr)
        raise
    # Only the job created by this invocation, after the host has returned .done.
    if batch.parent == JOBS and batch.resolve() == batch and batch.with_suffix(".done").is_file():
        shutil.rmtree(batch)
        batch.with_suffix(".done").unlink()


def verify(folder, task):
    log = folder / "observations.jsonl"
    with log.open(encoding="utf-8") as stream:
        build, start = json.loads(next(stream)), json.loads(next(stream))
    if (start.get("assembly") != build["assembly"] or start.get("pid") != build["pid"]
            or start.get("task") != task):
        print(task, "Unexpected probe, Studio process or task", file=sys.stderr)
        return False
    script = HERE / ("校验" + TASKS[task] + ".py")
    if ((task, folder.name) in STUDIES.values()
            or folder.name in (JOINT.get(task), LIGHTING_ME.get(task))
            or (task == "body" and folder.name in ("骨点同步", "肘部可达圆"))
            or (task == "scene" and folder.name == "着色器受光")):
        script = HERE / "校验联合实验.py"
    if task in CARDS and folder.name == CARDS[task][0]:
        script = HERE.parent / folder.name / ("校验" + folder.name + ".py")
    check = subprocess.run([sys.executable, "-B", script, log],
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
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--swapper", dest="installation", action="store_const", const=SWAPPER_WORK)
    profiles.add_argument("--mods", dest="installation", action="store_const", const=MOD_WORK,
                          help="使用独立的 ABMX、AdvIK、FKIK 和 Az 着色器对照环境")
    profiles.add_argument("--abmx", dest="installation", action="store_const", const=STUDIO_ROOT / "ABMX")
    profiles.add_argument("--fkik", dest="installation", action="store_const", const=STUDIO_ROOT / "ABMX与FKIK")
    action = parser.add_subparsers(dest="action", required=True)
    action.add_parser("start").add_argument("--game", type=Path, default=Path("E:/H/Koikatu"))
    submit = action.add_parser("run")
    submit.add_argument("tasks", nargs="+", choices=TASKS)
    submit.add_argument("--persistence", action="store_true", help="保存重载后复查挂灯场景或同款道具的材质")
    submit.add_argument("--joint", action="store_true", help="多人物整场景、切镜与光照、肩腿初值对照")
    for flag, (task, description) in STUDIES.items():
        submit.add_argument("--" + flag, dest="studies", action="append_const", const=flag,
                            help=f"{task} 联合实验 · {description}")
    submit.add_argument("--shader-dim", action="store_true", help="降低测试色值，避免白色材质测光饱和")
    submit.add_argument("--shader-study", action="store_true", help="实测 ME 着色器注册、测光与恢复")
    submit.add_argument("--elbow-study", action="store_true", help="固定腕目标，核对肘部辅助点方向及半径")
    submit.add_argument("--lighting-me", action="store_true", help="联合验证灯光层掩码和 ME 跨重载贴图恢复")
    submit.add_argument("--sync-ik", action="store_true", help="肩腿对照中切换 IK 前从骨点同步目标")
    submit.add_argument("--predictor", type=Path, help="双臂预判实验使用的 C++ 手臂逆解程序")
    submit.add_argument("--output", required=True, type=Path)
    action.add_parser("status")
    action.add_parser("stop")
    args = parser.parse_args()
    if args.installation:
        WORK = args.installation
        JOBS = WORK / "jobs"
        HOST = WORK / "BepInEx/plugins/KkaiSession.dll"
    if args.action == "start":
        start(args.game.resolve())
    elif args.action == "run":
        queue(args.tasks, args.output.resolve(), args.persistence, args.joint, args.sync_ik,
              args.lighting_me, args.elbow_study, args.shader_study, args.shader_dim, studies=args.studies or (),
              predictor=args.predictor)
    elif args.action == "stop":
        stop()
    else:
        print("PID", running(), "pending", [p.name for p in JOBS.glob("*.*") if p.suffix in (".ready", ".running")])
