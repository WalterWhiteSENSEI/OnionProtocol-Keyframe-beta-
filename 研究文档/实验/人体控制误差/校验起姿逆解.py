"""用归档骨链和合成起姿核对手臂逆解。参数为已编译的 arm.exe 路径。"""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.spatial.transform import Rotation


SOURCE = Path(__file__).resolve().parents[2] / "实验数据/实机采集/09 双预设混合轨"


def invoke(exe, mode, header, batches):
    lines = [" ".join(map(str, header))]
    for targets in batches:
        lines.append(f"{len(targets)} " + " ".join(map(str, targets.flat)))
    result = subprocess.run([exe, mode], input="\n".join(lines) + "\n", text=True,
                            capture_output=True, check=True, timeout=10)
    ready, *answers = result.stdout.splitlines()
    if ready != "READY" or len(answers) != len(batches):
        raise ValueError(result.stdout)
    return answers


def read_poses(row, count):
    number, *values = row.split()
    if number != str(count):
        raise ValueError(row)
    q = np.asarray(values, dtype=float).reshape(count, 2, 4)
    np.testing.assert_allclose(np.linalg.norm(q, axis=2), 1, rtol=0, atol=1e-12)
    if np.any(q[:, :, 3] < np.cos(np.pi/12) - 1e-12):
        raise ValueError("关节角超过 30°")
    return q


def neutral(exe, index, rig, report):
    upper, lower = np.array(rig["upper"]), np.array(rig["lower"])
    inv = np.array(rig["inverse"])[:3, :3]
    header = np.r_[upper, lower, inv @ report["shot"]["worldPole"]]
    start = upper + lower
    targets = np.array([start, start + inv @ report["shot"]["worldDelta"]])
    row, = invoke(exe, "--spatial", header, [targets])
    result = read_poses(row, 2)[1]
    by_path = {change["target"]["parameters"]["guideObjectPath"]: change["after"]
               for change in report["draft"]["changes"]
               if change["target"]["parameters"].get("objectIndex") == str(index)}
    expected = np.array([by_path[p] for p in rig["paths"][:2]], dtype=np.float32)
    np.testing.assert_array_equal(result.astype(np.float32), expected)


def posed(exe, rig, angle, twist):
    upper, lower = np.asarray(rig["upper"]), np.asarray(rig["lower"])
    inv = np.asarray(rig["inverse"])[:3, :3]
    shoulder, elbow = Rotation.from_euler("z", [[-angle], [2*angle]], degrees=True)
    shoulder *= Rotation.from_rotvec(upper * twist/np.linalg.norm(upper), degrees=True)
    elbow *= Rotation.from_rotvec(lower * twist/np.linalg.norm(lower), degrees=True)
    initial = np.array([shoulder.as_quat(), elbow.as_quat()])
    pole = inv @ [0, -1, 0]
    header = np.r_[upper, lower, pole, initial.flatten()]
    start = shoulder.apply(upper + elbow.apply(lower))
    steps = np.array([0, .0001, .25, .5, .75, 1])
    t = np.r_[steps, steps[-2::-1]]
    targets = start + (t*t*(3-2*t))[:, None]*(inv @ [-.01, .065, .03])
    # 不可达、可达但超出肘角限制。后续完整批次应仍能求解。
    invalid = []
    for point in ([1, 0, 0], [.44, 0, 0]):
        batch = targets.copy()
        batch[3] = point
        invalid.append(batch)
    first, second, row = invoke(exe, "--posed", header, [*invalid, targets])
    if first != "UNREACHABLE_OR_OUT_OF_RANGE" or second != first:
        raise ValueError("未整批拒绝失败样本")
    q = read_poses(row, len(targets))
    np.testing.assert_allclose(q[0], initial, rtol=0, atol=1e-12)
    np.testing.assert_array_equal(q, q[::-1])
    arm, forearm = [Rotation.from_quat(q[:, j]) for j in range(2)]
    wrist = arm.apply(upper + forearm.apply(lower))
    np.testing.assert_allclose(wrist, targets, rtol=0, atol=1e-9)
    peak = len(steps)-1
    normal = np.cross(wrist[peak], arm[peak].apply(upper))
    wanted = np.cross(wrist[peak], pole)
    np.testing.assert_allclose(normal/np.linalg.norm(normal), wanted/np.linalg.norm(wanted), atol=1e-9)
    # 局部最短旋转修正轴须垂直于原始骨段，检测额外扭转。
    for rotations, bone in [(arm, upper), (forearm, lower)]:
        correction = rotations * rotations[0].inv()
        np.testing.assert_allclose(correction.as_rotvec() @ rotations[0].apply(bone), 0, atol=1e-12)
    step = float(np.degrees((forearm[0].inv()*forearm[1]).magnitude()))
    if step > 1e-5:
        raise ValueError(f"起姿肘角不连续 {step}°")
    return dict(key=rig["key"], twist_deg=twist, first_step_deg=step,
                max_fk_u=float(np.linalg.norm(wrist-targets, axis=1).max()))


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve()
    report = json.loads((SOURCE / "执行回执.json").read_bytes())
    lines = (SOURCE / "原卡/observations.jsonl").read_bytes().splitlines()
    rigs = [item for item in map(json.loads, lines) if item["event"] == "pair_rig"]
    diagnostics = []
    for index, (rig, angle) in enumerate(zip(rigs, (6, 8), strict=True)):
        neutral(exe, index, rig, report)
        for twist in (0, 3):
            diagnostics.append(posed(exe, rig, angle, twist))
    print(json.dumps(dict(mode="offline", cases=diagnostics), indent=2, allow_nan=False))
