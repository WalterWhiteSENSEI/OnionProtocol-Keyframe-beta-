using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    private static readonly string[] RightArm = { "cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R" };
    private static readonly string[] AxisNames = { "x", "y", "z" };

    public static IEnumerator RunControlled(string stagingDirectory)
    {
        if (running)
            throw new InvalidOperationException("A calibration capture is already running.");

        var character = SelectedCharacter();
        var trial = new ControlledTrial(character, stagingDirectory);
        running = true;
        try
        {
            var sequence = trial.Run();
            try
            {
                while (sequence.MoveNext())
                    yield return sequence.Current;
            }
            finally
            {
                sequence.Dispose();
            }
        }
        finally
        {
            running = false;
        }
    }

    private sealed class ControlledTrial
    {
        private readonly OCIChar character;
        private readonly OICharInfo settings;
        private readonly GuideObject root;
        private readonly OCIChar.BoneInfo[] fk;
        private readonly OCIChar.IKInfo wrist;
        private readonly bool[] originalFK;
        private readonly bool[] originalIK;
        private readonly Vector3 originalPosition, originalRotation, originalWrist;
        private readonly string directory, session;
        private readonly List<object> operations = new List<object>();
        private LocalPose[] originals;
        private bool fkActive, ikActive;

        internal ControlledTrial(OCIChar selected, string stagingDirectory)
        {
            character = selected;
            settings = character.oiCharInfo;
            root = character.guideObject;
            if (!root || !root.transformTarget || !root.enablePos || !root.enableRot || root.changeAmount == null)
                throw new InvalidOperationException("The selection has no writable Studio root guide.");

            fk = RightArm.Select(name => character.listBones.Single(item =>
                item != null && item.guideObject && item.guideObject.transformTarget &&
                item.guideObject.transformTarget.name == name)).ToArray();
            wrist = character.listIKTarget.Single(item => item != null && item.boneObject &&
                item.boneObject == fk[2].guideObject.transformTarget);
            if (!wrist.guideObject || !wrist.guideObject.transformTarget || !wrist.targetObject ||
                !wrist.guideObject.enablePos || wrist.guideObject.changeAmount == null)
                throw new InvalidOperationException("The right-wrist guide or IK target is missing.");
            if (settings.enableFK || settings.enableIK || character.fkCtrl.enabled || character.finalIK.enabled)
                throw new InvalidOperationException("This trial expects the observed FK-off/IK-off baseline.");

            originalFK = (bool[])settings.activeFK.Clone();
            originalIK = (bool[])settings.activeIK.Clone();
            originalPosition = root.changeAmount.pos;
            originalRotation = root.changeAmount.rot;
            originalWrist = wrist.guideObject.changeAmount.pos;
            session = Guid.NewGuid().ToString("N");
            directory = Path.Combine(stagingDirectory, session);
            Directory.CreateDirectory(directory);
        }

        internal IEnumerator<object> Run()
        {
            foreach (var step in CaptureFrame("baseline"))
                yield return step;
            foreach (var step in Settle(45))
                yield return step;
            foreach (var step in CaptureFrame("baseline_repeat"))
                yield return step;

            var rootSpace = InputSpace(root);
            var rootBefore = root.transformTarget.position;
            var rootRotation = root.transformTarget.rotation;
            originals = character.charInfo.objTop.GetComponentsInChildren<Transform>(true)
                .Select(transform => new LocalPose(transform)).ToArray();
            try
            {
                for (int axis = 0; axis < 3; axis++)
                {
                    var displacement = Axis(axis) * 0.10f;
                    var localDisplacement = rootSpace ? rootSpace.InverseTransformVector(displacement) : displacement;
                    string name = "root_translate_" + AxisNames[axis];
                    foreach (var step in VectorTrial(name, "baseline", root, false, originalPosition + localDisplacement,
                        "world", "Studio root GuideObject.ChangeAmount.pos", null, displacement))
                        yield return step;
                    if (Vector3.Distance(root.transformTarget.position, rootBefore) > 0.0001f)
                        throw new InvalidOperationException("Root translation did not restore.");
                }

                for (int axis = 0; axis < 3; axis++)
                {
                    var offset = Quaternion.AngleAxis(15f, Axis(axis));
                    var expected = rootRotation * offset;
                    var input = rootSpace ? Quaternion.Inverse(rootSpace.rotation) * expected : expected;
                    string name = "root_rotate_" + AxisNames[axis];
                    foreach (var step in VectorTrial(name, "baseline", root, true, input.eulerAngles,
                        "root local", "Studio root GuideObject.ChangeAmount.rot", null, Axis(axis) * 15f))
                        yield return step;
                    if (Quaternion.Angle(root.transformTarget.rotation, rootRotation) > 0.05f)
                        throw new InvalidOperationException("Root rotation did not restore.");
                }

                var elbow = fk[1].guideObject;
                foreach (var step in VectorTrial("fk_off_right_elbow_z_pos", "baseline", elbow, true,
                    elbow.changeAmount.rot + Vector3.forward * 15f, "FK input Euler Z",
                    "GuideObject.ChangeAmount.rot with FK off", RightArm[1], Vector3.forward * 15f))
                    yield return step;

                fkActive = true;
                for (int i = 0; i < FKCtrl.parts.Length; i++)
                    settings.activeFK[i] = fk.Any(item => (item.boneGroup & FKCtrl.parts[i]) != 0);
                character.ActiveKinematicMode(OICharInfo.KinematicMode.FK, true, false);
                foreach (var step in Settle(24))
                    yield return step;
                foreach (var step in CaptureFrame("fk_right_arm_enabled"))
                    yield return step;
                var jointLabels = new[] { "shoulder", "elbow", "wrist" };
                for (int joint = 0; joint < fk.Length; joint++)
                {
                    var guide = fk[joint].guideObject;
                    for (int axis = 0; axis < 3; axis++)
                        foreach (int sign in new[] { 1, -1 })
                        {
                            var delta = Axis(axis) * (15f * sign);
                            string name = "fk_right_" + jointLabels[joint] + "_" + AxisNames[axis]
                                + (sign > 0 ? "_pos" : "_neg");
                            foreach (var step in VectorTrial(name, "fk_right_arm_enabled", guide, true,
                                guide.changeAmount.rot + delta, "FK joint local Euler input",
                                "GuideObject.ChangeAmount.rot", RightArm[joint], delta))
                                yield return step;
                        }
                }

                foreach (var step in VectorTrial("fk_right_elbow_xy", "fk_right_arm_enabled", elbow, true,
                    elbow.changeAmount.rot + new Vector3(15f, 25f, 0f), "FK joint local Euler input",
                    "GuideObject.ChangeAmount.rot", RightArm[1], new Vector3(15f, 25f, 0f)))
                    yield return step;
                RestoreFK();
                RestorePose();
                foreach (var step in Settle(30))
                    yield return step;
                foreach (var step in CaptureFrame("fk_disabled_restored"))
                    yield return step;

                ikActive = true;
                for (int i = 0; i < settings.activeIK.Length; i++)
                    settings.activeIK[i] = (1 << i) == (int)OIBoneInfo.BoneGroup.RightArm;
                character.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
                foreach (var step in Settle(30))
                    yield return step;
                foreach (var step in CaptureFrame("ik_right_arm_enabled"))
                    yield return step;
                var wristSpace = InputSpace(wrist.guideObject);
                for (int axis = 0; axis < 3; axis++)
                {
                    var displacement = Axis(axis) * 0.05f;
                    var localDisplacement = wristSpace ? wristSpace.InverseTransformVector(displacement) : displacement;
                    foreach (var step in VectorTrial("ik_right_wrist_" + AxisNames[axis], "ik_right_arm_enabled",
                        wrist.guideObject, false, wrist.guideObject.changeAmount.pos + localDisplacement, "world",
                        "Right-hand GuideObject.ChangeAmount.pos", RightArm[2], displacement))
                        yield return step;
                }
                RestoreIK();
                RestorePose();
            }
            finally
            {
                RestoreIK();
                RestoreFK();
                root.changeAmount.pos = originalPosition;
                root.changeAmount.rot = originalRotation;
                RestorePose();
            }

            foreach (var step in Settle(180))
                yield return step;
            foreach (var step in CaptureFrame("final_restored"))
                yield return step;
            Write(Path.Combine(directory, "operations.json"), operations);
            File.WriteAllText(Path.Combine(directory, "ready"), session, new UTF8Encoding(false));
            Debug.Log("[KKAI calibration] Controlled suite and final state captured.");
        }

        private IEnumerable<object> VectorTrial(string name, string baseline, GuideObject guide, bool rotation,
            Vector3 input, string space, string field, string boneName, Vector3 delta)
        {
            RequireSelection();
            var amount = guide.changeAmount;
            var before = rotation ? amount.rot : amount.pos;
            var beforePose = Pose(guide.transformTarget);
            Dictionary<string, object> afterPose;
            Vector3 after;
            int resultFrame;
            try
            {
                if (rotation)
                    amount.rot = input;
                else
                    amount.pos = input;

                foreach (var step in Settle(24))
                    yield return step;
                foreach (var step in CaptureFrame(name))
                    yield return step;
                after = rotation ? amount.rot : amount.pos;
                afterPose = Pose(guide.transformTarget);
                resultFrame = Time.frameCount;
            }
            finally
            {
                if (rotation)
                    amount.rot = before;
                else
                    amount.pos = before;
            }

            foreach (var step in Settle(24))
                yield return step;
            var restoredInput = rotation ? amount.rot : amount.pos;
            var restoredPose = Pose(guide.transformTarget);
            bool restored = Vector3.Distance(before, restoredInput) <= 0.0001f
                && Vector3.Distance(FromArray(beforePose["world_position"]), FromArray(restoredPose["world_position"])) <= 0.001f
                && Quaternion.Angle(FromQuaternion(beforePose["world_rotation_xyzw"]), FromQuaternion(restoredPose["world_rotation_xyzw"])) <= 0.15f;
            string restoreName = name + "_restored";
            if (!restored)
                Debug.LogWarning("[KKAI calibration] Transform restoration tolerance exceeded after " + name);

            var record = KkaiReadOnlyCapture.Record(
                "baseline_snapshot", baseline, "result_snapshot", name, "controlled_field", field,
                "before_input", XYZ(before), "requested_input", XYZ(input), "after_input", XYZ(after),
                "restored_input", XYZ(restoredInput), "units", rotation ? "degrees" : "Unity unit",
                "coordinate_frame", space, "nominal_delta", XYZ(delta), "watched_bone_name", boneName,
                "studio_guide_key", guide.dicKey, "before_guide_target", beforePose,
                "after_guide_target", afterPose, "restored_guide_target", restoredPose,
                "result_frame_index", resultFrame, "restoration_frame_index", Time.frameCount, "restored", restored,
                "operator_action", "Codex changed the named Studio ChangeAmount field through the existing Runtime Unity Editor.");
            operations.Add(record);
            Write(Path.Combine(directory, restoreName + ".json"), record);
        }

        private IEnumerable<object> CaptureFrame(string name)
        {
            RequireSelection();
            string folder = Path.Combine(directory, name);
            Directory.CreateDirectory(folder);
            var frame = KkaiReadOnlyCapture.Capture(folder);
            try
            {
                while (frame.MoveNext())
                    yield return frame.Current;
            }
            finally
            {
                (frame as IDisposable)?.Dispose();
            }

            if (!File.Exists(Path.Combine(folder, "manifest.json")))
                throw new IOException("Frame export failed: " + name);

            RequireSelection();
            var observation = Observe(character, session, name);
            observation["camera"] = Pose(Camera.main ? Camera.main.transform : null);
            Write(Path.Combine(folder, "observation.json"), observation);
            if (name == "baseline" || name == "root_rotate_y" ||
                name == "fk_right_elbow_z_pos" || name == "fk_right_wrist_z_pos" ||
                name == "ik_right_wrist_y" || name == "final_restored")
            {
                try { CaptureViewport(Path.Combine(folder, "viewport.png")); }
                catch (Exception error) { Debug.LogWarning("[KKAI calibration] Viewport capture failed: " + error.Message); }
            }
        }

        private static void CaptureViewport(string path)
        {
            int x = Screen.width * 8 / 100;
            int y = Screen.height * 7 / 100;
            int width = Screen.width * 68 / 100;
            int height = Screen.height * 86 / 100;
            var texture = new Texture2D(width, height, TextureFormat.RGB24, false);
            try
            {
                texture.ReadPixels(new Rect(x, y, width, height), 0, 0, false);
                File.WriteAllBytes(path, texture.EncodeToPNG());
            }
            finally
            {
                UnityEngine.Object.Destroy(texture);
            }
        }

        private void RequireSelection()
        {
            if (!ReferenceEquals(character, SelectedCharacter()))
                throw new InvalidOperationException("The selected character changed.");
        }

        private void RestoreFK()
        {
            if (!fkActive)
                return;

            character.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
            Array.Copy(originalFK, settings.activeFK, originalFK.Length);
            fkActive = false;
        }

        private void RestoreIK()
        {
            if (!ikActive)
                return;

            wrist.guideObject.changeAmount.pos = originalWrist;
            character.ActiveKinematicMode(OICharInfo.KinematicMode.IK, false, false);
            Array.Copy(originalIK, settings.activeIK, originalIK.Length);
            ikActive = false;
        }

        private void RestorePose()
        {
            foreach (var pose in originals)
                pose.Restore();
        }

        private static IEnumerable<object> Settle(int frameCount)
        {
            for (int i = 0; i < frameCount; i++)
                yield return null;
        }

        private static Transform InputSpace(GuideObject guide)
        {
            return guide.parent && guide.nonconnect ? guide.parent : guide.transformTarget.parent;
        }

        private static Vector3 Axis(int index)
        {
            var result = Vector3.zero;
            result[index] = 1f;
            return result;
        }

        private static Vector3 FromArray(object value)
        {
            var array = (float[])value;
            return new Vector3(array[0], array[1], array[2]);
        }

        private static Quaternion FromQuaternion(object value)
        {
            var array = (float[])value;
            return new Quaternion(array[0], array[1], array[2], array[3]);
        }

        private sealed class LocalPose
        {
            private readonly Transform transform;
            private readonly Vector3 position, scale;
            private readonly Quaternion rotation;

            internal LocalPose(Transform target)
            {
                transform = target;
                position = target.localPosition;
                rotation = target.localRotation;
                scale = target.localScale;
            }

            internal void Restore()
            {
                if (!transform)
                    return;
                if (transform.localPosition != position)
                    transform.localPosition = position;
                if (transform.localRotation != rotation)
                    transform.localRotation = rotation;
                if (transform.localScale != scale)
                    transform.localScale = scale;
            }
        }
    }

    private static void Write(string path, object value)
    {
        var buffer = new StringBuilder();
        KkaiReadOnlyCapture.WriteJson(buffer, value);
        File.WriteAllText(path, buffer.Append('\n').ToString(), new UTF8Encoding(false));
    }
}

