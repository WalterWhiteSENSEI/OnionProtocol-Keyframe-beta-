using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using BepInEx.Bootstrap;
using Studio;
using UnityEngine;

public static class KkaiReadOnlyCapture
{
    private const string CharacterId = "character_001";
    private const string SnapshotId = "initial";
    private const string Description = "Current pose of the selected character, without pose or animation edits by the capture.";
    private const string Stage = "Unity WaitForEndOfFrame on the main thread, after the normal Update and LateUpdate passes and camera/GUI rendering. No custom plugin callback order was measured.";

    public static IEnumerator Capture(string outputPath)
    {
        var studio = Studio.Studio.Instance;
        if (!studio)
            throw new InvalidOperationException("Open CharaStudio before capturing.");

        var selected = Studio.Studio.GetSelectObjectCtrl();
        if (selected == null || selected.Length != 1 || !(selected[0] is OCIChar))
            throw new InvalidOperationException("Select exactly one character in the Studio workspace.");

        var character = (OCIChar)selected[0];
        yield return new WaitForEndOfFrame();

        try
        {
            new Session(character).Export(outputPath);
            Debug.Log("[KKAI] Initial snapshot exported.");
        }
        catch (Exception error)
        {
            Debug.LogError("[KKAI] Capture failed: " + error.GetType().Name + ": " + error.Message);
        }
    }

    private sealed class Session
    {
        private readonly OCIChar character;
        private readonly Transform top;
        private readonly Dictionary<Transform, HashSet<string>> bones =
            new Dictionary<Transform, HashSet<string>>();
        private readonly Dictionary<Component, List<object>> registrations =
            new Dictionary<Component, List<object>>();
        private readonly int frame;

        internal Session(OCIChar character)
        {
            this.character = character;
            if (!character.charInfo || !character.charInfo.objTop)
                throw new InvalidOperationException("The character hierarchy is still unavailable.");

            top = character.charInfo.objTop.transform;
            frame = Time.frameCount;
        }

