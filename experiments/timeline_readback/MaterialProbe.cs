using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Editor = KK_Plugins.MaterialEditor.SceneController;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    sealed class Slot
    {
        public OCIItem item;
        public Renderer renderer;
        public int index;
        public Material material;

        public object Read(Editor editor, string property)
        {
            int key = item.objectInfo.dicKey;
            var current = renderer.sharedMaterials[index];
            string shaderKey = "_" + property;
            return Record("key", key, "path", PathOf(renderer.transform, item.objectItem.transform),
                "renderer", renderer.GetInstanceID(), "index", index, "material", current.name,
                "instance", current.GetInstanceID(), "shader", current.shader.name,
                "value", current.HasProperty(shaderKey) ? (float?)current.GetFloat(shaderKey) : null,
                "override", editor.GetMaterialFloatPropertyValue(key, current, property),
                "original", editor.GetMaterialFloatPropertyValueOriginal(key, current, property));
        }
    }

    static IEnumerable<Slot> Slots(OCIItem item)
    {
        foreach (var renderer in item.objectItem.GetComponentsInChildren<Renderer>(true))
        {
            var materials = renderer.materials;
            for (int i = 0; i < materials.Length; ++i)
                if (materials[i] && materials[i].shader)
                    yield return new Slot { item = item, renderer = renderer, index = i, material = materials[i] };
        }
    }

    IEnumerable<object> MaterialTrial()
    {
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        if (!editor) throw new InvalidOperationException("Studio ME controller missing");
        var cubes = new List<OCIItem>();
        try
        {
            cubes.Add(AddCube());
            cubes.Add(AddCube());
            cubes[1].guideObject.changeAmount.pos += Vector3.right;
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            var slots = cubes.SelectMany(Slots).ToArray();
            var candidates = new[] { "Glossiness", "Metallic", "Cutoff", "SpecularPower",
                "RimPower", "OutlineWidth", "Shininess", "Smoothness", "RimIntensity", "Alpha" };
            Write("material_inventory", "controller", editor.GetInstanceID(), "slots",
                slots.Select(s => Record("key", s.item.objectInfo.dicKey, "material", s.material.name,
                "shader", s.material.shader.name, "instance", s.material.GetInstanceID(),
                "properties", candidates.Where(p => s.material.HasProperty("_" + p)).ToArray())).ToArray());
            var choice = (from s in slots where s.item == cubes[0]
                          from p in candidates where s.material.HasProperty("_" + p)
                          select new { slot = s, property = p }).First();
            var material = choice.slot.material;
            var property = choice.property;
            var key = cubes[0].objectInfo.dicKey;
            if (editor.GetMaterialFloatPropertyValue(key, material, property).HasValue ||
                slots.Any(s => s.item == cubes[1] && s.material == material))
                throw new InvalidOperationException("Expected independent, unedited materials");
            var value = material.GetFloat("_" + property);
            var requested = value > .5f ? value - .125f : value + .125f;
            Action<string> sample = stage => Write("material_sample", "stage", stage, "key", key,
                "target", material.GetInstanceID(), "property", property, "requested", requested,
                "slots", slots.Select(s => s.Read(editor, property)).ToArray());
            sample("before");
            try
            {
                editor.SetMaterialFloatProperty(key, material, property, requested, true);
                for (int i = 0; i < 8; ++i) yield return null;
                yield return end;
                sample("changed");
            }
            finally { editor.RemoveMaterialFloatProperty(key, material, property, true); }
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            sample("restored");
        }
        finally
        {
            foreach (var cube in cubes)
                if (cube.treeNodeObject && App.Instance.dicObjectCtrl.ContainsValue(cube))
                    App.DeleteNode(cube.treeNodeObject);
        }
    }
}
