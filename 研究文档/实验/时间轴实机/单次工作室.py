"""Run the body-only Timeline probe in a disposable local Studio installation (Windows)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUNTIME = ROOT / "OnionProtocol-Keyframe-beta-/.build-44621fb"
STUDIO_ROOT = ROOT / "临时（已归档）" / "隔离工作室"


def installation(name):
    # Keep active pre-migration sessions reachable until their normal shutdown.
    previous = RUNTIME / name
    return previous if previous.is_dir() else STUDIO_ROOT / name


FILES = (
    "CharaStudio.exe", "winhttp.dll", "doorstop_config.ini", "CharaStudio_Data",
    "BepInEx/core", "BepInEx/patchers/KK_ExtensibleSaveFormat_Patcher.dll",
    "BepInEx/plugins/KKAPI.dll", "BepInEx/plugins/KKAPI.NativeHelper.dll",
    "BepInEx/plugins/Timeline.dll", "BepInEx/plugins/XUnity.ResourceRedirector",
    "BepInEx/plugins/KK_BepisPlugins/ExtensibleSaveFormat.dll",
    "BepInEx/plugins/KK_BepisPlugins/Sideloader.dll",
    "BepInEx/plugins/KK_BepisPlugins/ICSharpCode.SharpZipLib.dll", "abdata",
)
MARKER = "KKAI isolated Timeline study"


def prepare(game, work, *, shared_assets=None):
    if any(work.iterdir()) or work.parent not in (RUNTIME, STUDIO_ROOT) or work.resolve() != work:
        raise ValueError("Expected a new empty directory under the isolated runtime")
    (work / ".kkai-test").write_text(MARKER, encoding="ascii")
    for name in FILES:
        source = game / name
        target = work / name
        target.parent.mkdir(exist_ok=True, parents=True)
        if name == "abdata" and shared_assets is not None:
            # Only reuse the clean test copy. Never link into the original game.
            clean = installation(".studio-session")
            if (shared_assets != clean / "abdata" or shared_assets.resolve() != shared_assets
                    or (clean / ".kkai-test").read_text("ascii") != MARKER):
                raise ValueError("Expected isolated base assets")
            shutil.copytree(shared_assets, target, copy_function=os.link)
        elif source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)


def compile_cs(work, target, sources, *, session=False):
    if (work.resolve() != work or work.parent not in (RUNTIME, STUDIO_ROOT)
            or (work / ".kkai-test").read_text(encoding="ascii") != MARKER):
        raise ValueError("Build only in the isolated Studio directory")
    line = subprocess.check_output(["dotnet", "--list-sdks"], text=True).splitlines()[-1]
    version, sdk = line.rstrip("]").split(" [")
    compiler = Path(sdk) / version / "Roslyn/bincore/csc.dll"
    managed = work / "CharaStudio_Data/Managed"
    refs = [managed / (name + ".dll") for name in (
        "mscorlib", "System", "System.Core", "System.Xml", "UnityEngine", "UnityEngine.UI",
        "Assembly-CSharp", "Assembly-CSharp-firstpass")]
    refs.extend([work / "BepInEx/core/BepInEx.dll", work / "BepInEx/plugins/Timeline.dll"])
    if session:
        refs.extend([work / "BepInEx/plugins/KKAPI.dll",
                     work / "BepInEx/plugins/KK_Plugins/KK_MaterialEditor.dll"])
    subprocess.run(["dotnet", compiler, "/nologo", "/noconfig", "/nostdlib+", "/langversion:6",
                    "/target:library", "/deterministic+", "/warnaserror+", "/out:" + str(target),
                    *(["/define:KKAI_SESSION"] if session else []),
                    *["/reference:" + str(p) for p in refs], *sources],
                   cwd=work, check=True)


def recorder(folder):
    # Reuse the exact recorder and JSON float formatting of the first capture.
    raw = (ROOT / "研究文档/实验数据/实机采集/01 骨架与碰撞体/collector/KkaiReadOnlyCapture.cs").read_text(encoding="utf-8-sig")
    for method in ("Vec", "Quat", "Matrix", "Record", "WriteJson"):
        signature = next(s for s in raw.splitlines() if "private static " in s and
                         s.split("(", 1)[0].endswith(" " + method))
        raw = raw.replace(signature, signature.replace("private static", "internal static"))
    source = folder / "Recorder.cs"
    source.write_text(raw, encoding="utf-8")
    return source


def build(work):
    compile_cs(work, work / "BepInEx/plugins/KkaiTimelineProbe.dll",
               [recorder(work), HERE / "时间轴探针.cs", HERE / "重载探针.cs"])


def build_native(work, cxx):
    toolchain = RUNTIME / "go/bin/go.exe"
    if not toolchain.is_file():
        toolchain = shutil.which("go") or "go"
    env = dict(os.environ, GOWORK="off", GOENV="off", CGO_ENABLED="0", GOPROXY="off",
               GOCACHE=str(work / "cache"), GOPATH=str(work / "gopath"), GOTOOLCHAIN="local",
               GOTELEMETRY="off", TMP=str(work), TEMP=str(work), GOTMPDIR=str(work))
    subprocess.run([toolchain, "build", "-trimpath", "-o", work / "relay.exe", HERE / "轨迹转发.go"],
                   env=env, cwd=work, check=True)
    env["PATH"] = str(cxx.parent) + os.pathsep + env["PATH"]
    subprocess.run([cxx, "-std=c++14", "-O3", "-ffp-contract=off", "-static",
                    HERE / "手臂逆解.cpp", "-o", work / "arm.exe"], cwd=work, env=env, check=True)


def prepare_draft(work):
    if not __debug__:
        raise RuntimeError("The desktop verifier requires assertions enabled")
    desktop = HERE.parent / "桌面双接口"
    sys.path.insert(0, str(desktop))
    from 校验双接口 import validate_arm_card
    result = validate_arm_card(work / "draft.xml")
    card = HERE / "双人物卡/arm-card.png"
    if hashlib.sha256(card.read_bytes()).hexdigest() != result["cardSHA256"]:
        raise ValueError("Source card changed during verification")
    shutil.copyfile(card, work / "source.png")
    return result


def start(work, reload_trial, draft):
    build(work)
    output = work / "observations.jsonl"
    with output.open("x", encoding="utf-8") as stream:
        files = [work / "CharaStudio.exe", work / "CharaStudio_Data/Managed/Assembly-CSharp.dll",
                 work / "BepInEx/plugins/Timeline.dll", HERE / "时间轴探针.cs",
                 HERE / "重载探针.cs", HERE / "单次工作室.py",
                 ROOT / "研究文档/实验数据/实机采集/01 骨架与碰撞体/collector/KkaiReadOnlyCapture.cs"]
        if draft:
            desktop = HERE.parent / "桌面双接口"
            files.extend([work / "source.png", work / "draft.xml", desktop / "校验双接口.py",
                          ROOT / "OnionProtocol-Keyframe-beta-/双接口研究/OnionProtocol.KKAI.exe"])
        else:
            files.extend([HERE / "手臂逆解.cpp", HERE / "轨迹转发.go", work / "arm.exe", work / "relay.exe"])
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        print(json.dumps({"event": "build", "sha256": hashes, "draft": draft}), file=stream)
    command = [work / "CharaStudio.exe", "--novr", "-vrmode", "None", "--kkai-isolated-probe"]
    if reload_trial:
        command.append("--kkai-reload")
    if draft:
        command.append("--kkai-draft")
    return subprocess.Popen(command, cwd=work, creationflags=subprocess.CREATE_NO_WINDOW)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=Path("E:/H/Koikatu"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reload", action="store_true", help="Spatial arm, XML round trips and controls")
    mode.add_argument("--draft", action="store_true", help="Play and resave the dual-entry arm-card draft")
    parser.add_argument("--output", type=Path, required=True, help="New directory for JSONL and diagnostics")
    parser.add_argument("--cxx", type=Path, default=Path("D:/FPGA/Xilinx/Vivado/2020.2/tps/win64/msys64/mingw64/bin/g++.exe"))
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        raise FileExistsError(out)
    STUDIO_ROOT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".studio-", dir=STUDIO_ROOT) as tmp:
        work = Path(tmp)
        prepare(args.game.resolve(), work)
        draft = prepare_draft(work) if args.draft else None
        if not args.draft:
            build_native(work, args.cxx.resolve())
        out.mkdir(parents=True, exist_ok=False)
        proc = start(work, args.reload, draft)
        relay = None
        try:
            if not args.draft:
                relay = subprocess.Popen([work / "relay.exe"], cwd=work, creationflags=subprocess.CREATE_NO_WINDOW)
            code = proc.wait(timeout=150)
            if relay is not None and relay.wait(timeout=5):
                raise RuntimeError("Arm relay failed")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=20)
            if relay is not None and relay.poll() is None:
                relay.terminate()
                relay.wait(timeout=10)
            log = work / "observations.jsonl"
            shutil.copy2(log, out / log.name)
            for name in ("arm-single.xml", "arm-scene.xml", "arm-card.png", "draft.xml", "edited.png"):
                if (work / name).is_file():
                    shutil.copy2(work / name, out / name)
            lines = log.read_bytes().splitlines()
            try:
                complete = bool(lines) and json.loads(lines[-1])["event"] == "complete"
            except (ValueError, KeyError):
                complete = False
            if not complete or proc.returncode or (not args.draft and (relay is None or relay.returncode)):
                for path in (work / "output_log.txt", work / "BepInEx/LogOutput.log"):
                    if path.exists():
                        shutil.copy2(path, out / path.name)
        if code or not complete:
            raise RuntimeError("Probe incomplete. Inspect the output directory.")
        print("Studio closed, recorded", len(lines), "events")


if __name__ == "__main__":
    main()