        internal void Export(string outputPath)
        {
            foreach (var renderer in top.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                foreach (var bone in renderer.bones)
                    AddBone(bone, "SkinnedMeshRenderer.bones");

                AddBone(renderer.rootBone, "SkinnedMeshRenderer.rootBone");
            }

            if (!bones.Values.Any(sources => sources.Contains("SkinnedMeshRenderer.bones")))
                throw new InvalidOperationException("No skinning bones were found. Wait for the character to finish loading.");

            AddHierarchy(character.charInfo.objBodyBone, "ChaInfo.objBodyBone hierarchy");
            AddHierarchy(character.charInfo.objHeadBone, "ChaInfo.objHeadBone hierarchy");
            var landmarks = ReadLandmarks();
            var controllers = ReadControllers();
            var colliderData = ReadColliders();
            var orderedBones = bones.Keys.OrderBy(PathOf, StringComparer.Ordinal).ToArray();
            var ids = new HashSet<string>(orderedBones.Select(PathOf), StringComparer.Ordinal);
            if (ids.Count != orderedBones.Length || orderedBones.Any(bone => bone.parent && !ids.Contains(PathOf(bone.parent))))
                throw new InvalidOperationException("The skeleton has a duplicate ID or an unresolved parent.");

            var staticBones = orderedBones.Select(bone => Record(
                "id", PathOf(bone), "name", DisplayName(bone), "path", PathOf(bone),
                "parent_id", PathOf(bone.parent), "component_type", typeof(Transform).FullName,
                "source", bones[bone].OrderBy(source => source, StringComparer.Ordinal).ToArray(), "rest_local_matrix", null, "rest_source", null,
                "rest_local_position", null, "rest_local_rotation_xyzw", null, "rest_local_scale", null,
                "anatomical_axes", null)).ToArray();
            var frameBones = orderedBones.Select(ReadBonePose).ToArray();
            if (frame != Time.frameCount)
                throw new InvalidOperationException("The observation crossed a frame boundary.");

            var plugins = Chainloader.PluginInfos.Values
                .Where(plugin => new[] { "Modding API", "KKPE", "Colliders", "Cloth colliders support", "Runtime Unity Editor" }
                    .Contains(plugin.Metadata.Name))
                .OrderBy(plugin => plugin.Metadata.Name, StringComparer.Ordinal)
                .Select(plugin => Record("name", plugin.Metadata.Name, "version", plugin.Metadata.Version.ToString()))
                .ToArray();
            var manifest = Record(
                "schema", "kkai.game.raw.v1", "capture_version", "1.1.0", "game", "Koikatu",
                "character_id", CharacterId, "source", "Existing Runtime Unity Editor REPL, one-shot, read-only runtime capture",
                "game_version", null, "unity_version", Application.unityVersion, "studio_version", string.IsNullOrEmpty(Application.version) ? null : Application.version,
                "studio_version_source", "UnityEngine.Application.version in the CharaStudio process",
                "plugins", plugins, "bepinex_assembly_version", typeof(Chainloader).Assembly.GetName().Version.ToString(),
                "coordinate_system", Record("handedness", null, "x_direction", null, "y_direction", null, "z_direction", null,
                    "length_unit", "Unity world unit", "metres_per_unit", null, "quaternion_order", "xyzw",
                    "matrix_layout", "JSON rows; values acquired directly from Matrix4x4[row,column]",
                    "matrix_vector_convention", "column vectors; Unity Matrix4x4.MultiplyPoint3x4",
                    "evidence", "Local and world properties are read from Unity Transform. World matrices were checked against TransformPoint on origin and unit basis vectors."),
                "skeleton_file", "skeleton.json", "colliders_file", "colliders.json",
                "frames", new[] { Record("snapshot_id", SnapshotId, "file", "snapshots/initial.json", "description", Description) });
            var skeleton = Record("character_id", CharacterId, "bones", staticBones, "semantic_landmarks", landmarks);
            var snapshot = Record(
                "snapshot_id", SnapshotId, "character_id", CharacterId, "frame_index", frame,
                "description", Description, "capture_stage", Stage, "bones", frameBones,
                "controllers", controllers, "colliders", colliderData.Select(item => item[1]).ToArray(),
                "kinematic_modes", ReadModes());
            var staticColliders = Record("character_id", CharacterId, "colliders", colliderData.Select(item => item[0]).ToArray(),
                "scan_scope", "Selected character hierarchy and exact collider references from Dynamic Bone and Cloth consumers in that hierarchy.",
                "unity_layer_ignore_matrix", Layers());

            Publish(outputPath, new[] { "skeleton.json", "colliders.json", "snapshots/initial.json", "manifest.json" },
                new[] { skeleton, staticColliders, snapshot, manifest });
        }

        private void AddHierarchy(GameObject root, string source)
        {
            if (!root)
                return;
            foreach (var node in root.GetComponentsInChildren<Transform>(true))
                AddBone(node, source);
        }

        private void AddBone(Transform transform, string source)
        {
            if (!transform)
                return;

            HashSet<string> sources;
            if (!bones.TryGetValue(transform, out sources))
            {
                sources = new HashSet<string>(StringComparer.Ordinal);
                bones.Add(transform, sources);
                AddBone(transform.parent, "Transform ancestor");
            }

            sources.Add(source);
        }

        private string DisplayName(Transform transform)
        {
            return transform != top && transform.IsChildOf(top) ? transform.name : null;
        }

        private string PathOf(Transform transform)
        {
            if (!transform)
                return null;

            var segments = new Stack<string>();
            for (var node = transform; node; node = node.parent)
            {
                var display = DisplayName(node);
                string name = node == top ? "@character" : display == null ? "@scene" : Uri.EscapeDataString(display);
                segments.Push(name + "[" + node.GetSiblingIndex().ToString(CultureInfo.InvariantCulture) + "]");
            }

            return "/@scene-id[" + transform.gameObject.scene.GetHashCode().ToString(CultureInfo.InvariantCulture)
                + "]/" + string.Join("/", segments.ToArray());
        }

