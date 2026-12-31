using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    // ChaControl.GetHeightCategory reads GetShapeBodyValue(0). Check the label
    // on the loaded assembly before changing the disposable preset.
    const int HeightIndex = 0;

    void SetHeight(float value)
    {
        if (!actor.charInfo.SetShapeBodyValue(HeightIndex, value) ||
            actor.charInfo.GetShapeBodyValue(HeightIndex) != value)
            throw new InvalidOperationException("Height write/readback failed");
    }

    void MeasureBody(string stage, string pose, float[] original, float requested)
    {
        var root = actor.guideObject.transformTarget;
        var height = root.Find("BodyTop/p_cf_body_bone/cf_j_root/cf_n_height");
        var active = FKCtrl.parts.Where((part, i) => actor.oiCharInfo.activeFK[i]).ToArray();
        var bones = Limbs.Take(3).Select(Bone).ToArray();
        var arm = bones.Select(b => b.guideObject.transformTarget).ToArray();
        var body = actor.charInfo.chaFile.custom.body.shapeValueBody;
        if (registry.Count != 0 || Clock.isPlaying || !height || !arm[0].IsChildOf(height) ||
            arm[0] != shoulder.transformTarget || arm[1] != elbow.transformTarget || arm[2] != wrist ||
            arm[1].parent != arm[0] || wrist.parent != arm[1] ||
            !active.SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }) ||
            actor.oiCharInfo.enableIK || actor.finalIK.enabled || !actor.oiCharInfo.enableFK ||
            !actor.fkCtrl.enabled || bones.Take(2).Any(b => !b.active || !b.guideObject.enableRot ||
                (b.boneGroup & OIBoneInfo.BoneGroup.Body) == 0))
            throw new InvalidOperationException("Body mode or right arm binding changed");
        if (body[HeightIndex] != requested || !body.Skip(1).SequenceEqual(original.Skip(1)))
            throw new InvalidOperationException("Unexpected shape changes");
        var joints = bones.Select((b, i) => Record(
            "native_name", arm[i].name, "path", PathOf(arm[i], root), "guide", b.guideObject.dicKey,
            "mask", (int)b.boneGroup, "input", Vec(b.guideObject.changeAmount.rot),
            "local_position", Vec(arm[i].localPosition), "local_rotation", Quat(arm[i].localRotation),
            "local_scale", Vec(arm[i].localScale), "world_position", Vec(arm[i].position),
            "world_matrix", Matrix(arm[i].localToWorldMatrix))).ToArray();
        Write("body_shape", "stage", stage, "pose", pose, "actor", actor.objectInfo.dicKey,
            "shape_index", HeightIndex, "shape_label", ChaFileDefine.cf_bodyshapename[HeightIndex],
            "original", original[HeightIndex], "requested", requested,
            "readback", actor.charInfo.GetShapeBodyValue(HeightIndex),
            "height_category", actor.charInfo.GetHeightCategory(), "height_scale", Vec(height.localScale),
            "active_fk", active.Select(part => (int)part).ToArray(),
            "fk", actor.fkCtrl.enabled, "ik", actor.finalIK.enabled,
            "root_world", Matrix(root.localToWorldMatrix), "parent_world", Matrix(arm[0].parent.localToWorldMatrix),
            "joints", joints, "upper_u", Vector3.Distance(arm[0].position, arm[1].position),
            "lower_u", Vector3.Distance(arm[1].position, wrist.position),
            "span_u", Vector3.Distance(arm[0].position, wrist.position));
    }

    IEnumerable<object> HeightControl(string stage, float[] original, float requested)
    {
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        MeasureBody(stage, "neutral", original, requested);
        if (shoulder.changeAmount.rot != initial || elbow.changeAmount.rot != elbowInitial)
            throw new InvalidOperationException("Unexpected arm inputs before FK");
        try
        {
            shoulder.changeAmount.rot = initial + new Vector3(8, -7, 12);
            elbow.changeAmount.rot = elbowInitial + new Vector3(0, 0, 16);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            MeasureBody(stage, "fk", original, requested);
        }
        finally
        {
            shoulder.changeAmount.rot = initial;
            elbow.changeAmount.rot = elbowInitial;
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        MeasureBody(stage, "reset", original, requested);
    }

    IEnumerable<object> BodyTrial()
    {
        if (ChaFileDefine.cf_bodyshapename[HeightIndex] != "\u8eab\u9577")
            throw new InvalidOperationException("Unexpected height parameter");
        elbow = Bone(Limbs[1]).guideObject;
        elbowInitial = elbow.changeAmount.rot;
        var original = actor.charInfo.chaFile.custom.body.shapeValueBody.ToArray();
        float baseline = original[HeightIndex];
        foreach (var step in HeightControl("base", original, baseline)) yield return step;
        try
        {
            SetHeight(.2f);
            foreach (var step in HeightControl("low", original, .2f)) yield return step;
            SetHeight(.8f);
            foreach (var step in HeightControl("high", original, .8f)) yield return step;
        }
        finally { SetHeight(baseline); }
        foreach (var step in HeightControl("restored", original, baseline)) yield return step;
    }
}
