using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    private static object Bindposes(OCIChar character)
    {
        var top = character.charInfo.objTop.transform;
        var renderers = new List<object>();
        foreach (var renderer in top.GetComponentsInChildren<SkinnedMeshRenderer>(true))
        {
            var mesh = renderer.sharedMesh;
            if (!mesh || renderer.bones.Length == 0) continue;
            var bones = renderer.bones;
            var bind = mesh.bindposes;
            var indices = new Dictionary<Transform, int>();
            for (int i = 0; i < bones.Length; i++)
                if (bones[i] && !indices.ContainsKey(bones[i])) indices.Add(bones[i], i);

            var entries = new List<object>();
            for (int i = 0; i < Math.Max(bind.Length, bones.Length); i++)
            {
                var bone = i < bones.Length ? bones[i] : null;
                var bp = i < bind.Length ? (Matrix4x4?)bind[i] : null;
                int parent;
                var hasParentBind = bone && bone.parent && indices.TryGetValue(bone.parent, out parent);
                int? parentIndex = hasParentBind ? (int?)indices[bone.parent] : null;
                var canDerive = bp.HasValue && parentIndex.HasValue && parentIndex.Value < bind.Length;
                Matrix4x4? bindLocal = canDerive ? (Matrix4x4?)(bind[parentIndex.Value] * bp.Value.inverse) : null;
                entries.Add(KkaiReadOnlyCapture.Record(
                    "index", i, "bone_path", RelativePath(bone, top),
                    "bone_instance_id", bone ? (int?)bone.GetInstanceID() : null, "parent_mesh_bone_index", parentIndex,
                    "bindpose", bp.HasValue ? KkaiReadOnlyCapture.Matrix(bp.Value) : null,
                    "candidate_bind_local_parent_from_same_renderer",
                    bindLocal.HasValue ? KkaiReadOnlyCapture.Matrix(bindLocal.Value) : null,
                    "observed_local", bone ? KkaiReadOnlyCapture.Matrix(Matrix4x4.TRS(bone.localPosition, bone.localRotation, bone.localScale)) : null));
            }
            renderers.Add(KkaiReadOnlyCapture.Record(
                "renderer_path", RelativePath(renderer.transform, top),
                "renderer_world", KkaiReadOnlyCapture.Matrix(renderer.localToWorldMatrix),
                "mesh_bone_count", bones.Length, "mesh_bindpose_count", bind.Length, "active", renderer.gameObject.activeInHierarchy,
                "entries", entries));
        }
        return KkaiReadOnlyCapture.Record(
            "source", "UnityEngine.SkinnedMeshRenderer.sharedMesh.bindposes and renderer.bones indexed together; raw bindpose maps mesh bind space to indexed bone bind space.",
            "candidate_local_convention", "Parent bindpose multiplied by inverse child bindpose, only when the actual direct parent has an entry in the same renderer.",
            "renderers", renderers);
    }

    private static string RelativePath(Transform t, Transform root)
    {
        if (!t) return null;
        var segments = new Stack<string>();
        for (var node = t; node && node != root; node = node.parent)
        {
            if (!node.IsChildOf(root)) return null;
            segments.Push(Uri.EscapeDataString(node.name) + "[" + node.GetSiblingIndex() + "]");
        }
        return "@character/" + string.Join("/", segments.ToArray());
    }

    private static IEnumerable<object> GeometryProbe(string directory)
    {
        var parent = new GameObject("KKAI temporary parent");
        try
        {
            parent.transform.position = new Vector3(900, 900, 900);
            var host = new GameObject("KKAI temporary collider host");
            host.transform.SetParent(parent.transform, false);
            var native = host.AddComponent<CapsuleCollider>();
            native.direction = 1;
            native.radius = 0.1f;
            native.height = 0.4f;
            var sphere = host.AddComponent<SphereCollider>();
            sphere.radius = 0.1f;
            var dynamicCollider = host.AddComponent<DynamicBoneCollider>();
            dynamicCollider.m_Radius = 0.1f;
            dynamicCollider.m_Height = 0.4f;
            dynamicCollider.m_Direction = DynamicBoneCollider.Direction.Y;
            var rows = new List<object>();
            var scales = new[] { Vector3.one, Vector3.one * 2, new Vector3(2, 3, 4), new Vector3(4, 3, 2) };
            for (int i = 0; i < scales.Length; i++)
            {
                parent.transform.localScale = scales[i];
                yield return new WaitForFixedUpdate();
                yield return new WaitForEndOfFrame();
                var origin = host.transform.position;
                var outside = origin + Vector3.forward * 0.01f;
                dynamicCollider.m_Bound = DynamicBoneCollider.Bound.Outside;
                dynamicCollider.Collide(ref outside, 0);
                var inside = origin + Vector3.up * 3f;
                dynamicCollider.m_Bound = DynamicBoneCollider.Bound.Inside;
                dynamicCollider.Collide(ref inside, 0);
                rows.Add(KkaiReadOnlyCapture.Record(
                    "parent", Pose(parent.transform), "host", Pose(host.transform), "host_lossy_scale", XYZ(host.transform.lossyScale),
                    "native_capsule_bounds_size", XYZ(native.bounds.size), "native_capsule_ray_half_extents", CastExtents(native, origin),
                    "native_sphere_bounds_size", XYZ(sphere.bounds.size), "native_sphere_ray_half_extents", CastExtents(sphere, origin),
                    "dynamic_outside_bound", (int)DynamicBoneCollider.Bound.Outside,
                    "dynamic_inside_bound", (int)DynamicBoneCollider.Bound.Inside,
                    "dynamic_outside_radial_result", XYZ(outside - origin),
                    "dynamic_inside_axial_result", XYZ(inside - origin),
                    "dynamic_endpoint_negative", XYZ(host.transform.TransformPoint(Vector3.down * 0.15f)),
                    "dynamic_endpoint_positive", XYZ(host.transform.TransformPoint(Vector3.up * 0.15f))));
            }
            NextWrite(Path.Combine(directory, "geometry_probe.json"), KkaiReadOnlyCapture.Record(
                "scope", "Temporary Unity scene objects isolated near (900,900,900); local Y capsule, zero center, unit child scale, no shear or reflection.",
                "radius_raw", 0.1f, "height_raw", 0.4f, "rows", rows));
        }
        finally { UnityEngine.Object.Destroy(parent); }
    }

    private static float[] CastExtents(Collider collider, Vector3 origin)
    {
        var result = new float[3];
        for (int i = 0; i < result.Length; i++)
        {
            var direction = Vector3.zero;
            direction[i] = 1f;
            RaycastHit hit;
            if (!collider.Raycast(new Ray(origin + direction * 5, -direction), out hit, 5))
                throw new InvalidOperationException("The controlled native collider raycast missed.");
            result[i] = 5 - hit.distance;
        }
        return result;
    }
}

