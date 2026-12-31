using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Studio;
using UnityEngine;
using App = Studio.Studio;
using Clock = Timeline.Timeline;
using ViewData = Studio.CameraControl.CameraData;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    // Keep the same native measurements as the earlier single-frame hierarchy trial.
    void PersistenceState(string stage)
    {
        var app = App.Instance;
        SceneState("scene_" + stage);
        Write("persistence_state", "stage", stage, "selected", app.treeNodeCtrl.selectNodes.Length,
              "map", app.sceneInfo.map, "saved_view", SceneView(app.sceneInfo.cameraSaveData),
              "light_count", (int)typeof(SceneInfo).GetField("lightCount", Private).GetValue(app.sceneInfo),
              "clock", Clock.playbackTime, "duration", Clock.duration, "playing", Clock.isPlaying);
    }

    void PersistencePair(string stage)
    {
        var item = sceneCube.itemInfo;
        var lamp = sceneSpot.lightInfo;
        var info = Studio.Info.Instance;
        var cubeAsset = info.dicItemLoadInfo[item.group][item.category][item.no];
        var spotAsset = info.dicLightLoadInfo[lamp.no];
        Write("persistence_pair", "stage", stage,
              "cube_instance", sceneCube.objectItem.GetInstanceID(),
              "spot_instance", sceneSpot.objectLight.GetInstanceID(),
              "cube_asset", new[] { cubeAsset.bundlePath, cubeAsset.fileName },
              "cube_id", new[] { item.group, item.category, item.no },
              "spot_asset", new[] { spotAsset.bundlePath, spotAsset.fileName }, "spot_id", lamp.no,
              "draw_target", lamp.drawTarget, "child_keys", item.child.Select(c => c.dicKey).ToArray(),
              "guide_parent", sceneSpot.guideObject.parent == sceneCube.childRoot,
              "parent_matches", ReferenceEquals(sceneSpot.parentInfo, sceneCube),
              "tracks", registry.Count, "playing", Clock.isPlaying);
        ScenePair(stage);
        SceneLight(stage);
    }

    void CardReceipt(string stage, string path)
    {
        var bytes = File.ReadAllBytes(path);
        if (!bytes.Take(8).SequenceEqual(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 }))
            throw new IOException("Studio did not write a PNG scene");
        using (var hash = SHA256.Create())
            Write("persistence_card", "stage", stage, "name", Path.GetFileName(path), "bytes", bytes.Length,
                  "sha256", BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant());
    }

    void DeletePersistencePair()
    {
        var app = App.Instance;
        if (app.treeNodeCtrl.selectNodes.Length > 0)
            app.treeNodeCtrl.SelectSingle(null, true);
        foreach (var obj in new ObjectCtrlInfo[] { sceneSpot, sceneCube })
            if (obj != null && obj.treeNodeObject && app.dicObjectCtrl.ContainsValue(obj))
                App.DeleteNode(obj.treeNodeObject);
    }

    IEnumerable<object> ScenePersistenceTrial()
    {
        var app = App.Instance;
        var card = Path.Combine(directory, "挂接与灯光.png");
        if (File.Exists(card) || app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0 ||
            registry.Count != 0 || Clock.isPlaying || app.treeNodeCtrl.selectNodes.Length != 0)
            throw new InvalidOperationException("Expected an empty Studio and a fresh scene job directory");

        var spot = Studio.Info.Instance.dicLightLoadInfo.Single(p =>
            p.Value.bundlePath == "studio/00.unity3d" && p.Value.fileName == "p_stneo_Spotlight");
        var previousSave = app.sceneInfo.cameraSaveData;
        var previousSlots = (ViewData[])app.sceneInfo.cameraData.Clone();
        savedView = app.cameraCtrl.Export();
        PersistenceState("before");
        try
        {
            sceneCube = AddCube();
            sceneSpot = AddObjectLight.Add(spot.Key);
            if (sceneSpot == null || !sceneSpot.light || sceneSpot.light.type != LightType.Spot ||
                !sceneCube.guideObject.enableScale)
                throw new InvalidOperationException("Missing scalable cube or native spotlight");

            app.treeNodeCtrl.SetParent(sceneSpot.treeNodeObject, sceneCube.treeNodeObject);
            if (!ReferenceEquals(sceneSpot.parentInfo, sceneCube))
                throw new InvalidOperationException("Failed to attach the spotlight");
            var parent = sceneCube.guideObject.changeAmount;
            parent.pos = new Vector3(.24f, 1.17f, -.135f);
            parent.rot = new Vector3(9, 28, 3);
            parent.scale = Vector3.one * 1.25f;
            var child = sceneSpot.guideObject.changeAmount;
            child.pos = new Vector3(.35f, .6f, -.4f);
            child.rot = new Vector3(17, 23, 11);
            sceneSpot.SetColor(new Color(.375f, .625f, .875f, 1));
            sceneSpot.SetIntensity(1.375f, true);
            sceneSpot.SetRange(12.5f, true);
            sceneSpot.SetSpotAngle(41, true);
            sceneSpot.SetShadow(false, true);
            sceneSpot.SetEnable(false, true);

            for (int i = 0; i < 10; ++i) yield return null;
            yield return end;
            PersistencePair("prepared");

            // Studio.SaveScene performs these two preparations, then chooses a
            // UserData filename. Send the same native writer to this job's folder.
            foreach (var obj in app.dicObjectCtrl.Values) obj.OnSavePreprocessing();
            app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
            if (!app.sceneInfo.Save(card)) throw new IOException("Native scene save failed");
            CardReceipt("saved", card);
            var originalCube = sceneCube;
            var originalSpot = sceneSpot;
            DeletePersistencePair();
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            PersistenceState("cleared");
            if (app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0 ||
                originalCube.objectItem || originalSpot.objectLight || registry.Count != 0)
                throw new InvalidOperationException("Original scene objects still present before reload");

            // Even an interrupted LoadScene can create some new objects.
            bool loaded;
            try { loaded = app.LoadScene(card); }
            finally
            {
                sceneCube = app.dicObjectCtrl.Values.OfType<OCIItem>().FirstOrDefault();
                sceneSpot = app.dicObjectCtrl.Values.OfType<OCILight>().FirstOrDefault();
            }
            if (!loaded || sceneCube == null || sceneSpot == null || app.dicObjectCtrl.Count != 2 ||
                ReferenceEquals(originalCube, sceneCube) || ReferenceEquals(originalSpot, sceneSpot))
                throw new InvalidOperationException("Expected a recreated item and spotlight");
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
                .GetField("_interpolables", Private).GetValue(clock);
            CardReceipt("loaded", card);
            PersistencePair("loaded");

            // Verify the new child responds to the new parent after deserialization.
            sceneCube.guideObject.changeAmount.pos += new Vector3(.075f, -.035f, .055f);
            for (int i = 0; i < 6; ++i) yield return null;
            yield return end;
            PersistencePair("follow");
        }
        finally
        {
            app.sceneInfo.cameraSaveData = previousSave;
            app.sceneInfo.cameraData = previousSlots;
            if (app.treeNodeCtrl.selectNodes.Length > 0) app.treeNodeCtrl.SelectSingle(null, true);
            RestoreSceneTrial();
            RestoreTrack();
        }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
        PersistenceState("restore");
    }
}
