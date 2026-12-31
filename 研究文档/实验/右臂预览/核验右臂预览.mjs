// Run with Node from this file's location. Reads only the existing KKAI offline capture.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync, writeFileSync} from "node:fs";
import {makeRig, applyStudioPose, animation} from "../../../OnionProtocol-Keyframe-beta-(src)/frontend/model-renderer.js";
import {libraryMotion, motionSource} from "../../../OnionProtocol-Keyframe-beta-(src)/frontend/model-motion.js";
import {Object3D, Quaternion, Vector3} from "../../../OnionProtocol-Keyframe-beta-(src)/frontend/vendor/model/three.js";

const root = new URL("../../", import.meta.url);
const bytes = path => readFileSync(new URL(path, root));
const parse = buffer => JSON.parse(buffer.toString("utf8").replace(/^\uFEFF/, ""));
const audit = parse(bytes("实验数据/数据/原生时间轴/报告.json"));
const plan = parse(bytes("实验数据/数据/原生时间轴/原生候选.json"));
assert.equal(plan.executable, false);
assert.equal(plan.rig.session, audit.session);
assert.match(audit.session, /^[0-9a-f]{32}$/);
const raw = bytes("实验数据/实机采集/05 运动桥接/capture/sessions/" + audit.session + "/snapshots/motion_baseline.json");
assert.equal(createHash("sha256").update(raw).digest("hex"), plan.rig.snapshot_sha256);
const baseline = parse(raw);
assert.equal(baseline.snapshot_id, plan.rig.snapshot);
const allowed = ["cf_j_arm00_R", "cf_j_forearm01_R", "cf_j_hand_R"];
const nameOf = id => id.split("/").pop().replace(/\[\d+\]$/, "");
assert.deepEqual(plan.tracks.map(t => nameOf(t.bone_id)), allowed);

// Use complete captured paths to select the wrist and every ancestor.
const wristID = plan.tracks[2].bone_id;
const chain = baseline.bones.filter(bone => wristID === bone.id || wristID.startsWith(bone.id + "/"));
chain.sort((a,b) => a.id.length - b.id.length);
const nodes = chain.map((bone, index) => {
    if (index) assert.equal(bone.id.slice(0,bone.id.lastIndexOf("/")), chain[index-1].id);
    return {
        name: nameOf(bone.id), parent: index - 1,
        position: bone.local_position, rotation: bone.local_rotation_xyzw, scale: bone.local_scale
    };
});
for (const track of plan.tracks) {
    assert.equal(track.model_hint, "guideObjectRot");
    assert.ok(chain.some(bone => bone.id === track.bone_id));
    assert.equal(nodes.filter(n => n.name === nameOf(track.bone_id)).length, 1);
    assert.equal(track.keys.length, audit.key_count);
    assert.ok(track.keys.every(key => key.outgoing_curve === "linear"));
}
const scene = new Object3D();
const body = {body: {nodes}};
const rig = makeRig(scene, body);
const wrist = rig.names.get(allowed[2]);
const xyz = new Vector3();
function sampleWrist() {
    scene.updateMatrixWorld(true);
    wrist.getWorldPosition(xyz);
    // Onion mirrors native X in Three.js. KKAI's convention swaps native Y and Z.
    return new Vector3(-xyz.x, xyz.z, xyz.y);
}
function distance(target) {
    return sampleWrist().distanceTo(new Vector3().fromArray(target));
}
const keyQuaternions = plan.tracks.map(() => []);
let maxKeyDifference = 0;
let maxAngleDeg = 0;
for (const [index,key] of plan.tracks[0].keys.entries()) {
    const rotations = plan.tracks.map(track => {
        assert.equal(track.keys[index].time_s, key.time_s);
        return {name: nameOf(track.bone_id), rot: track.keys[index].raw_xyz_deg};
    });
    const pose = libraryMotion({source:{static:true, time:key.time_s, rotations}});
    assert.equal(applyStudioPose(pose, body, rig), allowed.length);
    const reference = audit.rows.find(row => Math.abs(row.time_s - key.time_s) < 1e-10);
    assert.ok(reference);
    maxKeyDifference = Math.max(maxKeyDifference, distance(reference.native_wrist));
    for (const [i,track] of plan.tracks.entries()) {
        const actual = rig.names.get(allowed[i]).quaternion.clone();
        const [x,y,z,w] = track.keys[index].rotation_xyzw;
        const expected = new Quaternion(x,-y,-z,w).normalize();
        const delta = expected.invert().multiply(actual);
        const angle = 2 * Math.atan2(Math.hypot(delta.x,delta.y,delta.z),Math.abs(delta.w));
        maxAngleDeg = Math.max(maxAngleDeg, angle * 180 / Math.PI);
        keyQuaternions[i].push(actual);
    }
}

