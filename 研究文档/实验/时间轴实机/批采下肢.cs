using System;
using System.Collections.Generic;
using Studio;
using UnityEngine;

public sealed partial class TimelineProbe
{
    // Only the six card slots in the batch 25 manifest. Fitted to weight and
    // lower_rise on both legs. 校验下肢.py recomputes the gains from those logs.
    static void LowerGains(int person, out Vector3 bend, out Vector3 reach)
    {
        bend = reach = Vector3.zero;
        // The same PNG without its ABMX bone modifiers has a different rig.
        if (!BepInEx.Bootstrap.Chainloader.PluginInfos.ContainsKey("KKABMX.Core")) return;
        switch (person)
        {
            case 1:
                bend = new Vector3(.0283632f, .0259635f, .0175350f);
                reach = new Vector3(.0000822f, 0, -.0186823f);
                break;
            case 4:
                bend = new Vector3(-.0506874f, -.0487360f, -.0328632f);
                reach = new Vector3(-.0293460f, 0, .0034183f);
                break;
            case 5:
                // The small vertical term worsened the held-out batch 25 Y residual.
                reach = new Vector3(.1501572f, 0, .0590220f);
                break;
        }
    }

    // Perpendicular component of the lower link in world space. The pole
    // comes from the planned knee so a change of heading rotates the model too.
    static Vector3 LowerTransverse(Vector3[] pose, int hip, Vector3 root, Vector3 ankle, Vector3 pole)
    {
        var knee = ContactPole(pose, hip, root, ankle, pole);
        var thigh = (knee - root).normalized;
        var shin = (ankle - knee).normalized;
        return ContactLength(pose, hip) * Vector3.ProjectOnPlane(shin, thigh);
    }

    static BulkMotion CorrectLower(BulkMotion raw, Vector3[] pose, int person)
    {
        var fixedMotion = new BulkMotion("lower", raw.Name.Substring(0, raw.Name.Length - 4) + "_fix");
        foreach (var pair in raw.Main) fixedMotion.IK(pair.Key, (Vector3[])pair.Value.Clone());
        Vector3 bend, reach;
        LowerGains(person, out bend, out reach);
        if (bend == Vector3.zero && reach == Vector3.zero) return fixedMotion;
        foreach (int hip in new[] { 7, 10 })
        {
            int foot = hip + 2;
            var start = LowerTransverse(pose, hip, pose[hip], pose[foot], Vector3.forward);
            for (int k = 1; k <= 3; ++k)
            {
                var planned = raw.Main[foot][k];
                if (planned.y > .00001f) continue; // retain the swing arc
                var root = pose[hip] + raw.Main[hip][k];
                var pole = pose[hip + 1] + raw.Main[hip + 1][k] - root;
                var offset = planned;
                // Moving an ankle target changes the bend used to predict its error.
                for (int i = 0; i < 5; ++i)
                {
                    var delta = LowerTransverse(pose, hip, root, pose[foot] + offset, pole) - start;
                    offset = planned - Vector3.Scale(bend, delta) - Vector3.Scale(reach, offset - raw.Main[hip][k]);
                }
                fixedMotion.Main[foot][k] = offset;
                fixedMotion.Main[hip + 1][k] = ContactPole(pose, hip, root, pose[foot] + offset, pole) - pose[hip + 1];
            }
        }
        return fixedMotion;
    }

    // Two steps without a reset: lift, land, bring the trailing foot through,
    // then stop with the start stance translated by the full stride.
    static BulkMotion StepAndStop(Vector3[] pose, string name, int lead, Vector3 stride, float leg)
    {
        int trail = lead == 9 ? 12 : 9;
        var motion = new BulkMotion("lower", name + "_raw");
        var centre = (pose[9] + pose[12]) * .5f;
        var lateral = .8f * Vector3.Project(pose[trail] - centre, Vector3.right);
        var sink = .04f * leg * Vector3.down;
        var lift = .075f * leg * Vector3.up;
        var shift = new[] { Vector3.zero, .2f * stride + lateral + sink,
            .5f * stride + .75f * sink, .8f * stride - lateral + sink, stride };
        foreach (int i in new[] { 0, 1, 2, 3, 4, 5, 6, 7, 10 })
            motion.IK(i, (Vector3[])shift.Clone());
        motion.IK(lead, Vector3.zero, .5f * stride + lift, stride, stride, stride);
        motion.IK(trail, Vector3.zero, Vector3.zero, Vector3.zero, .5f * stride + lift, stride);
        foreach (int hip in new[] { 7, 10 })
        {
            var knee = new Vector3[5];
            for (int k = 1; k <= 3; ++k)
            {
                var ankle = pose[hip + 2] + motion.Main[hip + 2][k];
                knee[k] = ContactPole(pose, hip, pose[hip] + shift[k], ankle, Vector3.forward) - pose[hip + 1];
            }
            knee[4] = stride;
            motion.IK(hip + 1, knee);
        }
        return motion;
    }

    static IEnumerable<BulkMotion> LowerPlan(Vector3[] pose)
    {
        float leg = .5f * (ContactLength(pose, 7) + ContactLength(pose, 10));
        var down = leg * Vector3.down;
        var forward = leg * Vector3.forward;
        var shallow = .18f * down - .13f * forward;
        yield return Stance(pose, "lower", "sit_raw", shallow, 2 * shallow, shallow);
        yield return Stance(pose, "lower", "squat_raw", .095f * down, .24f * down, .095f * down);
        foreach (bool right in new[] { false, true })
        {
            string side = right ? "_R" : "_L";
            int foot = right ? 12 : 9;
            var lateral = leg * (right ? Vector3.right : Vector3.left);
            var load = .075f * lateral + .018f * down;
            yield return Stance(pose, "lower", "stand" + side + "_raw", load, load + .04f * down,
                load, right ? 9 : 12, -.11f * lateral, .08f * leg);
            yield return Stance(pose, "lower", "turn" + side + "_raw", .025f * down, .04f * down,
                .025f * down, foot, .07f * forward, .05f * leg, right ? 22 : -22);
            yield return StepAndStop(pose, "side" + side, foot, .16f * lateral, leg);
        }
        yield return StepAndStop(pose, "forward_stop", 12, .23f * forward, leg);
    }

    static IEnumerable<BulkMotion> LowerMotions(int person, OCIChar primary, OCIChar partner)
    {
        if (person < 0 || person >= 6) throw new ArgumentOutOfRangeException("person");
        var pose = ContactPose(primary);
        foreach (var raw in LowerPlan(pose))
        {
            yield return raw;
            yield return CorrectLower(raw, pose, person);
        }
    }
}
