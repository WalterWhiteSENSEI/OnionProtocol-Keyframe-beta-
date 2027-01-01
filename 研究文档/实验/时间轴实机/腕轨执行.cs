using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Xml;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Clock = Timeline.Timeline;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    const float WristPause = .25f;

    sealed class WristEdit
    {
        public OCIChar Person;
        public string Path;
        public GuideObject Guide;
        public float Degrees;
        public Vector3 Start;
    }

    IEnumerable<WristEdit> WristDraft()
    {
        var document = new XmlDocument { XmlResolver = null };
        using (var reader = XmlReader.Create(Path.Combine(directory, "draft.xml"),
                   new XmlReaderSettings { ProhibitDtd = true, XmlResolver = null }))
            document.Load(reader);
        var root = document.DocumentElement;
        if (root.Name != "wrists" || root.ChildNodes.Count < 1 || root.ChildNodes.Count > 64)
            throw new IOException("Invalid wrist batch");
        foreach (XmlElement node in root.ChildNodes)
        {
            int key = int.Parse(node.GetAttribute("person"), CultureInfo.InvariantCulture);
            string path = node.GetAttribute("path");
            float degrees = Number(node, "degrees");
            if (node.Name != "track" || degrees == 0 || Math.Abs(degrees) > 30 ||
                (path != "cf_t_hand_R(work)" && path != "cf_t_hand_L(work)"))
                throw new IOException("Invalid wrist edit");
            var person = App.Instance.dicObjectCtrl[key] as OCIChar;
            if (person == null || !person.oiCharInfo.enableIK)
                throw new IOException("Expected an IK character");
            var guide = WristOf(person, path == "cf_t_hand_R(work)" ? 2 : 5).guideObject;
            if (!guide.enableRot || PathOf(guide.transformTarget, person.guideObject.transformTarget) != path)
                throw new IOException("IK wrist binding mismatch");
            yield return new WristEdit { Person = person, Guide = guide, Path = path,
                Degrees = degrees, Start = guide.changeAmount.rot };
        }
    }

    // Keep independent copies of the original values and curve tangents, including muted tracks.
    sealed class ProtectedTrack
    {
        readonly Timeline.Interpolable track;
        readonly bool enabled;
        readonly object[] values;
        readonly float[] times;
        readonly UnityEngine.Keyframe[][] curves;

        public ProtectedTrack(Timeline.Interpolable original)
        {
            track = original;
            enabled = track.enabled;
            times = track.keyframes.Keys.ToArray();
            values = track.keyframes.Values.Select(k => k.value).ToArray();
            curves = track.keyframes.Values.Select(k => k.curve.keys).ToArray();
        }

        public bool Unchanged(Dictionary<int, Timeline.Interpolable> tracks)
        {
            Timeline.Interpolable current;
            if (!tracks.TryGetValue(track.GetHashCode(), out current) || !ReferenceEquals(current, track) ||
                track.enabled != enabled || !track.keyframes.Keys.SequenceEqual(times)) return false;
            for (int i = 0; i < times.Length; ++i)
            {
                var k = track.keyframes[times[i]];
                if (!Equals(k.value, values[i]) || !k.curve.keys.SequenceEqual(curves[i])) return false;
            }
            return true;
        }
    }

    void AddWrist(WristEdit edit)
    {
        GuideObjectManager.Instance.selectObject = edit.Guide;
        var track = Register(edit.Guide);
        var initial = Quaternion.Euler(edit.Start);
        var peak = initial * Quaternion.AngleAxis(edit.Degrees, Vector3.right);
        foreach (float time in new[] { 0f, .5f, 1f })
            track.keyframes.Add(time, new Timeline.Keyframe(time == .5f ? peak : initial, track,
                AnimationCurve.EaseInOut(0, 0, 1, 1)));
        Write("wrist_added", "person", actor.objectInfo.dicKey, "path", edit.Path, "degrees", edit.Degrees,
            "initial", Quat(initial), "peak", Quat(peak), "tracks", registry.Count, "keys", Keys(track));
    }

    static object DesktopHandState(OCIChar.IKInfo hand)
    {
        return Record("guide", hand.guideObject.dicKey, "input", Vec(hand.guideObject.changeAmount.rot),
            "target", Quat(hand.targetObject.rotation), "bone", Quat(hand.boneObject.rotation));
    }

    IEnumerable<object> PauseWrist()
    {
        if (Clock.isPlaying) Clock.Stop();
        Clock.Seek(WristPause);
        for (int i = 0; i < 5; ++i) yield return null;
        yield return end;
        if (Clock.playbackTime != WristPause || Clock.isPlaying) throw new IOException("Cannot pause wrist trial");
    }

    IEnumerable<object> WristTrial()
    {
        var app = App.Instance;
        var previous = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var slots = (ViewData[])app.sceneInfo.cameraData.Clone();
        var source = Path.Combine(directory, "source.png");
        var result = Path.Combine(directory, "edited.png");
        if (File.Exists(result)) throw new IOException("Wrist output already exists");
        try
        {
            CardReceipt("source", source);
            if (!app.LoadScene(source)) throw new IOException("Cannot load wrist card");
            for (int i = 0; i < 90; ++i) yield return null;
            yield return end;
            registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
                .GetField("_interpolables", Private).GetValue(clock);
            if (Clock.duration <= 1f) throw new IOException("Wrist playback requires a duration over one second");
            float loadedDuration = Clock.duration;
            foreach (var step in PauseWrist()) yield return step;
            var edits = WristDraft().ToList();
            var originals = registry.Values.Select(t => new ProtectedTrack(t)).ToArray();
            // The job owns the whole isolated scene for cleanup, but rollback only owns its suffix.
            owned.AddRange(registry.Values);
            var people = app.dicObjectCtrl.Values.OfType<OCIChar>().OrderBy(p => p.objectInfo.dicKey).ToArray();
            var hands = people.SelectMany(p => new[] { WristOf(p, 2), WristOf(p, 5) }).ToArray();
            var inputs = hands.Select(h => Quaternion.Euler(h.guideObject.changeAmount.rot)).ToArray();
            Write("wrist_paused", "clock", Clock.playbackTime, "duration", loadedDuration,
                "owners", people.Select(p => p.objectInfo.dicKey).ToArray(),
                "tracks", registry.Count, "hands", hands.Select(DesktopHandState).ToArray());
            string status = "saved";
            int frames = 0;
            foreach (var edit in edits)
            {
                actor = edit.Person;
                app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
                for (int i = 0; i < 5; ++i) yield return null;
                yield return end;
                if (Cancelled()) { status = "cancelled"; break; }
                try { AddWrist(edit); }
                catch (RotationConflict) { status = "conflict"; break; }
            }
            GuideObjectManager.Instance.selectObject = null;
            app.treeNodeCtrl.SelectSingle(null, true);
            int added = owned.Count - originals.Length;
            if (status == "saved")
            {
                Clock.Seek(0);
                for (int i = 0; i < 5; ++i) yield return null;
                Clock.Play();
                float limit = Time.realtimeSinceStartup + 8;
                do
                {
                    yield return null;
                    yield return end;
                    if (Cancelled()) { status = "cancelled"; break; }
                    if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                        throw new IOException("Wrist playback stalled");
                    ++frames;
                    Write("wrist_frame", "clock", Clock.playbackTime, "playing", Clock.isPlaying,
                        "tracks", registry.Count, "hands", hands.Select(DesktopHandState).ToArray());
                } while (Clock.playbackTime < 1);
                foreach (var step in PauseWrist()) yield return step;
                if (Cancelled()) status = "cancelled";
            }
            if (status != "saved")
            {
                for (int i = owned.Count - 1; i >= originals.Length; --i)
                {
                    Write("wrist_removing", "hash", owned[i].GetHashCode(), "tracks", registry.Count);
                    RemoveOwnedTrack(owned[i]);
                    owned.RemoveAt(i);
                }
                for (int i = 0; i < added; ++i) edits[i].Guide.changeAmount.rot = edits[i].Start;
                foreach (var step in PauseWrist()) yield return step;
            }
            bool intact = originals.All(track => track.Unchanged(registry)) && Clock.duration == loadedDuration &&
                registry.Count == owned.Count;
            bool restored = status != "saved" && intact && registry.Count == originals.Length &&
                hands.Select((h, i) => Math.Abs(Quaternion.Dot(inputs[i],
                    Quaternion.Euler(h.guideObject.changeAmount.rot))) > .999999f).All(v => v);
            if (!intact || (status != "saved" && !restored))
                throw new IOException("Original wrist state changed");
            if (status == "saved")
            {
                foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
                app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
                if (!app.sceneInfo.Save(result)) throw new IOException("Wrist save failed");
                CardReceipt("saved", result);
            }
            Write("wrist_result", "status", status, "added", added, "before", originals.Length,
                "tracks", registry.Count, "clock", Clock.playbackTime, "duration", Clock.duration,
                "restored", restored, "protected", intact, "frames", frames, "hands", hands.Select(DesktopHandState).ToArray());
        }
        finally
        {
            try { ClearJoint(null); }
            finally
            {
                app.sceneInfo.cameraSaveData = saved;
                app.sceneInfo.cameraData = slots;
                app.cameraCtrl.Import(previous);
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
    }
}
