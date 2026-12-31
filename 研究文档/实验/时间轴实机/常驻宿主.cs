using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Reflection;
using BepInEx;
using UnityEngine;

[BepInPlugin("local.kkai.session", "KKAI isolated Studio session", "0.1.0")]
[BepInProcess("CharaStudio")]
[BepInDependency("com.joan6694.illusionplugins.timeline")]
public sealed class StudioSession : BaseUnityPlugin
{
    // One main-thread consumer. Each batch has a fresh probe assembly and each
    // task a fresh object, output folder and cleanup receipt.
    IEnumerator Start()
    {
        var root = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
        var marker = Path.Combine(root, ".kkai-test");
        if (!Environment.GetCommandLineArgs().Contains("--kkai-session") ||
            !File.Exists(marker) || File.ReadAllText(marker) != "KKAI isolated Timeline study")
            yield break;
        Application.runInBackground = true;
        var jobs = Path.Combine(root, "jobs");
        File.WriteAllText(Path.Combine(root, "ready"), System.Diagnostics.Process.GetCurrentProcess().Id.ToString());
        int fps = Application.targetFrameRate;
        int vsync = QualitySettings.vSyncCount;
        while (true)
        {
            var request = Directory.GetFiles(jobs, "*.ready").OrderBy(p => p).FirstOrDefault();
            if (request == null)
            {
                if (File.Exists(Path.Combine(root, "stop"))) break;
                QualitySettings.vSyncCount = 0;
                Application.targetFrameRate = 10;
                yield return new WaitForSeconds(.2f);
                continue;
            }
            QualitySettings.vSyncCount = vsync;
            Application.targetFrameRate = fps;
            var batch = Path.ChangeExtension(request, null);
            File.Move(request, batch + ".running");
            var routine = Batch(batch);
            Exception failure = null;
            while (true)
            {
                try { if (!routine.MoveNext()) break; }
                catch (Exception ex) { failure = ex; break; }
                yield return routine.Current;
            }
            if (failure != null) File.WriteAllText(Path.Combine(batch, "error.txt"), failure.ToString());
            File.Move(batch + ".running", batch + ".done");
        }
        Manager.Scene.Instance.GameEnd(false);
    }

    IEnumerator Batch(string batch)
    {
        var assembly = Assembly.Load(File.ReadAllBytes(Path.Combine(batch, "probe.dll")));
        var probe = assembly.GetType("TimelineProbe", true);
        var run = probe.GetMethod("Run");
        foreach (string task in File.ReadAllLines(Path.Combine(batch, "tasks.txt")))
        {
            if (task != "scene" && task != "material" && task != "body" && task != "rebind")
                throw new InvalidOperationException("Unknown task");
            string folder = Path.Combine(batch, task);
            var job = (IEnumerator)run.Invoke(Activator.CreateInstance(probe), new object[] { folder, task });
            try
            {
                while (job.MoveNext()) yield return job.Current;
            }
            finally { ((IDisposable)job).Dispose(); }
            // The next probe independently checks that the scene really is empty.
            File.WriteAllText(Path.Combine(folder, "done"), "");
        }
    }
}
