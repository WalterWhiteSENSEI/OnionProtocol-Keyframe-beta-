using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;

public static partial class KkaiCalibrationCapture
{
    public static IEnumerator CaptureSupplement(string output)
    {
        var studio = Studio.Studio.Instance;
        var source = SelectedCharacter();
        var keys = new HashSet<int>(studio.dicObjectCtrl.Keys);
        var sourceRoot = source.guideObject.transformTarget;
        var originalMatrix = sourceRoot.localToWorldMatrix;
        var result = new List<object>();
        OCIChar copy = null;
        string token = Guid.NewGuid().ToString("N");
        string directory = Path.Combine(output, "supplement");
        Directory.CreateDirectory(directory);
        try
        {
            studio.Duplicate();
            var created = studio.dicObjectCtrl.Where(x => !keys.Contains(x.Key)).ToArray();
            if (created.Length != 1 || !(created[0].Value is OCIChar))
                throw new InvalidOperationException("Expected a single temporary character.");
            copy = (OCIChar)created[0].Value;
            studio.treeNodeCtrl.SelectSingle(copy.treeNodeObject, true);
            var guide = copy.guideObject;
            var pos = guide.changeAmount.pos;
            var rot = guide.changeAmount.rot;
            var scale = guide.changeAmount.scale;
            var copyRoot = guide.transformTarget;
            var hierarchy = copy.charInfo.objBodyBone.GetComponentsInChildren<Transform>(true)
                .GroupBy(x => x.name).Where(g => g.Count() == 1).ToDictionary(g => g.Key, g => g.Single());
            foreach (object v in Wait(45)) yield return v;
            var renderers = copy.charInfo.objTop.GetComponentsInChildren<SkinnedMeshRenderer>(true)
                .Where(r => r.enabled && r.gameObject.activeInHierarchy && r.sharedMesh &&
                    r.bones.Any(b => b && (b.name == "cf_j_hand_L" || b.name == "cf_j_hand_R" ||
                        b.name == "cf_j_index01_L" || b.name == "cf_j_index01_R")))
                .OrderBy(r => r.sharedMesh.vertexCount).ToArray();
            for (int k = 0; k < 5; k++)
            {
                guide.changeAmount.pos = pos + new Vector3(0.9f + k * 0.1f, 0, 0.2f);
                guide.changeAmount.rot = rot + Vector3.up * (k * 23 - 46);
                guide.changeAmount.scale = k == 4 ? Vector3.Scale(scale, new Vector3(1.08f, 0.94f, 1.03f)) : scale;
                foreach (object v in Wait(12)) yield return v;
                yield return new WaitForEndOfFrame();
                var surfaces = new List<object>();
                foreach (string side in new[] {"L", "R"})
                {
                    string[] labels = {"hand", "index01", "middle01", "little01", "thumb01", "middle04"};
                    var names = labels.Select(n => "cf_j_" + n + "_" + side).ToArray();
                    if (!names.All(hierarchy.ContainsKey)) continue;
                    var points = names.Select(n => hierarchy[n].position).ToArray();
                    var forward = (points[2] - points[0]).normalized;
                    var radial = (points[1] - points[3]).normalized;
                    var axis = Vector3.Cross(forward, radial).normalized;
                    if (axis.sqrMagnitude < 0.5f) continue;
                    Vector3[] locations = {
                        Vector3.Lerp(points[0], points[2], 0.56f),
                        Vector3.Lerp(points[0], points[1], 0.73f),
                        Vector3.Lerp(points[0], points[3], 0.73f)
                    };
                    foreach (var renderer in renderers)
                    {
                        var mesh = new Mesh();
                        try
                        {
                            renderer.BakeMesh(mesh);
                            var matrix = renderer.localToWorldMatrix;
                            var normalMatrix = matrix.inverse.transpose;
                            var vertices = mesh.vertices;
                            var normals = mesh.normals;
                            var triangles = mesh.triangles;
                            var rays = new List<object>();
                            foreach (var p in locations)
                            foreach (int sign in new[] {-1, 1})
                                rays.Add(MeshRay(matrix, normalMatrix, vertices, normals, triangles, p, axis * sign));
                            if (rays.All(x => x == null)) continue;
                            surfaces.Add(KkaiReadOnlyCapture.Record("side", side, "renderer_name", renderer.name,
                                "mesh_name", renderer.sharedMesh.name, "mesh_vertex_count", vertices.Length,
                                "renderer_world_matrix", KkaiReadOnlyCapture.Matrix(matrix),
                                "bone_points", names.Select((name, i) => KkaiReadOnlyCapture.Record("name", name, "world", XYZ(points[i]))).ToArray(),
                                "forward_from_wrist_to_middle_base", XYZ(forward), "radial_little_to_index", XYZ(radial),
                                "cross_product_unsigned_axis", XYZ(axis), "opposite_surface_hits", rays.ToArray(),
                                "signed_palm_normal", null));
                        }
                        finally { UnityEngine.Object.Destroy(mesh); }
                    }
                }
                var camera = Camera.main;
                result.Add(KkaiReadOnlyCapture.Record("condition", k, "frame_index", Time.frameCount,
                    "time", Time.time, "unscaled_time", Time.unscaledTime, "source_root", Pose(sourceRoot),
                    "copy_root", Pose(copyRoot), "copy_root_in_source", KkaiReadOnlyCapture.Matrix(sourceRoot.worldToLocalMatrix * copyRoot.localToWorldMatrix),
                    "copy_viewport_xyz", camera ? XYZ(camera.WorldToViewportPoint(copyRoot.position)) : null,
                    "camera_view", camera ? KkaiReadOnlyCapture.Matrix(camera.worldToCameraMatrix) : null,
                    "camera_projection", camera ? KkaiReadOnlyCapture.Matrix(camera.projectionMatrix) : null,
                    "mesh_surface_observations", surfaces));
                if (k == 2)
                {
                    try { Viewport(Path.Combine(directory, "viewport.png")); }
                    catch (Exception error) { Debug.LogWarning("[KKAI supplement viewport] " + error.Message); }
                }
                NextWrite(Path.Combine(directory, "observations.json"), KkaiReadOnlyCapture.Record("schema", "kkai.master.surface_and_scene.v1",
                    "session", token, "units", "native Unity U", "conditions", result,
                    "method", "Two rays from opposite sides of three bone-derived hand locations. Tests active skinned renderers independently and saves the nearest double-sided triangle hit per mesh. Mesh normals transform by inverse transpose. Anatomical surface identity and sign are unresolved."));
            }
        }
        finally
        {
            if (copy != null && copy.treeNodeObject && !keys.Contains(copy.objectInfo.dicKey))
                Studio.Studio.DeleteNode(copy.treeNodeObject);
            studio.treeNodeCtrl.SelectSingle(source.treeNodeObject, true);
            NextWrite(Path.Combine(directory, "cleanup.json"), KkaiReadOnlyCapture.Record(
                "session", token, "object_keys_restored", keys.SetEquals(studio.dicObjectCtrl.Keys),
                "original_root_exact", originalMatrix == sourceRoot.localToWorldMatrix,
                "selection_restored", ReferenceEquals(source, SelectedCharacter())));
        }
    }

