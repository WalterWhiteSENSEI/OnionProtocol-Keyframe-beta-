using System;
using System.Collections.Generic;
using UnityEngine;

public sealed partial class TimelineProbe
{
    // The axes here are local rotation inputs. Position and orientation are measured by the probe.
    static BulkMotion BodySweep(string group, string name, string firstBone, Vector3 first,
                                string secondBone, Vector3 second, bool reverse = false)
    {
        var motion = new BulkMotion(group, name);
        float a = reverse ? 1f : .65f;
        float b = reverse ? 0f : 1f;
        float c = reverse ? -1f : .35f;
        motion.FK(firstBone, Vector3.zero, a * first, b * first, c * first, Vector3.zero);
        motion.FK(secondBone, Vector3.zero, a * second, b * second, c * second, Vector3.zero);
        return motion;
    }

    static BulkMotion FingerSequence(string side, bool thumb)
    {
        var motion = new BulkMotion("finger", (thumb ? "thumb_index" : "four_digit_wave") + side);
        var fingers = thumb ? new[] { "thumb", "index" } : new[] { "index", "middle", "ring", "little" };
        float sign = side == "_R" ? -1f : 1f;
        for (int i = 0; i < fingers.Length; ++i)
        {
            float delay = (float)i / (fingers.Length - 1);
            for (int segment = 1; segment <= 3; ++segment)
            {
                string bone = "cf_j_" + fingers[i] + "0" + segment + side;
                var bend = fingers[i] == "thumb" ? new Vector3(3, sign * 7, sign * 5) :
                    Vector3.forward * (sign * (segment == 2 ? 24 : 15));
                motion.FK(bone, Vector3.zero, bend * (1f - delay), bend, bend * delay, Vector3.zero);
            }
        }
        return motion;
    }

    static IEnumerable<BulkMotion> BulkBody(int person)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        var x = Vector3.right;
        var y = Vector3.up;
        var z = Vector3.forward;
        // In each set of three actors two get the tilt test and one gets a bilateral leg test.
        yield return BodySweep("head", "nod", "cf_j_neck", 6*x, "cf_j_head", 10*x);
        yield return BodySweep("head", "turn", "cf_j_neck", 9*y, "cf_j_head", 15*y, true);
        if (person % 3 != 2)
            yield return BodySweep("head", "tilt", "cf_j_neck", 4*z, "cf_j_head", 8*z, true);

        const string lower = "cf_j_spine01", upper = "cf_j_spine02";
        yield return BodySweep("spine", "bend", lower, 9*x, upper, 6*x);
        yield return BodySweep("spine", "turn", lower, 7*y, upper, 11*y, true);
        yield return BodySweep("spine", "lean", lower, 5*z, upper, 8*z, true);
        yield return BodySweep("spine", "counter_turn", lower, 6*y + 3*x, upper, -9*y);

        const string hips = "cf_j_hips", waist = "cf_j_waist01";
        yield return BodySweep("pelvis", "pitch", hips, 7*x, waist, -5*x, true);
        yield return BodySweep("pelvis", "yaw", hips, 10*y, waist, -7*y, true);
        yield return BodySweep("pelvis", "roll", hips, 6*z, waist, -4*z, true);
        yield return BodySweep("pelvis", "diagonal", hips, 6*x + 4*z, waist, -5*y);

