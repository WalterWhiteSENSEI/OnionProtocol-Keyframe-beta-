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
    static OCILight AddSpot()
    {
        var asset = Studio.Info.Instance.dicLightLoadInfo.Single(p =>
            p.Value.bundlePath == "studio/00.unity3d" && p.Value.fileName == "p_stneo_Spotlight");
        var spot = AddObjectLight.Add(asset.Key);
        if (spot == null || !spot.light || spot.light.type != LightType.Spot)
            throw new InvalidOperationException("Native spotlight unavailable");
        return spot;
    }

    // Sample a bounded patch, never persist the screen or any UI.
    static object Patch(Texture2D sample, int x, int y)
    {
        sample.ReadPixels(new Rect(x, y, sample.width, sample.height), 0, 0, false);
        var pixels = sample.GetPixels32();
        return Record("x", x, "y", y, "n", pixels.Length,
            "rgb_sum", new[] { pixels.Sum(p => (int)p.r), pixels.Sum(p => (int)p.g), pixels.Sum(p => (int)p.b) },
            "clipped", pixels.Count(p => p.r == 255 || p.g == 255 || p.b == 255));
    }

    static object RenderPatch(Camera meter, Texture2D sample)
    {
        var old = RenderTexture.active;
        try
        {
            meter.Render();
            RenderTexture.active = meter.targetTexture;
            return Patch(sample, (meter.pixelWidth - sample.width) / 2, (meter.pixelHeight - sample.height) / 2);
        }
        finally { RenderTexture.active = old; }
    }

    IEnumerable<object> CutTrial()
    {
        var app = App.Instance;
        var studio = UnityEngine.Object.FindObjectOfType<StudioScene>();
        var cam = Camera.main;
        savedView = app.cameraCtrl.Export();
        savedSlots = (ViewData[])app.sceneInfo.cameraData.Clone();
        SceneState("scene_before");
        var sample = new Texture2D(12, 12, TextureFormat.RGB24, false);
        var rig = new GameObject("KKAI fixed meter");
        var meter = rig.AddComponent<Camera>();
        meter.enabled = false;
        var buffer = RenderTexture.GetTemporary(96, 96, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
        OCIItem block = null;
        Material front = null, back = null, diffuse = null;
        int rendered = -1, renderId = 0;
        Matrix4x4 renderView = Matrix4x4.zero, renderProjection = Matrix4x4.zero;
        Camera.CameraCallback observed = c => {
            if (c != app.cameraCtrl.mainCmaera) return;
            rendered = Time.frameCount;
            renderId = c.GetInstanceID();
            renderView = c.worldToCameraMatrix;
            renderProjection = c.projectionMatrix;
        };
        Camera.onPostRender += observed;
        try
        {
            sceneCube = AddCube();
            var center = app.cameraCtrl.targetPos;
            sceneCube.guideObject.changeAmount.pos = center;
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            studio.OnClickSaveCamera(0);
            SceneCamera("save_a", 0);
            var view = app.cameraCtrl.Export();
            view.rotate += new Vector3(4, 13, 2);
            view.distance.z -= .35f;
            view.parse += 7;
            app.cameraCtrl.Import(view);
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            studio.OnClickSaveCamera(1);
            SceneCamera("save_b", 1);
            foreach (var index in new[] { 0, 1, 0 })
            {
                studio.OnClickLoadCamera(index);
                int requested = Time.frameCount;
                SceneCamera("requested", index);
                for (int j = 1; j <= 3; ++j)
                {
                    yield return null;
                    yield return end;
                    SceneCamera("render", index);
                    Write("render_receipt", "slot", index, "request_frame", requested, "post_frame", rendered,
                        "id", renderId, "enabled", cam.isActiveAndEnabled,
                        "view", Matrix(renderView), "projection", Matrix(renderProjection));
                }
            }

            block = AddCube();
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            var target = Slots(sceneCube).Single().renderer;
            var mask = Slots(block).Single().renderer;
            var flat = Shader.Find("Unlit/Color");
            if (!flat) throw new InvalidOperationException("Missing unlit control shader");
            front = new Material(flat) { color = new Color(.85f, .05f, .03f) };
            back = new Material(flat) { color = new Color(.03f, .05f, .85f) };
            mask.sharedMaterial = front;
            target.sharedMaterial = back;
            var ray = target.bounds.center - cam.transform.position;
            var origin = block.guideObject.changeAmount.pos;
            var inFront = origin + cam.transform.position + .55f * ray - mask.bounds.center;
            meter.targetTexture = buffer;
            meter.clearFlags = CameraClearFlags.SolidColor;
            meter.backgroundColor = Color.black;
            meter.cullingMask = 1 << target.gameObject.layer;
            meter.nearClipPlane = .01f;
            meter.farClipPlane = 10;
            meter.fieldOfView = 5;
            meter.transform.position = cam.transform.position;
            meter.transform.rotation = cam.transform.rotation;
            foreach (string state in new[] { "open", "blocked", "reopen" })
            {
                block.guideObject.changeAmount.pos = inFront + (state == "blocked" ? Vector3.zero : cam.transform.right * 2f);
                for (int i = 0; i < 4; ++i) yield return null;
                yield return end;
                var point = cam.WorldToScreenPoint(target.bounds.center);
                Write("occlusion", "stage", state, "id", cam.GetInstanceID(), "post_frame", rendered,
                    "target", Vec(point), "block", Vec(cam.WorldToScreenPoint(mask.bounds.center)),
                    "patch", Patch(sample, (int)point.x - 6, (int)point.y - 6),
                    "control", RenderPatch(meter, sample));
            }
            // A separate camera has no exposure or post-processing scripts.
            var shader = Shader.Find("Legacy Shaders/Diffuse") ?? Shader.Find("Standard");
            if (!shader) throw new InvalidOperationException("Missing lit control shader");
            diffuse = new Material(shader) { color = new Color(.32f, .32f, .32f) };
            target.sharedMaterial = diffuse;
            var aim = target.bounds.center + Vector3.forward * target.bounds.extents.z;
            meter.fieldOfView = 10;
            meter.transform.position = aim + Vector3.forward * 1.5f;
            meter.transform.rotation = Quaternion.LookRotation(Vector3.back);
            sceneSpot = AddSpot();
            sceneSpot.SetRange(6, true);
            sceneSpot.SetSpotAngle(42, true);
            sceneSpot.SetShadow(false, true);
            sceneSpot.SetColor(Color.white);
            for (int i = 0; i < 5; ++i) yield return null;
            yield return end;
            int nativeLayer = target.gameObject.layer;
            int litLayer = Enumerable.Range(0, 32).Last(i => (sceneSpot.light.cullingMask & (1 << i)) != 0);
            foreach (var state in new[] { "native_off", "native_on", "off", "low", "high", "far", "away", "repeat", "off_end" })
            {
                target.gameObject.layer = state.StartsWith("native", StringComparison.Ordinal) ? nativeLayer : litLayer;
                meter.cullingMask = 1 << target.gameObject.layer;
                var change = sceneSpot.guideObject.changeAmount;
                change.pos = aim + Vector3.forward * (state == "far" ? 2f : 1f);
                change.rot = new Vector3(0, state == "away" ? 240 : 180, 0);
                sceneSpot.SetIntensity(state == "low" ? .35f : 1.4f, true);
                sceneSpot.SetEnable(state != "native_off" && !state.StartsWith("off", StringComparison.Ordinal), true);
                for (int i = 0; i < 5; ++i) yield return null;
                yield return end;
                SceneLight(state);
                var light = sceneSpot.light;
                Write("meter", "stage", state, "shader", shader.name, "layer", target.gameObject.layer,
                    "color_space", QualitySettings.activeColorSpace.ToString(), "srgb", buffer.sRGB,
                    "target", Vec(aim), "view", Matrix(meter.worldToCameraMatrix), "projection", Matrix(meter.projectionMatrix),
                    "distance", Vector3.Distance(aim, light.transform.position),
                    "angle", Vector3.Angle(aim - light.transform.position, light.transform.forward),
                    "patch", RenderPatch(meter, sample));
            }
        }
        finally
        {
            Camera.onPostRender -= observed;
            meter.targetTexture = null;
            RenderTexture.ReleaseTemporary(buffer);
            foreach (var obj in new UnityEngine.Object[] { rig, sample, front, back, diffuse })
                if (obj) UnityEngine.Object.Destroy(obj);
            if (app.treeNodeCtrl.selectNodes.Length > 0) app.treeNodeCtrl.SelectSingle(null, true);
            if (block != null && block.treeNodeObject) App.DeleteNode(block.treeNodeObject);
            RestoreSceneTrial();
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        SceneState("scene_restore");
    }
}