    private static object MeshRay(Matrix4x4 matrix, Matrix4x4 normalMatrix, Vector3[] verts, Vector3[] normals,
        int[] triangles, Vector3 anchor, Vector3 outward)
    {
        Vector3 origin = anchor + outward * 0.055f;
        Vector3 direction = -outward;
        int found = -1;
        float best = 0.11f, uBest = 0, vBest = 0;
        for (int i = 0; i + 2 < triangles.Length; i += 3)
        {
            Vector3 a = matrix.MultiplyPoint3x4(verts[triangles[i]]);
            Vector3 ab = matrix.MultiplyPoint3x4(verts[triangles[i+1]]) - a;
            Vector3 ac = matrix.MultiplyPoint3x4(verts[triangles[i+2]]) - a;
            Vector3 cross = Vector3.Cross(direction, ac);
            float determinant = Vector3.Dot(ab, cross);
            if (Mathf.Abs(determinant) < 1e-10f) continue;
            Vector3 diff = origin - a;
            float u = Vector3.Dot(diff, cross) / determinant;
            if (u < 0f || u > 1f) continue;
            Vector3 q = Vector3.Cross(diff, ab);
            float v = Vector3.Dot(direction, q) / determinant;
            if (v < 0f || u + v > 1f) continue;
            float distance = Vector3.Dot(ac, q) / determinant;
            if (distance < 0f || distance >= best) continue;
            found = i;
            best = distance;
            uBest = u;
            vBest = v;
        }
        if (found < 0) return null;
        int[] indices = {triangles[found], triangles[found + 1], triangles[found + 2]};
        float w = 1f - uBest - vBest;
        Vector3 local = w * verts[indices[0]] + uBest * verts[indices[1]] + vBest * verts[indices[2]];
        Vector3? normal = normals.Length == verts.Length ? (Vector3?)normalMatrix.MultiplyVector(
            w * normals[indices[0]] + uBest * normals[indices[1]] + vBest * normals[indices[2]]).normalized : null;
        return KkaiReadOnlyCapture.Record("ray_anchor_world", XYZ(anchor), "ray_origin_world", XYZ(origin), "ray_dir_world", XYZ(direction),
            "ray_distance_u", best, "triangle_vertex_indices", indices, "barycentric", new[] {w, uBest, vBest},
            "vertex_local", indices.Select(i => XYZ(verts[i])).ToArray(), "hit_local", XYZ(local),
            "hit_world", XYZ(matrix.MultiplyPoint3x4(local)), "surface_normal_world", normal.HasValue ? XYZ(normal.Value) : null);
    }
}
