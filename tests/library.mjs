import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { graph, settings, redoSettings } from "../web/profiles.js";

const source = readFileSync(new URL("../web/library.js", import.meta.url), "utf8");
const t = JSON.parse(readFileSync(new URL("../web/en.json", import.meta.url)));
const stub = "const api = { addEventListener() {}, apiURL: s => s };";
const { createLibrary, clipStats } = await import("data:text/javascript;base64," +
  Buffer.from(source.replace(/^import .*?;/, stub)).toString("base64"));

const clip = {settings:{width:576,height:1024,length:243,fps:24}};
assert.equal(clipStats(clip,466),"576×1024 · 10.1 s · 7:46");
assert.equal(clipStats(clip),"576×1024 · 10.1 s");
const buttons = new Map();
let checkbox, status;
function el(parent, tag, textContent) {
  const element = {
    textContent, dataset:{}, style:{setProperty() {}}, children:[],
    querySelectorAll() { return this.children; }, replaceChildren() { this.children = []; },
    setAttribute(key,value) { if (key === "role" && value === "status") status = this; },
    pause() {}, showModal() {}, close() {}, play() { return Promise.resolve(); }
  };
  if (tag === "button") buttons.set(textContent,element);
  if (textContent === t.shortenStillPause) checkbox = parent.children[0];
  parent?.children?.push(element);
  return element;
}
const a = {file:"a.mp4",settings:{mode:"fast"}};
const b = {file:"b.mp4",revision:"789",settings:{mode:"pika"},canJoin:true};
const output = {file:"b Joined.mp4",joined:true,settings:{clipName:"b Joined",fps:24}};
const items = [a,b];
const noop = () => {};
let selected, submission, joins = 0;
const library = createLibrary({
  t, el, main:{}, ui:{}, read:noop, remember:noop, clearError:noop, isBusy:()=>false,
  fail:e=>{throw e;},
  submit:(kind,item)=>{submission = [kind,item.file,item.options?.method];},
  write(key,file) { if (key === ".selected") selected = file; },
  async request(path,body) {
    if (path.endsWith("/clips")) return {items,seed:{}};
    if (path.endsWith("/clips?preferred=b%20Joined.mp4")) return {items,seed:{}};
    assert.equal(path,"/bravikron/h3-director/join");
    const expected = {file:"b.mp4",revision:"789"};
    if (joins && joins !== 3) expected.shortenStillPause = true;
    assert.deepEqual(body,expected);
    if (!joins) items.unshift(output);
    else output.shortenedFrames = joins === 1 ? 24 : 0;
    joins++;
    return {file:output.file,reused:joins >= 3};
  }
});
const button = buttons.get("Join");
await library.refresh(a.file);
assert.equal(button.hidden,true);
await library.refresh(b.file);
assert.equal(button.hidden,false);
buttons.get(t.redo).onclick();
assert.deepEqual(submission,["redo","b.mp4",undefined]);
assert.equal(checkbox.checked,false);
await Promise.all([button.onclick(),button.onclick()]);
assert.equal(joins,1);
assert.equal(selected,output.file);
assert.equal(button.hidden,true);
assert.equal(buttons.get(t.use).disabled,true);
assert.equal(buttons.get(t.redo).disabled,true);
assert.equal(buttons.get(t.continue).disabled,true);
assert.equal(buttons.get(t.upscale).disabled,false);
buttons.get(t.upscale).onclick();
assert.equal(buttons.get(t.ai).disabled,true);
buttons.get(t.startUpscale).onclick();
assert.deepEqual(submission,["upscale",output.file,"quick"]);
assert.equal(status.textContent,t.continueOriginal);
await library.refresh(b.file);
checkbox.checked = true;
await button.onclick();
assert.equal(status.textContent,"Shortened by 1.00 s (24 frames).\n"+t.continueOriginal);
await library.refresh(b.file);
assert.equal(checkbox.checked,false);
checkbox.checked = true;
await button.onclick();
assert.equal(status.textContent,t.noPauseReused+"\n"+t.continueOriginal);
await library.refresh(b.file);
await button.onclick();
assert.equal(status.textContent,t.alreadyJoined+"\n"+t.continueOriginal);
assert.equal(selected,output.file);
for (const mode of ["fast","pika","quality"]) {
  const draft = {mode,photo:"start.png",gpu:16,size:"small",seconds:5,format:"16:9",
    seed:1,action:"Walk.",speech:"",loras:[],expert:{},timedPhotos:[]};
  const linked = settings({...draft,continuedFrom:{file:a.file,revision:"123"}});
  assert.equal(linked.continuedFrom.file,a.file);
  for (const locked of [true,false]) {
    const saved = {...linked,id:"old",locked,groupId:"group",variation:2,variations:4,steps:19};
    const seeds = [1,2];
    const retry = redoSettings(saved,draft,"new",()=>seeds.shift());
    assert.equal(retry.seed,locked ? 1 : 2);
    assert.deepEqual(retry.continuedFrom,linked.continuedFrom);
    assert.equal(retry.photo,saved.photo);
    assert.equal(retry.steps,19);
    assert.equal(retry.id,"new");
    assert.equal(retry.variations,1);
    assert.equal(retry.groupId,undefined);
    assert.equal(saved.seed,1);
  }
  assert.deepEqual(graph(linked,"Director"),graph(settings(draft),"Director"));
}
console.log("Join visibility, double-click guard, output selection and all three graphs OK");
