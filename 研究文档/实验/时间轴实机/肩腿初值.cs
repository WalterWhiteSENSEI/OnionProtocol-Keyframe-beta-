using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;
using App = Studio.Studio;
using static KkaiReadOnlyCapture;

public sealed partial class TimelineProbe
{
    string protectedStudy;
    bool RaisedShoulders => protectedStudy != null &&
        (protectedStudy.Contains("-raisedleft-") || protectedStudy.Contains("-raisedright-"));
    int PlaybackWrist => protectedStudy != null && protectedStudy.Contains("-raisedright-") ? 2 : 5;
    Timeline.Interpolable protectedTrack, originalTrack;
    int BaseTracks { get { return protectedTrack == null ? 0 : 1; } }

    static void SetGuidePosition(GuideObject guide, Vector3 point)
    {
        var basis = guide.parent && guide.nonconnect ? guide.parent : guide.transformTarget.parent;
        guide.changeAmount.pos = basis ? basis.InverseTransformPoint(point) : point;
    }

    void SampleElbow(OCIChar.IKInfo forearm, float height, int offset, float retract, string stage,
                     int wait, Vector3 requested, Vector3 wristGoal, int? angle = null, float? scale = null)
    {
        var hint = forearm.guideObject;
        var hand = leftHand.guideObject;
        Write("elbow_sample", "height", height, "offset", offset, "retract", retract, "stage", stage,
            "angle_deg", angle, "scale", scale, "wait", wait, "requested_pos", Vec(requested),
            "wrist_goal", Vec(wristGoal), "raw_pos", Vec(hint.changeAmount.pos), "raw_wrist", Vec(hand.changeAmount.pos),
            "key", hint.dicKey, "bone", forearm.boneObject.name, "wrist_key", hand.dicKey,
            "guide", TransformValue(hint.transformTarget), "solver", TransformValue(forearm.targetObject),
            "effector", TransformValue(forearm.boneObject), "left_shoulder", Vec(leftUpper.boneObject.position),
            "left_wrist", Vec(leftHand.boneObject.position), "left_wrist_target", Vec(leftHand.targetObject.position),
            "left_wrist_guide", Vec(hand.transformTarget.position));
    }

    IEnumerable<object> ElbowStudy(float height, int offset, OCIChar.IKInfo[] targets)
    {
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
        for (int i = 0; i < actor.oiCharInfo.activeIK.Length; ++i) actor.oiCharInfo.activeIK[i] = true;
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
        for (int i = 0; i < 40; ++i) yield return null;
        yield return end;
        Write("ik_mode", "active", actor.oiCharInfo.activeIK, "ik", actor.oiCharInfo.enableIK,
            "solver", actor.finalIK.enabled, "fk", actor.oiCharInfo.enableFK);
        leftUpper = targets.Single(t => t.boneObject.name == Limbs[3]);
        var forearm = targets.Single(t => t.boneObject.name == Limbs[4]);
        leftHand = targets.Single(t => t.boneObject.name == Limbs[5]);
        var hand = leftHand.guideObject;
        var hint = forearm.guideObject;
        if (!actor.oiCharInfo.enableIK || !actor.finalIK.enabled || actor.oiCharInfo.enableFK ||
            !hand.enablePos || !hint.enablePos || forearm.boneObject.parent != leftUpper.boneObject ||
            leftHand.boneObject.parent != forearm.boneObject)
            throw new InvalidOperationException("Left arm IK chain unavailable");
        var handInput = hand.changeAmount.pos;
        var hintInput = hint.changeAmount.pos;
        var initialWrist = hand.transformTarget.position;
        var initialHint = hint.transformTarget.position;
        foreach (float retract in new[] { .02f, .06f })
        {
            SampleElbow(forearm, height, offset, retract, "before", 0, initialHint, initialWrist);
            var goal = initialWrist + (leftUpper.boneObject.position - initialWrist).normalized * retract;
            try
            {
                SetGuidePosition(hand, goal);
                for (int i = 0; i < 45; ++i) yield return null;
                yield return end;
                SampleElbow(forearm, height, offset, retract, "base", 45, initialHint, goal);

                // Freeze the measured two-sphere intersection before varying the hint.
                var s = leftUpper.boneObject.position;
                var e = forearm.boneObject.position;
                var w = leftHand.boneObject.position;
                float upper = Vector3.Distance(s, e);
                float lower = Vector3.Distance(e, w);
                float span = Vector3.Distance(s, w);
                if (span <= 0) throw new InvalidOperationException("Coincident shoulder and wrist");
                var axis = (w - s) / span;
                float along = (span * span + upper * upper - lower * lower) / (2 * span);
                var center = s + along * axis;
                float radius = Vector3.Distance(e, center);
                var u = (Vector3.down - Vector3.Dot(Vector3.down, axis) * axis).normalized;
                var v = Vector3.Cross(axis, u);
                if (u == Vector3.zero || radius <= 0) throw new InvalidOperationException("Degenerate elbow circle");
                Write("elbow_circle", "height", height, "offset", offset, "retract", retract,
                    "initial_wrist", Vec(initialWrist), "goal", Vec(goal), "shoulder", Vec(s), "elbow", Vec(e),
                    "wrist", Vec(w), "upper", upper, "lower", lower, "axis", Vec(axis),
                    "center", Vec(center), "radius", radius, "u", Vec(u), "v", Vec(v));

                // Four directions on the circle, then vary radius alone along u.
                foreach (float scale in new[] { 1f, .5f, 1.5f })
                foreach (int angle in scale == 1 ? new[] { 0, 90, 180, 270 } : new[] { 0 })
                {
                    float radians = angle * Mathf.Deg2Rad;
                    var point = center + radius * scale * (Mathf.Cos(radians) * u + Mathf.Sin(radians) * v);
                    SetGuidePosition(hint, point);
                    for (int wait = 1; wait <= 90; ++wait)
                    {
                        yield return null;
                        if (wait != 1 && wait != 15 && wait != 45 && wait != 90) continue;
                        yield return end;
                        SampleElbow(forearm, height, offset, retract, "sample", wait, point, goal, angle, scale);
                    }
                }
            }
            finally
            {
                hint.changeAmount.pos = hintInput;
                hand.changeAmount.pos = handInput;
            }
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            SampleElbow(forearm, height, offset, retract, "restore", 45, initialHint, initialWrist);
        }
    }

    bool playBones;
    bool shoulderStudy;
    bool bendStudy;
    bool obliqueStudy;
    bool guardStudy;
    bool boundaryStudy;
    bool skipHandoff;
    Transform[] supportBones;

    // Use invariant decimal labels so archived policies are independent of the game locale.
    static readonly string[] ObliquePolicies = { "oblique_0", "oblique_0.25", "oblique_0.75",
                                                  "oblique_30", "oblique_-30", "oblique_135" };

    static IEnumerable<string> BoundaryPolicies(int bend)
    {
        if (bend == 0) return new[] { "oblique_0" };
        if (bend == 1) return new[] { "oblique_0.35", "oblique_0.49", "oblique_0.5",
                                      "oblique_0.51", "oblique_0.56", "oblique_135" };
        return new[] { "oblique_0.35", "oblique_0.41", "oblique_0.415",
                       "oblique_0.42", "oblique_0.47", "oblique_-30" };
    }

    static Vector3 ForearmDelta(string policy, int bend)
    {
        if (policy == "left_y") return Vector3.up * bend;
        if (policy == "right_y") return Vector3.down * bend;
        if (!policy.StartsWith("oblique_", StringComparison.Ordinal)) return Vector3.forward * bend;
        float angle = float.Parse(policy.Substring(8), System.Globalization.CultureInfo.InvariantCulture) * Mathf.Deg2Rad;
        return new Vector3(0, Mathf.Cos(angle), Mathf.Sin(angle)) * bend;
    }

    static string BendInput(OCIChar.IKInfo[] arms, int index)
    {
        var elbow = arms[index + 1].boneObject;
        var hand = arms[index + 2].boneObject;
        var values = Vec(elbow.localPosition).Concat(Vec(hand.localPosition)).Concat(Quat(elbow.localRotation));
        return (index == 0 ? "R " : "L ") + string.Join(" ", values.Select(v =>
            v.ToString("R", System.Globalization.CultureInfo.InvariantCulture)).ToArray());
    }

