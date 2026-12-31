using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    public static IEnumerator RunMaster(string output)
    {
        if (running) throw new InvalidOperationException("Collector already running.");
        var studio = Studio.Studio.Instance;
        var source = SelectedCharacter();
        if (studio.dicObjectCtrl.Values.Any(item => ReferenceEquals(item.parentInfo, source)))
            throw new InvalidOperationException("Source has attached Studio objects.");
        string session = Guid.NewGuid().ToString("N");
        string directory = Path.Combine(Path.Combine(output, "sessions"), session);
        Directory.CreateDirectory(Path.Combine(directory, "snapshots"));
        Directory.CreateDirectory(Path.Combine(directory, "evidence"));
        var existing = new HashSet<int>(studio.dicObjectCtrl.Keys);
        var prior = Observe(source, session, "source_before");
        bool visible = source.treeNodeObject.visible;
        OCIChar copy = null;
        Exception failure = null;
        running = true;
        try
        {
            yield return new WaitForEndOfFrame();
            new KkaiReadOnlyCapture.Session(source).Export(null, raw =>
                NextWrite(Path.Combine(directory, "evidence/source_baseline.json"), raw[2]));
            studio.Duplicate();
            var created = studio.dicObjectCtrl.Where(x => !existing.Contains(x.Key)).ToArray();
            if (created.Length != 1 || !(created[0].Value is OCIChar))
                throw new InvalidOperationException("Expected one new Studio character.");
            copy = (OCIChar)created[0].Value;
            source.treeNodeObject.visible = false;
            studio.treeNodeCtrl.SelectSingle(copy.treeNodeObject, true);
            foreach (object step in Wait(65)) yield return step;
            using (var run = new MasterRun(copy, directory, session).Run().GetEnumerator())
            {
                while (true)
                {
                    bool more;
                    try { more = run.MoveNext(); }
                    catch (Exception error) { failure = error; break; }
                    if (!more) break;
                    yield return run.Current;
                }
            }
        }
        finally
        {
            try
            {
                if (copy != null && copy.treeNodeObject && !existing.Contains(copy.objectInfo.dicKey))
                    Studio.Studio.DeleteNode(copy.treeNodeObject);
                source.treeNodeObject.visible = visible;
                studio.treeNodeCtrl.SelectSingle(source.treeNodeObject, true);
            }
            finally { running = false; }
        }
        yield return new WaitForEndOfFrame();
        NextWrite(Path.Combine(directory, "evidence/cleanup.json"), KkaiReadOnlyCapture.Record(
            "source_before", prior, "source_after", Observe(source, session, "source_after"),
            "source_visibility_before", visible, "source_visibility_after", source.treeNodeObject.visible,
            "object_keys_restored", existing.SetEquals(studio.dicObjectCtrl.Keys),
            "selection_restored", ReferenceEquals(source, SelectedCharacter()),
            "copy_removed", !studio.dicObjectCtrl.Values.Contains(copy),
            "error", failure == null ? null : failure.ToString()));
        if (failure != null) Debug.LogError("[KKAI master] " + failure);
        File.WriteAllText(Path.Combine(directory, "finished"), failure == null ? "complete" : "partial");
    }

    private sealed class MasterRun
    {
        private static readonly string[] Main = {
            "cf_j_hips", "cf_j_spine01", "cf_j_spine02", "cf_j_spine03", "cf_j_neck", "cf_j_head",
            "cf_j_shoulder_R", "cf_j_shoulder_L", "cf_j_thigh00_R", "cf_j_thigh00_L",
            "cf_j_leg03_R", "cf_j_leg03_L", "cf_j_foot_R", "cf_j_foot_L",
            "cf_j_index01_R", "cf_j_index01_L", "cf_j_thumb01_R", "cf_j_thumb01_L"
        };
        private static readonly string[] Limbs = {
            "cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R",
            "cf_j_arm00_L", "cf_j_forearm01_L", "cf_j_hand_L",
            "cf_j_thigh00_R", "cf_j_leg01_R", "cf_j_leg03_R",
            "cf_j_thigh00_L", "cf_j_leg01_L", "cf_j_leg03_L"
        };
        private readonly OCIChar c;
        private readonly string directory, session;
        private readonly List<object> frames = new List<object>();
        private readonly List<object> operations = new List<object>();
        private readonly List<object> samples = new List<object>();
        private readonly List<object> pairs = new List<object>();
        private readonly List<object> anatomy = new List<object>();
        private readonly List<object> projections = new List<object>();
        private readonly Dictionary<string, OCIChar.BoneInfo> fk;
        private readonly Dictionary<int, Dictionary<string, object>> inventory = new Dictionary<int, Dictionary<string, object>>();
        private readonly Dictionary<GuideObject, Vector3[]> inputs;
        private readonly Dictionary<Transform, Vector3[]> initial;
        private readonly Dictionary<Transform, Quaternion> rotations;
        private readonly System.Random random = new System.Random(20261129);
        private Dictionary<string, object> manifest;

        internal MasterRun(OCIChar character, string path, string id)
        {
            c = character;
            directory = path;
            session = id;
            fk = c.listBones.Where(x => x != null && x.guideObject && x.guideObject.transformTarget)
                .GroupBy(x => x.guideObject.transformTarget.name).Where(g => g.Count() == 1)
                .ToDictionary(g => g.Key, g => g.Single());
            inputs = c.listBones.Where(x => x != null).Select(x => x.guideObject)
                .Concat(c.listIKTarget.Where(x => x != null).Select(x => x.guideObject))
                .Concat(new[] { c.guideObject }).Where(x => x && x.changeAmount != null).Distinct()
                .ToDictionary(x => x, x => new[] { x.changeAmount.pos, x.changeAmount.rot, x.changeAmount.scale });
            var transforms = c.charInfo.objTop.GetComponentsInChildren<Transform>(true);
            initial = transforms.ToDictionary(x => x, x => new[] { x.localPosition, x.localScale });
            rotations = transforms.ToDictionary(x => x, x => x.localRotation);
        }

        private string At(string path) { return Path.Combine(directory, path); }
        private void Save(string path, object value) { NextWrite(At(path), value); }
        private static Dictionary<string, object> Row(params object[] fields) { return KkaiReadOnlyCapture.Record(fields); }

        private void Frame(string name)
        {
            new KkaiReadOnlyCapture.Session(c).Export(null, raw => {
                string file = "snapshots/" + name + ".json";
                if (manifest == null)
                {
                    manifest = raw[3];
                    manifest["capture_session"] = session;
                    manifest["scene_serialization_version"] = Studio.Studio.Instance.sceneInfo.version.ToString();
                    Save("skeleton.json", raw[0]);
                    Save("colliders.json", raw[1]);
                    var controllers = (Dictionary<string, object>[])raw[2]["controllers"];
                    foreach (var entry in controllers) inventory.Add((int)entry["studio_guide_key"], entry);
                    Save("controller_mapping.json", Row("capture_session", session, "controllers", controllers,
                        "fk_group_masks", FKCtrl.parts.Select(x => (int)x).ToArray(),
                        "root", FullGuide(c.guideObject),
                        "ik_details", c.listIKTarget.Where(x => x != null && x.guideObject).Select(i =>
                            Row("guide", FullGuide(i.guideObject), "effector", Pose(i.boneObject),
                                "solver", Pose(i.targetObject), "base", Pose(i.baseObject))).ToArray()));
                }
                raw[2]["snapshot_id"] = name;
                raw[2]["description"] = name;
                raw[2]["capture_stage"] = "unity_end_of_frame";
                raw[2]["unity_time_seconds"] = Time.time;
                raw[2]["unity_unscaled_time_seconds"] = Time.unscaledTime;
                raw[2]["root_guide"] = FullGuide(c.guideObject);
                Save(file, raw[2]);
                frames.Add(Row("snapshot_id", name, "file", file));
            });
        }

        private bool OwnsCopy()
        {
            ObjectCtrlInfo found;
            return Studio.Studio.Instance.dicObjectCtrl.TryGetValue(c.objectInfo.dicKey, out found) && ReferenceEquals(found, c);
        }

        private void Mode(bool fkMode, bool ikMode, int mask, bool ikFirst = false)
        {
            if (!OwnsCopy()) throw new InvalidOperationException("Temporary character identity changed.");
            var info = c.oiCharInfo;
            for (int i = 0; i < info.activeFK.Length; i++) info.activeFK[i] = fkMode;
            for (int i = 0; i < info.activeIK.Length; i++) info.activeIK[i] = (mask & (1 << i)) != 0;
            if (ikFirst) c.ActiveKinematicMode(OICharInfo.KinematicMode.IK, ikMode, false);
            c.ActiveKinematicMode(OICharInfo.KinematicMode.FK, fkMode, false);
            if (!ikFirst) c.ActiveKinematicMode(OICharInfo.KinematicMode.IK, ikMode, false);
        }

        private void ResetCopy()
        {
            Mode(false, false, 0);
            foreach (var item in inputs)
            {
                item.Key.changeAmount.pos = item.Value[0];
                item.Key.changeAmount.rot = item.Value[1];
                item.Key.changeAmount.scale = item.Value[2];
            }
            foreach (var item in initial)
            {
                item.Key.localPosition = item.Value[0];
                item.Key.localScale = item.Value[1];
                item.Key.localRotation = rotations[item.Key];
            }
        }

        private string Reject(string requestedSession, GuideObject guide, string name, Vector3 expected, Vector3 value)
        {
            if (requestedSession != session) return "session_mismatch";
            if (!OwnsCopy()) return "object_identity_mismatch";
            OCIChar.BoneInfo bone;
            if (!fk.TryGetValue(name, out bone) || !guide || !ReferenceEquals(bone.guideObject, guide) ||
                !inventory.ContainsKey(guide.dicKey)) return "id_or_unique_name_mismatch";
            var settings = c.oiCharInfo;
            if (!settings.enableFK || !c.fkCtrl.enabled ||
                !FKCtrl.parts.Select((part, i) => (part & bone.boneGroup) != 0 && settings.activeFK[i]).Any(x => x))
                return "fk_gate_closed";
            if (new[] {value.x, value.y, value.z}.Any(v => float.IsNaN(v) || float.IsInfinity(v))) return "non_finite";
            if (Vector3.Distance(expected, guide.changeAmount.rot) > 0.0001f) return "previous_value_mismatch";
            return (value - inputs[guide][1]).magnitude > 100f ? "trial_envelope" : null;
        }

        private Dictionary<string, object> Modes()
        {
            return Row("frame_index", Time.frameCount, "time", Time.time, "unscaled_time", Time.unscaledTime,
                "fk", c.oiCharInfo.enableFK, "ik", c.oiCharInfo.enableIK,
                "fk_component", c.fkCtrl.enabled, "solver_component", c.finalIK.enabled,
                "fk_groups", (bool[])c.oiCharInfo.activeFK.Clone(), "ik_groups", (bool[])c.oiCharInfo.activeIK.Clone());
        }

        private void Checkpoint(string phase)
        {
            manifest["frames"] = frames;
            Save("manifest.json", manifest);
            Save("operations.json", Row("schema", "kkai.control_bridge.observations.v1", "capture_session", session,
                "position_tolerance_u", 0.002f, "rotation_tolerance_deg", 0.5f, "operations", operations));
            Save("evidence/checkpoint_" + phase + ".json", Row("phase", phase, "frames", frames.Count,
                "operations", operations.Count, "samples", samples.Count, "pose_pairs", pairs.Count));
            Save("evidence/dataset_runtime.json", Row("seed", 20261129, "samples", samples, "pairs", pairs));
            Save("evidence/projection.json", projections);
            Save("evidence/anatomy_runtime.json", anatomy);
        }

        private IEnumerable<object> FkTrial(string id, string[] names, Vector3[] offsets, string phase, bool restore)
        {
            var commands = new List<Dictionary<string, object>>();
            var actual = names.Where(fk.ContainsKey).Select(name => fk[name]).ToArray();
            var prior = actual.ToDictionary(x => x.guideObject, x => x.guideObject.changeAmount.rot);
            var baseline = actual.ToDictionary(x => x.guideObject, x => x.guideObject.transformTarget.localRotation);
            var ends = Limbs.Where(fk.ContainsKey).Select(x => fk[x].guideObject.transformTarget).Distinct().ToArray();
            var priorEnds = ends.ToDictionary(x => x, x => x.position);
            string beforeId = null;
            if (phase == "P0")
            {
                yield return new WaitForEndOfFrame();
                beforeId = id + "_before";
                Frame(beforeId);
            }

            for (int i = 0; i < names.Length; i++)
            {
                var name = names[i];
                if (!fk.ContainsKey(name))
                {
                    commands.Add(Row("semantic", name, "status", "unresolved_or_ambiguous"));
                    continue;
                }
                var g = fk[name].guideObject;
                var expected = prior[g];
                var value = inputs[g][1] + offsets[i];
                string rejection = Reject(session, g, name, expected, value);
                var row = Row("semantic", name, "controller_id", inventory[g.dicKey]["id"],
                    "stable_path", inventory[g.dicKey]["bone_id"], "expected_before", XYZ(expected),
                    "requested_raw_value", XYZ(value), "status", rejection ?? "written");
                if (rejection == null) g.changeAmount.rot = value;
                row["readback_raw_value"] = XYZ(g.changeAmount.rot);
                row["input_error_deg_components"] = Vector3.Distance(g.changeAmount.rot, value);
                commands.Add(row);
            }
            var timing = new List<object>();
            var restoreTiming = new List<object>();
            var clock = Modes();
            clock["stage"] = "immediate";
            timing.Add(clock);
            yield return new WaitForEndOfFrame();
            ObserveFk(timing, "end_of_frame", actual);
            int[] waits = phase == "P0" ? new[] {1, 4, 25} : new[] {4};
            foreach (int wait in waits)
            {
                foreach (object step in Wait(wait)) yield return step;
                yield return new WaitForEndOfFrame();
                ObserveFk(timing, "after_wait", actual);
            }
            Frame(id);
            if (phase == "P0") Project(id);
            if (id.IndexOf("elbow", StringComparison.Ordinal) >= 0) Anatomical(id);
            for (int i = 0; i < names.Length; i++)
            {
                if (!fk.ContainsKey(names[i])) continue;
                var g = fk[names[i]].guideObject;
                var requested = inputs[g][1] + offsets[i];
                commands[i]["final_local_rotation_xyzw"] = XYZW(g.transformTarget.localRotation);
                commands[i]["target_rotation_error_deg"] = Quaternion.Angle(Quaternion.Euler(requested), g.transformTarget.localRotation);
            }
            bool? restored = null;
            string restoredId = null;
            if (restore)
            {
                foreach (var item in prior) item.Key.changeAmount.rot = item.Value;
                ObserveFk(restoreTiming, "restore_immediate", actual);
                yield return new WaitForEndOfFrame();
                ObserveFk(restoreTiming, "restore_end_of_frame", actual);
                foreach (int wait in waits)
                {
                    foreach (object step in Wait(wait)) yield return step;
                    yield return new WaitForEndOfFrame();
                    ObserveFk(restoreTiming, "restore_after_wait", actual);
                }
                var differences = actual.Select(x => Row("guide_key", x.guideObject.dicKey,
                    "input_error", Vector3.Distance(x.guideObject.changeAmount.rot, prior[x.guideObject]),
                    "local_rotation_error_deg", Quaternion.Angle(baseline[x.guideObject], x.guideObject.transformTarget.localRotation))).ToArray();
                float endError = priorEnds.Count == 0 ? 0 : priorEnds.Max(x => Vector3.Distance(x.Key.position, x.Value));
                restoreTiming.Add(Row("stage", "comparison", "controls", differences, "max_watched_world_drift_u", endError));
                restored = endError <= 0.002f && differences.All(x => (float)x["local_rotation_error_deg"] <= 0.5f &&
                    (float)x["input_error"] < 0.001f);
                if (phase == "P0")
                {
                    restoredId = id + "_restored";
                    Frame(restoredId);
                }
            }
            bool inputOk = commands.All(x => (string)x["status"] == "written" && (float)x["input_error_deg_components"] < 0.001f);
            bool targetOk = inputOk && commands.All(x => (float)x["target_rotation_error_deg"] <= 0.5f);
            operations.Add(Row("operation_id", id, "capture_session", session, "mode", "FK", "priority", phase,
                "semantic", names, "before_snapshot", beforeId, "result_snapshot", id, "restore_snapshot", restoredId,
                "commands", commands, "result_timeline", timing, "restore_timeline", restoreTiming,
                "input_success", inputOk, "target_success", targetOk, "effector_success", null, "restore_success", restored,
                "status", targetOk ? "observed" : "observed_control_failure", "reason", targetOk ? null : "Missing control, gate or rotational discrepancy."));
        }

        private void ObserveFk(List<object> output, string stage, OCIChar.BoneInfo[] controls)
        {
            var row = Modes();
            row["stage"] = stage;
            row["controls"] = controls.Select(x => Row("guide_key", x.guideObject.dicKey,
                "input", XYZ(x.guideObject.changeAmount.rot),
                "local_rotation_xyzw", XYZW(x.guideObject.transformTarget.localRotation),
                "world_position", XYZ(x.guideObject.transformTarget.position))).ToArray();
            output.Add(row);
        }

        private Dictionary<string, object> IkObservation(OCIChar.IKInfo ik, Vector3 world, Quaternion rotation, bool rotate)
        {
            var g = ik.guideObject;
            return Row("controller_id", inventory[g.dicKey]["id"], "stable_path", inventory[g.dicKey]["bone_id"],
                "guide", FullGuide(g), "solver", Pose(ik.targetObject), "effector", Pose(ik.boneObject),
                "target_position_error_u", Vector3.Distance(world, g.transformTarget.position),
                "solver_position_error_u", Vector3.Distance(world, ik.targetObject.position),
                "effector_position_error_u", Vector3.Distance(world, ik.boneObject.position),
                "target_rotation_error_deg", rotate ? (float?)Quaternion.Angle(rotation, g.transformTarget.rotation) : null,
                "solver_rotation_error_deg", rotate ? (float?)Quaternion.Angle(rotation, ik.targetObject.rotation) : null,
                "effector_rotation_error_deg", rotate ? (float?)Quaternion.Angle(rotation, ik.boneObject.rotation) : null);
        }

        private IEnumerable<object> IkTrial(string id, OCIChar.IKInfo[] targets, Vector3[] offsets, bool rotate)
        {
            targets = targets.Where(x => x != null && x.guideObject && x.guideObject.transformTarget &&
                x.targetObject && x.boneObject).ToArray();
            if (targets.Length == 0) yield break;
            yield return new WaitForEndOfFrame();
            Frame(id + "_before");
            var guide = targets.Select(x => x.guideObject).ToArray();
            var beforePos = guide.Select(x => x.changeAmount.pos).ToArray();
            var beforeRot = guide.Select(x => x.changeAmount.rot).ToArray();
            var beforeEnd = targets.Select(x => x.boneObject.position).ToArray();
            var beforeEndRot = targets.Select(x => x.boneObject.rotation).ToArray();
            var desired = guide.Select((x, i) => x.transformTarget.position + offsets[i]).ToArray();
            var requested = guide.Select((x, i) => InputForWorldPoint(x, desired[i])).ToArray();
            var desiredRot = guide.Select(x => Quaternion.AngleAxis(6, Vector3.up) * x.transformTarget.rotation).ToArray();
            var rawRot = guide.Select((x, i) => InputParent(x) ?
                (Quaternion.Inverse(InputParent(x).rotation) * desiredRot[i]).eulerAngles : desiredRot[i].eulerAngles).ToArray();
            var timeline = new List<object>();
            var restoration = new List<object>();
            var commands = new List<Dictionary<string, object>>();
            for (int i = 0; i < guide.Length; i++)
            {
                var g = guide[i];
                var item = targets[i];
                int mask = (int)item.boneGroup;
                bool gate = OwnsCopy() && c.oiCharInfo.enableIK && c.finalIK.enabled &&
                    c.oiCharInfo.activeIK.Select((x, slot) => x && (mask & (1 << slot)) != 0).Any(x => x);
                bool accepted = gate && g.enablePos && offsets[i].magnitude <= 0.06f &&
                    new[] { requested[i].x, requested[i].y, requested[i].z }.All(x => !float.IsNaN(x) && !float.IsInfinity(x));
                bool rotateNow = accepted && rotate && g.enableRot;
                var row = Row("controller_id", inventory[g.dicKey]["id"], "stable_path", inventory[g.dicKey]["bone_id"],
                    "expected_before_pos", XYZ(beforePos[i]), "expected_before_rot", XYZ(beforeRot[i]),
                    "requested_raw_value", XYZ(requested[i]), "desired_world_raw", XYZ(desired[i]),
                    "desired_world_rotation_xyzw", rotate ? XYZW(desiredRot[i]) : null,
                    "requested_raw_rotation", rotate ? XYZ(rawRot[i]) : null,
                    "effective_input_parent", Pose(InputParent(g)), "position_write", accepted, "rotation_write", rotateNow);
                if (accepted) g.changeAmount.pos = requested[i];
                if (rotateNow) g.changeAmount.rot = rawRot[i];
                row["readback_raw_value"] = XYZ(g.changeAmount.pos);
                row["readback_raw_rotation"] = XYZ(g.changeAmount.rot);
                row["input_success"] = accepted && Vector3.Distance(g.changeAmount.pos, requested[i]) < 0.0001f &&
                    (!rotate || (rotateNow && Quaternion.Angle(Quaternion.Euler(g.changeAmount.rot), Quaternion.Euler(rawRot[i])) <= 0.5f));
                commands.Add(row);
            }
            Action<List<object>, string> record = (list, stage) => {
                var row = Modes();
                row["stage"] = stage;
                row["targets"] = targets.Select((x, i) => IkObservation(x, desired[i], desiredRot[i], rotate)).ToArray();
                list.Add(row);
            };
            record(timeline, "immediate");
            yield return new WaitForEndOfFrame();
            record(timeline, "end_of_frame");
            foreach (int wait in new[] {15, 30, 45})
            {
                foreach (object step in Wait(wait)) yield return step;
                yield return new WaitForEndOfFrame();
                record(timeline, "after_wait");
            }
            Frame(id);
            Project(id);
            var final = targets.Select((x, i) => IkObservation(x, desired[i], desiredRot[i], rotate)).ToArray();
            for (int i = 0; i < guide.Length; i++)
            {
                guide[i].changeAmount.pos = beforePos[i];
                guide[i].changeAmount.rot = beforeRot[i];
            }
            record(restoration, "restore_immediate");
            yield return new WaitForEndOfFrame();
            record(restoration, "restore_end_of_frame");
            foreach (int wait in new[] {15, 30, 45})
            {
                foreach (object step in Wait(wait)) yield return step;
                yield return new WaitForEndOfFrame();
                record(restoration, "restore_after_wait");
            }
            Frame(id + "_restored");
            var restoreStats = targets.Select((x, i) => Row("guide_key", x.guideObject.dicKey,
                "effector_drift_u", Vector3.Distance(beforeEnd[i], x.boneObject.position),
                "effector_rotation_drift_deg", Quaternion.Angle(beforeEndRot[i], x.boneObject.rotation),
                "position_readback_error", Vector3.Distance(beforePos[i], guide[i].changeAmount.pos),
                "rotation_readback_error_deg", Vector3.Distance(beforeRot[i], guide[i].changeAmount.rot))).ToArray();
            bool inputOk = commands.All(x => (bool)x["input_success"]);
            bool targetOk = final.All(x => (float)x["target_position_error_u"] <= 0.002f &&
                (float)x["solver_position_error_u"] <= 0.002f && (!rotate ||
                ((float)x["target_rotation_error_deg"] <= 0.5f && (float)x["solver_rotation_error_deg"] <= 0.5f)));
            bool endOk = final.All(x => (float)x["effector_position_error_u"] <= 0.002f &&
                (!rotate || (float)x["effector_rotation_error_deg"] <= 0.5f));
            bool restoreOk = restoreStats.All(x => (float)x["effector_drift_u"] <= 0.002f &&
                (float)x["effector_rotation_drift_deg"] <= 0.5f && (float)x["position_readback_error"] < 0.0001f &&
                (float)x["rotation_readback_error_deg"] < 0.001f);
            operations.Add(Row("operation_id", id, "capture_session", session, "mode", "IK", "priority", "P0",
                "semantic", targets.Select(x => x.boneObject.name).ToArray(),
                "before_snapshot", id + "_before", "result_snapshot", id, "restore_snapshot", id + "_restored",
                "commands", commands, "result_timeline", timeline, "restore_timeline", restoration,
                "final_targets", final, "restore_comparison", restoreStats, "input_success", inputOk,
                "target_success", targetOk, "effector_success", endOk, "restore_success", restoreOk,
                "status", "observed", "reason", !endOk ? "observed residual" : null));
        }

        private void Project(string id)
        {
            var camera = Camera.main;
            if (!camera) return;
            var bones = Limbs.Where(fk.ContainsKey).Select(name => {
                var world = fk[name].guideObject.transformTarget.position;
                return Row("native_bone_name", name, "world_position", XYZ(world),
                    "viewport_xy_depth", XYZ(camera.WorldToViewportPoint(world)),
                    "pixel_xy_depth", XYZ(camera.WorldToScreenPoint(world)));
            }).ToArray();
            projections.Add(Row("snapshot_id", id, "frame_index", Time.frameCount,
                "camera_pose", Pose(camera.transform), "world_to_camera", KkaiReadOnlyCapture.Matrix(camera.worldToCameraMatrix),
                "projection", KkaiReadOnlyCapture.Matrix(camera.projectionMatrix),
                "pixel_rect", new[] {camera.pixelRect.x, camera.pixelRect.y, camera.pixelRect.width, camera.pixelRect.height},
                "orthographic", camera.orthographic, "fov_deg", camera.fieldOfView, "near_u", camera.nearClipPlane,
                "far_u", camera.farClipPlane, "bones", bones));
        }

        private void Anatomical(string id)
        {
            var lookup = c.charInfo.objTop.GetComponentsInChildren<Transform>(true)
                .GroupBy(t => t.name).Where(g => g.Count() == 1).ToDictionary(g => g.Key, g => g.Single());
            foreach (string side in new[] {"R", "L"})
            {
                string[] names = new[] {"arm00", "forearm01", "hand", "thigh00", "leg01", "leg03", "foot",
                    "index01", "index02", "index03", "middle01", "middle03", "ring01", "ring03",
                    "little01", "little03", "thumb01", "thumb03"}
                    .Select(n => "cf_j_" + n + "_" + side).ToArray();
                var points = names.Where(lookup.ContainsKey).Select(n => Row("native_bone_name", n,
                    "world_position", XYZ(lookup[n].position), "local_position", XYZ(lookup[n].localPosition),
                    "world_matrix", KkaiReadOnlyCapture.Matrix(lookup[n].localToWorldMatrix))).ToArray();
                Func<string, string, string, float?> angle = (a, b, d) => {
                    string[] chain = new[] {a, b, d}.Select(x => "cf_j_" + x + "_" + side).ToArray();
                    if (!chain.All(lookup.ContainsKey)) return null;
                    var joint = lookup[chain[1]].position;
                    return Vector3.Angle(lookup[chain[0]].position - joint, lookup[chain[2]].position - joint);
                };
                anatomy.Add(Row("snapshot_id", id, "frame_index", Time.frameCount,
                    "side", side, "points", points, "elbow_included_angle_deg", angle("arm00", "forearm01", "hand"),
                    "knee_included_angle_deg", angle("thigh00", "leg01", "leg03"),
                    "palm_surface_point", null, "signed_palm_normal", null));
            }
        }

        private IEnumerable<object> Probes()
        {
            var parent = new GameObject("KKAI master geometry probe");
            try
            {
                parent.transform.position = new Vector3(895, 895, 895);
                var child = new GameObject("KKAI master capsule");
                child.transform.SetParent(parent.transform, false);
                var cap = child.AddComponent<CapsuleCollider>();
                var dynamicCollider = child.AddComponent<DynamicBoneCollider>();
                var rows = new List<object>();
                Vector3[] scales = {Vector3.one, new Vector3(2, 3, 4), new Vector3(2, 3, 4), new Vector3(-2, 3, 4), Vector3.one};
                for (int axis = 0; axis <= 2; axis += 2)
                for (int i = 0; i < scales.Length; i++)
                {
                    parent.transform.localScale = scales[i];
                    parent.transform.localRotation = i == 2 ? Quaternion.Euler(12, 27, 13) : Quaternion.identity;
                    child.transform.localRotation = i == 2 ? Quaternion.Euler(29, -19, 21) : Quaternion.identity;
                    cap.direction = axis;
                    cap.radius = i == 4 ? 0.16f : 0.1f;
                    cap.height = i == 4 ? 0.07f : 0.4f;
                    dynamicCollider.m_Direction = (DynamicBoneCollider.Direction)axis;
                    dynamicCollider.m_Radius = cap.radius;
                    dynamicCollider.m_Height = cap.height;
                    yield return new WaitForFixedUpdate();
                    yield return new WaitForEndOfFrame();
                    var origin = child.transform.position;
                    var hits = new List<object>();
                    for (int j = 0; j < 3; j++)
                    {
                        Vector3 direction = Vector3.zero;
                        direction[j] = 1;
                        RaycastHit hit;
                        bool found = cap.Raycast(new Ray(origin + direction * 5, -direction), out hit, 5);
                        hits.Add(Row("world_ray_axis", j, "hit", found,
                            "half_extent_u", found ? (float?)(5 - hit.distance) : null,
                            "normal_world", found ? XYZ(hit.normal) : null));
                    }
                    var inside = origin + new Vector3(0.6f, 1.2f, 0.3f);
                    var outside = origin + new Vector3(0.012f, 0.008f, 0.015f);
                    var insideBefore = inside;
                    var outsideBefore = outside;
                    dynamicCollider.m_Bound = DynamicBoneCollider.Bound.Inside;
                    dynamicCollider.Collide(ref inside, 0);
                    dynamicCollider.m_Bound = DynamicBoneCollider.Bound.Outside;
                    dynamicCollider.Collide(ref outside, 0);
                    rows.Add(Row("axis_raw", axis, "case", i, "parent", Pose(parent.transform), "host", Pose(child.transform),
                        "commanded_radius", i == 4 ? 0.16f : 0.1f, "commanded_height", i == 4 ? 0.07f : 0.4f,
                        "height_readback", cap.height, "radius_readback", cap.radius, "center_local", XYZ(cap.center),
                        "world_bounds_size", XYZ(cap.bounds.size), "ray_hits", hits.ToArray(), "lossy_scale", XYZ(child.transform.lossyScale),
                        "dynamic_inside_start_world", XYZ(insideBefore), "dynamic_inside_final_world", XYZ(inside),
                        "dynamic_outside_start_world", XYZ(outsideBefore), "dynamic_outside_final_world", XYZ(outside)));
                }
                Save("evidence/geometry_probe.json", Row("units", "native Unity U", "rows", rows));
            }
            finally { UnityEngine.Object.Destroy(parent); }
            yield return null;
            Save("evidence/geometry_cleanup.json", Row("probe_destroyed", !parent));
        }

        private Vector3[] Draw(int n)
        {
            var values = new Vector3[n];
            for (int i = 0; i < n; i++)
                values[i] = new Vector3(random.Next(-13, 14), random.Next(-13, 14), random.Next(-18, 19));
            return values;
        }

        internal IEnumerable<object> Run()
        {
            yield return new WaitForEndOfFrame();
            Frame("master_baseline");
            Project("master_baseline");
            Anatomical("master_baseline");
            Checkpoint("initial");
            try
            {
                ResetCopy();
                string witness = Limbs.First(fk.ContainsKey);
                var g = fk[witness].guideObject;
                Vector3 baseline = g.changeAmount.rot;
                var tests = new List<object> {
                    Row("test", "disabled_mode", "result", Reject(session, g, witness, baseline, baseline))
                };
                Mode(true, false, 0);
                tests.Add(Row("test", "stale_session", "result", Reject("invalid", g, witness, baseline, baseline)));
                tests.Add(Row("test", "wrong_identifier", "result", Reject(session, g, "missing", baseline, baseline)));
                tests.Add(Row("test", "previous_value", "result", Reject(session, g, witness, baseline + Vector3.one, baseline)));
                tests.Add(Row("test", "non_finite", "result", Reject(session, g, witness, baseline, Vector3.one * float.NaN)));
                tests.Add(Row("test", "outside_envelope", "result", Reject(session, g, witness, baseline, baseline + Vector3.one * 500)));
                Save("evidence/rejection.json", Row("tests", tests, "observed_pre", XYZ(baseline),
                    "observed_post", XYZ(g.changeAmount.rot), "readback_unchanged", baseline == g.changeAmount.rot));
                foreach (object step in Wait(20)) yield return step;
                for (int index = 0; index < Main.Length; index++)
                {
                    string bone = Main[index];
                    foreach (int sign in new[] {-1, 1})
                        foreach (object step in FkTrial("p0_fk_" + bone + (sign < 0 ? "_neg" : "_pos"),
                            new[] {bone}, new[] {Vector3.right * (sign * 9)}, "P0", true)) yield return step;
                }
                var arm = Limbs.Take(3).ToArray();
                var offsets = new[] {new Vector3(9,-12,13), new Vector3(-8,10,21), new Vector3(8,11,-15)};
                foreach (object step in FkTrial("p0_fk_positive_chain", arm, offsets, "P0", false)) yield return step;
                foreach (object step in FkTrial("p0_fk_repeat_chain", arm, offsets, "P0", false)) yield return step;
                foreach (object step in FkTrial("p0_fk_alternate_initial", arm,
                    new[] {new Vector3(4,6,24), new Vector3(8,-4,17), new Vector3(8,-9,10)}, "P0", true)) yield return step;
                Checkpoint("P0_fk");

                var ik = c.listIKTarget.Where(x => x != null && x.guideObject && x.guideObject.transformTarget &&
                    x.targetObject && x.boneObject).ToArray();
                int allIk = (1 << c.oiCharInfo.activeIK.Length) - 1;
                var use = ik.Where(x => new[] {"cf_j_hand_L","cf_j_hand_R","cf_j_leg03_L","cf_j_leg03_R"}.Contains(x.boneObject.name)).ToArray();
                Vector3[] perturb = use.Select((x,i) => new Vector3(i%2 == 0 ? 0.008f : -0.008f, 0.012f, 0.007f)).ToArray();
                for (int i = 0; i < 6 && use.Length > 0; i++)
                {
                    ResetCopy();
                    if (i == 3) c.guideObject.changeAmount.rot = inputs[c.guideObject][1] + Vector3.up * 31;
                    Mode(i >= 4, true, allIk, i == 5);
                    foreach (object step in Wait(25)) yield return step;
                    var goals = i == 0 ? use.Take(2).ToArray() : use;
                    var add = i == 2 ? goals.Select(x => Vector3.zero).ToArray() : perturb;
                    foreach (object step in IkTrial("p0_ik_" + i, goals, add, i == 1 || i == 3 || i >= 4)) yield return step;
                    Checkpoint("P0_progress");
                }
                foreach (var auxiliary in ik.Except(use).Take(5))
                {
                    ResetCopy();
                    Mode(false, true, allIk);
                    foreach (object step in Wait(20)) yield return step;
                    foreach (object step in IkTrial("p0_ik_aux_" + auxiliary.guideObject.dicKey,
                        new[] {auxiliary}, new[] {new Vector3(0.006f,0.008f,0.005f)}, false)) yield return step;
                }
                Checkpoint("P0");
                ResetCopy();
                Mode(true, false, 0);
                foreach (object step in Wait(20)) yield return step;
                foreach (string side in new[] {"R","L"})
                {
                    foreach (int sign in new[] {-1,1})
                    foreach (int axis in Enumerable.Range(0, 3))
                    {
                        var delta = Vector3.zero;
                        delta[axis] = 10 * sign;
                        string name = "cf_j_forearm01_" + side;
                        string id = "p1_elbow_" + side + "_" + axis + "_" + (sign > 0 ? "pos" : "neg");
                        foreach (object step in FkTrial(id, new[] {name}, new[] {delta}, "P1", true)) yield return step;
                    }
                    foreach (int sign in new[] {-1,1})
                    {
                        var names = new[] {"cf_j_hand_" + side,"cf_j_index01_" + side,"cf_j_thumb01_" + side};
                        var angles = new[] {new Vector3(0,sign * 14,0),Vector3.right * sign * 12,Vector3.right * sign * 10};
                        string id = "p1_hand_" + side + (sign > 0 ? "_pos" : "_neg");
                        foreach (object step in FkTrial(id, names, angles, "P1", true)) yield return step;
                        Anatomical(id);
                    }
                }
                for (int i = 0; i < 4; i++)
                {
                    var root = c.guideObject.changeAmount;
                    root.scale = Vector3.Scale(inputs[c.guideObject][2], i < 2 ? Vector3.one * (1 + i * 0.12f) : new Vector3(1.13f,0.91f,1.04f));
                    root.rot = inputs[c.guideObject][1] + Vector3.up * (i * 13);
                    string id = "p1_scale_" + i;
                    foreach (object step in FkTrial(id, arm, offsets, "P1", true)) yield return step;
                    Anatomical(id);
                    Project(id);
                }
                foreach (object step in Probes()) yield return step;
                Checkpoint("P1");
                ResetCopy();
                Mode(true, false, 0);
                foreach (object step in Wait(30)) yield return step;
                yield return new WaitForEndOfFrame();
                Frame("p2_baseline");
                foreach (object step in Dataset()) yield return step;
                Checkpoint("P2");

                ResetCopy();
                yield return new WaitForEndOfFrame();
                Frame("p3_scene");
                Project("p3_scene");
                var studio = Studio.Studio.Instance;
                Save("evidence/scene_capabilities.json", Row("snapshot_id", "p3_scene",
                    "scene_version", studio.sceneInfo.version.ToString(),
                    "objects", studio.dicObjectCtrl.Select(x => Row("runtime_key", x.Key, "type", x.Value.GetType().FullName,
                        "has_parent", x.Value.parentInfo != null,
                        "scope", ReferenceEquals(x.Value,c) ? "temporary_copy" : "pre_existing",
                        "root", Pose(x.Value.guideObject ? x.Value.guideObject.transformTarget : null))).ToArray(),
                    "pose_and_animation_interfaces", new[] {typeof(OCIChar), typeof(OICharInfo), typeof(Studio.Studio)}
                        .Select(t => Row("type", t.FullName, "methods", t.GetMethods().Select(m => m.ToString())
                            .Where(n => new[] {"Pose","Anime","Animation","Save","Load","Parent","Camera","Map"}
                                .Any(term => n.IndexOf(term, StringComparison.OrdinalIgnoreCase) >= 0)).Distinct().OrderBy(n => n).ToArray())).ToArray()));
                Checkpoint("P3");
            }
            finally
            {
                if (OwnsCopy()) ResetCopy();
                if (manifest != null) Checkpoint("final");
            }
        }

        private IEnumerable<object> Dataset()
        {
            var root = c.guideObject.changeAmount;
            var reference = inputs[c.guideObject];
            var whole = Limbs.Concat(Main.Take(8)).Distinct().Where(fk.ContainsKey).ToArray();
            for (int family = 0; family < 100; family++)
            {
                int category = family % 5;
                string[] names = category == 0 ? Limbs.Skip((family / 5 % 4) * 3).Take(3).ToArray() :
                    category == 1 ? whole : category == 2 ? whole :
                    category == 3 ? new[] {"cf_j_hand_R","cf_j_hand_L","cf_j_index01_R","cf_j_index01_L","cf_j_thumb01_R","cf_j_thumb01_L"} :
                    whole;
                names = names.Where(fk.ContainsKey).Distinct().ToArray();
                if (names.Length == 0) continue;
                var offsets = Draw(names.Length);
                string familyId = "family_" + family.ToString("D3");
                string first = null;
                for (int j = 0; j < 2; j++)
                {
                    if (j == 0)
                    {
                        foreach (var item in fk.Values) item.guideObject.changeAmount.rot = inputs[item.guideObject][1];
                        root.pos = reference[0];
                        root.rot = reference[1];
                        root.scale = reference[2];
                        foreach (object step in Wait(5)) yield return step;
                    }
                    var actual = (Vector3[])offsets.Clone();
                    if (j == 1 && category == 2)
                    {
                        root.pos = reference[0] + new Vector3(0.12f,0,-0.08f);
                        root.rot = reference[1] + Vector3.up * (family % 3 == 0 ? -34 : 29);
                    }
                    else if (j == 1 && category == 4)
                        root.scale = Vector3.Scale(reference[2], new Vector3(1.08f,0.94f,1.04f));
                    else if (j == 1)
                        actual[(family / 5) % names.Length] += new Vector3(5,-5,7);
                    string id = "p2_" + family.ToString("D3") + "_" + j;
                    foreach (object step in FkTrial(id, names, actual, "P2", false)) yield return step;
                    var last = (Dictionary<string,object>)operations.Last();
                    string baseline = j == 0 ? "p2_baseline" : first;
                    last["before_snapshot"] = baseline;
                    last["root_input"] = FullGuide(c.guideObject);
                    string[] tags = {"single_chain_fk","whole_body_fk","root_frame","hand_and_fingers","root_scale"};
                    bool ok = (bool)last["target_success"];
                    samples.Add(Row("sample_id", id, "capture_session", session, "character_id", manifest["character_id"],
                        "model_variant_id", category == 4 && j == 1 ? "root_nonuniform" : "base",
                        "pose_family_id", familyId, "operation_id", id, "baseline_id", baseline,
                        "final_snapshot", id, "condition_tags", new[] {tags[category]},
                        "valid_for_tasks", ok ? new[] {"observed_pose", "fk_absolute_control"} : new[] {"observed_pose"},
                        "status", ok ? "observed" : "observed_control_failure", "reason", last["reason"]));
                    if (j == 0) first = id;
                    else pairs.Add(Row("pair_id", familyId, "capture_session", session, "pose_family_id", familyId,
                        "before_sample_id", first, "after_sample_id", id, "operation_id", id,
                        "change_type", tags[category], "restore_success", null));
                }
                if ((family + 1) % 15 == 0 || family == 99) Checkpoint("P2_" + samples.Count);
            }
        }
    }
}
