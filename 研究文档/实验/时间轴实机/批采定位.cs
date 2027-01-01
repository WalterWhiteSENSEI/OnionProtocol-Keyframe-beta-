using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Clock = Timeline.Timeline;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    // Studio's listIKTarget starts at the hips and lists the left side first.
    static readonly string[] BulkIKBones = {
        "cf_j_hips",
        "cf_j_arm00_L", "cf_j_forearm01_L", "cf_j_hand_L",
        "cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R",
        "cf_j_thigh00_L", "cf_j_leg01_L", "cf_j_leg03_L",
        "cf_j_thigh00_R", "cf_j_leg01_R", "cf_j_leg03_R"
    };

    static OCIChar.IKInfo BulkIK(OCIChar person, int index)
    {
        if (index < 0 || index >= BulkIKBones.Length) throw new ArgumentOutOfRangeException("index");
        var item = person.listIKTarget[index];
        string expected = BulkIKBones[index];
        if (item == null || !item.boneObject || item.boneObject.name != expected ||
            !item.targetObject || !item.guideObject || !item.guideObject.transformTarget)
            throw new InvalidOperationException("Missing or unexpected IK binding for " + expected);
        return item;
    }

    static void BulkIKMode(OCIChar person)
    {
        for (int i = 0; i < BulkIKBones.Length; ++i) BulkIK(person, i).CopyBone();
        person.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
        for (int i = 0; i < person.oiCharInfo.activeIK.Length; ++i)
            person.oiCharInfo.activeIK[i] = true;
        person.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
    }

    void BulkPosition(OCIChar person, int index, Vector3[] worldDelta)
    {
        var item = BulkIK(person, index);
        var guide = item.guideObject;
        if (worldDelta == null || worldDelta.Length != 5 || Clock.isPlaying ||
            !person.oiCharInfo.enableIK || !person.finalIK.enabled || !guide.enablePos)
            throw new InvalidOperationException("Expected five offsets and an active paused IK guide");
        if (Selected() != person) App.Instance.treeNodeCtrl.SelectSingle(person.treeNodeObject, true);
        GuideObjectManager.Instance.selectObject = guide;
        if (Selected() != person || GuideObjectManager.Instance.selectObject != guide)
            throw new InvalidOperationException("Wait for Timeline to select the IK character");

        var basis = guide.parent && guide.nonconnect ? guide.parent : guide.transformTarget.parent;
        var parent = basis ? basis.localToWorldMatrix : Matrix4x4.identity;
        var inverse = basis ? basis.worldToLocalMatrix : Matrix4x4.identity;
        var initial = guide.changeAmount.pos;
        // Deltas use the linear part of the parent transform, including scale.
        var positions = worldDelta.Select(d => initial + inverse.MultiplyVector(d)).ToArray();
        for (int i = 0; i < positions.Length; ++i)
            if (!((parent.MultiplyVector(positions[i] - initial) - worldDelta[i]).sqrMagnitude < 1e-10f))
                throw new InvalidOperationException("World offset cannot be represented in the IK parent");

        var models = (IEnumerable<Timeline.InterpolableModel>)typeof(Clock)
            .GetField("_interpolableModelsList", Private).GetValue(clock);
        var model = models.Single(m => m.owner == "Timeline" && m.id == "guideObjectPos");
        if (registry.Count != owned.Count || registry.Values.Any(t => t.owner == model.owner &&
            t.id == model.id && t.oci == person && ReferenceEquals(t.parameter, guide)))
            throw new InvalidOperationException("Unexpected or occupied IK position track");
        var track = (Timeline.Interpolable)typeof(Clock).GetMethod("AddInterpolable", Private)
            .Invoke(clock, new object[] { model });
        if (track == null || registry.Count != owned.Count + 1 || owned.Contains(track) ||
            !ReferenceEquals(registry[track.GetHashCode()], track))
            throw new InvalidOperationException("Timeline did not register a new position track");
        owned.Add(track);
        if (track.oci != person || !ReferenceEquals(track.parameter, guide) || !track.enabled ||
            track.id != model.id || track.owner != model.owner || track.keyframes.Count != 0)
            throw new InvalidOperationException("Unexpected IK position track binding");
        for (int i = 0; i < positions.Length; ++i)
            track.keyframes.Add(.5f * i, new Timeline.Keyframe(positions[i], track,
                AnimationCurve.EaseInOut(0, 0, 1, 1)));

        Write("bulk_position", "person", person.objectInfo.dicKey, "index", index,
            "bone", item.boneObject.name, "guide", guide.dicKey, "model", track.id,
            "path", PathOf(guide.transformTarget, person.guideObject.transformTarget),
            "parent", Matrix(parent), "inverse", Matrix(inverse), "initial", Vec(initial),
            "world", Vec(guide.transformTarget.position), "target", Vec(item.targetObject.position),
            "keys", track.keyframes.Select((pair, i) => Record("t", pair.Key,
                "p", Vec((Vector3)pair.Value.value), "delta", Vec(worldDelta[i]),
                "curve", pair.Value.curve.keys.Select(k => new[] { k.time, k.value, k.inTangent, k.outTangent }).ToArray())).ToArray());
    }
}
