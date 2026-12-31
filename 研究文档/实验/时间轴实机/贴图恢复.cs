using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;
using Editor = KK_Plugins.MaterialEditor.SceneController;

public sealed partial class TimelineProbe
{
    IEnumerable<object> TextureRestoreTrial()
    {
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