    IEnumerable<object> PredictBeforeIK(OCIChar.IKInfo[] arms, string mode, int bend, string policy)
    {
        BonePose(mode, bend, "preview", 15, arms);
        int frame = Time.frameCount;
        string token = session + "-" + frame;
        string right = BendInput(arms, 0);
        string left = BendInput(arms, 3);
        string sending = Path.Combine(directory, "bend.sending");
        string reply = Path.Combine(directory, "bend.reply");
        File.WriteAllText(sending, token + "\n" + right + "\n" + left, System.Text.Encoding.ASCII);
        File.Move(sending, Path.Combine(directory, "bend.request"));
        float limit = Time.realtimeSinceStartup + 8;
        do
        {
            yield return null;
            yield return end;
            if (Time.realtimeSinceStartup > limit) throw new TimeoutException("Bend predictor timeout");
        } while (!File.Exists(reply));
        var lines = File.ReadAllLines(reply, System.Text.Encoding.ASCII);
        File.Delete(reply);
        if (lines.Length != 3 || lines[0] != token || right != BendInput(arms, 0) || left != BendInput(arms, 3) ||
            !actor.oiCharInfo.enableFK || actor.oiCharInfo.enableIK || Clock.isPlaying ||
            Clock.playbackTime != startTime || registry.Count != BaseTracks)
            throw new InvalidOperationException("Stale FK prediction");
        bool unknown = false;
        double peak = 0;
        foreach (string line in lines.Skip(1))
        {
            var fields = line.Split(' ');
            if (fields.Length == 2 && fields[0] == "UNKNOWN")
            {
                unknown = true;
                continue;
            }
            if (fields.Length != 5 || fields[0] != "TWIST") throw new IOException("Invalid twist reply");
            foreach (string value in fields.Skip(1).Take(2))
            {
                double angle = Math.Abs(double.Parse(value, System.Globalization.CultureInfo.InvariantCulture));
                if (!(angle <= 180)) throw new IOException("Invalid twist angle");
                peak = Math.Max(peak, angle);
            }
        }
        // Preserve the measured 0.5 degree IK check in the uncertainty band.
        skipHandoff = unknown || peak > .53;
        Write("bend_prediction", "token", token, "policy", policy, "mode", mode, "bend", bend,
            "reply", lines.Skip(1).ToArray(), "skip", skipHandoff, "elapsed", Time.frameCount - frame);
    }

    static OIBoneInfo.BoneGroup ActiveGroups(string policy)
    {
        var arms = OIBoneInfo.BoneGroup.RightArm | OIBoneInfo.BoneGroup.LeftArm;
        var legs = OIBoneInfo.BoneGroup.RightLeg | OIBoneInfo.BoneGroup.LeftLeg;
        if (policy.StartsWith("oblique_", StringComparison.Ordinal) ||
            policy.StartsWith("auto_", StringComparison.Ordinal)) return arms | legs;
        switch (policy)
        {
            case "arms": return arms;
            case "arms_body": return arms | OIBoneInfo.BoneGroup.Body;
            case "both_z":
            case "left_y":
            case "right_y":
            case "asymmetric":
            case "edge":
            case "edge_left":
            case "fine":
            case "fine_left":
            case "hint_left":
            case "reverse":
            case "retry":
            case "arms_legs": return arms | legs;
            default: return arms | legs | OIBoneInfo.BoneGroup.Body;
        }
    }


    void BonePose(string mode, int bend, string stage, int wait, OCIChar.IKInfo[] arms)
    {
        var root = actor.guideObject.transformTarget;
        var joints = arms.Select(t => {
            var bone = t.boneObject;
            var fk = Bone(bone.name).guideObject;
            var ik = t.guideObject;
            if (bone != fk.transformTarget) throw new InvalidOperationException("FK and IK bind different bones");
            var parent = bone.parent;
            return Record("bone", bone.name, "instance", bone.GetInstanceID(), "path", PathOf(bone, root),
                "local_pos", Vec(bone.localPosition), "local_q", Quat(bone.localRotation), "world", TransformValue(bone),
                "parent", playBones && (t == arms[0] || t == arms[3]) ?
                    Record("path", PathOf(parent, root), "instance", parent.GetInstanceID(),
                           "matrix", Matrix(parent.localToWorldMatrix), "world", TransformValue(parent)) : null,
                "fk_key", fk.dicKey, "input", Vec(fk.changeAmount.rot), "ik_key", ik.dicKey,
                "raw_pos", Vec(ik.changeAmount.pos), "raw_rot", Vec(ik.changeAmount.rot),
                "guide", TransformValue(ik.transformTarget), "solver", TransformValue(t.targetObject));
        }).ToArray();
        Write("bone_pose", "mode", mode, "bend", bend, "stage", stage, "wait", wait,
            "clock", Clock.playbackTime, "playing", Clock.isPlaying,
            "duration", Clock.duration, "tracks", registry.Count,
            "fov", App.Instance.cameraCtrl.fieldOfView,
            "actor", actor.objectInfo.dicKey, "height", actor.charInfo.GetShapeBodyValue(HeightIndex),
            "fk", actor.oiCharInfo.enableFK, "fk_component", actor.fkCtrl.enabled,
            "ik", actor.oiCharInfo.enableIK, "solver", actor.finalIK.enabled,
            "active_fk", FKCtrl.parts.Where((p, i) => actor.oiCharInfo.activeFK[i]).Select(p => (int)p).ToArray(),
            "active_ik", actor.oiCharInfo.activeIK, "joints", joints,
            "support", shoulderStudy ? supportBones.Select(b => Record("bone", b.name,
                "instance", b.GetInstanceID(), "world", TransformValue(b))).ToArray() : null);
    }

    static float[] ArmErrors(OCIChar.IKInfo[] arms, Vector3[] fk, int start)
    {
        var shoulder = arms[start].boneObject.position;
        var elbow = arms[start + 1];
        var hand = arms[start + 2];
        return new[] {
            Mathf.Abs(Vector3.Distance(shoulder, elbow.boneObject.position) - Vector3.Distance(fk[start], fk[start + 1])),
            Mathf.Abs(Vector3.Distance(elbow.boneObject.position, hand.boneObject.position) - Vector3.Distance(fk[start + 1], fk[start + 2])),
            Vector3.Distance(elbow.targetObject.position, elbow.boneObject.position),
            Vector3.Distance(hand.targetObject.position, hand.boneObject.position),
            RotationError(hand.targetObject.rotation, hand.boneObject.rotation)
        };
    }

    static bool ArmReady(float[] errors)
    {
        return errors.Take(4).All(v => v <= .002f) && errors[4] <= .5f;
    }

    static float RotationError(Quaternion reference, Quaternion actual)
    {
        var delta = Quaternion.Inverse(reference) * actual;
        float sine = new Vector3(delta.x, delta.y, delta.z).magnitude;
        return 2f * Mathf.Rad2Deg * Mathf.Atan2(sine, Mathf.Abs(delta.w));
    }

    // Measure the signed twist in world space only after the arm lengths have settled.
    void CorrectElbow(OCIChar.IKInfo[] arms, Vector3[] fk, Quaternion[] reference,
                      int index, string mode, string policy, int wait)
    {
        var axis = (fk[index + 2] - fk[index]).normalized;
        var delta = reference[index] * Quaternion.Inverse(arms[index].boneObject.rotation);
        float projected = Vector3.Dot(axis, new Vector3(delta.x, delta.y, delta.z));
        float twist = 2 * Mathf.Rad2Deg * Mathf.Atan2(projected * Mathf.Sign(delta.w), Mathf.Abs(delta.w));
        float degrees = Mathf.Sign(twist) * Mathf.Clamp(Mathf.Abs(twist) - .4f, 0, .2f);
        if (axis == Vector3.zero || degrees == 0) return;
        var goal = fk[index] + Quaternion.AngleAxis(degrees, axis) * (fk[index + 1] - fk[index]);
        var guide = arms[index + 1].guideObject;
        bool dropped = policy == "auto_drop_left" || (index == 3 && policy == "auto_pair_drop_left") ||
                       (index == 0 && policy == "auto_pair_drop_right");
        if (!dropped) SetGuidePosition(guide, goal);
        Write("auto_hint", "mode", mode, "policy", policy, "wait", wait, "index", index,
              "axis", Vec(axis), "twist", twist, "degrees", degrees, "goal", Vec(goal),
              "key", guide.dicKey, "input", Vec(guide.changeAmount.pos), "dropped", dropped);
    }

