using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEngine;

public sealed partial class TimelineProbe
{
    // Exchange only numbers with the external solver. The game process yields
    // between frames, and never starts an executable or loads its native code.
    IEnumerable<object> NativePlan(List<BulkMotion> result)
    {
        var pose = ContactPose(actor);
        string input = Path.Combine(directory, "pose.txt");
        string answer = Path.Combine(directory, "solution.txt");
        var format = CultureInfo.InvariantCulture;
        File.WriteAllLines(input + ".partial", pose.Select(p => string.Join(" ", new[] {
            p.x.ToString("R", format), p.y.ToString("R", format), p.z.ToString("R", format) })).ToArray());
        File.Move(input + ".partial", input);
        float timeout = Time.realtimeSinceStartup + 30f;
        while (!File.Exists(answer))
        {
            if (Time.realtimeSinceStartup > timeout || Cancelled())
                throw new InvalidOperationException("Native solver did not return a motion");
            yield return null;
        }
        var names = new HashSet<string>();
        foreach (var line in File.ReadAllLines(answer))
        {
            var cols = line.Split(' ');
            if (cols.Length != 127 || !names.Add(cols[0])) throw new FormatException("Bad solver reply");
            var motion = new BulkMotion("native", cols[0]);
            for (int i = 0; i < 13; i++) motion.IK(i, new Vector3[5]);
            var values = cols.Skip(1).Select(s => float.Parse(s, format)).ToArray();
            if (values.Any(x => float.IsNaN(x) || float.IsInfinity(x))) throw new FormatException("Non-finite solver reply");
            for (int k = 0; k < 3; ++k)
            {
                if (values[k * 42 + 2] > .00001f) throw new InvalidOperationException("Foot out of reach");
                for (int i = 0; i < 13; i++)
                {
                    int offset = k * 42 + 3 + i * 3;
                    motion.Main[i][k + 1] = new Vector3(values[offset], values[offset+1], values[offset+2]);
                }
            }
            result.Add(motion);
        }
        if (result.Count == 0) throw new FormatException("No native clips");
    }
}
