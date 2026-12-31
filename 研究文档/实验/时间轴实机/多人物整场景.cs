using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Xml;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;
using App = Studio.Studio;
using Editor = KK_Plugins.MaterialEditor.SceneController;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    OCIItem outer;

    static GuideObject BodyGuide(OCIChar person, string name)
    {
        var bone = person.listBones.Single(b => b != null && b.guideObject && b.guideObject.transformTarget &&
            b.guideObject.transformTarget.name == name);
        if (!bone.active || !bone.guideObject.enableRot || (bone.boneGroup & OIBoneInfo.BoneGroup.Body) == 0 ||
            !person.oiCharInfo.enableFK || !person.fkCtrl.enabled || person.finalIK.enabled || person.oiCharInfo.enableIK ||
            !FKCtrl.parts.Where((part, i) => person.oiCharInfo.activeFK[i])
                .SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }))
            throw new InvalidOperationException("Expected a body-only FK guide");
        return bone.guideObject;
    }

    void MixedState(string stage)
    {
        Write("mixed", "stage", stage, "clock", Clock.playbackTime, "playing", Clock.isPlaying,
            "actors", new[] { actor, peer }.Select(p => Record("key", p.objectInfo.dicKey,
                "instance", p.charInfo.GetInstanceID(), "height", p.charInfo.GetShapeBodyValue(HeightIndex),
                "root", Vec(p.guideObject.transformTarget.position),
                "joints", Limbs.Take(3).Select(n => {
                    var g = BodyGuide(p, n);
                    return Record("guide", g.dicKey, "path", PathOf(g.transformTarget, p.guideObject.transformTarget),
                        "input", Vec(g.changeAmount.rot), "world", TransformValue(g.transformTarget));
                }).ToArray())).ToArray(),
            "tracks", registry.Values.OrderBy(t => t.oci.objectInfo.dicKey).ThenBy(t => t.GetHashCode())
                .Select(t => Record("actor", t.oci.objectInfo.dicKey, "guide", ((GuideObject)t.parameter).dicKey,
                    "hash", t.GetHashCode(), "model", t.id, "enabled", t.enabled, "keys", Keys(t))).ToArray());
    }

    // Only the local, pre-recorded shoulder/elbow XML is used. Resolve every
    // destination before the first timeline mutation, including the peer.
    string MixedImport(string test, bool includePeer, bool missing, bool cancel)
    {
        if (Clock.isPlaying || Selected() != actor || registry.Count != owned.Count)
            throw new InvalidOperationException("Changed timeline or selection");
        var doc = new XmlDocument { XmlResolver = null };
        doc.Load(Path.Combine(directory, "arm-single.xml"));
        var nodes = doc.DocumentElement.ChildNodes.Cast<XmlElement>().ToArray();
        if (nodes.Length != 2) throw new IOException("Expected two tracks");
        if (missing) nodes[1].SetAttribute("guideObjectPath", nodes[1].GetAttribute("guideObjectPath") + "/absent");
        var model = RotationModel();
        var candidates = new Dictionary<int, GuideObject>();
        foreach (var person in includePeer ? new[] { actor, peer } : new[] { actor })
        foreach (var node in nodes)
        {
            var root = person.guideObject.transformTarget;
            string path = node.GetAttribute("guideObjectPath");
            var matches = Limbs.Take(2).Select(n => BodyGuide(person, n))
                .Where(g => PathOf(g.transformTarget, root) == path).ToArray();
            if (matches.Length != 1 || root.Find(path) != matches[0].transformTarget)
            {
                Write("reject", "test", test, "actor", person.objectInfo.dicKey, "path", path);
                return "missing_path";
            }
            var target = matches[0];
            if (node.Name != "interpolable" || node.GetAttribute("id") != model.id ||
                node.GetAttribute("owner") != model.owner || node.GetAttribute("enabled") != "true" ||
                node.ChildNodes.Count != 33 || !ReferenceEquals(model.readParameterFromXml(person, node), target))
                throw new IOException("Invalid source binding");
            int hash = new Timeline.Interpolable(person, target, model).GetHashCode();
            if (registry.ContainsKey(hash) || candidates.ContainsKey(hash))
            {
                Write("reject", "test", test, "actor", person.objectInfo.dicKey, "guide", target.dicKey, "hash", hash);
                return "occupied";
            }
            candidates.Add(hash, target);
        }
        if (includePeer) throw new InvalidOperationException("Expected a peer conflict");
        var previous = registry.ToDictionary(p => p.Key, p => p.Value);
        var inputs = candidates.Values.ToDictionary(g => g, g => g.changeAmount.rot);
        var file = Path.Combine(directory, "one-track.xml");
        bool committed = false;
        try
        {
            foreach (var node in nodes)
            {
                var single = (XmlDocument)doc.CloneNode(false);
                var root = (XmlElement)single.ImportNode(doc.DocumentElement, false);
                single.AppendChild(root);
                root.AppendChild(single.ImportNode(node, true));
                single.Save(file);
                typeof(Clock).GetMethod("LoadSingle", Private).Invoke(clock, new object[] { file });
                if (cancel)
                {
                    MixedState("interrupted");
                    return "cancelled";
                }
            }
            if (registry.Count != previous.Count + candidates.Count ||
                candidates.Any(p => registry[p.Key].oci != actor || registry[p.Key].keyframes.Count != 33 ||
                    !ReferenceEquals(registry[p.Key].parameter, p.Value)))
                throw new InvalidOperationException("Partial or misbound import");
            owned.AddRange(candidates.Keys.Select(k => registry[k]));
            committed = true;
            return "committed";
        }
        finally
        {
            if (!committed)
            {
                foreach (int id in registry.Keys.Except(previous.Keys).ToArray())
                    typeof(Clock).GetMethod("RemoveInterpolable", Private).Invoke(clock, new object[] { registry[id] });
                foreach (var pair in inputs) pair.Key.changeAmount.rot = pair.Value;
            }
            if (previous.Any(p => !ReferenceEquals(registry[p.Key], p.Value)))
                throw new InvalidOperationException("Existing track replaced");
        }
    }

    static byte[] Pattern()
    {
        var tex = new Texture2D(16, 16, TextureFormat.RGBA32, false);
        try
        {
            for (int x = 0; x < 16; ++x)
            for (int y = 0; y < 16; ++y)
                tex.SetPixel(x, y, x < 8 ? Color.green : Color.blue);
            tex.Apply();
            return tex.EncodeToPNG();
        }
        finally { UnityEngine.Object.Destroy(tex); }
    }

    static object TextureSample(Texture texture)
    {
        if (!texture) return null;
        var old = RenderTexture.active;
        var rt = RenderTexture.GetTemporary(16, 16, 0, RenderTextureFormat.ARGB32);
        var copy = new Texture2D(16, 16, TextureFormat.RGBA32, false);
        try
        {
            Graphics.Blit(texture, rt);
            RenderTexture.active = rt;
            copy.ReadPixels(new Rect(0, 0, 16, 16), 0, 0, false);
            return Record("id", texture.GetInstanceID(), "size", new[] { texture.width, texture.height },
                "left", SceneColor(copy.GetPixel(3, 8)), "right", SceneColor(copy.GetPixel(12, 8)));
        }
        finally
        {
            RenderTexture.active = old;
            RenderTexture.ReleaseTemporary(rt);
            UnityEngine.Object.Destroy(copy);
        }
    }

    static object Appearance(Editor editor, Slot slot)
    {
        var m = slot.renderer.sharedMaterials[slot.index];
        int key = slot.item.objectInfo.dicKey;
        var color = editor.GetMaterialColorPropertyValue(key, m, "Color");
        return Record("key", key, "slot", slot.index, "name", m.name, "instance", m.GetInstanceID(),
            "shader", m.shader.name, "color", SceneColor(m.GetColor("_Color")),
            "override", color.HasValue ? SceneColor(color.Value) : null,
            "texture", TextureSample(m.GetTexture("_MainTex")),
            "me_texture", TextureSample(editor.GetMaterialTexture(key, m, "MainTex")));
    }

    // A Studio tree child also appears under the parent's renderer hierarchy.
    // Match the item's own renderers only.
    static Slot OwnSlot(OCIItem item)
    {
        var children = App.Instance.dicObjectCtrl.Values.OfType<OCIItem>()
            .Where(c => c.parentInfo == item).Select(c => c.objectItem.transform).ToArray();
        return Slots(item).Single(s => !children.Any(t => s.renderer.transform.IsChildOf(t)));
    }

    void JointState(string stage, Editor editor)
    {
        MixedState(stage);
        ScenePair(stage);
        SceneLight(stage);
        Write("joint", "stage", stage, "outer", SceneTransform(outer),
            "outer_child", Matrix(outer.childRoot.localToWorldMatrix),
            "camera", SceneView(App.Instance.cameraCtrl.Export()), "camera_id", Camera.main.GetInstanceID(),
            "materials", new[] { outer, sceneCube }.Select(c => Appearance(editor, OwnSlot(c))).ToArray());
    }

    static void RemoveAppearance(Editor editor, OCIItem item)
    {
        if (!editor || item == null || !item.objectItem) return;
        int key = item.objectInfo.dicKey;
        var mat = OwnSlot(item).material;
        if (editor.GetMaterialColorPropertyValue(key, mat, "Color").HasValue)
            editor.RemoveMaterialColorProperty(key, mat, "Color", true);
        if (editor.GetMaterialTexture(key, mat, "MainTex"))
            editor.RemoveMaterialTexture(key, mat, "MainTex", false);
    }

    // Duplicate a material slot only on the disposable renderer, then put its
    // real slot array back before writing a native scene card.
    void SlotControl(Editor editor)
    {
        var s = OwnSlot(outer);
        var original = s.renderer.sharedMaterials;
        var copy = new Material(s.material) { name = s.material.name };
        try
        {
            s.renderer.sharedMaterials = new[] { s.material, copy };
            var slots = Slots(outer).Where(x => x.renderer == s.renderer).ToArray();
            int key = outer.objectInfo.dicKey;
            foreach (var stage in new[] { "before", "changed", "removed" })
            {
                if (stage == "changed")
                    editor.SetMaterialColorProperty(key, slots[0].material, "Color", new Color(.25f, .75f, .5f, 1), true);
                if (stage == "removed") editor.RemoveMaterialColorProperty(key, slots[0].material, "Color", true);
                Write("slot_control", "stage", stage, "slots", slots.Select(x => Appearance(editor, x)).ToArray());
            }
        }
        finally
        {
            s.renderer.sharedMaterials = original;
            UnityEngine.Object.Destroy(copy);
        }
    }

    void ClearJoint(Editor editor)
    {
        var app = App.Instance;
        if (Clock.isPlaying) Clock.Stop();
        // The fixture starts empty. Only its tracks and newly created roots are owned.
        foreach (var track in registry.Values)
            if (!owned.Contains(track)) owned.Add(track);
        RestoreTrack();
        haveShoulder = false;
        elbow = null;
        RemoveAppearance(editor, outer);
        if (app.treeNodeCtrl.selectNodes.Length > 0) app.treeNodeCtrl.SelectSingle(null, true);
        foreach (var obj in app.dicObjectCtrl.Values.Where(p => p.parentInfo == null).ToArray())
            App.DeleteNode(obj.treeNodeObject);
        actor = peer = null;
        sceneCube = outer = null;
        sceneSpot = null;
    }

    IEnumerable<object> JointTrial()
    {
        var app = App.Instance;
        var editor = UnityEngine.Object.FindObjectOfType<Editor>();
        if (!editor || registry.Count != 0 || app.dicObjectCtrl.Count != 1)
            throw new InvalidOperationException("Unexpected scene setup");
        var view = app.cameraCtrl.Export();
        var saved = app.sceneInfo.cameraSaveData;
        var slots = (ViewData[])app.sceneInfo.cameraData.Clone();
        var card = Path.Combine(directory, "联合场景.png");
        try
        {
            var first = actor;
            peer = first;
            actor = AddObjectFemale.Add(Path.Combine(directory, "UserData/chara/female/kkai_probe.png"));
            var second = actor;
            app.treeNodeCtrl.SelectSingle(second.treeNodeObject, true);
            for (int i = 0; i < 45; ++i) yield return null;
            actor.guideObject.changeAmount.pos = new Vector3(1.25f, 0, .15f);
            SetHeight(.73f);
            EnableBody();
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            SwitchActor(second, first);
            GuideObjectManager.Instance.selectObject = elbow;
            for (int i = 0; i < 4; ++i) yield return null;
            var existing = Register(elbow);
            typeof(Clock).GetMethod("AddKeyframe", Private).Invoke(clock, new object[] { existing, 0f });
            app.treeNodeCtrl.SelectSingle(first.treeNodeObject, true);
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            SwitchActor(first, second);
            GuideObjectManager.Instance.selectObject = shoulder;
            for (int i = 0; i < 4; ++i) yield return null;
            yield return end;
            MixedState("before");
            foreach (var test in new[] { "missing_path", "occupied", "cancelled", "committed" })
            {
                var result = MixedImport(test, test == "occupied", test == "missing_path", test == "cancelled");
                if (result != test || !ReferenceEquals(registry[existing.GetHashCode()], existing))
                    throw new InvalidOperationException("Unexpected transaction outcome " + result);
                for (int i = 0; i < 5; ++i) yield return null;
                yield return end;
                MixedState(result);
            }
            app.treeNodeCtrl.SelectSingle(null, true);
            Duration.SetValue(clock, 1.25f);
            outer = AddCube();
            sceneCube = AddCube();
            sceneSpot = AddSpot();
            app.treeNodeCtrl.SetParent(sceneCube.treeNodeObject, outer.treeNodeObject);
            app.treeNodeCtrl.SetParent(sceneSpot.treeNodeObject, sceneCube.treeNodeObject);
            outer.guideObject.changeAmount.pos = new Vector3(-.8f, 1.1f, -.3f);
            outer.guideObject.changeAmount.rot = new Vector3(7, 19, 3);
            outer.guideObject.changeAmount.scale = new Vector3(1.25f, .8f, 1.1f);
            sceneCube.guideObject.changeAmount.pos = new Vector3(.45f, .3f, -.4f);
            sceneCube.guideObject.changeAmount.rot = new Vector3(7, 17, 13);
            sceneSpot.guideObject.changeAmount.pos = new Vector3(.12f, .35f, -.25f);
            sceneSpot.SetIntensity(1.375f, true);
            sceneSpot.SetSpotAngle(41, true);
            for (int i = 0; i < 10; ++i) yield return null;
            yield return end;
            var slot = OwnSlot(outer);
            Write("shader", "name", slot.material.shader.name, "properties",
                new[] { "_Color", "_Color2", "_MainTex", "_ColorMask", "_DetailMask" }
                    .Where(slot.material.HasProperty).ToArray());
            if (!slot.material.HasProperty("_Color") || !slot.material.HasProperty("_MainTex"))
                throw new InvalidOperationException("Missing material properties");
            SlotControl(editor);
            JointState("original", editor);
            editor.SetMaterialColorProperty(outer.objectInfo.dicKey, slot.material, "Color",
                new Color(.375f, .625f, .875f, 1), true);
            editor.SetMaterialTexture(outer.objectInfo.dicKey, slot.material, "MainTex", Pattern());
            for (int i = 0; i < 15; ++i) yield return null;
            yield return end;
            JointState("prepared", editor);
            foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
            app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
            if (File.Exists(card) || !app.sceneInfo.Save(card)) throw new IOException("Scene save failed");
            CardReceipt("saved", card);
            ClearJoint(editor);
            for (int i = 0; i < 10; ++i) yield return null;
            yield return end;
            PersistenceState("cleared");
            if (app.dicObjectCtrl.Count != 0 || registry.Count != 0 || first.charInfo || second.charInfo)
                throw new InvalidOperationException("Original scene survived cleanup");
            if (!app.LoadScene(card)) throw new IOException("Scene reload failed");
            for (int i = 0; i < 90; ++i) yield return null;
            yield return end;
            registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
                .GetField("_interpolables", Private).GetValue(clock);
            if (Clock.isPlaying) Clock.Stop();
            var objects = app.dicObjectCtrl.Values;
            var people = objects.OfType<OCIChar>().OrderBy(p => p.guideObject.transformTarget.position.x).ToArray();
            if (people.Length != 2 || objects.Count != 5 || registry.Count != 3)
                throw new IOException("Unexpected object or track count on reload");
            actor = people[0];
            peer = people[1];
            outer = objects.OfType<OCIItem>().Single(c => c.parentInfo == null);
            sceneCube = objects.OfType<OCIItem>().Single(c => c.parentInfo == outer);
            sceneSpot = objects.OfType<OCILight>().Single(c => c.parentInfo == sceneCube);
            editor = UnityEngine.Object.FindObjectOfType<Editor>();
            CardReceipt("loaded", card);
            JointState("loaded", editor);
            outer.guideObject.changeAmount.pos += new Vector3(.075f, -.035f, .055f);
            Clock.Seek(.5f);
            for (int i = 0; i < 8; ++i) yield return null;
            yield return end;
            JointState("midpoint", editor);
            Clock.Seek(0);
            for (int i = 0; i < 4; ++i) yield return null;
            yield return end;
            Clock.Play();
            var limit = Time.realtimeSinceStartup + 6;
            do
            {
                yield return null;
                yield return end;
                if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                    throw new TimeoutException("Mixed playback failed to advance");
                Write("joint_play", "clock", Clock.playbackTime, "tracks", registry.Count,
                    "guides", new[] { actor, peer }.SelectMany(p => Limbs.Take(2)
                        .Select(n => Quat(Quaternion.Euler(BodyGuide(p, n).changeAmount.rot)))).ToArray(),
                    "wrists", new[] { actor, peer }.Select(p => Vec(BodyGuide(p, Limbs[2]).transformTarget.position)).ToArray());
            } while (Clock.playbackTime < 1);
            Clock.Stop();
            RemoveAppearance(editor, outer);
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            JointState("removed", editor);
        }
        finally
        {
            try { ClearJoint(editor); }
            finally
            {
                app.sceneInfo.cameraSaveData = saved;
                app.sceneInfo.cameraData = slots;
                app.cameraCtrl.Import(view);
            }
        }
        for (int i = 0; i < 10; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
    }
}
