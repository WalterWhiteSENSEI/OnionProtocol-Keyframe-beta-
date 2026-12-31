"""Verify ME controller, renderer instance, untouched slots and restoration."""
import hashlib
import json
from math import isclose
from pathlib import Path
import sys

from check_live import one, require


def audit(path):
    data = path.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    start = one(rows, "event", "start")
    scene = one(rows, "event", "scene")
    cleanup = one(rows, "event", "cleanup")
    require(rows[0]["task"] == "material" and rows[0]["pid"] == start["pid"] and
            rows[-1]["event"] == "complete" and all(e["session"] == start["session"] for e in rows[1:]),
            "Incomplete or mixed tasks")
    require(cleanup["empty"] and all(scene[k] == cleanup[k] for k in scene if k in
            ("objects", "tracks", "clock", "duration", "playing")), "Scene not restored")
    samples = [r for r in rows if r["event"] == "material_sample"]
    require([r["stage"] for r in samples] == ["before", "changed", "restored"], "Missing edit")
    before, changed, restored = samples
    require(before["frame"] < changed["frame"] < restored["frame"] and
            all(r[k] == before[k] for r in samples for k in ("key", "target", "property", "requested")),
            "Target changed")
    initial = before["slots"]
    require(initial == restored["slots"] and len({s["key"] for s in initial}) == 2, "Restoration mismatch")
    target = one(initial, "instance", before["target"])
    require(target["key"] == before["key"] and target["override"] is None and target["original"] is None,
            "Expected fresh target")
    requested = before["requested"]
    for old, new in zip(initial, changed["slots"], strict=True):
        if old != target:
            require(old == new, "An unrelated slot changed")
            continue
        require(all(old[k] == new[k] for k in old if k not in ("value", "override", "original")),
                "Material binding changed")
        require(abs(old["value"] - requested) > .1 and isclose(old["value"], new["original"], abs_tol=1e-6)
                and all(isclose(new[k], requested, abs_tol=1e-6) for k in ("value", "override")),
                "ME and renderer disagree")
    return dict(session=start["session"], sha256=hashlib.sha256(data).hexdigest(), target=target,
                property=before["property"], requested=requested, untouched_slots=len(initial) - 1,
                restored=True, cleanup=True)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, allow_nan=False))
