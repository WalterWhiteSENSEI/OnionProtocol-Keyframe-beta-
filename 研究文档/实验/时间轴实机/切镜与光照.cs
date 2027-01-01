using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Editor = KK_Plugins.MaterialEditor.SceneController;
using MaterialPlugin = MaterialEditorAPI.MaterialEditorPluginBase;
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

    static float[] MeterColor(Material material, string property)
    {
        return material.HasProperty(property) ? SceneColor(material.GetColor(property)) : null;
    }

    IEnumerable<object> MeterPass(Renderer target, Camera meter, Texture2D sample, Vector3 aim,
                                  bool maskOnly, string prefix)
    {
        int nativeLayer = target.gameObject.layer;
        int nativeMask = sceneSpot.light.cullingMask;
        int targetBit = 1 << nativeLayer;
        if (maskOnly && (nativeMask & targetBit) != 0)
            throw new InvalidOperationException("Target layer already included in the light mask");
        int litLayer = Enumerable.Range(0, 32).Last(i => (nativeMask & (1 << i)) != 0);
        var states = maskOnly ? new[] { "mask_base", "mask_include", "mask_restore" }
            : new[] { "native_off", "native_on", "off", "low", "high", "far", "away", "repeat", "off_end" };
        try
        {
            foreach (var state in states)
            {
                if (maskOnly)
                    sceneSpot.light.cullingMask = state == "mask_include" ? nativeMask | targetBit : nativeMask;
                else
                {
                    target.gameObject.layer = state.StartsWith("native", StringComparison.Ordinal) ? nativeLayer : litLayer;
                    meter.cullingMask = 1 << target.gameObject.layer;
                }
                var change = sceneSpot.guideObject.changeAmount;
                change.pos = aim + Vector3.forward * (state == "far" ? 2f : 1f);
                change.rot = new Vector3(0, state == "away" ? 240 : 180, 0);
                sceneSpot.SetIntensity(state == "low" ? .35f : 1.4f, true);
                sceneSpot.SetEnable(state != "native_off" && !state.StartsWith("off", StringComparison.Ordinal), true);
                for (int i = 0; i < 5; ++i) yield return null;
                yield return end;
                string stage = prefix + state;
                SceneLight(stage);
                var material = target.sharedMaterial;
                var light = sceneSpot.light;
                Write("meter", "stage", stage, "shader", material.shader.name, "layer", target.gameObject.layer,
                    "shader_id", material.shader.GetInstanceID(), "supported", material.shader.isSupported,
                    "material", material.GetInstanceID(), "color", MeterColor(material, "_Color"),
                    "base_color", MeterColor(material, "_BaseColor"),
                    "renderer", target.GetInstanceID(), "target_bit", targetBit, "native_mask", nativeMask,
                    "mask", light.cullingMask, "meter_mask", meter.cullingMask, "draw_target", sceneSpot.lightInfo.drawTarget,
                    "studio_target", sceneSpot.lightTarget.ToString(), "studio_target_id", (int)sceneSpot.lightTarget,
                    "color_space", QualitySettings.activeColorSpace.ToString(), "srgb", meter.targetTexture.sRGB,
                    "target", Vec(aim), "view", Matrix(meter.worldToCameraMatrix), "projection", Matrix(meter.projectionMatrix),
                    "distance", Vector3.Distance(aim, light.transform.position),
                    "angle", Vector3.Angle(aim - light.transform.position, light.transform.forward),
                    "patch", RenderPatch(meter, sample));
            }
        }
        finally
        {
            if (maskOnly && sceneSpot.light) sceneSpot.light.cullingMask = nativeMask;
        }
    }

    void ShaderState(string stage, Editor editor, Renderer target)
    {
        int key = sceneCube.objectInfo.dicKey;
        var material = target.sharedMaterial;
        Write("shader_state", "stage", stage, "key", key, "renderer", target.GetInstanceID(),
            "material", material.GetInstanceID(), "shader", material.shader.name,
            "shader_id", material.shader.GetInstanceID(), "supported", material.shader.isSupported,
            "color", MeterColor(material, "_Color"), "base_color", MeterColor(material, "_BaseColor"),
            "render_queue", material.renderQueue,
            "me_shader", editor ? editor.GetMaterialShader(key, material) : null,
            "me_original", editor ? editor.GetMaterialShaderOriginal(key, material) : null);
    }

    IEnumerable<object> ShaderTrial(Renderer target, Camera meter, Texture2D sample, Vector3 aim)
    {
        const string requested = "Az/StandardItemCutout";
        bool dim = File.Exists(Path.Combine(directory, "shader-dim"));
        var gray = new Color(.18f, .18f, .18f, 1);
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var shaders = MaterialPlugin.LoadedShaders;
        MaterialPlugin.ShaderData entry = null;
        bool registered = shaders != null && shaders.TryGetValue(requested, out entry);
        var shader = entry == null ? null : entry.Shader;
        Write("shader_registry", "requested", requested, "dim", dim, "controller", editor ? (int?)editor.GetInstanceID() : null,
            "registered", registered, "loaded", shader != null, "supported", shader ? (bool?)shader.isSupported : null,
            "shader", shader ? shader.name : null, "shader_id", shader ? (int?)shader.GetInstanceID() : null,
            "az_names", shaders == null ? new string[0] : shaders.Keys
                .Where(n => n.StartsWith("Az/", StringComparison.Ordinal)).OrderBy(n => n).ToArray());
        int key = sceneCube.objectInfo.dicKey;
        var material = target.sharedMaterial;
        if (editor && !string.IsNullOrEmpty(editor.GetMaterialShader(key, material)))
            throw new InvalidOperationException("Expected an unedited cube shader");
        // Save the white native state before either the colour or the shader changes.
        var backup = new Material(material);
        try
        {
            if (dim)
            {
                ShaderState("initial", editor, target);
                foreach (var step in MeterPass(target, meter, sample, aim, true, "initial_")) yield return step;
                material.SetColor("_Color", gray);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
            }
            ShaderState("native", editor, target);
            foreach (var step in MeterPass(target, meter, sample, aim, true, "native_")) yield return step;
            if (!editor || !registered || !shader || shader.name != requested || !shader.isSupported)
            {
                string reason = !editor ? "controller_missing" : !registered ? "unregistered" :
                    !shader ? "unloaded" : shader.name != requested ? "name_mismatch" : "unsupported";
                Write("shader_missing", "requested", requested, "reason", reason);
            }
            else
            {
                editor.SetMaterialShader(key, material, requested, true);
                if (dim && target.sharedMaterial.shader == shader)
                {
                    target.sharedMaterial.SetColor("_BaseColor", gray);
                    target.sharedMaterial.SetColor("_Color", gray);
                }
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                ShaderState("applied", editor, target);
                if (target.sharedMaterial.shader != shader || editor.GetMaterialShader(key, target.sharedMaterial) != requested)
                    Write("shader_missing", "requested", requested, "reason", "binding_mismatch");
                else
                    foreach (var step in MeterPass(target, meter, sample, aim, true, "az_")) yield return step;
                editor.RemoveMaterialShader(key, target.sharedMaterial, true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                ShaderState("removed", editor, target);
            }
        }
        finally
        {
            try
            {
                if (editor && !string.IsNullOrEmpty(editor.GetMaterialShader(key, material)))
                    editor.RemoveMaterialShader(key, material, false);
            }
            finally
            {
                material.shader = backup.shader;
                material.CopyPropertiesFromMaterial(backup);
                if (material.renderQueue != backup.renderQueue) material.renderQueue = backup.renderQueue;
                if (target.sharedMaterial != material) target.sharedMaterial = material;
                UnityEngine.Object.Destroy(backup);
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        ShaderState("restored", editor, target);
        foreach (var step in MeterPass(target, meter, sample, aim, true, "restored_")) yield return step;
    }

    static Vector3[] BoxCorners(Renderer renderer)
    {
        var mesh = renderer.GetComponent<MeshFilter>();
        var bounds = mesh && mesh.sharedMesh ? mesh.sharedMesh.bounds : renderer.bounds;
        var world = mesh && mesh.sharedMesh ? renderer.localToWorldMatrix : Matrix4x4.identity;
        var corners = new Vector3[8];
        for (int i = 0; i < corners.Length; ++i)
        {
            var sign = new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1);
            corners[i] = world.MultiplyPoint3x4(bounds.center + Vector3.Scale(bounds.extents, sign));
        }
        return corners;
    }

    static object BoxRecord(Renderer renderer)
    {
        return Record("renderer", renderer.GetInstanceID(), "layer", renderer.gameObject.layer,
            "center", Vec(renderer.bounds.center), "corners", BoxCorners(renderer).Select(Vec).ToArray());
    }

    // Store only RGB bytes in the projected target rectangle.
    sealed class AreaMeter
    {
        public Camera Camera;
        int frame = -1;
        Matrix4x4 view, projection;
        int x, y;
        Texture2D patch;

        public void Observe(Camera camera)
        {
            if (camera != Camera) return;
            frame = Time.frameCount;
            view = camera.worldToCameraMatrix;
            projection = camera.projectionMatrix;
        }

        public void Release()
        {
            if (patch) UnityEngine.Object.Destroy(patch);
        }

        // A missed crop can be diagnosed without saving an image of the render buffer.
        static object ColourBounds(RenderTexture buffer)
        {
            var copy = new Texture2D(buffer.width, buffer.height, TextureFormat.RGB24, false);
            try
            {
                copy.ReadPixels(new Rect(0, 0, buffer.width, buffer.height), 0, 0, false);
                var pixels = copy.GetPixels32();
                int left = buffer.width, right = -1, bottom = buffer.height, top = -1;
                for (int i = 0; i < pixels.Length; ++i)
                {
                    var p = pixels[i];
                    if (Math.Abs(p.r - p.b) <= 24) continue;
                    left = Math.Min(left, i % buffer.width);
                    right = Math.Max(right, i % buffer.width);
                    bottom = Math.Min(bottom, i / buffer.width);
                    top = Math.Max(top, i / buffer.width);
                }
                return right < 0 ? null : new[] { left, bottom, right, top };
            }
            finally { UnityEngine.Object.Destroy(copy); }
        }

        public object Read(Renderer target, Renderer block, bool offscreen = false)
        {
            if (offscreen) Camera.Render();
            var projected = BoxCorners(target).Select(p => Camera.WorldToScreenPoint(p)).ToArray();
            x = Mathf.FloorToInt(projected.Min(p => p.x)) - 3;
            y = Mathf.FloorToInt(projected.Min(p => p.y)) - 3;
            int xMax = Mathf.CeilToInt(projected.Max(p => p.x)) + 3;
            int yMax = Mathf.CeilToInt(projected.Max(p => p.y)) + 3;
            return ReadRegion(target.bounds.center, target.enabled, block, offscreen, xMax, yMax);
        }

        public object ReadWrist(Transform bone, float width, Renderer block, bool offscreen)
        {
            if (offscreen) Camera.Render();
            var center = Camera.WorldToScreenPoint(bone.position);
            if (center.z <= 0) throw new IOException("Wrist behind camera");
            var half = Mathf.RoundToInt(width * Camera.pixelHeight * projection.m11 / (4f * center.z));
            if (half < 4) throw new IOException("Wrist region under 8 pixels");
            x = Mathf.RoundToInt(center.x) - half;
            y = Mathf.RoundToInt(center.y) - half;
            return ReadRegion(bone.position, bone.gameObject.activeInHierarchy, block, offscreen,
                              x + 2*half, y + 2*half);
        }

        object ReadRegion(Vector3 target, bool enabled, Renderer block, bool offscreen, int xMax, int yMax)
        {
            if (frame != Time.frameCount) throw new IOException("Missing same-frame camera receipt");
            var rect = Camera.pixelRect;
            if (x < rect.xMin || y < rect.yMin || xMax > rect.xMax || yMax > rect.yMax ||
                xMax - x > 512 || yMax - y > 512) throw new IOException("Invalid projected target rectangle");
            if (!patch || patch.width != xMax - x || patch.height != yMax - y)
            {
                Release();
                patch = new Texture2D(xMax - x, yMax - y, TextureFormat.RGB24, false);
            }
            var old = RenderTexture.active;
            try
            {
                RenderTexture.active = offscreen ? Camera.targetTexture : null;
                patch.ReadPixels(new Rect(x, y, patch.width, patch.height), 0, 0, false);
                var pixels = patch.GetPixels32();
                int blue = 0, red = 0, index = 0;
                var rgb = new byte[pixels.Length * 3];
                foreach (var p in pixels)
                {
                    rgb[index++] = p.r;
                    rgb[index++] = p.g;
                    rgb[index++] = p.b;
                    if (p.b > p.r + 24 && p.b > p.g + 24) ++blue;
                    if (p.r > p.b + 24 && p.r > p.g + 24) ++red;
                }
                return Record("id", Camera.GetInstanceID(), "post_frame", frame, "mask", Camera.cullingMask,
                    "block_enabled", block.enabled, "target_enabled", enabled,
                    "background", offscreen ? SceneColor(Camera.backgroundColor) : null,
                    "view", Matrix(view), "projection", Matrix(projection),
                    "pixel_rect", new[] { rect.x, rect.y, rect.width, rect.height },
                    "near", Camera.nearClipPlane, "far", Camera.farClipPlane,
                    "target", Vec(Camera.WorldToScreenPoint(target)),
                    "block", Vec(Camera.WorldToScreenPoint(block.bounds.center)),
                    "roi", new[] { x, y, patch.width, patch.height }, "blue", blue, "red", red,
                    "other", pixels.Length - blue - red, "rgb24", Convert.ToBase64String(rgb),
                    "miss_bounds", offscreen && red + blue == 0 ? ColourBounds(Camera.targetTexture) : null);
            }
            finally { RenderTexture.active = old; }
        }
    }

    sealed class WristSample
    {
        public int Frame;
        public float Clock;
        public Vector3 Point;

        public WristSample(string line)
        {
            var fields = line.Split(',');
            if (fields.Length != 5) throw new IOException("Expected frame,clock,x,y,z");
            var culture = System.Globalization.CultureInfo.InvariantCulture;
            Frame = int.Parse(fields[0], culture);
            Clock = float.Parse(fields[1], culture);
            Point = new Vector3(float.Parse(fields[2], culture), float.Parse(fields[3], culture), float.Parse(fields[4], culture));
        }
    }

    IEnumerable<object> MovingOcclusion(Renderer target, Renderer mask, AreaMeter main, AreaMeter control)
    {
        var samples = File.ReadAllLines(Path.Combine(directory, "wrist.csv")).Select(s => new WristSample(s)).ToArray();
        if (samples.Length != 60) throw new IOException("Incomplete source motion");
        for (int i = 1; i < samples.Length; ++i)
            if (samples[i].Frame != samples[i-1].Frame + 1 || !(samples[i].Clock > samples[i-1].Clock))
                throw new IOException("Unexpected source order");

        // Use a single 3D similarity transform for the measured wrist samples. No time interpolation.
        var first = samples[0].Point;
        var peak = samples.OrderByDescending(s => (s.Point - first).sqrMagnitude).First();
        var span = peak.Point - first;
        if (!(span.magnitude > .001f)) throw new IOException("Degenerate wrist path");
        var center = target.bounds.center;
        var cam = main.Camera;
        var rotate = Quaternion.FromToRotation(span, cam.transform.right);
        float depth = cam.WorldToScreenPoint(center).z;
        float gain = .92f * 2f * depth / (cam.projectionMatrix.m11 * span.magnitude);
        var midpoint = (first + peak.Point) * .5f;
        var origin = sceneCube.guideObject.changeAmount.pos;
        Write("occlusion_motion", "center", Vec(center), "rotation", Quat(rotate), "gain", gain,
            "peak_frame", peak.Frame, "midpoint", Vec(midpoint), "count", samples.Length);
        foreach (var sample in samples)
        {
            var delta = gain * (rotate * (sample.Point - midpoint));
            sceneCube.guideObject.changeAmount.pos = origin + delta;
            yield return null;
            yield return end;
            if (!mask.enabled || !target.enabled) throw new IOException("Inactive occlusion geometry");
            var mainSample = main.Read(target, mask);
            object baseline;
            try
            {
                // This manual camera pass is synchronous. The main camera has finished this frame.
                mask.enabled = false;
                baseline = control.Read(target, mask, true);
            }
            finally { mask.enabled = true; }
            Write("occlusion_area", "stage", "moving", "source_frame", sample.Frame,
                "source_clock", sample.Clock, "source_wrist", Vec(sample.Point), "requested", Vec(center + delta),
                "target", BoxRecord(target), "block", BoxRecord(mask), "main", mainSample, "control", baseline,
                "block_restored", mask.enabled);
        }
    }

    IEnumerable<object> OcclusionTrial(bool moving)
    {
        var app = App.Instance;
        var cam = Camera.main;
        savedView = app.cameraCtrl.Export();
        savedSlots = (ViewData[])app.sceneInfo.cameraData.Clone();
        SceneState("scene_before");
        var main = new AreaMeter { Camera = cam };
        var rig = new GameObject("KKAI occlusion meter");
        var meter = rig.AddComponent<Camera>();
        meter.enabled = false;
        var control = new AreaMeter { Camera = meter };
        var buffer = RenderTexture.GetTemporary(512, 288, 24,
            RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
        Material red = null, blue = null;
        OCIItem block = null;
        Camera.onPostRender += main.Observe;
        Camera.onPostRender += control.Observe;
        try
        {
            sceneCube = AddCube();
            block = AddCube();
            app.treeNodeCtrl.SelectSingle(null, true);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var target = Slots(sceneCube).Single().renderer;
            var mask = Slots(block).Single().renderer;
            var flat = Shader.Find("Unlit/Color");
            if (!flat || !flat.isSupported) throw new IOException("Missing unlit control shader");
            blue = new Material(flat) { color = new Color(.01f, .01f, .65f) };
            red = new Material(flat) { color = new Color(.65f, .01f, .01f) };
            target.sharedMaterial = blue;
            mask.sharedMaterial = red;
            // The moving pass keeps the blocker at the centre. Static samples avoid the Studio marker.
            float depth = cam.WorldToScreenPoint(app.cameraCtrl.targetPos).z;
            float aimX = moving ? .5f : .61f;
            var aim = cam.ViewportToWorldPoint(new Vector3(aimX, .50f, depth));
            var top = cam.ViewportToWorldPoint(new Vector3(aimX, .64f, depth));
            float scale = Vector3.Distance(aim, top) / target.bounds.size.y;
            sceneCube.guideObject.changeAmount.scale *= scale;
            block.guideObject.changeAmount.scale *= scale;
            for (int i = 0; i < 5; ++i) yield return null;
            yield return end;
            sceneCube.guideObject.changeAmount.pos += aim - target.bounds.center;
            meter.targetTexture = buffer;
            meter.clearFlags = CameraClearFlags.SolidColor;
            meter.backgroundColor = Color.black;
            meter.cullingMask = (1 << target.gameObject.layer) | (1 << mask.gameObject.layer);
            meter.transform.position = cam.transform.position;
            meter.transform.rotation = cam.transform.rotation;
            meter.nearClipPlane = .01f;
            meter.farClipPlane = Mathf.Max(10, depth * 2);
            meter.aspect = (float)buffer.width / buffer.height;
            meter.fieldOfView = cam.fieldOfView;
            for (int i = 0; i < 5; ++i) yield return null;
            yield return end;
            var ray = target.bounds.center - cam.transform.position;
            // Centre the off-axis target in the independent render buffer.
            meter.transform.rotation = Quaternion.LookRotation(ray, cam.transform.up);
            var right = cam.transform.right;
            var forward = cam.transform.forward;
            var inFront = block.guideObject.changeAmount.pos + cam.transform.position + .55f*ray - mask.bounds.center;
            if (moving)
            {
                block.guideObject.changeAmount.pos = inFront;
                for (int i = 0; i < 6; ++i) yield return null;
                yield return end;
                foreach (var step in MovingOcclusion(target, mask, main, control)) yield return step;
            }
            else
            {
                // Place the leftmost projected blocker edge on the vertical through the target centre.
                float slope = Vector3.Dot(ray, right) / Vector3.Dot(ray, forward);
                float half = BoxCorners(mask).Max(p => Vector3.Dot(mask.bounds.center - p, right - slope*forward));
                foreach (string stage in new[] { "open", "partial", "blocked", "reopen" })
                {
                    float shift = stage == "blocked" ? 0f : stage == "partial" ? half : 3f*half;
                    block.guideObject.changeAmount.pos = inFront + shift*right;
                    for (int i = 0; i < 6; ++i) yield return null;
                    yield return end;
                    Write("occlusion_area", "stage", stage, "target", BoxRecord(target), "block", BoxRecord(mask),
                        "main", main.Read(target, mask), "control", control.Read(target, mask, true));
                }
            }
        }
        finally
        {
            Camera.onPostRender -= main.Observe;
            Camera.onPostRender -= control.Observe;
            main.Release();
            control.Release();
            meter.targetTexture = null;
            RenderTexture.ReleaseTemporary(buffer);
            foreach (var obj in new UnityEngine.Object[] { rig, red, blue })
                if (obj) UnityEngine.Object.Destroy(obj);
            if (app.treeNodeCtrl.selectNodes.Length > 0) app.treeNodeCtrl.SelectSingle(null, true);
            if (block != null && block.treeNodeObject) App.DeleteNode(block.treeNodeObject);
            RestoreSceneTrial();
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        SceneState("scene_restore");
    }

    sealed class CharacterLamp
    {
        readonly CameraLightCtrl controller;
        readonly CameraLightCtrl.LightInfo data;
        readonly Light lamp;
        readonly Transform root;
        readonly float initialValue, initialIntensity;
        readonly bool initialEnabled;
        readonly Color initialColor;
        readonly LightShadows initialShadows;
        readonly Quaternion initialRotation;
        public Light Source { get { return lamp; } }

        public CharacterLamp()
        {
            controller = App.Instance.cameraLightCtrl;
            data = App.Instance.sceneInfo.charaLight;
            // Resolve the exact light used by CameraLightCtrl.Reflect, not a name or scene search.
            var field = typeof(CameraLightCtrl).GetField("lightChara", Private);
            var calc = field == null ? null : field.GetValue(controller);
            if (calc == null) throw new IOException("Missing Studio character light controller");
            lamp = (Light)calc.GetType().GetField("light").GetValue(calc);
            root = (Transform)calc.GetType().GetField("transRoot").GetValue(calc);
            if (!lamp || !root) throw new IOException("Missing character light or rotation root");
            initialValue = data.intensity;
            initialIntensity = lamp.intensity;
            initialEnabled = lamp.enabled;
            initialColor = lamp.color;
            initialShadows = lamp.shadows;
            initialRotation = root.localRotation;
        }

        public void Apply(string phase)
        {
            if (phase == "native") return;
            if (phase == "restored")
            {
                Restore();
                return;
            }
            switch (phase)
            {
                case "off":
                case "off_return": data.intensity = initialValue; break;
                case "minimum": data.intensity = .1f; break;
                case "quarter": data.intensity = .25f; break;
                case "half": data.intensity = .5f; break;
                case "one": data.intensity = 1f; break;
                case "maximum": data.intensity = 2f; break;
                default: throw new IOException("Unknown character light phase");
            }
            controller.Reflect();
            // Studio LightInfo has no enable field. Switch the bound Unity component separately.
            lamp.enabled = phase != "off" && phase != "off_return";
        }

        public void Restore()
        {
            data.intensity = initialValue;
            lamp.intensity = initialIntensity;
            lamp.enabled = initialEnabled;
            lamp.color = initialColor;
            lamp.shadows = initialShadows;
            root.localRotation = initialRotation;
        }

        public object State()
        {
            return Record("controller", controller.GetInstanceID(), "component", lamp.GetInstanceID(),
                "root", root.GetInstanceID(), "active", lamp.gameObject.activeInHierarchy,
                "type", lamp.type.ToString(), "mask", lamp.cullingMask, "enabled", lamp.enabled,
                "intensity", lamp.intensity, "color", SceneColor(lamp.color), "shadows", lamp.shadows.ToString(),
                "root_rotation", Quat(root.localRotation), "world", Matrix(lamp.transform.localToWorldMatrix),
                "studio", Record("intensity", data.intensity, "color", SceneColor(data.color),
                                 "rot", data.rot, "shadow", data.shadow));
        }
    }

    sealed class WristAmbient
    {
        public readonly CharacterLamp Character = new CharacterLamp();
        readonly SceneInfo scene = App.Instance.sceneInfo;
        readonly UnityEngine.Rendering.AmbientMode mode = RenderSettings.ambientMode;
        readonly Color ambient = RenderSettings.ambientLight;
        readonly Color sky = RenderSettings.ambientSkyColor;
        readonly Color equator = RenderSettings.ambientEquatorColor;
        readonly Color ground = RenderSettings.ambientGroundColor;
        readonly Color global = Shader.GetGlobalColor(ChaShader._ambientshadowG);
        readonly float depth;
        readonly bool shadows;

        public WristAmbient()
        {
            depth = scene.ambientShadowG;
            shadows = scene.charaLight.shadow;
        }

        public void Restore()
        {
            scene.ambientShadowG = depth;
            Shader.SetGlobalColor(ChaShader._ambientshadowG, global);
            RenderSettings.ambientLight = ambient;
            RenderSettings.ambientSkyColor = sky;
            RenderSettings.ambientEquatorColor = equator;
            RenderSettings.ambientGroundColor = ground;
            RenderSettings.ambientMode = mode;
            scene.charaLight.shadow = shadows;
            Character.Restore();
        }

        public void Apply(string phase)
        {
            if (phase == "native") return;
            Restore();
            if (phase == "restored") return;
            bool unlit = phase.StartsWith("off_", StringComparison.Ordinal);
            if (unlit) Character.Apply("off");
            if (phase == "shadow_off" || phase == "shadow_on")
            {
                scene.charaLight.shadow = phase == "shadow_on";
                App.Instance.cameraLightCtrl.Reflect();
            }
            else if (phase.EndsWith("_black", StringComparison.Ordinal) || phase.EndsWith("_gray", StringComparison.Ordinal))
            {
                RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
                RenderSettings.ambientLight = phase.EndsWith("_black", StringComparison.Ordinal)
                    ? Color.black : new Color(.5f, .5f, .5f, 1f);
            }
            else
            {
                // Match Studio.SystemButtonCtrl.EtcInfo.SetAmbientShadow, including its inverted alpha.
                scene.ambientShadowG = phase.EndsWith("_zero", StringComparison.Ordinal) ? 0f : 1f;
                var color = scene.ambientShadow;
                color.a = 1f - scene.ambientShadowG;
                Shader.SetGlobalColor(ChaShader._ambientshadowG, color);
            }
        }

        public object State()
        {
            return Record("character", Character.State(), "ambient_mode", RenderSettings.ambientMode.ToString(),
                "ambient", SceneColor(RenderSettings.ambientLight), "sky", SceneColor(RenderSettings.ambientSkyColor),
                "equator", SceneColor(RenderSettings.ambientEquatorColor), "ground", SceneColor(RenderSettings.ambientGroundColor),
                "ambient_intensity", RenderSettings.ambientIntensity, "shadow_color", SceneColor(scene.ambientShadow),
                "shadow_depth", scene.ambientShadowG, "shader_id", ChaShader._ambientshadowG,
                "shader_color", SceneColor(Shader.GetGlobalColor(ChaShader._ambientshadowG)),
                "quality_shadows", QualitySettings.shadows.ToString(), "scene_shadows", scene.enableShadow);
        }
    }

    static object ShadowState(Renderer caster, Renderer receiver, Light lamp)
    {
        return Record("box", BoxRecord(caster), "mode", caster.shadowCastingMode.ToString(),
            "enabled", caster.enabled, "active", caster.gameObject.activeInHierarchy,
            "material", caster.sharedMaterial.GetInstanceID(), "receive", receiver.receiveShadows,
            "forward", Vec(lamp.transform.forward), "strength", lamp.shadowStrength, "bias", lamp.shadowBias,
            "normal_bias", lamp.shadowNormalBias, "distance", QualitySettings.shadowDistance,
            "cascades", QualitySettings.shadowCascades, "resolution", QualitySettings.shadowResolution.ToString());
    }

    static object OutfitSlots(SkinnedMeshRenderer[] gloves)
    {
        return gloves.Select(r => Record("renderer", r.GetInstanceID(), "name", r.name,
            "layer", r.gameObject.layer, "active", r.gameObject.activeInHierarchy, "enabled", r.enabled,
            "receive", r.receiveShadows, "mesh", r.sharedMesh.GetInstanceID(), "submeshes", r.sharedMesh.subMeshCount,
            "materials", r.sharedMaterials.Select(m => Record("id", m.GetInstanceID(),
                "name", m.name, "shader", m.shader.name)).ToArray())).ToArray();
    }

    void SampleGlove(string phase, SkinnedMeshRenderer[] gloves, Material diffuse, Material flat,
                     AreaMeter control, Transform joint, float width, Renderer block)
    {
        var originals = gloves.Select(r => r.sharedMaterials).ToArray();
        var native = OutfitSlots(gloves);
        object hidden, diffuseRead, flatRead, whiteRead, diffuseSlots, flatSlots;
        try
        {
            foreach (var r in gloves) r.enabled = false;
            hidden = control.ReadWrist(joint, width, block, true);
            foreach (var r in gloves)
            {
                r.enabled = true;
                r.sharedMaterials = Enumerable.Repeat(diffuse, r.sharedMaterials.Length).ToArray();
            }
            diffuseSlots = OutfitSlots(gloves);
            diffuseRead = control.ReadWrist(joint, width, block, true);
            foreach (var r in gloves) r.sharedMaterials = Enumerable.Repeat(flat, r.sharedMaterials.Length).ToArray();
            flatSlots = OutfitSlots(gloves);
            flat.color = diffuse.color;
            flatRead = control.ReadWrist(joint, width, block, true);
            flat.color = Color.white;
            whiteRead = control.ReadWrist(joint, width, block, true);
        }
        finally
        {
            for (int i = 0; i < gloves.Length; ++i)
            {
                gloves[i].sharedMaterials = originals[i];
                gloves[i].enabled = true;
            }
        }
        var restored = control.ReadWrist(joint, width, block, true);
        Write("outfit_material", "phase", phase, "native_slots", native, "diffuse_slots", diffuseSlots,
            "flat_slots", flatSlots, "restored_slots", OutfitSlots(gloves), "hidden", hidden,
            "diffuse", diffuseRead, "flat", flatRead, "white_tag", whiteRead, "restored", restored,
            "color", SceneColor(diffuse.color), "tag_color", SceneColor(flat.color));
    }

    IEnumerable<object> CharacterOcclusion(bool sweep, bool lighting, bool characterLight, bool ambient, bool shadow, bool outfit)
    {
        const string preset = "ill_Default_Female";
        const string bundle = "custom/presets_f_00.unity3d";
        var app = App.Instance;
        var cam = Camera.main;
        savedView = app.cameraCtrl.Export();
        savedSlots = (ViewData[])app.sceneInfo.cameraData.Clone();
        SceneState("scene_before");
        var rig = new GameObject("KKAI wrist meter");
        var meter = rig.AddComponent<Camera>();
        meter.enabled = false;
        var main = new AreaMeter { Camera = cam };
        var control = new AreaMeter { Camera = meter };
        var buffer = RenderTexture.GetTemporary(160, 160, 24,
            RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
        Material front = null, diffuse = null;
        int nativeMask = 0;
        int[] masks = null;
        CharacterLamp characterLamp = null;
        WristAmbient environment = null;
        GameObject shadowBox = null;
        Renderer caster = null;
        SkinnedMeshRenderer[] gloves = null;
        Material gloveFlat = null;
        Camera.onPostRender += main.Observe;
        Camera.onPostRender += control.Observe;
        try
        {
            if (characterLight)
            {
                characterLamp = new CharacterLamp();
                Write("wrist_character_light", "before", characterLamp.State(),
                    "color_space", QualitySettings.activeColorSpace.ToString(), "srgb", buffer.sRGB);
            }
            if (ambient || shadow)
            {
                environment = new WristAmbient();
                Write(shadow ? "wrist_shadow" : "wrist_ambient", "before", environment.State(),
                    "color_space", QualitySettings.activeColorSpace.ToString(), "srgb", buffer.sRGB);
            }
            var file = new ChaFileControl();
            var card = Path.Combine(directory, "UserData/chara/female/kkai_probe.png");
            Directory.CreateDirectory(Path.GetDirectoryName(card));
            if (!file.LoadFromAssetBundle(bundle, preset, false, true) || File.Exists(card) ||
                !file.SaveCharaFile(card, 1, false)) throw new IOException("Failed to load " + preset);
            actor = AddObjectFemale.Add(card);
            app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
            for (int frame = 0; frame < 45; ++frame) yield return null;
            if (outfit)
            {
                // ChangeClothesGlovesAsync uses the co_gloves category and slot 4 on the disposable preset.
                var cha = actor.charInfo;
                var options = cha.lstCtrl.GetCategoryInfo(ChaListDefine.CategoryNo.co_gloves);
                int id = options.Keys.Where(k => k > 0).Min();
                cha.ChangeClothesGloves(id, true);
                cha.SetClothesState(4, 0, true);
                for (int frame = 0; frame < 30; ++frame) yield return null;
                if (!cha.objClothes[4] || cha.infoClothes[4] == null || cha.infoClothes[4].Id != id)
                    throw new IOException("Glove selection did not bind");
                gloves = cha.objClothes[4].GetComponentsInChildren<SkinnedMeshRenderer>().Where(r => r.enabled).ToArray();
                if (gloves.Length == 0) throw new IOException("Missing active glove mesh");
                Write("wrist_outfit", "actor", actor.objectInfo.dicKey, "slot", 4,
                    "category", (int)ChaListDefine.CategoryNo.co_gloves, "id", id, "name", cha.infoClothes[4].Name,
                    "choices", options.Keys.OrderBy(k => k).ToArray(), "slots", OutfitSlots(gloves));
            }
            EnableBody();
            for (int frame = 0; frame < 45; ++frame) yield return null;
            yield return end;
            if (sweep) BindArm();
            var hand = Bone(Limbs[2]).guideObject;
            var joint = hand.transformTarget;
            var elbowNode = Bone(Limbs[1]).guideObject.transformTarget;
            var root = actor.guideObject.transformTarget;
            float width = .4f * Vector3.Distance(joint.position, elbowNode.position);
            var ray = joint.position - cam.transform.position;
            var skins = actor.charInfo.GetComponentsInChildren<SkinnedMeshRenderer>()
                .Where(r => r.enabled).ToArray();
            if (skins.Length == 0 || width <= .01f) throw new IOException("Missing character or wrist region");
            sceneCube = AddCube();
            app.treeNodeCtrl.SelectSingle(null, true);
            for (int frame = 0; frame < 8; ++frame) yield return null;
            yield return end;
            var block = Slots(sceneCube).Single().renderer;
            var flat = Shader.Find("Unlit/Color");
            if (!flat || !flat.isSupported) throw new IOException("Missing foreground shader");
            front = new Material(flat) { color = new Color(.85f, 0, 0) };
            block.sharedMaterial = front;
            meter.targetTexture = buffer;
            meter.clearFlags = CameraClearFlags.SolidColor;
            meter.backgroundColor = Color.black;
            meter.cullingMask = skins.Aggregate(1 << block.gameObject.layer, (m, r) => m | (1 << r.gameObject.layer));
            meter.transform.position = cam.transform.position;
            meter.transform.rotation = Quaternion.LookRotation(ray, cam.transform.up);
            meter.nearClipPlane = .01f;
            meter.farClipPlane = Mathf.Max(10, ray.magnitude * 2);
            meter.aspect = 1;
            meter.fieldOfView = 2 * Mathf.Atan(width / ray.magnitude) * Mathf.Rad2Deg;
            Write("occlusion_character", "preset", preset, "bundle", bundle, "actor", actor.objectInfo.dicKey,
                "instance", actor.charInfo.GetInstanceID(), "guide", hand.dicKey, "bone", joint.name,
                "path", PathOf(joint, root), "active_fk", FKCtrl.parts.Where((p, i) => actor.oiCharInfo.activeFK[i])
                    .Select(p => (int)p).ToArray(), "fk", actor.oiCharInfo.enableFK, "ik", actor.oiCharInfo.enableIK,
                "skins", skins.Select(r => Record("id", r.GetInstanceID(), "layer", r.gameObject.layer)).ToArray(),
                "arm", Vec(elbowNode.position), "wrist", Vec(joint.position), "width_u", width,
                "block", block.GetInstanceID(), "color", SceneColor(front.color), "shader", flat.name);
            // The closer foreground also serves as a diffuse reference within the light cone.
            float fraction = lighting || characterLight || environment != null ? .90f : .55f;
            var change = sceneCube.guideObject.changeAmount;
            change.scale *= fraction * width * 1.6f / block.bounds.size.y;
            for (int frame = 0; frame < 5; ++frame) yield return null;
            yield return end;
            var right = meter.transform.right;
            var center = change.pos + cam.transform.position + fraction * ray - block.bounds.center;
            // Place the projected left edge on the central ray in the partial sample.
            float edge = BoxCorners(block).Max(p => Vector3.Dot(block.bounds.center - p, right));
            var stages = new[] { "open", "partial", "blocked", "reopen" };
            var phases = new[] { "off", "native", "neither", "layer10", "both", "restored",
                                 "dim_native", "dim_neither", "dim_layer10", "dim_both", "dim_restored", "off_return" };
            if (characterLight)
                phases = new[] { "native", "off", "minimum", "quarter", "half", "one", "maximum", "off_return", "restored" };
            if (ambient)
                phases = new[] { "native", "shadow_off", "shadow_on", "shade_zero", "shade_full",
                                 "on_black", "on_gray", "off_black", "off_gray", "off_zero", "off_full", "restored" };
            if (lighting || environment != null)
            {
                var shader = Shader.Find("Legacy Shaders/Diffuse");
                if (!shader || !shader.isSupported) throw new IOException("Diffuse wrist reference unavailable");
                diffuse = new Material(shader) { color = new Color(.32f, .32f, .32f) };
            }
            if (shadow)
            {
                phases = new[] { "native", "none_clear", "none_hit", "soft_clear", "soft_miss", "soft_hit",
                                 "soft_miss_return", "soft_hit_return", "restored" };
                if (outfit)
                {
                    gloveFlat = new Material(flat);
                    phases = phases.Take(1).Concat(new[] { "off_clear" }).Concat(phases.Skip(1)).ToArray();
                }
                // A separate, non-visible caster spans the wrist and the nearer diffuse reference.
                shadowBox = GameObject.CreatePrimitive(PrimitiveType.Cube);
                shadowBox.name = "KKAI wrist shadow caster";
                shadowBox.GetComponent<Collider>().enabled = false;
                shadowBox.layer = block.gameObject.layer;
                caster = shadowBox.GetComponent<Renderer>();
                caster.enabled = false;
                caster.sharedMaterial = diffuse;
                caster.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.ShadowsOnly;
                caster.receiveShadows = false;
                block.receiveShadows = true;
                block.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            if (lighting)
            {
                sceneSpot = AddSpot();
                app.treeNodeCtrl.SelectSingle(null, true);
                sceneSpot.SetRange(6, true);
                sceneSpot.SetSpotAngle(42, true);
                sceneSpot.SetShadow(false, true);
                sceneSpot.SetColor(Color.white);
                sceneSpot.SetIntensity(1.4f, true);
                sceneSpot.SetEnable(true, true);
                sceneSpot.guideObject.changeAmount.pos = joint.position - 1.65f * meter.transform.forward;
                sceneSpot.guideObject.changeAmount.rot = meter.transform.eulerAngles;
                for (int frame = 0; frame < 8; ++frame) yield return null;
                yield return end;
                nativeMask = sceneSpot.light.cullingMask;
                const int layer10 = 1 << 10, layer11 = 1 << 11;
                int neither = nativeMask & ~(layer10 | layer11);
                var cycle = new[] { nativeMask, neither, neither | layer10, neither | layer10 | layer11, nativeMask };
                masks = new[] { nativeMask }.Concat(cycle).Concat(cycle).Concat(new[] { nativeMask }).ToArray();
                Write("wrist_light", "native_mask", nativeMask, "lamp", sceneSpot.light.GetInstanceID(),
                    "dim_intensity", .35f,
                    "color_space", QualitySettings.activeColorSpace.ToString(), "srgb", buffer.sRGB,
                    "front_material", front.GetInstanceID(), "reference_material", diffuse.GetInstanceID(),
                    "reference_shader", diffuse.shader.name, "reference_color", SceneColor(diffuse.color),
                    "receivers", skins.Select(r => Record("id", r.GetInstanceID(), "layer", r.gameObject.layer,
                        "shaders", r.sharedMaterials.Select(m => m && m.shader ? m.shader.name : null).ToArray())).ToArray());
            }
            if (sweep)
            {
                change.pos = center;
                Write("wrist_sweep", "step_deg", 2, "limit_deg", 20, "yaw_deg", 8, "samples", 41);
                shoulder.changeAmount.rot = initial + Vector3.back * 20;
                for (int frame = 0; frame < 5; ++frame) yield return null;
                yield return end;
            }
            int count = lighting || characterLight || environment != null ? phases.Length * stages.Length : sweep ? 44 : stages.Length;
            for (int i = 0; i < count; ++i)
            {
                string stage;
                if (sweep)
                {
                    // Keep the foreground stationary. Finish both sweeps before the view change.
                    int angle = i <= 40 ? 20 - Math.Abs(20 - i) * 2 : 0;
                    stage = i <= 40 ? "sweep" : i == 41 ? "a" : i == 42 ? "b" : "a_return";
                    shoulder.changeAmount.rot = initial + Vector3.forward * angle;
                    if (i == 42)
                    {
                        var side = app.cameraCtrl.Export();
                        side.rotate += Vector3.up * 8;
                        app.cameraCtrl.Import(side);
                    }
                    if (i == 43) app.cameraCtrl.Import(savedView);
                    for (int frame = 0; frame < (i <= 40 ? 1 : 6); ++frame) yield return null;
                    yield return end;
                    Sample(stage, angle);
                    ray = joint.position - cam.transform.position;
                    meter.transform.position = cam.transform.position;
                    meter.transform.rotation = Quaternion.LookRotation(ray, cam.transform.up);
                    meter.fieldOfView = 2 * Mathf.Atan(width / ray.magnitude) * Mathf.Rad2Deg;
                }
                else
                {
                    stage = stages[i % stages.Length];
                    if (characterLight && stage == "open") characterLamp.Apply(phases[i / stages.Length]);
                    if (ambient && stage == "open") environment.Apply(phases[i / stages.Length]);
                    if (shadow && stage == "open")
                    {
                        string phase = phases[i / stages.Length];
                        if (phase == "native" || phase == "restored") environment.Apply(phase);
                        else if (phase == "off_clear")
                        {
                            environment.Restore();
                            environment.Character.Apply("off");
                        }
                        else environment.Apply(phase.StartsWith("none_", StringComparison.Ordinal) ? "shadow_off" : "shadow_on");
                        var light = environment.Character.Source.transform;
                        float side = (1f - fraction) * ray.magnitude + 8f * width;
                        var midpoint = joint.position - (.5f * (1f - fraction)) * ray;
                        shadowBox.transform.rotation = light.rotation;
                        shadowBox.transform.localScale = new Vector3(side, side, width);
                        shadowBox.transform.position = midpoint - side * light.forward
                            + (phase.Contains("_miss") ? 2f * side : 0f) * light.right;
                        caster.enabled = phase.Contains("_hit") || phase.Contains("_miss");
                    }
                    if (lighting)
                    {
                        string phase = phases[i / stages.Length];
                        sceneSpot.SetIntensity(phase.StartsWith("dim_", StringComparison.Ordinal) ? .35f : 1.4f, true);
                        sceneSpot.SetEnable(!phase.StartsWith("off", StringComparison.Ordinal), true);
                        sceneSpot.light.cullingMask = masks[i / stages.Length];
                    }
                    change.pos = center + right * (stage == "blocked" ? 0 : stage == "partial" ? edge : 3*edge);
                    for (int frame = 0; frame < 5; ++frame) yield return null;
                    yield return end;
                }
                var screen = main.ReadWrist(joint, width, block, false);
                var masked = control.ReadWrist(joint, width, block, true);
                object black, white;
                try
                {
                    block.enabled = false;
                    black = control.ReadWrist(joint, width, block, true);
                    if (outfit && stage == "open")
                        SampleGlove(phases[i / stages.Length], gloves, diffuse, gloveFlat, control, joint, width, block);
                    meter.backgroundColor = Color.white;
                    white = control.ReadWrist(joint, width, block, true);
                }
                finally
                {
                    block.enabled = true;
                    meter.backgroundColor = Color.black;
                }
                if (lighting || environment != null)
                {
                    string phase = phases[i / stages.Length];
                    if (lighting) SceneLight(phase + "_" + stage);
                    object reference = null;
                    if (stage == "blocked")
                    {
                        try
                        {
                            block.sharedMaterial = diffuse;
                            reference = control.ReadWrist(joint, width, block, true);
                        }
                        finally { block.sharedMaterial = front; }
                    }
                    if (environment != null)
                    {
                        if (shadow)
                            Write("shadow_geometry", "phase", phase, "stage", stage,
                                "caster", ShadowState(caster, block, environment.Character.Source));
                        Write(shadow ? "shadow_lamp" : "ambient_lamp", "phase", phase, "stage", stage, "state", environment.State(),
                            "reference", reference, "reference_shader", diffuse.shader.name,
                            "reference_color", SceneColor(diffuse.color), "reference_material", diffuse.GetInstanceID(),
                            "front_material", block.sharedMaterial.GetInstanceID());
                    }
                    else
                    {
                        var lamp = sceneSpot.light;
                        Write("wrist_lamp", "phase", phase, "stage", stage, "mask", lamp.cullingMask,
                            "lamp", lamp.GetInstanceID(), "forward", Vec(lamp.transform.forward),
                            "position", Vec(lamp.transform.position), "reference", reference,
                            "front_material", block.sharedMaterial.GetInstanceID());
                    }
                }
                if (characterLight)
                    Write("character_lamp", "phase", phases[i / stages.Length], "stage", stage,
                          "state", characterLamp.State(), "front_material", block.sharedMaterial.GetInstanceID());
                Write("occlusion_area", "stage", stage, "actor", actor.objectInfo.dicKey, "guide", hand.dicKey,
                    "wrist", Vec(joint.position), "arm", Vec(elbowNode.position), "world", Matrix(joint.localToWorldMatrix),
                    "block", BoxRecord(block), "main", screen, "control", masked, "black", black, "white", white,
                    "block_restored", block.enabled);
            }
        }
        finally
        {
            if (characterLamp != null) characterLamp.Restore();
            if (environment != null) environment.Restore();
            Camera.onPostRender -= main.Observe;
            Camera.onPostRender -= control.Observe;
            main.Release();
            control.Release();
            meter.targetTexture = null;
            RenderTexture.ReleaseTemporary(buffer);
            UnityEngine.Object.Destroy(rig);
            if (shadowBox) UnityEngine.Object.Destroy(shadowBox);
            if (gloveFlat) UnityEngine.Object.Destroy(gloveFlat);
            if (front) UnityEngine.Object.Destroy(front);
            if (diffuse) UnityEngine.Object.Destroy(diffuse);
            if (masks != null && sceneSpot.light) sceneSpot.light.cullingMask = nativeMask;
            if (haveShoulder)
            {
                shoulder.changeAmount.rot = initial;
                haveShoulder = false;
            }
            if (app.treeNodeCtrl.selectNodes.Length > 0) app.treeNodeCtrl.SelectSingle(null, true);
            RestoreSceneTrial();
            if (actor != null && actor.treeNodeObject && app.dicObjectCtrl.ContainsValue(actor))
                App.DeleteNode(actor.treeNodeObject);
            actor = null;
        }
        for (int frame = 0; frame < 8; ++frame) yield return null;
        yield return end;
        if (characterLight) Write("character_lamp_restore", "after", characterLamp.State());
        if (ambient) Write("ambient_restore", "after", environment.State());
        if (shadow) Write("shadow_restore", "after", environment.State(), "caster_destroyed", !shadowBox);
        SceneState("scene_restore");
    }

    IEnumerable<object> CutTrial()
    {
        bool sweep = File.Exists(Path.Combine(directory, "wrist-occlusion"));
        bool lighting = File.Exists(Path.Combine(directory, "wrist-light"));
        bool characterLight = File.Exists(Path.Combine(directory, "wrist-character-light"));
        bool ambient = File.Exists(Path.Combine(directory, "wrist-ambient"));
        bool shadow = File.Exists(Path.Combine(directory, "wrist-shadow"));
        bool outfit = File.Exists(Path.Combine(directory, "wrist-outfit"));
        if (new[] { sweep, lighting, characterLight, ambient, shadow, outfit }.Count(v => v) > 1)
            throw new IOException("Conflicting wrist studies");
        shadow |= outfit;
        if (sweep || lighting || characterLight || ambient || shadow || File.Exists(Path.Combine(directory, "character-occlusion")))
        {
            foreach (var step in CharacterOcclusion(sweep, lighting, characterLight, ambient, shadow, outfit)) yield return step;
            yield break;
        }
        bool moving = File.Exists(Path.Combine(directory, "moving-occlusion"));
        if (moving || File.Exists(Path.Combine(directory, "occlusion-study")))
        {
            foreach (var step in OcclusionTrial(moving)) yield return step;
            yield break;
        }
        bool shaderStudy = File.Exists(Path.Combine(directory, "shader-study"));
        bool maskOnly = shaderStudy || File.Exists(Path.Combine(directory, "lighting-me"));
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
        if (!maskOnly) Camera.onPostRender += observed;
        try
        {
            sceneCube = AddCube();
            var center = app.cameraCtrl.targetPos;
            sceneCube.guideObject.changeAmount.pos = center;
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var target = Slots(sceneCube).Single().renderer;
            meter.targetTexture = buffer;
            meter.clearFlags = CameraClearFlags.SolidColor;
            meter.backgroundColor = Color.black;
            meter.cullingMask = 1 << target.gameObject.layer;
            meter.nearClipPlane = .01f;
            meter.farClipPlane = 10;
            if (!maskOnly)
            {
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
            }
            // A separate camera has no exposure or post-processing scripts.
            if (!shaderStudy)
            {
                var shader = Shader.Find("Legacy Shaders/Diffuse") ?? Shader.Find("Standard");
                if (!shader) throw new InvalidOperationException("Missing lit control shader");
                diffuse = new Material(shader) { color = new Color(.32f, .32f, .32f) };
                target.sharedMaterial = diffuse;
            }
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
            var trial = shaderStudy ? ShaderTrial(target, meter, sample, aim)
                                    : MeterPass(target, meter, sample, aim, maskOnly, "");
            foreach (var step in trial) yield return step;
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