    IEnumerable<object> BonePlay(string mode, int bend, string policy, OCIChar.IKInfo[] arms,
                                 Vector3[] fk, Quaternion[] orientations)
    {
        var hand = arms[PlaybackWrist].guideObject;
        var initialRot = hand.changeAmount.rot;
        var shoulders = new[] { 0, 3 };
        var initialPos = shoulders.Select(i => arms[i].guideObject.changeAmount.pos).ToArray();
        bool corrected = false;
        var previous = GuideObjectManager.Instance.selectObject;
        if (!hand.enableRot || registry.Count != BaseTracks || Clock.isPlaying || Clock.playbackTime != startTime)
            throw new InvalidOperationException("Unexpected wrist or Timeline state");
        try
        {
            GuideObjectManager.Instance.selectObject = hand;
            var track = Register(hand);
            if (protectedTrack == null) Duration.SetValue(clock, 8f);
            var add = typeof(Clock).GetMethod("AddKeyframe", Private);
            add.Invoke(clock, new object[] { track, 0f });
            add.Invoke(clock, new object[] { track, .5f });
            var linear = AnimationCurve.Linear(0, 0, 1, 1);
            track.keyframes[0f].curve = linear;
            track.keyframes[.5f] = new Timeline.Keyframe(Quaternion.Euler(initialRot + Vector3.forward * 6), track, linear);
            Write("bone_track", "mode", mode, "bend", bend, "policy", policy, "guide", hand.dicKey,
                "hash", track.GetHashCode(), "keys", Keys(track), "clock", Clock.playbackTime, "playing", Clock.isPlaying);
            int delay = 0;
            bool passed = policy == "direct";
            while (!passed && delay < 15)
            {
                yield return null;
                yield return end;
                ++delay;
                if (Clock.isPlaying || Clock.playbackTime != startTime)
                    throw new InvalidOperationException("Timeline advanced during pose handoff");
                BonePose(mode, bend, "preplay", delay, arms);
                var right = ArmErrors(arms, fk, 0);
                var left = ArmErrors(arms, fk, 3);
                passed = ArmReady(left) && ArmReady(right);
                if (shoulderStudy)
                {
                    bool atShoulders = shoulders.All(i => Vector3.Distance(fk[i], arms[i].boneObject.position) <= .002f);
                    if (policy == "feedback" && passed && !atShoulders && !corrected && delay < 15)
                    {
                        foreach (var i in shoulders)
                        {
                            var guide = arms[i].guideObject;
                            if (!guide.enablePos) throw new InvalidOperationException("Inactive shoulder guide");
                            var error = fk[i] - arms[i].boneObject.position;
                            var goal = guide.transformTarget.position + Vector3.ClampMagnitude(error, .004f);
                            SetGuidePosition(guide, goal);
                            Write("shoulder_adjust", "bone", arms[i].boneObject.name, "goal", Vec(goal),
                                "error", Vec(error), "key", guide.dicKey, "input", Vec(guide.changeAmount.pos));
                        }
                        corrected = true;
                    }
                    passed = passed && atShoulders;
                }
                bool positionReady = passed;
                float[] angles = null;
                if (bendStudy)
                {
                    angles = arms.Select((a, i) => RotationError(orientations[i], a.boneObject.rotation)).ToArray();
                    passed = passed && angles.All(angle => angle <= .5f);
                }
                Write("bone_precheck", "mode", mode, "bend", bend, "wait", delay,
                    "left", left, "right", right, "angles", angles, "passed", passed);
                if (!passed && positionReady && !corrected && delay < 15 &&
                    policy.StartsWith("auto_", StringComparison.Ordinal) && angles.Max() <= .7f)
                {
                    foreach (int index in shoulders)
                        if (Mathf.Max(angles[index], angles[index + 1]) > .5f)
                            CorrectElbow(arms, fk, orientations, index, mode, policy, delay);
                    corrected = true;
                }
            }
            Write("bone_launch", "mode", mode, "bend", bend, "policy", policy, "delay", delay,
                "timeout", !passed, "clock", Clock.playbackTime, "playing", Clock.isPlaying);
            if (!passed) yield break;
            Clock.Play();
            int played = 0;
            float limit = Time.realtimeSinceStartup + 10;
            do
            {
                yield return null;
                yield return end;
                if (!Clock.isPlaying || Time.realtimeSinceStartup > limit || !track.enabled ||
                    registry.Count != BaseTracks + 1 || registry[track.GetHashCode()] != track || !ReferenceEquals(track.parameter, hand))
                    throw new InvalidOperationException("Wrist playback stalled or lost track");
                BonePose(mode, bend, "play", ++played, arms);
            } while (played < 15 || Clock.playbackTime < .5f);
        }
        finally
        {
            if (Clock.isPlaying) Clock.Stop();
            // Restore only the selected IK wrist and the trial's temporary track.
            RestoreTimeline(protectedTrack);
            hand.changeAmount.rot = initialRot;
            if (policy == "feedback")
                for (int i = 0; i < shoulders.Length; ++i)
                    arms[shoulders[i]].guideObject.changeAmount.pos = initialPos[i];
            GuideObjectManager.Instance.selectObject = previous;
            Write("bone_stop", "mode", mode, "bend", bend, "policy", policy, "tracks", registry.Count,
                "clock", Clock.playbackTime, "duration", Clock.duration, "playing", Clock.isPlaying,
                "hand", Vec(hand.changeAmount.rot), "selection", GuideObjectManager.Instance.selectObject == previous);
        }
    }

    IEnumerable<object> BoneWait(string mode, int bend, OCIChar.IKInfo[] arms, Vector3[] fk, bool dense, bool ready)
    {
        int? first = null;
        var rebounds = new List<int>();
        for (int wait = 1; wait <= 90; ++wait)
        {
            yield return null;
            if (ready && (Clock.isPlaying || Clock.playbackTime != startTime))
                throw new InvalidOperationException("Timeline advanced during pose handoff");
            if (!(dense && wait <= 15) && wait != 1 && wait != 15 && wait != 45 && wait != 90) continue;
            yield return end;
            BonePose(mode, bend, "ik", wait, arms);
            if (!ready) continue;
            var right = ArmErrors(arms, fk, 0);
            var left = ArmErrors(arms, fk, 3);
            bool passed = ArmReady(left) && ArmReady(right);
            if (passed && !first.HasValue && wait <= 15) first = wait;
            if (!passed && first.HasValue) rebounds.Add(wait);
            Write("bone_gate", "mode", mode, "bend", bend, "wait", wait,
                "left", left, "right", right, "passed", passed, "first_wait", first,
                "clock", Clock.playbackTime, "playing", Clock.isPlaying);
        }
        if (ready)
            Write("bone_ready", "mode", mode, "bend", bend, "first_wait", first,
                "timeout", !first.HasValue, "rebounds", rebounds.ToArray(),
                "passed", first.HasValue && rebounds.Count == 0,
                "clock", Clock.playbackTime, "playing", Clock.isPlaying);
    }

    IEnumerable<object> SwitchAndPlay(string mode, int bend, string policy,
                                      OCIChar.IKInfo[] targets, OCIChar.IKInfo[] arms, bool dense, bool ready)
    {
        BonePose(mode, bend, "fk", 15, arms);
        var fk = ready ? arms.Select(t => t.boneObject.position).ToArray() : null;
        var orientations = bendStudy ? arms.Select(t => t.boneObject.rotation).ToArray() : null;
        foreach (var target in targets) target.CopyBone();
        if (policy == "hint_left")
        {
            // Rotate the elbow hint about the shoulder-wrist axis, leaving the FK request intact.
            const float degrees = .1f;
            var axis = (fk[5] - fk[3]).normalized;
            var goal = fk[3] + Quaternion.AngleAxis(degrees, axis) * (fk[4] - fk[3]);
            var guide = arms[4].guideObject;
            SetGuidePosition(guide, goal);
            Write("elbow_hint", "mode", mode, "axis", Vec(axis), "degrees", degrees,
                "goal", Vec(goal), "key", guide.dicKey, "input", Vec(guide.changeAmount.pos));
        }
        BonePose(mode, bend, "copy", 0, arms);
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
        var groups = ActiveGroups(policy);
        for (int i = 0; i < actor.oiCharInfo.activeIK.Length; ++i)
            actor.oiCharInfo.activeIK[i] = ((int)groups & (1 << i)) != 0;
        actor.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
        var trial = playBones ? BonePlay(mode, bend, policy, arms, fk, orientations) : BoneWait(mode, bend, arms, fk, dense, ready);
        foreach (var step in trial) yield return step;
        EnableBody();
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        BonePose(mode, bend, "return", 30, arms);
    }

