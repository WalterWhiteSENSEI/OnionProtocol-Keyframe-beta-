using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;

public sealed partial class TimelineProbe
{
    void CheckElbowConflict()
    {
        var existing = Register(elbow);
        try
        {
            elbow.changeAmount.rot = new Vector3(0, 0, 7);
            typeof(Clock).GetMethod("AddKeyframe", Private).Invoke(clock, new object[] { existing, .5f });
        }
        finally { elbow.changeAmount.rot = elbowInitial; }
        TrackSnapshot("elbow_before");
        if (ImportPair("elbow_blocked") || registry.Count != 1 ||
            !ReferenceEquals(existing, registry.Values.Single()))
            throw new InvalidOperationException("Existing elbow did not prevent the entire import");
        Write("elbow_retained", "guide", elbow.dicKey, "same_instance", true);
        RestoreTrack();
    }

    IEnumerable<object> RebindHeight(string label, float height, float[] original)
    {
        pass = label;
        SetHeight(height);
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        if (shoulder.changeAmount.rot != initial || elbow.changeAmount.rot != elbowInitial)
            throw new InvalidOperationException("Arm changed before import");
        BindArm();
        MeasureBody(label, "neutral", original, height);
        Sample("baseline");
        GuideObjectManager.Instance.selectObject = elbow;
        for (int i = 0; i < 3; ++i) yield return null;
        if (label == "low")
        {
            CheckElbowConflict();
            for (int i = 0; i < 5; ++i) yield return null;
            yield return end;
            Sample("elbow_reset");
        }
        if (!ImportPair(label)) throw new InvalidOperationException("Unexpected import conflict");
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        Duration.SetValue(clock, 1.25f);
        foreach (var step in Replay()) yield return step;
        MeasureBody(label, "reset", original, height);
    }

    IEnumerable<object> RebindTrial()
    {
        if (ChaFileDefine.cf_bodyshapename[HeightIndex] != "\u8eab\u9577" ||
            registry.Count != 0 || owned.Count != 0 || Clock.isPlaying)
            throw new InvalidOperationException("Unexpected rebind environment");
        exportedSingle = File.ReadAllBytes(Path.Combine(directory, "arm-single.xml"));
        var original = actor.charInfo.chaFile.custom.body.shapeValueBody.ToArray();
        float baseline = original[HeightIndex];
        elbow = Bone(Limbs[1]).guideObject;
        elbowInitial = elbow.changeAmount.rot;
        MeasureBody("base", "neutral", original, baseline);
        try
        {
            foreach (var step in RebindHeight("low", .2f, original)) yield return step;
            foreach (var step in RebindHeight("high", .8f, original)) yield return step;
        }
        finally
        {
            try { if (owned.Count > 0) RestoreTrack(); }
            finally { SetHeight(baseline); }
        }
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        MeasureBody("restored", "neutral", original, baseline);
    }
}
