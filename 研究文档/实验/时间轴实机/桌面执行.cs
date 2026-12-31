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
using Editor = KK_Plugins.MaterialEditor.SceneController;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    static float Number(XmlElement node, string name)
    {
        float value = float.Parse(node.GetAttribute(name), NumberStyles.Float, CultureInfo.InvariantCulture);
        if (float.IsNaN(value) || float.IsInfinity(value)) throw new IOException("Non-finite " + name);
        return value;
    }

    // Keep the original Keyframe objects, including their native curves, until the whole edit succeeds.
    sealed class DesktopTrack
    {
        public readonly Timeline.Interpolable Track;
        public readonly KeyValuePair<float, Timeline.Keyframe>[] Before;
        public readonly SortedList<float, Timeline.Keyframe> After = new SortedList<float, Timeline.Keyframe>();

        public DesktopTrack(Timeline.Interpolable track)
        {
            Track = track;
            Before = track.keyframes.ToArray();
        }

        public void Apply()
        {
            foreach (var key in After) Track.keyframes[key.Key] = key.Value;
        }

        public void Restore()
        {
            Track.keyframes.Clear();
            foreach (var key in Before) Track.keyframes.Add(key.Key, key.Value);
        }
    }

    static AnimationCurve DesktopCurve(XmlElement frame)
    {
        var keys = frame.ChildNodes.Cast<XmlElement>().Select(node =>
        {
            if (node.Name != "curveKeyframe") throw new IOException("Invalid curve element");
            return new UnityEngine.Keyframe(Number(node, "time"), Number(node, "value"),
                                           Number(node, "inTangent"), Number(node, "outTangent"));
        }).ToArray();
        if (keys.Length < 2 || keys[0].time != 0 || keys[0].value != 0 ||
            keys[keys.Length - 1].time != 1 || keys[keys.Length - 1].value != 1)
            throw new IOException("Unexpected curve endpoints");
        for (int i = 1; i < keys.Length; ++i)
            if (keys[i].time <= keys[i-1].time) throw new IOException("Curve times must increase");
        return new AnimationCurve(keys);
    }

    // Bind by Studio dictionary rank and full path. Tree order differs on this card.
    List<DesktopTrack> ReadDesktopKeys(bool pair, bool motion, bool follow, float peak, bool reloaded = false)
    {
        var document = new XmlDocument { XmlResolver = null };
        document.Load(Path.Combine(directory, "draft.xml"));
        if (document.DocumentElement.Name != "root" || Number(document.DocumentElement, "duration") != Clock.duration)
            throw new IOException("Draft duration mismatch");
        var objects = App.Instance.dicObjectCtrl.OrderBy(k => k.Key).Select(k => k.Value).ToArray();
        var edits = new List<DesktopTrack>();
        var bound = new HashSet<Timeline.Interpolable>();
        int changes = 0;
        foreach (XmlElement node in document.DocumentElement.ChildNodes)
        {
            string id = node.GetAttribute("id");
            bool spectator = follow && id == "cameraORot";
            bool origin = follow && id == "cameraOPos";
            bool camera = (pair && id == "cameraFOV") || spectator || origin;
            OCIChar person = null;
            Timeline.Interpolable track;
            if (camera)
            {
                if (node.HasAttribute("objectIndex")) throw new IOException("Expected a global camera track");
                track = registry.Values.Single(t => t.oci == null && t.id == id);
                if ((origin || spectator) && !track.keyframes.ContainsKey(OutsideKeyTime))
                    throw new IOException("Missing camera key outside the edit interval");
            }
            else
            {
                int index = int.Parse(node.GetAttribute("objectIndex"), CultureInfo.InvariantCulture);
                person = objects[index] as OCIChar;
                if (person == null || id != "guideObjectRot") throw new IOException("Unexpected track type");
                var guide = Limbs.Take(2).Select(n => BodyGuide(person, n)).Single(g =>
                    PathOf(g.transformTarget, person.guideObject.transformTarget) == node.GetAttribute("guideObjectPath"));
                track = registry.Values.Single(t => t.oci == person && ReferenceEquals(t.parameter, guide));
            }
            if (node.Name != "interpolable" || node.GetAttribute("owner") != "Timeline" ||
                node.GetAttribute("enabled") != "true" || !track.enabled || track.id != id ||
                track.owner != "Timeline" || !bound.Add(track))
                throw new IOException("Ambiguous or incomplete draft binding");
            var edit = new DesktopTrack(track);
            float previous = -1;
            foreach (XmlElement frame in node.ChildNodes)
            {
                float time = Number(frame, "time");
                bool outside = (origin || spectator) && time == OutsideKeyTime;
                if (frame.Name != "keyframe" || time < 0 || (time > 1 && !outside) || time <= previous)
                    throw new IOException("Invalid key time or order");
                previous = time;
                Timeline.Keyframe original;
                bool exists = track.keyframes.TryGetValue(time, out original);
                bool preserve = spectator || outside;
                if (!exists && (!motion || reloaded || preserve)) throw new IOException("Key time mismatch");
                object value;
                if (origin)
                    value = new Vector3(Number(frame, "valueX"), Number(frame, "valueY"), Number(frame, "valueZ"));
                else if (id == "cameraFOV")
                {
                    float fov = Number(frame, "value");
                    if (fov < 20 || fov > 50) throw new IOException("Invalid FOV edit");
                    value = fov;
                }
                else
                {
                    var q = new Quaternion(Number(frame, "valueX"), Number(frame, "valueY"),
                                           Number(frame, "valueZ"), Number(frame, "valueW"));
                    if ((!exists || !q.Equals((Quaternion)original.value)) &&
                        (Quaternion.Angle(q, Quaternion.identity) > 30.001f || Math.Abs(Quaternion.Dot(q, q) - 1f) >= .0001f))
                        throw new IOException("Out-of-range rotation");
                    value = q;
                }
                bool changed = !exists || !value.Equals(original.value);
                if (changed && (reloaded || preserve || (!motion && (time != peak || (!pair && person != actor))) ||
                                (motion && (time == 0 || time == 1))))
                    throw new IOException("Out-of-scope key or reload mismatch");
                var curve = motion ? DesktopCurve(frame) : original.curve;
                if ((reloaded || preserve) && !curve.keys.SequenceEqual(original.curve.keys))
                    throw new IOException("Protected or reloaded curve mismatch");
                if (changed) ++changes;
                edit.After.Add(time, preserve || (!changed && !motion) ? original : new Timeline.Keyframe(value, track, curve));
            }
            if (track.keyframes.Keys.Any(t => !edit.After.ContainsKey(t)) ||
                (motion && !spectator && (!edit.After.ContainsKey(0f) || !edit.After.ContainsKey(peak) || !edit.After.ContainsKey(1f))))
                throw new IOException("Draft omits existing or required keys");
            edits.Add(edit);
        }
        if ((!motion && changes != (pair ? 5 : 2)) || registry.Count != bound.Count)
            throw new IOException("Incomplete desktop edit");
        return edits;
    }

    void DesktopFrame(string stage)
    {
        var cam = Camera.main;
        var rect = cam.pixelRect;
        var tip = BodyGuide(actor, Limbs[2]).transformTarget;
        if (stage == "original")
        {
            Write("desktop_camera", "camera", cam.GetInstanceID(), "world_to_camera", Matrix(cam.worldToCameraMatrix),
                "projection", Matrix(cam.projectionMatrix), "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height });
        }
        Write(stage == "reloaded" ? "reload_pose" : "desktop_frame",
            "stage", stage, "clock", Clock.playbackTime, "playing", Clock.isPlaying,
            "guides", new[] { actor, peer }.SelectMany(p => Limbs.Take(2)
                .Select(n => Quat(Quaternion.Euler(BodyGuide(p, n).changeAmount.rot)))).ToArray(),
            "wrists", new[] { actor, peer }.Select(p => Vec(BodyGuide(p, Limbs[2]).transformTarget.position)).ToArray(),
            "camera", cam.GetInstanceID(), "active", cam == App.Instance.cameraCtrl.mainCmaera && cam.isActiveAndEnabled,
            "pixel", Vec(cam.WorldToScreenPoint(tip.position)), "tracks", registry.Count,
            "second_pixel", Vec(cam.WorldToScreenPoint(BodyGuide(peer, Limbs[2]).transformTarget.position)),
            "fov", cam.fieldOfView, "controller_fov", App.Instance.cameraCtrl.fieldOfView,
            "origin", Vec(App.Instance.cameraCtrl.targetPos), "position", Vec(cam.transform.position),
            "rotation", Quat(cam.transform.rotation), "world_to_camera", Matrix(cam.worldToCameraMatrix),
            "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height },
            "projection", Matrix(cam.projectionMatrix));
    }

    bool Cancelled()
    {
        return File.Exists(Path.Combine(directory, "cancel"));
    }

    IEnumerable<object> LoadDesktopCard(string path, bool pair, bool follow)
    {
        var app = App.Instance;
        if (!app.LoadScene(path)) throw new IOException("Cannot load desktop card");
        for (int i = 0; i < 90; ++i) yield return null;
        yield return end;
        registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
            .GetField("_interpolables", Private).GetValue(clock);
        if (Clock.isPlaying) Clock.Stop();
        var objects = app.dicObjectCtrl.Values;
        int expectedTracks = follow ? 7 : (pair ? 5 : 3);
        if (objects.Count != (pair ? 2 : 5) || registry.Count != expectedTracks || Clock.duration != 1.25f)
            throw new IOException("Unexpected calibration card");
        var people = objects.OfType<OCIChar>().OrderBy(c => c.objectInfo.dicKey).ToArray();
        if (people.Length != 2) throw new IOException("Expected two actors");
        actor = people[0];
        peer = people[1];
    }

    IEnumerable<object> SeekDesktop(float time, string stage)
    {
        Clock.Seek(time);
        for (int i = 0; i < 4; ++i) yield return null;
        yield return end;
        DesktopFrame(stage);
    }

    IEnumerable<object> DesktopTrial()
    {
        var app = App.Instance;
        var previous = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var slots = (ViewData[])app.sceneInfo.cameraData.Clone();
        var source = Path.Combine(directory, "source.png");
        var result = Path.Combine(directory, "edited.png");
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        bool pair = File.Exists(Path.Combine(directory, "pair"));
        var marker = Path.Combine(directory, "motion");
        bool motion = File.Exists(marker);
        bool follow = File.Exists(Path.Combine(directory, "follow"));
        if (follow && !motion) throw new IOException("Camera follow requires motion");
        float peak = motion ? float.Parse(File.ReadAllText(marker), NumberStyles.Float, CultureInfo.InvariantCulture) : .5f;
        if (motion && (!pair || !(peak > 0 && peak < 1))) throw new IOException("Invalid motion request");
        bool interrupted = false;
        List<DesktopTrack> pending = null;
        PersistenceState("before");
        if (!editor || app.sceneInfo.dicObject.Count != 0 || File.Exists(result))
            throw new InvalidOperationException("Expected an empty isolated Studio job");
        try
        {
            if (Cancelled()) throw new OperationCanceledException();
            CardReceipt("source", source);
            foreach (var step in LoadDesktopCard(source, pair, follow)) yield return step;
            if (pair)
            {
                MeasurePair(actor, "loaded");
                MeasurePair(peer, "loaded");
            }
            else
            {
                var objects = app.dicObjectCtrl.Values;
                if (actor.guideObject.transformTarget.position != Vector3.zero) throw new IOException("Wrong actor");
                outer = objects.OfType<OCIItem>().Single(c => c.parentInfo == null);
                sceneCube = objects.OfType<OCIItem>().Single(c => c.parentInfo == outer);
                sceneSpot = objects.OfType<OCILight>().Single(c => c.parentInfo == sceneCube);
                editor = UnityEngine.Object.FindObjectOfType<Editor>();
                JointState("source", editor);
                BindArm();
            }
            foreach (var step in SeekDesktop(peak, "original")) yield return step;
            var edits = ReadDesktopKeys(pair, motion, follow, peak);
            if (Cancelled()) throw new OperationCanceledException();
            pending = edits;
            foreach (var edit in edits) edit.Apply();
            Clock.Seek(0);
            yield return null;
            foreach (var step in SeekDesktop(peak, "edited")) yield return step;
            foreach (var step in SeekDesktop(0, "start")) yield return step;
            Clock.Play();
            float limit = Time.realtimeSinceStartup + 8;
            do
            {
                yield return null;
                yield return end;
                if (Cancelled()) { interrupted = true; break; }
                if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                    throw new TimeoutException("Playback stalled");
                DesktopFrame("playing");
            } while (Clock.playbackTime < 1);
            Clock.Stop();
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            if (interrupted || Cancelled())
            {
                interrupted = true;
                foreach (var edit in edits) edit.Restore();
                pending = null;
                foreach (var step in SeekDesktop(peak, "rollback")) yield return step;
                bool restored = edits.All(e => e.Track.keyframes.SequenceEqual(e.Before));
                int originalKeys = edits.Sum(e => e.Before.Length);
                Write("rollback", "restored", restored, "keys", motion ? originalKeys : (pair ? 5 : 2),
                    "added", edits.Sum(e => e.After.Count) - originalKeys, "tracks", registry.Count);
                if (!restored) throw new IOException("Failed to restore original keyframes");
            }
            else
            {
                if (!pair) JointState("edited", editor);
                foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
                app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
                if (!app.sceneInfo.Save(result)) throw new IOException("Native card save failed");
                CardReceipt("saved", result);
                pending = null;
                if (motion)
                {
                    ClearJoint(editor);
                    for (int i = 0; i < 10; ++i) yield return null;
                    yield return end;
                    if (app.dicObjectCtrl.Count != 0 || registry.Count != 0)
                        throw new IOException("Original scene survived cleanup");
                    foreach (var step in LoadDesktopCard(result, true, follow)) yield return step;
                    ReadDesktopKeys(true, true, follow, peak, true);
                    foreach (var step in SeekDesktop(peak, "reloaded")) yield return step;
                }
            }
        }
        finally
        {
            try
            {
                if (pending != null)
                    foreach (var edit in pending) edit.Restore();
            }
            finally
            {
                try { ClearJoint(editor); }
                finally
                {
                    app.sceneInfo.cameraSaveData = saved;
                    app.sceneInfo.cameraData = slots;
                    app.cameraCtrl.Import(previous);
                }
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
        if (interrupted) throw new OperationCanceledException();
    }
}