    IEnumerable<object> BoneHandoff(string mode, OCIChar.IKInfo[] targets, OCIChar.IKInfo[] arms, bool dense, bool ready)
    {
        var upper = Bone(Limbs[3]);
        var forearm = Bone(Limbs[4]);
        var startUpper = upper.guideObject.changeAmount.rot;
        var startForearm = forearm.guideObject.changeAmount.rot;
        var rightUpper = Bone(Limbs[0]);
        var rightForearm = Bone(Limbs[1]);
        var startRightUpper = rightUpper.guideObject.changeAmount.rot;
        var startRightForearm = rightForearm.guideObject.changeAmount.rot;
        try
        {
            var policies = playBones ? new[] { "direct", "gated" } : new[] { "paused" };
            if (shoulderStudy) policies = new[] { "full", "arms", "arms_body", "arms_legs", "feedback" };
            if (bendStudy) policies = new[] { "both_z", "left_y", "right_y" };
            if (obliqueStudy) policies = ObliquePolicies;
            var bends = obliqueStudy ? new[] { 0, 1, 18, 60 } : new[] { 2, 36 };
            if (boundaryStudy) bends = new[] { 0, 1, 60 };
            foreach (int bend in bends)
            foreach (string policy in boundaryStudy ? BoundaryPolicies(bend) : (bend == 0 ? policies.Take(1) : policies))
            {
                if (!upper.active || !forearm.active || !upper.guideObject.enableRot || !forearm.guideObject.enableRot)
                    throw new InvalidOperationException("Left arm FK disabled");
                var delta = ForearmDelta(policy, bend);
                if (bendStudy)
                {
                    if (!rightUpper.active || !rightForearm.active || !rightUpper.guideObject.enableRot ||
                        !rightForearm.guideObject.enableRot) throw new InvalidOperationException("Right arm FK disabled");
                    rightUpper.guideObject.changeAmount.rot = startRightUpper + delta * .5f;
                    rightForearm.guideObject.changeAmount.rot = startRightForearm - delta;
                }
                upper.guideObject.changeAmount.rot = startUpper - delta * .5f;
                forearm.guideObject.changeAmount.rot = startForearm + delta;
                for (int i = 0; i < 15; ++i) yield return null;
                yield return end;
                if (guardStudy)
                {
                    foreach (var step in PredictBeforeIK(arms, mode, bend, policy)) yield return step;
                    if (skipHandoff)
                    {
                        BonePose(mode, bend, "skip", 15, arms);
                        continue;
                    }
                }
                foreach (var step in SwitchAndPlay(mode, bend, policy, targets, arms, dense, ready))
                    yield return step;
            }
        }
        finally
        {
            EnableBody();
            upper.guideObject.changeAmount.rot = startUpper;
            forearm.guideObject.changeAmount.rot = startForearm;
            if (bendStudy)
            {
                rightUpper.guideObject.changeAmount.rot = startRightUpper;
                rightForearm.guideObject.changeAmount.rot = startRightForearm;
            }
        }
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
    }

    void CheckCameraTrack(string mode, string stage)
    {
        var track = protectedTrack;
        if (track == null) return;
        Timeline.Interpolable current;
        bool same = registry.TryGetValue(track.GetHashCode(), out current) && ReferenceEquals(track, current);
        Write("protected_track", "mode", mode, "stage", stage, "owner", track.owner, "model", track.id,
            "hash", track.GetHashCode(), "global", track.oci == null, "enabled", track.enabled,
            "same", same, "reused", ReferenceEquals(originalTrack, track), "tracks", registry.Count,
            "fov", App.Instance.cameraCtrl.fieldOfView,
            "keys", track.keyframes.Select(p => Record("t", p.Key, "value", (float)p.Value.value,
                "curve", p.Value.curve.keys.Select(k => new[] { k.time, k.value, k.inTangent, k.outTangent }).ToArray())).ToArray());
        if (!same || registry.Count != 1 || !track.enabled || track.id != "cameraFOV" || track.oci != null)
            throw new IOException("Existing camera track changed");
    }

    void ProtectedLength(string mode, Transform joint, bool apply)
    {
        var controller = actor.charInfo.GetComponents<MonoBehaviour>().SingleOrDefault(c =>
            c && c.GetType().FullName == "KKABMX.Core.BoneController");
        string scale = protectedStudy.Split('-')[1];
        float ratio = scale == "short" ? .9f : scale == "long" ? 1.1f : 1f;
        if ((scale == "plain") == (controller != null)) throw new IOException("Unexpected ABMX profile");
        float? readback = null;
        bool bound = false;
        if (controller)
        {
            var type = controller.GetType();
            var location = type.Assembly.GetType("KKABMX.Core.BoneLocation", true);
            var args = new object[] { joint.name, Enum.Parse(location, "BodyTop") };
            var get = type.GetMethod("GetModifier", new[] { typeof(string), location });
            var modifier = get.Invoke(controller, args);
            if (apply)
            {
                if (modifier != null) throw new IOException("Upper arm already has a modifier");
                modifier = type.GetMethod("GetOrAddModifier", new[] { typeof(string), location }).Invoke(controller, args);
            }
            if (modifier != null)
            {
                var dataType = modifier.GetType();
                bound = (Transform)dataType.GetProperty("BoneTransform").GetValue(modifier, null) == joint;
                var slots = (Array)dataType.GetProperty("CoordinateModifiers").GetValue(modifier, null);
                if (!bound || slots.Length != 1 || !(bool)dataType.GetMethod("CanApplyLength").Invoke(modifier, null))
                    throw new IOException("ABMX binding failed");
                var data = slots.GetValue(0);
                var length = data.GetType().GetField("LengthModifier");
                if (apply)
                {
                    if ((float)length.GetValue(data) != 1f) throw new IOException("Non-neutral length");
                    length.SetValue(data, ratio);
                }
                readback = (float)length.GetValue(data);
            }
        }
        if (apply) return;
        Write("protected_length", "mode", mode, "bone", joint.name, "instance", joint.GetInstanceID(),
            "controller", controller ? (int?)controller.GetInstanceID() : null, "requested", ratio,
            "readback", readback, "bound", bound, "actual", Vec(joint.localPosition));
        if (controller && readback != ratio) throw new IOException("Unexpected arm length after " + mode);
    }

    IEnumerable<object> ReloadPoseTrial()
    {
        var app = App.Instance;
        bool protect = protectedStudy != null;
        string path = Path.Combine(directory, protect ? "骨长与原轨.png" : "非对称起姿.png");
        if (protect)
        {
            cameraFov = app.cameraCtrl.fieldOfView;
            cameraTarget = app.cameraCtrl.targetPos;
            haveCamera = true;
            protectedTrack = originalTrack = AddPairCameraTrack("cameraFOV");
            protectedTrack.keyframes[.5f] = new Timeline.Keyframe(cameraFov + 5f, protectedTrack,
                AnimationCurve.EaseInOut(0, 0, 1, 1));
        }
        foreach (var step in TestAsymmetricPose("original")) yield return step;
        if (app.dicObjectCtrl.Count != 1 || registry.Count != BaseTracks || Clock.isPlaying)
            throw new InvalidOperationException("Unexpected scene before saving FK pose");
        actor.OnSavePreprocessing();
        app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
        if (File.Exists(path) || !app.sceneInfo.Save(path)) throw new IOException("Pose card save failed");
        CardReceipt("saved", path);

        if (protect) RestoreTimeline();
        var original = actor;
        haveShoulder = false;
        app.treeNodeCtrl.SelectSingle(null, true);
        App.DeleteNode(actor.treeNodeObject);
        actor = null;
        for (int i = 0; i < 10; ++i) yield return null;
        yield return end;
        Write("reload_clear", "objects", app.dicObjectCtrl.Count, "tracks", registry.Count,
              "destroyed", !original.charInfo, "selected", app.treeNodeCtrl.selectNodes.Length);
        if (original.charInfo || app.dicObjectCtrl.Count != 0 || app.sceneInfo.dicObject.Count != 0 ||
            app.treeNodeCtrl.selectNodes.Length != 0 || registry.Count != 0)
            throw new InvalidOperationException("Previous pose survived cleanup");
        if (!app.LoadScene(path)) throw new IOException("Pose card reload failed");
        for (int i = 0; i < 90; ++i) yield return null;
        yield return end;
        actor = app.dicObjectCtrl.Values.OfType<OCIChar>().Single();
        registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
            .GetField("_interpolables", Private).GetValue(clock);
        if (protect)
        {
            protectedTrack = registry.Values.Single();
            owned.Add(protectedTrack);
        }
        if (app.dicObjectCtrl.Count != 1 || ReferenceEquals(original, actor) ||
            Clock.isPlaying || registry.Count != BaseTracks || Clock.playbackTime != startTime)
            throw new InvalidOperationException("Unexpected pose scene after reload");
        CardReceipt("loaded", path);
        app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
        // Check the card's FK state before making any edits to the recreated actor.
        BindArm();
        foreach (var step in TestAsymmetricPose("reloaded")) yield return step;
    }

