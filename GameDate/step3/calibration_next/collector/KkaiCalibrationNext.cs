using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    public static IEnumerator RunNext(string output)
    {
        if (running) throw new InvalidOperationException("An experiment is already active.");
        var studio = Studio.Studio.Instance;
        var source = SelectedCharacter();
        if (!source.treeNodeObject || studio.dicObjectCtrl.Values.Any(item => ReferenceEquals(item.parentInfo, source)))
            throw new InvalidOperationException("Select one character without attached Studio nodes to duplicate.");
        var existing = new HashSet<int>(studio.dicObjectCtrl.Keys);
        var sceneCount = existing.Count;
        bool visible = source.treeNodeObject.visible;
        var sourceBefore = Observe(source, "source", "before");
        string id = Guid.NewGuid().ToString("N");
        string directory = Path.Combine(output, id);
        Directory.CreateDirectory(directory);
        OCIChar duplicate = null;
        bool complete = false;
        running = true;
        try
        {
            studio.Duplicate();
            var created = studio.dicObjectCtrl.Where(entry => !existing.Contains(entry.Key)).ToArray();
            if (created.Length != 1 || !(created[0].Value is OCIChar))
                throw new InvalidOperationException("Studio did not create exactly one test character.");
            duplicate = (OCIChar)created[0].Value;
            source.treeNodeObject.visible = false;
            studio.treeNodeCtrl.SelectSingle(duplicate.treeNodeObject, true);
            foreach (object value in Wait(120)) yield return value;
            var experiment = new NextExperiment(duplicate, directory, id);
            var run = experiment.Run();
            try
            {
                while (run.MoveNext()) yield return run.Current;
            }
            finally { run.Dispose(); }
            complete = true;
        }
        finally
        {
            try
            {
                if (duplicate != null && duplicate.treeNodeObject &&
                    !existing.Contains(duplicate.objectInfo.dicKey))
                    Studio.Studio.DeleteNode(duplicate.treeNodeObject);
                if (source.treeNodeObject)
                {
                    source.treeNodeObject.visible = visible;
                    studio.treeNodeCtrl.SelectSingle(source.treeNodeObject, true);
                }
            }
            finally { running = false; }
        }

        foreach (object value in Wait(45)) yield return value;
        yield return new WaitForEndOfFrame();
        NextWrite(Path.Combine(directory, "cleanup.json"), KkaiReadOnlyCapture.Record(
            "source_before", sourceBefore, "source_after", Observe(source, "source", "after"),
            "source_visible_before", visible, "source_visible_after", source.treeNodeObject.visible,
            "original_selection_restored", ReferenceEquals(source, SelectedCharacter()),
            "studio_objects_before", sceneCount, "studio_objects_after", studio.dicObjectCtrl.Count,
            "object_key_set_restored", existing.SetEquals(studio.dicObjectCtrl.Keys),
            "test_duplicate_removed", !studio.dicObjectCtrl.Values.Contains(duplicate)));
        if (complete) File.WriteAllText(Path.Combine(directory, "ready"), id, new UTF8Encoding(false));
        Debug.Log("[KKAI next] Closed-loop session complete.");
    }

    private static IEnumerable<object> Wait(int frames)
    {
        for (int i = 0; i < frames; i++) yield return null;
    }

    private static void NextWrite(string path, object value)
    {
        var buffer = new StringBuilder();
        KkaiReadOnlyCapture.WriteJson(buffer, value);
        File.WriteAllText(path, buffer.Append('\n').ToString(), new UTF8Encoding(false));
    }

    private sealed class NextExperiment
    {
        private static readonly string[] Axes = { "x", "y", "z" };
        private static readonly string[] Bones = {
            "cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R",
            "cf_j_arm00_L", "cf_j_forearm01_L", "cf_j_hand_L",
            "cf_j_thigh00_R", "cf_j_leg01_R", "cf_j_leg03_R",
            "cf_j_thigh00_L", "cf_j_leg01_L", "cf_j_leg03_L",
            "cf_j_hips", "cf_j_spine02", "cf_j_head", "cf_j_foot_R", "cf_j_foot_L"
        };
        private static readonly string[] Labels = {
            "right_shoulder", "right_elbow", "right_wrist", "left_shoulder", "left_elbow", "left_wrist",
            "right_hip", "right_knee", "right_ankle", "left_hip", "left_knee", "left_ankle",
            "pelvis", "torso", "head", "right_foot", "left_foot"
        };
        private readonly OCIChar c;
        private readonly GuideObject root;
        private readonly OICharInfo settings;
        private readonly string directory, session;
        private readonly bool[] fkGroups, ikGroups;
        private readonly Dictionary<GuideObject, Vector3[]> savedInputs;
        private readonly List<object> operations = new List<object>();
        private readonly Dictionary<Transform, Vector3[]> savedTransforms;
        private readonly Dictionary<Transform, Quaternion> savedRotations;
        private bool fkOn, ikOn;

        internal NextExperiment(OCIChar character, string directory, string session)
        {
            c = character;
            this.directory = directory;
            this.session = session;
            root = c.guideObject;
            settings = c.oiCharInfo;
            if (settings.enableFK || settings.enableIK || c.fkCtrl.enabled || c.finalIK.enabled)
                throw new InvalidOperationException("Select a test source with both FK and IK disabled.");
            fkGroups = (bool[])settings.activeFK.Clone();
            ikGroups = (bool[])settings.activeIK.Clone();
            savedInputs = c.listBones.Where(f => f != null).Select(f => f.guideObject)
                .Concat(c.listIKTarget.Where(i => i != null).Select(i => i.guideObject))
                .Concat(new[] { root }).Where(g => g && g.changeAmount != null).Distinct().ToDictionary(
                    g => g, g => new[] { g.changeAmount.pos, g.changeAmount.rot, g.changeAmount.scale });
            var transforms = c.charInfo.objTop.GetComponentsInChildren<Transform>(true);
            savedTransforms = transforms.ToDictionary(t => t, t => new[] { t.localPosition, t.localScale });
            savedRotations = transforms.ToDictionary(t => t, t => t.localRotation);
        }

        internal IEnumerator<object> Run()
        {
            foreach (object value in Frame("baseline")) yield return value;
            var right = new[] { FK(0), FK(1), FK(2) };
            var hand = IK(2);
            if (right.Any(item => item == null) || hand == null || !hand.guideObject.enablePos)
                throw new InvalidOperationException("Right-arm FK or right-hand IK targets are unavailable.");
            try
            {
                EnableFK(right);
                foreach (object value in Wait(30)) yield return value;
                foreach (object value in Frame("fk_enabled")) yield return value;

                for (int i = 0; i < 3; i++)
                    foreach (object value in FkTrial("fk_three_" + Labels[i], "fk_enabled", right[i], new Vector3(15, 25, 35)))
                        yield return value;

                var s = right[0].guideObject;
                var e = right[1].guideObject;
                var originalS = s.changeAmount.rot;
                var originalE = e.changeAmount.rot;
                try
                {
                    var shoulderA = new Vector3(11, -19, 27);
                    var elbowA = new Vector3(-13, 17, 29);
                    s.changeAmount.rot = shoulderA;
                    e.changeAmount.rot = elbowA;
                    foreach (object value in Wait(30)) yield return value;
                    foreach (object value in Frame("fk_nonzero_reference")) yield return value;
                    var elbowB = elbowA + new Vector3(7, -9, 12);
                    foreach (object value in FkTrial("fk_nonzero_elbow_absolute", "fk_nonzero_reference", right[1], elbowB))
                        yield return value;

                    var shoulderB = shoulderA + new Vector3(8, 6, -9);
                    s.changeAmount.rot = shoulderB;
                    foreach (object value in Wait(30)) yield return value;
                    foreach (object value in Frame("fk_chain_shoulder")) yield return value;
                    e.changeAmount.rot = elbowB;
                    foreach (object value in Wait(30)) yield return value;
                    foreach (object value in Frame("fk_chain_shoulder_elbow")) yield return value;
                    operations.Add(KkaiReadOnlyCapture.Record(
                        "kind", "FK sequential", "controlled_field", "GuideObject.ChangeAmount.rot",
                        "baseline_snapshot", "fk_nonzero_reference", "result_snapshot", "fk_chain_shoulder_elbow",
                        "intermediate_snapshot", "fk_chain_shoulder", "units", "degrees", "coordinate_space", "FK local rotation",
                        "target_ids", new[] { s.dicKey, e.dicKey },
                        "before", new[] { XYZ(shoulderA), XYZ(elbowA) },
                        "requested", new[] { XYZ(shoulderB), XYZ(elbowB) },
                        "after", new[] { XYZ(s.changeAmount.rot), XYZ(e.changeAmount.rot) },
                        "actual_local_rotation_xyzw", new[] { XYZW(s.transformTarget.localRotation), XYZW(e.transformTarget.localRotation) },
                        "restored", new[] { XYZ(originalS), XYZ(originalE) }, "restore_by", "fk_after_chain", "wait_frames_per_write", 30));
                }
                finally { s.changeAmount.rot = originalS; e.changeAmount.rot = originalE; }
                foreach (object value in Wait(30)) yield return value;
                foreach (object value in Frame("fk_after_chain")) yield return value;

                var extended = new[] { 3, 4, 5, 7, 10, 13, 14 }.Select(FK).Where(item => item != null).ToArray();
                DisableFK();
                RestoreTransforms();
                EnableFK(extended);
                foreach (object value in Wait(30)) yield return value;
                foreach (object value in Frame("fk_extended_enabled")) yield return value;
                foreach (int index in new[] { 3, 4, 5, 7, 10, 13, 14 })
                {
                    var fk = FK(index);
                    if (fk == null) continue;
                    var delta = index == 7 || index == 10 ? Vector3.right * 12 : Vector3.forward * 12;
                    foreach (object value in FkTrial("fk_control_" + Labels[index], "fk_extended_enabled", fk,
                        fk.guideObject.changeAmount.rot + delta)) yield return value;
                }
                DisableFK();
                RestoreInputsAndTransforms();
                foreach (object value in Wait(45)) yield return value;
                foreach (object value in Frame("after_fk_restored")) yield return value;

                var deltaRoot = new Vector3(0.17f, 0.06f, -0.12f);
                var rootParent = InputParent(root);
                root.changeAmount.pos = savedInputs[root][0] + (rootParent ? rootParent.InverseTransformVector(deltaRoot) : deltaRoot);
                root.changeAmount.rot = new Vector3(8, 32, -6);
                foreach (object value in Wait(30)) yield return value;
                foreach (object value in Frame("root_transformed_ik_off")) yield return value;

                EnableIK(OIBoneInfo.BoneGroup.RightArm);
                foreach (object value in Wait(45)) yield return value;
                foreach (object value in Frame("ik_transformed_reference")) yield return value;
                for (int axis = 0; axis < 3; axis++)
                {
                    var offset = Vector3.zero;
                    offset[axis] = 0.04f;
                    foreach (object value in IkTrial("ik_right_hand_world_" + Axes[axis], "ik_transformed_reference", hand, offset))
                        yield return value;
                }
                foreach (object value in IkTrial("ik_right_hand_combined", "ik_transformed_reference", hand, new Vector3(-0.03f, 0.035f, 0.025f)))
                    yield return value;
                DisableIK();
                RestoreInputsAndTransforms();
                foreach (object value in Wait(60)) yield return value;
                foreach (object value in Frame("after_ik_restored")) yield return value;

                EnableIK(OIBoneInfo.BoneGroup.LeftArm | OIBoneInfo.BoneGroup.LeftLeg | OIBoneInfo.BoneGroup.RightLeg);
                foreach (object value in Wait(45)) yield return value;
                foreach (object value in Frame("ik_extended_reference")) yield return value;
                foreach (int index in new[] { 5, 8, 11 })
                {
                    var target = IK(index);
                    if (target == null || !target.guideObject.enablePos) continue;
                    foreach (object value in IkTrial("ik_control_" + Labels[index], "ik_extended_reference", target, Vector3.up * 0.025f))
                        yield return value;
                }

                DisableIK();
                RestoreInputsAndTransforms();
                foreach (object value in Wait(120)) yield return value;
                foreach (object value in Frame("final_restored")) yield return value;

                foreach (object value in GeometryProbe(directory)) yield return value;
            }
            finally
            {
                DisableIK();
                DisableFK();
                RestoreInputsAndTransforms();
            }
            NextWrite(Path.Combine(directory, "operations.json"), operations);
        }

        private OCIChar.BoneInfo FK(int index)
        {
            return c.listBones.SingleOrDefault(f => f != null && f.guideObject && f.guideObject.transformTarget
                && f.guideObject.transformTarget.name == Bones[index]);
        }

        private OCIChar.IKInfo IK(int index)
        {
            return c.listIKTarget.SingleOrDefault(f => f != null && f.boneObject && f.boneObject.name == Bones[index]);
        }

        private IEnumerable<object> FkTrial(string name, string baseline, OCIChar.BoneInfo fk, Vector3 value)
        {
            var guide = fk.guideObject;
            var before = guide.changeAmount.rot;
            var pose = Pose(guide.transformTarget);
            Dictionary<string, object> result;
            try
            {
                guide.changeAmount.rot = value;
                foreach (object step in Wait(30)) yield return step;
                foreach (object step in Frame(name)) yield return step;
                result = KkaiReadOnlyCapture.Record(
                    "kind", "FK", "controlled_field", "GuideObject.ChangeAmount.rot", "target_id", guide.dicKey,
                    "baseline_snapshot", baseline, "result_snapshot", name,
                    "before", XYZ(before), "requested", XYZ(value), "after", XYZ(guide.changeAmount.rot),
                    "before_target", pose, "after_target", Pose(guide.transformTarget), "units", "degrees",
                    "coordinate_space", "absolute FK Euler inputs; actual Transform.localRotation",
                    "unity_quaternion_euler_xyzw", XYZW(Quaternion.Euler(guide.changeAmount.rot)),
                    "wait_frames", 30);
            }
            finally { guide.changeAmount.rot = before; }
            foreach (object step in Wait(30)) yield return step;
            result["restored"] = XYZ(guide.changeAmount.rot);
            result["restored_target"] = Pose(guide.transformTarget);
            operations.Add(result);
        }

        private IEnumerable<object> IkTrial(string name, string baseline, OCIChar.IKInfo ik, Vector3 offset)
        {
            var guide = ik.guideObject;
            var before = guide.changeAmount.pos;
            var beforeGuide = FullGuide(guide);
            var beforeSolver = Pose(ik.targetObject);
            var beforeWrist = Pose(ik.boneObject);
            var requested = InputForWorldPoint(guide, guide.transformTarget.position + offset);
            Dictionary<string, object> result;
            try
            {
                guide.changeAmount.pos = requested;
                foreach (object step in Wait(45)) yield return step;
                foreach (object step in Frame(name)) yield return step;
                result = KkaiReadOnlyCapture.Record(
                    "kind", "IK", "controlled_field", "GuideObject.ChangeAmount.pos", "target_id", guide.dicKey,
                    "baseline_snapshot", baseline, "result_snapshot", name,
                    "before", XYZ(before), "requested", XYZ(requested), "after", XYZ(guide.changeAmount.pos),
                    "units", "Unity unit", "coordinate_space", "world offset converted to raw GuideObject input",
                    "requested_world_offset", XYZ(offset), "before_guide", beforeGuide, "after_guide", FullGuide(guide),
                    "before_solver", beforeSolver, "after_solver", Pose(ik.targetObject),
                    "before_effector_bone", beforeWrist, "after_effector_bone", Pose(ik.boneObject),
                    "distance_to_solver_target", Vector3.Distance(ik.boneObject.position, ik.targetObject.position), "wait_frames", 45);
            }
            finally { guide.changeAmount.pos = before; }
            foreach (object step in Wait(45)) yield return step;
            result["restored"] = XYZ(guide.changeAmount.pos);
            result["restored_guide"] = FullGuide(guide);
            operations.Add(result);
        }

        private IEnumerable<object> Frame(string name)
        {
            if (!ReferenceEquals(c, SelectedCharacter()))
                throw new InvalidOperationException("The disposable test instance is no longer selected.");
            string path = Path.Combine(directory, name);
            Directory.CreateDirectory(path);
            IEnumerator capture = KkaiReadOnlyCapture.Capture(path);
            try { while (capture.MoveNext()) yield return capture.Current; }
            finally { (capture as IDisposable)?.Dispose(); }
            if (!File.Exists(Path.Combine(path, "manifest.json")))
                throw new IOException("Missing frame: " + name);
            var observation = Observe(c, session, name);
            observation["root_guide"] = FullGuide(root);
            observation["camera"] = Pose(Camera.main ? Camera.main.transform : null);
            observation["scene_version"] = Studio.Studio.Instance.sceneInfo.version.ToString();
            observation["mapping"] = MapControls();
            NextWrite(Path.Combine(path, "observation.json"), observation);
            if (name == "baseline")
                NextWrite(Path.Combine(directory, "bindposes.json"), Bindposes(c));
            if (name == "baseline" || name == "fk_chain_shoulder_elbow" || name == "ik_right_hand_combined"
                || name == "fk_control_right_knee" || name == "final_restored")
            {
                try { Viewport(Path.Combine(path, "viewport.png")); }
                catch (Exception error) { Debug.LogWarning("[KKAI next] Viewport: " + error.Message); }
            }
        }

        private List<object> MapControls()
        {
            var result = new List<object>();
            for (int i = 0; i < Bones.Length; i++)
            {
                var fk = FK(i);
                var ik = IK(i);
                result.Add(KkaiReadOnlyCapture.Record(
                    "semantic", Labels[i], "bone_name", Bones[i],
                    "fk", fk == null ? null : KkaiReadOnlyCapture.Record(
                        "studio_bone_id", fk.boneID, "group_mask", (int)fk.boneGroup,
                        "guide_active", fk.active, "guide", FullGuide(fk.guideObject)),
                    "ik", ik == null ? null : KkaiReadOnlyCapture.Record(
                        "group_mask", (int)ik.boneGroup, "guide_active", ik.active, "guide", FullGuide(ik.guideObject),
                        "solver_target", Pose(ik.targetObject), "effector_bone", Pose(ik.boneObject), "target_base", Pose(ik.baseObject))));
            }
            return result;
        }

        private void EnableFK(OCIChar.BoneInfo[] candidates)
        {
            fkOn = true;
            for (int i = 0; i < FKCtrl.parts.Length; i++) settings.activeFK[i] =
                candidates.Any(item => (item.boneGroup & FKCtrl.parts[i]) != 0);
            c.ActiveKinematicMode(OICharInfo.KinematicMode.FK, true, false);
        }

        private void DisableFK()
        {
            if (!fkOn) return;
            c.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
            Array.Copy(fkGroups, settings.activeFK, fkGroups.Length);
            fkOn = false;
        }

        private void EnableIK(OIBoneInfo.BoneGroup groups)
        {
            ikOn = true;
            for (int i = 0; i < settings.activeIK.Length; i++) settings.activeIK[i] = ((1 << i) & (int)groups) != 0;
            c.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
        }

        private void DisableIK()
        {
            if (!ikOn) return;
            c.ActiveKinematicMode(OICharInfo.KinematicMode.IK, false, false);
            Array.Copy(ikGroups, settings.activeIK, ikGroups.Length);
            ikOn = false;
        }

        private void RestoreInputsAndTransforms()
        {
            foreach (var item in savedInputs)
            {
                var change = item.Key.changeAmount;
                change.pos = item.Value[0];
                change.rot = item.Value[1];
                change.scale = item.Value[2];
            }
            RestoreTransforms();
        }

        private void RestoreTransforms()
        {
            foreach (var item in savedTransforms)
            {
                item.Key.localPosition = item.Value[0];
                item.Key.localScale = item.Value[1];
                item.Key.localRotation = savedRotations[item.Key];
            }
        }
    }

    private static Transform InputParent(GuideObject guide)
    {
        return guide.parent && guide.nonconnect ? guide.parent : guide.transformTarget.parent;
    }

    private static Vector3 InputForWorldPoint(GuideObject guide, Vector3 worldPoint)
    {
        var parent = InputParent(guide);
        return parent ? parent.InverseTransformPoint(worldPoint) : worldPoint;
    }

    private static Dictionary<string, object> FullGuide(GuideObject guide)
    {
        if (!guide) return null;
        var data = ReadGuide(guide);
        data["target_parent"] = guide.transformTarget ? Pose(guide.transformTarget.parent) : null;
        data["effective_input_parent"] = guide.transformTarget ? Pose(InputParent(guide)) : null;
        data["write_branch"] = guide.parent && guide.nonconnect ? "explicit_parent.TransformPoint" : "target.localPosition";
        return data;
    }

    private static void Viewport(string path)
    {
        int x = Screen.width * 8 / 100, y = Screen.height * 7 / 100;
        int width = Screen.width * 70 / 100, height = Screen.height * 86 / 100;
        var texture = new Texture2D(width, height, TextureFormat.RGB24, false);
        try
        {
            texture.ReadPixels(new Rect(x, y, width, height), 0, 0, false);
            File.WriteAllBytes(path, texture.EncodeToPNG());
        }
        finally { UnityEngine.Object.Destroy(texture); }
    }
}

