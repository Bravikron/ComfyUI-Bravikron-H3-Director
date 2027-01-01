import { createDownloads } from "./downloads.js";
import { createWriter } from "./writer.js";
import { readyPrompt, missingTriggers, addTrigger, sizes, modes, settings, profileControls, graph, cleanClipName, byTime, nextMoment, checkMoments,
  dimensions, syncChoice, maxSeconds, memoryWarning, restoreTiming, redoSettings, fallback, contextFrames, internalFrames, lastWords } from "./profiles.js";
import { clipSettings } from "./clip_settings.js";
import { createLibrary } from "./library.js";
import { getText, cancelText } from "./get_text.js";
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const type = "BravikronH3Director";
// Register before any dialog opens. Outside the shadow tree event.target is the host.
const directorDialogs = new WeakMap();
function protectTyping(event) {
  if (event.ctrlKey || event.altKey || event.metaKey || event.getModifierState("AltGraph") ||
      event.isComposing || event.keyCode === 229 || !/^[^\p{C}]$/u.test(event.key)) return;
  const field = event.composedPath()[0];
  const ui = field?.getRootNode?.();
  if (!directorDialogs.get(ui)?.open || ui.activeElement !== field) return;
  if (field instanceof HTMLTextAreaElement || field.isContentEditable ||
      (field instanceof HTMLInputElement && ["text","search","number","email","url","tel","password"].includes(field.type)))
    event.stopImmediatePropagation();
}
for (const name of ["keydown","keypress"])
  window.addEventListener(name,protectTyping,true);

const labels = fetch(new URL("./en.json", import.meta.url),{cache:"no-store"}).then(r => r.json());
const models = {
  unet: ["diffusion_models", "minimax_h3_fl2va_pruned_w6a8.safetensors"],
  clip: ["text_encoders", "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"],
  video: ["vae", "minimax_h3_video_vae_int8_convrot.safetensors"],
  audio: ["vae", "minimax_h3_audio_vae_fp32.safetensors"],
  flex_fl_lora: ["loras", "pika_h3_flex_fl2va_v1_bf16.safetensors"],
  turbo: ["loras", "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"]
};
const newSeed = () => crypto.getRandomValues(new Uint32Array(1))[0];
async function request(path, body) {
  const options = {cache:"no-store"};
  if (body) {
    options.method = "POST";
    if (body instanceof FormData) options.body = body;
    else {
      options.headers = {"Content-Type":"application/json"};
      options.body = JSON.stringify(body);
    }
  }
  const response = await api.fetchApi(path, options);
  const raw = await response.text();
  if (!response.ok) {
    let message = response.status + " " + raw;
    if (path === "/bravikron/h3-director/join" && response.headers.get("content-type")?.includes("application/json"))
      message = JSON.parse(raw).error || message;
    throw Object.assign(new Error(message), {http:response.status});
  }
  return raw ? JSON.parse(raw) : null;
}

function uuid() {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 15) | 64;
  b[8] = (b[8] & 63) | 128;
  const h = Array.from(b, n => n.toString(16).padStart(2,"0")).join("");
  return [h.slice(0,8),h.slice(8,12),h.slice(12,16),h.slice(16,20),h.slice(20)].join("-");
}

