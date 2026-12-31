"""Compare KKAI's captured FK and right-wrist solve on Windows x64.

Run with a 64-bit MinGW-w64 compiler selected by --cxx. The native kernel is
built in a temporary directory and unloaded when the timing worker exits.
"""
import argparse
import copy
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src/python"))
for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
import scipy
from kkai.game_master import B, MasterCapture
from kkai.motion_model import GameRig, Pose
from kkai.motion_timeline import Timeline, generate, merge_times, refine
from kkai.timeline_native import NativeGuideMotion, guide_rotation


def load_case():
    root = ROOT / "GameDate/motion_bridge_master"
    capture = MasterCapture(root / "capture")
    capture.verify_hashes()
    rig = GameRig(capture, "motion_baseline")
    data = json.loads((root / "generated/game_motion.json").read_bytes())
    if data["rig"] != rig.metadata():
        raise ValueError("Motion and rig metadata differ")
    timeline = Timeline.from_dict(rig, data["timeline"])
    saved = NativeGuideMotion(rig, data["times_s"], data["parameters"])
    times = merge_times(np.r_[np.linspace(0, timeline.duration, 101), saved.times])
    for t in times:
        goals = timeline.goals_at(t)
        if len(goals) != 1 or (goals[0].kind, goals[0].subject, goals[0].reference) != (
                "position", "right_wrist", "world"):
            raise ValueError("Chain benchmark requires only a world-space right-wrist goal")
    return rig, timeline, saved, times


def wrist_chain(rig):
    chain = []
    node = rig.capture.landmarks["right_wrist"]
    while node >= 0:
        chain.append(node)
        node = rig.capture.parents[node]
    return np.array(chain[::-1], dtype=np.int32)


def cpp_arrays(dll, rig, order):
    count = len(rig.capture.parents)
    offsets = np.full(count, -1, np.int32)
    if len(set(rig.nodes)) != len(rig.nodes) or np.any((rig.nodes < 0) | (rig.nodes >= count)):
        raise ValueError("Invalid FK control mapping")
    offsets[rig.nodes] = np.arange(len(rig.nodes)) * 3
    parents = np.ascontiguousarray(rig.capture.parents, dtype=np.int32)
    visited = set()
    for node in order:
        if not 0 <= node < count or node in visited:
            raise ValueError("Invalid node order")
        if parents[node] >= 0 and parents[node] not in visited:
            raise ValueError("Parent missing from traversal")
        visited.add(node)

    local = np.ascontiguousarray(rig.frame["local"], dtype=np.float64)
    rotation = np.ascontiguousarray(rig.base_rot, dtype=np.float64)
    scale = np.ascontiguousarray(rig.frame["scale"], dtype=np.float64)
    if (local.shape, rotation.shape, scale.shape) != ((count, 4, 4), (count, 3, 3), (count, 3)):
        raise ValueError("Unexpected matrix dimensions")
    if rig.initial.shape != (len(rig.nodes) * 3,):
        raise ValueError("Expected three angles per controller")

    indices = np.ctypeslib.ndpointer(dtype=np.int32, ndim=1, flags="C_CONTIGUOUS")
    matrix = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    forward = dll.forwardPose
    forward.argtypes = [ctypes.c_int, indices, indices, indices] + [matrix] * 7
    forward.restype = None
    args = (len(order), order, parents, offsets, local, rotation, scale, rig.initial)

    def arrays(q):
        if q.shape != rig.initial.shape:
            raise ValueError("Invalid parameter vector")
        world = np.empty_like(local)
        axes = np.empty_like(rotation)
        forward(*args, q, world, axes)
        return world, axes

    return arrays


