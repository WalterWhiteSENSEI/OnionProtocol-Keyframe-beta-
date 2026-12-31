
        private void ConfigureTracked()
        {
            string[] primary = {"cf_j_hips","cf_j_spine01","cf_j_spine02","cf_j_spine03","cf_j_neck","cf_j_head"};
            string[] bilateral = {"cf_j_shoulder","cf_j_arm00","cf_j_forearm01","cf_j_hand","cf_j_thigh00","cf_j_leg01","cf_j_leg03","cf_j_foot"};
            var names = primary.Concat(bilateral.SelectMany(x => new[] {x + "_L", x + "_R"})).ToArray();
            var byName = c.charInfo.objTop.GetComponentsInChildren<Transform>(true)
                .Where(x => names.Contains(x.name)).GroupBy(x => x.name).Where(x => x.Count() == 1).ToDictionary(x => x.Key, x => x.Single());
            var byId = Rows(baseline[0], "bones").Where(x => x["name"] is string && names.Contains((string)x["name"]))
                .GroupBy(x => (string)x["name"]).Where(x => x.Count() == 1).ToDictionary(x => x.Key, x => (string)x.Single()["id"]);
            var found = names.Where(x => byName.ContainsKey(x) && byId.ContainsKey(x)).ToArray();
            tracked = found.Select(x => byName[x]).ToArray();
            trackedIds = found.Select(x => byId[x]).ToArray();
            if (tracked.Length < 19) throw new InvalidOperationException("Fewer than 19 uniquely resolved tracking bones.");
        }

        private static float MatrixDifference(object before, object after)
        {
            var a = ((IEnumerable)before).Cast<IEnumerable>().SelectMany(x => x.Cast<object>()).Select(Convert.ToSingle).ToArray();
            var b = ((IEnumerable)after).Cast<IEnumerable>().SelectMany(x => x.Cast<object>()).Select(Convert.ToSingle).ToArray();
            return a.Zip(b, (x,y) => Mathf.Abs(x-y)).Max();
        }

        private static Type LiveTimeline()
        {
            return AppDomain.CurrentDomain.GetAssemblies().Where(x => x.GetName().Name == "Timeline")
                .Select(x => x.GetType("Timeline.Timeline", false)).SingleOrDefault(x => x != null);
        }

        private static void RequireTimelinePaused()
        {
            var type = LiveTimeline();
            if (type != null && (bool)type.GetProperty("isPlaying").GetValue(null, null))
                throw new InvalidOperationException("Timeline started playing; raw FK replay will not compete with it.");
        }

        private IEnumerable<object> Playback(string ready)
        {
            var rows = File.ReadAllLines(ready, Encoding.UTF8).Select(s => s.Split('\t')).ToArray();
            if (rows.Length < 4 || rows[0].Length != 6 || rows[0][0] != "MOTION1" ||
                rows[0][1] != session || rows[0][2] != "motion_baseline" ||
                rows[0][3] != HexHash(PathFor("snapshots/motion_baseline.json")) ||
                rows[0][4] != character || (rows[0][5] != "linear" && rows[0][5] != "hold"))
                throw new InvalidDataException("Candidate session, baseline hash, identity or interpolation disagrees.");
            bool linear = rows[0][5] == "linear";
            var now = Raw();
            var currentModes = (Dictionary<string, object>)now[2]["kinematic_modes"];
            var pastModes = (Dictionary<string, object>)baseline[2]["kinematic_modes"];
            if (!PureFk() || !currentModes.Keys.All(k => {
                var value = currentModes[k] as bool[];
                return value != null ? value.SequenceEqual((bool[])pastModes[k]) : Equals(currentModes[k], pastModes[k]);
            })) throw new InvalidOperationException("FK or IK mode drift since the offline baseline.");
            var baseBones = Rows(baseline[2], "bones").ToDictionary(x => (string)x["id"]);
            var liveBones = Rows(now[2], "bones").ToDictionary(x => (string)x["id"]);
            var parents = Rows(baseline[0], "bones").ToDictionary(x => (string)x["id"], x => (string)x["parent_id"]);
            var liveParents = Rows(now[0], "bones").ToDictionary(x => (string)x["id"], x => (string)x["parent_id"]);
            var live = Rows(now[2], "controllers").ToDictionary(x => (string)x["id"]);
            var baseCtrl = Rows(baseline[2], "controllers").ToDictionary(x => (string)x["id"]);
            var required = new HashSet<string>(StringComparer.Ordinal);
            var chain = new List<OCIChar.BoneInfo>();
            var initial = new List<Vector3>();
            var ids = new List<string>();
            int cursor = 1;
            for (; cursor < rows.Length && rows[cursor][0] == "CTRL"; cursor++)
            {
                var x = rows[cursor];
                Dictionary<string, object> control, calibrated;
                if (x.Length != 6 || !live.TryGetValue(x[1], out control) || !baseCtrl.TryGetValue(x[1], out calibrated) ||
                    !Equals(control["bone_id"], x[2]) || !Equals(calibrated["bone_id"], x[2]) ||
                    (bool?)control["enabled"] != true || !verified.Contains(x[2]) || ids.Contains(x[1]))
                    throw new InvalidDataException("Candidate controller identity, path or enabled state mismatch.");
                var b = fk[(int)control["studio_guide_key"]];
                var wanted = XYZFields(x,3);
                if (!Gate(b) || Vector3.Distance(wanted, b.guideObject.changeAmount.rot) > 0.0001f ||
                    Vector3.Distance(wanted, fkInputs[b.guideObject]) > 0.0001f)
                    throw new InvalidDataException("Initial FK value or gate no longer matches.");
                for (string node = x[2]; node != null && required.Add(node); node = parents[node])
                    if (!liveParents.ContainsKey(node) || liveParents[node] != parents[node] ||
                        MatrixDifference(baseBones[node]["local_matrix"], liveBones[node]["local_matrix"]) > 0.00002f ||
                        MatrixDifference(baseBones[node]["world_matrix"], liveBones[node]["world_matrix"]) > 0.00002f)
                        throw new InvalidDataException("Live baseline parent or affine matrix drift: " + node);
                chain.Add(b);
                initial.Add(wanted);
                ids.Add(x[1]);
            }
            if (chain.Count < 3) throw new InvalidDataException("Missing channels.");
            var times = new List<float>();
            var sequence = new List<Vector3[]>();
            for (; cursor < rows.Length; cursor++)
            {
                var x = rows[cursor];
                if (x[0] != "KEY" || x.Length != 2 + chain.Count * 3) throw new InvalidDataException("Malformed keyframe.");
                float t = Number(x[1]);
                if (t < 0 || t > 3 || (times.Count > 0 && t <= times.Last())) throw new InvalidDataException("Invalid key time.");
                times.Add(t);
                var values = initial.Select((expected,i) => XYZFields(x,2+i*3)).ToArray();
                if (values.Where((v,i) => !Finite(v) || Mathf.Max(Mathf.Abs(v.x-initial[i].x),Mathf.Abs(v.y-initial[i].y),Mathf.Abs(v.z-initial[i].z)) > 30.0001f).Any())
                    throw new InvalidDataException("Input outside validated envelope.");
                sequence.Add(values);
            }
            if (times.Count < 2 || times[0] != 0) throw new InvalidDataException("Insufficient or nonzero initial key.");
            var previous = initial.ToArray();
            string log = Path.Combine(execution, "feedback.jsonl");
            string run = "v02_raw_fk";
            RequireTimelinePaused();
            SaveFrame(now, run + "_before", false);
            using (var stream = new StreamWriter(log, true, new UTF8Encoding(false)))
            {
                try
                {
                    float start = Time.realtimeSinceStartup;
                    int segment = 0, sequenceNumber = 0;
                    bool done = false;
                    while (!done)
                    {
                        RequireTimelinePaused();
                        float actual = Time.realtimeSinceStartup - start;
                        float time = Mathf.Clamp(actual, 0, times.Last());
                        done = time >= times.Last();
                        while (segment + 1 < times.Count && time >= times[segment + 1]) segment++;
                        var input = (Vector3[])sequence[segment].Clone();
                        if (linear && segment + 1 < times.Count)
                        {
                            float u = (time - times[segment]) / (times[segment + 1] - times[segment]);
                            for (int i = 0; i < input.Length; i++)
                                input[i] = Vector3.LerpUnclamped(input[i], sequence[segment + 1][i], u);
                        }
                        string status = chain.Where((b,i) => !Gate(b) || Vector3.Distance(b.guideObject.changeAmount.rot, previous[i]) > 0.0001f).Any()
                            ? "gate_or_previous_value_drift" : "observed";
                        if (status == "observed")
                        {
                            for (int i = 0; i < chain.Count; i++)
                            {
                                if (Vector3.Distance(input[i], previous[i]) > 0.000001f)
                                    chain[i].guideObject.changeAmount.rot = input[i];
                                previous[i] = chain[i].guideObject.changeAmount.rot;
                            }
                        }
                        yield return new WaitForEndOfFrame();
                        bool key = sequenceNumber == 0 || done;
                        string snapshot = key ? run + "_" + (done ? "last" : "first") : null;
                        if (key) SaveFrame(Raw(), snapshot, false);
                        var pose = tracked.Select((b,i) => M("bone_id", trackedIds[i], "name", b.name,
                            "position", XYZ(b.position), "rotation_xyzw", XYZW(b.rotation))).ToArray();
                        var readback = chain.Select((b,i) => M("id", ids[i], "requested_raw_deg", XYZ(input[i]),
                            "guide_key", b.guideObject.dicKey, "observed_raw_deg", XYZ(b.guideObject.changeAmount.rot),
                            "rotation_error_deg", Quaternion.Angle(Quaternion.Euler(input[i]), b.guideObject.transformTarget.localRotation))).ToArray();
                        var buf = new StringBuilder();
                        KkaiReadOnlyCapture.WriteJson(buf, M("run_id", run, "session", session, "character_id", character,
                            "frame_index", Time.frameCount, "requested_time_s", time, "actual_time_s", actual,
                            "observation_elapsed_s", Time.realtimeSinceStartup - start, "controller_values", readback,
                            "mode", M("fk", c.oiCharInfo.enableFK, "ik", c.oiCharInfo.enableIK, "pure_fk", PureFk()),
                            "measured_bone_world_position_rotation", pose, "root", FullGuide(c.guideObject),
                            "status", status, "reason", status == "observed" ? null : "Frame rejected before guide writes.",
                            "snapshot_reference", key ? "execution/snapshots/" + snapshot + ".json" : null));
                        stream.WriteLine(buf.ToString());
                        stream.Flush();
                        if (status != "observed") throw new InvalidOperationException(status);
                        sequenceNumber++;
                        yield return null;
                    }
                }
                finally
                {
                    if (Owned())
                        for (int i = 0; i < chain.Count; i++) chain[i].guideObject.changeAmount.rot = initial[i];
                }
            }
            foreach (var v in Wait(15)) yield return v;
            yield return new WaitForEndOfFrame();
            SaveFrame(Raw(), run + "_restored", false);
        }
    }
}
