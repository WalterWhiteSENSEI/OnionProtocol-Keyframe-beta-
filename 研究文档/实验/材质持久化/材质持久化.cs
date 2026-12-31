using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Clock = Timeline.Timeline;
using Editor = KK_Plugins.MaterialEditor.SceneController;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    const string Cutoff = "Cutoff";

    // Inspect the controller's float overrides separately from the renderer.
    static object[] FloatRecords(Editor editor)
    {
        var field = typeof(Editor).GetField("MaterialFloatPropertyList", Private);
        if (field == null) throw new MissingFieldException("SceneController.MaterialFloatPropertyList");
        var records = (List<Editor.MaterialFloatProperty>)field.GetValue(editor);
        return records.Select(r => (object)Record("key", r.ID, "material", r.MaterialName,
            "property", r.Property, "value", r.Value, "original", r.ValueOriginal)).ToArray();
    }

    void MaterialEmpty(string stage, Editor editor)
    {
        PersistenceState(stage);
        Write("me_empty", "stage", stage, "controller", editor.GetInstanceID(), "records", FloatRecords(editor));
    }

    void MaterialSnapshot(string stage, Editor editor, Slot[] slots, float requested)
    {
        Write("me_pair", "stage", stage, "controller", editor.GetInstanceID(),
              "property", Cutoff, "requested", requested, "records", FloatRecords(editor),
              "roots", App.Instance.sceneInfo.dicObject.Keys.OrderBy(k => k).ToArray(),
              "objects", slots.Select(s => {
                  var item = s.item.itemInfo;
                  return Record("key", item.dicKey, "instance", s.item.objectItem.GetInstanceID(),
                      "resource", new[] { item.group, item.category, item.no },
                      "position", Vec(s.item.guideObject.transformTarget.position),
                      "slot", s.Read(editor, Cutoff));
              }).ToArray());
    }

    static void DeleteMaterialCubes(List<OCIItem> cubes)
    {
        var app = App.Instance;
        if (app.treeNodeCtrl.selectNodes.Length > 0) app.treeNodeCtrl.SelectSingle(null, true);
        foreach (var cube in cubes)
            if (cube.treeNodeObject && app.dicObjectCtrl.ContainsValue(cube))
                App.DeleteNode(cube.treeNodeObject);
        cubes.Clear();
    }

    static Slot[] CutoffPair(IEnumerable<OCIItem> cubes)
    {
        // Use spatial roles across reload even if the object keys are reassigned.
        return cubes.OrderBy(c => c.guideObject.transformTarget.position.x)
            .Select(c => Slots(c).Single(s => s.material.HasProperty("_Cutoff"))).ToArray();
    }

    static void RemoveCutoff(Editor editor, Slot[] pair)
    {
        foreach (var slot in pair)
        {
            var material = slot.renderer.sharedMaterials[slot.index];
            int key = slot.item.objectInfo.dicKey;
            if (editor.GetMaterialFloatPropertyValue(key, material, Cutoff).HasValue)
                editor.RemoveMaterialFloatProperty(key, material, Cutoff, true);
        }
    }

    IEnumerable<object> MaterialPersistenceTrial()
    {
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        var card = Path.Combine(directory, "材质对照.png");
        if (!editor || File.Exists(card) || app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0 ||
            registry.Count != 0 || Clock.isPlaying || app.treeNodeCtrl.selectNodes.Length != 0 ||
            FloatRecords(editor).Length != 0)
            throw new InvalidOperationException("Expected empty Studio, ME records and a fresh material job");
        var view = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var cameras = (ViewData[])app.sceneInfo.cameraData.Clone();
        var cubes = new List<OCIItem>();
        MaterialEmpty("before", editor);
        try
        {
            cubes.Add(AddCube());
            cubes.Add(AddCube());
            cubes[0].guideObject.changeAmount.pos = new Vector3(-.5f, 1, 0);
            cubes[1].guideObject.changeAmount.pos = new Vector3(.5f, 1, 0);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var original = cubes.ToArray();
            var initial = CutoffPair(cubes);
            if (initial[0].material == initial[1].material)
                throw new InvalidOperationException("Both cubes share the same initial material");
            float baseline = initial[0].material.GetFloat("_Cutoff");
            float requested = baseline > .5f ? baseline - .125f : baseline + .125f;
            MaterialSnapshot("before", editor, initial, requested);
            editor.SetMaterialFloatProperty(initial[0].item.objectInfo.dicKey, initial[0].material,
                                            Cutoff, requested, true);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            MaterialSnapshot("changed", editor, initial, requested);
            foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
            app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
            if (!app.sceneInfo.Save(card)) throw new IOException("Native material card save failed");
            CardReceipt("saved", card);

            // Eliminate a surviving in-memory edit as an explanation of a positive reload.
            RemoveCutoff(editor, initial);
            DeleteMaterialCubes(cubes);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            MaterialEmpty("cleared", editor);
            if (app.dicObjectCtrl.Count != 0 || original.Any(c => c.objectItem) || FloatRecords(editor).Length != 0)
                throw new InvalidOperationException("Original objects or ME records still present");

            bool loaded;
            try { loaded = app.LoadScene(card); }
            finally { cubes.AddRange(app.dicObjectCtrl.Values.OfType<OCIItem>()); }
            if (!loaded || cubes.Count != 2 || app.dicObjectCtrl.Count != 2 ||
                cubes.Any(c => original.Any(old => ReferenceEquals(old, c))))
                throw new InvalidOperationException("Expected two newly loaded cubes");
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
                .GetField("_interpolables", Private).GetValue(clock);
            editor = UnityEngine.Object.FindObjectOfType<Editor>();
            var reloaded = CutoffPair(cubes);
            CardReceipt("loaded", card);
            MaterialSnapshot("loaded", editor, reloaded, requested);
            RemoveCutoff(editor, reloaded);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            MaterialSnapshot("removed", editor, reloaded, requested);
        }
        finally
        {
            try
            {
                if (editor && cubes.Count > 0)
                    RemoveCutoff(editor, cubes.SelectMany(Slots).ToArray());
            }
            finally
            {
                DeleteMaterialCubes(cubes);
                app.sceneInfo.cameraSaveData = saved;
                app.sceneInfo.cameraData = cameras;
                app.cameraCtrl.Import(view);
                RestoreTrack();
            }
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        MaterialEmpty("restore", editor);
    }
}