    static float TrialAngle(string policy)
    {
        switch (policy)
        {
            case "fine":
            case "fine_left":
            case "auto_pass": return .47f;
            case "auto_neg_left": return -.52f;
            case "auto_pos": return .55f;
            case "auto_neg": return -.49f;
            case "auto_outer_left": return -.535f;
            case "auto_outer": return -.50f;
            default: return .5f;
        }
    }

    static Vector2 PairAngles(string policy)
    {
        switch (policy)
        {
            case "auto_only_rp": return new Vector2(.55f, -.52f);
            case "auto_only_rn": return new Vector2(-.50f, -.52f);
            case "auto_only_lp": return new Vector2(.47f, .50f);
            case "auto_only_ln": return new Vector2(.47f, -.535f);
            case "auto_pair_pass": return new Vector2(.47f, -.52f);
            case "auto_pair_pn": return new Vector2(.55f, -.535f);
            case "auto_pair_np": return new Vector2(-.50f, .50f);
            case "auto_pair_nn":
            case "auto_pair_drop_right":
            case "auto_pair_retry_nn": return new Vector2(-.50f, -.535f);
            case "auto_pair_pp":
            case "auto_pair_drop_left":
            case "auto_pair_retry": return new Vector2(.55f, .50f);
            default: throw new ArgumentException(policy);
        }
    }

    static Vector3 HingeDelta(float degrees)
    {
        float radians = degrees * Mathf.Deg2Rad;
        return new Vector3(0, Mathf.Cos(radians), Mathf.Sin(radians));
    }

    IEnumerable<object> TestAsymmetricPose(string mode)
    {
        var targets = actor.listIKTarget.Where(t => t != null && t.boneObject && t.guideObject).ToArray();
        var arms = Limbs.Take(6).Select(name => targets.Single(t => t.boneObject.name == name)).ToArray();
        supportBones = targets.Except(arms).Select(t => t.boneObject).ToArray();
        var fk = arms.Select(t => Bone(t.boneObject.name).guideObject.changeAmount).ToArray();
        bool protect = protectedStudy != null;
        float leftAngle = protect ? 12f : 42f;
        const float rightRaise = 15f, leftRaise = -10f;
        CheckCameraTrack(mode, "bound");
        Write("reload_actor", "mode", mode, "actor", actor.objectInfo.dicKey,
              "instance", actor.charInfo.GetInstanceID(), "sex", (int)actor.charInfo.sex);
        if (mode == "original")
        {
            BonePose(mode, 0, "neutral", 0, arms);
            if (protect)
            {
                ProtectedLength(mode, arms[4].boneObject, true);
                for (int i = 0; i < 45; ++i) yield return null;
            }
            fk[0].rot += Vector3.up * 6;
            fk[1].rot -= Vector3.up * 12;
            fk[3].rot -= Vector3.up * (leftAngle * .5f);
            fk[4].rot += Vector3.up * leftAngle;
            if (RaisedShoulders)
            {
                fk[0].rot += Vector3.forward * rightRaise;
                fk[3].rot += Vector3.forward * leftRaise;
            }
        }
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        if (protect) ProtectedLength(mode, arms[4].boneObject, false);
        if (RaisedShoulders)
            Write("raised_shoulders", "mode", mode, "actor", actor.objectInfo.dicKey,
                "right_z", rightRaise, "left_z", leftRaise, "right_input", Vec(fk[0].rot),
                "left_input", Vec(fk[3].rot), "wrist", arms[PlaybackWrist].boneObject.name,
                "guide", arms[PlaybackWrist].guideObject.dicKey);
        BonePose(mode, 0, "before", protect && mode == "original" ? 75 : 30, arms);
        var baseline = fk.Select(g => g.rot).ToArray();
        var groups = actor.oiCharInfo.activeIK.ToArray();
        var inputs = targets.Select(t => new {
            change = t.guideObject.changeAmount, pos = t.guideObject.changeAmount.pos,
            rot = t.guideObject.changeAmount.rot, target = t.targetObject,
            local = t.targetObject.localPosition, orientation = t.targetObject.localRotation
        }).ToArray();
        var policies = new List<string> { "asymmetric", "edge" };
        if (protect || File.Exists(Path.Combine(directory, "reload-both-play")) ||
            File.Exists(Path.Combine(directory, "reload-both-male"))) policies.Add("edge_left");
        if (protect) policies.AddRange(new[] { "fine", "fine_left" });
        else policies.Add("reverse");
        policies.Add("retry");
        if (protect && protectedStudy.StartsWith("rescue-", StringComparison.Ordinal))
            policies = new List<string> { "edge_left", "hint_left" };
        bool extended = protect && protectedStudy.StartsWith("adapt-", StringComparison.Ordinal);
        if (extended || (protect && protectedStudy.StartsWith("auto-", StringComparison.Ordinal)))
            policies = new List<string> { "auto_pass", "auto_pos_left", "auto_neg_left", "auto_pos",
                                          "auto_neg", "auto_drop_left", "auto_retry_left" };
        if (extended) policies.AddRange(new[] { "auto_outer_left", "auto_outer" });
        bool selective = protect && protectedStudy.StartsWith("selective-", StringComparison.Ordinal);
        if (selective)
            policies = new List<string> { "auto_pair_pass", "auto_only_rp", "auto_only_rn", "auto_only_lp", "auto_only_ln" };
        bool bilateral = protect && protectedStudy.StartsWith("bilateral-", StringComparison.Ordinal);
        if (bilateral)
            policies = new List<string> { "auto_pair_pass", "auto_pair_pp", "auto_pair_pn", "auto_pair_np",
                "auto_pair_nn", "auto_pair_drop_left", "auto_pair_retry", "auto_pair_drop_right", "auto_pair_retry_nn" };
        foreach (string policy in policies)
        {
            try
            {
                bool feedback = policy.StartsWith("auto_", StringComparison.Ordinal);
                bool left = policy.EndsWith("_left", StringComparison.Ordinal);
                if (bilateral || selective)
                {
                    var angles = PairAngles(policy);
                    var rightChange = Vector3.up * 12 - HingeDelta(angles.x);
                    var leftChange = HingeDelta(angles.y) - Vector3.up * leftAngle;
                    fk[0].rot = baseline[0] - rightChange * .5f;
                    fk[1].rot = baseline[1] + rightChange;
                    fk[3].rot = baseline[3] - leftChange * .5f;
                    fk[4].rot = baseline[4] + leftChange;
                }
                else if (feedback || policy == "edge" || policy == "fine" || left)
                {
                    var delta = HingeDelta(TrialAngle(policy));
                    int arm = left ? 3 : 0;
                    var difference = left ? delta - Vector3.up * leftAngle : Vector3.up * 12 - delta;
                    fk[arm].rot = baseline[arm] - difference * .5f;
                    fk[arm + 1].rot = baseline[arm + 1] + difference;
                }
                if (policy == "reverse")
                {
                    fk[3].rot = baseline[3] + Vector3.up * 42;
                    fk[4].rot = baseline[4] - Vector3.up * 84;
                }
                for (int i = 0; i < 15; ++i) yield return null;
                yield return end;
                foreach (var step in PredictBeforeIK(arms, mode, 0, policy)) yield return step;
                if (skipHandoff) BonePose(mode, 0, "skip", 15, arms);
                else
                    foreach (var step in SwitchAndPlay(mode, 0, policy, targets, arms, true, true))
                        yield return step;
            }
            finally
            {
                if (actor.oiCharInfo.enableIK || !actor.oiCharInfo.enableFK) EnableBody();
                for (int i = 0; i < fk.Length; ++i) fk[i].rot = baseline[i];
                groups.CopyTo(actor.oiCharInfo.activeIK, 0);
                foreach (var input in inputs)
                {
                    input.change.pos = input.pos;
                    input.change.rot = input.rot;
                    input.target.localPosition = input.local;
                    input.target.localRotation = input.orientation;
                }
            }
            for (int i = 0; i < 30; ++i) yield return null;
            yield return end;
            BonePose(mode, 0, "restored", 30, arms);
            CheckCameraTrack(mode, "restored");
            Write("reload_reset", "mode", mode, "policy", policy,
                  "inputs", fk.Select(g => g.rot).SequenceEqual(baseline),
                  "ik_groups", actor.oiCharInfo.activeIK.SequenceEqual(groups),
                  "ik_inputs", inputs.All(t => t.change.pos == t.pos && t.change.rot == t.rot));
        }
    }

