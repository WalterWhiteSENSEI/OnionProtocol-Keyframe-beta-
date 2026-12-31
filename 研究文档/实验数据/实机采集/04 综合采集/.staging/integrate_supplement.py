from pathlib import Path
p=Path(__file__).resolve().parents[1]/"collector/publish_master.py"
s=p.read_text(encoding="utf-8")
def replace(before, after):
    global s
    assert before in s, before
    s=s.replace(before, after, 1)

replace("import hashlib\n","from datetime import datetime, timedelta, timezone\nimport hashlib\n")
replace("import re\nimport sys\n","")
replace('def sha(path):\n    with path.open("rb") as handle:\n        digest = hashlib.sha256()\n        for block in iter(lambda: handle.read(1024 * 1024), b""):\n            digest.update(block)\n        return digest.hexdigest()', '''def sha_stream(handle):
    digest = hashlib.sha256()
    for block in iter(lambda: handle.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def sha(path):
    with path.open("rb") as handle:
        return sha_stream(handle)''')
s=s.replace('hashlib.file_digest(handle, "sha256").hexdigest()', 'sha_stream(handle)')
s=s.replace('__import__("datetime").datetime', 'datetime').replace('__import__("datetime").timezone(__import__("datetime").timedelta(hours=8))', 'timezone(timedelta(hours=8))')
replace('\n\ndef finish(', '''

def validate_supplement(root):
    rel = "supplement/observations.json"
    supplemental = load(root / rel)
    cleanup = load(root / "supplement/cleanup.json")
    assert cleanup["session"] == supplemental["session"]
    assert cleanup["object_keys_restored"] and cleanup["original_root_exact"] and cleanup["selection_restored"]
    hit_count = Counter()
    barycentric_errors, world_errors, ray_errors, relative_errors = [], [], [], []
    body_rows = []
    for condition in supplemental["conditions"]:
        source = np.array(condition["source_root"]["world_matrix"])
        copy = np.array(condition["copy_root"]["world_matrix"])
        relative = np.linalg.solve(source, copy)
        relative_errors.append(float(np.max(np.abs(relative - condition["copy_root_in_source"]))))
        for mesh in condition["mesh_surface_observations"]:
            renderer = np.array(mesh["renderer_world_matrix"])
            for ray in mesh["opposite_surface_hits"]:
                if ray is None:
                    continue
                assert all(0 <= v < mesh["mesh_vertex_count"] for v in ray["triangle_vertex_indices"])
                bary = np.array(ray["barycentric"])
                assert min(bary) >= -1e-6 and abs(sum(bary) - 1) < 1e-6
                local = bary @ ray["vertex_local"]
                world = (renderer @ np.r_[local, 1])[:3]
                predicted_ray = np.array(ray["ray_origin_world"]) + np.array(ray["ray_dir_world"]) * ray["ray_distance_u"]
                barycentric_errors.append(distance(local, ray["hit_local"]))
                world_errors.append(distance(world, ray["hit_world"]))
                ray_errors.append(distance(predicted_ray, ray["hit_world"]))
                if ray["surface_normal_world"] is not None:
                    assert abs(np.linalg.norm(ray["surface_normal_world"]) - 1) < 0.001
                hit_count[mesh["renderer_name"]] += 1
            if mesh["renderer_name"] == "o_body_a":
                body_rows.append({"frame_index": condition["frame_index"], "condition": condition["condition"], **mesh})
    assert max(barycentric_errors + world_errors + ray_errors + relative_errors, default=0) < 0.00001
    dump(root / "anatomy/palm_surface.json", {"capture_session": supplemental["session"], "method": supplemental["method"],
        "source": rel, "representative_viewport": "supplement/viewport.png",
        "viewport_capture_condition": 2, "viewport_crop_ltrb_pixels_before_downstream_scaling": [250, 0, 1792, 940],
        "body_mesh_observations": body_rows, "signed_palm_normal": None})
    result = {"capture_session": supplemental["session"], "evidence": rel,
            "conditions": len(supplemental["conditions"]), "body_mesh_hits": hit_count["o_body_a"],
            "mesh_hits_by_renderer": dict(hit_count), "barycentric_position_error_u": summary(barycentric_errors),
            "world_position_error_u": summary(world_errors), "ray_reconstruction_error_u": summary(ray_errors),
            "relative_matrix_error": summary(relative_errors), "cleanup_report": "supplement/cleanup.json"}
    dump(root / "validation/supplement_validation.json", result)
    return result


def finish(''')
replace('    prefix, counts, cleanup, gate, rows = publish(root, session, history, game)\n', '''    prefix, counts, cleanup, gate, rows = publish(root, session, history, game)
    if (root / "supplement/observations.json").exists():
        supplemental = validate_supplement(root)
        counts["p1_body_mesh_hits"] = supplemental["body_mesh_hits"]
        counts["p3_two_object_conditions"] = supplemental["conditions"]
    else:
        counts["p1_body_mesh_hits"] = counts["p3_two_object_conditions"] = 0
    optional_surface = ["anatomy/palm_surface.json"] if counts["p1_body_mesh_hits"] else []
    optional_scene = ["supplement/observations.json", "validation/supplement_validation.json"] if counts["p3_two_object_conditions"] else []
''')
replace('["anatomy/landmarks.json", "anatomy/joint_axes.json"],', '["anatomy/landmarks.json", "anatomy/joint_axes.json"] + optional_surface,')
replace('"Same-frame bone landmarks and included angles. Signed palm surface normal, distal skin tip, elbow flexion sign and foot contact plane require separate evidence."','"Same-frame bone landmarks, included angles and unsigned opposite hand-mesh samples when available. Signed palm direction, distal skin tip, elbow flexion sign and foot contact plane remain unresolved."')
replace('[e + "projection.json", e + "scene_capabilities.json"],','[e + "projection.json", e + "scene_capabilities.json"] + optional_scene,')
replace('"Projection matrices and named API inventory collected. Save/load round-trip, physical support, attachment and independent multiple-character scenes remain open."', '"Projection matrices, named interfaces and relative roots with an in-memory duplicate. Save/load round-trip, physical support, attachment and distinct-character interactions remain open."')
replace('{"same_frame_projection_records": counts["camera_projection_records"]}', '{"same_frame_projection_records": counts["camera_projection_records"], "two_object_conditions": counts["p3_two_object_conditions"]}')
replace("    report = f",'''    run_validation = load(root / "validation/validation.json")
    run_validation["counts"] = counts
    dump(root / "validation/validation.json", run_validation)
    report = f''')
