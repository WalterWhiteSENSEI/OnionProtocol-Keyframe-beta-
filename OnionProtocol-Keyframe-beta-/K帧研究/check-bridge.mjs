// Verify the actual Onion consumer and the float32 packet, without a Studio session.
import { readFileSync, writeFileSync } from "node:fs";
import assert from "node:assert/strict";
import { motionSource } from "../../OnionProtocol-Keyframe-beta-(src)/frontend/model-motion.js";
import { makeRig, animation } from "../../OnionProtocol-Keyframe-beta-(src)/frontend/model-renderer.js";
import { Object3D, Quaternion } from "../../OnionProtocol-Keyframe-beta-(src)/frontend/vendor/model/three.js";

const read = path => JSON.parse(readFileSync(new URL(path,import.meta.url),"utf8").replace(/^\uFEFF/,""));
const trace = read("S34-controls.json");
const original = motionSource(read("S34-head-neck.onion.json"));
const paths = read("control-paths.json").fk;
const tracks = trace.tracks.filter(r=>r.scope==="fk_verified");
const base = read("../../GameDate/motion_bridge_master/capture/sessions/7ed246f061b94e33908ab00bff686b1e/snapshots/motion_baseline.json");
const headPath = tracks[1].path.slice("BodyTop/".length);
const clean = s => s.replace(/\[\d+\]/g,"");
const heads = base.bones.filter(b=>clean(b.id).endsWith("/"+headPath));
assert.equal(heads.length,1);
const chain = base.bones.filter(b=>heads[0].id===b.id||heads[0].id.startsWith(b.id+"/"));
chain.sort((a,b)=>a.id.length-b.id.length);
const nodes = chain.map((b,i)=>{
    if(i) assert.equal(b.id.slice(0,b.id.lastIndexOf("/")),chain[i-1].id);
    return {name:clean(b.id).split("/").at(-1),position:b.local_position,
            rotation:b.local_rotation_xyzw,scale:b.local_scale,parent:i-1};
});
const bindingTable=tracks.map((tr,i)=>{
    const hits=paths.filter(p=>p.path===tr.path);
    assert.equal(hits.length,1);
    const index=chain.findIndex(b=>clean(b.id).endsWith("/"+tr.path.slice("BodyTop/".length)));
    assert.ok(index>=0);
    assert.deepEqual(original.bindings[i],[hits[0].crc32,2]);
    return [hits[0].crc32,index];
});
const rigData={body:{nodes,restNodes:nodes},bindingTable};
const rig=makeRig(new Object3D(),rigData);
const play=animation(original,rigData,rig.nodes);
const packet=new Float32Array(play.encode());
assert.deepEqual([...packet.slice(0,5)],[1,2,8,0,0]);
let offset=8+7*packet[1];
const streams=original.stream.map(keys=>{
    const count=packet[offset++];
    assert.equal(count,keys.length);
    return keys.map(()=>{
        const row=Array.from(packet.subarray(offset,offset+5));
        offset+=5;
        return row;
    });
});
assert.equal(offset,packet.length);
const quantized=animation(motionSource({...original,stream:streams}),rigData,rig.nodes);

// Independent two-node Hermite expression using Three.js quaternion interpolation.
const q = raw=>new Quaternion().fromArray(raw).normalize();
function reference(tr,t){
    const k=tr.keys;
    let i=0;
    while(i+1<k.length && k[i+1].t<=t)i++;
    if (t<=k[0].t) return q(k[0].value);
    if (i+1===k.length) return q(k[i].value);
    const a=k[i],b=k[i+1],u=(t-a.t)/(b.t-a.t);
    const m0=a.curve[0][3],m1=a.curve[1][2];
    const alpha=u*(m0+u*((3-2*m0-m1)+u*(m0+m1-2)));
    return q(a.value).slerp(q(b.value),alpha);
}
const deg=(a,b)=>a.angleTo(b)*180/Math.PI;
const times = new Set(tracks.flatMap(tr=>tr.keys.map(k=>k.t)));
for(let i=0;i<trace.duration*240;i++) times.add(i/240);
for(const channel of streams) for(const [t] of channel) {
    times.add(t);
    if(t>0) times.add(t-1e-7);
}
const results=tracks.map(tr=>({joint:tr.joint,rawKeys:tr.keys.length,
    maxOnionDeg:0,maxPacketCoefficientsDeg:0,loopGapDeg:deg(reference(tr,0),reference(tr,trace.duration))}));
for(const t of times){
    const expected=tracks.map(tr=>reference(tr,t));
    for(const [fn,metric] of [[play,"maxOnionDeg"],[quantized,"maxPacketCoefficientsDeg"]]){
        fn(t);
        for(const [i,[,index]] of bindingTable.entries()){
            const {x,y,z,w}=rig.nodes[index].quaternion;
            const actual=new Quaternion(x,-y,-z,w).normalize();
            results[i][metric]=Math.max(results[i][metric],deg(expected[i],actual));
        }
    }
}
assert.equal(play.phase(trace.duration),0);
for (const result of results){
    assert.ok(result.maxOnionDeg<0.01);
    assert.ok(result.maxPacketCoefficientsDeg<0.01);
}
const report={scene:trace.scene,sourceXmlSha256:trace.xml_sha256,mode:"offline",
    timeRange:"[0,93)",testTimes:times.size,gridHz:240,packetBytes:packet.byteLength,
    channels:streams.length,tracks:results};
writeFileSync(new URL("playback-audit.json",import.meta.url),JSON.stringify(report,null,2)+"\n");
console.log(JSON.stringify(report,null,2));