// This comparison uses explicit shortest-path slerp on the imported keys.
// It does not exercise Unity playback or the default dense AnimationClip sampler.
let maxSampleDifference = 0;
const values = [];
const rate = 100;
assert.equal(audit.rows.length, rate+1);
for (const row of audit.rows) {
    assert.ok(Math.abs(row.time_s * rate - values.length / 12) < 1e-9);
    const keys = plan.tracks[0].keys;
    const end = keys.findIndex((key,i) => i > 0 && key.time_s >= row.time_s - 1e-12);
    assert.ok(end >= 1 && row.time_s >= keys[0].time_s);
    const t = (row.time_s - keys[end-1].time_s) / (keys[end].time_s - keys[end-1].time_s);
    for (const [i,frames] of keyQuaternions.entries()) {
        const rotation = rig.names.get(allowed[i]).quaternion;
        rotation.slerpQuaternions(frames[end-1], frames[end], Math.min(1,Math.max(0,t)));
        const {x, y, z, w} = rotation;
        values.push(x, -y, -z, w);
    }
    maxSampleDifference = Math.max(maxSampleDifference, distance(row.native_wrist));
}
// CRC32 of the three full, relative body paths. Cross-checked against
// character_core.rig.Tree.binding_table() from the local KK body prefab.
const pathHashes = [2367934743, 1140841689, 2474537456];
const bindings = pathHashes.map(hash => [hash, 2]);
const bindingTable = plan.tracks.map((track,i) => [
    pathHashes[i], chain.findIndex(bone => bone.id === track.bone_id)
]);
const document = JSON.stringify({
    bindings, speed:1, start:0, duration:1, stream:[], constant:[],
    dense:{frames:audit.rows.length, count:12, rate, begin:0, values}
});
const sampleFile = new URL("./右臂动作.onion.json",import.meta.url);
const source = motionSource(JSON.parse(document));
const sample = animation(source, {bindingTable, body:{nodes, restNodes:nodes}}, rig.nodes);
let maxImportDifference = 0;
for (const row of audit.rows) {
    sample(row.time_s);
    maxImportDifference = Math.max(maxImportDifference, distance(row.native_wrist));
}
const packet = new Float32Array(sample.encode());
assert.equal(packet[0],1);
assert.equal(packet[1],allowed.length);
assert.equal(packet.length,8 + 7 * allowed.length + values.length);
assert.ok(maxImportDifference < 1e-5);
console.log(JSON.stringify({
    sampleType:"offline_only", nodes:nodes.length, tracks:allowed, keyInstants:audit.key_count,
    samples:audit.rows.length, maxKeyRotationDifferenceDeg:maxAngleDeg,
    maxKeyWristDifferenceU:maxKeyDifference, maxSampleWristDifferenceU:maxSampleDifference,
    maxOnionImportWristDifferenceU:maxImportDifference, encodedBytes:packet.byteLength
}, null, 2));
assert.ok(maxAngleDeg < 1e-5 && maxKeyDifference < 1e-5 && maxSampleDifference < 1e-5);
if (process.argv.includes("--export")) {
    writeFileSync(sampleFile, document + "\n", {flag:"wx"});
} else {
    assert.deepEqual(JSON.parse(readFileSync(sampleFile, "utf8")), source);
}