        private Dictionary<string, object> ReadLandmarks()
        {
            var animator = character.charInfo.animBody;
            bool mapped = animator && animator.isInitialized && animator.isHuman;
            var result = Record(
                "pelvis", Landmark(animator, mapped, "Hips", "cf_j_hips", null),
                "chest", Landmark(animator, mapped, "Chest", "cf_j_spine03", "cf_s_spine03"),
                "head", Landmark(animator, mapped, "Head", "cf_j_head", "cf_s_head"));

            foreach (string side in new[] { "Left", "Right" })
            {
                string key = side.ToLowerInvariant() + "_";
                string suffix = "_" + side[0];
                result.Add(key + "shoulder", Landmark(animator, mapped, side + "UpperArm", "cf_j_arm00" + suffix, "cf_s_arm01" + suffix));
                result.Add(key + "elbow", Landmark(animator, mapped, side + "LowerArm", "cf_j_forearm01" + suffix, "cf_s_forearm01" + suffix));
                result.Add(key + "wrist", Landmark(animator, mapped, side + "Hand", "cf_j_hand" + suffix, "cf_s_wrist" + suffix));
                result.Add(key + "hand", Landmark(animator, mapped, side + "Hand", "cf_j_hand" + suffix, "cf_s_hand" + suffix));
                result.Add(key + "hip", Landmark(animator, mapped, side + "UpperLeg", "cf_j_thigh00" + suffix, "cf_s_thigh01" + suffix));
                result.Add(key + "knee", Landmark(animator, mapped, side + "LowerLeg", "cf_j_leg01" + suffix, "cf_s_leg01" + suffix));
                result.Add(key + "ankle", Landmark(animator, mapped, side + "Foot", "cf_j_leg03" + suffix, "cf_s_leg03" + suffix));
                result.Add(key + "foot", Landmark(animator, mapped, side + "Foot", "cf_j_foot" + suffix, "cf_j_foot" + suffix));
            }

            return result;
        }

        private object Landmark(Animator animator, bool mapped, string humanName, string jointName, string skinName)
        {
            var bone = mapped ? animator.GetBoneTransform((HumanBodyBones)Enum.Parse(typeof(HumanBodyBones), humanName)) : null;
            if (bone)
            {
                bool skinning = IsSkinned(bone);
                AddBone(bone, "Animator.GetBoneTransform(" + humanName + ")");
                return Record("bone_id", PathOf(bone), "deform_bone_id", skinning ? PathOf(bone) : null,
                    "evidence", "Animator.GetBoneTransform(" + humanName + ")",
                    "status", skinning ? "confirmed" : "tentative");
            }

            var joint = FindBodyBone(jointName);
            var deform = skinName == null ? null : FindBodyBone(skinName);
            if (!IsSkinned(deform))
                deform = null;

            return Record("bone_id", PathOf(joint), "deform_bone_id", PathOf(deform),
                "evidence", joint ? "Unique Koikatu body-hierarchy Transform name; see its hierarchy path, skinning source, and Studio controller bone references." : null,
                "status", joint ? "tentative" : "unknown");
        }

        private Transform FindBodyBone(string name)
        {
            var matches = bones.Where(entry => entry.Key.name == name &&
                entry.Value.Contains("ChaInfo.objBodyBone hierarchy")).Take(2).ToArray();
            return matches.Length == 1 ? matches[0].Key : null;
        }

        private bool IsSkinned(Transform bone)
        {
            HashSet<string> sources;
            return bone && bones.TryGetValue(bone, out sources) && sources.Contains("SkinnedMeshRenderer.bones");
        }

        private bool IsJointOrSkinned(Transform bone)
        {
            HashSet<string> sources;
            return bones.TryGetValue(bone, out sources) &&
                (sources.Contains("SkinnedMeshRenderer.bones") ||
                 sources.Contains("OCIChar.BoneInfo.guideObject.transformTarget") ||
                 sources.Contains("OCIChar.IKInfo.boneObject") ||
                 sources.Any(source => source.StartsWith("Animator.GetBoneTransform(", StringComparison.Ordinal)));
        }


