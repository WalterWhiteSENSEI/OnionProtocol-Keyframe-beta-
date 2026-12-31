using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    private static bool running;

    public static IEnumerator CapturePair(string stagingDirectory)
    {
        if (running)
            throw new InvalidOperationException("A calibration capture is already running.");

        var character = SelectedCharacter();
        string session = Guid.NewGuid().ToString("N");
        string directory = Path.Combine(stagingDirectory, session);
        Directory.CreateDirectory(directory);
        running = true;
        try
        {
            foreach (string name in new[] { "baseline", "baseline_repeat" })
            {
                if (!ReferenceEquals(character, SelectedCharacter()))
                    throw new InvalidOperationException("Studio selection changed during the baseline pair.");

                string capture = Path.Combine(directory, name);
                Directory.CreateDirectory(capture);
                var frame = KkaiReadOnlyCapture.Capture(capture);
                try
                {
                    while (frame.MoveNext())
                        yield return frame.Current;
                }
                finally
                {
                    (frame as IDisposable)?.Dispose();
                }

                if (!File.Exists(Path.Combine(capture, "manifest.json")))
                    throw new IOException("The phase-one collector did not finish the frame.");
                if (!ReferenceEquals(character, SelectedCharacter()))
                    throw new InvalidOperationException("The selected character changed inside a frame.");

                var buffer = new StringBuilder();
                KkaiReadOnlyCapture.WriteJson(buffer, Observe(character, session, name));
                File.WriteAllText(Path.Combine(capture, "observation.json"), buffer.Append('\n').ToString(),
                    new UTF8Encoding(false));
                if (name == "baseline")
                    for (int i = 0; i < 45; i++)
                        yield return null;
            }

            File.WriteAllText(Path.Combine(directory, "ready"), session, new UTF8Encoding(false));
            Debug.Log("[KKAI calibration] Read-only baseline and repeat exported.");
        }
        finally
        {
            running = false;
        }
    }

    private static OCIChar SelectedCharacter()
    {
        var selected = Studio.Studio.GetSelectObjectCtrl();
        if (selected == null || selected.Length != 1 || !(selected[0] is OCIChar))
            throw new InvalidOperationException("Select exactly one character in the Studio workspace.");

        var character = (OCIChar)selected[0];
        if (!character.charInfo || !character.charInfo.objTop)
            throw new InvalidOperationException("The selected character is still loading.");

        return character;
    }

    private static Dictionary<string, object> Observe(OCIChar character, string session, string name)
    {
        var top = character.charInfo.objTop.transform;
        return KkaiReadOnlyCapture.Record(
            "session_id", session, "snapshot_id", name, "frame_index", Time.frameCount,
            "realtime_seconds", Time.realtimeSinceStartup, "studio_process_id", System.Diagnostics.Process.GetCurrentProcess().Id,
            "character_top_instance_id", top.GetInstanceID(), "character_top", Pose(top),
            "root_guide", ReadGuide(character.guideObject), "watched_targets", ReadTargets(character));
    }

    private static List<object> ReadTargets(OCIChar character)
    {
        if (character.listBones == null || character.listIKTarget == null)
            return null;

        var names = new HashSet<string>(StringComparer.Ordinal)
        {
            "cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R"
        };
        var result = new List<object>();
        foreach (var item in character.listBones)
        {
            if (item == null || !item.guideObject || !item.guideObject.transformTarget ||
                !names.Contains(item.guideObject.transformTarget.name))
                continue;

            result.Add(KkaiReadOnlyCapture.Record(
                "kind", "FK", "bone_name", item.guideObject.transformTarget.name, "studio_bone_id", item.boneID,
                "group_mask", (int)item.boneGroup, "guide_active_self", item.active, "guide", ReadGuide(item.guideObject),
                "actual_bone", Pose(item.guideObject.transformTarget)));
        }

        foreach (var item in character.listIKTarget)
        {
            if (item == null || !item.boneObject || !names.Contains(item.boneObject.name))
                continue;

            result.Add(KkaiReadOnlyCapture.Record(
                "kind", "IK", "bone_name", item.boneObject.name, "studio_bone_id", null, "group_mask", (int)item.boneGroup,
                "guide_active_self", item.active, "guide", ReadGuide(item.guideObject),
                "actual_bone", Pose(item.boneObject), "solver_target", Pose(item.targetObject),
                "target_base", Pose(item.baseObject)));
        }
        return result;
    }

    private static Dictionary<string, object> ReadGuide(GuideObject guide)
    {
        if (!guide)
            return null;

        var change = guide.changeAmount;
        return KkaiReadOnlyCapture.Record(
            "studio_guide_key", guide.dicKey, "position_enabled", guide.enablePos, "rotation_enabled", guide.enableRot,
            "scale_enabled", guide.enableScale, "nonconnect", guide.nonconnect, "has_change_amount", change != null,
            "position_raw", change == null ? null : XYZ(change.pos), "rotation_raw", change == null ? null : XYZ(change.rot),
            "scale_raw", change == null ? null : XYZ(change.scale), "target", Pose(guide.transformTarget),
            "explicit_parent", Pose(guide.parent));
    }

    private static Dictionary<string, object> Pose(Transform transform)
    {
        return transform ? KkaiReadOnlyCapture.Record(
            "instance_id", transform.GetInstanceID(), "local_position", XYZ(transform.localPosition),
            "world_position", XYZ(transform.position), "local_rotation_xyzw", XYZW(transform.localRotation),
            "world_rotation_xyzw", XYZW(transform.rotation), "local_scale", XYZ(transform.localScale),
            "world_matrix", KkaiReadOnlyCapture.Matrix(transform.localToWorldMatrix)) : null;
    }

    private static float[] XYZ(Vector3 value) { return new[] { value.x, value.y, value.z }; }
    private static float[] XYZW(Quaternion value) { return new[] { value.x, value.y, value.z, value.w }; }
}

