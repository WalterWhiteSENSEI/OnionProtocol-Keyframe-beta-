using System;
using System.Collections.Generic;
using Studio;
using UnityEngine;
using Clock = Timeline.Timeline;

public sealed partial class TimelineProbe
{
    // Only numerical data and the next motion are retained. The complete plan is
    // materialized before playback, but the subsequent tracks have not yet been registered.
    sealed class ReachPlan
    {
        public readonly int Wrist;
        public readonly Vector3[] Pose;
        public readonly Vector3[] Goals;
        readonly Dictionary<int, Vector3[]> tracks;

        public ReachPlan(BulkMotion motion, Vector3[] pose, int wrist, Vector3 point, Vector3 hold, bool partner)
        {
            Wrist = wrist;
            Pose = pose;
            Goals = new[] { point, hold };
            tracks = partner ? motion.Partner : motion.Main;
            ReachContact(motion, pose, wrist, point, hold, partner);
            tracks.Add(wrist - 2, new Vector3[5]);
        }

        public void Update(int index, Vector3 correction)
        {
            int root = Wrist - 2;
            int key = index + 2;
            float length = ContactLength(Pose, root);
            var goal = Goals[index] + Vector3.ClampMagnitude(correction, .2f * length);
            var span = goal - Pose[root];
            // Leave elbow bend room on long reaches. Keep shorter reaches at the original shoulder.
            var shift = span.normalized * Mathf.Clamp(span.magnitude - .965f * length, 0, .08f * length);
            var bend = Vector3.down + (Wrist == 6 ? Vector3.right : Vector3.left) * .45f;
            tracks[root][key] = shift;
            tracks[Wrist - 1][key] = ContactPole(Pose, root, Pose[root] + shift, goal, bend) - Pose[Wrist - 1];
            tracks[Wrist][key] = goal - Pose[Wrist];
        }
    }

    // Fit loss = target - bone as a function of the command offset. Estimate
    // each component on the largest measured excitation, then invert that gain.
    sealed class WristResponse
    {
        readonly Vector3 bias;
        Vector3 span, loss;

        public WristResponse(OCIChar person, int wrist)
        {
            var hand = BulkIK(person, wrist);
            bias = hand.targetObject.position - hand.boneObject.position;
        }

        public void Train(Vector3 delta, Vector3 error)
        {
            for (int i = 0; i < 3; ++i)
                if (Mathf.Abs(delta[i]) > Mathf.Max(.04f, span[i]))
                {
                    span[i] = Mathf.Abs(delta[i]);
                    loss[i] = Mathf.Clamp((error[i] - bias[i]) / delta[i], -.25f, .25f);
                }
        }

        public Vector3 Correct(Vector3 error)
        {
            return new Vector3(error.x / (1 - loss.x), error.y / (1 - loss.y), error.z / (1 - loss.z));
        }

        public void Transfer(ReachPlan arm, float depthLoss)
        {
            // The single-actor calibration only excites one arm in depth.
            loss.z = depthLoss;
            for (int i = 0; i < 2; ++i)
            {
                var delta = arm.Goals[i] - arm.Pose[arm.Wrist];
                arm.Update(i, Correct(bias + Vector3.Scale(delta, loss)));
            }
        }

        public float DepthLoss { get { return loss.z; } }
    }

    static readonly Dictionary<BulkMotion, Action<OCIChar, OCIChar, int>> interactionFeedback =
        new Dictionary<BulkMotion, Action<OCIChar, OCIChar, int>>();
    BulkMotion firstContact;

    void ObserveInteraction(BulkMotion motion)
    {
        Action<OCIChar, OCIChar, int> update;
        if (!interactionFeedback.TryGetValue(motion, out update)) return;
        float t = Clock.playbackTime;
        if (t >= 1f && t < 1.25f && motion != firstContact)
        {
            update(actor, peer, 0);
            firstContact = motion;
        }
        if (t >= 1.25f && t <= 1.5f) update(actor, peer, 1);
        if (t > 1.5f) interactionFeedback.Remove(motion);
    }