    IEnumerable<object> BoneStudy(OCIChar.IKInfo[] targets, bool dense, bool ready)
    {
        var arms = Limbs.Take(6).Select(name => targets.Single(t => t.boneObject.name == name)).ToArray();
        foreach (int index in new[] { 0, 3 })
            if (arms[index + 1].boneObject.parent != arms[index].boneObject ||
                arms[index + 2].boneObject.parent != arms[index + 1].boneObject)
                throw new InvalidOperationException("Unexpected arm chain");
        var controller = actor.charInfo.GetComponents<MonoBehaviour>().SingleOrDefault(c =>
            c && c.GetType().FullName == "KKABMX.Core.BoneController");
        if (shoulderStudy) supportBones = targets.Except(arms).Select(t => t.boneObject).ToArray();
        Write("bone_plugin", "boundary", boundaryStudy, "guard", guardStudy, "oblique", obliqueStudy, "bend_study", bendStudy, "shoulders", shoulderStudy, "registered", BepInEx.Bootstrap.Chainloader.PluginInfos.ContainsKey("KKABMX.Core"),
            "controller", controller ? (int?)controller.GetInstanceID() : null,
            "assembly", controller ? controller.GetType().Assembly.FullName : null,
            "targets", targets.Select(t => t.boneObject.name).ToArray(), "dense", dense, "ready", ready, "play", playBones);
        BonePose("default", 0, "before", 0, arms);
        if (!dense || (ready && !controller))
            foreach (var step in BoneHandoff("default", targets, arms, dense, ready)) yield return step;
        if (!controller)
        {
            Write("bone_modifier", "stage", "missing", "bone", Limbs[4]);
            if (dense && !ready) throw new InvalidOperationException("Dense arm sampling requires ABMX");
            yield break;
        }
        foreach (float ratio in ready ? new[] { .9f, 1.1f } : new[] { 1.1f })
            foreach (var step in BoneLengthTrial(controller, targets, arms, ratio, dense, ready)) yield return step;
    }

    IEnumerable<object> BoneLengthTrial(MonoBehaviour controller, OCIChar.IKInfo[] targets,
                                        OCIChar.IKInfo[] arms, float ratio, bool dense, bool ready)
    {
        string mode = ratio < 1 ? "short" : "long";
        // ABMX scales the child's local position. The elbow is the endpoint of the upper arm.
        var type = controller.GetType();
        var location = type.Assembly.GetType("KKABMX.Core.BoneLocation", true);
        var args = new object[] { Limbs[4], Enum.Parse(location, "BodyTop") };
        var get = type.GetMethod("GetModifier", new[] { typeof(string), location });
        var add = type.GetMethod("GetOrAddModifier", new[] { typeof(string), location });
        var remove = type.GetMethod("RemoveModifier", new[] { add.ReturnType });
        if (get.Invoke(controller, args) != null || remove == null)
            throw new InvalidOperationException("Expected a fresh, removable upper-arm modifier");
        var joint = arms[4].boneObject;
        var baseline = joint.localPosition;
        object modifier = null;
        try
        {
            modifier = add.Invoke(controller, args);
            var bound = (Transform)add.ReturnType.GetProperty("BoneTransform").GetValue(modifier, null);
            var slots = (Array)add.ReturnType.GetProperty("CoordinateModifiers").GetValue(modifier, null);
            if (bound != joint || slots.Length != 1 || !(bool)add.ReturnType.GetMethod("CanApplyLength").Invoke(modifier, null))
                throw new InvalidOperationException("ABMX bone binding or baseline mismatch");
            var data = slots.GetValue(0);
            var length = data.GetType().GetField("LengthModifier");
            float original = (float)length.GetValue(data);
            if (original != 1) throw new InvalidOperationException("Unexpected ABMX length before edit");
            length.SetValue(data, ratio);
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            Write("bone_modifier", "stage", "applied", "bone", joint.name, "instance", joint.GetInstanceID(),
                "location", args[1].ToString(), "original", original, "requested", ratio, "readback", length.GetValue(data),
                "registered", ReferenceEquals(modifier, get.Invoke(controller, args)),
                "baseline", Vec(baseline), "actual", Vec(joint.localPosition));
            BonePose(mode, 0, "before", 45, arms);
            foreach (var step in BoneHandoff(mode, targets, arms, dense, ready)) yield return step;
        }
        finally
        {
            var ownedModifier = modifier ?? get.Invoke(controller, args);
            if (ownedModifier != null) remove.Invoke(controller, new[] { ownedModifier });
        }
        for (int i = 0; i < 45; ++i) yield return null;
        yield return end;
        Write("bone_modifier", "stage", "removed", "bone", joint.name, "instance", joint.GetInstanceID(),
            "registered", get.Invoke(controller, args) != null, "actual", Vec(joint.localPosition));
    }

    void WristCheckpoint(string mode, string stage, Timeline.Interpolable track, OCIChar.IKInfo hand)
    {
        Write("wrist_checkpoint", "mode", mode, "stage", stage, "hash", track.GetHashCode(),
              "model", track.id, "owner", track.owner, "actor", actor.objectInfo.dicKey,
              "actor_instance", actor.charInfo.GetInstanceID(), "guide", hand.guideObject.dicKey,
              "instance", hand.boneObject.GetInstanceID(), "bone", hand.boneObject.name,
              "bound", ReferenceEquals(track.oci, actor) && ReferenceEquals(track.parameter, hand.guideObject),
              "same", ReferenceEquals(registry[track.GetHashCode()], track),
              "keys", Keys(track), "enabled", track.enabled, "tracks", registry.Count,
              "clock", Clock.playbackTime, "playing", Clock.isPlaying, "duration", Clock.duration,
              "input", Vec(hand.guideObject.changeAmount.rot), "ik", actor.oiCharInfo.enableIK);
    }

    // A batch may fail after keys have already been added. Only undo its own registrations.
    void AddRotationBatch(Action<string> sample, params GuideObject[] targets)
    {
        var selection = GuideObjectManager.Instance;
        var prior = selection.selectObject;
        int boundary = owned.Count;
        try
        {
            foreach (var target in targets)
            {
                selection.selectObject = target;
                if (sample != null) sample("request");
                var track = Register(target);
                AddPoseKeys(track);
                Write("batch_added", "guide", target.dicKey, "hash", track.GetHashCode(),
                    "keys", Keys(track), "tracks", registry.Count, "bound", ReferenceEquals(track.parameter, target));
            }
        }
        catch
        {
            for (int i = owned.Count - 1; i >= boundary; --i)
            {
                if (sample != null) sample("removing");
                RemoveOwnedTrack(owned[i]);
                owned.RemoveAt(i);
            }
            throw;
        }
        finally { selection.selectObject = prior; }
    }

    bool RollbackStudy
    {
        get { return File.Exists(Path.Combine(directory, "rollback-play")) ||
                     File.Exists(Path.Combine(directory, "rollback-male")); }
    }

