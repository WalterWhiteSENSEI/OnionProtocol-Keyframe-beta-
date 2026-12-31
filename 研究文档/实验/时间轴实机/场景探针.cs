using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    OCIItem sceneCube;
    OCILight sceneSpot;
    ViewData savedView;
    ViewData[] savedSlots;

    // Resolve IDs in the running catalog, including any changes made during startup.
    static OCIItem AddCube()
    {
        var cube = (from collection in Studio.Info.Instance.dicItemLoadInfo
                    from category in collection.Value
                    from item in category.Value
                    where item.Value.bundlePath == "studio/00.unity3d" &&
                          item.Value.fileName == "p_koi_stu_cube01_02"
                    select new { Group = collection.Key, Category = category.Key, No = item.Key }).Single();
        var result = AddObjectItem.Add(cube.Group, cube.Category, cube.No);
        if (result == null) throw new InvalidOperationException("Studio did not create the catalog cube");
        return result;
    }

    static object SceneView(ViewData view)
    {
        if (view == null) return null;
        return Record("pos", Vec(view.pos), "rotate", Vec(view.rotate),
                      "distance", Vec(view.distance), "parse", view.parse);
    }

    void SceneState(string name)
    {
        var app = App.Instance;
        var cam = Camera.main;
        Write(name, "keys", app.dicObjectCtrl.Keys.OrderBy(x => x).ToArray(),
              "root_keys", app.sceneInfo.dicObject.Keys.OrderBy(x => x).ToArray(),
              "slots", app.sceneInfo.cameraData.Select(SceneView).ToArray(),
              "current", SceneView(app.cameraCtrl.Export()), "tracks", registry.Count,
              "camera_id", cam.GetInstanceID(), "position", Vec(cam.transform.position),
              "rotation", Quat(cam.transform.rotation), "fov_deg", cam.fieldOfView,
              "world_to_camera", Matrix(cam.worldToCameraMatrix), "projection", Matrix(cam.projectionMatrix));
    }

    static object SceneTransform(ObjectCtrlInfo obj)
    {
        var guide = obj.guideObject;
        var change = guide.changeAmount;
        var node = guide.transformTarget;
        var parent = obj.parentInfo;
        return Record("key", obj.objectInfo.dicKey, "kind", obj.objectInfo.kind,
            "guide_key", guide.dicKey, "calc_scale", guide.calcScale, "scale_enabled", guide.enableScale,
            "world_scale", Vec(node.lossyScale), "node", obj.treeNodeObject.textName, "target", node.name,
            "parent_key", parent == null ? (int?)null : parent.objectInfo.dicKey,
            "tree_parent_matches", obj.treeNodeObject.parent == (parent == null ? null : parent.treeNodeObject),
            "guide_pos", Vec(change.pos), "guide_rot", Vec(change.rot), "guide_scale", Vec(change.scale),
            "local_pos", Vec(node.localPosition), "local_q", Quat(node.localRotation), "local_scale", Vec(node.localScale),
            "world_pos", Vec(node.position), "world_q", Quat(node.rotation), "world", Matrix(node.localToWorldMatrix),
            "parent_world", Matrix(node.parent ? node.parent.localToWorldMatrix : Matrix4x4.identity));
    }

    void SceneCamera(string stage, int slot)
    {
        var app = App.Instance;
        var cam = Camera.main;
        var rect = cam.pixelRect;
        var root = sceneCube.guideObject.transformTarget;
        var landmarks = new[] { Vector3.zero, Vector3.right * .1f, Vector3.up * .1f, Vector3.forward * .1f };
        var points = landmarks.Select(offset => {
            var world = root.TransformPoint(offset);
            return Record("offset", Vec(offset), "world_position", Vec(world),
                          "viewport_xy_depth", Vec(cam.WorldToViewportPoint(world)),
                          "pixel_xy_depth", Vec(cam.WorldToScreenPoint(world)));
        }).ToArray();
        Write("scene_camera", "stage", stage, "slot", slot, "saved", SceneView(app.sceneInfo.cameraData[slot]),
              "current", SceneView(app.cameraCtrl.Export()), "camera_id", cam.GetInstanceID(),
              "same_camera", app.cameraCtrl.mainCmaera == cam, "base", app.cameraCtrl.transBase ?
                  Matrix(app.cameraCtrl.transBase.localToWorldMatrix) : null,
              "position", Vec(cam.transform.position), "rotation", Quat(cam.transform.rotation),
              "world_to_camera", Matrix(cam.worldToCameraMatrix), "projection", Matrix(cam.projectionMatrix),
              "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height }, "fov_deg", cam.fieldOfView,
              "near_u", cam.nearClipPlane, "far_u", cam.farClipPlane, "orthographic", cam.orthographic,
              "item_key", sceneCube.objectInfo.dicKey, "item_world", Matrix(root.localToWorldMatrix), "points", points);
    }

    static float[] SceneColor(Color color)
    {
        return new[] { color.r, color.g, color.b, color.a };
    }

    void SceneLight(string stage)
    {
        var info = sceneSpot.lightInfo;
        var light = sceneSpot.light;
        Write("scene_light", "stage", stage, "key", info.dicKey, "type", light.type.ToString(),
              "target", sceneSpot.lightTarget.ToString(), "mask", light.cullingMask,
              "component", light.GetInstanceID(), "active", light.gameObject.activeInHierarchy,
              "world", Matrix(light.transform.localToWorldMatrix),
              "studio", Record("intensity", info.intensity, "range", info.range, "angle", info.spotAngle,
                               "color", SceneColor(info.color), "enabled", info.enable, "shadow", info.shadow),
              "unity", Record("intensity", light.intensity, "range", light.range, "angle", light.spotAngle,
                              "color", SceneColor(light.color), "enabled", light.enabled,
                              "shadow", light.shadows != LightShadows.None, "shadows", light.shadows.ToString()));
    }

    void ScenePair(string stage)
    {
        Write("scene_item", "stage", stage, "cube", SceneTransform(sceneCube), "spot", SceneTransform(sceneSpot),
              "keys", App.Instance.dicObjectCtrl.Keys.OrderBy(x => x).ToArray(),
              "root_keys", App.Instance.sceneInfo.dicObject.Keys.OrderBy(x => x).ToArray(),
              "child_root", Matrix(sceneCube.childRoot.localToWorldMatrix),
              "child_info", sceneCube.itemInfo.child.Contains(sceneSpot.objectInfo),
              "child_transform", sceneSpot.guideObject.transformTarget.parent == sceneCube.childRoot,
              "light_world", Matrix(sceneSpot.light.transform.localToWorldMatrix));
    }

    IEnumerable<object> SceneTrial()
    {
        var app = App.Instance;
        var scene = UnityEngine.Object.FindObjectOfType<StudioScene>();
        var ctrl = app.cameraCtrl;
        if (!scene || app.sceneInfo.cameraData.Length < 2 || app.dicObjectCtrl.Count != 0 || registry.Count != 0)
            throw new InvalidOperationException("Scene trial requires an empty Studio and two camera slots");
        savedView = ctrl.Export();
        // OnClickSaveCamera replaces the array element. Preserve the original references, including null slots.
        savedSlots = (ViewData[])app.sceneInfo.cameraData.Clone();
        SceneState("scene_before");
        sceneCube = AddCube();
        var item = sceneCube.itemInfo;
        var cubeAsset = Studio.Info.Instance.dicItemLoadInfo[item.group][item.category][item.no];
        var spotAsset = Studio.Info.Instance.dicLightLoadInfo.Single(p =>
            p.Value.bundlePath == "studio/00.unity3d" && p.Value.fileName == "p_stneo_Spotlight");
        sceneSpot = AddObjectLight.Add(spotAsset.Key);
        if (sceneSpot == null || !sceneSpot.light || sceneSpot.light.type != LightType.Spot)
            throw new InvalidOperationException("Spotlight resource did not resolve to a Unity spotlight");
        var lamp = sceneSpot.lightInfo;
        Write("scene_assets", "item", Record("group", item.group, "category", item.category, "no", item.no,
                  "key", item.dicKey, "bundle", cubeAsset.bundlePath, "asset", cubeAsset.fileName,
                  "scale_enabled", sceneCube.guideObject.enableScale),
              "light", Record("no", lamp.no, "key", lamp.dicKey, "bundle", spotAsset.Value.bundlePath,
                  "asset", spotAsset.Value.fileName));
        var cube = sceneCube.guideObject.changeAmount;
        var origin = ctrl.targetPos + new Vector3(.12f, -.04f, .08f);
        cube.pos = origin;
        sceneSpot.guideObject.changeAmount.pos = origin + new Vector3(.35f, .6f, -.4f);
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        ScenePair("root");

        scene.OnClickSaveCamera(0);
        SceneCamera("save_a", 0);
        var other = ctrl.Export();
        other.rotate += new Vector3(4, 13, 2);
        other.distance.z -= .35f;
        other.parse += 7;
        ctrl.Import(other);
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        scene.OnClickSaveCamera(1);
        SceneCamera("save_b", 1);
        foreach (int index in new[] { 0, 1, 0 })
        {
            scene.OnClickLoadCamera(index);
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            SceneCamera("load", index);
        }

        var color = lamp.color;
        float intensity = lamp.intensity, range = lamp.range, angle = lamp.spotAngle;
        bool enabled = lamp.enable, shadow = lamp.shadow;
        SceneLight("initial");
        foreach (var stage in new[] { "intensity", "range", "angle", "color", "shadow", "enabled", "restored" })
        {
            switch (stage)
            {
                case "intensity": sceneSpot.SetIntensity(intensity + .25f, true); break;
                case "range": sceneSpot.SetRange(range + 1.5f, true); break;
                case "angle": sceneSpot.SetSpotAngle(angle > 90 ? angle - 7 : angle + 7, true); break;
                case "color": sceneSpot.SetColor(new Color(.25f, .5f, .75f, 1)); break;
                case "shadow": sceneSpot.SetShadow(!shadow, true); break;
                case "enabled": sceneSpot.SetEnable(!enabled, true); break;
                case "restored":
                    sceneSpot.SetIntensity(intensity, true);
                    sceneSpot.SetRange(range, true);
                    sceneSpot.SetSpotAngle(angle, true);
                    sceneSpot.SetColor(color);
                    sceneSpot.SetShadow(shadow, true);
                    sceneSpot.SetEnable(enabled, true);
                    break;
            }
            for (int i = 0; i < 3; ++i) yield return null;
            yield return end;
            SceneLight(stage);
        }

        var rotation = cube.rot;
        var scale = cube.scale;
        foreach (var stage in new[] { "attach", "translate", "rotate", "scale", "reset", "detach" })
        {
            switch (stage)
            {
                case "attach": app.treeNodeCtrl.SetParent(sceneSpot.treeNodeObject, sceneCube.treeNodeObject); break;
                case "translate": cube.pos = origin + new Vector3(.1f, .2f, -.15f); break;
                case "rotate": cube.rot = rotation + new Vector3(7, 18, 3); break;
                case "scale":
                    if (sceneCube.guideObject.enableScale) cube.scale = scale * 1.25f;
                    break;
                case "reset":
                    cube.pos = origin;
                    cube.rot = rotation;
                    cube.scale = scale;
                    break;
                case "detach": app.treeNodeCtrl.SetParent(sceneSpot.treeNodeObject, null); break;
            }
            for (int i = 0; i < 4; ++i) yield return null;
            yield return end;
            ScenePair(stage);
        }
        RestoreSceneTrial();
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        SceneState("scene_restore");
    }

    void RestoreSceneTrial()
    {
        if (savedView == null) return;
        var app = App.Instance;
        app.cameraCtrl.Import(savedView);
        if (savedSlots != null)
            Array.Copy(savedSlots, app.sceneInfo.cameraData, 2);
        foreach (var obj in new ObjectCtrlInfo[] { sceneSpot, sceneCube })
            if (obj != null && obj.treeNodeObject && app.dicObjectCtrl.ContainsValue(obj))
                App.DeleteNode(obj.treeNodeObject);
        savedView = null;
        savedSlots = null;
        sceneSpot = null;
        sceneCube = null;
    }
}
