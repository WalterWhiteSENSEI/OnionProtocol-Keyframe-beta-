using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;
using App = Studio.Studio;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    const float OutsideKeyTime = 1.125f;

    void AddPoseKeys(Timeline.Interpolable track, bool outside = false)
    {
        var add = typeof(Clock).GetMethod("AddKeyframe", Private);
        var times = outside ? new[] { 0f, .5f, 1f, OutsideKeyTime } : new[] { 0f, .5f, 1f };
        foreach (var t in times)
            add.Invoke(clock, new object[] { track, t });
        if (!track.keyframes.Keys.SequenceEqual(times)) throw new IOException("Unexpected pose key times");
        foreach (var k in track.keyframes.Values)
            k.curve = AnimationCurve.EaseInOut(0, 0, 1, 1);
    }

    Timeline.Interpolable AddPairCameraTrack(string id, bool outside = false)
    {
        var models = (IEnumerable<Timeline.InterpolableModel>)typeof(Clock)
            .GetField("_interpolableModelsList", Private).GetValue(clock);
        var model = models.Single(m => m.owner == "Timeline" && m.id == id);
        var track = (Timeline.Interpolable)typeof(Clock).GetMethod("AddInterpolable", Private)
            .Invoke(clock, new object[] { model });
        if (track == null || track.oci != null || !track.enabled || track.id != id)
            throw new IOException("Expected a global " + id + " track");
        owned.Add(track);
        AddPoseKeys(track, outside);
        return track;
    }

    void MeasurePair(OCIChar person, string stage)
    {
        var root = person.guideObject.transformTarget;
        var guides = Limbs.Take(3).Select(n => BodyGuide(person, n)).ToArray();
        var arm = guides[0].transformTarget;
        var forearm = guides[1].transformTarget;
        var hand = guides[2].transformTarget;
        if (forearm.parent != arm || hand.parent != forearm ||
            arm.localScale != Vector3.one || forearm.localScale != Vector3.one)
            throw new IOException("Expected an unscaled two-link arm");
        if (stage == "neutral" && (Quaternion.Angle(arm.localRotation, Quaternion.identity) > .01f ||
                                   Quaternion.Angle(forearm.localRotation, Quaternion.identity) > .01f))
            throw new IOException("Expected a neutral source pose");
        Write("pair_rig", "stage", stage, "key", person.objectInfo.dicKey,
            "initial", new[] { Quat(arm.localRotation), Quat(forearm.localRotation) },
            "instance", person.charInfo.GetInstanceID(), "height", person.charInfo.GetShapeBodyValue(HeightIndex),
            "paths", guides.Select(g => PathOf(g.transformTarget, root)).ToArray(),
            "guides", guides.Select(g => g.dicKey).ToArray(), "parent", Matrix(arm.parent.localToWorldMatrix),
            "inverse", Matrix(arm.parent.worldToLocalMatrix), "shoulder", Vec(arm.localPosition),
            "upper", Vec(forearm.localPosition), "lower", Vec(hand.localPosition), "wrist", Vec(hand.position));
    }

    IEnumerable<object> MakePair()
    {
        var app = App.Instance;
        var previous = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var output = Path.Combine(directory, "pair.png");
        bool bent = File.Exists(Path.Combine(directory, "bent"));
        bool follow = File.Exists(Path.Combine(directory, "follow"));
        if (follow && !bent) throw new IOException("Camera follow requires the bent pair");
        PersistenceState("before");
        try
        {
            app.cameraCtrl.fieldOfView = 32f;
            for (int i = 0; i < 2; i++)
            {
                string preset = i == 0 ? "ill_Default_Female" : "ill_Default_Male";
                string bundle = i == 0 ? "custom/presets_f_00.unity3d" : "custom/presets_m_00.unity3d";
                var file = new ChaFileControl();
                var card = Path.Combine(directory, preset + ".png");
                if (!file.LoadFromAssetBundle(bundle, preset, false, true) || File.Exists(card) ||
                    !file.SaveCharaFile(card, 1, false)) throw new IOException("Failed to load " + preset);
                actor = i == 0 ? (OCIChar)AddObjectFemale.Add(card) : AddObjectMale.Add(card);
                Write("pair_preset", "name", preset, "bundle", bundle, "key", actor.objectInfo.dicKey);
                app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
                for (int frame = 0; frame < 45; ++frame) yield return null;
                actor.guideObject.changeAmount.pos = new Vector3(i == 0 ? -.58f : .58f, 0, 0);
                EnableBody();
                for (int frame = 0; frame < 45; ++frame) yield return null;
                yield return end;
                if (bent)
                {
                    float angle = i == 0 ? 6f : 8f;
                    BodyGuide(actor, Limbs[0]).changeAmount.rot = Vector3.back * angle;
                    BodyGuide(actor, Limbs[1]).changeAmount.rot = Vector3.forward * (2f * angle);
                    for (int frame = 0; frame < 8; ++frame) yield return null;
                    yield return end;
                }
                BindArm();
                MeasurePair(actor, bent ? "initial" : "neutral");
                foreach (var name in Limbs.Take(2))
                {
                    var guide = BodyGuide(actor, name);
                    GuideObjectManager.Instance.selectObject = guide;
                    for (int frame = 0; frame < 4; ++frame) yield return null;
                    var track = Register(guide);
                    AddPoseKeys(track);
                    ReadKeys(track, 3);
                }
            }
            app.treeNodeCtrl.SelectSingle(null, true);
            for (int i = 0; i < 5; ++i) yield return null;
            Duration.SetValue(clock, 1.25f);
            var camera = AddPairCameraTrack("cameraFOV");
            if (follow)
            {
                var origin = AddPairCameraTrack("cameraOPos", true);
                var rotation = AddPairCameraTrack("cameraORot", true);
                var view = app.cameraCtrl.Export();
                if (origin.keyframes.Values.Any(k => !k.value.Equals(view.pos)) ||
                    rotation.keyframes.Values.Any(k => !k.value.Equals(Quaternion.Euler(view.rotate))))
                    throw new IOException("Camera track differs from the source view");
            }
            if (registry.Count != (follow ? 7 : 5)) throw new IOException("Unexpected pair track count");
            yield return end;
            var cam = Camera.main;
            var rect = cam.pixelRect;
            Write("pair_camera", "values", camera.keyframes.Values.Select(k => (float)k.value).ToArray(),
                "fov", cam.fieldOfView, "tracks", registry.Count, "origin", Vec(app.cameraCtrl.targetPos),
                "position", Vec(cam.transform.position), "rotation", Quat(cam.transform.rotation),
                "world_to_camera", Matrix(cam.worldToCameraMatrix), "projection", Matrix(cam.projectionMatrix),
                "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height });
            foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
            app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
            if (File.Exists(output) || !app.sceneInfo.Save(output)) throw new IOException("Pair save failed");
            CardReceipt("saved", output);
        }
        finally
        {
            try { ClearJoint(null); }
            finally
            {
                app.sceneInfo.cameraSaveData = saved;
                app.cameraCtrl.Import(previous);
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
    }
}