    IEnumerable<object> CheckWristConflict(string mode, Timeline.Interpolable existing)
    {
        var left = actor.listIKTarget.Single(a => a != null && a.boneObject && a.boneObject.name == Limbs[5]);
        var right = actor.listIKTarget.Single(a => a != null && a.boneObject && a.boneObject.name == Limbs[2]);
        if (!left.guideObject.enableRot || !right.guideObject.enableRot || !actor.oiCharInfo.enableIK)
            throw new IOException("Both IK wrists must be active");
        var selection = GuideObjectManager.Instance;
        selection.selectObject = left.guideObject;
        if (existing == null) existing = AddLeftCurve(8f);
        WristCheckpoint(mode, "before", existing, left);
        foreach (bool enabled in new[] { true, false })
        {
            existing.enabled = enabled;
            if (existing.enabled != enabled) throw new IOException("Wrist track toggle failed");
            bool rejected = false;
            bool batch = RollbackStudy;
            if (batch) selection.selectObject = right.guideObject;
            try
            {
                if (batch) AddRotationBatch(null, right.guideObject, left.guideObject);
                else Register(left.guideObject);
            }
            catch (RotationConflict)
            {
                rejected = true;
                if (batch)
                    Write("batch_rollback", "mode", mode, "enabled", existing.enabled,
                        "selected", ReferenceEquals(selection.selectObject, right.guideObject),
                        "owned", owned.Count, "tracks", registry.Count,
                        "original", ReferenceEquals(registry[existing.GetHashCode()], existing) &&
                                    ReferenceEquals(owned.Single(), existing),
                        "right_input", Vec(right.guideObject.changeAmount.rot),
                        "clock", Clock.playbackTime, "playing", Clock.isPlaying, "duration", Clock.duration);
            }
            finally { existing.enabled = true; }
            if (!rejected) throw new IOException("Existing wrist track was accepted");
            Write("wrist_conflict", "mode", mode, "guide", left.guideObject.dicKey,
                "enabled", enabled, "rejected", rejected, "tracks", registry.Count);
            WristCheckpoint(mode, enabled ? "active" : "muted", existing, left);
        }
        selection.selectObject = right.guideObject;
        var other = Register(right.guideObject);
        AddPoseKeys(other);
        Write("wrist_peer", "mode", mode, "guide", right.guideObject.dicKey, "bone", right.boneObject.name,
            "hash", other.GetHashCode(), "keys", Keys(other), "tracks", registry.Count);
        RestoreTimeline(existing);
        selection.selectObject = null;
        for (int i = 0; i < 5; ++i) yield return null;
        yield return end;
        WristCheckpoint(mode, "peer_removed", existing, left);
        Clock.Play();
        float limit = Time.realtimeSinceStartup + 10;
        do
        {
            yield return null;
            yield return end;
            if (!Clock.isPlaying || Time.realtimeSinceStartup > limit || !existing.enabled ||
                !ReferenceEquals(registry[existing.GetHashCode()], existing))
                throw new IOException("Existing wrist playback interrupted");
            Write("wrist_frame", "mode", mode, "clock", Clock.playbackTime, "tracks", registry.Count,
                "input", Vec(left.guideObject.changeAmount.rot), "target", Quat(left.targetObject.rotation),
                "bone", Quat(left.boneObject.rotation), "right", Quat(right.boneObject.rotation));
        } while (Clock.playbackTime < 1);
        Clock.Stop();
        Clock.Seek(startTime);
        for (int i = 0; i < 10; ++i) yield return null;
        yield return end;
        WristCheckpoint(mode, "stopped", existing, left);
    }

    bool DuoStudy
    {
        get { return File.Exists(Path.Combine(directory, "duo-play")) ||
                     File.Exists(Path.Combine(directory, "duo-male")); }
    }

    static OCIChar.IKInfo WristOf(OCIChar person, int index)
    {
        return person.listIKTarget.Single(a => a != null && a.boneObject && a.boneObject.name == Limbs[index]);
    }

    Timeline.Interpolable AddLeftCurve(float peak)
    {
        var hand = WristOf(actor, 5).guideObject;
        GuideObjectManager.Instance.selectObject = hand;
        var track = Register(hand);
        var initialRot = hand.changeAmount.rot;
        AddPoseKeys(track);
        track.keyframes[.5f] = new Timeline.Keyframe(Quaternion.Euler(initialRot + peak * Vector3.forward),
            track, AnimationCurve.EaseInOut(0, 0, 1, 1));
        return track;
    }

    static void EnableWristIK(OCIChar person)
    {
        foreach (var target in person.listIKTarget)
            if (target != null && target.boneObject && target.guideObject) target.CopyBone();
        person.ActiveKinematicMode(OICharInfo.KinematicMode.FK, false, false);
        var groups = ActiveGroups("arms_legs");
        for (int i = 0; i < person.oiCharInfo.activeIK.Length; ++i)
            person.oiCharInfo.activeIK[i] = ((int)groups & (1 << i)) != 0;
        person.ActiveKinematicMode(OICharInfo.KinematicMode.IK, true, false);
    }

    object WristState(OCIChar person, OCIChar.IKInfo wrist, Timeline.Interpolable track, bool keys)
    {
        return Record("actor", person.objectInfo.dicKey, "person", person.charInfo.GetInstanceID(),
            "root", Vec(person.guideObject.changeAmount.pos), "guide", wrist.guideObject.dicKey,
            "bone", wrist.boneObject.name, "instance", wrist.boneObject.GetInstanceID(),
            "bound", ReferenceEquals(track.oci, person) && ReferenceEquals(track.parameter, wrist.guideObject),
            "same", ReferenceEquals(registry[track.GetHashCode()], track) && owned.Any(x => ReferenceEquals(x, track)),
            "enabled", track.enabled, "hash", track.GetHashCode(), "keys", keys ? Keys(track) : null,
            "input", Vec(wrist.guideObject.changeAmount.rot), "target", Quat(wrist.targetObject.rotation),
            "rotation", Quat(wrist.boneObject.rotation));
    }

    IEnumerable<object> DuoConflict(string mode)
    {
        var left = WristOf(actor, 5);
        var right = WristOf(actor, 2);
        var watch = WristOf(peer, 5);
        var primary = registry.Values.Single(x => ReferenceEquals(x.oci, actor));
        var observer = registry.Values.Single(x => ReferenceEquals(x.oci, peer));
        var selection = GuideObjectManager.Instance;
        Action<string> sample = stage => Write("duo_sample", "mode", mode, "stage", stage,
            "clock", Clock.playbackTime, "playing", Clock.isPlaying, "duration", Clock.duration,
            "tracks", registry.Count, "owned", owned.Count, "selected", selection.selectObject == right.guideObject,
            "right", right.guideObject.dicKey, "input", Vec(right.guideObject.changeAmount.rot),
            "bone", Quat(right.boneObject.rotation), "primary", WristState(actor, left, primary, stage != "play"),
            "observer", WristState(peer, watch, observer, stage != "play"));
        Clock.Seek(.25f);
        for (int i = 0; i < 5; ++i) yield return null;
        yield return end;
        selection.selectObject = right.guideObject;
        sample("paused");
        foreach (bool enabled in new[] { true, false })
        {
            primary.enabled = enabled;
            sample("before");
            bool rejected = false;
            try { AddRotationBatch(sample, right.guideObject, left.guideObject); }
            catch (RotationConflict) { rejected = true; }
            if (!rejected) throw new IOException("Duplicate wrist accepted");
            sample("rollback");
            primary.enabled = true;
            yield return null;
            yield return end;
            sample("next");
        }
        AddRotationBatch(sample, right.guideObject);
        var retry = owned.Last();
        RemoveOwnedTrack(retry);
        owned.RemoveAt(owned.Count - 1);
        sample("retried");
        selection.selectObject = null;
        Clock.Seek(0f);
        for (int i = 0; i < 5; ++i) yield return null;
        yield return end;
        sample("zero");
        Clock.Play();
        float limit = Time.realtimeSinceStartup + 10;
        do
        {
            yield return null;
            yield return end;
            if (!Clock.isPlaying || Time.realtimeSinceStartup > limit)
                throw new IOException("Duo playback stalled");
            sample("play");
        } while (Clock.playbackTime < 1);
        Clock.Stop();
        Clock.Seek(startTime);
        for (int i = 0; i < 10; ++i) yield return null;
        yield return end;
        sample("stopped");
    }

