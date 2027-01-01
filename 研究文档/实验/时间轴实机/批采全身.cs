using System;
using System.Collections.Generic;
using System.Linq;
using Studio;
using UnityEngine;

public sealed partial class TimelineProbe
{
    // P02 in batch 25 measured 0.28278 U hip-to-neck and 0.4628 U upper arm + forearm.
    // This is a bounded small-angle compensation, not an anatomical joint limit.
    static float WholeGain(float reference, float measured)
    {
        if (!(measured > 0f) || float.IsInfinity(measured))
            throw new InvalidOperationException("Invalid FK segment length");
        return Mathf.Clamp(reference / measured, .9f, 1.1f);
    }

    static Vector3 WholePoint(OCIChar person, string name)
    {
        var bone = person.listBones.Single(b => b != null && b.guideObject && b.guideObject.transformTarget
            && b.guideObject.transformTarget.name == "cf_j_" + name);
        return bone.guideObject.transformTarget.position;
    }

    static float WholeLength(OCIChar person, string from, string to)
    {
        return Vector3.Distance(WholePoint(person, from), WholePoint(person, to));
    }

    // BulkRotate post-multiplies each offset onto this guide's own initial rotation.
    // At most 30 degrees of relative motion per joint, with zero slopes at the joins.
    static void WholeArc(BulkMotion motion, string bone, Vector3 offset, Vector3 weights)
    {
        var peak = Vector3.ClampMagnitude(offset, 30f);
        motion.FK("cf_j_" + bone, Vector3.zero, weights.x * peak, weights.y * peak,
                  weights.z * peak, Vector3.zero);
    }

    static void WholeTurn(BulkMotion motion, float sign, float gain)
    {
        var yaw = sign * gain * Vector3.up;
        var lead = new Vector3(1, .85f, .25f);
        var follow = new Vector3(.25f, 1, .55f);
        WholeArc(motion, "head", 17 * yaw, lead);
        WholeArc(motion, "neck", 9 * yaw, lead);
        WholeArc(motion, "spine02", 8 * yaw, follow);
        WholeArc(motion, "spine01", 5 * yaw, follow);
        WholeArc(motion, "waist01", 4 * yaw, new Vector3(.1f, .8f, .6f));
    }

    static void WholeBend(BulkMotion motion, float gain, float depth)
    {
        var pitch = gain * depth * Vector3.right;
        var lower = new Vector3(.7f, 1, .3f);
        var upper = new Vector3(.35f, 1, .55f);
        WholeArc(motion, "waist01", 13 * pitch, lower);
        WholeArc(motion, "spine01", 10 * pitch, upper);
        WholeArc(motion, "spine02", 6 * pitch, upper);
        WholeArc(motion, "neck", -5 * pitch, upper);
        WholeArc(motion, "head", -8 * pitch, upper);
        foreach (var side in new[] { "_L", "_R" })
        {
            WholeArc(motion, "thigh00" + side, -12 * pitch, lower);
            WholeArc(motion, "leg01" + side, 21 * pitch, lower);
            WholeArc(motion, "leg03" + side, -9 * pitch, lower);
        }
    }

    static void WholeHand(BulkMotion motion, string side, float gain, bool point,
                          Vector3 lift, Vector3 close)
    {
        float sign = side == "_R" ? 1f : -1f;
        var up = sign * gain * Vector3.forward;
        WholeArc(motion, "shoulder" + side, 6 * up, lift);
        // Turn the arm forward as the torso turns toward that side.
        var reach = 19 * up - sign * 22 * gain * Vector3.up;
        WholeArc(motion, "arm00" + side, point ? reach : 17 * up, lift);
        WholeArc(motion, "forearm01" + side, (point ? -7 : -29) * sign * gain * Vector3.up, lift);
        WholeArc(motion, "hand" + side, -6 * up, close);
        foreach (var digit in new[] { "thumb", "index", "middle", "ring", "little" })
        {
            if (point && digit == "index") continue;
            for (int joint = 1; joint <= 3; ++joint)
            {
                var curl = digit == "thumb" ? sign * 12 * Vector3.up :
                    -sign * (joint == 2 ? 28 : 19) * Vector3.forward;
                WholeArc(motion, digit + "0" + joint + side, curl, close);
            }
        }
    }

    static IEnumerable<BulkMotion> WholeMotions(int person, OCIChar primary)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        float torso = WholeGain(.2828f, WholeLength(primary, "hips", "neck"));
        var arms = new Dictionary<string, float>();
        foreach (var side in new[] { "_L", "_R" })
            arms[side] = WholeGain(.4628f, WholeLength(primary, "arm00" + side, "forearm01" + side)
                                        + WholeLength(primary, "forearm01" + side, "hand" + side));

        var raise = new Vector3(.6f, 1, .45f);
        var grasp = new Vector3(.1f, 1, .75f);
        foreach (var side in new[] { "_L", "_R" })
        {
            var other = side == "_L" ? "_R" : "_L";
            float sign = side == "_R" ? 1f : -1f;
            var scan = new BulkMotion("whole", "scan" + side);
            WholeTurn(scan, sign, torso);
            yield return scan;

            var point = new BulkMotion("whole", "point" + side);
            WholeTurn(point, sign, torso);
            WholeHand(point, side, arms[side], true, raise, grasp);
            yield return point;

            var grip = new BulkMotion("whole", "grip" + side);
            WholeBend(grip, torso, .35f);
            WholeHand(grip, side, arms[side], false, raise, grasp);
            yield return grip;

            // Transfer the grasp gesture between hands without assuming object contact.
            var transfer = new BulkMotion("whole", "handoff" + side + other[1]);
            WholeTurn(transfer, -sign, torso);
            WholeHand(transfer, side, arms[side], false, new Vector3(1, .8f, .2f), new Vector3(1, .5f, 0));
            WholeHand(transfer, other, arms[other], false, new Vector3(.2f, .8f, 1), new Vector3(0, .5f, 1));
            yield return transfer;
        }
        var bow = new BulkMotion("whole", "bow_recover");
        WholeBend(bow, torso, 1);
        yield return bow;
        var both = new BulkMotion("whole", "lift_both");
        WholeBend(both, torso, .55f);
        foreach (var side in arms.Keys) WholeHand(both, side, arms[side], false, raise, grasp);
        yield return both;
    }
}