def python_chain(rig, chain):
    # The wrist position only needs the product of its local transforms and its ancestors.
    rows = {node: i for i, node in enumerate(chain)}
    controls = np.array([i for i, node in enumerate(rig.nodes) if node in rows])
    positions = np.array([rows[rig.nodes[i]] for i in controls])
    scales = rig.frame["scale"][rig.nodes[controls]]
    initial = rig.initial.reshape(-1, 3)[controls]
    local = rig.frame["local"][chain]

    def wrist(q):
        matrices = local.copy()
        angles = q.reshape(-1, 3)[controls]
        changed = np.any(angles != initial, axis=1)
        if np.any(changed):
            rotations = guide_rotation(angles[changed]).as_matrix()
            matrices[positions[changed], :3, :3] = rotations * scales[changed, None, :]
        world = matrices[0]
        for matrix in matrices[1:]:
            world = world @ matrix
        return B @ world[:3, 3]

    return wrist


def variants(rig, dll):
    order = np.ascontiguousarray(rig.capture.order, dtype=np.int32)
    if len(order) != len(rig.capture.parents):
        raise ValueError("Incomplete full skeleton")
    chain = wrist_chain(rig)
    cpp_full = copy.copy(rig)
    cpp_full.arrays = cpp_arrays(dll, rig, order)
    py_wrist = python_chain(rig, chain)
    cpp_wrist = cpp_arrays(dll, rig, chain)
    py_short = copy.copy(rig)
    cpp_short = copy.copy(rig)
    py_short.pose = lambda q: Pose({"right_wrist": py_wrist(q)}, {}, {})
    cpp_short.pose = lambda q: Pose({"right_wrist": B @ cpp_wrist(q)[0][chain[-1], :3, 3]}, {}, {})
    return {"python_full": rig, "cpp_full": cpp_full,
            "python_chain": py_short, "cpp_chain": cpp_short}


def pin_worker(cpu):
    # Limit affinity to the benchmark thread in this short-lived worker only.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentThread.restype = ctypes.c_void_p
    set_mask = kernel.SetThreadAffinityMask
    set_mask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    set_mask.restype = ctypes.c_size_t
    if not 0 <= cpu < 64:
        raise ValueError("CPU index must be within the current 64-bit processor group")
    if not set_mask(kernel.GetCurrentThread(), 1 << cpu):
        raise ctypes.WinError(ctypes.get_last_error())