    IEnumerable<object> WristConflictTrial()
    {
        var app = App.Instance;
        bool duo = DuoStudy;
        if (duo)
        {
            bool male = actor.charInfo.sex == 0;
            var card = Path.Combine(directory, male ? "UserData/chara/male/kkai_probe.png" : "UserData/chara/female/kkai_probe.png");
            var source = actor;
            peer = source;
            actor = male ? (OCIChar)AddObjectMale.Add(card) : AddObjectFemale.Add(card);
            app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
            for (int i = 0; i < 45; ++i) yield return null;
            actor.guideObject.changeAmount.pos = Vector3.right * 1.25f;
            EnableBody();
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            EnableWristIK(actor);
            for (int i = 0; i < 30; ++i) yield return null;
            yield return end;
            AddLeftCurve(-6f);
            peer = actor;
            actor = source;
            app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
        }
        EnableWristIK(actor);
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        if (duo) AddLeftCurve(8f);
        var first = duo ? DuoConflict("original") : CheckWristConflict("original", null);
        foreach (var step in first) yield return step;
        var original = registry.Values.Single(x => ReferenceEquals(x.oci, actor));
        var path = Path.Combine(directory, "已有腕轨.png");
        actor.OnSavePreprocessing();
        if (duo) peer.OnSavePreprocessing();
        app.sceneInfo.cameraSaveData = app.cameraCtrl.Export();
        if (File.Exists(path) || !app.sceneInfo.Save(path)) throw new IOException("Wrist card save failed");
        CardReceipt("saved", path);
        var oldActor = actor;
        var oldPeer = peer;
        haveShoulder = false;
        RestoreTimeline();
        if (duo)
        {
            app.treeNodeCtrl.SelectSingle(null, true);
            App.DeleteNode(peer.treeNodeObject);
            peer = null;
        }
        app.treeNodeCtrl.SelectSingle(null, true);
        App.DeleteNode(actor.treeNodeObject);
        actor = null;
        for (int i = 0; i < 10; ++i) yield return null;
        yield return end;
        if (oldActor.charInfo || (duo && oldPeer.charInfo) || app.dicObjectCtrl.Count != 0 || registry.Count != 0)
            throw new IOException("Wrist scene not cleared");
        Write("wrist_clear", "objects", app.dicObjectCtrl.Count, "tracks", registry.Count);
        if (!app.LoadScene(path)) throw new IOException("Wrist card load failed");
        for (int i = 0; i < 90; ++i) yield return null;
        yield return end;
        var people = app.dicObjectCtrl.Values.OfType<OCIChar>().ToArray();
        actor = people.Single(x => !duo || x.guideObject.changeAmount.pos.x < .5f);
        if (duo) peer = people.Single(x => x != actor);
        registry = (Dictionary<int, Timeline.Interpolable>)typeof(Clock)
            .GetField("_interpolables", Private).GetValue(clock);
        owned.AddRange(registry.Values);
        var loaded = registry.Values.Single(x => ReferenceEquals(x.oci, actor));
        if (ReferenceEquals(original, loaded)) throw new IOException("Stale wrist track");
        app.treeNodeCtrl.SelectSingle(actor.treeNodeObject, true);
        CardReceipt("loaded", path);
        // Let Timeline see the recreated tree selection before registering a second guide.
        for (int i = 0; i < 5; ++i) yield return null;
        yield return end;
        var second = duo ? DuoConflict("reloaded") : CheckWristConflict("reloaded", loaded);
        foreach (var step in second) yield return step;
    }

    IEnumerable<object> InitialPoseTrial()
    {
        if (ChaFileDefine.cf_bodyshapename[HeightIndex] != "\u8eab\u9577")
            throw new InvalidOperationException("Unexpected height axis");
        if (DuoStudy || RollbackStudy || File.Exists(Path.Combine(directory, "conflict-play")) || File.Exists(Path.Combine(directory, "conflict-male")))
        {
            foreach (var step in WristConflictTrial()) yield return step;
            yield break;
        }
        if (protectedStudy != null || File.Exists(Path.Combine(directory, "reload-both-play")) ||
            File.Exists(Path.Combine(directory, "reload-both-male")) ||
            File.Exists(Path.Combine(directory, "reload-play")) ||
            File.Exists(Path.Combine(directory, "reload-male")))
        {
            playBones = shoulderStudy = bendStudy = true;
            foreach (var step in ReloadPoseTrial()) yield return step;
            yield break;
        }
        var shape = actor.charInfo.chaFile.custom.body.shapeValueBody.ToArray();
        guardStudy = File.Exists(Path.Combine(directory, "guard-play")) ||
                     File.Exists(Path.Combine(directory, "guard-male"));
        boundaryStudy = guardStudy || File.Exists(Path.Combine(directory, "boundary-play")) ||
                        File.Exists(Path.Combine(directory, "boundary-male"));
        obliqueStudy = boundaryStudy || File.Exists(Path.Combine(directory, "oblique-play")) ||
                       File.Exists(Path.Combine(directory, "oblique-male"));
        bendStudy = obliqueStudy || File.Exists(Path.Combine(directory, "bend-play"));
        shoulderStudy = bendStudy || File.Exists(Path.Combine(directory, "shoulder-play"));
        playBones = shoulderStudy || File.Exists(Path.Combine(directory, "bone-play"));
        bool ready = playBones || File.Exists(Path.Combine(directory, "bone-ready"));
        bool dense = ready || File.Exists(Path.Combine(directory, "bone-dense"));
        bool boneStudy = dense || File.Exists(Path.Combine(directory, "bone-study"));
        var upper = Bone(Limbs[3]);
        var secondary = Bone(Limbs[boneStudy ? 4 : 8]);
        var controls = new[] { upper, secondary };
        var rotation = controls.Select(b => b.guideObject.changeAmount.rot).ToArray();
        bool study = File.Exists(Path.Combine(directory, "elbow-study"));
        bool sync = File.Exists(Path.Combine(directory, "sync-ik"));
        if (study && !sync) throw new InvalidOperationException("Elbow study requires synchronized targets");
        var targets = actor.listIKTarget.Where(x => x != null && x.boneObject && x.guideObject).ToArray();
        var activeIK = actor.oiCharInfo.activeIK.ToArray();
        var inputs = !study && !boneStudy ? null : targets.Select(t => new {
            change = t.guideObject.changeAmount, pos = t.guideObject.changeAmount.pos, rot = t.guideObject.changeAmount.rot,
            target = t.targetObject, local = t.targetObject.localPosition, orientation = t.targetObject.localRotation
        }).ToArray();
        try
        {
            if (boneStudy)
            {
                foreach (var step in BoneStudy(targets, dense, ready)) yield return step;
            }
            else
            foreach (float height in new[] { .2f, .8f })
            foreach (int sign in new[] { 0, 1 })
            {
                EnableBody();
                SetHeight(height);
                for (int i = 0; i < 35; ++i) yield return null;
                yield return end;
                if (!FKCtrl.parts.Where((p, i) => actor.oiCharInfo.activeFK[i])
                    .SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }) || actor.finalIK.enabled ||
                    controls.Any(b => !b.active || !b.guideObject.enableRot ||
                        (b.boneGroup & OIBoneInfo.BoneGroup.Body) == 0))
                    throw new InvalidOperationException("Unexpected initial pose controls");
                upper.guideObject.changeAmount.rot = rotation[0] + sign * new Vector3(7, -9, 12);
                secondary.guideObject.changeAmount.rot = rotation[1] + sign * new Vector3(4, 6, -3);
                for (int i = 0; i < 10; ++i) yield return null;
                yield return end;
                if (sync)
                {
                    foreach (var target in targets) target.CopyBone();
                    Write("sync_ik", "height", height, "offset", sign,
                        "targets", targets.Select(x => x.boneObject.name).ToArray());
                }
                Write("initial_pose", "height", actor.charInfo.GetShapeBodyValue(HeightIndex), "offset", sign,
                    "actor", actor.objectInfo.dicKey, "shape_rest_same",
                    actor.charInfo.chaFile.custom.body.shapeValueBody.Skip(1).SequenceEqual(shape.Skip(1)),
                    "bones", controls.Select(b => Record("bone", b.guideObject.transformTarget.name,
                        "input", Vec(b.guideObject.changeAmount.rot),
                        "world", TransformValue(b.guideObject.transformTarget))).ToArray());
                foreach (var step in study ? ElbowStudy(height, sign, targets) : BodyTrials(false))
                    yield return step;
            }
        }
        finally
        {
            EnableBody();
            if (!boneStudy) SetHeight(shape[HeightIndex]);
            for (int i = 0; i < controls.Length; ++i)
                controls[i].guideObject.changeAmount.rot = rotation[i];
            if (study || boneStudy)
            {
                activeIK.CopyTo(actor.oiCharInfo.activeIK, 0);
                foreach (var input in inputs)
                {
                    input.change.pos = input.pos;
                    input.change.rot = input.rot;
                    input.target.localPosition = input.local;
                    input.target.localRotation = input.orientation;
                }
            }
        }
        for (int i = 0; i < 30; ++i) yield return null;
        yield return end;
        bool shapeReset = actor.charInfo.chaFile.custom.body.shapeValueBody.SequenceEqual(shape);
        bool controlsReset = controls.Select(b => b.guideObject.changeAmount.rot).SequenceEqual(rotation);
        if (!study && !boneStudy)
        {
            Write("initial_reset", "shape", shapeReset, "inputs", controlsReset);
            yield break;
        }
        if (boneStudy)
            BonePose("default", 0, "reset", 30, Limbs.Take(6).Select(n => targets.Single(t => t.boneObject.name == n)).ToArray());
        Write(boneStudy ? "bone_reset" : "initial_reset", "shape", shapeReset, "inputs", controlsReset,
            "ik_inputs", inputs.All(i => i.change.pos == i.pos && i.change.rot == i.rot),
            "ik_groups", actor.oiCharInfo.activeIK.SequenceEqual(activeIK),
            "body_only", actor.fkCtrl.enabled && !actor.finalIK.enabled &&
                FKCtrl.parts.Where((p, i) => actor.oiCharInfo.activeFK[i]).SequenceEqual(new[] { OIBoneInfo.BoneGroup.Body }));
    }
}