        private Dictionary<string, object>[] ReadControllers()
        {
            if (character.listBones == null || character.listIKTarget == null)
                return null;

            var controllers = new List<Dictionary<string, object>>();
            var fkEnabled = ReadFkEnabled(character.fkCtrl);
            int index = 0;
            foreach (var bone in character.listBones)
            {
                int slot = index++;
                if (bone == null || !bone.guideObject)
                    continue;

                var guide = bone.guideObject;
                var target = guide.transformTarget;
                AddBone(target, "OCIChar.BoneInfo.guideObject.transformTarget");
                bool enabled;
                var data = Controller("fk", slot, bone.GetType(), guide, target, null, bone.active,
                    target && fkEnabled.TryGetValue(target, out enabled) ? (bool?)enabled : null, bone.boneGroup);
                data.Add("studio_bone_id", bone.boneID);
                data.Add("source", "OCIChar.listBones; FKCtrl.TargetInfo for per-entry enable; FK writes local rotation via Quaternion.Euler(ChangeAmount.rot).");
                controllers.Add(data);
            }

            index = 0;
            foreach (var ik in character.listIKTarget)
            {
                int slot = index++;
                if (ik == null || !ik.guideObject)
                    continue;

                AddBone(ik.boneObject, "OCIChar.IKInfo.boneObject");
                var data = Controller("ik", slot, ik.GetType(), ik.guideObject, ik.boneObject, ik.targetObject,
                    ik.active, null, ik.boneGroup);
                data.Add("base_object_path", PathOf(ik.baseObject));
                data.Add("source", "OCIChar.listIKTarget; group and component enable states are listed under kinematic_modes.");
                controllers.Add(data);
            }

            return controllers.ToArray();
        }

        private static Dictionary<Transform, bool> ReadFkEnabled(FKCtrl control)
        {
            var result = new Dictionary<Transform, bool>();
            if (!control)
                return result;

            var field = typeof(FKCtrl).GetField("listBones", BindingFlags.Instance | BindingFlags.NonPublic);
            var targets = field == null ? null : field.GetValue(control) as IEnumerable;
            if (targets == null)
                return result;

            foreach (object target in targets)
            {
                var type = target.GetType();
                var transform = (Transform)type.GetProperty("transform").GetValue(target, null);
                if (transform)
                    result[transform] = (bool)type.GetProperty("enable").GetValue(target, null);
            }

            return result;
        }

        private Dictionary<string, object> Controller(string mode, int slot, Type type, GuideObject guide,
            Transform bone, Transform target, bool guideObjectActiveSelf, bool? enabled, Enum group)
        {
            var change = guide.changeAmount;
            return Record("id", mode + ":" + guide.dicKey + ":" + slot, "component_type", TypeName(type),
                "studio_guide_key", guide.dicKey, "bone_id", PathOf(bone), "group", EnumValue(group),
                "target_path", PathOf(target), "target_world_position", target ? Vec(target.position) : null,
                "target_world_rotation_xyzw", target ? Quat(target.rotation) : null, "enabled", enabled,
                "guide_object_active_self", guideObjectActiveSelf,
                "parameters", change == null ? null : Record("pos", Vec(change.pos), "rot", Vec(change.rot), "scale", Vec(change.scale),
                    "space", "GuideObject position and rotation use target local space, or the explicit guide parent when parent exists and nonconnect is true. FK rotation targets localRotation. Scale space is unverified.",
                    "units", "pos in Unity units; rot in degrees as input to Quaternion.Euler; scale is dimensionless.",
                    "position_control_enabled", guide.enablePos, "rotation_control_enabled", guide.enableRot,
                    "nonconnect", guide.nonconnect, "explicit_guide_parent_path", PathOf(guide.parent)),
                "rotation_order", null, "rotation_limits", null, "zero_source", null);
        }

        private object ReadModes()
        {
            var settings = character.oiCharInfo;
            return Record("studio_enable_fk", settings.enableFK, "studio_fk_groups_raw", settings.activeFK,
                "studio_enable_ik", settings.enableIK, "studio_ik_groups_raw", settings.activeIK,
                "fk_component_enabled", Enabled(character.fkCtrl), "ik_component_enabled", Enabled(character.ikCtrl),
                "final_ik_component_enabled", Enabled(character.finalIK));
        }

