using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;

public sealed partial class TimelineProbe
{
    // Native listIKTarget indices. Capture both rigs before the first trial moves either character.
    static Vector3[] ContactPose(OCIChar person)
    {
        return Enumerable.Range(0, 13).Select(i => BulkIK(person, i).targetObject.position).ToArray();
    }

    static float ContactLength(Vector3[] pose, int start)
    {
        return Vector3.Distance(pose[start], pose[start + 1]) +
               Vector3.Distance(pose[start + 1], pose[start + 2]);
    }

    // Place the pole on the two-link circle using this actor's lengths. At full
    // extension the circle collapses. Keep the requested end point for measurement.
    static Vector3 ContactPole(Vector3[] pose, int start, Vector3 root, Vector3 end, Vector3 bend)
    {
        float a = Vector3.Distance(pose[start], pose[start + 1]);
        float b = Vector3.Distance(pose[start + 1], pose[start + 2]);
        var axis = (end - root).normalized;
        float d = Mathf.Clamp(Vector3.Distance(root, end), Mathf.Max(.00001f, Mathf.Abs(a - b)), a + b);
        float along = (a * a - b * b + d * d) / (2 * d);
        float radius = Mathf.Sqrt(Mathf.Max(0, a * a - along * along));
        return root + along * axis + radius * Vector3.ProjectOnPlane(bend, axis).normalized;
    }

    // The stance ankle stays at its initial target. A turn rotates the torso and
    // the swing leg around that ankle. All offsets are in world units.
    static BulkMotion Stance(Vector3[] pose, string group, string name, Vector3 first,
                             Vector3 middle, Vector3 last, int swing = 0, Vector3 stride = default(Vector3),
                             float lift = 0, float yaw = 0)
    {
        var motion = new BulkMotion(group, name);
        var shifts = new[] { Vector3.zero, first, middle, last, Vector3.zero };
        var pivot = pose[swing == 9 ? 12 : 9];
        var tracks = new Vector3[pose.Length][];
        for (int i = 0; i < tracks.Length; ++i) tracks[i] = new Vector3[5];
        for (int k = 1; k <= 3; ++k)
        {
            float phase = k == 2 ? 1f : .5f;
            var turn = Quaternion.AngleAxis(phase * yaw, Vector3.up);
            foreach (int i in new[] { 0, 1, 2, 3, 4, 5, 6, 7, 10 })
                tracks[i][k] = shifts[k] + pivot + turn * (pose[i] - pivot) - pose[i];
            if (swing != 0)
            {
                var foot = pivot + turn * (pose[swing] - pivot) + phase * stride;
                if (k != 2) foot += lift * Vector3.up;
                tracks[swing][k] = foot - pose[swing];
            }
            foreach (int hip in new[] { 7, 10 })
            {
                var root = pose[hip] + tracks[hip][k];
                var end = pose[hip + 2] + tracks[hip + 2][k];
                tracks[hip + 1][k] = ContactPole(pose, hip, root, end, turn * Vector3.forward) - pose[hip + 1];
            }
        }
        for (int i = 0; i < tracks.Length; ++i) motion.IK(i, tracks[i]);
        return motion;
    }

    static void ReachContact(BulkMotion motion, Vector3[] pose, int wrist, Vector3 point,
                             Vector3 hold, bool partner = false)
    {
        int shoulder = wrist - 2;
        var bend = Vector3.down + (wrist == 6 ? Vector3.right : Vector3.left) * .45f;
        var via = Vector3.Lerp(pose[wrist], point, .55f) + Vector3.forward * .06f;
        var hands = new Vector3[5];
        var elbows = new Vector3[5];
        var goals = new[] { via, point, hold };
        for (int i = 0; i < goals.Length; ++i)
        {
            hands[i + 1] = goals[i] - pose[wrist];
            elbows[i + 1] = ContactPole(pose, shoulder, pose[shoulder], goals[i], bend) - pose[wrist - 1];
        }
        if (partner)
        {
            motion.OtherIK(wrist - 1, elbows);
            motion.OtherIK(wrist, hands);
        }
        else
        {
            motion.IK(wrist - 1, elbows);
            motion.IK(wrist, hands);
        }
    }

