using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Xml;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;
using App = Studio.Studio;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    string pass = "direct";
    OCIChar peer;
    Transform peerWrist;
    byte[] exportedSingle;

    ObjectCtrlInfo Selected()
    {
        return (ObjectCtrlInfo)typeof(Clock).GetField("_selectedOCI", Private).GetValue(clock);
    }

    void ExportTracks()
    {
        if (Selected() != actor || registry.Count != 2 || Clock.isPlaying)
            throw new InvalidOperationException("Unexpected export state");
        var single = Path.Combine(directory, "arm-single.xml");
        var scene = Path.Combine(directory, "arm-scene.xml");
        typeof(Clock).GetMethod("SaveSingle", Private).Invoke(clock, new object[] { single });
        exportedSingle = File.ReadAllBytes(single);
        using (var output = new XmlTextWriter(scene, Encoding.UTF8))
        {
            output.WriteStartElement("root");
            typeof(Clock).GetMethod("SceneWrite", Private).Invoke(clock, new object[] { "", output });
            output.WriteEndElement();
        }
        TrackSnapshot("export");
    }

    void TrackSnapshot(string stage)
    {
        var records = new List<object>();
        foreach (var track in registry.Values)
        {
            var guide = track.parameter as GuideObject;
            if (track.oci != actor || track.owner != "Timeline" || track.id != "guideObjectRot" ||
                !track.enabled || (guide != shoulder && guide != elbow))
                throw new InvalidOperationException("Unexpected loaded track or owner");
            if (!owned.Contains(track)) owned.Add(track);
            var root = actor.guideObject.transformTarget;
            var path = PathOf(guide.transformTarget, root);
            if (root.Find(path) != guide.transformTarget) throw new InvalidOperationException("Ambiguous path");
            records.Add(Record("guide", guide.dicKey, "actor", track.oci.objectInfo.dicKey,
                "path", path, "hash", track.GetHashCode(), "owner", track.owner, "model", track.id,
                "enabled", track.enabled, "keys", Keys(track)));
        }
        var selected = Selected();
        Write("snapshot", "stage", stage, "tracks", records, "duration", Clock.duration,
            "playing", Clock.isPlaying, "clock", Clock.playbackTime,
            "selected", selected == null ? (int?)null : selected.objectInfo.dicKey,
            "object_order", App.Instance.dicObjectCtrl.Keys.OrderBy(key => key).ToArray());
    }

    // Only the pair exported by this probe is admitted. Check both destination
    // Guides before calling Timeline, which otherwise skips occupied tracks.
    bool ImportPair(string stage)
    {
        if (Selected() != actor || Clock.isPlaying || registry.Count != owned.Count ||
            !actor.oiCharInfo.enableFK || actor.oiCharInfo.enableIK || !actor.fkCtrl.enabled ||
            actor.finalIK.enabled || !FKCtrl.parts.Where((x, i) => actor.oiCharInfo.activeFK[i])
                .SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }))
            throw new InvalidOperationException("Unexpected destination");
        var path = Path.Combine(directory, "arm-single.xml");
        if (!File.ReadAllBytes(path).SequenceEqual(exportedSingle)) throw new IOException("Export changed");
        var doc = new XmlDocument();
        using (var stream = new MemoryStream(exportedSingle)) doc.Load(stream);
        var root = actor.guideObject.transformTarget;
        var model = RotationModel();
        var pending = new Dictionary<int, GuideObject>();
        foreach (XmlElement node in doc.DocumentElement.ChildNodes)
        {
            var guide = model.readParameterFromXml(actor, node) as GuideObject;
            if (node.Name != "interpolable" || node.GetAttribute("id") != model.id ||
                node.GetAttribute("owner") != model.owner || node.GetAttribute("enabled") != "true" ||
                node.ChildNodes.Count != 33 || (guide != shoulder && guide != elbow) ||
                !guide.enableRot || PathOf(guide.transformTarget, root) != node.GetAttribute("guideObjectPath"))
                throw new InvalidOperationException("Unexpected XML track or target");
            var candidate = new Timeline.Interpolable(actor, guide, model);
            pending.Add(candidate.GetHashCode(), guide);
        }
        if (pending.Count != 2 || !pending.ContainsValue(shoulder) || !pending.ContainsValue(elbow))
            throw new InvalidOperationException("Expected the complete shoulder/elbow pair");
        var conflicts = pending.Where(p => registry.ContainsKey(p.Key)).Select(p => p.Value.dicKey).ToArray();
        Write("preflight", "stage", stage, "actor", actor.objectInfo.dicKey,
              "guides", pending.Values.Select(g => g.dicKey).ToArray(), "conflicts", conflicts);
        if (conflicts.Length != 0)
        {
            TrackSnapshot(stage);
            return false;
        }
        var before = registry.Keys.ToArray();
        try
        {
            typeof(Clock).GetMethod("LoadSingle", Private).Invoke(clock, new object[] { path });
            foreach (var pair in pending)
            {
                var track = registry[pair.Key];
                if (!ReferenceEquals(track.parameter, pair.Value) || track.keyframes.Count != 33)
                    throw new InvalidOperationException("Partial import");
            }
            TrackSnapshot(stage);
            return true;
        }
        catch
        {
            foreach (int id in registry.Keys.Except(before).ToArray())
            {
                var track = registry[id];
                typeof(Clock).GetMethod("RemoveInterpolable", Private).Invoke(clock, new object[] { track });
                owned.Remove(track);
            }
            throw;
        }
    }

    void SwitchActor(OCIChar target, OCIChar other)
    {
        actor = target;
        peer = other;
        peerWrist = peer.listBones.Single(b => b != null && b.guideObject &&
            b.guideObject.transformTarget && b.guideObject.transformTarget.name == Limbs[2]).guideObject.transformTarget;
        BindArm();
        var joint = Bone(Limbs[1]);
        elbow = joint.guideObject;
        elbowInitial = elbow.changeAmount.rot;
        if (!joint.active || !elbow.enableRot || elbow.transformTarget.parent != shoulder.transformTarget ||
            wrist.parent != elbow.transformTarget || initial != Vector3.zero || elbowInitial != Vector3.zero)
            throw new InvalidOperationException("Destination is not a neutral body chain");
        Sample("baseline");
    }

    void ConflictTrial()
    {
        var track = Register(shoulder);
        var add = typeof(Clock).GetMethod("AddKeyframe", Private);
        try
        {
            int attempt = 0;
            foreach (var time in new[] { .5f, .5f, .50000006f, .50001f })
            {
                shoulder.changeAmount.rot = Vector3.right * (++attempt * 2f);
                add.Invoke(clock, new object[] { track, time });
                Write("collision", "requested", time, "input", Vec(shoulder.changeAmount.rot),
                      "guide", shoulder.dicKey, "keys", Keys(track));
            }
        }
        finally { shoulder.changeAmount.rot = initial; }
        TrackSnapshot("before_conflict");
        if (ImportPair("blocked")) throw new InvalidOperationException("Missed an existing track");
        // Unprotected control, on a disposable actor only.
        typeof(Clock).GetMethod("LoadSingle", Private).Invoke(clock,
            new object[] { Path.Combine(directory, "arm-single.xml") });
        TrackSnapshot("conflict");
        Write("retained", "same_instance", registry.Values.Any(t => ReferenceEquals(t, track)));
    }

    IEnumerable<object> ReloadTrials(string card)
    {
        if (registry.Count != 0) throw new InvalidOperationException("Direct tracks still present");
        var source = actor;
        peer = AddObjectFemale.Add(card);
        var second = peer;
        App.Instance.treeNodeCtrl.SelectSingle(second.treeNodeObject, true);
        for (int i = 0; i < 45; ++i) yield return null;
        actor = second;
        peer = source;
        actor.guideObject.changeAmount.pos = new Vector3(1.25f, 0, .15f);
        actor.guideObject.changeAmount.rot = new Vector3(0, 20, 0);
        EnableBody();
        for (int i = 0; i < 45; ++i) yield return null;
        yield return end;
        pass = "single";
        SwitchActor(second, source);
        GuideObjectManager.Instance.selectObject = shoulder;
        for (int i = 0; i < 3; ++i) yield return null;
        ConflictTrial();
        RestoreTrack();
        for (int i = 0; i < 5; ++i) yield return null;
        yield return end;
        Sample("conflict_restored");
        if (registry.Count != 0) throw new InvalidOperationException("Conflict cleanup failed");
        if (!ImportPair("single")) throw new InvalidOperationException("Unexpected conflict");
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        TrackSnapshot("single_ready");
        Duration.SetValue(clock, 1.25f);
        foreach (var step in Replay()) yield return step;

        // Keep the second actor selected while loading the scene's sorted object index.
        pass = "scene";
        SwitchActor(source, second);
        if (registry.Count != 0 || Selected() != second)
            throw new InvalidOperationException("Expected the second actor selected without tracks");
        foreach (var step in ReadSceneXml("arm-scene.xml")) yield return step;
        TrackSnapshot("scene");
        if (Clock.isPlaying) Clock.Stop();
        shoulder.changeAmount.rot = initial;
        elbow.changeAmount.rot = elbowInitial;
        SavePair("arm-card.png");
        foreach (var step in Replay()) yield return step;

        pass = "card";
        if (registry.Count != 0 || !App.Instance.LoadScene(Path.Combine(directory, "arm-card.png")))
            throw new InvalidOperationException("Studio card load failed");
        var people = App.Instance.dicObjectCtrl.OrderBy(p => p.Key).Select(p => (OCIChar)p.Value).ToArray();
        if (people.Length != 2 || people.Any(p => ReferenceEquals(p, source) || ReferenceEquals(p, second)))
            throw new InvalidOperationException("Expected two newly loaded characters");
        actor = people[0];
        peer = people[1];
        haveShoulder = false;
        elbow = null;
        for (int i = 0; i < 90; ++i) yield return null;
        yield return end;
        if (Clock.isPlaying) Clock.Stop();
        Write("card_loaded", "actors", people.Select(p => p.objectInfo.dicKey).ToArray(),
            "tracks", registry.Count, "duration", Clock.duration,
            "shoulder", Vec(Bone(Limbs[0]).guideObject.changeAmount.rot),
            "elbow", Vec(Bone(Limbs[1]).guideObject.changeAmount.rot));
        // SceneLoad evaluates t=0. Reset only the two captured Guides for the
        // independent neutral-chain measurement before replay.
        Bone(Limbs[0]).guideObject.changeAmount.rot = initial;
        Bone(Limbs[1]).guideObject.changeAmount.rot = elbowInitial;
        yield return null;
        yield return end;
        SwitchActor(people[0], people[1]);
        TrackSnapshot("card");
        foreach (var step in Replay()) yield return step;
        App.Instance.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
        App.DeleteNode(peer.treeNodeObject);
        peer = null;
        peerWrist = null;
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
    }

    IEnumerable<object> ReadSceneXml(string filename)
    {
        if (registry.Count != 0 || Clock.isPlaying)
            throw new InvalidOperationException("Scene XML requires an empty paused timeline");
        var document = new XmlDocument();
        document.Load(Path.Combine(directory, filename));
        var load = typeof(Clock).GetMethod("SceneLoad", Private, null,
            new[] { typeof(string), typeof(XmlNode) }, null);
        load.Invoke(clock, new object[] { "", document.DocumentElement });
        for (int i = 0; i < 35; ++i) yield return null;
        yield return end;
    }

    void SavePair(string filename)
    {
        if (App.Instance.dicObjectCtrl.Count != 2 || registry.Count != 2 || Clock.isPlaying)
            throw new InvalidOperationException("Expected a stopped two-actor scene and two tracks");
        var folder = Path.Combine(directory, "UserData/studio/scene");
        if (Directory.Exists(folder) && Directory.GetFiles(folder, "*.png").Length != 0)
            throw new InvalidOperationException("Expected a fresh scene folder");
        App.Instance.SaveScene();
        var saved = Path.Combine(directory, filename);
        File.Copy(Directory.GetFiles(folder, "*.png").Single(), saved);
        Write("card_saved", "bytes", new FileInfo(saved).Length.ToString(),
            "actors", App.Instance.dicObjectCtrl.Count, "tracks", registry.Count);
    }

    IEnumerable<object> DraftTrial()
    {
        pass = "draft";
        if (!App.Instance.LoadScene(Path.Combine(directory, "source.png")))
            throw new InvalidOperationException("Cannot load verified input card");
        var people = App.Instance.dicObjectCtrl.OrderBy(p => p.Key).Select(p => (OCIChar)p.Value).ToArray();
        if (people.Length != 2) throw new InvalidOperationException("Wrong card object count");
        actor = people[0];
        peer = people[1];
        for (int i = 0; i < 90; ++i) yield return null;
        yield return end;
        if (Clock.isPlaying) Clock.Stop();
        Write("card_loaded", "actors", people.Select(p => p.objectInfo.dicKey).ToArray(),
            "tracks", registry.Count, "duration", Clock.duration,
            "shoulder", Vec(Bone(Limbs[0]).guideObject.changeAmount.rot),
            "elbow", Vec(Bone(Limbs[1]).guideObject.changeAmount.rot));
        Bone(Limbs[0]).guideObject.changeAmount.rot = Vector3.zero;
        Bone(Limbs[1]).guideObject.changeAmount.rot = Vector3.zero;
        yield return null;
        yield return end;
        SwitchActor(people[0], people[1]);
        TrackSnapshot("original");
        if (owned.Count != 2 || owned.Any(t => t.keyframes.Count != 33))
            throw new InvalidOperationException("Missing source pair");
        var original = owned.ToArray();
        RestoreTrack();
        foreach (var step in ReadSceneXml("draft.xml")) yield return step;
        TrackSnapshot("draft");
        if (Clock.isPlaying) Clock.Stop();
        foreach (var sourceTrack in original)
        {
            var updated = registry[sourceTrack.GetHashCode()];
            if (updated.keyframes.Count != 33 || !ReferenceEquals(updated.parameter, sourceTrack.parameter))
                throw new InvalidOperationException("Draft binding changed");
            for (int i = 0; i <= 32; ++i)
            {
                var expected = sourceTrack.keyframes[(i == 16 ? 15 : i) / 32f];
                var current = updated.keyframes[i / 32f];
                if (!current.value.Equals(expected.value) ||
                    !current.curve.keys.SequenceEqual(sourceTrack.keyframes[i / 32f].curve.keys))
                    throw new InvalidOperationException("Unexpected change outside the two requested key values");
            }
        }
        shoulder.changeAmount.rot = initial;
        elbow.changeAmount.rot = elbowInitial;
        SavePair("edited.png");
        foreach (var step in Replay()) yield return step;
    }

    IEnumerable<object> Replay()
    {
        if (registry.Count != 2 || Clock.duration != 1.25f || !actor.oiCharInfo.enableFK ||
            actor.oiCharInfo.enableIK || !actor.fkCtrl.enabled || actor.finalIK.enabled ||
            !FKCtrl.parts.Where((x, i) => actor.oiCharInfo.activeFK[i]).SequenceEqual(
                new[] { OIBoneInfo.BoneGroup.Body }))
            throw new InvalidOperationException("Incomplete replay or wrong body mode");
        var track = registry.Values.Single(t => ReferenceEquals(t.parameter, shoulder));
        if (!registry.Values.Any(t => ReferenceEquals(t.parameter, elbow)) || track.keyframes.Count != 33)
            throw new InvalidOperationException("Missing shoulder/elbow binding");
        foreach (var step in PlayArm(track.keyframes.Keys.ToArray())) yield return step;
    }

    void FormatTrials()
    {
        var cam = Camera.main;
        var original = cam.pixelRect;
        float aspect = cam.aspect;
        var bones = Limbs.Select(name => Bone(name).guideObject.transformTarget).ToArray();
        var points = bones.Select(b => b.position).ToList();
        points.Add(2f * cam.transform.position - wrist.position);
        var names = Limbs.Concat(new[] { "reflected_wrist" }).ToArray();
        int unit = (int)Mathf.Min(original.width / 4, original.height / 3);
        try
        {
            foreach (int width in new[] { 0, 4 * unit, 3 * unit, 0 })
            {
                cam.pixelRect = width == 0 ? original : new Rect(original.x + (original.width - width) / 2,
                    original.y + (original.height - 3 * unit) / 2, width, 3 * unit);
                cam.aspect = width == 0 ? aspect : (float)width / (3 * unit);
                var rect = cam.pixelRect;
                var samples = points.Select((p, i) => Record("native_bone_name", names[i],
                    "world_position", Vec(p), "viewport_xy_depth", Vec(cam.WorldToViewportPoint(p)),
                    "pixel_xy_depth", Vec(cam.WorldToScreenPoint(p)))).ToArray();
                Write("format", "snapshot_id", width.ToString(), "frame_index", Time.frameCount,
                    "world_to_camera", Matrix(cam.worldToCameraMatrix), "projection", Matrix(cam.projectionMatrix),
                    "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height }, "aspect", cam.aspect,
                    "near_u", cam.nearClipPlane, "far_u", cam.farClipPlane, "bones", samples);
            }
        }
        finally
        {
            cam.pixelRect = original;
            cam.aspect = aspect;
        }
    }

    IEnumerable<object> BendTrials()
    {
        var forearm = actor.listIKTarget.Single(x => x != null && x.boneObject && x.boneObject.name == "cf_j_forearm01_L");
        var hand = leftHand.guideObject;
        var hint = forearm.guideObject;
        if (!hand.enablePos || !hint.enablePos || !actor.finalIK.enabled || actor.oiCharInfo.enableFK)
            throw new InvalidOperationException("Left arm IK unavailable");
        var originalHand = hand.changeAmount.pos;
        var originalHint = hint.changeAmount.pos;
        var handBasis = hand.parent && hand.nonconnect ? hand.parent : hand.transformTarget.parent;
        var hintBasis = hint.parent && hint.nonconnect ? hint.parent : hint.transformTarget.parent;
        var origin = hand.transformTarget.position;
        var center = hint.transformTarget.position;
        var orientation = hint.transformTarget.rotation;
        var toward = (leftUpper.boneObject.position - origin).normalized;
        foreach (int milliUnits in new[] { 20, 60 })
        {
            var goal = origin + toward * (milliUnits * .001f);
            string group = "bend_" + milliUnits;
            MeasureIk(forearm, group, "before", center, orientation);
            try
            {
                hand.changeAmount.pos = handBasis ? handBasis.InverseTransformPoint(goal) : goal;
                for (int i = 0; i < 45; ++i) yield return null;
                yield return end;
                Write("wrist_goal", "case", group, "requested", Vec(goal), "initial", Vec(origin),
                    "axis", Vec(toward), "input", Vec(hand.changeAmount.pos));
                foreach (int sign in new[] { 0, -1, 1 })
                {
                    var target = center + sign * new Vector3(.006f, .008f, .005f);
                    hint.changeAmount.pos = hintBasis ? hintBasis.InverseTransformPoint(target) : target;
                    for (int i = 1; i <= 90; ++i)
                    {
                        yield return null;
                        if (i == 1 || i == 45 || i == 90)
                        {
                            yield return end;
                            MeasureIk(forearm, group + "_" + sign, "sample", target, orientation);
                        }
                    }
                }
            }
            finally
            {
                hint.changeAmount.pos = originalHint;
                hand.changeAmount.pos = originalHand;
            }
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            MeasureIk(forearm, group, "restore", center, orientation);
        }
    }
}