        private static bool? Enabled(Behaviour behaviour)
        {
            return behaviour ? (bool?)behaviour.enabled : null;
        }

        private List<object[]> ReadColliders()
        {
            foreach (var dynamicBone in top.GetComponentsInChildren<DynamicBone>(true))
                AddRegistrations(dynamicBone, dynamicBone.m_Colliders, dynamicBone.m_Root, "m_Colliders");
            foreach (var dynamicBone in top.GetComponentsInChildren<DynamicBone_Ver01>(true))
                AddRegistrations(dynamicBone, dynamicBone.m_Colliders, dynamicBone.m_Root, "m_Colliders");
            foreach (var dynamicBone in top.GetComponentsInChildren<DynamicBone_Ver02>(true))
                AddRegistrations(dynamicBone, dynamicBone.Colliders, null, "Colliders");
            foreach (var cloth in top.GetComponentsInChildren<Cloth>(true))
            {
                AddRegistrations(cloth, cloth.capsuleColliders, null, "capsuleColliders");
                var spheres = cloth.sphereColliders;
                if (spheres != null)
                    for (int i = 0; i < spheres.Length; i++)
                    {
                        Register(cloth, spheres[i].first, null, "sphereColliders[" + i + "].first");
                        Register(cloth, spheres[i].second, null, "sphereColliders[" + i + "].second");
                    }
            }

            var components = new HashSet<Component>(top.GetComponentsInChildren<Collider>(true).Cast<Component>());
            components.UnionWith(top.GetComponentsInChildren<DynamicBoneCollider>(true).Cast<Component>());
            components.UnionWith(registrations.Keys);
            return components.Where(component => component).OrderBy(ColliderId, StringComparer.Ordinal).Select(ReadCollider).ToList();
        }

        private void AddRegistrations<T>(Component consumer, IEnumerable<T> colliders, Transform root, string field) where T : Component
        {
            if (colliders == null)
                return;

            int index = 0;
            foreach (var collider in colliders)
                Register(consumer, collider, root, field + "[" + index++ + "]");
        }

        private void Register(Component consumer, Component collider, Transform root, string field)
        {
            if (!collider)
                return;

            List<object> consumers;
            if (!registrations.TryGetValue(collider, out consumers))
            {
                consumers = new List<object>();
                registrations.Add(collider, consumers);
            }

            consumers.Add(Record("consumer_path", PathOf(consumer.transform), "consumer_type", TypeName(consumer.GetType()),
                "consumer_component_id", ColliderId(consumer), "consumer_root_path", PathOf(root),
                "consumer_enabled", consumer is Cloth ? (bool?)((Cloth)consumer).enabled : Enabled(consumer as Behaviour),
                "consumer_active", consumer.gameObject.activeInHierarchy, "registration", field));
        }

        private string ColliderId(Component component)
        {
            var peers = component.GetComponents(component.GetType());
            return PathOf(component.transform) + "#" + component.GetType().FullName + "[" + Array.IndexOf(peers, component) + "]";
        }

        private object[] ReadCollider(Component component)
        {
            string shape = "other";
            object center = null, direction = null, bound = null, radius = null, height = null;
            var dynamicCollider = component as DynamicBoneCollider;
            var physicsCollider = component as Collider;
            var sphere = component as SphereCollider;
            var capsule = component as CapsuleCollider;
            var box = component as BoxCollider;
            if (dynamicCollider)
            {
                shape = dynamicCollider.m_Height > dynamicCollider.m_Radius ? "capsule" : "sphere";
                center = Vec(dynamicCollider.m_Center);
                direction = EnumValue(dynamicCollider.m_Direction);
                bound = EnumValue(dynamicCollider.m_Bound);
                radius = dynamicCollider.m_Radius;
                height = dynamicCollider.m_Height;
            }
            else if (sphere)
            {
                shape = "sphere";
                center = Vec(sphere.center);
                radius = sphere.radius;
            }
            else if (capsule)
            {
                shape = "capsule";
                center = Vec(capsule.center);
                direction = Record("value", capsule.direction, "name", null);
                radius = capsule.radius;
                height = capsule.height;
            }
            else if (box)
            {
                center = Vec(box.center);
            }