replace('- 掌心皮肤点、掌背符号、真实米制、第二种体型、全模型绑定零位和 J694 运行时关联仍未确认。缩放使用同一角色。', '- 双手掌部网格取得 {counts[\'p1_body_mesh_hits\']} 个可复算的对向射线命中，记录三角形、顶点索引、重心坐标和法线。掌背符号、真实米制、第二种体型、全模型绑定零位和 J694 运行时关联仍未确认。缩放使用同一角色。')
replace('多人交互、道具附挂、保存加载精度和实际支撑尚未做闭环。','另采原角色与同模型副本的 {counts[\'p3_two_object_conditions\']} 个相对根变换工况。异角色交互、道具附挂、保存加载精度和实际支撑尚未做闭环。')
replace('采集在 Unity 主线程协程执行，输入、同帧读回、目标、骨骼和恢复结果分别保留。', '采集在 Unity 主线程协程执行，输入、同帧读回、目标、骨骼和恢复结果分别保留。CaptureSupplement 是补充的离散网格和双对象观测入口。复现该入口时可隐藏工具覆盖层以采集视口。')
replace('    compiled = root / ".staging/KkaiMasterCapture.dll"', '    compiled = root / ".staging/KkaiMasterCapture.dll"\n    supplement_dll = root / ".staging/KkaiMasterSupplement.dll"')
replace('"built_collector_sha256": sha(compiled) if compiled.exists() else None})',
''' "built_collector_sha256": sha(compiled) if compiled.exists() else None,
        "built_supplement_sha256": sha(supplement_dll) if supplement_dll.exists() else None})''')
p.write_text(s, encoding="utf-8")
