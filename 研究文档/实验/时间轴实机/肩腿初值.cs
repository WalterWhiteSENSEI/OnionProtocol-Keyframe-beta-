using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    IEnumerable<object> InitialPoseTrial()
    {
        if (ChaFileDefine.cf_bodyshapename[HeightIndex] != "\u8eab\u9577")
            throw new InvalidOperationException("Unexpected height axis");
        var shape = actor.charInfo.chaFile.custom.body.shapeValueBody.ToArray();
        var upper = Bone(Limbs[3]);
        var ankle = Bone(Limbs[8]);
        var controls = new[] { upper, ankle };
        var rotation = controls.Select(b => b.guideObject.changeAmount.rot).ToArray();
        try
        {
            foreach (float height in new[] { .2f, .8f })
            foreach (int sign in new[] { 0, 1 })
            {
                EnableBody();
                SetHeight(height);
                for (int i = 0; i < 35; ++i) yield return null;
                yield return end;
                if (!FKCtrl.parts.Where((p, i) => actor.oiCharInfo.activeFK[i])
                    .SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }) || actor.finalIK.enabled ||
                    controls.Any(b => !b.active || !b.guideObject.enableRot ||
                        (b.boneGroup & OIBoneInfo.BoneGroup.Body) == 0))
                    throw new InvalidOperationException("Unexpected initial pose controls");
                upper.guideObject.changeAmount.rot = rotation[0] + sign * new Vector3(7, -9, 12);
                ankle.guideObject.changeAmount.rot = rotation[1] + sign * new Vector3(4, 6, -3);
                for (int i = 0; i < 10; ++i) yield return null;
                yield return end;
                if (File.Exists(Path.Combine(directory, "sync-ik")))
                {
                    var targets = actor.listIKTarget.Where(x => x != null && x.boneObject && x.guideObject).ToArray();
                    foreach (var target in targets) target.CopyBone();
                    Write("sync_ik", "height", height, "offset", sign,
                        "targets", targets.Select(x => x.boneObject.name).ToArray());
                }
                Write("initial_pose", "height", actor.charInfo.GetShapeBodyValue(HeightIndex), "offset", sign,
                    "actor", actor.objectInfo.dicKey, "shape_rest_same",
                    actor.charInfo.chaFile.custom.body.shapeValueBody.Skip(1).SequenceEqual(shape.Skip(1)),
                    "bones", controls.Select(b => Record("bone", b.guideObject.transformTarget.name,
                        "input", Vec(b.guideObject.changeAmount.rot),
                        "world", TransformValue(b.guideObject.transformTarget))).ToArray());
                foreach (var step in BodyTrials(false)) yield return step;
            }
        }
        finally
        {
            EnableBody();
            SetHeight(shape[HeightIndex]);
            for (int i = 0; i < controls.Length; ++i)
                controls[i].guideObject.changeAmount.rot = rotation[i];
        }
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        Write("initial_reset", "shape", actor.charInfo.chaFile.custom.body.shapeValueBody.SequenceEqual(shape),
            "inputs", controls.Select(b => b.guideObject.changeAmount.rot).SequenceEqual(rotation));
    }
}