    static IEnumerable<BulkMotion> BulkContact(int person, OCIChar primary, OCIChar partner)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        var pose = ContactPose(primary);
        var other = ContactPose(partner);
        float leg = .5f * (ContactLength(pose, 7) + ContactLength(pose, 10));
        var down = leg * Vector3.down;
        var forward = leg * Vector3.forward;
        var lateral = leg * Vector3.right;
        foreach (bool right in new[] { false, true })
        {
            var side = right ? "_R" : "_L";
            var shift = (right ? 1 : -1) * lateral;
            int foot = right ? 12 : 9;
            int wrist = right ? 6 : 3;
            var load = .075f * shift + .018f * down;
            yield return Stance(pose, "weight", "shift" + side, .5f * load, load, .65f * load);

            var stride = .18f * forward;
            yield return Stance(pose, "walk", "step" + side, .025f * down - .04f * shift,
                .035f * down + .5f * stride, .02f * down - .02f * shift, foot, stride, .07f * leg);
            yield return Stance(pose, "walk", "turn" + side, .025f * down, .04f * down,
                .025f * down, foot, .07f * forward, .05f * leg, right ? 22 : -22);
            yield return Stance(pose, "plant", "stand" + side, load, load + .04f * down,
                load, right ? 9 : 12, -.11f * shift, .08f * leg);

            // Contacts specify wrist centres, not skin, fingers or collision surfaces.
            foreach (bool cross in new[] { true, false })
            {
                int anchor = cross ? (right ? 1 : 4) : (right ? 10 : 7);
                var target = BulkIK(primary, anchor).boneObject.position;
                var touch = new BulkMotion("touch", (cross ? "cross_shoulder" : "same_hip") + side);
                ReachContact(touch, pose, wrist, target, target);
                yield return touch;
            }
        }
        var shallow = .18f * down - .13f * forward;
        var deep = .36f * down - .26f * forward;
        yield return Stance(pose, "sit", "lower_rise", .5f * shallow, shallow, .5f * shallow);
        yield return Stance(pose, "sit", "deep_rise", shallow, deep, shallow);
        if (person % 3 != 0)
            yield return Stance(pose, "weight", "rock", .06f * forward + .01f * down,
                .025f * down, -.06f * forward + .01f * down);
        if (person % 3 != 1)
            yield return Stance(pose, "sit", "seat_hold", shallow, deep, deep);
        if (person % 3 != 2)
            yield return Stance(pose, "plant", "both_fixed", .08f * down + .04f * lateral,
                .12f * down, .08f * down - .04f * lateral);

        float a = ContactLength(pose, 4), b = ContactLength(other, 1);
        var span = other[1] - pose[4];
        var centre = Vector3.Lerp(pose[4], other[1], a / (a + b));
        // Keep a common target across different arm lengths and shoulder heights.
        float margin = Mathf.Sqrt(Mathf.Max(0, 1 - span.sqrMagnitude / ((a + b) * (a + b))));
        float radius = Mathf.Min(a, b) * margin * .65f;
        var front = radius * Vector3.Cross(span.normalized, Vector3.up).normalized;
        var up = Vector3.Cross(front, span.normalized);
        foreach (string kind in new[] { "meet", "raise", "lower", "sweep" })
        {
            var duo = new BulkMotion("duo", kind);
            var point = centre + .55f * front;
            var hold = point;
            if (kind == "raise") hold += .65f * up;
            if (kind == "lower") hold -= .65f * up;
            if (kind == "sweep") hold += .4f * front;
            ReachContact(duo, pose, 6, point, hold);
            ReachContact(duo, other, 3, point, hold, true);
            yield return duo;
        }
    }
}