            var owner = component.transform;
            var path = PathOf(owner);
            var associated = owner;
            while (associated && (!IsJointOrSkinned(associated) || associated == top || !associated.IsChildOf(top)))
                associated = associated.parent;

            List<object> consumers;
            bool registered = registrations.TryGetValue(component, out consumers);
            string role = dynamicCollider ? "Dynamic Bone particle collider"
                : registered ? "Unity Cloth registration; other uses unknown" : null;
            bool enabled = dynamicCollider ? dynamicCollider.enabled : physicsCollider.enabled;
            bool active = component.gameObject.activeInHierarchy;
            var id = ColliderId(component);
            var metadata = Record("id", id, "object_path", path, "owner_transform_path", path,
                "bone_id", PathOf(associated), "bone_association_source", associated ? "Nearest skinned/Studio controller/Avatar joint ancestor, including self; semantic ownership is unverified" : null,
                "component_type", TypeName(component.GetType()), "shape_type", shape,
                "center_local_raw", center, "direction_raw", direction, "radius_raw", radius, "height_raw", height,
                "bound_raw", bound, "enabled", enabled, "active", active, "collision_role", role,
                "collision_filters", Record("registrations", registered ? consumers : new List<object>(),
                    "unity_layer", physicsCollider ? (int?)physicsCollider.gameObject.layer : null, "individual_physics_pairs", null),
                "is_trigger", physicsCollider ? (bool?)physicsCollider.isTrigger : null, "box_size_local_raw", box ? Vec(box.size) : null,
                "source", dynamicCollider ? "Assembly-CSharp DynamicBoneCollider raw fields" : "UnityEngine Collider raw properties");
            var pose = Record("id", id, "world_matrix", WorldMatrix(owner),
                "lossy_scale", Vec(owner.lossyScale), "enabled", enabled, "active", active,
                "center_local_raw", center, "direction_raw", direction, "radius_raw", radius, "height_raw", height, "bound_raw", bound);
            return new object[] { metadata, pose };
        }

        private object Layers()
        {
            return Enumerable.Range(0, 32).Select(a => Enumerable.Range(0, 32)
                .Select(b => Physics.GetIgnoreLayerCollision(a, b)).ToArray()).ToArray();
        }

        private Dictionary<string, object> ReadBonePose(Transform bone)
        {
            var position = bone.localPosition;
            var rotation = bone.localRotation;
            var scale = bone.localScale;
            return Record("id", PathOf(bone), "local_position", Vec(position), "local_rotation_xyzw", Quat(rotation),
                "local_scale", Vec(scale), "world_position", Vec(bone.position), "world_rotation_xyzw", Quat(bone.rotation),
                "local_matrix", Matrix(Matrix4x4.TRS(position, rotation, scale)), "world_matrix", WorldMatrix(bone),
                "lossy_scale", Vec(bone.lossyScale), "active", bone.gameObject.activeInHierarchy);
        }

        private static float[][] WorldMatrix(Transform transform)
        {
            var matrix = transform.localToWorldMatrix;
            foreach (var sample in new[] { Vector3.zero, Vector3.right, Vector3.up, Vector3.forward })
            {
                var point = transform.TransformPoint(sample);
                var delta = point - matrix.MultiplyPoint3x4(sample);
                if (delta.magnitude > 0.0001f * Mathf.Max(1f, point.magnitude))
                    throw new InvalidOperationException("A localToWorldMatrix disagreed with TransformPoint.");
            }

            return Matrix(matrix);
        }
    }

