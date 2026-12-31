// Run the checked-out scene.js functions against a minimal DOM, using
// only technical times from the selected scene and the original message.
import fs from "node:fs";
import assert from "node:assert/strict";
import vm from "node:vm";

const dir = new URL("./",import.meta.url);
const read = path => fs.readFileSync(new URL(path,dir),"utf8");
const fixture = JSON.parse(read("preview-times.json"));
const old = read("../../OnionProtocol-Keyframe-beta-(src)/frontend/scene.js");
const fixed = read("scene-preview.js");

function render(code,times,seconds,keys=times.length){
    const start = code.indexOf("  function timecode(");
    const end = code.indexOf("  function portrait(",start);
    assert.ok(end > start && start > 0);
    const elements = new Map();
    function get(id) {
        if (!elements.has(id)) elements.set(id,{
            value:"",parentElement:{},innerHTML:"",
            addEventListener(){},add(){},querySelectorAll(){return [];}
        });
        return elements.get(id);
    }
    const info = {isScene:true,objects:[],timelineTracks:[{name:"Test",times,keyframes:keys}],
        timeline:{duration_known:seconds!==null,duration_seconds:seconds,timeline_present:true,
                  interpolable_count:1,keyframe_count:keys}};
    const noop=()=>"";
    const context={get,Option:class { setAttribute(){} },details:()=>info,
                   escape:String,text:String,symbol:noop,metrics:noop,fields:noop};
    vm.runInNewContext(code.slice(start,end)+"\nrenderTimeline();",context,{timeout:3000});
    const note = get("scene-timeline").innerHTML.includes("预览仅显示部分轨道或关键帧，XML 包含完整数据。");
    const points = (get("scene-trackplot").innerHTML.match(/class="scene-keyframe"/g)||[]).length;
    return {points,note};
}
const before=render(old,fixture.times,fixture.duration);
const after=render(fixed,fixture.times,fixture.duration);
assert.deepEqual(before,{points:43,note:false});
assert.deepEqual(after,{points:43,note:true});
for(const code of [old,fixed]){
    assert.deepEqual(render(code,[0,1,2],2),{points:3,note:false});
    assert.deepEqual(render(code,[0,1,2],null),{points:3,note:false});
    assert.deepEqual(render(code,[0,1,2],2,257),{points:3,note:true});
    assert.deepEqual(render(code,[],1),{points:0,note:false});
}
console.log(JSON.stringify({sample:fixture.scene,track:fixture.track,keys:fixture.times.length,
                           duration:fixture.duration,before,after,controls:8}));