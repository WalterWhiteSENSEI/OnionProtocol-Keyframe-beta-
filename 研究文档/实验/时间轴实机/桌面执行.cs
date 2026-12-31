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
        return float.Parse(node.GetAttribute(name), CultureInfo.InvariantCulture);
    }

    // Bind by Studio dictionary rank and full path. Tree order differs on this card.
    Dictionary<Timeline.Keyframe, Quaternion> ReadDesktopKeys()
    {
        var document = new XmlDocument { XmlResolver = null };
        document.Load(Path.Combine(directory, "draft.xml"));
        var objects = App.Instance.dicObjectCtrl.OrderBy(k => k.Key).Select(k => k.Value).ToArray();
        var edits = new Dictionary<Timeline.Keyframe, Quaternion>();
        var bound = new HashSet<Timeline.Interpolable>();
        foreach (XmlElement node in document.DocumentElement.ChildNodes)
        {
            int index = int.Parse(node.GetAttribute("objectIndex"), CultureInfo.InvariantCulture);
            var person = objects[index] as OCIChar;
            if (person == null || node.GetAttribute("owner") != "Timeline" ||
                node.GetAttribute("id") != "guideObjectRot" || node.GetAttribute("enabled") != "true")
                throw new IOException("Unexpected track type");
            var guide = Limbs.Take(2).Select(n => BodyGuide(person, n)).Single(g =>
                PathOf(g.transformTarget, person.guideObject.transformTarget) == node.GetAttribute("guideObjectPath"));
            var track = registry.Values.Single(t => t.oci == person && ReferenceEquals(t.parameter, guide));
            if (!track.enabled || track.id != "guideObjectRot" || track.owner != "Timeline" || !bound.Add(track) ||
                node.ChildNodes.Count != track.keyframes.Count)
                throw new IOException("Ambiguous or incomplete draft binding");
            int key = 0;
            foreach (XmlElement frame in node.ChildNodes)
            {
                float time = Number(frame, "time");
                if (time != track.keyframes.Keys[key++]) throw new IOException("Key time mismatch");
                var entry = track.keyframes[time];
                var q = new Quaternion(Number(frame, "valueX"), Number(frame, "valueY"),
                                       Number(frame, "valueZ"), Number(frame, "valueW"));
                if (!q.Equals((Quaternion)entry.value))
                {
                    if (person != actor || time != .5f || !(Math.Abs(Quaternion.Dot(q, q) - 1f) < .0001f))
                        throw new IOException("Out-of-scope rotation");
                    edits.Add(entry, q);
                }
            }
        }
        if (edits.Count != 2 || bound.Count != 3 || registry.Count != 3)
            throw new IOException("Expected two edits and three bound tracks");
        return edits;
    }

    void DesktopFrame(string stage)
    {
        var cam = Camera.main;
        var tip = BodyGuide(actor, Limbs[2]).transformTarget;
        if (stage == "original")
        {
            var rect = cam.pixelRect;
            Write("desktop_camera", "camera", cam.GetInstanceID(), "world_to_camera", Matrix(cam.worldToCameraMatrix),
                "projection", Matrix(cam.projectionMatrix), "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height });
        }
        Write("desktop_frame", "stage", stage, "clock", Clock.playbackTime, "playing", Clock.isPlaying,
            "guides", new[] { actor, peer }.SelectMany(p => Limbs.Take(2)
                .Select(n => Quat(Quaternion.Euler(BodyGuide(p, n).changeAmount.rot)))).ToArray(),
            "wrists", new[] { actor, peer }.Select(p => Vec(BodyGuide(p, Limbs[2]).transformTarget.position)).ToArray(),
            "camera", cam.GetInstanceID(), "active", cam == App.Instance.cameraCtrl.mainCmaera && cam.isActiveAndEnabled,
            "pixel", Vec(cam.WorldToScreenPoint(tip.position)), "tracks", registry.Count);
    }

    bool Cancelled()
    {
        return File.Exists(Path.Combine(directory, "cancel"));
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
        PersistenceState("before");
        if (!editor || app.sceneInfo.dicObject.Count != 0 || File.Exists(result))
            throw new InvalidOperationException("Expected an empty isolated Studio job");
        try
        {
            if (Cancelled()) throw new OperationCanceledException();
            CardReceipt("source", source);
            if (!app.LoadScene(source)) throw new IOException("Cannot load desktop source");
            for (int i = 0; i < 90; ++i) yield return null;
            yield return end;
            registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
                .GetField("_interpolables", Private).GetValue(clock);
            if (Clock.isPlaying) Clock.Stop();
            var objects = app.dicObjectCtrl.Values;
            if (objects.Count != 5 || registry.Count != 3 || Clock.duration != 1.25f)
                throw new IOException("Expected the five-object calibration card");
            actor = objects.OfType<OCIChar>().Single(c => c.guideObject.transformTarget.position == Vector3.zero);
            peer = objects.OfType<OCIChar>().Single(c => c != actor);
            outer = objects.OfType<OCIItem>().Single(c => c.parentInfo == null);
            sceneCube = objects.OfType<OCIItem>().Single(c => c.parentInfo == outer);
            sceneSpot = objects.OfType<OCILight>().Single(c => c.parentInfo == sceneCube);
            editor = UnityEngine.Object.FindObjectOfType<Editor>();
            JointState("source", editor);
            BindArm();
            Clock.Seek(.5f);
            for (int i = 0; i < 4; ++i) yield return null;
            yield return end;
            DesktopFrame("original");
            var edits = ReadDesktopKeys();
            if (Cancelled()) throw new OperationCanceledException();
            foreach (var entry in edits) entry.Key.value = entry.Value;
            Clock.Seek(0);
            yield return null;
            Clock.Seek(.5f);
            for (int i = 0; i < 4; ++i) yield return null;
            yield return end;
            DesktopFrame("edited");
            Clock.Seek(0);
            for (int i = 0; i < 4; ++i) yield return null;
            yield return end;
            DesktopFrame("start");
            Clock.Play();
            float limit = Time.realtimeSinceStartup + 8;
            do
            {
                yield return null;
                yield return end;
                if (Cancelled()) throw new OperationCanceledException();
                if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                    throw new TimeoutException("Playback stalled");
                DesktopFrame("playing");
            } while (Clock.playbackTime < 1);
            Clock.Stop();
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            JointState("edited", editor);
            if (Cancelled()) throw new OperationCanceledException();
            foreach (var obj in objects) obj.OnSavePreprocessing();
            app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
            if (!app.sceneInfo.Save(result)) throw new IOException("Native card save failed");
            CardReceipt("saved", result);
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
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
    }
}