        foreach (string side in new[] { "_R", "_L" })
        {
            float sign = side == "_R" ? 1f : -1f;
            string thigh = "cf_j_thigh00" + side;
            string knee = "cf_j_leg01" + side;
            yield return BodySweep("leg", "lift" + side, thigh, -24*x, knee, 36*x);
            yield return BodySweep("leg", "outward" + side, thigh, sign*12*z - 5*x, knee, 12*x);
            yield return BodySweep("foot", "pitch" + side, "cf_j_leg03" + side, 10*x,
                "cf_j_toes" + side, -8*x, true);
            yield return BodySweep("foot", "roll" + side, "cf_j_leg03" + side, sign*6*z,
                "cf_j_toes" + side, sign*4*y, true);
            yield return FingerSequence(side, true);
            yield return FingerSequence(side, false);
        }
        var bend = new BulkMotion("leg", "bilateral_bend");
        foreach (string side in new[] { "_R", "_L" })
        {
            bend.FK("cf_j_thigh00" + side, Vector3.zero, -8*x, -20*x, -8*x, Vector3.zero);
            bend.FK("cf_j_leg01" + side, Vector3.zero, 16*x, 40*x, 16*x, Vector3.zero);
        }
        yield return bend;
        if (person % 3 == 2)
            yield return BodySweep("leg", "opposite_swing", "cf_j_thigh00_R", -12*x, "cf_j_thigh00_L", 12*x, true);
    }

    static void ArmSequence(BulkMotion motion, string side, bool raised, bool late)
    {
        float sign = side == "_R" ? 1f : -1f;
        var elevation = sign * Vector3.forward;
        var elbowAxis = -sign * Vector3.up;
        // Same non-neutral upper arm and elbow inputs as the shoulder handoff experiment.
        var shoulderStart = raised ? elevation * (side == "_R" ? 15 : 10) : Vector3.zero;
        var elbowStart = raised ? 12 * elbowAxis : Vector3.zero;
        var upperStart = shoulderStart - .5f * elbowStart;
        float earlyRise = late ? 5 : 22;
        float lateRise = late ? 22 : 5;
        motion.FK("cf_j_shoulder" + side, Vector3.zero, elevation * (.25f * earlyRise),
            elevation * 3, elevation * (.25f * lateRise), Vector3.zero);
        motion.FK("cf_j_arm00" + side, upperStart, earlyRise * elevation - 6 * elbowAxis,
            13 * elevation - 15 * elbowAxis, lateRise * elevation - 9 * elbowAxis, upperStart);
        motion.FK("cf_j_forearm01" + side, elbowStart, 12 * elbowAxis,
            30 * elbowAxis, 18 * elbowAxis, elbowStart);
        motion.FK("cf_j_hand" + side, Vector3.zero, 5 * elevation, sign * 10 * Vector3.right,
            -6 * elevation, Vector3.zero);
    }

    static IEnumerable<BulkMotion> BulkArms(int person)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        foreach (bool raised in new[] { false, true })
        {
            string start = raised ? "_raised" : "_neutral";
            foreach (string side in new[] { "_R", "_L" })
            {
                var single = new BulkMotion("arm", "single" + side + start);
                ArmSequence(single, side, raised, false);
                yield return single;
            }
            var paired = new BulkMotion("arm", "paired" + start);
            ArmSequence(paired, "_R", raised, false);
            ArmSequence(paired, "_L", raised, false);
            yield return paired;
            var alternate = new BulkMotion("arm", "alternating" + start);
            ArmSequence(alternate, "_R", raised, false);
            ArmSequence(alternate, "_L", raised, true);
            yield return alternate;
        }
    }

    // Use the same twelve bindings and timing in both plugin environments for each paired case.
    static IEnumerable<BulkMotion> BulkCompat(int person)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        foreach (string side in new[] { "_R", "_L" })
        {
            string opposite = side == "_R" ? "_L" : "_R";
            float sign = side == "_R" ? 1f : -1f;
            var zero = Vector3.zero;
            var x = Vector3.right;
            var turn = sign * Vector3.up;
            var bend = -sign * Vector3.forward;
            foreach (bool cross in new[] { false, true })
            foreach (bool raised in new[] { false, true })
            {
                string leg = cross ? opposite : side;
                string name = (cross ? "cross" : "same") + side + (raised ? "_raised" : "_neutral");
                var motion = new BulkMotion("compat", name);
                ArmSequence(motion, side, raised, cross);
                motion.FK("cf_j_neck", zero, 4*turn, 6*turn, 2*turn, zero);
                motion.FK("cf_j_head", zero, 8*turn, 6*x, -4*turn, zero);
                motion.FK("cf_j_index01" + side, zero, 5*bend, 14*bend, 9*bend, zero);
                motion.FK("cf_j_index02" + side, zero, 6*bend, 21*bend, 10*bend, zero);
                motion.FK("cf_j_thumb01" + opposite, zero, 3*turn, 7*turn, 2*turn, zero);
                motion.FK("cf_j_waist01", zero, -3*turn, -5*turn, -2*turn, zero);
                motion.FK("cf_j_thigh00" + leg, zero, -6*x, -14*x, -9*x, zero);
                motion.FK("cf_j_leg01" + leg, zero, 12*x, 24*x, 18*x, zero);
                yield return motion;
            }
        }
    }
}
