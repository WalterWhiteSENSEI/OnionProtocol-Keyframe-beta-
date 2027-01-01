"""C++ 全身求解器的批量输入接口。参数为实测 13 个 IK 世界坐标和动作目标文件。"""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "全身求解.cpp"
DEFAULT = HERE / "全身目标.json"


def compile_solver(path):
    subprocess.run(["g++", "-std=c++14", "-O3", "-Wall", "-Wextra", "-Werror", "-static",
                    str(SOURCE), "-o", str(path)], check=True)
    return path


def requests(goals):
    rows = []
    for name, (left, right, yaw, drop) in goals.items():
        row = [*left, *right, yaw, drop]
        if not re.fullmatch(r"[a-z][a-z_0-9]{0,79}", name) or len(left) != 3 or len(right) != 3 or not all(
                type(v) in (int, float) and math.isfinite(v) for v in row):
            raise ValueError("目标字段不合法 " + name)
        rows.append(name + " " + " ".join(map(str, row)))
    if not rows:
        raise ValueError("动作清单为空")
    return rows


def solve(binary, pose, goals):
    if len(pose) != 13 or any(len(v) != 3 or not all(math.isfinite(x) for x in v) for v in pose):
        raise ValueError("需要 13 个有限三维 IK 坐标")
    rows = [" ".join(map(str, v)) for v in pose] + requests(goals)
    answer = subprocess.run([str(binary.resolve())], input="\n".join(rows) + "\n", text=True,
                            capture_output=True, timeout=10, check=True).stdout
    parts = [line.split() for line in answer.splitlines()]
    if [r[0] for r in parts] != list(goals) or any(
            len(r) != 127 or not all(math.isfinite(float(x)) for x in r[1:]) for r in parts):
        raise ValueError("求解结果未逐项对应")
    return answer


def respond(folder, binary, goals):
    pose = [[float(x) for x in line.split()] for line in (folder / "pose.txt").read_text("utf-8-sig").splitlines()]
    raw = solve(binary, pose, goals)
    part = folder / "solution.partial"
    part.write_text(raw, encoding="ascii")
    part.rename(folder / "solution.txt")


def editable(answer):
    for line in answer.splitlines():
        name, *tokens = line.split()
        raw = list(map(float, tokens))
        frames = [raw[i:i+42] for i in range(0, len(raw), 42)]
        tracks = {}
        for j in range(13):
            col = 3 + 3*j
            tracks[str(j)] = [[0.,0.,0.], *[f[col:col+3] for f in frames], [0.,0.,0.]]
        yield name, dict(before_u=[f[0] for f in frames], wrist_residual_u=[f[1] for f in frames],
                         ankle_residual_u=[f[2] for f in frames], world_delta_u=tracks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pose", type=Path, help="13 行 X Y Z，或含主角 IK 的 observations.jsonl")
    parser.add_argument("--goals", type=Path, default=DEFAULT)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    if args.pose.suffix == ".jsonl":
        with args.pose.open("rb") as stream:
            start = next((r for r in map(json.loads, stream) if r.get("stage") == "start"), None)
        if not start or len(start["actors"][0]["ik"]) != 13:
            parser.error("日志缺少主角的 13 个 IK 目标")
        origin = [row[1] for row in start["actors"][0]["ik"]]
    else:
        origin = [[float(x) for x in s.split()] for s in args.pose.read_text("utf-8-sig").splitlines()]
    result = solve(args.binary, origin, json.loads(args.goals.read_bytes()))
    print(json.dumps(dict(times_s=[0, .5, 1, 1.5, 2], curve="smoothstep", clips=dict(editable(result))),
                     ensure_ascii=False, allow_nan=False))
