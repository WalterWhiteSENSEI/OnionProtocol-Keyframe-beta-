"""Validate spatial Studio playback, both XML routes, and the native card round trip."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from 校验实播 import (HERE, ANGLE_DEG, POSITION_U, angle, bend_geometry, check_motion, distance,
                        guide_rotation, one, project, require)

# The first XML-only pilot predates the import guard and the card trial.
PILOT = "dd7eacedb9735f57460bef377071b51d3966398864b2c3e4059184306299e721"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def xml_pair(path, tracks):
    root = ET.parse(path).getroot()
    require(root.tag == "root" and len(root) == 2, "Expected two XML tracks")
    for node, track in zip(root, tracks):
        require(node.tag == "interpolable" and node.get("owner") == track["owner"] and
                node.get("id") == track["model"] and node.get("guideObjectPath") == track["path"] and
                node.get("objectIndex") == "0" and node.get("enabled") == "true", "Wrong XML target")
        for key, ref in zip(node, track["keys"], strict=True):
            q = [float(key.attrib["value" + axis]) for axis in "XYZW"]
            curve = [[float(p.attrib[k]) for k in ("time", "value", "inTangent", "outTangent")]
                     for p in key.findall("curveKeyframe")]
            require(key.tag == "keyframe" and float(key.attrib["time"]) == ref["t"] and
                    np.array_equal(np.float32(q), np.float32(ref["q"])) and curve == ref["curve"],
                    "XML key value, time or curve mismatch")
    return {"sha256": digest(path), "root": root.attrib}


def check_conflicts(select, snap, pilot):
    attempts = select("collision")
    require([a["requested"] for a in attempts] == [.5, .5, .50000006, .50001] and
            [a["input"] for a in attempts] == [[i, 0, 0] for i in (2, 4, 6, 8)], "Missing key attempts")
    keys = attempts[-1]["keys"]
    before, = snap("before_conflict")["tracks"]
    require(all(a["keys"] == keys[:1] and a["guide"] == before["guide"] for a in attempts[:3]) and
            [k["t"] for k in keys] == [.5, .50001] and before["keys"] == keys, "Duplicate key changed track")
    for key, attempt in zip(keys, (attempts[0], attempts[-1])):
        require(angle(key["q"], guide_rotation(attempt["input"]).as_quat()) < .001, "Wrong retained key")
    single = snap("single")["tracks"]
    conflict = snap("conflict")["tracks"]
    require(len(conflict) == 2 and before in conflict and one(select("retained"), "event", "retained")["same_instance"]
            and one(single, "path", before["path"])["guide"] == before["guide"], "Existing shoulder replaced")
    elbow, = [t for t in single if t["path"] != before["path"]]
    require(elbow in conflict, "Expected partial native load")
    restored = one(select("pose"), "stage", "conflict_restored")
    require(restored["tracks"] == 0 and restored["guide"] == restored["elbow_guide"] == [0, 0, 0] and
            not restored["playing"] and restored["clock"] == 0, "Conflict not restored")
    if not pilot:
        rejected, accepted = select("preflight")
        require(rejected["stage"] == "blocked" and accepted["stage"] == "single" and
                rejected["conflicts"] == [before["guide"]] and not accepted["conflicts"] and
                all(set(r["guides"]) == {t["guide"] for t in single} and r["actor"] == before["actor"]
                    for r in (rejected, accepted)) and snap("blocked")["tracks"] == [before],
                "Preflight failed to preserve the original registry")
    return {"key_counts": [len(a["keys"]) for a in attempts], "retained_times": [k["t"] for k in keys],
            "native_shoulder_keys": len(before["keys"]), "native_elbow_keys": len(elbow["keys"]),
            "guard_preserved_original": None if pilot else True}


def check_pole(req, response):
    upper, lower = np.asarray(req["upper"]), np.asarray(req["lower"])
    pole = np.asarray(req["pole"])
    errors = []
    for time, *q in response["keys"]:
        joints = np.asarray(q).reshape(2, 4)
        require(np.max(np.abs(np.linalg.norm(joints, axis=1) - 1)) < 1e-6, "Non-unit rotation")
        shoulder, elbow = Rotation.from_quat(joints)
        require(max(shoulder.magnitude(), elbow.magnitude()) <= np.radians(30), "Rotation outside test")
        wrist = upper + lower + np.asarray(req["delta"]) * np.sin(np.pi * time) ** 2
        joint = shoulder.apply(upper)
        require(distance(joint + (shoulder * elbow).apply(lower), wrist) < 1e-6, "IK target missed")
        axis = wrist / np.linalg.norm(wrist)
        actual = joint - axis * (axis @ joint)
        expected = pole - axis * (axis @ pole)
        require(min(np.linalg.norm(expected), np.linalg.norm(actual)) > 1e-8, "Degenerate bend plane")
        errors.append(float(np.degrees(np.arctan2(np.linalg.norm(np.cross(actual, expected)), actual @ expected))))
    require(max(errors) < ANGLE_DEG, "Elbow on wrong branch")
    return max(errors)


def check_formats(frames):
    first, wide, square, last = frames
    require(all(first[k] == last[k] for k in ("world_to_camera", "projection", "aspect", "pixel_rect", "bones"))
            and abs(wide["aspect"] - 4/3) < 1e-6 and square["aspect"] == 1, "Format change or restore failed")
    result = []
    for frame in frames:
        require(frame["world_to_camera"] == first["world_to_camera"] and len(frame["bones"]) == 13 and
                [(b["native_bone_name"], b["world_position"]) for b in frame["bones"]] ==
                [(b["native_bone_name"], b["world_position"]) for b in first["bones"]], "Camera control drift")
        points = [project(frame, b)[0] for b in frame["bones"]]
        reflected, = [p for p in points if p["behind"]]
        wrist = one(points, "native_bone_name", "cf_j_hand_R")
        require(reflected["native_bone_name"] == "reflected_wrist" and reflected["observed_depth_u"] < 0 and
                abs(wrist["observed_depth_u"] + reflected["observed_depth_u"]) < 1e-5, "Depth sign error")
        peaks = {k: float(max(p[k] for p in points)) for k in
                 ("error_px", "error_viewport", "error_screen_depth_u", "error_viewport_depth_u")}
        require(peaks["error_px"] < .01 and max(v for k, v in peaks.items() if k != "error_px") < 1e-5,
                "Projection differs")
        result.append({"rect": frame["pixel_rect"], "points": len(points), "max": peaks,
                       "behind_depth_u": reflected["observed_depth_u"],
                       "behind_inside_xy": not reflected["outside_xy"]})
    return result


def check_bends(select):
    mode, = select("ik_mode")
    require(mode["ik"] and mode["solver"] and all(mode["active"]) and not mode["fk"], "IK disabled")
    rows = select("ik")
    require(len(rows) == 22 and len(select("wrist_goal")) == 2, "Incomplete bend trials")
    result = {}
    for group, shortening in [("bend_20", .02), ("bend_60", .06)]:
        before, restored = [r for r in rows if r["case"] == group]
        goal = one(select("wrist_goal"), "case", group)
        require(before["stage"] == "before" and restored["stage"] == "restore" and
                all(before[k] == restored[k] for k in ("raw_pos", "raw_rot", "left_wrist_target", "left_wrist_guide"))
                and distance(before["left_wrist"], restored["left_wrist"]) < POSITION_U, "Wrist restore failed")
        for key in ("guide", "solver", "effector"):
            require(distance(before[key]["p"], restored[key]["p"]) < POSITION_U and
                    angle(before[key]["q"], restored[key]["q"]) < ANGLE_DEG, "Bend restore failed")
        axis = np.subtract(before["left_shoulder"], before["left_wrist_target"])
        expected = before["left_wrist_target"] + shortening * axis / np.linalg.norm(axis)
        require(distance(goal["requested"], expected) < 1e-6, "Incorrect wrist target")
        start = goal["frame"]
        cases = []
        for sign in (0, -1, 1):
            samples = [r for r in rows if r["case"] == f"{group}_{sign}"]
            require([s["frame"] - start for s in samples] == [1, 45, 90], "Missing bend sample")
            hint = before["guide"]["p"] + sign * np.array([.006, .008, .005])
            for s in samples:
                require(s["stage"] == "sample" and s["key"] == before["key"] and
                        distance(s["guide"]["p"], hint) < 1e-6 and distance(s["solver"]["p"], hint) < 1e-6
                        and distance(s["left_wrist_target"], expected) < 1e-6
                        and distance(s["left_wrist"], expected) < POSITION_U, "Bend controls changed")
            end = samples[-1]
            start = end["frame"]
            geometry = bend_geometry(end)
            gap = distance(end["effector"]["p"], hint)
            cases.append({"sign": sign, "frame": start, **geometry, "effector_gap_u": gap,
                          "position_met": gap <= POSITION_U})
        require(restored["frame"] - start == 45, "Missing recovery interval")
        result[group] = {"shortening_u": shortening, "samples": cases, "restored": True}
    return result


def audit(folder):
    path = folder / "observations.jsonl"
    rows = [json.loads(v) for v in path.read_bytes().splitlines()]

    def select(name):
        return [r for r in rows if r["event"] == name]

    def snap(stage):
        return one(select("snapshot"), "stage", stage)

    sources = rows[0]["sha256"]
    pilot = sources.get("重载探针.cs", sources.get("ReloadProbe.cs")) == PILOT
    start, = select("start")
    scene, = select("scene")
    cleanup, = select("cleanup")
    require(rows[0]["event"] == "build" and rows[-1]["event"] == "complete" and
            all(r["session"] == start["session"] for r in rows[1:]) and
            cleanup["empty"] and all(scene[k] == cleanup[k] for k in
            ("objects", "tracks", "duration", "clock", "playing")), "Incomplete session")
    request, = select("native_request")
    response, = select("native_received")
    req = request["request"]
    require(req["session"] == start["session"] and req["segments"] == 32 and
            len(response["keys"]) == 33 and req["shoulder"] != req["elbow"] and
            select("native_seen")[0]["exists"], "Invalid batch")
    source = snap("export")["tracks"]
    paths = [select("binding")[0]["path"], request["elbow_path"]]
    source = [one(source, "path", p) for p in paths]
    require([t["guide"] for t in source] == [req["shoulder"], req["elbow"]] and
            [r["keys"] for r in select("keys")] == [t["keys"] for t in source], "Wrong exported keys")
    single = xml_pair(folder / "arm-single.xml", source)
    full = xml_pair(folder / "arm-scene.xml", source)
    require("duration" not in single["root"] and float(full["root"]["duration"]) == 1.25 and
            float(full["root"]["timeScale"]) == 1 and snap("single")["duration"] == scene["duration"] and
            snap("single")["tracks"] == snap("single_ready")["tracks"], "Wrong clip metadata")
    result = {"session": start["session"], "observations_sha256": digest(path), "events": len(rows),
              "single_xml": single, "scene_xml": full, "collisions": check_conflicts(select, snap, pilot),
              "pole_error_deg": check_pole(req, response), "exchange_us": response["exchange_us"],
              "passes": {}, "cleanup": True}
    phases = [("direct", "export"), ("single", "single_ready"), ("scene", "scene")]
    if not pilot:
        saved, = select("card_saved")
        loaded, = select("card_loaded")
        card = folder / "arm-card.png"
        raw_xml = (folder / "arm-scene.xml").read_text(encoding="utf-8-sig").encode()
        require(card.read_bytes().count(raw_xml) == 1, "Card is missing the exported Timeline XML")
        require(saved["actors"] == 2 and saved["tracks"] == loaded["tracks"] == 2 and
                loaded["duration"] == 1.25 and loaded["actors"] == snap("card")["object_order"] and
                int(saved["bytes"]) == card.stat().st_size, "Incomplete card round trip")
        initial_error = [angle(guide_rotation(loaded[name]).as_quat(), t["keys"][0]["q"])
                         for name, t in zip(("shoulder", "elbow"), source)]
        require(max(initial_error) < .001, "Studio did not evaluate the first key on load")
        result["card"] = {"sha256": digest(card), "actors": loaded["actors"],
                          "timeline_sha256": hashlib.sha256(raw_xml).hexdigest(),
                          "initial_max_deg": max(initial_error), "bytes": card.stat().st_size}
        phases.append(("card", "card"))

    initial = {}
    for (phase, stage), binding, chain in zip(phases, select("binding"), select("chain"), strict=True):
        snapshot = snap(stage)
        tracks = [one(snapshot["tracks"], "path", p) for p in paths]
        actor = binding["actor"]
        require(binding["active_fk"] == [1] and binding["mask"] == 9 and binding["fk"] and
                binding["fk_component"] and binding["bone_active"] and binding["rot_enabled"] and
                not binding["ik"] and not binding["ik_component"] and binding["path"] == paths[0] and
                binding["guide"] == tracks[0]["guide"], "Wrong FK mode or Guide")
        require(len(snapshot["tracks"]) == 2 and all(t["owner"] == "Timeline" and t["enabled"] and
                t["model"] == "guideObjectRot" and t["actor"] == actor and t["keys"] == ref["keys"]
                for t, ref in zip(tracks, source)), "Track data changed")
        if phase == "single":
            require(snapshot["selected"] == actor and actor != req["actor"] and
                    not {t["guide"] for t in tracks}.intersection(t["guide"] for t in source),
                    "Single XML did not bind to a different actor")
        else:
            require(actor == snapshot["object_order"][0] == req["actor"] and snapshot["duration"] == 1.25,
                    "Unexpected scene object index")
        poses = [p for p in select("pose") if p["pass"] == phase]
        baseline = one(poses, "stage", "baseline")
        initial[phase] = baseline["wrist"]
        require(all(p["actor"] == actor and p["peer_wrist"] == baseline["peer_wrist"] for p in poses),
                "Moved a different actor")
        if phase != "direct":
            peer = "direct" if phase == "single" else "single"
            require(distance(baseline["peer_wrist"], initial[peer]) < 1e-5, "Wrong idle character")
        # The solved keys are shared. The per-pass controller IDs come from the reloaded registry.
        bound = dict(req, shoulder=tracks[0]["guide"], elbow=tracks[1]["guide"])
        if phase == "card":
            require(baseline["duration"] == 1.25 and baseline["tracks"] == 2, "Card baseline missing")
        stats = check_motion(poses, chain, tracks, (bound, response), original_scene=scene)
        del stats["exchange_us"], stats["rejected_batch"]
        result["passes"][phase] = {"actor": actor, "guides": [t["guide"] for t in tracks], **stats}
    require(distance(initial["direct"], initial["single"]) > 1, "Missing displaced control actor")
    result["formats"] = check_formats(select("format"))
    result["bends"] = check_bends(select)
    return result


def check_draft(folder):
    # Ask the same compiled desktop reader to open the card written by Studio.
    desktop = HERE.parent / "桌面双接口"
    sys.path.insert(0, str(desktop))
    from 校验双接口 import session

    data = folder / "observations.jsonl"
    rows = [json.loads(v) for v in data.read_bytes().splitlines()]
    build = rows[0]
    hashes = build["sha256"]
    proposal = build["draft"]
    source = HERE / "双人物卡"
    source_rows = [json.loads(v) for v in (source / "observations.jsonl").read_bytes().splitlines()]
    scene = one(rows, "event", "scene")
    cleanup = one(rows, "event", "cleanup")
    session_id = one(rows, "event", "start")["session"]
    require(rows[-1]["event"] == "complete" and all(r["session"] == session_id for r in rows[1:]) and
            cleanup["empty"] and all(scene[k] == cleanup[k] for k in
            ("objects", "tracks", "duration", "clock", "playing")), "Draft scene not restored")
    require(hashes["source.png"] == proposal["cardSHA256"] == digest(source / "arm-card.png") and
            hashes["draft.xml"] == proposal["draftSHA256"] == digest(folder / "draft.xml") and
            proposal["sourceUnchanged"] and proposal["exit"] == 0, "Incorrect desktop handoff")
    original = one([r for r in rows if r["event"] == "snapshot"], "stage", "original")
    changed = one([r for r in rows if r["event"] == "snapshot"], "stage", "draft")
    reference = one([r for r in source_rows if r["event"] == "snapshot"], "stage", "card")
    binding = one(rows, "event", "binding")
    request = one(source_rows, "event", "native_request")["request"]
    response = one(source_rows, "event", "native_received")
    require(binding["active_fk"] == [1] and binding["mask"] == 9 and binding["fk"] and
            binding["fk_component"] and not binding["ik"] and not binding["ik_component"] and
            binding["actor"] == request["actor"] and binding["guide"] == request["shoulder"],
            "Incorrect draft FK binding")
    require(original["object_order"] == changed["object_order"] == reference["object_order"] and
            original["duration"] == changed["duration"] == 1.25 and
            len(original["tracks"]) == len(changed["tracks"]) == 2, "Scene changed")
    edited = folder / "edited.png"
    require(edited.stat().st_size == int(one(rows, "event", "card_saved")["bytes"]), "Wrong output card")
    payload = edited.read_bytes()
    require(payload.count(b"<root duration=") == 1, "Ambiguous Timeline XML")
    offset = payload.index(b"<root duration=")
    raw = payload[offset:payload.index(b"</root>", offset) + len(b"</root>")]
    saved = ET.fromstring(raw)
    xml = ET.parse(source / "arm-scene.xml").getroot()
    require(saved.attrib == xml.attrib and len(saved) == len(xml) == 2, "Scene metadata changed")
    tracks = []
    for old, new in zip(xml, saved):
        path = old.attrib["guideObjectPath"]
        prior = one(original["tracks"], "path", path)
        after = one(changed["tracks"], "path", path)
        target = one(reference["tracks"], "path", path)
        require(old.attrib == new.attrib and len(old) == len(new) == 33 and
                prior["keys"] == target["keys"] and len(after["keys"]) == 33 and
                all(prior[k] == after[k] == target[k] for k in
                    ("guide", "actor", "path", "model", "owner", "enabled")), "Wrong draft destination")
        for j, (before, actual) in enumerate(zip(old, new)):
            expected = dict(before.attrib)
            if j == 16:
                expected.update({k: old[15].attrib[k] for k in before.attrib if k.startswith("value")})
            require(expected == actual.attrib and [k.attrib for k in before] == [k.attrib for k in actual],
                    "Unexpected change in saved key or tangents")
            recorded = after["keys"][j]
            require(recorded["t"] == float(expected["time"]) and recorded["curve"] == prior["keys"][j]["curve"]
                    and recorded["q"] == prior["keys"][15 if j == 16 else j]["q"], "Studio key mismatch")
        require(old[16].attrib != new[16].attrib, "Expected an edit on each track")
        tracks.append(after)
    xml_pair(folder / "draft.xml", tracks)
    rec = {"successes": 0, "rejections": 0}
    with session(edited.resolve(), rec) as call:
        summary = call("kkai_scene")
        require(summary["timelineSHA256"] == hashlib.sha256(raw).hexdigest() and
                (summary["objects"], summary["tracks"], summary["keys"]) == (2, 2, 66), "Readback failed")
        for i, track in enumerate(saved):
            readback = call("kkai_keys", track=i, limit=40)
            require(readback["target"]["parameters"]["guideObjectPath"] == tracks[i]["path"] and
                    readback["target"]["treeIndex"] == 0, "Desktop object mismatch")
            for key, node in zip(readback["keys"], track, strict=True):
                require(key["fields"] == node.attrib and key["curve"] == [p.attrib for p in node],
                        "Desktop key mismatch")
    # Compare the edited curve with its own FK and separately with the original movement goal.
    response["keys"][16][1:] = response["keys"][15][1:]
    poses = [r for r in rows if r["event"] == "pose"]
    baseline = one(poses, "stage", "baseline")
    require(baseline["peer_wrist"] is not None and all(p["peer_wrist"] == baseline["peer_wrist"]
            and p["actor"] == binding["actor"] for p in poses), "Wrong character moved")
    motion = check_motion(poses, one(rows, "event", "chain"), tracks, (request, response), scene)
    del motion["exchange_us"], motion["rejected_batch"]
    seeks = [p for p in poses if p["stage"] == "arm_seek"]
    hold = distance(seeks[15]["wrist"], seeks[16]["wrist"])
    require(hold < 1e-6, "Wrist moved during the hold")
    return {"session": session_id, "observations_sha256": digest(data), "events": len(rows),
            "source_card": hashes["source.png"], "draft_sha256": hashes["draft.xml"],
            "edited_card": digest(edited), "readback": summary, "desktop_exit": rec["exit"],
            "edited_keys": [[0, 16], [1, 16]], "hold_displacement_u": hold, "motion": motion,
            "cleanup": cleanup["empty"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="*", default=[HERE / "轨道重载", HERE / "双人物卡", HERE / "草稿另存"])
    args = parser.parse_args()
    report = {p.name: check_draft(p) if (p / "draft.xml").exists() else audit(p) for p in args.folders}
    print(json.dumps(report, indent=2, allow_nan=False))
