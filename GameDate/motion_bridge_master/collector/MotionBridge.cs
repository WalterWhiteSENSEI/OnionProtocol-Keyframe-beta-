using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using BepInEx.Bootstrap;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    private static Dictionary<string, object> M(params object[] fields) { return KkaiReadOnlyCapture.Record(fields); }
    private static string HexHash(string file)
    {
        using (var algorithm = SHA256.Create())
        using (var input = File.OpenRead(file))
            return BitConverter.ToString(algorithm.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
    }

    public static IEnumerator RunMotionBridge(string root)
    {
        if (running) throw new InvalidOperationException("Another experiment is running.");
        var studio = Studio.Studio.Instance;
        var source = SelectedCharacter();
        if (studio.dicObjectCtrl.Values.Any(item => ReferenceEquals(item.parentInfo, source)))
            throw new InvalidOperationException("Select a character without attached Studio objects.");
        var oldKeys = new HashSet<int>(studio.dicObjectCtrl.Keys);
        var sourceBefore = Observe(source, "source", "motion_before");
        var sourceVisibility = source.treeNodeObject.visible;
        var plugins = Chainloader.PluginInfos.Values.Select(plugin => M("guid", plugin.Metadata.GUID,
            "name", plugin.Metadata.Name, "version", plugin.Metadata.Version.ToString(), "path", plugin.Location,
            "instantiated", plugin.Instance != null)).ToArray();
        NextWrite(Path.Combine(root, "inventory/runtime.json"), M("unity", Application.unityVersion,
            "studio", Application.version, "process_id", System.Diagnostics.Process.GetCurrentProcess().Id, "plugins", plugins));
        MotionTrial.RequireTimelinePaused();
        running = true;
        OCIChar copy = null;
        Exception failure = null;
        string session = Guid.NewGuid().ToString("N");
        try
        {
            studio.Duplicate();
            var added = studio.dicObjectCtrl.Where(x => !oldKeys.Contains(x.Key)).ToArray();
            if (added.Length != 1 || !(added[0].Value is OCIChar))
                throw new InvalidOperationException("Duplicate did not produce exactly one temporary character.");
            copy = (OCIChar)added[0].Value;
            source.treeNodeObject.visible = false;
            studio.treeNodeCtrl.SelectSingle(copy.treeNodeObject, true);
            foreach (var step in Wait(65)) yield return step;
            using (var job = new MotionTrial(root, session, copy).Run().GetEnumerator())
            {
                while (true)
                {
                    bool more;
                    try { more = job.MoveNext(); }
                    catch (Exception error) { failure = error; break; }
                    if (!more) break;
                    yield return job.Current;
                }
            }
        }
        finally
        {
            try
            {
                if (copy != null && copy.treeNodeObject && !oldKeys.Contains(copy.objectInfo.dicKey))
                    Studio.Studio.DeleteNode(copy.treeNodeObject);
                source.treeNodeObject.visible = sourceVisibility;
                studio.treeNodeCtrl.SelectSingle(source.treeNodeObject, true);
            }
            finally
            {
                running = false;
                NextWrite(Path.Combine(root, "execution/cleanup.json"), M("session", session,
                    "object_keys_restored", oldKeys.SetEquals(studio.dicObjectCtrl.Keys),
                    "test_copy_removed", copy != null && !studio.dicObjectCtrl.Values.Contains(copy),
                    "original_visibility_restored", source.treeNodeObject.visible == sourceVisibility,
                    "original_selection_restored", ReferenceEquals(source, SelectedCharacter()),
                    "source_before", sourceBefore, "source_after", Observe(source, "source", "motion_after"),
                    "error", failure == null ? null : failure.ToString()));
            }
        }
    }

    private sealed class MotionTrial
    {
        private readonly string root, session, capture, directory, execution;
        private readonly OCIChar c;
        private Dictionary<string, object> rawManifest;
        private Dictionary<string, object>[] baseline;
        private readonly List<object> snapshots = new List<object>();
        private readonly List<object> commands = new List<object>();
        private readonly Dictionary<int, OCIChar.BoneInfo> fk;
        private readonly Dictionary<GuideObject, Vector3> fkInputs;
        private readonly List<string> verified = new List<string>();
        private Transform[] tracked;
        private string[] trackedIds;
        private string character;
        private static readonly CultureInfo Culture = CultureInfo.InvariantCulture;

        internal MotionTrial(string root, string id, OCIChar target)
        {
            this.root = root;
            session = id;
            c = target;
            capture = Path.Combine(root, "capture");
            directory = Path.Combine(capture, "sessions/" + session);
            execution = Path.Combine(root, "execution");
            Directory.CreateDirectory(Path.Combine(directory, "snapshots"));
            Directory.CreateDirectory(Path.Combine(capture, "dataset"));
            Directory.CreateDirectory(Path.Combine(execution, "snapshots"));
            fk = c.listBones.Where(x => x != null && x.guideObject && x.guideObject.transformTarget)
                .ToDictionary(x => x.guideObject.dicKey);
            fkInputs = fk.Values.ToDictionary(x => x.guideObject, x => x.guideObject.changeAmount.rot);
        }

        private string PathFor(string rel) { return Path.Combine(directory, rel); }
        private bool Owned()
        {
            ObjectCtrlInfo actual;
            return Studio.Studio.Instance.dicObjectCtrl.TryGetValue(c.objectInfo.dicKey, out actual) && ReferenceEquals(c, actual);
        }
        private bool PureFk()
        {
            return Owned() && c.oiCharInfo.enableFK && c.fkCtrl.enabled && !c.oiCharInfo.enableIK && !c.finalIK.enabled;
        }
        private bool Gate(OCIChar.BoneInfo b)
        {
            return PureFk() && b.active && b.guideObject.enableRot &&
                FKCtrl.parts.Select((part, i) => (part & b.boneGroup) != 0 && c.oiCharInfo.activeFK[i]).Any(x => x);
        }
        private static bool Finite(Vector3 v)
        {
            return new[] { v.x, v.y, v.z }.All(x => !float.IsNaN(x) && !float.IsInfinity(x));
        }
        private Dictionary<string, object>[] Raw()
        {
            Dictionary<string, object>[] result = null;
            new KkaiReadOnlyCapture.Session(c).Export(null, rows => result = rows);
            var modes = (Dictionary<string, object>)result[2]["kinematic_modes"];
            foreach (var key in modes.Keys.ToArray())
                if (modes[key] is bool[]) modes[key] = ((bool[])modes[key]).Clone();
            return result;
        }
        private void SaveFrame(Dictionary<string, object>[] raw, string name, bool data)
        {
            var frame = raw[2];
            frame["snapshot_id"] = name;
            frame["capture_stage"] = "unity_end_of_frame";
            frame["root_guide"] = FullGuide(c.guideObject);
            frame["unity_time_seconds"] = Time.time;
            frame["unity_unscaled_time_seconds"] = Time.unscaledTime;
            string relative = "snapshots/" + name + ".json";
            NextWrite(data ? PathFor(relative) : Path.Combine(execution, relative), frame);
            if (data) snapshots.Add(M("snapshot_id", name, "file", relative));
        }
        private static Dictionary<string, object>[] Rows(Dictionary<string, object> data, string field)
        {
            return (Dictionary<string, object>[])data[field];
        }
        private static float Number(string value)
        {
            float number = float.Parse(value, NumberStyles.Float, Culture);
            if (float.IsNaN(number) || float.IsInfinity(number)) throw new IOException("Nonfinite input");
            return number;
        }
        private static Vector3 XYZFields(string[] parts, int index)
        {
            return new Vector3(Number(parts[index]), Number(parts[index + 1]), Number(parts[index + 2]));
        }
        private void Checkpoint()
        {
            rawManifest["frames"] = snapshots;
            NextWrite(PathFor("manifest.json"), rawManifest);
            NextWrite(PathFor("operations.json"), M("schema", "kkai.control_bridge.observations.v1",
                "capture_session", session, "operations", commands));
            NextWrite(PathFor("calibration.json"), M("verified_fk_control_paths", verified.ToArray()));
            foreach (string file in new[] {"samples.jsonl", "pose_pairs.jsonl"})
                File.WriteAllText(Path.Combine(capture, "dataset/" + file), "", new UTF8Encoding(false));
            var files = Directory.GetFiles(directory, "*.json", SearchOption.AllDirectories)
                .Concat(Directory.GetFiles(Path.Combine(capture, "dataset"), "*.jsonl")).OrderBy(x => x);
            var tmp = Path.Combine(capture, "manifest.pending");
            NextWrite(tmp, M("schema", "kkai.master_capture.v1",
                "session", session, "anonymous_character", character,
                "files", files.Select(f => M("path", f.Substring(capture.Length + 1).Replace('\\', '/'),
                    "bytes", checked((int)new FileInfo(f).Length), "sha256", HexHash(f))).ToArray()));
            File.Move(tmp, Path.Combine(capture, "manifest.json"));
        }

        internal IEnumerable<object> Run()
        {
            if (!Owned()) throw new InvalidOperationException("Temporary character identity changed.");
            c.ActiveKinematicMode(OICharInfo.KinematicMode.IK, false, false);
            var secondary = OIBoneInfo.BoneGroup.Skirt | OIBoneInfo.BoneGroup.Hair | OIBoneInfo.BoneGroup.Breast;
            for (int i = 0; i < c.oiCharInfo.activeFK.Length; i++)
                c.oiCharInfo.activeFK[i] = (FKCtrl.parts[i] & secondary) == 0;
            c.ActiveKinematicMode(OICharInfo.KinematicMode.FK, true, false);
            foreach (var x in Wait(45)) yield return x;
            yield return new WaitForEndOfFrame();
            if (!PureFk()) throw new InvalidOperationException("The required pure FK mode could not be established.");
            var map = Raw();
            var controls = Rows(map[2], "controllers").Where(x => ((string)x["id"]).StartsWith("fk:"))
                .ToDictionary(x => (int)x["studio_guide_key"]);
            var startPositions = fk.Values.ToDictionary(b => b.guideObject, b => b.guideObject.transformTarget.localRotation);
            foreach (var entry in fk.OrderBy(x => x.Key))
            {
                var b = entry.Value;
                var g = b.guideObject;
                var row = controls[entry.Key];
                var name = g.transformTarget.name;
                if (!name.StartsWith("cf_j_", StringComparison.Ordinal) || (b.boneGroup & secondary) != 0) continue;
                var id = "fk_response_" + entry.Key;
                var samples = new List<object>();
                bool response = Gate(b) && (bool?)row["enabled"] == true;
                if (response)
                {
                    foreach (int sign in new[] {-1,1})
                    {
                        if (!Gate(b)) throw new InvalidOperationException("FK gate changed during calibration.");
                        var target = fkInputs[g] + new Vector3(4,2,3) * sign;
                        g.changeAmount.rot = target;
                        foreach (var x in Wait(3)) yield return x;
                        yield return new WaitForEndOfFrame();
                        var observed = g.transformTarget.localRotation;
                        float err = Quaternion.Angle(Quaternion.Euler(target), observed);
                        float changed = Quaternion.Angle(startPositions[g], observed);
                        samples.Add(M("sign", sign, "frame_index", Time.frameCount, "requested_raw_deg", XYZ(target),
                            "readback_raw_deg", XYZ(g.changeAmount.rot), "actual_local_xyzw", XYZW(observed),
                            "rotation_error_deg", err, "changed_from_baseline_deg", changed));
                        response &= err <= .5f && changed >= 1f && Vector3.Distance(target, g.changeAmount.rot) < .001f;
                    }
                    g.changeAmount.rot = fkInputs[g];
                    foreach (var x in Wait(3)) yield return x;
                    yield return new WaitForEndOfFrame();
                    response &= Quaternion.Angle(g.transformTarget.localRotation, startPositions[g]) <= .5f;
                }
                if (response) verified.Add((string)row["bone_id"]);
                commands.Add(M("operation_id", id, "capture_session", session, "mode", "FK", "priority", "P1",
                    "name", name, "controller_id", row["id"], "stable_path", row["bone_id"],
                    "baseline_raw_deg", XYZ(fkInputs[g]), "baseline_local_xyzw", XYZW(startPositions[g]), "samples", samples,
                    "target_success", response, "reason", response ? null : "Gate closed, missing rotation response, or restore mismatch"));
            }

            using (var probes = TimelineWitness().GetEnumerator())
            {
                while (true)
                {
                    bool more;
                    try { more = probes.MoveNext(); }
                    catch (Exception error)
                    {
                        NextWrite(Path.Combine(execution, "timeline_delegate_witness.json"),
                            M("session", session, "status", "failed", "reason", error.ToString()));
                        break;
                    }
                    if (!more) break;
                    yield return probes.Current;
                }
            }
            foreach (var x in Wait(30)) yield return x;
            yield return new WaitForEndOfFrame();
            baseline = Raw();
            rawManifest = baseline[3];
            rawManifest["capture_session"] = session;
            character = (string)baseline[2]["character_id"];
            NextWrite(PathFor("skeleton.json"), baseline[0]);
            NextWrite(PathFor("colliders.json"), baseline[1]);
            NextWrite(PathFor("controller_mapping.json"), M("controllers", baseline[2]["controllers"], "root", FullGuide(c.guideObject)));
            SaveFrame(baseline, "motion_baseline", true);
            ConfigureTracked();
            Checkpoint();
            string ready = Path.Combine(root, "generated/handoff-" + session + ".tsv");
            float deadline = Time.realtimeSinceStartup + 150f;
            while (!File.Exists(ready) && Time.realtimeSinceStartup < deadline && Owned()) yield return null;
            if (!File.Exists(ready)) throw new InvalidOperationException("Same-session solved candidate did not arrive before timeout.");
            NextWrite(Path.Combine(execution, "candidate_seen.json"), M("session", session, "frame_index", Time.frameCount, "file", Path.GetFileName(ready)));
            yield return new WaitForEndOfFrame();
            foreach (var item in Playback(ready)) yield return item;
        }

        private void ConfigureTracked()
        {
            string[] primary = {"cf_j_hips","cf_j_spine01","cf_j_spine02","cf_j_spine03","cf_j_neck","cf_j_head"};
            string[] bilateral = {"cf_j_shoulder","cf_j_arm00","cf_j_forearm01","cf_j_hand","cf_j_thigh00","cf_j_leg01","cf_j_leg03","cf_j_foot"};
            var names = primary.Concat(bilateral.SelectMany(x => new[] {x + "_L", x + "_R"})).ToArray();
            var byName = c.charInfo.objTop.GetComponentsInChildren<Transform>(true)
                .Where(x => names.Contains(x.name)).GroupBy(x => x.name).Where(x => x.Count() == 1).ToDictionary(x => x.Key, x => x.Single());
            var byId = Rows(baseline[0], "bones").Where(x => x["name"] is string && names.Contains((string)x["name"]))
                .GroupBy(x => (string)x["name"]).Where(x => x.Count() == 1).ToDictionary(x => x.Key, x => (string)x.Single()["id"]);
            var found = names.Where(x => byName.ContainsKey(x) && byId.ContainsKey(x)).ToArray();
            tracked = found.Select(x => byName[x]).ToArray();
            trackedIds = found.Select(x => byId[x]).ToArray();
            if (tracked.Length < 19) throw new InvalidOperationException("Fewer than 19 uniquely resolved tracking bones.");
        }

        private static float MatrixDifference(object before, object after)
        {
            var a = ((IEnumerable)before).Cast<IEnumerable>().SelectMany(x => x.Cast<object>()).Select(Convert.ToSingle).ToArray();
            var b = ((IEnumerable)after).Cast<IEnumerable>().SelectMany(x => x.Cast<object>()).Select(Convert.ToSingle).ToArray();
            if (a.Length != b.Length) throw new IOException("Matrix shape mismatch."); return a.Select((v,i) => Mathf.Abs(v-b[i])).Max();
        }

        private static Type LiveTimeline()
        {
            return AppDomain.CurrentDomain.GetAssemblies().Where(x => x.GetName().Name == "Timeline")
                .Select(x => x.GetType("Timeline.Timeline", false)).SingleOrDefault(x => x != null);
        }

        internal static void RequireTimelinePaused()
        {
            var type = LiveTimeline();
            if (type != null && (bool)type.GetProperty("isPlaying").GetValue(null, null))
                throw new InvalidOperationException("Timeline started playing; raw FK replay will not compete with it.");
        }


        private IEnumerable<object> TimelineWitness()
        {
            var type = LiveTimeline();
            string output = Path.Combine(execution, "timeline_delegate_witness.json");
            if (type == null)
            {
                NextWrite(output, M("status", "blocked", "reason", "Timeline is not loaded."));
                yield break;
            }
            const BindingFlags instance = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
            object self = type.GetField("_self", BindingFlags.Static | BindingFlags.NonPublic).GetValue(null);
            if (self == null || (bool)type.GetProperty("isPlaying").GetValue(null,null))
            {
                NextWrite(output, M("status", "blocked", "reason", "Timeline is playing or uninitialized."));
                yield break;
            }
            var models = ((IEnumerable)type.GetField("_interpolableModelsList", instance).GetValue(self)).Cast<object>().ToArray();
            var registry = models.Select(model => {
                var mt = model.GetType();
                return M("owner", mt.GetField("owner", instance).GetValue(model),
                    "id", mt.GetField("id", instance).GetValue(model),
                    "compatible_with_disposable_character", mt.GetMethod("IsCompatibleWithTarget", instance)
                        .Invoke(model, new object[]{c}));
            }).ToArray();
            NextWrite(Path.Combine(root, "inventory/timeline_live_models.json"), M("session", session, "models", registry));
            string[] modelIds = {"guideObjectRot", "guideObjectPos", "guideObjectScale"};
            var selected = modelIds.ToDictionary(id => id, id => models.Single(model => {
                var mt = model.GetType();
                return Equals(mt.GetField("owner", instance).GetValue(model),"Timeline") &&
                    Equals(mt.GetField("id", instance).GetValue(model),id);
            }));
            var trackType = type.Assembly.GetType("Timeline.Interpolable", true);
            var before = trackType.GetMethod("InterpolateBefore", instance);
            var after = trackType.GetMethod("InterpolateAfter", instance);
            var findings = new List<object>();
            var bone = fk.Values.Single(b => b.guideObject.transformTarget.name == "cf_j_arm00_R");
            if (!Gate(bone)) throw new InvalidOperationException("Shoulder gate is closed.");
            var shoulder = bone.guideObject;
            Vector3 originalRot = shoulder.changeAmount.rot;
            var rootGuide = c.guideObject;
            var p0 = rootGuide.changeAmount.pos;
            var s0 = rootGuide.changeAmount.scale;
            try
            {
                for (int k = 0; k < 12; k++)
                {
                    string model = modelIds[k / 4];
                    var guide = k < 4 ? shoulder : rootGuide;
                    if (!PureFk() || (k < 4 && !Gate(bone)) || (k >= 4 && k < 8 && !guide.enablePos) ||
                        (k >= 8 && !guide.enableScale)) throw new InvalidOperationException("Guide gate closed.");
                    RequireTimelinePaused();
                    float factor = (k%4+1f)/5f;
                    object left, right;
                    Vector3 direct;
                    if (k < 4)
                    {
                        var alternate = originalRot + new Vector3(8,-7,12);
                        left = Quaternion.Euler(originalRot);
                        right = Quaternion.Euler(alternate);
                        direct = Vector3.LerpUnclamped(originalRot, alternate, factor);
                    }
                    else
                    {
                        Vector3 start = k < 8 ? p0 : s0;
                        Vector3 end = start + (k < 8 ? new Vector3(.04f,.025f,-.02f) : new Vector3(.06f,-.04f,.02f));
                        left = start;
                        right = end;
                        direct = Vector3.LerpUnclamped(start,end,factor);
                    }
                    object track = Activator.CreateInstance(trackType, new[]{(object)c, guide, selected[model]});
                    bool beforeOk = (bool)before.Invoke(track, new[]{left,right,(object)factor});
                    bool afterOk = (bool)after.Invoke(track, new[]{left,right,(object)factor});
                    yield return null;
                    yield return new WaitForEndOfFrame();
                    Vector3 readback = k < 4 ? guide.changeAmount.rot : k < 8 ? guide.changeAmount.pos : guide.changeAmount.scale;
                    var modelExpected = k < 4 ? (Quaternion?)Quaternion.SlerpUnclamped((Quaternion)left,(Quaternion)right,factor) : null;
                    findings.Add(M("model",model,"parameter_guide_key",guide.dicKey,"factor",factor,"frame_index",Time.frameCount,
                        "raw_linear_xyz", XYZ(direct), "observed_raw_xyz",XYZ(readback),"before_accepted",beforeOk,"after_accepted",afterOk,
                        "observed_target",Pose(guide.transformTarget),
                        "quaternion_model_error_deg",modelExpected.HasValue ?
                            (float?)Quaternion.Angle(modelExpected.Value,Quaternion.Euler(readback)) : null,
                        "linear_raw_error",Vector3.Distance(readback,direct)));
                }
            }
            finally
            {
                shoulder.changeAmount.rot = originalRot;
                rootGuide.changeAmount.pos = p0;
                rootGuide.changeAmount.scale = s0;
            }
            yield return null;
            yield return new WaitForEndOfFrame();
            NextWrite(output,M("session",session,"status","observed",
                "scope","Detached native delegate calls. No timeline track or keyframe is registered, and global playback clock is untouched.",
                "results",findings,"input_restore", M("shoulder_deg",Vector3.Distance(originalRot,shoulder.changeAmount.rot),
                    "root_position_u",Vector3.Distance(p0,rootGuide.changeAmount.pos),
                    "root_scale",Vector3.Distance(s0,rootGuide.changeAmount.scale))));
        }

        private IEnumerable<object> Playback(string ready)
        {
            var rows = File.ReadAllLines(ready, Encoding.UTF8).Select(s => s.Split('\t')).ToArray();
            if (rows.Length < 4 || rows[0].Length != 6 || rows[0][0] != "MOTION1" ||
                rows[0][1] != session || rows[0][2] != "motion_baseline" ||
                rows[0][3] != HexHash(PathFor("snapshots/motion_baseline.json")) ||
                rows[0][4] != character || (rows[0][5] != "linear" && rows[0][5] != "hold"))
                throw new IOException("Candidate session, baseline hash, identity or interpolation disagrees.");
            bool linear = rows[0][5] == "linear";
            var now = Raw();
            var currentModes = (Dictionary<string, object>)now[2]["kinematic_modes"];
            var pastModes = (Dictionary<string, object>)baseline[2]["kinematic_modes"];
            if (!PureFk() || !currentModes.Keys.All(k => {
                var value = currentModes[k] as bool[];
                return value != null ? value.SequenceEqual((bool[])pastModes[k]) : Equals(currentModes[k], pastModes[k]);
            })) throw new InvalidOperationException("FK or IK mode drift since the offline baseline.");
            var baseRoot = (Dictionary<string, object>)baseline[2]["root_guide"];
            var rootTarget = (Dictionary<string, object>)baseRoot["target"];
            if (MatrixDifference(rootTarget["world_matrix"], KkaiReadOnlyCapture.Matrix(c.guideObject.transformTarget.localToWorldMatrix)) > 0.00002f)
                throw new InvalidOperationException("Root matrix changed since baseline.");
            var baseBones = Rows(baseline[2], "bones").ToDictionary(x => (string)x["id"]);
            var liveBones = Rows(now[2], "bones").ToDictionary(x => (string)x["id"]);
            var parents = Rows(baseline[0], "bones").ToDictionary(x => (string)x["id"], x => (string)x["parent_id"]);
            var liveParents = Rows(now[0], "bones").ToDictionary(x => (string)x["id"], x => (string)x["parent_id"]);
            var live = Rows(now[2], "controllers").ToDictionary(x => (string)x["id"]);
            var baseCtrl = Rows(baseline[2], "controllers").ToDictionary(x => (string)x["id"]);
            var required = new HashSet<string>(StringComparer.Ordinal);
            var chain = new List<OCIChar.BoneInfo>();
            var initial = new List<Vector3>();
            var ids = new List<string>();
            int cursor = 1;
            for (; cursor < rows.Length && rows[cursor][0] == "CTRL"; cursor++)
            {
                var x = rows[cursor];
                Dictionary<string, object> control, calibrated;
                if (x.Length != 6 || !live.TryGetValue(x[1], out control) || !baseCtrl.TryGetValue(x[1], out calibrated) ||
                    !Equals(control["bone_id"], x[2]) || !Equals(calibrated["bone_id"], x[2]) ||
                    (bool?)control["enabled"] != true || !verified.Contains(x[2]) || ids.Contains(x[1]))
                    throw new IOException("Candidate controller identity, path or enabled state mismatch.");
                var b = fk[(int)control["studio_guide_key"]];
                var wanted = XYZFields(x,3);
                if (!Gate(b) || Vector3.Distance(wanted, b.guideObject.changeAmount.rot) > 0.0001f ||
                    Vector3.Distance(wanted, fkInputs[b.guideObject]) > 0.0001f)
                    throw new IOException("Initial FK value or gate no longer matches.");
                for (string node = x[2]; node != null && required.Add(node); node = parents[node])
                    if (!liveParents.ContainsKey(node) || liveParents[node] != parents[node] ||
                        MatrixDifference(baseBones[node]["local_matrix"], liveBones[node]["local_matrix"]) > 0.00002f ||
                        MatrixDifference(baseBones[node]["world_matrix"], liveBones[node]["world_matrix"]) > 0.00002f)
                        throw new IOException("Live baseline parent or affine matrix drift: " + node);
                chain.Add(b);
                initial.Add(wanted);
                ids.Add(x[1]);
            }
            if (chain.Count < 3) throw new IOException("Missing channels.");
            var times = new List<float>();
            var sequence = new List<Vector3[]>();
            for (; cursor < rows.Length; cursor++)
            {
                var x = rows[cursor];
                if (x[0] != "KEY" || x.Length != 2 + chain.Count * 3) throw new IOException("Malformed keyframe.");
                float t = Number(x[1]);
                if (t < 0 || t > 3 || (times.Count > 0 && t <= times.Last())) throw new IOException("Invalid key time.");
                times.Add(t);
                var values = initial.Select((expected,i) => XYZFields(x,2+i*3)).ToArray();
                if (values.Where((v,i) => !Finite(v) || Mathf.Max(Mathf.Abs(v.x-initial[i].x),Mathf.Abs(v.y-initial[i].y),Mathf.Abs(v.z-initial[i].z)) > 30.0001f).Any())
                    throw new IOException("Input outside validated envelope.");
                sequence.Add(values);
            }
            if (times.Count < 2 || times[0] != 0) throw new IOException("Insufficient or nonzero initial key.");
            var previous = initial.ToArray();
            string log = Path.Combine(execution, "feedback.jsonl");
            string run = "v02_raw_fk";
            RequireTimelinePaused();
            SaveFrame(now, run + "_before", false);
            using (var stream = new StreamWriter(log, true, new UTF8Encoding(false)))
            {
                try
                {
                    float start = Time.realtimeSinceStartup;
                    int segment = 0, sequenceNumber = 0;
                    bool done = false;
                    while (!done)
                    {
                        RequireTimelinePaused();
                        float actual = Time.realtimeSinceStartup - start;
                        float time = Mathf.Clamp(actual, 0, times.Last());
                        done = time >= times.Last();
                        while (segment + 1 < times.Count && time >= times[segment + 1]) segment++;
                        var input = (Vector3[])sequence[segment].Clone();
                        if (linear && segment + 1 < times.Count)
                        {
                            float u = (time - times[segment]) / (times[segment + 1] - times[segment]);
                            for (int i = 0; i < input.Length; i++)
                                input[i] = Vector3.LerpUnclamped(input[i], sequence[segment + 1][i], u);
                        }
                        string status = chain.Where((b,i) => !Gate(b) || Vector3.Distance(b.guideObject.changeAmount.rot, previous[i]) > 0.0001f).Any()
                            ? "gate_or_previous_value_drift" : "observed";
                        if (status == "observed")
                        {
                            for (int i = 0; i < chain.Count; i++)
                            {
                                if (Vector3.Distance(input[i], previous[i]) > 0.000001f)
                                    chain[i].guideObject.changeAmount.rot = input[i];
                                previous[i] = chain[i].guideObject.changeAmount.rot;
                            }
                        }
                        yield return new WaitForEndOfFrame();
                        bool middle = sequenceNumber > 0 && time >= times.Last() * .5f &&
                            !File.Exists(Path.Combine(execution, "snapshots/" + run + "_middle.json")) && !done;
                        bool key = sequenceNumber == 0 || middle || done;
                        string snapshot = key ? run + "_" + (done ? "last" : middle ? "middle" : "first") : null;
                        if (key) SaveFrame(Raw(), snapshot, false);
                        var pose = tracked.Select((b,i) => M("bone_id", trackedIds[i], "name", b.name,
                            "position", XYZ(b.position), "rotation_xyzw", XYZW(b.rotation))).ToArray();
                        var readback = chain.Select((b,i) => M("id", ids[i], "requested_raw_deg", XYZ(input[i]),
                            "guide_key", b.guideObject.dicKey, "observed_raw_deg", XYZ(b.guideObject.changeAmount.rot),
                            "rotation_error_deg", Quaternion.Angle(Quaternion.Euler(input[i]), b.guideObject.transformTarget.localRotation))).ToArray();
                        var buf = new StringBuilder();
                        KkaiReadOnlyCapture.WriteJson(buf, M("run_id", run, "session", session, "character_id", character,
                            "frame_index", Time.frameCount, "requested_time_s", time, "actual_time_s", actual,
                            "observation_elapsed_s", Time.realtimeSinceStartup - start, "controller_values", readback,
                            "mode", M("fk", c.oiCharInfo.enableFK, "ik", c.oiCharInfo.enableIK, "pure_fk", PureFk()),
                            "measured_bone_world_position_rotation", pose, "root", FullGuide(c.guideObject),
                            "status", status, "reason", status == "observed" ? null : "Frame rejected before guide writes.",
                            "snapshot_reference", key ? "execution/snapshots/" + snapshot + ".json" : null));
                        stream.WriteLine(buf.ToString());
                        stream.Flush();
                        if (status != "observed") throw new InvalidOperationException(status);
                        sequenceNumber++;
                        yield return null;
                    }
                }
                finally
                {
                    if (Owned())
                        for (int i = 0; i < chain.Count; i++) chain[i].guideObject.changeAmount.rot = initial[i];
                }
            }
            foreach (var v in Wait(15)) yield return v;
            yield return new WaitForEndOfFrame();
            SaveFrame(Raw(), run + "_restored", false);
        }
    }
}
