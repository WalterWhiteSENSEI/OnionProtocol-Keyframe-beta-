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
    sealed class BulkMotion
    {
        public readonly string Group, Name;
        public readonly Dictionary<string, Vector3[]> Rotations = new Dictionary<string, Vector3[]>();
        public readonly Dictionary<int, Vector3[]> Main = new Dictionary<int, Vector3[]>();
        public readonly Dictionary<int, Vector3[]> Partner = new Dictionary<int, Vector3[]>();
        public BulkMotion(string group, string name) { Group = group; Name = name; }
        public void FK(string bone, params Vector3[] values) { Rotations.Add(bone, values); }
        public void IK(int index, params Vector3[] values) { Main.Add(index, values); }
        public void OtherIK(int index, params Vector3[] values) { Partner.Add(index, values); }
    }

    static OCIChar BulkLoad(string folder, string slot, string sex)
    {
        var file = Path.Combine(folder, "UserData/chara/" + sex + "/" + slot + ".png");
        if (!File.Exists(file)) throw new FileNotFoundException(slot);
        return sex == "male" ? (OCIChar)AddObjectMale.Add(file) : AddObjectFemale.Add(file);
    }

    static void BulkFKMode(OCIChar person)
    {
        person.ActiveKinematicMode(OICharInfo.KinematicMode.IK, false, false);
        for (int i = 0; i < person.oiCharInfo.activeFK.Length; ++i)
            person.oiCharInfo.activeFK[i] = new[] { 1, 32, 64, 256 }.Contains((int)FKCtrl.parts[i]);
        person.ActiveKinematicMode(OICharInfo.KinematicMode.FK, true, false);
    }

    sealed class BulkSubject
    {
        public readonly OCIChar Person;
        public readonly OCIChar.BoneInfo[] Bones;
        public readonly OCIChar.IKInfo[] Targets;
        readonly Vector3[] angles, points;

        public BulkSubject(OCIChar person, bool ik)
        {
            Person = person;
            Bones = person.listBones.Where(b => b != null && b.guideObject && b.guideObject.transformTarget &&
                b.guideObject.transformTarget.name.StartsWith("cf_j_", StringComparison.Ordinal) &&
                ((int)b.boneGroup & (1|32|64|256)) != 0).OrderBy(b => b.guideObject.dicKey).ToArray();
            Targets = ik ? Enumerable.Range(0,13).Select(i => BulkIK(person,i)).ToArray() : new OCIChar.IKInfo[0];
            angles = Bones.Select(b => b.guideObject.changeAmount.rot).ToArray();
            points = Targets.Select(v => v.guideObject.changeAmount.pos).ToArray();
        }

        public void Reset()
        {
            if (Targets.Length == 0)
                for (int j = 0; j < Bones.Length; ++j) Bones[j].guideObject.changeAmount.rot = angles[j];
            for (int j = 0; j < Targets.Length; ++j) Targets[j].guideObject.changeAmount.pos = points[j];
        }

        public object Sample()
        {
            var root = Person.guideObject.transformTarget;
            return Record("person", Person.objectInfo.dicKey, "root", Matrix(root.localToWorldMatrix),
                "fk", Bones.Select(b => {
                    var g = b.guideObject;
                    var x = g.transformTarget;
                    return new[] { Vec(g.changeAmount.rot), Vec(x.position), Quat(x.rotation), Quat(x.localRotation) };
                }).ToArray(),
                "ik", Targets.Select(v => new[] { Vec(v.guideObject.changeAmount.pos), Vec(v.targetObject.position),
                    Quat(v.targetObject.rotation), Vec(v.boneObject.position), Quat(v.boneObject.rotation) }).ToArray());
        }
    }

    void BulkDescribe(BulkSubject subject)
    {
        var p = subject.Person;
        var root = p.guideObject.transformTarget;
        Write("bulk_actor", "person", p.objectInfo.dicKey, "shape", p.charInfo.chaFile.custom.body.shapeValueBody,
            "fk_enabled", p.oiCharInfo.enableFK, "ik_enabled", p.oiCharInfo.enableIK,
            "fk_active", p.oiCharInfo.activeFK, "ik_active", p.oiCharInfo.activeIK,
            "bones", subject.Bones.Select(b => Record("name", b.guideObject.transformTarget.name,
                "path", PathOf(b.guideObject.transformTarget, root), "guide", b.guideObject.dicKey,
                "active", b.active, "mask", (int)b.boneGroup,
                "parent", Matrix(b.guideObject.transformTarget.parent.localToWorldMatrix))).ToArray(),
            "targets", subject.Targets.Select(v => Record("bone", v.boneObject.name, "guide", v.guideObject.dicKey,
                "path", PathOf(v.guideObject.transformTarget, root))).ToArray());
    }

    void BulkRotate(string name, Vector3[] offsets)
    {
        var bone = Bone(name);
        var g = bone.guideObject;
        if (!bone.active || !g.enableRot || offsets.Length != 5) throw new InvalidOperationException("Inactive FK " + name);
        GuideObjectManager.Instance.selectObject = g;
        var track = Register(g);
        var start = Quaternion.Euler(g.changeAmount.rot);
        for (int i = 0; i < offsets.Length; ++i)
            track.keyframes.Add(i * .5f, new Timeline.Keyframe(start * Quaternion.Euler(offsets[i]), track,
                AnimationCurve.EaseInOut(0, 0, 1, 1)));
        Write("bulk_rotation", "person", actor.objectInfo.dicKey, "bone", name, "guide", g.dicKey,
            "initial", Quat(start), "model", track.id, "keys", Keys(track));
    }

    void BulkSample(string stage, BulkSubject[] people)
    {
        Write("bulk_sample", "stage", stage, "clock", Clock.playbackTime, "playing", Clock.isPlaying,
            "tracks", registry.Count, "actors", people.Select(p => p.Sample()).ToArray());
    }

    IEnumerable<object> BulkPerform(BulkMotion motion, BulkSubject[] people)
    {
        int count = motion.Rotations.Count + motion.Main.Count + motion.Partner.Count;
        Write("bulk_begin", "group", motion.Group, "name", motion.Name, "tracks", count);
        BulkSample("before", people);
        if (count < 1 || Clock.isPlaying || registry.Count != 0)
            throw new InvalidOperationException("Expected stopped and empty Timeline");
        foreach (var person in people)
        {
            var targets = person.Person == actor ? motion.Main : motion.Partner;
            if (person.Person != actor && targets.Count == 0) continue;
            App.Instance.treeNodeCtrl.SelectSingle(person.Person.treeNodeObject, true);
            for (int i = 0; i < 5; ++i) yield return null;
            yield return end;
            if (person.Person == actor)
                foreach (var item in motion.Rotations) BulkRotate(item.Key, item.Value);
            foreach (var item in targets) BulkPosition(person.Person, item.Key, item.Value);
        }
        GuideObjectManager.Instance.selectObject = null;
        App.Instance.treeNodeCtrl.SelectSingle(null, true);
        if (registry.Count != count) throw new InvalidOperationException("Wrong track count");
        Clock.Seek(0);
        for (int i = 0; i < 6; ++i) yield return null;
        yield return end;
        BulkSample("start", people);
        int frames = 0;
        float timeout = Time.realtimeSinceStartup + 25;
        Clock.Play();
        do
        {
            yield return null;
            yield return end;
            if (!Clock.isPlaying || Time.realtimeSinceStartup > timeout || Cancelled())
                throw new InvalidOperationException("Interrupted bulk playback");
            BulkSample("playing", people);
            if (motion.Group == "interact") ObserveInteraction(motion);
            ++frames;
        } while (Clock.playbackTime < 2f);
        Clock.Pause();
        BulkSample("after", people);
        RestoreTimeline();
        foreach (var person in people) person.Reset();
        for (int i = 0; i < 7; ++i) yield return null;
        yield return end;
        BulkSample("restored", people);
        Write("bulk_end", "name", motion.Name, "group", motion.Group, "frames", frames, "tracks", registry.Count);
    }

    IEnumerable<BulkMotion> SelectedClips(string group)
    {
        var table = new Dictionary<string, BulkMotion>();
        var ordered = new List<BulkMotion>();
        foreach (var row in File.ReadAllLines(Path.Combine(directory, "tracks.txt")))
        {
            var fields = row.Split(' ');
            if (fields.Length != 20) throw new FormatException("Replay fields");
            var name = fields[0];
            BulkMotion motion;
            if (!table.TryGetValue(name, out motion))
            {
                motion = new BulkMotion(group, name);
                table.Add(name, motion);
                ordered.Add(motion);
            }
            int slot = int.Parse(fields[1]), index = int.Parse(fields[2]);
            if (slot != 0 && slot != 1) throw new FormatException("Replay actor");
            var ik = BulkIK(slot == 0 ? actor : peer, index);
            if (ik.boneObject.name != fields[3] || ik.targetObject.name != fields[4])
                throw new InvalidOperationException("Replay binding changed");
            var numbers = fields.Skip(5).Select(s => float.Parse(s, System.Globalization.CultureInfo.InvariantCulture)).ToArray();
            if (numbers.Any(x => float.IsNaN(x) || float.IsInfinity(x)))
                throw new FormatException("Replay data");
            var keys = new Vector3[5];
            for (int k = 0; k < 5; k++) keys[k] = new Vector3(numbers[k*3], numbers[k*3+1], numbers[k*3+2]);
            if (slot == 0) motion.IK(index, keys);
            else motion.OtherIK(index, keys);
        }
        return ordered;
    }

    IEnumerable<object> BulkTrial()
    {
        var args = File.ReadAllLines(Path.Combine(directory, "bulk.txt"));
        int person = int.Parse(args[0]);
        string part = args[1];
        bool contact = part == "contact" || part == "interact" || part == "replay";
        bool ik = contact || part == "lower" || part == "native" || part == "sync" || part == "refine" || part == "shoulder";
        try
        {
            actor = BulkLoad(directory, "primary", args[2]);
            if (contact)
            {
                peer = BulkLoad(directory, "partner", args[3]);
                peer.guideObject.changeAmount.pos = new Vector3(.94f, 0, 0);
            }
            var cast = contact ? new[] { actor, peer } : new[] { actor };
            for (int i = 0; i < 60; ++i) yield return null;
            foreach (var p in cast)
            {
                if (ik) BulkIKMode(p);
                else BulkFKMode(p);
            }
            for (int i = 0; i < 45; ++i) yield return null;
            yield return end;
            var people = cast.Select(p => new BulkSubject(p, ik)).ToArray();
            foreach (var p in people) BulkDescribe(p);
            IEnumerable<BulkMotion> plan;
            switch (part)
            {
                case "replay": plan = SelectedClips("interact"); break;
                case "refine": case "shoulder": plan = SelectedClips(part); break;
                case "interact": plan = InteractMotions(person, actor, peer); break;
                case "sync":
                case "native":
                    var native = new List<BulkMotion>();
                    foreach (var step in NativePlan(native)) yield return step;
                    // Returning from the asynchronous file wait can leave us in Update.
                    // Sample only after the IK pass, same phase as all subsequent groups.
                    yield return end;
                    plan = part == "sync" ? native.Take(1) : native;
                    break;
                case "whole": plan = WholeMotions(person, actor); break;
                case "lower": plan = LowerMotions(person, actor, null); break;
                case "body": plan = BulkBody(person); break;
                case "arm": plan = BulkArms(person); break;
                case "compat": plan = BulkCompat(person); break;
                case "contact": plan = BulkContact(person, actor, peer); break;
                default: throw new InvalidOperationException("Unknown capture part");
            }
            var motions = plan.ToList();
            foreach (var motion in motions)
                foreach (var step in BulkPerform(motion, people)) yield return step;
        }
        finally { ClearJoint(null); }
        for (int i = 0; i < 8; ++i) yield return null;
        yield return end;
    }
}
