import {strict as assert} from "node:assert";
import {readFileSync} from "node:fs";
import {settings, graph, nextMoment, checkMoments, maxSeconds, memoryWarning,
  restoreTiming, supportedFrames, dimensions, syncChoice, matchesFormat, sizes} from "../web/profiles.js";

const t = JSON.parse(readFileSync(new URL("../web/en.json",import.meta.url)));
const draft = {mode:"pika",gpu:12,format:"9:16",size:"medium",seconds:5,expert:{},
  loras:[],speech:"",action:"Walk.",photo:"first.png",lastPhoto:"last.png",timedPhotos:[]};
assert.equal(dimensions(settings(draft)),"576×1024 · 0.59 MP");
assert.equal(dimensions(settings({...draft,format:"16:9",gpu:24,size:"large"})),"1184×672 · 0.80 MP");
// Resolve all three standard sizes and both high-memory presets for each format.
for (const format of Object.keys(sizes)) {
  for (const [gpu,size] of [[16,"small"],[16,"medium"],[16,"large"],[24,"large"],[24,"xl"]]) {
    const preset = settings({...draft,gpu,format,size});
    assert.ok(matchesFormat(preset,format),format+" "+dimensions(preset));
    const expert = {width:preset.width,height:preset.height};
    const button = {setAttribute(key,state) { this[key]=state; }};
    syncChoice(button,{...draft,gpu,format,size,expert},"format",format,t);
    // Custom's existing area cap changes 1024 square to 1024 by 992.
    assert.equal(button["aria-pressed"],String(!(expert.width===1024 && expert.height===1024)));
  }
}
for (const width of [97,103]) assert.ok(matchesFormat({width,height:100},"1:1"));
for (const width of [96,104]) assert.ok(!matchesFormat({width,height:100},"1:1"));
for (const [format,expert,expected] of [
  ["9:16",{},true], ["9:16",{width:576,height:1024},true],
  ["9:16",{width:1216,height:672},false], ["16:9",{width:1216,height:672},true],
  ["16:9",{width:1024,height:1024},false],
  ["16:9",{width:1024,height:576},true], ["1:1",{width:641,height:640},true],
  ["2:3",{width:640,height:960},true]
]) {
  const button = {setAttribute(key,state) { this[key]=state; }};
  syncChoice(button,{...draft,format,expert},"format",format,t);
  assert.equal(button["aria-pressed"],String(expected));
}
for (let frame=73;frame<345;frame+=17) {
  assert.equal(supportedFrames(frame+8.49),frame);
  assert.equal(supportedFrames(frame+8.5),frame+17);
}
for (const gpu of [8,12,16,24,32]) {
  for (const [seconds,frames] of [[1,73],[3,73],[4,90],[5,124],[6,141],[7,175],
    [8,192],[9,209],[10,243],[12,294],[14,328],[maxSeconds,345],[90,345]]) {
    const s = settings({...draft,gpu,seconds});
    assert.equal(s.length,frames);
    assert.equal(memoryWarning(s),gpu<=16 && seconds>7);
  }
  for (const [length,expected] of [[0,73],[73,73],[245,243],[345,345],[400,345]])
    assert.equal(settings({...draft,gpu,expert:{length}}).length,expected);
}
const old = {...draft,gpu:24,seconds:14};
assert.equal(settings(restoreTiming(old)).length,345);
assert.equal(settings(restoreTiming({...old,nearestFrames:true})).length,328);
assert.equal(settings(restoreTiming({...old,expert:{length:209}})).length,209);
assert.equal(settings(restoreTiming({...draft,length:175})).length,175);
for (const mode of ["fast","pika","quality"]) {
  const s = settings({...draft,mode,seconds:maxSeconds,continuedFrom:{file:"previous.mp4",id:"a"},
    recording:{file:"voice.wav",duration:13},timedPhotos:[{file:"late.png",time:13.9}]});
  assert.ok(!checkMoments(s,t).error);
  assert.ok(checkMoments({...s,timedPhotos:[{time:14.4}]},t).error);
  assert.equal(checkMoments({...s,timedPhotos:[{time:344/24}]},t).error,t.timeLast);
  assert.equal(nextMoment({...s,timedPhotos:[]}),7.2);
  const g = graph(s,"Director");
  assert.equal(g[10].inputs.length,345);
  assert.equal(g.moment0.inputs.frame_idx,334);
  assert.equal(g.fitted.inputs.duration,14.375);
  assert.equal(g.silence.inputs.duration,14.375);
  assert.equal(g.lockMask.inputs.width,575);
  assert.deepEqual(g[10].inputs.first_frame,["9",0]);
  assert.equal(settings(restoreTiming(s)).length,345);
}
console.log("Duration bounds, rounding, saved settings, guidance and locked audio OK");