    static void MeasureResponse(OCIChar person, ReachPlan plan, WristResponse response, int endpoint)
    {
        var hand = BulkIK(person, plan.Wrist);
        var error = hand.targetObject.position - hand.boneObject.position;
        response.Train(hand.targetObject.position - plan.Pose[plan.Wrist], error);
        plan.Update(endpoint, response.Correct(error));
    }

    static IEnumerable<BulkMotion> InteractMotions(int person, OCIChar primary, OCIChar partner)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        var pose = ContactPose(primary);
        var other = ContactPose(partner);
        var left = new WristResponse(primary, 3);
        var right = new WristResponse(primary, 6);
        var receiver = new WristResponse(partner, 3);
        foreach (string name in new[] { "shoulder_L", "shoulder_R", "hip_L", "hip_R" })
        {
            bool isLeft = name.EndsWith("_L", StringComparison.Ordinal);
            int wrist = isLeft ? 3 : 6;
            int anchor = name.StartsWith("hip", StringComparison.Ordinal) ? (isLeft ? 7 : 10) : (isLeft ? 4 : 1);
            var point = BulkIK(primary, anchor).boneObject.position;
            var raw = new BulkMotion("interact", name + "_raw");
            var adjusted = new BulkMotion("interact", name + "_adjusted");
            ReachContact(raw, pose, wrist, point, point);
            var arm = new ReachPlan(adjusted, pose, wrist, point, point, false);
            interactionFeedback.Add(raw, (a, b, i) => MeasureResponse(a, arm, isLeft ? left : right, i));
            yield return raw;
            yield return adjusted;
        }

        // Two unseen wrist centres. Their own raw trials never train the response.
        float length = ContactLength(pose, 4);
        var pointAt = pose[4] + length * new Vector3(.53f, .16f, .80f);
        var graspAt = pose[1] + ContactLength(pose, 1) * new Vector3(-.38f, -.46f, .57f);
        var pointRaw = new BulkMotion("interact", "point_R_raw");
        var pointAdjusted = new BulkMotion("interact", "point_R_adjusted");
        var graspRaw = new BulkMotion("interact", "grasp_L_raw");
        var graspAdjusted = new BulkMotion("interact", "grasp_L_adjusted");
        ReachContact(pointRaw, pose, 6, pointAt, pointAt);
        ReachContact(graspRaw, pose, 3, graspAt, graspAt);
        var pointArm = new ReachPlan(pointAdjusted, pose, 6, pointAt, pointAt, false);
        var graspArm = new ReachPlan(graspAdjusted, pose, 3, graspAt, graspAt, false);

        // A common moving wrist centre, with no object, palm or finger constraints.
        float reach = ContactLength(other, 1);
        var axis = other[1] - pose[4];
        var centre = Vector3.Lerp(pose[4], other[1], length / (length + reach));
        var front = Vector3.Cross(axis.normalized, Vector3.up).normalized;
        var up = Vector3.Cross(front, axis.normalized);
        float radius = Mathf.Min(length, reach) *
            Mathf.Sqrt(Mathf.Max(0, 1 - axis.sqrMagnitude / ((length + reach) * (length + reach))));
        foreach (string name in new[] { "shake", "pass" })
        {
            var point = centre + radius * (.53f * front - .13f * up);
            var hold = point + radius * (name == "shake" ? .31f * up : .21f * front + .09f * axis.normalized);
            var raw = new BulkMotion("interact", name + "_raw");
            var adjusted = new BulkMotion("interact", name + "_adjusted");
            ReachContact(raw, pose, 6, point, hold);
            ReachContact(raw, other, 3, point, hold, true);
            var giver = new ReachPlan(adjusted, pose, 6, point, hold, false);
            var taker = new ReachPlan(adjusted, other, 3, point, hold, true);
            interactionFeedback.Add(raw, (a, b, i) =>
            {
                MeasureResponse(a, giver, right, i);
                MeasureResponse(b, taker, receiver, i);
                right.Transfer(pointArm, right.DepthLoss);
                left.Transfer(graspArm, right.DepthLoss);
            });
            yield return raw;
            yield return adjusted;
        }
        yield return pointRaw;
        yield return pointAdjusted;
        yield return graspRaw;
        yield return graspAdjusted;
    }
}
