using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using MessagePack;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Clock = Timeline.Timeline;
using Editor = KK_Plugins.MaterialEditor.SceneController;
using MaterialPlugin = MaterialEditorAPI.MaterialEditorPluginBase;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    static List<Editor.MaterialTextureProperty> TextureRecordList(Editor editor)
    {
        var field = typeof(Editor).GetField("MaterialTexturePropertyList", Private);
        if (field == null) throw new MissingFieldException("SceneController.MaterialTexturePropertyList");
        return (List<Editor.MaterialTextureProperty>)field.GetValue(editor);
    }

    static object[] TextureRecords(Editor editor)
    {
        return TextureRecordList(editor).Select(r => (object)Record("key", r.ID, "material", r.MaterialName,
            "property", r.Property, "tex_id", r.TexID)).ToArray();
    }

    static int[] CubeResource(OCIItem cube)
    {
        var item = cube.itemInfo;
        return new[] { item.group, item.category, item.no };
    }

    static Slot[] TexturePair(List<OCIItem> items, int[] resource)
    {
        var pair = items.OrderBy(c => c.guideObject.transformTarget.position.x).Select(OwnSlot).ToArray();
        if (pair.Length != 2 || pair.Any(s => !CubeResource(s.item).SequenceEqual(resource) ||
            !s.material.HasProperty("_MainTex")) || pair[0].material == pair[1].material ||
            pair[0].material.shader != pair[1].material.shader || pair[0].index != pair[1].index ||
            pair[0].item.guideObject.transformTarget.position.x >= 0 ||
            pair[1].item.guideObject.transformTarget.position.x <= 0)
            throw new InvalidOperationException("Expected matching resources and independent material slots");
        return pair;
    }

    // Match the unedited resource's dimensions and both RGBA samples across scene loads.
    static float[] TextureSignature(Texture texture)
    {
        if (!texture) throw new InvalidOperationException("Missing reference texture");
        var sample = (Dictionary<string, object>)TextureSample(texture);
        return new float[] { texture.width, texture.height }
            .Concat((float[])sample["left"]).Concat((float[])sample["right"]).ToArray();
    }

    static Texture CurrentTexture(Slot slot)
    {
        if (slot.renderer.sharedMaterials[slot.index] != slot.material)
            throw new InvalidOperationException("Material changed during texture trial");
        return slot.material.GetTexture("_MainTex");
    }

    void TextureState(string stage, Editor editor, Slot[] slots, float[] reference)
    {
        var records = TextureRecords(editor);
        Write("texture_restore", "stage", stage, "controller", editor.GetInstanceID(),
            "records", records, "objects", slots.Select(s => Record("key", s.item.objectInfo.dicKey,
                "instance", s.item.objectItem.GetInstanceID(), "resource", CubeResource(s.item),
                "position", Vec(s.item.guideObject.transformTarget.position))).ToArray(),
            "slots", slots.Select(s => Appearance(editor, s)).ToArray());
        var target = slots[0];
        var control = slots[1];
        var actual = CurrentTexture(target);
        var original = CurrentTexture(control);
        var edit = editor.GetMaterialTexture(target.item.objectInfo.dicKey, target.material, "MainTex");
        bool overridden = stage == "changed" || stage == "reloaded";
        if (editor.GetMaterialTexture(control.item.objectInfo.dicKey, control.material, "MainTex") ||
            !TextureSignature(original).SequenceEqual(reference) || records.Length != (overridden ? 1 : 0) ||
            (overridden ? !edit || actual != edit || actual == original : edit != null) ||
            (!overridden && stage != "removed" && actual != original))
            throw new InvalidOperationException("Texture or ME record mismatch at " + stage);
    }

    IEnumerable<object> ReloadMaterialCard(string path, string phase, List<OCIItem> items,
                                           Action removeEdit, Func<int> remaining)
    {
        var app = App.Instance;
        foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
        app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
        if (!app.sceneInfo.Save(path)) throw new IOException("Material card save failed");
        CardReceipt(phase + "_saved", path);
        var previous = items.ToArray();
        removeEdit();
        DeleteMaterialCubes(items);
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState(phase + "_cleared");
        if (app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0 ||
            previous.Any(c => c.objectItem) || remaining() != 0)
            throw new InvalidOperationException("Previous objects or ME records survived cleanup");
        bool loaded;
        try { loaded = app.LoadScene(path); }
        finally { items.AddRange(app.dicObjectCtrl.Values.OfType<OCIItem>()); }
        if (!loaded || app.dicObjectCtrl.Count != 2 ||
            items.Any(c => previous.Any(old => ReferenceEquals(old, c))))
            throw new InvalidOperationException("Material card did not recreate both objects");
        for (int i = 0; i < 45; ++i) yield return null;
        yield return end;
        registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
            .GetField("_interpolables", Private).GetValue(clock);
        CardReceipt(phase + "_loaded", path);
    }

    static object[] QueueRecords(Editor editor)
    {
        var field = typeof(Editor).GetField("MaterialShaderList", Private);
        if (field == null) throw new MissingFieldException("SceneController.MaterialShaderList");
        var records = (List<Editor.MaterialShader>)field.GetValue(editor);
        return records.Select(r => (object)Record("key", r.ID, "material", r.MaterialName,
            "shader", r.ShaderName, "original_shader", r.ShaderNameOriginal,
            "queue", r.RenderQueue, "original_queue", r.RenderQueueOriginal)).ToArray();
    }

    static void ClearQueueEdits(Editor editor, List<OCIItem> items)
    {
        if (!editor) return;
        foreach (var item in items)
        {
            if (!item.objectItem) continue;
            var slot = OwnSlot(item);
            int key = item.objectInfo.dicKey;
            if (!string.IsNullOrEmpty(editor.GetMaterialShader(key, slot.material)))
                editor.RemoveMaterialShader(key, slot.material, false);
            if (editor.GetMaterialShaderRenderQueue(key, slot.material).HasValue)
                editor.RemoveMaterialShaderRenderQueue(key, slot.material, false);
        }
    }

    void QueueState(string stage, Editor editor, Slot[] pair)
    {
        Write("queue_state", "stage", stage, "records", QueueRecords(editor),
            "slots", pair.Select(s => {
                int key = s.item.objectInfo.dicKey;
                var m = s.renderer.sharedMaterials[s.index];
                if (m != s.material) throw new InvalidOperationException("Queue slot binding changed");
                return Record("key", key, "object", s.item.objectItem.GetInstanceID(),
                    "resource", CubeResource(s.item), "position", Vec(s.item.guideObject.transformTarget.position),
                    "renderer", s.renderer.GetInstanceID(), "slot", s.index, "material", m.GetInstanceID(),
                    "name", m.name, "shader", m.shader.name, "supported", m.shader.isSupported,
                    "render_queue", m.renderQueue, "me_shader", editor.GetMaterialShader(key, m),
                    "me_original", editor.GetMaterialShaderOriginal(key, m),
                    "me_queue", editor.GetMaterialShaderRenderQueue(key, m),
                    "me_queue_original", editor.GetMaterialShaderRenderQueueOriginal(key, m));
            }).ToArray());
    }

    Action<string, bool> BindSwapper(Slot target)
    {
        const string az = "Az/StandardItemCutout";
        const string plus = "xukmi/MainItemStudioAlphaPlus";
        const string guid = "com.deathweasel.bepinex.shaderswapper";
        var plugin = BepInEx.Bootstrap.Chainloader.PluginInfos[guid];
        var swapper = plugin.Instance;
        var type = swapper.GetType();
        const BindingFlags instance = Private | BindingFlags.Public;
        const BindingFlags config = BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public;
        var update = type.GetMethod("UpdateItemShader", instance, null, new[] { typeof(OCIItem), typeof(bool) }, null);
        if (type.FullName != "KK_Plugins.ShaderSwapper" || update == null || update.ReturnType != typeof(void))
            throw new MissingMethodException(type.FullName, "UpdateItemShader");
        var auto = (BepInEx.Configuration.ConfigEntry<bool>)type.GetProperty("AutoReplace", config).GetValue(null, null);
        var tess = (BepInEx.Configuration.ConfigEntry<float>)type.GetProperty("TesselationSlider", config).GetValue(null, null);
        var mapping = (System.Collections.IDictionary)type.GetProperty("VanillaPlusShaderMapping", instance)
            .GetValue(swapper, null);
        var shaders = MaterialPlugin.LoadedShaders;
        foreach (var name in new[] { az, plus })
        {
            MaterialPlugin.ShaderData entry;
            if (shaders == null || !shaders.TryGetValue(name, out entry) || entry == null ||
                !entry.Shader || !entry.Shader.isSupported || entry.Shader.name != name)
                throw new InvalidOperationException("Required shader unavailable: " + name);
        }
        if (auto.Value || (tess != null && tess.Value > 0) || mapping == null)
            throw new InvalidOperationException("Expected manual swapping with normal mapping");
        var native = target.material.shader;
        Write("swapper_registry", "plugin", guid, "version", plugin.Metadata.Version.ToString(),
            "type", type.FullName, "method", update.Name, "auto", auto.Value,
            "tess", tess == null ? (float?)null : tess.Value, "native_mapped", mapping.Contains(native.name),
            "az_mapped", mapping.Contains(az), "az", shaders[az].Shader.GetInstanceID(),
            "plus", shaders[plus].Shader.GetInstanceID(), "native", native.GetInstanceID());
        return (stage, force) => {
            update.Invoke(swapper, new object[] { target.item, force });
            Write("swapper_call", "stage", stage, "key", target.item.objectInfo.dicKey, "force", force);
        };
    }

    void SwapperState(string stage, Editor editor, Slot[] pair)
    {
        QueueState(stage, editor, pair);
        Write("swapper_state", "stage", stage, "floats", FloatRecords(editor),
            "shaders", pair.Select(s => s.renderer.sharedMaterials[s.index].shader.GetInstanceID()).ToArray());
    }

    void SwapperCleanup(Editor editor)
    {
        Write("queue_cleanup", "records", QueueRecords(editor), "floats", FloatRecords(editor));
        if (QueueRecords(editor).Length != 0 || FloatRecords(editor).Length != 0)
            throw new InvalidOperationException("ShaderSwapper edits survived cleanup");
    }

    IEnumerable<object> SwapperTrial()
    {
        const string az = "Az/StandardItemCutout";
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var app = App.Instance;
        if (!editor || QueueRecords(editor).Length != 0 || FloatRecords(editor).Length != 0 ||
            app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0)
            throw new InvalidOperationException("Expected an empty scene for ShaderSwapper");
        var items = new List<OCIItem>();
        Material backup = null;
        try
        {
            items.Add(AddCube());
            items.Add(AddCube());
            items[0].guideObject.changeAmount.pos = new Vector3(-.5f, 1, 0);
            items[1].guideObject.changeAmount.pos = new Vector3(.5f, 1, 0);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var pair = TexturePair(items, CubeResource(items[0]));
            var target = pair[0];
            var m = target.material;
            int key = target.item.objectInfo.dicKey;
            int originalQueue = m.renderQueue;
            backup = new Material(m);
            var swap = BindSwapper(target);
            foreach (var stage in new[] { "initial", "swapped", "restored", "az", "az_normal", "az_force",
                                           "reset", "pending", "pending_normal", "pending_force", "final" })
            {
                if (stage == "restored" || stage == "reset" || stage == "final")
                {
                    if (editor.GetMaterialFloatPropertyValue(key, m, "OutlineOn").HasValue)
                        editor.RemoveMaterialFloatProperty(key, m, "OutlineOn", false);
                    ClearQueueEdits(editor, items);
                    m.shader = backup.shader;
                    m.CopyPropertiesFromMaterial(backup);
                    m.renderQueue = originalQueue;
                }
                else if (stage == "az" || stage == "pending")
                {
                    // A record-only edit leaves the mapped native shader on the renderer.
                    editor.SetMaterialShader(key, m, az, stage == "az");
                }
                else if (stage != "initial")
                {
                    bool force = stage == "az_force" || stage == "pending_force";
                    swap(stage, force);
                }
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                SwapperState(stage, editor, pair);
            }
        }
        finally
        {
            try { ClearQueueEdits(editor, items); }
            finally
            {
                if (backup) UnityEngine.Object.Destroy(backup);
                DeleteMaterialCubes(items);
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        SwapperCleanup(editor);
    }

    IEnumerable<object> QueueReloadTrial(bool existing)
    {
        const string requested = "Az/StandardItemCutout";
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var edited = Path.Combine(directory, "队列切换.png");
        var restored = Path.Combine(directory, "队列还原.png");
        MaterialPlugin.ShaderData entry;
        if (!editor || QueueRecords(editor).Length != 0 || app.dicObjectCtrl.Count != 0 ||
            app.sceneInfo.dicObject.Count != 0 || File.Exists(edited) || File.Exists(restored))
            throw new InvalidOperationException("Expected an empty ME job and fresh queue card paths");
        if (MaterialPlugin.LoadedShaders == null || !MaterialPlugin.LoadedShaders.TryGetValue(requested, out entry) ||
            entry == null || !entry.Shader || !entry.Shader.isSupported || entry.Shader.name != requested)
            throw new InvalidOperationException("Required Az shader unavailable");
        var view = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var cameras = (ViewData[])app.sceneInfo.cameraData.Clone();
        var items = new List<OCIItem>();
        PersistenceState("before");
        try
        {
            items.Add(AddCube());
            items.Add(AddCube());
            items[0].guideObject.changeAmount.pos = new Vector3(-.5f, 1, 0);
            items[1].guideObject.changeAmount.pos = new Vector3(.5f, 1, 0);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var pair = TexturePair(items, CubeResource(items[0]));
            int originalQueue = pair[0].material.renderQueue;
            int savedQueue = originalQueue;
            string originalShader = pair[0].material.shader.name;
            QueueState("initial", editor, pair);
            if (existing)
            {
                var target = pair[0];
                int id = target.item.objectInfo.dicKey;
                editor.SetMaterialShaderRenderQueue(id, target.material, 4681, true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                QueueState("existing", editor, pair);
                savedQueue = target.material.renderQueue;
                if (savedQueue != 4681 || editor.GetMaterialShaderRenderQueue(id, target.material) != savedQueue ||
                    editor.GetMaterialShaderRenderQueueOriginal(id, target.material) != originalQueue)
                    throw new InvalidOperationException("Pre-existing queue baseline mismatch");
            }
            editor.SetMaterialShader(pair[0].item.objectInfo.dicKey, pair[0].material, requested, true);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            QueueState("applied", editor, pair);
            if (pair[0].material.shader != entry.Shader)
                throw new InvalidOperationException("Az shader not applied");

            foreach (string path in new[] { edited, restored })
            {
                string phase = path == edited ? "edited" : "restored";
                foreach (var step in ReloadMaterialCard(path, phase, items, () => ClearQueueEdits(editor, items),
                                                        () => QueueRecords(editor).Length)) yield return step;
                editor = UnityEngine.Object.FindObjectOfType<Editor>();
                // The edited and untouched cubes intentionally use different shaders on the first load.
                pair = items.OrderBy(c => c.guideObject.transformTarget.position.x).Select(OwnSlot).ToArray();
                QueueState(path == edited ? "reloaded" : "verified", editor, pair);
                var slot = pair[0];
                int key = slot.item.objectInfo.dicKey;
                if (path == restored)
                {
                    if (existing)
                    {
                        editor.RemoveMaterialShaderRenderQueue(key, slot.material, true);
                        for (int i = 0; i < 8; ++i) yield return null;
                        yield return end;
                        QueueState("undo_check", editor, pair);
                    }
                    break;
                }
                if (editor.GetMaterialShader(key, slot.material) != requested || slot.material.shader.name != requested)
                    throw new InvalidOperationException("Az shader not reloaded");
                editor.RemoveMaterialShader(key, slot.material, true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                QueueState("removed", editor, pair);
                if (slot.material.shader.name != originalShader)
                    throw new InvalidOperationException("Native shader not restored");
                if (existing)
                {
                    // The setter captures the current renderer queue as the next undo destination.
                    editor.SetMaterialShaderRenderQueue(key, slot.material, savedQueue, true);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    QueueState("value_only", editor, pair);
                    editor.RemoveMaterialShaderRenderQueue(key, slot.material, false);
                    slot.material.renderQueue = originalQueue;
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    QueueState("base_restored", editor, pair);
                }
                editor.SetMaterialShaderRenderQueue(key, slot.material, savedQueue, true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                QueueState("repaired", editor, pair);
            }
        }
        finally
        {
            try { ClearQueueEdits(editor, items); }
            finally
            {
                DeleteMaterialCubes(items);
                app.sceneInfo.cameraSaveData = saved;
                app.sceneInfo.cameraData = cameras;
                app.cameraCtrl.Import(view);
                RestoreTrack();
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
        var remaining = QueueRecords(editor);
        Write("queue_cleanup", "records", remaining);
        if (remaining.Length != 0) throw new InvalidOperationException("ME shader records survived cleanup");
    }

    static void SetUv(Editor editor, Slot slot)
    {
        int key = slot.item.objectInfo.dicKey;
        editor.SetMaterialTextureOffset(key, slot.material, "MainTex", new Vector2(.125f, -.25f), true);
        editor.SetMaterialTextureScale(key, slot.material, "MainTex", new Vector2(1.5f, .75f), true);
    }

    static void ClearUv(Editor editor, List<OCIItem> items)
    {
        foreach (var item in items)
        {
            if (!editor || !item.objectItem) continue;
            int key = item.objectInfo.dicKey;
            var m = OwnSlot(item).material;
            RemoveAppearance(editor, item);
            if (editor.GetMaterialTextureOffset(key, m, "MainTex").HasValue)
                editor.RemoveMaterialTextureOffset(key, m, "MainTex", true);
            if (editor.GetMaterialTextureScale(key, m, "MainTex").HasValue)
                editor.RemoveMaterialTextureScale(key, m, "MainTex", true);
        }
    }

    // Render only the centre of the actual target face, independently of Studio's camera and UI.
    void UvPatch(string stage, Slot target)
    {
        var bounds = target.renderer.bounds;
        var meter = new GameObject("KKAI UV meter").AddComponent<Camera>();
        meter.enabled = false;
        var buffer = RenderTexture.GetTemporary(96, 96, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
        var patch = new Texture2D(32, 32, TextureFormat.RGB24, false);
        try
        {
            meter.targetTexture = buffer;
            meter.clearFlags = CameraClearFlags.SolidColor;
            meter.backgroundColor = Color.black;
            meter.cullingMask = 1 << target.renderer.gameObject.layer;
            meter.transform.position = bounds.center + Vector3.forward * (bounds.extents.z + 1f);
            meter.transform.rotation = Quaternion.LookRotation(Vector3.back);
            meter.orthographic = true;
            meter.orthographicSize = Mathf.Min(bounds.extents.x, bounds.extents.y);
            meter.aspect = 1;
            meter.nearClipPlane = .01f;
            meter.farClipPlane = 10;
            Write("uv_patch", "stage", stage, "renderer", target.renderer.GetInstanceID(),
                "material", target.material.GetInstanceID(), "view", Matrix(meter.worldToCameraMatrix),
                "projection", Matrix(meter.projectionMatrix), "patch", RenderPatch(meter, patch));
        }
        finally
        {
            meter.targetTexture = null;
            RenderTexture.ReleaseTemporary(buffer);
            UnityEngine.Object.Destroy(patch);
            UnityEngine.Object.Destroy(meter.gameObject);
        }
    }

    IEnumerable<object> TextureReloadTrial(bool uv, bool donor)
    {
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var edited = Path.Combine(directory, "贴图改动.png");
        var restored = Path.Combine(directory, "贴图还原.png");
        if (!editor || TextureRecords(editor).Length != 0 || app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0 ||
            File.Exists(edited) || File.Exists(restored))
            throw new InvalidOperationException("Expected an empty ME job and fresh card paths");
        var view = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var cameras = (ViewData[])app.sceneInfo.cameraData.Clone();
        var items = new List<OCIItem>();
        PersistenceState("before");
        try
        {
            items.Add(AddCube());
            items.Add(AddCube());
            items[0].guideObject.changeAmount.pos = new Vector3(-.5f, 1, 0);
            items[1].guideObject.changeAmount.pos = new Vector3(.5f, 1, 0);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var resource = CubeResource(items[0]);
            var pair = TexturePair(items, resource);
            var reference = TextureSignature(CurrentTexture(pair[0]));
            Action<string> sample = stage => {
                if (uv) UvState(stage, editor, pair);
                else TextureState(stage, editor, pair, reference);
                if (donor) UvPatch(stage, pair[0]);
            };
            sample("initial");
            if (uv)
            {
                SetUv(editor, pair[0]);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                sample("existing");
            }
            editor.SetMaterialTexture(pair[0].item.objectInfo.dicKey, pair[0].material, "MainTex", Pattern());
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            sample("changed");
            foreach (var path in new[] { edited, restored })
            {
                string phase = path == edited ? "edited" : "restored";
                pair = null;
                foreach (var step in ReloadMaterialCard(path, phase, items, () => ClearUv(editor, items),
                                                        () => TextureRecords(editor).Length)) yield return step;
                editor = UnityEngine.Object.FindObjectOfType<Editor>();
                pair = TexturePair(items, resource);
                sample(path == edited ? "reloaded" : "verified");
                if (path == restored) break;

                var slot = pair[0];
                editor.RemoveMaterialTexture(slot.item.objectInfo.dicKey, slot.material, "MainTex", false);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                sample("removed");
                var supplier = pair[1];
                if (donor)
                {
                    var cube = AddCube();
                    items.Add(cube);
                    cube.guideObject.changeAmount.pos = new Vector3(3, 1, 0);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    supplier = OwnSlot(cube);
                    if (!CubeResource(cube).SequenceEqual(resource) || supplier.index != slot.index ||
                        supplier.material.name != slot.material.name || supplier.material.shader != slot.material.shader ||
                        pair.Any(s => s.material == supplier.material || s.renderer == supplier.renderer))
                        throw new InvalidOperationException("Temporary donor resource or binding mismatch");
                    Write("uv_donor", "resource", CubeResource(cube), "object", cube.objectItem.GetInstanceID(),
                        "renderer", supplier.renderer.GetInstanceID(),
                        "appearance", Appearance(editor, supplier), "position", Vec(cube.guideObject.transformTarget.position),
                        "offset", UvPair(supplier.material.GetTextureOffset("_MainTex")),
                        "scale", UvPair(supplier.material.GetTextureScale("_MainTex")),
                        "keys", app.dicObjectCtrl.Keys.OrderBy(k => k).ToArray(), "records", TextureRecords(editor));
                }
                var source = CurrentTexture(supplier);
                if (!TextureSignature(source).SequenceEqual(reference) ||
                    editor.GetMaterialTexture(supplier.item.objectInfo.dicKey, supplier.material, "MainTex") ||
                    editor.GetMaterialTexture(slot.item.objectInfo.dicKey, slot.material, "MainTex"))
                    throw new InvalidOperationException("Reloaded texture source or destination is not clean");
                if (uv)
                    Write("uv_source", "key", supplier.item.objectInfo.dicKey, "renderer", supplier.renderer.GetInstanceID(),
                        "material", supplier.material.GetInstanceID(), "texture", TextureSample(source),
                        "target", slot.item.objectInfo.dicKey);
                slot.material.SetTexture("_MainTex", source);
                if (donor)
                {
                    source = null;
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    sample("borrowed");
                    var cube = supplier.item;
                    int key = cube.objectInfo.dicKey;
                    DeleteMaterialCubes(new List<OCIItem> { cube });
                    items.Remove(cube);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    Write("uv_donor_deleted", "key", key, "object_alive", cube.objectItem != null,
                        "renderer_alive", supplier.renderer != null,
                        "keys", app.dicObjectCtrl.Keys.OrderBy(k => k).ToArray(),
                        "roots", app.sceneInfo.dicObject.Keys.OrderBy(k => k).ToArray());
                    if (cube.objectItem || supplier.renderer || app.dicObjectCtrl.Count != 2 ||
                        app.sceneInfo.dicObject.Count != 2 || !CurrentTexture(slot))
                        throw new InvalidOperationException("Donor survived deletion or target lost texture");
                }
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                sample("repaired");
            }
            if (uv)
            {
                var slot = pair[0];
                editor.RemoveMaterialTextureOffset(slot.item.objectInfo.dicKey, slot.material, "MainTex", true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                sample("offset_removed");
                editor.RemoveMaterialTextureScale(slot.item.objectInfo.dicKey, slot.material, "MainTex", true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                sample("final");
            }
        }
        finally
        {
            try { ClearUv(editor, items); }
            finally
            {
                DeleteMaterialCubes(items);
                app.sceneInfo.cameraSaveData = saved;
                app.sceneInfo.cameraData = cameras;
                app.cameraCtrl.Import(view);
                RestoreTrack();
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
        var remaining = TextureRecords(editor);
        Write("texture_cleanup", "records", remaining);
        if (remaining.Length != 0) throw new InvalidOperationException("ME records survived cleanup");
    }

    static float[] UvPair(Vector2? value)
    {
        return value.HasValue ? new[] { value.Value.x, value.Value.y } : null;
    }

    void UvState(string stage, Editor editor, Slot[] pair)
    {
        var records = TextureRecordList(editor).Select(r => Record("key", r.ID, "material", r.MaterialName,
            "property", r.Property, "tex_id", r.TexID, "offset", UvPair(r.Offset),
            "offset_original", UvPair(r.OffsetOriginal), "scale", UvPair(r.Scale),
            "scale_original", UvPair(r.ScaleOriginal))).ToArray();
        Write("uv_state", "stage", stage, "records", records, "slots", pair.Select(s => {
            int key = s.item.objectInfo.dicKey;
            var m = s.renderer.sharedMaterials[s.index];
            if (m != s.material) throw new InvalidOperationException("UV slot binding changed");
            return Record("object", s.item.objectItem.GetInstanceID(), "renderer", s.renderer.GetInstanceID(),
                "resource", CubeResource(s.item), "position", Vec(s.item.guideObject.transformTarget.position),
                "appearance", Appearance(editor, s), "render_queue", m.renderQueue,
                "offset", UvPair(m.GetTextureOffset("_MainTex")), "scale", UvPair(m.GetTextureScale("_MainTex")),
                "me_offset", UvPair(editor.GetMaterialTextureOffset(key, m, "MainTex")),
                "me_offset_original", UvPair(editor.GetMaterialTextureOffsetOriginal(key, m, "MainTex")),
                "me_scale", UvPair(editor.GetMaterialTextureScale(key, m, "MainTex")),
                "me_scale_original", UvPair(editor.GetMaterialTextureScaleOriginal(key, m, "MainTex")));
        }).ToArray());
    }

    static void UndoSubmesh(Editor editor, Slot slot)
    {
        int key = slot.item.objectInfo.dicKey;
        var m = slot.material;
        if (editor.GetMaterialTexture(key, m, "MainTex"))
            editor.RemoveMaterialTexture(key, m, "MainTex", false);
        if (editor.GetMaterialTextureOffset(key, m, "MainTex").HasValue)
            editor.RemoveMaterialTextureOffset(key, m, "MainTex", true);
        if (editor.GetMaterialTextureScale(key, m, "MainTex").HasValue)
            editor.RemoveMaterialTextureScale(key, m, "MainTex", true);
    }

    const string CableBundle = "studio/00.unity3d";
    const string CableAsset = "p_koi_stu_con08_00";

    static void AddCablePair(List<OCIItem> items)
    {
        var entry = (from collection in Studio.Info.Instance.dicItemLoadInfo
                     from category in collection.Value
                     from item in category.Value
                     where item.Value.bundlePath == CableBundle && item.Value.fileName == CableAsset
                     select new { Group = collection.Key, Category = category.Key, No = item.Key }).Single();
        for (int i = 0; i < 2; ++i)
        {
            var item = AddObjectItem.Add(entry.Group, entry.Category, entry.No);
            if (item == null) throw new InvalidOperationException("Native three-slot item unavailable");
            items.Add(item);
            item.guideObject.changeAmount.pos = new Vector3(i == 0 ? -2 : 2, 1, 0);
        }
    }

    Slot[] CableSlots(List<OCIItem> items, string stage)
    {
        var slots = items.OrderBy(item => item.guideObject.transformTarget.position.x).SelectMany(Slots).ToArray();
        var renderer = slots[0].renderer;
        var mesh = renderer.GetComponent<MeshFilter>().sharedMesh;
        var native = renderer.sharedMaterials;
        if (slots.Length != 6 || native.Length != 3 || mesh.subMeshCount != 3 ||
            slots.Any(s => !s.material.HasProperty("_MainTex") || !CurrentTexture(s)) ||
            slots.Take(3).Any(s => s.renderer != renderer || slots.Skip(3).Any(p => p.material == s.material)))
            throw new InvalidOperationException("Expected two independent three-submesh items");
        Write("uv_submeshes", "stage", stage, "bundle", CableBundle, "asset", CableAsset,
            "resource", CubeResource(slots[0].item), "mesh", mesh.name, "mesh_id", mesh.GetInstanceID(),
            "renderer", renderer.GetInstanceID(),
            "indices", Enumerable.Range(0, mesh.subMeshCount).Select(j => (int)mesh.GetIndexCount(j)).ToArray(),
            "materials", native.Select(m => m.GetInstanceID()).ToArray());
        return slots;
    }

    static void ClearCableEdits(Editor editor, List<OCIItem> items)
    {
        if (!editor) return;
        foreach (var slot in items.Where(item => item.objectItem).SelectMany(Slots))
            UndoSubmesh(editor, slot);
    }

    void RestoreCableTexture(Editor editor, Slot[] slots, int index, float[] reference)
    {
        var target = slots[index];
        var peer = slots[(index + 3) % 6];
        var source = CurrentTexture(peer);
        int key = target.item.objectInfo.dicKey;
        if (target.index != index % 3 || peer.index != target.index || target.material.name != peer.material.name ||
            !CubeResource(target.item).SequenceEqual(CubeResource(peer.item)) ||
            target.renderer.sharedMaterials[target.index] != target.material ||
            editor.GetMaterialTexture(key, target.material, "MainTex") ||
            editor.GetMaterialTexture(peer.item.objectInfo.dicKey, peer.material, "MainTex") ||
            !TextureSignature(source).SequenceEqual(reference))
            throw new InvalidOperationException("Invalid reloaded submesh texture source or destination");
        Write("uv_submesh_source", "index", target.index, "key", key, "material", target.material.GetInstanceID(),
            "source_key", peer.item.objectInfo.dicKey, "source_renderer", peer.renderer.GetInstanceID(),
            "source_material", peer.material.GetInstanceID(), "texture", TextureSample(source));
        target.material.SetTexture("_MainTex", source);
    }

    static byte[] RedCablePattern()
    {
        var red = new Texture2D(8, 8, TextureFormat.RGBA32, false);
        try
        {
            red.SetPixels(Enumerable.Repeat(Color.red, 64).ToArray());
            red.Apply();
            return red.EncodeToPNG();
        }
        finally { UnityEngine.Object.Destroy(red); }
    }

    static void ApplyCablePattern(Editor editor, Slot slot, byte[] bytes, bool red)
    {
        int key = slot.item.objectInfo.dicKey;
        if (red)
        {
            editor.SetMaterialTextureOffset(key, slot.material, "MainTex", new Vector2(-.375f, .25f), true);
            editor.SetMaterialTextureScale(key, slot.material, "MainTex", new Vector2(.5f, 1.25f), true);
        }
        else SetUv(editor, slot);
        editor.SetMaterialTexture(key, slot.material, "MainTex", bytes);
    }

    static void SeparateCableSlots(Slot[] slots, float[][] reference)
    {
        // Left slot 0 and right slot 2 each have a pristine same-index donor on the opposite item.
        if (slots.Select(s => s.material.GetInstanceID()).Distinct().Count() != 6)
            throw new InvalidOperationException("Cannot rename shared instances independently");
        for (int j = 0; j < slots.Length; ++j)
        {
            var s = slots[j];
            string name = j % 3 == 1 ? "m_koi_stu_con01_00" : "m_koi_stu_con00_00";
            if (s.index != j % 3 || !CubeResource(s.item).SequenceEqual(new[] { 5, 24, 258 }) ||
                s.item.guideObject.transformTarget.position != new Vector3(j < 3 ? -2 : 2, 1, 0) ||
                s.material.name.Replace(" (Instance)", "") != name ||
                !TextureSignature(CurrentTexture(s)).SequenceEqual(reference[s.index]) ||
                s.material.GetTextureOffset("_MainTex") != Vector2.zero ||
                s.material.GetTextureScale("_MainTex") != Vector2.one)
                throw new InvalidOperationException("Unexpected cable binding at " + j);
        }
        slots[0].material.name = "KKAI_Submesh_0";
        slots[5].material.name = "KKAI_Submesh_2";
    }

    void ReplayCableCard(string path, Editor editor, Slot[] slots)
    {
        // Read the saved KKEx v3 block itself, after native loading and a rename-only control.
        var card = File.ReadAllBytes(path);
        int start = Enumerable.Range(0, card.Length - 12).Single(i =>
            card[i] == 4 && card[i + 1] == 'K' && card[i + 2] == 'K' && card[i + 3] == 'E' && card[i + 4] == 'x' &&
            BitConverter.ToInt32(card, i + 5) == 3 && BitConverter.ToInt32(card, i + 9) == card.Length - i - 13);
        var data = MessagePackSerializer.Deserialize<Dictionary<string, object[]>>(card.Skip(start + 13).ToArray());
        var plugin = data["com.deathweasel.bepinex.materialeditor"];
        var fields = (System.Collections.IDictionary)plugin[1];
        var textures = MessagePackSerializer.Deserialize<Dictionary<int, byte[]>>((byte[])fields["TextureDictionary"]);
        var records = MessagePackSerializer.Deserialize<List<Editor.MaterialTextureProperty>>(
            (byte[])fields["MaterialTexturePropertyList"]);
        if (textures.Count != 2 || records.Count != 2 || TextureRecordList(editor).Count != 0)
            throw new InvalidOperationException("Expected two card edits and no active ME edits");
        foreach (int j in new[] { 0, 5 })
        {
            var slot = slots[j];
            int key = slot.item.objectInfo.dicKey;
            var m = slot.material;
            var record = records.Single(r => r.ID == key && r.MaterialName == m.name && r.Property == "MainTex");
            if (record.OffsetOriginal != m.GetTextureOffset("_MainTex") ||
                record.ScaleOriginal != m.GetTextureScale("_MainTex"))
                throw new InvalidOperationException("Saved UV baseline differs from the live slot");
            var png = textures[record.TexID.Value];
            using (var hash = System.Security.Cryptography.SHA256.Create())
                Write("uv_single_rebind", "index", slot.index, "key", key, "material", m.GetInstanceID(),
                    "name", record.MaterialName, "tex_id", record.TexID, "offset", UvPair(record.Offset),
                    "scale", UvPair(record.Scale), "source", Path.GetFileName(path), "bytes", png.Length,
                    "sha256", BitConverter.ToString(hash.ComputeHash(png)).Replace("-", "").ToLowerInvariant());
            editor.SetMaterialTextureOffset(key, m, record.Property, record.Offset.Value, true);
            editor.SetMaterialTextureScale(key, m, record.Property, record.Scale.Value, true);
            editor.SetMaterialTexture(key, m, record.Property, png);
        }
    }

    IEnumerable<object> SubmeshReloadTrial(bool single = false)
    {
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var edited = Path.Combine(directory, "贴图改动.png");
        var restored = Path.Combine(directory, "贴图还原.png");
        if (!editor || TextureRecordList(editor).Count != 0 || app.dicObjectCtrl.Count != 0 ||
            app.sceneInfo.dicObject.Count != 0 || File.Exists(edited) || File.Exists(restored))
            throw new InvalidOperationException("Expected an empty scene and two fresh submesh card paths");
        var view = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var cameras = (ViewData[])app.sceneInfo.cameraData.Clone();
        var items = new List<OCIItem>();
        PersistenceState("before");
        try
        {
            AddCablePair(items);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var slots = CableSlots(items, "initial");
            var reference = slots.Take(3).Select(s => TextureSignature(CurrentTexture(s))).ToArray();
            UvState("initial", editor, slots);
            if (single) SeparateCableSlots(slots, reference);
            ApplyCablePattern(editor, slots[0], Pattern(), false);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            UvState("existing", editor, slots);
            ApplyCablePattern(editor, slots[single ? 5 : 1], RedCablePattern(), true);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            UvState("changed", editor, slots);
            foreach (var phase in new[] { "edited", "restored" })
            {
                bool first = phase == "edited";
                slots = null;
                foreach (var step in ReloadMaterialCard(first ? edited : restored, phase, items,
                    () => ClearCableEdits(editor, items), () => TextureRecordList(editor).Count)) yield return step;
                editor = UnityEngine.Object.FindObjectOfType<Editor>();
                string stage = first ? "reloaded" : "verified";
                slots = CableSlots(items, stage);
                UvState(stage, editor, slots);
                if (single)
                {
                    if (!first) break;
                    SeparateCableSlots(slots, reference);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState("renamed", editor, slots);
                    ReplayCableCard(edited, editor, slots);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState("rebound", editor, slots);
                    UndoSubmesh(editor, slots[0]);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState("left_removed", editor, slots);
                    UndoSubmesh(editor, slots[5]);
                    slots[0].material.name = slots[3].material.name;
                    slots[5].material.name = slots[2].material.name;
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState("removed", editor, slots);
                    RestoreCableTexture(editor, slots, 0, reference[0]);
                    RestoreCableTexture(editor, slots, 5, reference[2]);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState("repaired", editor, slots);
                    continue;
                }
                // The second card retains the original 0/2 edit. Undo it only after verifying that card.
                UndoSubmesh(editor, slots[first ? 1 : 0]);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                UvState(first ? "removed" : "undo", editor, slots);
                foreach (int index in first ? new[] { 1 } : new[] { 0, 2 })
                    RestoreCableTexture(editor, slots, index, reference[index]);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                UvState(first ? "repaired" : "final", editor, slots);
            }
        }
        finally
        {
            try { ClearCableEdits(editor, items); }
            finally
            {
                DeleteMaterialCubes(items);
                app.sceneInfo.cameraSaveData = saved;
                app.sceneInfo.cameraData = cameras;
                app.cameraCtrl.Import(view);
                RestoreTrack();
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
        Write("texture_cleanup", "records", TextureRecords(editor));
        if (TextureRecordList(editor).Count != 0) throw new InvalidOperationException("ME submesh records survived cleanup");
    }

    IEnumerable<object> SubmeshTrial()
    {
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        if (!editor || TextureRecordList(editor).Count != 0 || app.dicObjectCtrl.Count != 0 ||
            app.sceneInfo.dicObject.Count != 0)
            throw new InvalidOperationException("Expected an empty ME scene for submesh trial");
        var items = new List<OCIItem>();
        try
        {
            AddCablePair(items);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var slots = CableSlots(items, "initial");
            var renderer = slots[0].renderer;
            var native = renderer.sharedMaterials;
            var textures = slots.Take(3).Select(CurrentTexture).ToArray();
            int key = slots[0].item.objectInfo.dicKey;
            UvState("initial", editor, slots);
            // First measure the native name match. Then isolate each slot of the original mesh.
            foreach (var pass in new[] { "native", "slot0", "slot1", "slot2" })
            {
                int index = pass == "native" ? 0 : pass[4] - '0';
                var target = slots[index];
                var material = native[index];
                string originalName = material.name;
                bool isolate = pass != "native" && native.Count(m =>
                    m.name.Replace(" (Instance)", "") == originalName.Replace(" (Instance)", "")) > 1;
                Material copy = null;
                Material bound = material;
                try
                {
                    // A name change alone cannot separate two references to one Unity material.
                    if (isolate && native.Count(m => m == material) > 1)
                    {
                        copy = new Material(material);
                        var temporary = (Material[])native.Clone();
                        temporary[index] = copy;
                        renderer.sharedMaterials = temporary;
                        bound = renderer.materials[index];
                        target.material = bound;
                    }
                    if (isolate) bound.name = "KKAI_Submesh_" + index;
                    Write("uv_submesh_pass", "stage", pass, "index", index, "renamed", isolate,
                        "copied", copy != null, "material", bound.GetInstanceID());
                    UvState(pass + "_before", editor, slots);
                    SetUv(editor, target);
                    editor.SetMaterialTexture(key, bound, "MainTex", Pattern());
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState(pass + "_changed", editor, slots);
                    UndoSubmesh(editor, target);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState(pass + "_removed", editor, slots);
                    if (TextureRecordList(editor).Count != 0 || renderer.sharedMaterials[index] != bound)
                        throw new InvalidOperationException("ME edits or material binding changed during undo");
                    if (pass == "native")
                    {
                        for (int j = 0; j < native.Length; ++j)
                            native[j].SetTexture("_MainTex", textures[j]);
                    }
                    else bound.SetTexture("_MainTex", textures[index]);
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    UvState(pass + "_repaired", editor, slots);
                }
                finally
                {
                    try { UndoSubmesh(editor, target); }
                    finally
                    {
                        target.material = material;
                        if (copy)
                        {
                            renderer.sharedMaterials = native;
                            if (bound != copy && !native.Contains(bound)) UnityEngine.Object.Destroy(bound);
                            UnityEngine.Object.Destroy(copy);
                        }
                        else if (isolate) material.name = originalName;
                    }
                }
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                UvState(pass + "_restored", editor, slots);
                Write("uv_submesh_restore", "stage", pass, "mesh_id", renderer.GetComponent<MeshFilter>().sharedMesh.GetInstanceID(),
                    "materials", renderer.sharedMaterials.Select(m => m.GetInstanceID()).ToArray(),
                    "copy_alive", copy != null, "temporary_alive", bound != material && bound != null);
            }
        }
        finally { DeleteMaterialCubes(items); }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        Write("texture_cleanup", "records", TextureRecords(editor));
        if (TextureRecordList(editor).Count != 0) throw new InvalidOperationException("ME submesh records survived cleanup");
    }

    IEnumerable<object> UvSlotsTrial()
    {
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var app = App.Instance;
        if (!editor || TextureRecordList(editor).Count != 0 || app.dicObjectCtrl.Count != 0 ||
            app.sceneInfo.dicObject.Count != 0)
            throw new InvalidOperationException("Expected an empty scene for slot trial");
        var items = new List<OCIItem>();
        try
        {
            items.Add(AddCube());
            items.Add(AddCube());
            items[0].guideObject.changeAmount.pos = new Vector3(-.5f, 1, 0);
            items[1].guideObject.changeAmount.pos = new Vector3(.5f, 1, 0);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var pair = TexturePair(items, CubeResource(items[0]));
            var target = pair[0];
            int key = target.item.objectInfo.dicKey;
            var m = target.material;
            var original = target.renderer.sharedMaterials;
            if (original.Length != 1 || target.index != 0)
                throw new InvalidOperationException("Expected a single native slot");
            string originalName = m.name;
            UvState("initial", editor, pair);
            var copy = new Material(m) { name = originalName };
            var red = new Texture2D(8, 8, TextureFormat.RGBA32, false);
            Material sibling = null;
            try
            {
                // This fixture adds one material slot, without adding a second mesh or submesh.
                red.SetPixels(Enumerable.Repeat(Color.red, 64).ToArray());
                red.Apply();
                copy.SetTexture("_MainTex", red);
                copy.SetTextureOffset("_MainTex", new Vector2(-.375f, .25f));
                copy.SetTextureScale("_MainTex", new Vector2(.5f, 1.25f));
                target.renderer.sharedMaterials = new[] { m, copy };
                var second = Slots(target.item).Single(s => s.renderer == target.renderer && s.index == 1);
                sibling = second.material;
                var slots = new[] { target, second, pair[1] };
                var textures = slots.Select(CurrentTexture).ToArray();
                var offsets = slots.Select(s => s.material.GetTextureOffset("_MainTex")).ToArray();
                var scales = slots.Select(s => s.material.GetTextureScale("_MainTex")).ToArray();
                Write("uv_slots", "native_slots", original.Length, "temporary_slot", second.index,
                    "target_slot", target.index, "key", key, "renderer", target.renderer.GetInstanceID(),
                    "submeshes", target.renderer.GetComponent<MeshFilter>().sharedMesh.subMeshCount,
                    "copy", sibling.GetInstanceID(), "temporary_texture", red.GetInstanceID());
                foreach (var mode in new[] { "same", "isolated" })
                {
                    if (mode == "isolated") m.name = "KKAI_UV_Target_0";
                    foreach (var step in new[] { "before", "uv", "changed", "removed", "repaired", "undo", "restored" })
                    {
                        if (step == "uv") SetUv(editor, target);
                        if (step == "changed") editor.SetMaterialTexture(key, m, "MainTex", Pattern());
                        if (step == "removed") editor.RemoveMaterialTexture(key, m, "MainTex", false);
                        if (step == "repaired")
                        {
                            if (editor.GetMaterialTexture(key, m, "MainTex") || !textures[0] ||
                                target.renderer.sharedMaterials[0] != m)
                                throw new InvalidOperationException("Expected the original target without texture edit");
                            m.SetTexture("_MainTex", textures[0]);
                        }
                        if (step == "undo")
                        {
                            editor.RemoveMaterialTextureOffset(key, m, "MainTex", true);
                            editor.RemoveMaterialTextureScale(key, m, "MainTex", true);
                        }
                        if (step == "restored")
                        {
                            if (TextureRecordList(editor).Count != 0)
                                throw new InvalidOperationException("ME slot edits survived undo");
                            // Repair a shared-name edit from each slot's own values. In the isolated
                            // pass only the temporary name changes back, after ME has forgotten it.
                            if (mode == "same")
                            {
                                for (int j = 0; j < 2; ++j)
                                {
                                    var bound = target.renderer.sharedMaterials[j];
                                    if (bound != slots[j].material || !textures[j])
                                        throw new InvalidOperationException("Invalid slot backup");
                                    bound.SetTexture("_MainTex", textures[j]);
                                    bound.SetTextureOffset("_MainTex", offsets[j]);
                                    bound.SetTextureScale("_MainTex", scales[j]);
                                }
                            }
                            else m.name = originalName;
                        }
                        for (int i = 0; i < 8; ++i) yield return null;
                        yield return end;
                        UvState(mode + "_" + step, editor, slots);
                    }
                }
            }
            finally
            {
                target.renderer.sharedMaterials = original;
                try { ClearUv(editor, items); }
                finally
                {
                    m.name = originalName;
                    if (sibling && sibling != copy && sibling != m) UnityEngine.Object.Destroy(sibling);
                    UnityEngine.Object.Destroy(copy);
                    UnityEngine.Object.Destroy(red);
                }
            }
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            UvState("final", editor, pair);
            Write("uv_slots_cleanup", "slots", target.renderer.sharedMaterials.Select(x => x.GetInstanceID()).ToArray(),
                "sibling_alive", sibling != null, "copy_alive", copy != null, "texture_alive", red != null);
        }
        finally { DeleteMaterialCubes(items); }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        Write("texture_cleanup", "records", TextureRecords(editor));
        if (TextureRecordList(editor).Count != 0) throw new InvalidOperationException("ME slot records survived cleanup");
    }

    IEnumerable<object> UvTrial(bool withSwap)
    {
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        if (!editor || TextureRecordList(editor).Count != 0 || app.dicObjectCtrl.Count != 0 ||
            app.sceneInfo.dicObject.Count != 0 || (withSwap && (QueueRecords(editor).Length != 0 ||
            FloatRecords(editor).Length != 0)))
            throw new InvalidOperationException("Expected an empty ME scene for UV trial");
        var items = new List<OCIItem>();
        try
        {
            items.Add(AddCube());
            items.Add(AddCube());
            items[0].guideObject.changeAmount.pos = new Vector3(-.5f, 1, 0);
            items[1].guideObject.changeAmount.pos = new Vector3(.5f, 1, 0);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var pair = TexturePair(items, CubeResource(items[0]));
            var target = pair[0];
            int key = target.item.objectInfo.dicKey;
            var m = target.material;
            var original = CurrentTexture(target);
            if (!original || original != CurrentTexture(pair[1]))
                throw new InvalidOperationException("Expected a shared original texture");
            var native = m.shader;
            int nativeQueue = m.renderQueue;
            var swap = withSwap ? BindSwapper(target) : null;
            UvState("initial", editor, pair);
            if (withSwap) SwapperState("initial", editor, pair);
            var stages = new List<string> { "existing", "changed", "removed", "repaired", "offset_removed", "final" };
            if (withSwap) stages.InsertRange(2, new[] { "swapped", "restored" });
            foreach (var stage in stages)
            {
                if (stage == "existing") SetUv(editor, target);
                if (stage == "changed") editor.SetMaterialTexture(key, m, "MainTex", Pattern());
                if (stage == "swapped") swap(stage, false);
                if (stage == "restored")
                {
                    // Roll back only shader and queue, without copying the texture or UV transforms.
                    ClearQueueEdits(editor, items);
                    m.shader = native;
                    m.renderQueue = nativeQueue;
                }
                if (stage == "removed") editor.RemoveMaterialTexture(key, m, "MainTex", false);
                if (stage == "repaired")
                {
                    if (!original || target.renderer.sharedMaterials[target.index] != m ||
                        editor.GetMaterialTexture(key, m, "MainTex"))
                        throw new InvalidOperationException("Texture binding changed during UV repair");
                    // Restore only the texture, leaving both pre-existing ME transforms intact.
                    m.SetTexture("_MainTex", original);
                }
                if (stage == "offset_removed") editor.RemoveMaterialTextureOffset(key, m, "MainTex", true);
                if (stage == "final") editor.RemoveMaterialTextureScale(key, m, "MainTex", true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                UvState(stage, editor, pair);
                if (withSwap) SwapperState(stage, editor, pair);
            }
        }
        finally
        {
            try
            {
                if (withSwap) ClearQueueEdits(editor, items);
                ClearUv(editor, items);
            }
            finally { DeleteMaterialCubes(items); }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        var remaining = TextureRecords(editor);
        Write("texture_cleanup", "records", remaining);
        if (remaining.Length != 0) throw new InvalidOperationException("ME UV records survived cleanup");
        if (withSwap) SwapperCleanup(editor);
    }

    IEnumerable<object> TextureRestoreTrial()
    {
        if (File.Exists(Path.Combine(directory, "uv-single-reload")))
        {
            foreach (var step in SubmeshReloadTrial(true)) yield return step;
            yield break;
        }
        if (File.Exists(Path.Combine(directory, "uv-submesh-reload")))
        {
            foreach (var step in SubmeshReloadTrial()) yield return step;
            yield break;
        }
        if (File.Exists(Path.Combine(directory, "uv-submeshes")))
        {
            foreach (var step in SubmeshTrial()) yield return step;
            yield break;
        }
        if (File.Exists(Path.Combine(directory, "uv-slots")))
        {
            foreach (var step in UvSlotsTrial()) yield return step;
            yield break;
        }
        bool withSwap = File.Exists(Path.Combine(directory, "uv-swap"));
        if (withSwap || File.Exists(Path.Combine(directory, "uv-study")))
        {
            foreach (var step in UvTrial(withSwap)) yield return step;
            yield break;
        }
        if (File.Exists(Path.Combine(directory, "swapper-study")))
        {
            foreach (var step in SwapperTrial()) yield return step;
            yield break;
        }
        bool existing = File.Exists(Path.Combine(directory, "queue-existing"));
        if (existing || File.Exists(Path.Combine(directory, "queue-study")))
        {
            foreach (var step in QueueReloadTrial(existing)) yield return step;
            yield break;
        }
        bool uvReload = File.Exists(Path.Combine(directory, "uv-reload"));
        bool donor = File.Exists(Path.Combine(directory, "uv-donor"));
        if (uvReload || donor || File.Exists(Path.Combine(directory, "lighting-me")))
        {
            foreach (var step in TextureReloadTrial(uvReload || donor, donor)) yield return step;
            yield break;
        }
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var items = new List<OCIItem>();
        try
        {
            items.Add(AddCube());
            items.Add(AddCube());
            items[1].guideObject.changeAmount.pos += Vector3.right;
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var slots = items.Select(OwnSlot).ToArray();
            var slot = slots[0];
            var material = slot.material;
            var original = material.GetTexture("_MainTex");
            int key = slot.item.objectInfo.dicKey;
            if (editor.GetMaterialTexture(key, material, "MainTex") || !original)
                throw new InvalidOperationException("Expected an unedited texture");
            try
            {
                foreach (var stage in new[] { "initial", "changed", "removed", "repaired" })
                {
                    if (stage == "changed") editor.SetMaterialTexture(key, material, "MainTex", Pattern());
                    if (stage == "removed") editor.RemoveMaterialTexture(key, material, "MainTex", false);
                    if (stage == "repaired")
                    {
                        if (slot.renderer.sharedMaterials[slot.index] != material || !original ||
                            editor.GetMaterialTexture(key, material, "MainTex"))
                            throw new InvalidOperationException("Texture binding changed during restore");
                        material.SetTexture("_MainTex", original);
                    }
                    for (int i = 0; i < 8; ++i) yield return null;
                    yield return end;
                    Write("texture_restore", "stage", stage,
                        "slots", slots.Select(s => Appearance(editor, s)).ToArray());
                }
            }
            finally
            {
                RemoveAppearance(editor, slot.item);
                if (material && original) material.SetTexture("_MainTex", original);
            }
        }
        finally { DeleteMaterialCubes(items); }
    }
}
