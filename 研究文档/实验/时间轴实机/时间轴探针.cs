using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Text;
using BepInEx;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;
using App = Studio.Studio;
using static KkaiReadOnlyCapture;

#if KKAI_SESSION
public sealed partial class TimelineProbe
#else
[BepInPlugin("local.kkai.timeline.probe", "KKAI Timeline experiment", "0.1.0")]
[BepInProcess("CharaStudio")]
[BepInDependency("com.joan6694.illusionplugins.timeline")]
public sealed partial class TimelineProbe : BaseUnityPlugin
#endif
{
    const BindingFlags Private = BindingFlags.NonPublic | BindingFlags.Instance;
    static readonly FieldInfo Self = typeof(Clock).GetField("_self", BindingFlags.NonPublic | BindingFlags.Static);
    static readonly FieldInfo Duration = typeof(Clock).GetField("_duration", Private);
    static readonly string[] Limbs = {
        "cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R",
        "cf_j_arm00_L", "cf_j_forearm01_L", "cf_j_hand_L",
        "cf_j_thigh00_R", "cf_j_leg01_R", "cf_j_leg03_R",
        "cf_j_thigh00_L", "cf_j_leg01_L", "cf_j_leg03_L"
    };
    readonly string session = Guid.NewGuid().ToString("N");
    readonly WaitForEndOfFrame end = new WaitForEndOfFrame();
    string directory;
    StreamWriter log;
    Clock clock;
    OCIChar actor;
    GuideObject shoulder;
    Transform wrist;
    OCIChar.IKInfo leftHand, leftUpper;
    Dictionary<int, Timeline.Interpolable> registry;
    readonly List<Timeline.Interpolable> owned = new List<Timeline.Interpolable>();
    GuideObject elbow;
    Vector3 initial, elbowInitial, cameraTarget;
    float startTime, duration, cameraFov;
    bool haveClock, haveCamera, haveShoulder;

    void Write(string name, params object[] data)
    {
        var row = Record(data);
        row.Add("event", name);
        row.Add("session", session);
        row.Add("frame", Time.frameCount);
        row.Add("time", Time.time);
        row.Add("real", Time.realtimeSinceStartup);
        row.Add("time_scale", Time.timeScale);
        var json = new StringBuilder();
        WriteJson(json, row);
        log.WriteLine(json.ToString());
        log.Flush();
    }

#if KKAI_SESSION
    string task;

    public IEnumerator Run(string output, string requested)
    {
        task = requested;
        directory = output;
#else
    IEnumerator Start()
    {
        directory = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
        if (!Environment.GetCommandLineArgs().Contains("--kkai-isolated-probe") ||
            !File.Exists(Path.Combine(directory, ".kkai-test")) ||
            File.ReadAllText(Path.Combine(directory, ".kkai-test")) != "KKAI isolated Timeline study")
            yield break;
        Application.runInBackground = true;
#endif
        log = new StreamWriter(Path.Combine(directory, "observations.jsonl"), true, new UTF8Encoding(false));
        Write("start", "unity", Application.unityVersion, "timeline", typeof(Clock).Assembly.GetName().Version.ToString(),
#if KKAI_SESSION
              "assembly", GetType().Assembly.GetName().Name, "task", task,
              "utc_ticks", DateTime.UtcNow.Ticks.ToString(CultureInfo.InvariantCulture),
#endif
              "pid", System.Diagnostics.Process.GetCurrentProcess().Id, "plugins",
              BepInEx.Bootstrap.Chainloader.PluginInfos.Keys.OrderBy(k => k).ToArray());
        var job = Trial().GetEnumerator();
        Exception error = null;
        while (true)
        {
            try { if (!job.MoveNext()) break; }
            catch (Exception e) { error = e; break; }
            yield return job.Current;
        }
        job.Dispose();
        if (error != null) Write("failure", "error", error.ToString());
#if KKAI_SESSION
        try { if (task == "scene" && haveClock) RestoreSceneTrial(); }
        catch (Exception e) { error = e; Write("cleanup_failure", "error", e.ToString()); }
#endif
        try { Cleanup(); }
        catch (Exception e) { error = e; Write("cleanup_failure", "error", e.ToString()); }
        yield return null;
        yield return end;
        if (haveClock)
        {
            int selected = App.Instance.treeNodeCtrl.selectNodes.Length;
            bool clean = selected == 0 && registry.Count == 0 && App.Instance.dicObjectCtrl.Count == 0 &&
                Clock.playbackTime == startTime && Clock.duration == duration && !Clock.isPlaying;
            Write("cleanup", "empty", clean, "objects", App.Instance.dicObjectCtrl.Count,
                  "selected", selected, "tracks", registry.Count, "clock", Clock.playbackTime, "duration", Clock.duration,
                  "playing", Clock.isPlaying);
            if (!clean) error = new InvalidOperationException("Cleanup verification failed");
        }
        Write(error == null ? "complete" : "incomplete");
        log.Close();
#if !KKAI_SESSION
        Manager.Scene.Instance.GameEnd(false);
#endif
    }

    static string PathOf(Transform node, Transform root)
    {
        var parts = new Stack<string>();
        while (node && node != root)
        {
            parts.Push(node.name);
            node = node.parent;
        }
        if (!node) throw new InvalidOperationException("Expected a child of the actor");
        return string.Join("/", parts.ToArray());
    }

    OCIChar.BoneInfo Bone(string name)
    {
        return actor.listBones.Single(b => b != null && b.guideObject &&
             b.guideObject.transformTarget && b.guideObject.transformTarget.name == name);
    }

    IEnumerable<object> Trial()
    {
        float limit = Time.realtimeSinceStartup + 75f;
        while (!App.IsInstance() || !Studio.Info.IsInstance() || !Studio.Info.Instance.isLoadList ||
               !Camera.main || !((Clock)Self.GetValue(null)))
        {
            if (Time.realtimeSinceStartup > limit) throw new TimeoutException("Waiting for Studio");
            yield return null;
        }
        for (int i = 0; i < 45; ++i) yield return null;
        yield return end;
        clock = (Clock)Self.GetValue(null);
        registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock).GetField("_interpolables", Private).GetValue(clock);
        duration = Clock.duration;
        startTime = Clock.playbackTime;
        Write("scene", "objects", App.Instance.dicObjectCtrl.Count, "tracks", registry.Count,
              "duration", duration, "clock", startTime, "playing", Clock.isPlaying);
        if (App.Instance.dicObjectCtrl.Count != 0 || registry.Count != 0 || Clock.isPlaying)
            throw new InvalidOperationException("Expected an empty, stopped scene");
#if KKAI_SESSION
        var tree = App.Instance.treeNodeCtrl;
        if (tree.selectNodes.Length > 0)
        {
            // A crashed task may leave destroyed Unity nodes that throw in OnDeselect.
            var selected = (HashSet<TreeNodeObject>)typeof(TreeNodeCtrl)
                .GetField("hashSelectNode", Private).GetValue(tree);
            int removed = selected.RemoveWhere(node => !node);
            Write("selection_recovery", "removed", removed, "remaining", tree.selectNodes.Length);
            if (tree.selectNodes.Length != 0) throw new InvalidOperationException("Unexpected selection");
        }
#endif
        haveClock = true;
#if KKAI_SESSION
        if (task == "body" && File.Exists(Path.Combine(directory, "bulk.txt")))
        {
            foreach (var step in BulkTrial()) yield return step;
            yield break;
        }
        if (task == "rebind" && File.Exists(Path.Combine(directory, "make-pair")))
        {
            foreach (var step in MakePair()) yield return step;
            yield break;
        }
        if (task == "rebind" && File.Exists(Path.Combine(directory, "draft.xml")))
        {
            bool wrists = File.Exists(Path.Combine(directory, "add-wrists"));
            foreach (var step in wrists ? WristTrial() : DesktopTrial()) yield return step;
            yield break;
        }
        bool joint = File.Exists(Path.Combine(directory, "joint"));
        if (joint && task == "rebind") PersistenceState("before");
        if (joint && (task == "scene" || task == "material"))
        {
            foreach (var step in task == "scene" ? CutTrial() : TextureRestoreTrial()) yield return step;
            yield break;
        }
        if (task == "scene" || task == "material")
        {
            bool reload = File.Exists(Path.Combine(directory, "persistence"));
            IEnumerable<object> trial;
            if (task == "material") trial = reload ? MaterialPersistenceTrial() : MaterialTrial();
            else trial = reload ? ScenePersistenceTrial() : SceneTrial();
            foreach (var step in trial) yield return step;
            yield break;
        }
#endif
        if (Environment.GetCommandLineArgs().Contains("--kkai-draft"))
        {
            foreach (var step in DraftTrial()) yield return step;
            yield break;
        }

#if KKAI_SESSION
        protectedStudy = Directory.GetFiles(directory, "protected-*").Concat(Directory.GetFiles(directory, "rescue-*"))
            .Concat(Directory.GetFiles(directory, "auto-*")).Concat(Directory.GetFiles(directory, "adapt-*"))
            .Concat(Directory.GetFiles(directory, "bilateral-*")).Concat(Directory.GetFiles(directory, "selective-*"))
            .Select(Path.GetFileName).SingleOrDefault();
#endif
        bool male = File.Exists(Path.Combine(directory, "oblique-male")) ||
                    File.Exists(Path.Combine(directory, "boundary-male")) ||
                    File.Exists(Path.Combine(directory, "reload-male")) ||
                    File.Exists(Path.Combine(directory, "reload-both-male")) ||
                    File.Exists(Path.Combine(directory, "conflict-male")) ||
                    File.Exists(Path.Combine(directory, "rollback-male")) ||
                    File.Exists(Path.Combine(directory, "duo-male")) ||
                    File.Exists(Path.Combine(directory, "guard-male"));
#if KKAI_SESSION
        if (protectedStudy != null) male = protectedStudy.EndsWith("-male", StringComparison.Ordinal);
#endif
        string preset = male ? "ill_Default_Male" : "ill_Default_Female";
        string bundle = male ? "custom/presets_m_00.unity3d" : "custom/presets_f_00.unity3d";
        var file = new ChaFileControl();
        string card = Path.Combine(directory, male ? "UserData/chara/male/kkai_probe.png" : "UserData/chara/female/kkai_probe.png");
        Directory.CreateDirectory(Path.GetDirectoryName(card));
        if (!file.LoadFromAssetBundle(bundle, preset, false, true) ||
            File.Exists(card) || !file.SaveCharaFile(card, 1, false))
            throw new InvalidOperationException("Cannot prepare the built-in default preset");
        actor = male ? (OCIChar)AddObjectMale.Add(card) : AddObjectFemale.Add(card);
        Write("preset", "name", preset, "bundle", bundle, "key", actor.objectInfo.dicKey);
        App.Instance.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
        for (int i = 0; i < 45; ++i) yield return null;
        EnableBody();
        for (int i = 0; i < 45; ++i) yield return null;
        yield return end;
        BindArm();
        Sample("baseline");
#if KKAI_SESSION
        if (task == "body" || task == "rebind")
        {
            var trial = task == "body" ? (joint ? InitialPoseTrial() : BodyTrial())
                                       : (joint ? JointTrial() : RebindTrial());
            foreach (var step in trial) yield return step;
            yield break;
        }
        throw new InvalidOperationException("Unknown session task");
#else
        if (Environment.GetCommandLineArgs().Contains("--kkai-reload"))
        {
            foreach (var step in NativeArm(true)) yield return step;
            foreach (var step in ReloadTrials(card)) yield return step;
            FormatTrials();
            foreach (var step in BodyTrials(true)) yield return step;
            yield break;
        }

        foreach (var step in SingleTrack()) yield return step;
        foreach (var step in NativeArm(false)) yield return step;
        foreach (var step in CameraTrials()) yield return step;
        foreach (var step in BodyTrials(false)) yield return step;
#endif
    }

    void EnableBody()
    {
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.IK, false, false);
        for (int i = 0; i < actor.oiCharInfo.activeFK.Length; ++i)
            actor.oiCharInfo.activeFK[i] = FKCtrl.parts[i] == OIBoneInfo.BoneGroup.Body;
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.FK, true, false);
    }

    void BindArm()
    {
        var bone = Bone(Limbs[0]);
        shoulder = bone.guideObject;
        wrist = Bone(Limbs[2]).guideObject.transformTarget;
        initial = shoulder.changeAmount.rot;
        haveShoulder = true;
        var root = actor.guideObject.transformTarget;
        var path = PathOf(shoulder.transformTarget, root);
        var active = FKCtrl.parts.Where((part, i) => actor.oiCharInfo.activeFK[i]).ToArray();
        Write("binding", "actor", actor.objectInfo.dicKey, "guide", shoulder.dicKey, "path", path,
              "mask", (int)bone.boneGroup, "active_fk", active.Select(x => (int)x).ToArray(),
              "fk", actor.oiCharInfo.enableFK, "fk_component", actor.fkCtrl.enabled,
              "ik", actor.oiCharInfo.enableIK, "ik_component", actor.finalIK.enabled,
              "rot_enabled", shoulder.enableRot, "bone_active", bone.active, "initial", Vec(initial),
              "spine03_nodes", root.GetComponentsInChildren<Transform>(true).Count(t => t.name == "cf_j_spine03"),
              "spine03_fk", actor.listBones.Count(b => b != null && b.guideObject &&
                   b.guideObject.transformTarget && b.guideObject.transformTarget.name == "cf_j_spine03"));
        if (!actor.oiCharInfo.enableFK || !actor.fkCtrl.enabled || actor.oiCharInfo.enableIK ||
            actor.finalIK.enabled || !bone.active || !shoulder.enableRot || root.Find(path) != shoulder.transformTarget ||
            !active.SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }) ||
            (bone.boneGroup & OIBoneInfo.BoneGroup.Body) == 0)
            throw new InvalidOperationException("Body FK or target path failed checks");

        var chain = new List<object>();
        for (var t = wrist; t; t = t.parent)
        {
            chain.Add(Record("name", t.name, "local", Matrix(Matrix4x4.TRS(t.localPosition, t.localRotation, t.localScale)),
                             "scale", Vec(t.localScale), "rotation", Quat(t.localRotation)));
            if (t == shoulder.transformTarget) break;
        }
        if (!wrist.IsChildOf(shoulder.transformTarget)) throw new InvalidOperationException("Unexpected chain");
        chain.Reverse();
        Write("chain", "nodes", chain, "parent", Matrix(shoulder.transformTarget.parent.localToWorldMatrix));
    }

    IEnumerable<object> SingleTrack()
    {
        GuideObjectManager.Instance.selectObject = shoulder;
        for (int i = 0; i < 3; ++i) yield return null;
        var track = Register(shoulder);
        var addKey = typeof(Clock).GetMethod("AddKeyframe", Private);
        addKey.Invoke(clock, new object[] { track, 0f });
        shoulder.changeAmount.rot = initial + new Vector3(8, -7, 12);
        addKey.Invoke(clock, new object[] { track, .5f });
        shoulder.changeAmount.rot = initial;
        ReadKeys(track, 2);

        Duration.SetValue(clock, .75f);
        Clock.Seek(.25f);
        foreach (float t in new[] { 0f, .125f, .25f, .375f, .5f, .25f, 0f })
        {
            Clock.Seek(t);
            yield return null;
            yield return end;
            Sample("seek", t);
        }
        Clock.Play();
        float previous = Clock.playbackTime;
        float limit = Time.realtimeSinceStartup + 8;
        bool wrapped = false;
        do
        {
            yield return null;
            yield return end;
            if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                throw new TimeoutException("Playback stopped or stalled");
            Sample("play");
            wrapped |= Clock.playbackTime < previous;
            previous = Clock.playbackTime;
        } while (!wrapped || previous < .15f);
        Clock.Pause();
        Sample("pause");
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        Sample("paused");
        Clock.Stop();
        yield return null;
        yield return end;
        Sample("stop");
        RestoreTrack();
        yield return null;
        yield return end;
        Sample("restored");

    }

    Timeline.InterpolableModel RotationModel()
    {
        var models = (IEnumerable<Timeline.InterpolableModel>)typeof(Clock)
            .GetField("_interpolableModelsList", Private).GetValue(clock);
        return models.Single(m => m.owner == "Timeline" && m.id == "guideObjectRot");
    }

    sealed class RotationConflict : InvalidOperationException
    {
        public RotationConflict() : base("Target already has a Timeline rotation track") {}
    }

    Timeline.Interpolable Register(GuideObject target)
    {
        var model = RotationModel();
        // A muted track still owns its target. Reject duplicates before calling Timeline.
        if (registry.Values.Any(track => track.owner == model.owner && track.id == model.id &&
            ReferenceEquals(track.oci, actor) && ReferenceEquals(track.parameter, target)))
            throw new RotationConflict();
        Write("register_request", "guide", target.dicKey, "selected", GuideObjectManager.Instance.selectObject == target);
        if (GuideObjectManager.Instance.selectObject != target || Clock.isPlaying || registry.Count != owned.Count)
            throw new InvalidOperationException("Selection or scene changed before registration");
        var added = (Timeline.Interpolable)typeof(Clock).GetMethod("AddInterpolable", Private)
            .Invoke(clock, new object[] { model });
        if (added == null || added.oci != actor || !ReferenceEquals(added.parameter, target) || !added.enabled ||
            registry.Count != owned.Count + 1 || registry[added.GetHashCode()] != added)
        {
            if (added != null && registry.Count == owned.Count + 1 && !owned.Contains(added) &&
                registry.ContainsKey(added.GetHashCode()) && ReferenceEquals(registry[added.GetHashCode()], added))
                typeof(Clock).GetMethod("RemoveInterpolable", Private).Invoke(clock, new object[] { added });
            throw new InvalidOperationException("Timeline failed to bind guide " + target.dicKey +
                (added == null ? " (no track)" : " (actor or guide mismatch)"));
        }
        owned.Add(added);
        Write("registered", "owner", added.owner, "model", added.id, "hash", added.GetHashCode(),
              "tracks", registry.Count, "actor", added.oci.objectInfo.dicKey, "guide", target.dicKey);
        return added;
    }

    void ReadKeys(Timeline.Interpolable track, int count)
    {
        if (track.keyframes.Count != count) throw new InvalidOperationException("Unexpected key count");
        Write("keys", "guide", ((GuideObject)track.parameter).dicKey, "keys", Keys(track));
    }

    static object Keys(Timeline.Interpolable track)
    {
        return track.keyframes.Select(p => Record("t", p.Key, "q", Quat((Quaternion)p.Value.value),
            "curve", p.Value.curve.keys.Select(k => new[] { k.time, k.value, k.inTangent, k.outTangent }).ToArray())).ToArray();
    }

    IEnumerable<object> NativeArm(bool spatial)
    {
        var forearm = Bone(Limbs[1]);
        elbow = forearm.guideObject;
        elbowInitial = elbow.changeAmount.rot;
        var upper = shoulder.transformTarget;
        var lower = elbow.transformTarget;
        if (!forearm.active || !elbow.enableRot || lower.parent != upper || wrist.parent != lower ||
            upper.localScale != Vector3.one || lower.localScale != Vector3.one ||
            shoulder.changeAmount.rot != Vector3.zero || elbow.changeAmount.rot != Vector3.zero ||
            Quaternion.Angle(upper.localRotation, Quaternion.identity) > .01f ||
            Quaternion.Angle(lower.localRotation, Quaternion.identity) > .01f)
            throw new InvalidOperationException("Arm test requires a neutral, unscaled two-link arm");
        int segments = spatial ? 32 : 16;
        var request = Record("session", session, "actor", actor.objectInfo.dicKey,
            "shoulder", shoulder.dicKey, "elbow", elbow.dicKey, "segments", segments,
            "upper", Vec(lower.localPosition), "lower", Vec(wrist.localPosition),
            "delta", spatial ? new[] { -.029f, .105f, .055f } : new[] { -.025f, .12f });
        if (spatial) request.Add("pole", new[] { 0f, -1f, .4f });
        var json = new StringBuilder();
        WriteJson(json, request);
        Write("native_request", "request", request, "elbow_path", PathOf(lower, actor.guideObject.transformTarget));
        var pending = Path.Combine(directory, "arm.pending");
        File.WriteAllText(pending, json.ToString(), new UTF8Encoding(false));
        File.Move(pending, Path.Combine(directory, "arm.json"));
        var reply = Path.Combine(directory, "arm.tsv");
        float limit = Time.realtimeSinceStartup + 8;
        while (!File.Exists(reply) && Time.realtimeSinceStartup < limit) yield return null;
        Write("native_seen", "exists", File.Exists(reply));
        var rows = File.ReadAllLines(reply, Encoding.UTF8);
        var header = rows[0].Split('\t');
        if (header.Length != 8 || header[0] != (spatial ? "ARM3" : "ARM1") || header[1] != session ||
            header[2] != actor.objectInfo.dicKey.ToString() || header[3] != shoulder.dicKey.ToString() ||
            header[4] != elbow.dicKey.ToString() || int.Parse(header[5]) != segments + 1 ||
            rows.Length != segments + 2 || header[7] != "UNREACHABLE_OR_OUT_OF_RANGE")
            throw new IOException("Arm batch does not match the current binding");
        var keys = new List<float[]>();
        for (int i = 0; i <= segments; ++i)
        {
            var values = rows[i+1].Split('\t').Select(x => float.Parse(x, CultureInfo.InvariantCulture)).ToArray();
            if (values.Length != (spatial ? 9 : 3) || values[0] != (float)i / segments)
                throw new IOException("Invalid time or shape");
            for (int joint = 0; joint < 2; ++joint) RotationInput(values, joint);
            keys.Add(values);
        }
        Write("native_received", "exchange_us", int.Parse(header[6]), "rejection", header[7], "keys", keys);
        var add = typeof(Clock).GetMethod("AddKeyframe", Private);
        for (int joint = 0; joint < 2; ++joint)
        {
            var g = joint == 0 ? shoulder : elbow;
            GuideObjectManager.Instance.selectObject = g;
            for (int i = 0; i < 3; ++i) yield return null;
            if (g.changeAmount.rot != Vector3.zero || !g.enableRot || !actor.oiCharInfo.enableFK || actor.finalIK.enabled)
                throw new InvalidOperationException("Arm controls changed during handoff");
            var rotation = Register(g);
            try
            {
                foreach (var key in keys)
                {
                    g.changeAmount.rot = RotationInput(key, joint);
                    add.Invoke(clock, new object[] { rotation, key[0] });
                }
            }
            finally { g.changeAmount.rot = Vector3.zero; }
            if (spatial)
                rotation.keyframes[0f].curve = AnimationCurve.EaseInOut(0, 0, 1, 1);
            ReadKeys(rotation, segments + 1);
        }
        Duration.SetValue(clock, 1.25f);
        if (spatial) ExportTracks();
        foreach (var step in PlayArm(keys.Select(k => k[0]).ToArray())) yield return step;
    }

    static Vector3 RotationInput(float[] key, int joint)
    {
        if (key.Length == 3)
        {
            if (!(Math.Abs(key[joint + 1]) <= 30)) throw new IOException("Invalid angle");
            return new Vector3(0, 0, key[joint + 1]);
        }
        int i = 1 + 4 * joint;
        var q = new Quaternion(key[i], key[i + 1], key[i + 2], key[i + 3]);
        if (!(Math.Abs(Quaternion.Dot(q, q) - 1) < 1e-5 && q.w >= Mathf.Cos(Mathf.PI / 12) - 1e-6f))
            throw new IOException("Invalid quaternion");
        return q.eulerAngles;
    }

    IEnumerable<object> PlayArm(float[] times)
    {
        Clock.Seek(.5f);
        foreach (var time in times)
        {
            Clock.Seek(time);
            yield return null;
            yield return end;
            Sample("arm_seek", time);
        }
        Clock.Seek(0);
        yield return null;
        yield return end;
        Sample("arm_start");
        Clock.Play();
        float limit = Time.realtimeSinceStartup + 8;
        do
        {
            yield return null;
            yield return end;
            if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                throw new TimeoutException("Arm playback stalled");
            Sample("arm_play");
        } while (Clock.playbackTime < 1);
        Clock.Stop();
        RestoreTrack();
        yield return null;
        yield return end;
        Sample("arm_restored");
    }

    void Sample(string stage, float? requested = null)
    {
        var joint = shoulder.transformTarget;
        Write("pose", "stage", stage, "pass", pass, "actor", actor.objectInfo.dicKey,
              "peer_wrist", peerWrist ? Vec(peerWrist.position) : null, "requested", requested, "clock", Clock.playbackTime,
              "duration", Clock.duration, "playing", Clock.isPlaying, "tracks", registry.Count,
              "guide", Vec(shoulder.changeAmount.rot), "local", Quat(joint.localRotation),
              "elbow_guide", elbow ? Vec(elbow.changeAmount.rot) : null,
              "elbow_local", elbow ? Quat(elbow.transformTarget.localRotation) : null,
              "elbow_position", elbow ? Vec(elbow.transformTarget.position) : null,
              "world", Matrix(joint.localToWorldMatrix), "wrist", Vec(wrist.position),
              "wrist_matrix", Matrix(wrist.localToWorldMatrix));
    }

    void RestoreTrack()
    {
        RestoreTimeline();
        if (haveShoulder) shoulder.changeAmount.rot = initial;
        if (elbow) elbow.changeAmount.rot = elbowInitial;
    }

    void RemoveOwnedTrack(Timeline.Interpolable track)
    {
        Timeline.Interpolable current;
        if (registry.TryGetValue(track.GetHashCode(), out current) && ReferenceEquals(current, track))
            typeof(Clock).GetMethod("RemoveInterpolable", Private).Invoke(clock, new object[] { track });
    }

    void RestoreTimeline(Timeline.Interpolable keep = null)
    {
        if (Clock.isPlaying) Clock.Pause();
        foreach (var track in owned)
            if (!ReferenceEquals(keep, track)) RemoveOwnedTrack(track);
        owned.RemoveAll(track => !ReferenceEquals(keep, track));
        Duration.SetValue(clock, duration);
        Clock.Seek(startTime);
    }

    void Cleanup()
    {
        if (haveCamera)
        {
            App.Instance.cameraCtrl.fieldOfView = cameraFov;
            App.Instance.cameraCtrl.targetPos = cameraTarget;
        }
        if (haveClock) RestoreTrack();
        // DeleteNode(node) leaves hashSelectNode intact. Deselect while UI is still alive.
        if (haveClock && App.Instance.treeNodeCtrl.selectNodes.Length > 0)
            App.Instance.treeNodeCtrl.SelectSingle(null, true);
        foreach (var person in new[] { actor, peer })
            if (person != null && person.treeNodeObject && App.Instance.dicObjectCtrl.ContainsValue(person))
                App.DeleteNode(person.treeNodeObject);
    }

    IEnumerable<object> CameraTrials()
    {
        var ctrl = App.Instance.cameraCtrl;
        cameraFov = ctrl.fieldOfView;
        cameraTarget = ctrl.targetPos;
        haveCamera = true;
        var points = Limbs.Select(name => Bone(name).guideObject.transformTarget).ToArray();
        foreach (string stage in new[] { "fixed", "zoom", "zoom_restore", "translate", "translate_restore" })
        {
            ctrl.fieldOfView = cameraFov + (stage == "zoom" ? 5 : 0);
            ctrl.targetPos = cameraTarget + (stage == "translate" ? Vector3.right * .1f : Vector3.zero);
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            var cam = Camera.main;
            var rect = cam.pixelRect;
            var bones = points.Select(t => Record("native_bone_name", t.name, "world_position", Vec(t.position),
                "viewport_xy_depth", Vec(cam.WorldToViewportPoint(t.position)),
                "pixel_xy_depth", Vec(cam.WorldToScreenPoint(t.position)))).ToArray();
            Write("camera", "snapshot_id", stage, "frame_index", Time.frameCount,
                  "target", Vec(ctrl.targetPos), "position", Vec(cam.transform.position),
                  "rotation", Quat(cam.transform.rotation), "world_to_camera", Matrix(cam.worldToCameraMatrix),
                  "projection", Matrix(cam.projectionMatrix), "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height },
                  "fov_deg", cam.fieldOfView, "near_u", cam.nearClipPlane, "far_u", cam.farClipPlane, "bones", bones);
        }
    }

    static object TransformValue(Transform t)
    {
        return Record("p", Vec(t.position), "q", Quat(t.rotation));
    }

    void MeasureIk(OCIChar.IKInfo item, string label, string stage, Vector3 position, Quaternion rotation)
    {
        var guide = item.guideObject;
        Write("ik", "case", label, "stage", stage, "bone", item.boneObject.name, "key", guide.dicKey,
              "raw_pos", Vec(guide.changeAmount.pos), "raw_rot", Vec(guide.changeAmount.rot),
              "requested_pos", Vec(position), "requested_q", Quat(rotation),
              "guide", TransformValue(guide.transformTarget), "solver", TransformValue(item.targetObject),
              "effector", TransformValue(item.boneObject),
              "left_shoulder", Vec(leftUpper.boneObject.position),
              "left_wrist", Vec(leftHand.boneObject.position),
              "left_wrist_target", Vec(leftHand.targetObject.position),
              "left_wrist_guide", Vec(leftHand.guideObject.transformTarget.position));
    }

    IEnumerable<object> BodyTrials(bool bendTrial)
    {
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
        for (int i = 0; i < actor.oiCharInfo.activeIK.Length; ++i) actor.oiCharInfo.activeIK[i] = true;
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
        for (int i = 0; i < 40; ++i) yield return null;
        yield return end;
        Write("ik_mode", "active", actor.oiCharInfo.activeIK, "ik", actor.oiCharInfo.enableIK,
              "solver", actor.finalIK.enabled, "fk", actor.oiCharInfo.enableFK);
        leftUpper = actor.listIKTarget.Single(x => x != null && x.boneObject && x.boneObject.name == "cf_j_arm00_L");
        leftHand = actor.listIKTarget.Single(x => x != null && x.boneObject && x.boneObject.name == "cf_j_hand_L");
        if (bendTrial)
        {
            foreach (var step in BendTrials()) yield return step;
            yield break;
        }
        foreach (var name in new[] { "cf_j_leg03_R", "cf_j_forearm01_L" })
        {
            var item = actor.listIKTarget.Single(x => x != null && x.boneObject && x.boneObject.name == name);
            var g = item.guideObject;
            bool leg = name == "cf_j_leg03_R";
            if (!actor.oiCharInfo.enableIK || !actor.finalIK.enabled || actor.oiCharInfo.enableFK ||
                !g.enablePos || (leg && !g.enableRot) || !item.targetObject || !g.transformTarget)
                throw new InvalidOperationException("IK target unavailable: " + name);
            var originalPos = g.changeAmount.pos;
            var originalRot = g.changeAmount.rot;
            var basis = g.parent && g.nonconnect ? g.parent : g.transformTarget.parent;
            var center = g.transformTarget.position;
            var orientation = g.transformTarget.rotation;
            foreach (int k in leg ? new[] { 0, 1, 2 } : new[] { 1, 0, 2 })
            {
                string label = leg ? "leg_" + "xyz"[k] : "arm_" + (k - 1);
                var axis = new[] { Vector3.right, Vector3.up, Vector3.forward }[k];
                var point = leg ? center : center + (k - 1) * new Vector3(.006f, .008f, .005f);
                var goal = leg ? Quaternion.AngleAxis(6, axis) * orientation : orientation;
                MeasureIk(item, label, "before", point, goal);
                try
                {
                    if (leg)
                        g.changeAmount.rot = (basis ? Quaternion.Inverse(basis.rotation) * goal : goal).eulerAngles;
                    else
                        g.changeAmount.pos = basis ? basis.InverseTransformPoint(point) : point;
                    for (int i = 1; i <= 90; ++i)
                    {
                        yield return null;
                        if (i == 1 || i == 15 || i == 45 || i == 90)
                        {
                            yield return end;
                            MeasureIk(item, label, "sample", point, goal);
                        }
                    }
                }
                finally
                {
                    if (leg) g.changeAmount.rot = originalRot;
                    else g.changeAmount.pos = originalPos;
                }
                for (int i = 0; i < 30; ++i) yield return null;
                yield return end;
                MeasureIk(item, label, "restore", center, orientation);
            }
        }
    }
}