def measure(dll, repeats, cpu):
    if cpu is not None:
        pin_worker(cpu)
    rig, tl, saved, times = load_case()
    cases = variants(rig, dll)
    samples = [saved.sample(t) for t in times]
    # Verify the two full traversals at every element, including nonuniform scale.
    max_diff = 0.0
    for q in samples:
        reference = rig.arrays(q)
        actual = cases["cpp_full"].arrays(q)
        for x, y in zip(reference, actual):
            np.testing.assert_allclose(x, y, atol=1e-10, rtol=0)
            max_diff = max(max_diff, float(np.abs(x - y).max()))
        wrist = rig.pose(q).positions["right_wrist"]
        for name in ("python_chain", "cpp_chain"):
            np.testing.assert_allclose(cases[name].pose(q).positions["right_wrist"],
                                       wrist, atol=1e-10, rtol=0)

    fk_ms = {"python_full": [], "cpp_full": []}
    for trial in range(repeats * 2 + 2):
        order = list(fk_ms)
        if trial % 2:
            order.reverse()
        for name in order:
            start = perf_counter()
            for q in samples:
                cases[name].arrays(q)
            if trial >= 2:
                fk_ms[name].append((perf_counter() - start) * 1000)

    active_controls = [rig.control_for_landmark(name) for name in ("right_shoulder", "right_elbow")]
    active = [key for key in rig.channels if key.rsplit(".", 1)[0] in active_controls]
    targets = np.array([tl.goals_at(t)[0].target for t in times])
    tolerances = np.array([tl.goals_at(t)[0].tolerance for t in times])

    def solve_and_check(case):
        calls = 0

        def counted_pose(q):
            nonlocal calls
            calls += 1
            return case.pose(q)

        timeline = copy.copy(tl)
        timeline.rig = copy.copy(case)
        timeline.rig.pose = counted_pose
        start = perf_counter()
        motion = generate(timeline, active=active)
        motion, audit = refine(timeline, motion, active=active)
        duration_ms = (perf_counter() - start) * 1000

        # Independently validate every variant with the original, full Python rig.
        np.testing.assert_allclose(motion.times, saved.times, rtol=0, atol=1e-10)
        checked = NativeGuideMotion(rig, motion.times, motion.q)
        wrist = np.array([rig.pose(checked.sample(t)).positions["right_wrist"] for t in times])
        errors = np.linalg.norm(wrist - targets, axis=1)
        if not audit["feasible"] or not np.all(np.isfinite(errors) & (errors <= tolerances)):
            raise ValueError("Motion outside original tolerance")
        angles = np.abs(motion.q - saved.q)
        frame, joint = np.unravel_index(np.argmax(angles), angles.shape)
        return duration_ms, {
            "keys": len(motion.times), "pose_calls": calls,
            "max_wrist_error_u": float(errors.max()),
            "max_angle_delta_vs_saved_deg": float(angles[frame, joint]),
            "max_delta_channel": rig.channels[joint],
            "max_delta_time_s": float(motion.times[frame]),
        }

    solve_ms = {name: [] for name in cases}
    checks = {}
    for trial in range(repeats + 1):
        names = list(cases)
        for name in names[trial % len(names):] + names[:trial % len(names)]:
            ms, check = solve_and_check(cases[name])
            if trial:
                solve_ms[name].append(ms)
            if name in checks and check != checks[name]:
                raise ValueError(f"Inconsistent solver result for {name}")
            checks[name] = check
        print("Completed", trial, "of", repeats, file=sys.stderr, flush=True)

    def stats(groups):
        return {name: {"median_ms": round(float(np.median(values)), 4),
                       "runs_ms": [round(v, 4) for v in values]} for name, values in groups.items()}

    print(json.dumps({"cpu": cpu, "python": sys.version.split()[0], "numpy": np.__version__,
                      "scipy": scipy.__version__, "nodes": len(rig.capture.parents),
                      "chain": len(wrist_chain(rig)), "controls": len(rig.controls),
                      "active": len(active), "samples": len(times), "max_matrix_diff": max_diff,
                      "fk": stats(fk_ms), "solve": stats(solve_ms), "checks": checks}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cxx", default="g++")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--cpu", type=int, help="Optional logical processor for the timing thread")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if args.worker:
        measure(ctypes.CDLL(str(args.worker)), args.repeats, args.cpu)
        return

    exe = shutil.which(args.cxx)
    if not exe or sys.maxsize <= 2**32:
        parser.error("Use 64-bit Python and specify a MinGW-w64 g++ with --cxx")
    compiler = Path(exe).resolve()
    source = Path(__file__).with_name("fk.cpp").resolve()
    with TemporaryDirectory(prefix="kkai-fk-") as dirname:
        env = dict(os.environ, TEMP=dirname, TMP=dirname,
                   PATH=str(compiler.parent) + os.pathsep + os.environ["PATH"])
        machine = subprocess.check_output([compiler, "-dumpmachine"], env=env, text=True)
        if not machine.strip().startswith("x86_64-w64-mingw32"):
            parser.error("The selected compiler must target x86_64-w64-mingw32")
        dll = Path(dirname) / "fk.dll"
        subprocess.run([compiler, "-std=c++14", "-O3", "-ffp-contract=off", "-shared",
                        "-static", source, "-o", dll], env=env, cwd=dirname, check=True)
        worker = [sys.executable, "-B", Path(__file__).resolve(), "--worker", dll,
                  "--repeats", str(args.repeats)]
        if args.cpu is not None:
            worker.extend(["--cpu", str(args.cpu)])
        subprocess.run(worker, check=True)


if __name__ == "__main__":
    main()