    private static string TypeName(Type type) { return type.FullName + ", " + type.Assembly.GetName().Name; }
    private static float[] Vec(Vector3 value) { return new[] { value.x, value.y, value.z }; }
    private static float[] Quat(Quaternion value) { return new[] { value.x, value.y, value.z, value.w }; }
    private static object EnumValue(Enum value) { return Record("name", value.ToString(), "value", Convert.ToInt32(value)); }

    private static float[][] Matrix(Matrix4x4 matrix)
    {
        return Enumerable.Range(0, 4).Select(row => Enumerable.Range(0, 4).Select(column => matrix[row, column]).ToArray()).ToArray();
    }

    private static Dictionary<string, object> Record(params object[] pairs)
    {
        var result = new Dictionary<string, object>();
        for (int i = 0; i < pairs.Length; i += 2)
            result.Add((string)pairs[i], pairs[i + 1]);

        return result;
    }

    private static void Publish(string output, string[] names, Dictionary<string, object>[] data)
    {
        if (!Directory.Exists(output))
            throw new DirectoryNotFoundException("Choose the existing GameDate directory.");

        var destinations = names.Select(name => Path.Combine(output, name)).ToArray();
        if (destinations.Any(File.Exists))
            throw new IOException("Capture files already exist. Preserve or archive them before repeating the initial capture.");

        var stage = Path.Combine(output, ".kkai-stage-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(stage);
        var pending = new List<string>();
        var moved = new List<string>();
        try
        {
            for (int i = 0; i < names.Length; i++)
            {
                var file = Path.Combine(stage, i.ToString(CultureInfo.InvariantCulture) + ".json");
                var json = new StringBuilder();
                WriteJson(json, data[i]);
                File.WriteAllText(file, json.Append('\n').ToString(), new UTF8Encoding(false));
                pending.Add(file);
            }

            Directory.CreateDirectory(Path.Combine(output, "snapshots"));
            for (int i = 0; i < pending.Count; i++)
            {
                File.Move(pending[i], destinations[i]);
                moved.Add(destinations[i]);
            }
        }
        catch
        {
            foreach (var file in moved)
                File.Delete(file);
            throw;
        }
        finally
        {
            foreach (var file in Directory.GetFiles(stage))
                File.Delete(file);
            Directory.Delete(stage);
        }
    }

    private static void WriteJson(StringBuilder buffer, object value)
    {
        if (value == null)
            buffer.Append("null");
        else if (value is string)
            WriteString(buffer, (string)value);
        else if (value is bool)
            buffer.Append((bool)value ? "true" : "false");
        else if (value is int)
            buffer.Append(((int)value).ToString(CultureInfo.InvariantCulture));
        else if (value is float)
        {
            var number = (float)value;
            if (float.IsNaN(number) || float.IsInfinity(number))
                throw new InvalidOperationException("The observation contains a non-finite Unity value.");

            buffer.Append(number.ToString("R", CultureInfo.InvariantCulture));
        }
        else if (value is Dictionary<string, object>)
        {
            buffer.Append('{');
            bool first = true;
            foreach (var pair in (Dictionary<string, object>)value)
            {
                if (!first)
                    buffer.Append(',');
                WriteString(buffer, pair.Key);
                buffer.Append(':');
                WriteJson(buffer, pair.Value);
                first = false;
            }
            buffer.Append('}');
        }
        else if (value is IEnumerable)
        {
            buffer.Append('[');
            bool first = true;
            foreach (var item in (IEnumerable)value)
            {
                if (!first)
                    buffer.Append(',');
                WriteJson(buffer, item);
                first = false;
            }
            buffer.Append(']');
        }
        else
            throw new InvalidOperationException("Unsupported JSON value type: " + value.GetType().FullName);
    }

    private static void WriteString(StringBuilder buffer, string value)
    {
        buffer.Append('"');
        foreach (char ch in value)
        {
            if (ch == '"' || ch == '\\')
                buffer.Append('\\').Append(ch);
            else if (ch < ' ' || char.IsSurrogate(ch))
                buffer.Append("\\u").Append(((int)ch).ToString("x4", CultureInfo.InvariantCulture));
            else
                buffer.Append(ch);
        }

        buffer.Append('"');
    }
}