function director(t) {
  const box = document.createElement("dialog");
  document.body.append(box);
  const root = document.createElement("div");
  box.append(root);
  const ui = root.attachShadow({mode:"open"});
  directorDialogs.set(ui,box);
  // Outside the shadow tree ComfyUI sees the host instead of the focused field.
  // Let the controls handle events first and preserve native editing and undo.
  for (const type of ["copy","cut","paste","keydown","keypress","keyup"])
    box.addEventListener(type,event => event.stopPropagation());
  const dropTargets = new WeakMap();
  let highlighted;
  function highlight(target) {
    if (highlighted === target) return;
    highlighted?.classList.remove("fileHover");
    highlighted = target;
    target?.classList.add("fileHover");
  }
  function fileDrag(event) {
    const data = event.dataTransfer;
    if (!box.open || !data?.types.includes("Files")) return;
    const path = event.composedPath();
    if (!path.includes(box)) return;
    // Intercept files before ComfyUI's workflow importer. Leave row drags alone.
    event.preventDefault();
    event.stopImmediatePropagation();
    const target = busy ? null : path.find(node => dropTargets.has(node) && !node.disabled);
    if (event.type === "drop" || event.type === "dragleave") {
      highlight(null);
      if (event.type !== "drop" || !data.files.length) return;
      const file = data.files[0];
      if (data.files.length === 1 && /\.(json|mp4)$/i.test(file.name)) loadClip(file);
      else if (target) dropTargets.get(target)(Array.from(data.files));
    } else {
      // Browsers hide filenames until drop. Allow a clip anywhere in the dialog.
      const clip = !library.loadClip.disabled && data.items.length === 1 &&
        ["","application/json","video/mp4","application/octet-stream"].includes(data.items[0].type);
      data.dropEffect = target || clip ? "copy" : "none";
      highlight(target);
    }
  }
  for (const name of ["dragenter","dragover","dragleave","drop"])
    window.addEventListener(name,fileDrag,true);
  box.addEventListener("close",() => highlight(null));
  const css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = new URL("./director.css", import.meta.url).href;
  ui.append(css);
  Object.assign(box.style,{background:"#151921",color:"#eef1fa",border:"1px solid #394150",
    padding:"0",borderRadius:"18px",boxSizing:"border-box",width:"min(1432px,94vw)",maxWidth:"96vw",maxHeight:"92vh",margin:"auto"});
  function el(parent,tag,text="",cls="") {
    const item = document.createElement(tag);
    item.textContent = text;
    item.className = cls;
    parent.append(item);
    return item;
  }
  const head = el(ui,"header");
  const heading = el(head,"strong",t.title);
  el(heading,"span",t.version,"version");
  const fresh = el(head,"button",t.newClip,"newClip");
  fresh.title = t.newClipHint;
  const notice = el(head,"div","","clearNotice");
  notice.setAttribute("role","status");
  notice.hidden = true;
  el(notice,"span",t.cleared);
  const undo = el(notice,"button",t.undo);
  const help = el(head,"button",t.helpIcon,"guideButton");
  help.title = t.guideTitle;
  help.setAttribute("aria-label",t.guideTitle);
  const guide = el(ui,"dialog","","upscaleOptions guide");
  guide.setAttribute("aria-label",t.guideTitle);
  el(guide,"strong",t.guideTitle);
  const steps = el(guide,"ol");
  for (const step of t.guideSteps) el(steps,"li",step);
  el(guide,"div",t.newClipHelp,"hint");
  el(guide,"div",t.guideNote,"hint");
  const links = el(guide,"div","","tools");
  const manual = el(links,"a",t.guideLink);
  manual.href = new URL("./guide.html?t="+Date.now(),import.meta.url).href;
  manual.target = "_blank";
  manual.rel = "noopener noreferrer";
  el(links,"button",t.close).onclick = () => guide.close();
  help.onclick = () => guide.showModal();
  const loraError = el(head,"small","","loraError");
  loraError.setAttribute("role","alert");
  const make = el(head,"button",t.make,"primary");
  const stop = el(head,"button",t.stop);
  const dock = el(document.body,"button",t.dockTitle);
  dock.hidden = true;
  Object.assign(dock.style,{position:"fixed",left:"76px",bottom:"18px",zIndex:"2147483646",
    background:"#1b202b",color:"#8ee4ce",border:"1px solid #8ee4ce",borderRadius:"10px",
    padding:"9px 14px",cursor:"pointer",font:"600 14px system-ui"});
  let suspended, dockPercent = null, batchFailed = false, batchStopped = false;
  function showDock(label="") {
    dock.textContent = label ? t.dockTitle+" · "+label : t.dockTitle;
  }
  function dockProgress(percent) {
    dockPercent = percent;
    if (suspended && job && percent != null && percent < 100) showDock(percent+"%");
  }
  function minimize(parent) {
    const button = el(parent,"button","−","minimize");
    button.title = t.minimize;
    button.setAttribute("aria-label",t.minimize);
    button.onclick = () => {
      const panel = ui.querySelector("dialog[open]");
      suspended = {top:box.scrollTop,panel,innerTop:panel?.scrollTop};
      panel?.close();
      player.pause();
      showDock(job && dockPercent != null && dockPercent < 100 ? dockPercent+"%" : "");
      dock.hidden = false;
      box.close();
    };
  }
  function resume() {
    const {top,panel,innerTop,text} = suspended;
    suspended = null;
    dock.hidden = true;
    showDock();
    const graph = app.rootGraph || app.graph;
    if (launcher && graph && (launcher.graph !== graph ||
        (graph.getNodeById && graph.getNodeById(launcher.id) !== launcher))) launcher = null;
    syncText();
    box.showModal();
    resizeAction();
    if (panel) { panel.showModal(); panel.scrollTop = innerTop; }
    box.scrollTop = top;
    if (text) applyText(text);
  }
  dock.onclick = resume;
  minimize(head);
  const close = el(head,"button","×","close");
  close.title = t.close;
  close.setAttribute("aria-label",t.close);
  close.onclick = () => box.close();
  const main = el(ui,"main");
  const left = el(main,"div");
  const photo = el(left,"button",t.photo,"photo");
  const firstError = el(left,"small","","dropError");
  firstError.setAttribute("role","alert");
  photo.title = t.photo;
  const img = el(photo,"img");
  img.alt = t.crop;
  img.hidden = true;
  const picker = el(left,"input");
  picker.type = "file";
  picker.accept = "image/png,image/jpeg,image/webp";
  picker.hidden = true;
  const right = el(main,"section");
  const textOnly = el(left,"div",t.textOnly,"info");
  const clearPhoto = el(left,"button",t.clearPhoto,"clearPhoto");
  clearPhoto.onclick = () => {
    draft.photo = draft.lastPhoto = "";
    draft.continuedFrom = null;
    draft.same = false;
    save(); preview(); previewLast(); render(); update();
  };

  const key = type + ".v1." + location.pathname;
  const read = name => JSON.parse(localStorage.getItem(key+name) || "null");
  const write = (name,value) => localStorage.setItem(key+name,JSON.stringify(value));
  const blankClip = () => ({clipName:"",photo:"",continuedFrom:null,continuation:null,mode:"pika",format:"9:16",size:"medium",seconds:5,nearestFrames:true,
    lastPhoto:"",same:false,timedPhotos:[],action:"",speech:"",background:"",recording:null,variations:1,expert:{},loras:[],seed:newSeed(),locked:false});
  // Display names stay in this window. Only neutral names enter saved drafts and jobs.
  const audioNames = new Map();
  function neutralRecording(recording) {
    if (!recording) return null;
    const {file,duration} = recording;
    const ext = file.match(/\.(wav|mp3|m4a|flac)$/i)?.[0].toLowerCase() || "";
    return {file,name:"audio"+ext,duration};
  }
  const draft = {gpu:16,...blankClip(),...restoreTiming(read(".draft"))};
  draft.recording = neutralRecording(draft.recording);
  const save = () => write(".draft",draft);
  const ending = el(left,"details","","ending");
  el(ending,"summary",t.lastFrame);
  const moments = el(left,"details","","moments");
  const momentTitle = el(moments,"summary",t.moments);
  el(moments,"div",t.dropMoments,"hint");
  const momentError = el(moments,"small","","dropError");
  momentError.setAttribute("role","alert");
  dropTargets.set(moments, files => uploadMoments(files));
  const momentList = el(moments,"div");
  const momentPicker = picker.cloneNode();
  moments.append(momentPicker);
  const addMoment = el(moments,"button",t.last);
  const tips = el(moments,"ul","","hint");
  for (const tip of t.momentTips) el(tips,"li",tip);
  const timeNote = el(left,"div","","hint timeNote");
  timeNote.setAttribute("role","status");
  const photoNote = el(left,"small","","photoNote");
  photoNote.setAttribute("role","alert");
  const cards = new Map();
  let replacing;
  function chooseMoment(entry) {
    replacing = entry;
    momentPicker.click();
  }
  addMoment.onclick = () => chooseMoment(null);
  momentPicker.onchange = () => {
    uploadMoments(Array.from(momentPicker.files),replacing);
    replacing = null;
    momentPicker.value = "";
  };
  function photoUrl(file) {
    return api.apiURL("/view?" + new URLSearchParams({filename:file.split("/").pop(),subfolder:"H3Director",type:"input"}));
  }
  function missing(label,file) {
    return label.replace("{file}",()=>file.split("/").pop());
  }
  function showMissing() {
    const messages = [];
    if (draft.photo && img.dataset.missing) messages.push(missing(t.missingFirst,draft.photo));
    if (!draft.same && draft.lastPhoto && lastImg.dataset.missing)
      messages.push(missing(t.missingLast,draft.lastPhoto));
    for (const [entry,{image}] of cards) {
      if (image.dataset.missing)
        messages.push(missing(t.missingPhoto,entry.file).replace("{time}",entry.time));
    }
    photoNote.textContent = messages.join("\n");
  }
  function showTiming(s) {
    const {error,hint} = checkMoments(s,t);
    timeNote.textContent = error || hint;
    timeNote.classList.toggle("invalid",!!error);
  }
  function momentCard(entry) {
    const row = el(momentList,"div","","moment");
    const replace = el(row,"button",t.momentReplace,"photo");
    replace.title = t.momentReplace;
    replace.setAttribute("aria-label",t.momentReplace);
    replace.onclick = () => chooseMoment(entry);
    dropTargets.set(replace, files => uploadMoments(files,entry));
    const image = el(replace,"img");
    image.alt = t.crop;
    image.hidden = true;
    image.onload = () => { image.hidden = false; delete image.dataset.missing; showMissing(); };
    image.onerror = () => { image.dataset.missing = "1"; showMissing(); };
    image.src = photoUrl(entry.file);
    const controls = el(row,"div");
    const label = el(controls,"label");
    const time = el(label,"input");
    Object.assign(time,{type:"number",min:"0",step:"0.1",value:entry.time ?? ""});
    time.setAttribute("aria-label",t.momentTime);
    label.append(t.unit);
    time.oninput = () => {
      entry.time = time.value === "" ? null : time.valueAsNumber;
      draft.timedPhotos.sort(byTime);
      save(); showTiming(settings(draft)); showMissing();
    };
    time.onblur = () => syncMoments(settings(draft));
    time.onkeydown = e => { if (e.key === "Enter") time.blur(); };
    el(controls,"button",t.momentRemove).onclick = () => {
      momentError.textContent = "";
      draft.timedPhotos = draft.timedPhotos.filter(p => p !== entry);
      save(); render();
    };
    return {row,replace,image};
  }
  function syncMoments(s) {
    for (const [entry,card] of cards) {
      if (!draft.timedPhotos.includes(entry)) {
        card.row.remove();
        cards.delete(entry);
      }
    }
    draft.timedPhotos.sort(byTime).forEach((entry,i) => {
      if (!cards.has(entry)) {
        cards.set(entry,momentCard(entry));
        moments.open = true;
      }
      const {row,replace} = cards.get(entry);
      replace.style.aspectRatio = s.width+" / "+s.height;
      const before = momentList.children[i];
      if (before !== row) momentList.insertBefore(row,before || null);
    });
    const count = cards.size;
    momentTitle.textContent = t.moments + (count ? " ("+count+"/3)" : "");
    addMoment.hidden = count >= 3;
    showTiming(s);
    showMissing();
  }

  const info = el(left,"div","","info");
  const clipName = el(left,"input","","clipName");
  clipName.placeholder = t.clipName;
  clipName.setAttribute("aria-label",t.clipName);
  clipName.title = t.clipNameHint;
  clipName.value = draft.clipName || "";
  clipName.oninput = () => { draft.clipName = clipName.value; save(); };
  clipName.onchange = () => {
    clipName.value = draft.clipName = cleanClipName(clipName.value);
    save();
  };
  const choices = [];
  photo.setAttribute("aria-label",t.photo);
  const compact = el(right,"div","","compact");
  function group(field,values) {
    const row = el(field === "mode" ? right : compact,"div","","row");
    if (field === "mode") right.prepend(row);
    row.setAttribute("role","group");
    row.setAttribute("aria-label",t[field]);
    el(row,"span",t[field]);
    for (const value of values) {
      const button = el(row,"button",field === "seconds" ? value+t.unit : t[value] || value);
      button.onclick = () => profile.choose(field,value);
      choices.push(() => syncChoice(button,draft,field,value,t));
    }
    return row;
  }
  group("mode",Object.keys(modes));
  const modeHint = el(right,"div","","hint");
  const turboHint = el(right,"div","This turbo model can run in 8 steps. ","hint");
  compact.before(modeHint,turboHint);
  el(turboHint,"button","Use 8 steps").onclick = () => {
    draft.expert = {...draft.expert,steps:8};
    save(); render();
  };
  modeHint.setAttribute("aria-live","polite");
  group("format",Object.keys(sizes));
  const sizeRow = group("size",["small","medium","large"]);
  sizeRow.classList.add("sizes");
  const customButton = el(sizeRow,"button",t.customSize);
  const custom = el(sizeRow,"div","","customSize expertGrid");
  customButton.onclick = () => {
    if (custom.hidden) {
      const {width,height} = settings(draft);
      draft.expert = {...draft.expert,width,height};
      save(); render();
    }
    const width = custom.querySelector("input");
    width.focus();
    width.select();
  };
  const lengthRow = group("seconds",[3,5,7,10]);
  lengthRow.classList.add("duration");
  const secondsInput = el(lengthRow,"input");
  secondsInput.type = "number";
  secondsInput.step = "any";
  secondsInput.min = "3";
  secondsInput.max = maxSeconds;
  secondsInput.setAttribute("aria-label",t.enterSeconds);
  secondsInput.title = t.enterSeconds;
  secondsInput.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); secondsInput.blur(); } };
  secondsInput.oninput = () => {
    const n = secondsInput.valueAsNumber;
    if (Number.isFinite(n)) profile.choose("seconds",Math.max(3,Math.min(maxSeconds,n)));
  };
  secondsInput.onblur = () => render();
  const actualTime = el(lengthRow,"output");
  const memoryNote = el(lengthRow,"div",t.longClip,"hint");
  memoryNote.setAttribute("role","status");
  const areas = {};
  for (const name of ["action","speech","background"]) {
    const area = el(el(right,"label",t[name]),"textarea");
    area.placeholder = t[name+"Hint"];
    areas[name] = area;
    area.rows = name === "action" ? 5 : name === "speech" ? 2 : 1;
    if (name === "action") {
      const insert = el(right,"button",t.insert,"insert");
      area.parentElement.before(insert);
      insert.title = t.lineHint;
      insert.onmousedown = e => e.preventDefault();
      insert.onclick = () => {
        area.setRangeText("[line]",area.selectionStart,area.selectionEnd,"end");
        area.oninput();
        area.focus();
      };
    }
    area.value = draft[name] || "";
    area.oninput = () => {
      draft[name] = area.value;
      save(); resizeAction(); promptNote();
      if (name === "action") writer.reset();
    };
    draft[name] = area.value;
    if (name === "speech") el(right,"div",t.lineHint,"hint");
  }
  const continuationNote = el(right,"div","","hint");
  const carry = el(right,"label",t.carry);
  const words = el(carry,"input");
  words.type = "text";
  words.oninput = () => { draft.continuation.words = words.value; save(); };
  areas.speech.parentElement.before(continuationNote,carry);
  function showContinuation(s) {
    const reason = fallback(s);
    continuationNote.hidden = !reason;
    continuationNote.textContent = reason ? t[reason] : "";
    carry.hidden = !contextFrames(s) || s.continuation.quiet || !s.continuation.hasWords;
    words.value = s.continuation?.words || "";
    memoryNote.hidden = !memoryWarning(s);
    info.textContent = s.width+" × "+s.height+" · "+s.steps+t.steps+" · "+internalFrames(s)+t.frames;
  }
  const ready = el(right,"div","","hint");
  areas.action.parentElement.after(ready);
  function promptNote() {
    showContinuation(settings(draft));
    ready.hidden = !readyPrompt(areas.action.value);
    if (ready.hidden) { ready.replaceChildren(); return; }
    ready.textContent = "Using the complete H3 prompt as written." +
      (areas.speech.value.trim() || areas.background.value.trim() ? " Dialogue and Background sound will be ignored." : "");
    const action = areas.action;
    for (const trigger of missingTriggers(action.value,draft.loras)) {
      const row = el(ready,"div","Missing LoRA trigger: "+trigger+" ");
      el(row,"button","Add").onclick = () => {
        action.value = addTrigger(action.value,trigger);
        action.oninput();
        action.focus();
      };
    }
  }
  let launcher, textTask;
  const textTools = el(right,"div","","textTools");
  areas.action.parentElement.before(textTools);
  const get = el(textTools,"button",t.getText);
  const cancel = el(textTools,"button",t.cancel);
  el(textTools,"span",t.textSeed,"hint");
  const textNote = el(textTools,"small");
  textNote.setAttribute("role","status");
  function applyText(incoming) {
    if (incoming?.trim() && incoming !== areas.action.value &&
        (!areas.action.value.trim() || window.confirm(t.replaceAction))) {
      areas.action.value = incoming;
      areas.action.oninput();
      areas.action.focus();
    }
  }
  function syncText() {
    const linked = launcher?.inputs?.some(input => input.name === "prompt" && input.link != null);
    textTools.hidden = !linked && !textTask;
    get.disabled = !!textTask || !!job || busy || !loaded;
    get.textContent = textTask ? t.gettingText : t.getText;
    cancel.hidden = !textTask;
    cancel.disabled = !!textTask?.cancelled;
  }
  async function stopText() {
    const task = textTask;
    if (!task || task.cancelled) return;
    const pending = cancelText(task);
    syncText();
    try { await pending; }
    catch (e) { textNote.textContent = e.message.slice(0,200); }
  }
  cancel.onclick = stopText;
  get.onclick = async () => {
    if (textTask || get.disabled || textTools.hidden) return;
    const task = textTask = {id:uuid()};
    textNote.textContent = "";
    update();
    try {
      const text = await getText(task,launcher,type,t);
      if (!task.cancelled) {
        if (suspended) suspended.text = text;
        else if (box.open) applyText(text);
      }
    } catch (e) {
      if (!task.cancelled) textNote.textContent = (e.message || t.textLost).trim().slice(0,200);
    } finally {
      textTask = null;
      update();
    }
  };
  const audioBox = el(right,"div","","recording");
  areas.background.parentElement.before(audioBox);
  const addAudio = el(audioBox,"button",t.addRecording);
  addAudio.title = t.recordingTypes;
  const audioPicker = el(audioBox,"input");
  Object.assign(audioPicker,{type:"file",accept:".wav,.mp3,.m4a,.flac",hidden:true});
  const audioPanel = el(audioBox,"div");
  el(audioBox,"div",t.dropRecording,"hint");
  dropTargets.set(addAudio, files => uploadAudio(files[0]));
  dropTargets.set(audioPanel, files => uploadAudio(files[0]));
  const trackRow = el(audioPanel,"div","","track");
  const trackName = el(trackRow,"span");
  const removeAudio = el(trackRow,"button",t.removeRecording);
  const player = el(audioPanel,"audio");
  player.controls = true;
  player.preload = "metadata";
  const audioNotice = el(audioPanel,"div","","hint");
  audioNotice.setAttribute("role","status");
  const audioError = el(audioBox,"small");
  audioError.setAttribute("role","alert");
  el(audioPanel,"div",t.recordingAction,"hint");
  const backgroundNote = el(right,"div",t.recordingBackground,"hint");
  const audioLabel = r => audioNames.get(r.file) || r.name;
  const missingAudio = r => t.recordingMissing.replace("{file}",()=>audioLabel(r));
  function recordingUrl(r) {
    const parts = r.file.split("/");
    const filename = parts.pop();
    return api.apiURL("/view?"+new URLSearchParams({filename,subfolder:parts.join("/"),type:"input"}));
  }
  function syncRecording(s) {
    const r = s.recording;
    addAudio.hidden = !!r;
    audioPanel.hidden = backgroundNote.hidden = !r;
    areas.speech.placeholder = r ? t.recordingSpeech : t.speechHint;
    areas.background.disabled = !!r;
    if (player.dataset.file !== (r?.file || "")) {
      audioError.textContent = "";
      player.pause();
      player.dataset.file = r?.file || "";
      if (r) player.src = recordingUrl(r);
      else { player.removeAttribute("src"); player.load(); }
    }
    if (!r) return;
    trackName.textContent = audioLabel(r)+" · "+r.duration.toFixed(3)+t.unit;
    const duration = s.length/s.fps;
    const diff = r.duration-duration;
    const messages = [];
    if (diff > 0.0005) {
      messages.push(t.recordingTrim.replace("{time}",duration.toFixed(3)));
      const choices = [3,5,7,10,12,14,maxSeconds];
      const longer = choices.filter(seconds => settings({...draft,seconds,expert:{}}).length > s.length);
      const option = longer.find(seconds => settings({...draft,seconds,expert:{}}).length/s.fps >= r.duration) ?? longer.at(-1);
      if (option) messages.push(t.recordingLonger.replace("{time}",option));
    } else if (diff < -0.0005) messages.push(t.recordingPad.replace("{time}",(-diff).toFixed(3)));
    audioNotice.classList.toggle("trim",diff > 0.0005);
    audioNotice.textContent = messages.join(" ");
  }
  player.onerror = () => {
    if (draft.recording && player.error) audioError.textContent = missingAudio(draft.recording);
  };
  addAudio.onclick = () => audioPicker.click();
  removeAudio.onclick = () => { draft.recording = null; save(); render(); };
  audioPicker.onchange = () => {
    const file = audioPicker.files[0];
    audioPicker.value = "";
    return uploadAudio(file);
  };
  async function uploadAudio(file) {
    if (!file || busy) return;
    busy = true;
    update();
    audioError.textContent = "";
    const url = URL.createObjectURL(file);
    try {
      const ext = file.name.split(".").pop().toLowerCase();
      if (!["wav","mp3","m4a","flac"].includes(ext)) throw new Error(t.recordingTypes);
      const duration = await new Promise((resolve,reject) => {
        const probe = new Audio();
        probe.preload = "metadata";
        probe.onloadedmetadata = () => resolve(probe.duration);
        probe.onerror = () => reject(new Error(t.recordingTypes));
        probe.src = url;
      });
      if (!(duration > 0 && Number.isFinite(duration))) throw new Error(t.recordingTypes);
      const data = new FormData();
      const subfolder = "audio/"+uuid();
      data.append("image",file,"audio."+ext);
      data.append("subfolder",subfolder);
      data.append("type","input");
      const result = await request("/upload/image",data);
      const path = subfolder+"/"+result.name;
      audioNames.set(path,file.name);
      draft.recording = neutralRecording({file:path,duration});
      save(); render();
    } catch (e) { audioError.textContent = e.message; }
    finally { URL.revokeObjectURL(url); busy = false; update(); }
  }
  const more = el(right,"details");
  el(more,"summary",t.more);
  const end = el(ending,"div","","end");
  ending.open = !!(draft.lastPhoto || draft.same);
  const last = el(end,"button",t.last,"photo last");
  const lastError = el(ending,"small","","dropError");
  lastError.setAttribute("role","alert");
  last.setAttribute("aria-label",t.last);
  const lastImg = el(last,"img");
  lastImg.alt = t.crop;
  lastImg.hidden = true;
  const lastPicker = picker.cloneNode();
  end.append(lastPicker);
  const tools = el(end,"div");
  const same = el(tools,"button",t.same);
  const clear = el(tools,"button",t.clear);
  same.title = t.tip_same;
  same.onclick = () => {
    draft.same = !draft.same;
    save(); render(); previewLast();
  };
  clear.onclick = () => {
    draft.same = false; draft.lastPhoto = "";
    save(); render(); previewLast();
  };
  let allLoras = [], dragging = null;
  const triggerMap = new Map(read(".triggers") || []);
  const presets = new Map(read(".presets") || []);
  const presetBar = el(more,"div","","presets");
  const presetName = el(presetBar,"input");
  presetName.title = t.tip_preset;
  presetName.placeholder = t.presetName;
  presetName.setAttribute("aria-label",t.presetName);
  const presetList = el(presetBar,"select");
  presetList.setAttribute("aria-label",t.saved);
  function listPresets() {
    presetList.replaceChildren(new Option(t.saved,""));
    for (const name of presets.keys()) presetList.add(new Option(name,name));
  }
  listPresets();
  presetList.onchange = () => { presetName.value = presetList.value; };
  el(presetBar,"button",t.savePreset).onclick = () => {
    const name = presetName.value.trim();
    if (!name) return presetName.focus();
    if (presets.has(name) && !window.confirm(t.overwrite)) return;
    const {mode,format,size,seconds,loras,gpu,variations,expert} = draft;
    presets.set(name,structuredClone({mode,format,size,seconds,nearestFrames:true,loras,gpu,variations,expert}));
    write(".presets",[...presets]);
    listPresets();
    presetList.value = name;
  };
  el(presetBar,"button",t.loadPreset).onclick = () => {
    const name = presetName.value.trim();
    if (!presets.has(name)) { presetList.focus(); return; }
    Object.assign(draft,{gpu:16,variations:1,expert:{}},restoreTiming(structuredClone(presets.get(name))),{gpuChosen:true});
    save(); drawRows(); render();
  };

  more.querySelector('summary').after(presetBar);
  const rows = el(more,"div","","rows");
  const add = el(more,"button",t.add);
  presetBar.after(rows,add);
  add.onclick = () => {
    draft.loras.push({file:"",strength:1,enabled:true,trigger:""});
    save(); drawRows();
    rows.lastElementChild.querySelector("input[type=search]").focus();
  };
  function reserved(file) {
    const base = file.split(/[\\/]/).pop();
    return !!file && (file === selects.turbo?.value || file === selects.flex_fl_lora?.value ||
      file === draft.turbo || file === draft.flex_fl_lora ||
      /(?:^|[_. -])(?:turbo(?:h3)?|pika)(?:[_. -]|$)/i.test(base));
  }
  function move(from,to) {
    if (from === null || from === to || to < 0 || to >= draft.loras.length) return;
    draft.loras.splice(to,0,draft.loras.splice(from,1)[0]);
    save(); drawRows();
  }
  let activeList = null;
  const checks = new Map(), foreignFiles = new Set();
  function checkFile(file) {
    if (!checks.has(file)) {
      const result = request("/bravikron/h3-director/lora?file="+encodeURIComponent(file))
        .then(data => {
          if (checks.get(file) === result && data.foreign) {
            foreignFiles.add(file);
            activeList?.mark(file);
          }
          return !!data.foreign;
        }).catch(() => {
          if (checks.get(file) === result) checks.delete(file);
          return false;
        });
      checks.set(file,result);
    }
    return checks.get(file);
  }
  // Keep the menu usable while the server reads headers. Limit disk concurrency.
  let scanning = false;
  async function scanFiles() {
    if (scanning || !box.open || !more.open || !allLoras.length) return;
    scanning = true;
    const queue = allLoras.filter(file => !reserved(file) && !checks.has(file) && /\.safetensors$/i.test(file));
    let next = 0;
    async function worker() {
      while (next < queue.length && box.open && more.open) await checkFile(queue[next++]);
    }
    try { await Promise.all([worker(),worker()]); }
    finally { scanning = false; }
  }
  more.addEventListener("toggle",scanFiles);
  box.addEventListener("pointerdown",event => {
    if (activeList && !event.composedPath().includes(activeList.field)) activeList.close();
  },true);
  box.addEventListener("close",() => activeList?.close());
  function drawRows() {
    promptNote();
    loraError.textContent = "";
    activeList?.close();
    rows.replaceChildren();
    const available = allLoras.filter(file => !reserved(file));
    draft.loras.forEach((entry,index) => {
      const row = el(rows,"div","","adapter");
      const handle = el(row,"button","⠿","handle");
      handle.title = t.drag;
      handle.draggable = true;
      handle.ondragstart = e => {
        dragging = index;
        e.dataTransfer.setData("text/plain",String(index));
        e.dataTransfer.effectAllowed = "move";
      };
      handle.ondragend = () => { dragging = null; };
      handle.onkeydown = e => {
        if (!["ArrowUp","ArrowDown"].includes(e.key)) return;
        e.preventDefault();
        const to = index + (e.key === "ArrowUp" ? -1 : 1);
        move(index,to);
        rows.children[to]?.querySelector(".handle").focus();
      };
      row.ondragover = e => { if (dragging !== null) e.preventDefault(); };
      row.ondrop = e => {
        if (dragging === null) return;
        e.preventDefault(); e.stopPropagation();
        move(dragging,index); dragging = null;
      };
      const toggle = el(row,"input");
      toggle.type = "checkbox";
      toggle.title = t.enabled;
      toggle.checked = entry.enabled;
      toggle.onchange = () => { loraError.textContent = ""; entry.enabled = toggle.checked; save(); promptNote(); };
      const field = el(row,"div","","search");
      const search = el(field,"input");
      search.type = "search";
      search.placeholder = t.search;
      search.value = entry.file;
      search.title = entry.file || t.search;
      const menu = el(field,"div","","menu");
      menu.hidden = true;
      const trigger = el(row,"input");
      trigger.placeholder = t.trigger;
      trigger.title = t.tip_trigger;
      trigger.value = entry.trigger;
      trigger.oninput = () => {
        entry.trigger = trigger.value;
        if (entry.file) {
          triggerMap.set(entry.file,entry.trigger);
          write(".triggers",[...triggerMap]);
        }
        save(); promptNote();
      };
      const remove = el(row,"button","×","remove");
      remove.title = t.remove;
      remove.onclick = () => { draft.loras.splice(index,1); save(); drawRows(); };
      const slider = el(row,"input","","range");
      const number = el(row,"input","","weight");
      for (const control of [slider,number]) {
        Object.assign(control,{type:control === slider ? "range" : "number", min:"-2",max:"2",
          step:"0.01",title:t.tip_strength,value:entry.strength.toFixed(2)});
        control.oninput = () => {
          if (!control.value || !control.validity.valid) return;
          entry.strength = Number(control.value);
          (control === number ? slider : number).value = entry.strength;
          save(); promptNote();
        };
        control.onchange = () => { control.value = entry.strength; };
      }
      const warning = el(row,"small");
      async function inspect() {
        const file = entry.file;
        warning.textContent = "";
        if (!file) return;
        if (reserved(file)) { warning.textContent = t.reserved; return; }
        if (!available.includes(file)) {
          warning.textContent = t.missing.replace("{file}",file).replace("{folder}","loras");
          return;
        }
        if (await checkFile(file) && file === entry.file) warning.textContent = t.foreign;
      }
      const options = new Map();
      let divider;
      function closeList() {
        menu.hidden = true;
        search.value = entry.file;
        if (activeList?.field === field) activeList = null;
      }
      function choose(file) {
        loraError.textContent = "";
        if (file !== entry.file) {
          entry.file = file;
          trigger.value = entry.trigger = triggerMap.get(file) || "";
        }
        search.title = file;
        closeList();
        save(); promptNote(); inspect();
      }
      function mark(file) {
        const option = options.get(file);
        if (!option || option === ui.activeElement || option.matches(":active")) return;
        divider.hidden = false;
        menu.append(option);
      }
      function suggest(query) {
        if (activeList?.field !== field) activeList?.close();
        activeList = {field,close:closeList,mark};
        menu.replaceChildren();
        options.clear();
        divider = el(menu,"span",t.notForH3,"foreignHeading");
        divider.hidden = true;
        const needle = query.toLowerCase();
        for (const file of available) {
          if (!file.toLowerCase().includes(needle)) continue;
          const option = el(menu,"button",file);
          option.type = "button";
          options.set(file,option);
          if (foreignFiles.has(file)) divider.hidden = false;
          else menu.insertBefore(option,divider);
          option.onmousedown = e => e.preventDefault();
          option.onclick = e => { e.stopPropagation(); choose(file); };
        }
        if (!options.size) el(menu,"span",t.empty);
        // Keep the second row reachable when opening the first picker.
        const above = !row.previousElementSibling && row.nextElementSibling &&
          field.getBoundingClientRect().top - head.getBoundingClientRect().bottom >= 196;
        menu.style.top = above ? "auto" : "100%";
        menu.style.bottom = above ? "100%" : "auto";
        menu.hidden = false;
        menu.scrollTop = 0;
        scanFiles();
      }
      search.onfocus = () => { search.select(); suggest(""); };
      search.onclick = () => { if (menu.hidden) suggest(""); };
      search.oninput = () => suggest(search.value);
      field.addEventListener("keydown",e => {
        if (menu.hidden || e.isComposing) return;
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          closeList();
        } else if (e.key === "Enter" && e.target === search) {
          e.preventDefault();
          e.stopPropagation();
          const first = menu.querySelector("button");
          if (first) first.click();
          else closeList();
        }
      });
      field.addEventListener("focusout",e => {
        if (!field.contains(e.relatedTarget)) closeList();
      });
      inspect();
    });
  }
  const seedRow = el(more,"div","","seed");
  el(seedRow,"span",t.seed);
  const seed = el(seedRow,"input");
  seed.setAttribute("aria-label",t.seed);
  Object.assign(seed,{type:"number",min:"0",max:String(Number.MAX_SAFE_INTEGER),step:"1",required:true,value:draft.seed});
  seed.title = t.tip_seed;
  seed.oninput = () => {
    if (seed.validity.valid) { draft.seed = Number(seed.value); save(); }
  };
  const padlock = el(seedRow,"span",t.padlock);
  padlock.setAttribute("role","img");
  padlock.setAttribute("aria-label",t.seedLocked);
  const lock = el(seedRow,"button",t.lock);
  lock.onclick = () => { draft.locked = !draft.locked; save(); render(); };
  el(seedRow,"button",t.newSeed).onclick = () => { seed.value = draft.seed = newSeed(); save(); };
  function resizeAction() {
    const action = areas.action;
    if (!box.open) return;
    action.style.height = "auto";
    action.style.height = (action.scrollHeight+2)+"px";
  }
  window.addEventListener("resize",resizeAction);
  css.addEventListener("load",resizeAction);
  const profile = profileControls({t,more,custom,draft,el,request,render,save,read,write});
  const details = el(more,"details");
  el(details,"summary",t.models);
  const fields = el(details,"div");
  const refresh = el(details,"button",t.refresh);
  const community = el(more,"div","","community");
  const repository = "https://github.com/Bravikron/ComfyUI-Bravikron-H3-Director";
  for (const [label,url] of [["Discussions",repository+"/discussions"],["Star on GitHub",repository]]) {
    Object.assign(el(community,"a",label),{href:url,target:"_blank",rel:"noopener noreferrer"});
  }
  function original(saved) {
    // Earlier files used fixed dimensions and did not store the control names.
    const {steps,sampler,scheduler,sigmas,id,lastFrame,width,height,length,fps,crop,
      shift_video,shift_audio,groupId,variation,contextFrames:usedContext,...values} = restoreTiming(structuredClone(saved));
    values.recording = neutralRecording(values.recording);
    const seconds = values.seconds ?? [3,5,7].reduce((a,b) =>
      Math.abs(length-b*24)<Math.abs(length-a*24) ? b : a);
    const restored = {format:"9:16",size:"small",lastPhoto:lastFrame || "",same:false,timedPhotos:[],
      gpu:16,variations:1,expert:{},locked:false,loras:[],speech:"",background:"",recording:null,...values,seconds};
    if ((!values.size || !values.format) && width && height)
      Object.assign(restored.expert,{width,height});
    return restored;
  }
  async function restore(saved) {
    firstError.textContent = lastError.textContent = momentError.textContent = "";
    writer.reset();
    const restored = original(saved);
    if (!modes[restored.mode] || !sizes[restored.format]) throw new Error(t.invalid);
    for (const key of Object.keys(draft)) delete draft[key];
    Object.assign(draft,restored,{gpuChosen:true});
    moments.open = !!draft.timedPhotos.length;
    ending.open = !!(draft.lastPhoto || draft.same);
    clipName.value = draft.clipName || "";
    areas.action.value = draft.action;
    areas.speech.value = draft.speech;
    areas.background.value = draft.background;
    seed.value = draft.seed;
    save();
    await load();
    preview(); previewLast(); render(); resizeAction();
    status.textContent = t.restored;
  }
  let job = read(".job"), busy = false, loaded = false, stopping = false;
  const library = createLibrary({t,el,main,ui,read,write,request,fail:e=>fail(e),restore,continueClip,submit,
    onProgress:dockProgress,
    clearError:() => { error.textContent = ""; },
    remember:profile.remember,isBusy:() => !!job || !!textTask || busy || !loaded});
  const clipPicker = el(ui,"input");
  clipPicker.type = "file";
  clipPicker.accept = ".json,.mp4";
  clipPicker.hidden = true;
  library.loadClip.onclick = () => clipPicker.click();
  clipPicker.onchange = () => {
    const file = clipPicker.files[0];
    clipPicker.value = "";
    if (file) loadClip(file);
  };
  async function loadClip(file) {
    if (library.loadClip.disabled) return;
    busy = true;
    update();
    try {
      const saved = await clipSettings(file,request,path=>api.fetchApi(path,{cache:"no-store"}));
      await restore(saved);
    } catch {
      error.textContent = t.invalidClip;
      error.scrollIntoView({block:"nearest"});
    } finally { busy = false; update(); }
  }
  const status = el(left,"footer");
  status.setAttribute("role","status");
  const lastSeed = el(left,"div","","previous");
  function showSeed() {
    const used = read(".lastSeed");
    lastSeed.textContent = used == null ? "" : t.used + used;
  }
  showSeed();
  const error = el(ui,"pre");
  const link = el(ui,"a",t.website,"website");
  link.href = "https://bravikron.com";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const explainError = message => /out of memory|outofmemory|memoryerror|\boom\b|allocation on device|cannot allocate memory|not enough memory/i.test(message)
    ? t.memoryError+"\n"+message : message;
  const fail = e => { error.textContent = t.error + "\n" + explainError(e.message); };
  const writer = createWriter({ui,el,t,minimize,action:areas.action,read,write,remove:name=>localStorage.removeItem(key+name),
    uuid,current:()=>settings(draft),
    models:()=>{ revealModels(); details.scrollIntoView({block:"start"}); }});
  const selects = {};
  const downloads = createDownloads({ui,el,t,models,fields,selects,library,reload:async files=>{
    for (const [field,[,file]] of Object.entries(models)) {
      if (files.includes(file) && !selects[field]?.value) draft[field] = file;
    }
    save();
    await load();
  }});
  // Only shot fields belong to Undo. Models, GPU and queued jobs have independent state.
  let previousClip = null, undoTimer, undoUntil = 0;
  function dismissUndo() {
    clearTimeout(undoTimer);
    previousClip = null;
    notice.hidden = true;
  }
  function applyClip(clip) {
    firstError.textContent = lastError.textContent = momentError.textContent = "";
    writer.reset();
    Object.assign(draft,clip);
    moments.open = !!draft.timedPhotos.length;
    ending.open = !!(draft.lastPhoto || draft.same);
    clipName.value = draft.clipName || "";
    areas.action.value = draft.action;
    areas.speech.value = draft.speech;
    areas.background.value = draft.background;
    seed.value = draft.seed;
    if (!job) {
      status.textContent = "";
      error.textContent = "";
    }
    save();
    drawRows();
    preview();
    previewLast();
    render();
    resizeAction();
    update();
  }
  fresh.onclick = () => {
    const next = blankClip();
    while (next.seed === draft.seed) next.seed = newSeed();
    dismissUndo();
    const saved = structuredClone(Object.fromEntries(Object.keys(next).map(k => [k,draft[k]])));
    previousClip = {draft:saved,viewer:library.clearViewer(!!job),seed:read(".lastSeed")};
    write(".lastSeed",null);
    showSeed();
    applyClip(next);
    notice.hidden = false;
    undoUntil = Date.now()+10000;
    undoTimer = setTimeout(dismissUndo,10000);
  };
  undo.onclick = () => {
    if (previousClip && Date.now() < undoUntil) {
      library.restoreViewer(previousClip.viewer);
      if (read(".lastSeed") == null) write(".lastSeed",previousClip.seed);
      showSeed();
      applyClip(previousClip.draft);
    }
    dismissUndo();
  };
  function revealModels() { details.open = more.open = true; }
  function syncTurbo() {
    const file = (selects.unet?.value || draft.unet || "").split(/[\\/]/).pop();
    turboHint.hidden = !/turbo/i.test(file) || settings(draft).steps <= 8;
  }
  function render() {
    syncTurbo();
    promptNote();
    choices.forEach(sync => sync());
    modeHint.textContent = t.modeHints[draft.mode];
    const s = settings(draft);
    profile.sync(s);
    const customActive = !!(draft.expert.width || draft.expert.height);
    custom.hidden = !customActive;
    customButton.setAttribute("aria-pressed",String(customActive));
    customButton.textContent = t.customSize+(customActive ? "\n"+dimensions(s) : "");
    if (ui.activeElement !== secondsInput)
      secondsInput.value = draft.expert.length != null ? +(s.length/s.fps).toFixed(3) : draft.seconds;
    actualTime.textContent = (s.length/s.fps).toFixed(3)+t.unit+" · "+s.length+t.frames;
    syncRecording(s);
    for (const button of [photo,last]) button.style.aspectRatio = s.width+" / "+s.height;
    padlock.hidden = !draft.locked;
    lock.textContent = draft.locked ? t.unlock : t.lock;
    lock.title = draft.locked ? t.tip_unlock : t.tip_lock;
    textOnly.hidden = !!draft.photo || !!draft.timedPhotos.length;
    ending.hidden = !draft.photo;
    syncMoments(s);
    clearPhoto.hidden = !draft.photo;
    last.disabled = same.disabled = busy || !draft.photo;
    same.setAttribute("aria-pressed",String(draft.same));
    clear.disabled = busy || !(draft.same || draft.lastPhoto);
    for (const [name,select] of Object.entries(selects)) {
      const active = name === "turbo" ? s.mode === "fast" :
        name === "flex_fl_lora" ? s.mode === "pika" : true;
      select.parentElement.hidden = !active;
      if (active && !select.value) revealModels();
    }
    downloads.paint();
  }
  function update() {
    syncText();
    library.update();
    fresh.disabled = undo.disabled = busy || !!textTask || !loaded;
    writer.launch.disabled = make.disabled = busy || !!job || !!textTask || !loaded;
    stop.hidden = !job;
    stop.disabled = !job || (busy && !submitting) || stopping;
    refresh.disabled = busy;
    moments.inert = busy;
    addAudio.disabled = removeAudio.disabled = busy;
    clearPhoto.disabled = photo.disabled = busy;
    last.disabled = same.disabled = busy || !draft.photo;
    clear.disabled = busy || !(draft.same || draft.lastPhoto);
  }
  async function load() {
    loaded = false;
    refresh.disabled = true;
    writer.launch.disabled = make.disabled = true;
    library.update();
    if (!job && !status.textContent.startsWith(t.failed)) error.textContent = "";
    fields.replaceChildren(t.loading);
    try {
      const folders = [...new Set(Object.values(models).map(v => v[0]))];
      const files = Object.fromEntries(await Promise.all(folders.map(async f => [f,await request("/models/"+f)])));
      fields.replaceChildren();
      const priority = f => /^video[\\/]/i.test(f) ? 0 : 1;
      allLoras = [...files.loras].sort((a,b) => priority(a)-priority(b));
      for (const [name,[folder,suggestion]] of Object.entries(models)) {
        const label = el(fields,"label",t[name]);
        const select = selects[name] = el(label,"select");
        select.add(new Option(t.choose,""));
        const options = files[folder].filter(file =>
          !(name === "flex_fl_lora" && /turbo/i.test(file)) && !(name === "turbo" && /pika/i.test(file)) &&
          !((name === "flex_fl_lora" || name === "unet") && /ref2va/i.test(file.split(/[\\/]/).pop())));
        for (const file of options) select.add(new Option(file,file));
        const wanted = draft[name] || suggestion;
        select.value = options.find(f => f === wanted) ||
          options.find(f => f.split(/[\\/]/).pop() === wanted) || "";
        const warning = el(label,"small",t.missing.replace("{file}",wanted).replace("{folder}",folder));
        warning.hidden = !!select.value;

        select.onchange = () => {
          warning.hidden = !!select.value;
          draft[name] = select.value;
          syncTurbo();
          downloads.paint();
          drawRows();
          save();
        };
      }
      loaded = true;
      await downloads.refresh();
      drawRows();
      render();
      scanFiles();
    } catch(e) { fail(e); revealModels(); }
    finally { update(); }
  }
  refresh.onclick = () => {
    checks.clear();
    foreignFiles.clear();
    load();
  };
  function preview() {
    img.hidden = true;
    delete img.dataset.missing;
    showMissing();
    if (!draft.photo) {
      img.onload = img.onerror = null;
      img.removeAttribute("src");
      photo.title = t.photo;
      return;
    }
    img.onload = () => { img.hidden = false; photo.title = t.crop; };
    img.onerror = () => { if (draft.photo) { img.hidden = true; img.dataset.missing = "1"; showMissing(); } };
    img.src = photoUrl(draft.photo);
  }
  function previewLast() {
    const file = draft.same ? draft.photo : draft.lastPhoto;
    lastImg.hidden = true;
    delete lastImg.dataset.missing;
    showMissing();
    if (!file) { lastImg.removeAttribute("src"); return; }
    lastImg.onload = () => { lastImg.hidden = false; };
    lastImg.onerror = () => { if (lastImg.hasAttribute("src")) { lastImg.dataset.missing = "1"; showMissing(); } };
    lastImg.src = photoUrl(file);
  }
  const photoExt = file => ({"image/png":"png","image/jpeg":"jpg","image/webp":"webp"})[file.type];
  async function storePhoto(file) {
    const ext = photoExt(file);
    if (!ext) throw new Error(t.badImage);
    const bitmap = await createImageBitmap(file).catch(() => { throw new Error(t.badImage); });
    bitmap.close();
    const data = new FormData();
    data.append("image",file,uuid()+"."+ext);
    data.append("subfolder","H3Director");
    data.append("type","input");
    return request("/upload/image",data);
  }
  async function inspectSource({file,revision,id}) {
    const result = await request("/bravikron/h3-director/continuation",{file,revision,id}).catch(()=>null);
    return result?.digest ? result : null;
  }
  async function continueClip(item) {
    if (busy || job || !loaded || !item?.settings) return;
    busy = true;
    update();
    error.textContent = "";
    try {
      const response = await api.fetchApi("/bravikron/h3-director/last-frame",{
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({file:item.file,revision:item.revision})
      });
      if (!response.ok) throw new Error(t.frameError);
      const photo = await storePhoto(await response.blob());
      let nextSeed = item.settings.seed;
      if (!item.settings.locked) {
        do { nextSeed = newSeed(); } while (nextSeed === item.settings.seed || nextSeed === draft.seed);
      }
      const source = await inspectSource({file:item.file,revision:item.revision,id:item.settings.id});
      const previous = readyPrompt(item.settings.action || "") ? "" : lastWords(item.settings.speech);
      const start = "H3Director/"+photo.name;
      await restore({...item.settings,seed:nextSeed,photo:start,
        continuation:{photo:start,digest:source?.digest,quiet:source?.quiet,
          words:source?.suggestWords ? previous : "",hasWords:!!previous},
        continuedFrom:{file:item.file,revision:item.revision,id:item.settings.id},
        action:"",speech:"",recording:null,timedPhotos:[],lastFrame:"",lastPhoto:"",same:false});
      status.textContent = t.continued;
      areas.action.focus();
    } finally { busy = false; update(); }
  }
  async function uploadMoments(files,entry=null) {
    if (!files.length || busy) return;
    moments.open = true;
    momentError.textContent = "";
    const messages = new Set();
    busy = true;
    update();
    error.textContent = "";
    try {
      const list = draft.timedPhotos;
      for (const file of files) {
        if (!photoExt(file)) { messages.add(t.badImage); continue; }
        if (!entry && list.length >= 3) { messages.add(t.momentLimit); break; }
        let result;
        try { result = await storePhoto(file); }
        catch (e) {
          if (e.message !== t.badImage) throw e;
          messages.add(t.badImage);
          continue;
        }
        const next = {file:"H3Director/"+result.name,time:entry ? entry.time : nextMoment(settings(draft))};
        if (entry && list.includes(entry)) list.splice(list.indexOf(entry),1,next);
        else if (!entry) list.push(next);
        entry = null;
        list.sort(byTime);
        save(); render();
      }
      momentError.textContent = [...messages].join("\n");
    } catch (e) { fail(e); }
    finally { busy = false; update(); }
  }
  async function upload(file,isLast=false) {
    if (!file || busy || (isLast && !draft.photo)) return;
    busy = true;
    update();
    error.textContent = "";
    const note = isLast ? lastError : firstError;
    note.textContent = "";
    try {
      const result = await storePhoto(file);
      if (isLast) {
        draft.lastPhoto = "H3Director/"+result.name;
        draft.same = false;
      } else {
        draft.photo = "H3Director/"+result.name;
        draft.continuedFrom = null;
        preview();
      }
      save(); render(); previewLast();
    } catch(e) {
      if (e.message === t.badImage) note.textContent = t.badImage;
      else fail(e);
    }
    finally { busy = false; update(); }
  }
  last.onclick = () => lastPicker.click();
  lastPicker.onchange = () => { upload(lastPicker.files[0],true); lastPicker.value = ""; };
  dropTargets.set(last, files => upload(files[0],true));
  photo.onclick = () => picker.click();
  picker.onchange = () => { upload(picker.files[0]); picker.value = ""; };
  dropTargets.set(photo, files => upload(files[0]));

  function owned(item,id) {
    return item[1] === id && item[2]?.["18"]?.class_type === type &&
      (item[3]?.extra_pnginfo?.h3_director?.id === id ||
       item[3]?.extra_pnginfo?.h3_upscale?.id === id);
  }
  let timer, submitting = false;
  function track(entry) {
    job = entry.id;
    write(".submitted",entry);
    write(".job",entry.id);
    library.begin(entry.id);
  }
  function finish(message,problem="",file,messages) {
    batchFailed ||= message === t.failed || message === t.unknown;
    batchStopped ||= message === t.stopped || stopping;
    problem = explainError(problem);
    library.finish(file,messages);
    const jobId = job;
    const group = read(".batch") || [];
    const index = group.findIndex(entry => entry.id === jobId);
    if (index >= 0 && read(".job") === jobId) {
      if (problem) error.textContent = problem;
      if (group[index+1]) {
        track(group[index+1]);
        update();
        timer = setTimeout(() => check(job),50);
        return;
      }
      write(".batch",null);
    }
    if (suspended) showDock(batchFailed ? t.error : batchStopped ? "" : t.dockReady);
    batchFailed = batchStopped = false;
    job = null;
    if (read(".job") === jobId) write(".job",null);
    stopping = false;
    status.textContent = message;
    if (problem || (group.length <= 1 && message !== t.unknown)) error.textContent = problem;
    update();
  }
  async function check(id) {
    if (!id || id !== job || (!box.open && !suspended)) return;
    clearTimeout(timer);
    try {
      const q = await request("/queue");
      if (id !== job) return;
      const running = q.queue_running.some(item => owned(item,id));
      const pending = q.queue_pending.some(item => owned(item,id));
      if (running || pending) {
        status.textContent = stopping ? t.stopping : running ? (read(".submitted")?.up ? t.upscaling : t.running) : t.pending;
        const current = read(".submitted");
        if (current?.count > 1) status.textContent += " "+current.index+" / "+current.count;
        if (running) await library.poll(id);
      } else {
        const h = (await request("/history/"+id))[id];
        if (id !== job) return;
        if (!h) return finish(stopping ? t.stopped : t.unknown);
        const messages = h.status?.messages || [];
        const failure = messages.find(([name]) => name === "execution_error");
        if (failure) return finish(t.failed,[failure[1].exception_type,failure[1].exception_message,
          ...(failure[1].traceback || [])].join("\n"));
        if (messages.some(([name]) => name === "execution_interrupted")) return finish(t.stopped);
        const file = h.outputs?.["18"]?.director_file?.[0];
        if (file) {
          const submitted = read(".submitted");
          if (submitted?.id === id && !submitted.up) profile.remember(submitted.cost);
          const used = h.prompt?.[2]?.["7"]?.inputs?.noise_seed ?? (submitted?.id === id ? submitted.seed : null);
          if (used != null) {
            write(".lastSeed",used);
            showSeed();
            if (submitted?.kind !== "quality" && submitted?.kind !== "redo" && !draft.locked && draft.seed === used) {
              seed.value = draft.seed = newSeed();
              save();
            }
          }
        }
        return finish(file ? t.done.replace("{file}",file) : t.failed,"",file,messages);
      }
    } catch(e) { fail(e); }
    finally {
      if (id === job && (box.open || suspended)) {
        clearTimeout(timer);
        timer = setTimeout(() => check(id),read(".submitted")?.up ? 750 : 2200);
      }
    }
  }
  make.onclick = () => submit("make");
  async function submit(kind,item) {
    if (busy || job || textTask || !loaded) return;
    library.notice("");
    loraError.textContent = "";
    error.textContent = "";
    try {
      let s;
      const up = kind === "upscale";
      const id = uuid();
      if (kind === "make") {
        profile.commitSize();
        if (!draft.action.trim()) throw new Error(t.need);
        if (draft.photo && img.hidden) throw new Error(missing(t.missingFirst,draft.photo));
        if (!seed.validity.valid) { more.open = true; throw new Error(t.badSeed); }
        if (!draft.same && draft.lastPhoto && lastImg.hidden) { ending.open = true; throw new Error(missing(t.missingLast,draft.lastPhoto)); }
        for (const [name,select] of Object.entries(selects)) {
          if (select.parentElement.hidden) continue;
          if (!select.value) { revealModels(); throw new Error(t.invalid); }
          draft[name] = select.value;
        }
        save();
        s = {...settings(draft),id};
      } else if (up) {
        s = {file:item.file,revision:item.revision,id,...item.options};
      } else if (kind === "redo") {
        s = redoSettings(item.settings,original(item.settings),id,newSeed);
      } else {
        const restored = original(item.settings);
        const {width,height,length} = restored.expert;
        const geometry = Object.fromEntries(Object.entries({width,height,length}).filter(([,v])=>v != null));
        s = {...settings({...restored,mode:"quality",variations:1,expert:geometry}),id};
      }
      if (!up) {
        s.timedPhotos = structuredClone(s.timedPhotos).sort(byTime);
        const timing = checkMoments(s,t);
        if (timing.error || s.timedPhotos.length > 3) {
          moments.open = true;
          throw new Error(timing.error || t.invalid);
        }
        if (s.timedPhotos.length || s.recording) {
          busy = true;
          update();
          try {
            if (s.recording) {
              const res = await fetch(recordingUrl(s.recording),{cache:"no-store",headers:{Range:"bytes=0-0"}});
              await res.body?.cancel();
              if (!res.ok) {
                const why = missingAudio(s.recording);
                if (kind === "make") audioError.textContent = why;
                throw new Error(why);
              }
            }
            await Promise.all(s.timedPhotos.map(async ({file,time},index) => {
              const image = kind === "make" ? cards.get(draft.timedPhotos[index]).image : new Image();
              if (kind !== "make") image.src = photoUrl(file);
              try { await image.decode(); }
              catch { throw new Error(missing(t.missingPhoto,file).replace("{time}",time)); }
            }));
          } finally { busy = false; }
        }
        s.clipName = cleanClipName(s.clipName);
        // Leave unfinished rows in the editor, never in the clip or its workflow.
        s.loras = structuredClone(s.loras.filter(row => row.file));
        const enabled = s.loras.filter(row => row.enabled);
        if (enabled.length) {
          busy = true;
          update();
          try {
            const installed = new Set(await request("/models/loras"));
            for (const {file} of enabled) {
              const reason = reserved(file) ? t.reservedFile : !installed.has(file) ? t.missingLora : "";
              if (reason) {
                more.open = true;
                loraError.textContent = reason.replace("{file}",() => file);
                return;
              }
            }
          } finally { busy = false; }
        }
        if (contextFrames(s)) {
          busy = true;
          update();
          try {
            const source = await inspectSource(s.continuedFrom);
            if (source?.digest !== s.continuation.digest) {
              s.continuation = {...s.continuation,digest:null};
              if (kind === "make" && draft.continuation?.photo === s.continuation.photo) {
                draft.continuation = s.continuation;
                save();
                render();
              }
            }
          } finally { busy = false; }
        }
        if (s.continuation) {
          s.contextFrames = contextFrames(s);
          if (kind !== "make" && fallback(s)) library.notice(t[fallback(s)]);
        }
        if (!profile.confirmLoad(s)) return;
      }
      const existing = read(".job");
      if (existing) { job = existing; update(); return check(job); }
      busy = true;
      status.textContent = t.sending;
      update();
      const count = kind === "make" && [2,4].includes(s.variations) ? s.variations : 1;
      const seeds = new Set();
      // Exclude the displayed seed even for the first unlocked variation.
      if (count > 1 && !s.locked) seeds.add(s.seed);
      const batch = [];
      submitting = true;
      // Keep every loader ID and input stable so ComfyUI can reuse its model cache.
      for (let i=0; i<count && !stopping; i++) {
        const clip = {...s,id:i ? uuid() : id};
        if (!up) {
          while (seeds.has(clip.seed)) clip.seed = newSeed();
          seeds.add(clip.seed);
          if (count > 1) Object.assign(clip,{groupId:id,variation:i+1});
        }
        const payload = up ? {prompt:{18:{class_type:type,inputs:{}}},
          extra_data:{extra_pnginfo:{h3_upscale:clip}}} :
          {prompt:graph(clip,type),extra_data:{extra_pnginfo:{h3_director:clip}}};
        const entry = {id:clip.id,seed:clip.seed,steps:clip.steps,up,kind,index:i+1,count};
        if (!up) {
          entry.frames = internalFrames(clip);
          entry.cost = clip.width*clip.height*entry.frames;
        }
        batch.push(entry);
        write(".batch",batch);
        if (!i) { track(entry); update(); }
        await request("/prompt",{client_id:api.clientId,prompt_id:clip.id,...payload});
      }
      status.textContent = t.pending;
    } catch(e) {
      if (busy) {
        const batch = read(".batch") || [];
        if (e.http >= 400 && e.http < 500) batch.pop();
        write(".batch",batch);
        if (!batch.length) {
          write(".job",null);
          job = null;
          library.finish();
        } else stopping = true;
        status.textContent = t.failed;
        batchFailed = !!job;
        if (suspended) showDock(t.error);
      }
      fail(e);
    } finally {
      submitting = false;
      busy = false;
      update();
      if (stopping && job) await cancelGroup();
      else if (job) check(job);
      else stopping = false;
    }
  }
  async function cancelGroup() {
    try {
      const q = await request("/queue");
      const batch = read(".batch") || [];
      const ids = batch.some(x => x.id === job) ? batch.map(x => x.id) : [job];
      // Pending first, then the running member. Never issue a global interrupt.
      const targets = [...q.queue_pending,...q.queue_running]
        .filter(item => ids.includes(item[1]) && owned(item,item[1])).map(item => item[1]);
      if (targets.length > 1) await request("/api/jobs/cancel",{job_ids:targets});
      else if (targets.length) await request("/api/jobs/"+encodeURIComponent(targets[0])+"/cancel",{});
    } catch(e) { stopping = false; fail(e); }
    finally { update(); check(job); }
  }
  stop.onclick = async () => {
    if (!job || stopping || (busy && !submitting)) return;
    stopping = true;
    update();
    if (!submitting) await cancelGroup();
  };
  box.onclose = () => {
    if (suspended || box.open) return;
    writer.close(); stopText(); player.pause(); clearTimeout(timer); library.close();
  };
  render(); preview(); previewLast();
  save(); update();
  profile.detect();
  return (node,incoming) => {
    launcher = node;
    if (suspended) {
      resume();
      applyText(incoming);
      return;
    }
    syncText();
    if (!box.open) box.showModal();
    applyText(incoming);
    library.refresh();
    requestAnimationFrame(resizeAction);
    if (!busy) { job = read(".job"); load(); if (job) library.begin(job); check(job); }
  };
}

let open;
app.registerExtension({
  name:"Bravikron.H3Director",
  async beforeRegisterNodeDef(Node, data) {
    if (data.name !== type) return;
    const t = await labels;
    function show(node,text) {
      try {
        open ??= director(t);
        open(node,text);
      } catch(e) { window.alert(t.storage+"\n"+e.message); }
    }
    const executed = Node.prototype.onExecuted;
    Node.prototype.onExecuted = function(message,...args) {
      const result = executed?.call(this,message,...args);
      const text = message?.director_action?.[0];
      // Get text reads its scoped history once. Ordinary Run still opens the editor here.
      if (!message?.director_text_request && typeof text === "string" && text.trim()) show(this,text);
      return result;
    };
    const previous = Node.prototype.onNodeCreated;
    Node.prototype.onNodeCreated = function(...args) {
      const result = previous?.apply(this,args);
      this.addWidget("button",t.open,null,() => show(this),{serialize:false});
      return result;
    };
  }
});
