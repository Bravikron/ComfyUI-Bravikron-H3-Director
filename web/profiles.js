// The original 16 GB grid is also used for records written before GPU profiles.
export const sizes = {
  "9:16": [[448,800],[576,1024],[768,1344]],
  "2:3": [[480,736],[640,960],[832,1248]],
  "1:1": [[608,608],[800,800],[1024,1024]],
  "16:9": [[800,448],[1024,576],[1344,768]]
};
const high = {
  "9:16": [[672,1184],[768,1344]],
  "2:3": [[704,1056],[768,1152]],
  "1:1": [[896,896],[992,992]],
  "16:9": [[1184,672],[1344,768]]
};
export const modes = {
  fast: {steps:8, sampler:"res_multistep", scheduler:"simple"},
  pika: {steps:6, sampler:"lcm", scheduler:"manual",
    sigmas:[1,0.972973,0.923077,0.8,0.571429,0.333333,0]},
  quality: {steps:20, sampler:"euler", scheduler:"beta"}
};
const samplers = ["res_multistep","lcm","euler","euler_ancestral","heun","dpmpp_2m","dpmpp_2m_sde","ddim"];
const schedulers = ["simple","beta","normal","karras","exponential","sgm_uniform","ddim_uniform"];
const clamp = (x,lo,hi) => Math.min(hi,Math.max(lo,x));
const boundSide = n => clamp(n,320,1344);
const snap = n => 32 * Math.round(boundSide(n)/32);
const maxFrames = 345;
export const maxSeconds = maxFrames/24;
export const supportedFrames = frames => clamp(Math.round((frames-5)/17)*17+5,73,maxFrames);
const lead = 22;
// Lengths are 5 + 17n. A 22-frame guide needs two more blocks.
const extra = Math.ceil(lead/17)*17;
export function fallback(s) {
  const c = s.continuation;
  if (!c) return "";
  if (!s.photo || c.photo !== s.photo) return "changedPhoto";
  if (s.length + extra > maxFrames) return "tooLong";
  if (s.same || s.lastFrame || s.lastPhoto) return "hasEnding";
  if (s.recording) return "hasRecording";
  if (readyPrompt(s.action)) return "fullPrompt";
  if (!c.digest || !/^[^/\\:\0]+\.mp4$/i.test(s.continuedFrom?.file || "")) return "changedSource";
  return "";
}
export const contextFrames = s => s.continuation && !fallback(s) ? lead : 0;
export const internalFrames = s => s.length + (contextFrames(s) ? extra : 0);
export function memoryWarning(s) {
  // Presets use the chosen duration. Only Expert Frames uses the rounded count.
  const seconds = s.expert?.length != null ? s.length/s.fps : s.seconds;
  return s.gpu <= 16 && seconds + (internalFrames(s)-s.length)/s.fps > 7;
}
export const lastWords = speech => speech?.trim().split(/\s+/).slice(-2).join(" ") || "";
export function restoreTiming(saved) {
  if (!saved) return {};
  const expert = {...saved.expert};
  // Previously the 14 s preset rounded up. Clip records also carry the rendered count.
  const length = saved.length ?? (saved.seconds === 14 && !saved.nearestFrames ? 345 : null);
  if (length != null && expert.length == null && length !== supportedFrames(saved.seconds*24))
    expert.length = length;
  return {...saved,expert,nearestFrames:true};
}
const fields = ["steps","sampler","scheduler","shift_video","shift_audio","width","height","length"];

function defaults(d) {
  const idx = ["small","medium","large","xl"].indexOf(d.size);
  const [width,height] = d.gpu >= 24 && idx >= 2 ? high[d.format][idx-2] : sizes[d.format][Math.min(2,idx)];
  const length = supportedFrames(d.seconds*24);
  return {...modes[d.mode],width,height,length,shift_video:12,shift_audio:3};
}

export function settings(d,sizeReasons) {
  const base = defaults(d);
  const config = {...base,...d.expert};
  const e = d.expert || {};
  if ("width" in e || "height" in e) {
    let w = snap(config.width), h = snap(config.height);
    // Constrain the canvas before sampling, without stretching either photo.
    const scale = Math.min(1,Math.sqrt((768*1344)/(w*h)));
    w = snap(w*scale);
    h = snap(h*scale);
    if (w*h > 768*1344) {
      if (w > h) w -= 32;
      else h -= 32;
    }
    config.width = Math.min(w,Math.floor(h*7/96)*32);
    config.height = Math.min(h,Math.floor(w*7/96)*32);
    if (sizeReasons) {
      const sides = [e.width ?? base.width,e.height ?? base.height];
      if (sides.some(n => boundSide(n) !== snap(n))) sizeReasons.push("sizeMultiple");
      if (config.width !== w || config.height !== h) sizeReasons.push("sizeRatio");
      if (scale < 1) sizeReasons.push("sizePixels");
      if (sides.some(n => boundSide(n) !== n)) sizeReasons.push("sizeRange");
    }
  }
  config.length = supportedFrames(config.length);
  config.steps = clamp(Math.round(config.steps),1,100);
  for (const key of ["shift_video","shift_audio"])
    config[key] = Math.round(clamp(config[key],0.01,100)*100)/100;
  if (config.scheduler === "manual" && (d.mode !== "pika" || config.steps !== 6))
    config.scheduler = "simple";
  if (config.scheduler !== "manual") delete config.sigmas;
  const result = {...d,...config,fps:24,crop:"center",lastFrame:d.photo ? (d.same ? d.photo : d.lastPhoto) : ""};
  if (config.scheduler !== "manual") delete result.sigmas;
  return result;
}

const frameAt = seconds => Math.round(seconds * 24);
export const byTime = (a,b) => a.time - b.time;

export function nextMoment(s) {
  const end = (s.length-1)/s.fps;
  const times = s.timedPhotos.map(p => p.time).filter(n => n > 0 && n < end).sort((a,b)=>a-b);
  let start = 0, gap = 0, middle = 0;
  for (const stop of [...times,end]) {
    if (stop-start > gap) {
      gap = stop-start;
      middle = (start+stop)/2;
    }
    start = stop;
  }
  return Math.round(middle*10)/10;
}

export function checkMoments(s,t) {
  const photos = s.timedPhotos || [];
  const last = s.length-1;
  const frames = new Set();
  const times = [];
  if (s.photo) times.push(0);
  if (s.lastFrame) times.push(last/24);
  for (const {time} of photos) {
    const frame = frameAt(time);
    if (!Number.isFinite(time) || time < 0 || frame > last)
      return {error:t.timeRange.replace("{time}",time ?? "…").replace("{end}",(last/24).toFixed(2))};
    if (frame === 0 && s.photo) return {error:t.timeFirst};
    if (frame === last && s.lastFrame) return {error:t.timeLast};
    if (frames.has(frame)) return {error:t.timeDuplicate.replace("{frame}",frame)};
    frames.add(frame);
    times.push(time);
  }
  times.sort((a,b)=>a-b);
  return {hint:times.some((n,i)=>i && n-times[i-1]<0.25) ? t.timeClose : ""};
}

export function cleanClipName(value) {
  // Keep it valid as a filename on Windows and Linux.
  let name = String(value ?? "")
    .replace(/[\\/:*?"<>|\x00-\x1f]/g,"")
    .replace(/\.{2,}/g,"").trim().normalize("NFC");
  const encoder = new TextEncoder();
  function limit(text) {
    let result = "", count = 0, bytes = 0;
    for (const char of text) {
      const size = encoder.encode(char).length;
      if (count === 60 || bytes + size > 180) break;
      result += char;
      bytes += size;
      count++;
    }
    return result.replace(/[.\s]+$/u,"");
  }
  name = limit(name);
  if (/^(?:con|nul|prn|aux|conin\$|conout\$|(?:com|lpt)[1-9¹²³]) *(?:\.|$)/i.test(name))
    name = limit("_"+name);
  return name;
}

export function dimensions({width,height}) {
  return width+"×"+height+" · "+(width*height/1e6).toFixed(2)+" MP";
}

export function matchesFormat({width,height},format) {
  const [x,y] = format.split(":").map(Number);
  return Math.abs(width*y - height*x)*100 <= height*x*3;
}

export function syncChoice(button,draft,key,value,t) {
  const e = draft.expert;
  const override = key === "size" ? e.width || e.height : key === "seconds" && e.length;
  let pressed = !override && draft[key] === value;
  if (pressed && key === "format" && (e.width || e.height)) {
    pressed = matchesFormat(settings(draft),value);
  }
  button.setAttribute("aria-pressed",String(pressed));
  if (key === "size") {
    const pixels = dimensions(defaults({...draft,size:value}));
    button.textContent = t[value]+(value === "xl" ? " · " : "\n")+pixels;
    button.setAttribute("aria-label",t[value]+" · "+pixels);
  }
}

export function profileControls({t,more,custom,draft,el,request,render,save,read,write}) {
  const pane = el(more,"div","","profile");
  more.querySelector("summary").after(pane);
  let detected = 0;
  const buttons = [];
  function row(field,values,labels) {
    const parent = el(pane,"div","","row");
    parent.title = t["tip_"+field];
    el(parent,"span",t[field]);
    for (const value of values) {
      const button = el(parent,"button",labels(value));
      button.onclick = () => choose(field,value);
      const key = field === "extended" ? (value === "xl" ? "size" : "seconds") : field;
      buttons.push(() => syncChoice(button,draft,key,value,t));
    }
    return parent;
  }
  row("gpu",[8,12,16,24,32],n => t["gpu"+n]);
  const suggestion = el(pane,"div","","hint");
  const simulation = el(pane,"div",t.simulation,"hint");
  row("variations",[1,2,4],String);
  const expanded = row("extended",["xl",12,14],n => n === "xl" ? t.xl : n+t.unit);
  const warm = el(pane,"div",t.warm,"hint");
  const expert = el(pane,"details");
  el(expert,"summary",t.expert);
  const grid = el(expert,"div","","expertGrid");
  const inputs = {};
  const sizeFields = ["width","height"];
  let editingSize = false;
  function commitSize() {
    if (!editingSize) return;
    editingSize = false;
    const before = settings(draft);
    const requested = {};
    for (const key of sizeFields) {
      const value = inputs[key].valueAsNumber;
      requested[key] = Number.isFinite(value) ? value : before[key];
    }
    const reasons = [];
    const actual = settings({...draft,expert:{...draft.expert,...requested}},reasons);
    const changes = sizeFields.filter(key => requested[key] !== actual[key])
      .map(key => t["field_"+key]+" "+requested[key]+" → "+actual[key]);
    sizeNote.textContent = changes.length
      ? t.adjusted+" "+changes.join(" · ")+". "+reasons.map(key => t[key]).join(" ") : "";
    draft.expert = {...draft.expert,width:actual.width,height:actual.height};
    save(); render();
  }
  for (const name of fields) {
    const dimension = sizeFields.includes(name);
    const label = el(dimension ? custom : grid,"label",t["field_"+name]);
    label.title = t["tip_"+name];
    const options = name === "sampler" ? samplers : name === "scheduler" ? [...schedulers,"manual"] : null;
    const input = inputs[name] = el(label,options ? "select" : "input");
    if (options) {
      for (const value of options) input.add(new Option(value === "manual" ? t.manual : value,value));
    } else {
      input.type = "number";
      input.step = name.startsWith("shift") ? "0.01" : "1";
      input.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); input.blur(); } };
    }
    if (dimension) {
      input.onfocus = input.oninput = () => {
        editingSize = true;
        sizeNote.textContent = t.customSizeHint;
      };
      input.onblur = e => {
        if (e.relatedTarget !== inputs.width && e.relatedTarget !== inputs.height) commitSize();
      };
      continue;
    }
    input.onchange = () => {
      const before = settings(draft);
      const value = options ? input.value : input.value && Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : before[name];
      const requested = {...before,[name]:value};
      draft.expert = {...draft.expert,[name]:value};
      if (name === "scheduler" && value === "manual") draft.expert.steps = 6;
      const actual = settings(draft);
      const changes = [];
      for (const key of fields) {
        if (requested[key] !== actual[key]) {
          changes.push(t["field_"+key]+" "+requested[key]+" → "+actual[key]);
          draft.expert[key] = actual[key];
        }
      }
      draft.expert[name] = actual[name];
      note.textContent = sizeNote.textContent = "";
      if (changes.length) note.textContent = t.adjusted+" "+changes.join(" · ");
      if (name === "length" && value > actual.length) {
        const reason = value > maxFrames ? t.frameCap.replace("{max}",maxFrames) : t.frameRound;
        const path = [t.more,t.expert,t.field_length].join(" → ");
        note.textContent += ". "+reason+" "+t.frameEdit.replace("{path}",path);
      }
      save(); render();
    };
  }
  const note = el(expert,"div","","hint");
  const sizeNote = el(custom,"div","","hint");
  sizeNote.setAttribute("role","status");
  note.setAttribute("role","status");
  el(expert,"button",t.reset).onclick = () => {
    draft.expert = {};
    sizeNote.textContent = note.textContent = "";
    save(); render();
  };
  function choose(field,value) {
    if (field === "extended") {
      field = value === "xl" ? "size" : "seconds";
      const e = draft.expert;
      if (draft[field] === value && !(field === "size" ? e.width || e.height : e.length))
        value = field === "size" ? "large" : 7;
    }
    draft[field] = value;
    if (field === "gpu") { draft.gpuChosen = true; }
    const e = draft.expert ||= {};
    if (field === "mode") {
      for (const k of fields.slice(0,5)) delete e[k];
    }
    if (field === "size" || field === "format") {
      delete e.width;
      delete e.height;
    }
    if (field === "seconds") delete e.length;
    if (field === "gpu" && value <= 16) {
      if (draft.size === "xl") draft.size = "large";
    }
    sizeNote.textContent = note.textContent = "";
    save(); render();
  }
  function sync(s) {
    if (!Object.keys(draft.expert || {}).length) note.textContent = "";
    simulation.hidden = draft.gpu !== 8 && draft.gpu !== 12;
    expanded.hidden = draft.gpu < 24;
    warm.hidden = draft.gpu !== 32;
    for (const update of buttons) update();
    inputs.scheduler.lastElementChild.disabled = draft.mode !== "pika";
    for (const name of fields) {
      if (editingSize && sizeFields.includes(name)) continue;
      if (inputs[name].value !== String(s[name])) inputs[name].value = s[name];
    }
  }
  async function detect() {
    try {
      const {devices} = await request("/system_stats");
      const primary = devices?.[0];
      if (!primary || primary.type === "cpu" || !(primary.vram_total > 0)) throw new Error();
      detected = primary.vram_total / 1073741824;
      const gpu = detected >= 31 ? 32 : detected >= 23 ? 24 :
        detected >= 15 ? 16 : detected >= 11 ? 12 : 8;
      suggestion.textContent = t.recommended.replace("{memory}",detected.toFixed(1)).replace("{gpu}",t["gpu"+gpu]);
      if (!draft.gpuChosen && draft.gpu !== gpu) { choose("gpu",gpu); draft.gpuChosen = false; save(); }
    } catch { suggestion.textContent = t.notDetected; }
  }
  // Only successful Director renders count, never submissions or upscales.
  let completed = Number(read(".maxCost")) || 0;
  function remember(cost) {
    if (Number.isSafeInteger(cost) && cost > completed) {
      completed = Math.max(cost, Number(read(".maxCost")) || 0);
      write(".maxCost",completed);
    }
  }
  function confirmLoad(s) {
    if (memoryWarning(s)) return true;
    const budget = Math.min(s.gpu,detected ? Math.round(detected) : s.gpu);
    const pixels = s.width*s.height;
    const cost = pixels*internalFrames(s);
    const heavy = s.gpu > budget || cost > (budget >= 31 ? 300 : budget >= 23 ? 150 : 96)*1e6 ||
      (pixels >= 900000 && budget < 23) || s.steps > 30 || s.loras.filter(r=>r.enabled).length > 3;
    return !heavy || cost <= completed || window.confirm(t.heavy);
  }
  return {sync,choose,detect,confirmLoad,remember,commitSize};
}

export function readyPrompt(action) {
  return ["integrated_multimodal_description","overall_soundscape","non_diegetic_music"]
    .every(name => new RegExp("\\b"+name+"\\b[\\t *_\x60\"'\\]]*(?:[:：]|$)", "im").test(action));
}

const activeLoras = rows => rows.filter(row => row.enabled && row.file && row.strength !== 0);
const triggerList = rows => [...new Set(rows.map(row => row.trigger?.trim()).filter(Boolean))];

export function missingTriggers(action,rows) {
  if (!readyPrompt(action)) return [];
  return triggerList(activeLoras(rows)).filter(trigger => {
    // Match literal trigger phrases, not fragments of longer words.
    const literal = trigger.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
    const word = /[\p{L}\p{N}_]/u;
    const left = word.test(trigger[0]) ? "(?<![\\p{L}\\p{N}_])" : "";
    const right = word.test(trigger.at(-1)) ? "(?![\\p{L}\\p{N}_])" : "";
    return !new RegExp(left+literal+right,"u").test(action);
  });
}

export function addTrigger(action,trigger) {
  // A photo reference before the description can also mention [Shot 1].
  const heading = /\bintegrated_multimodal_description\b[\t *_\x60"'\]]*(?:[:：]|$)[* \t]*"?/im.exec(action);
  if (!heading) return action;
  const start = heading.index + heading[0].length;
  const description = action.slice(start);
  const shot = /\[shot\s+1\]/i.exec(description);
  const offset = shot ? shot.index + shot[0].length : 0;
  const marker = shot ? " " : "[Shot 1] ";
  const space = /^\s/.test(description.slice(offset)) ? "" : " ";
  return action.slice(0,start+offset)+marker+trigger+","+space+description.slice(offset);
}

export function redoSettings(saved, restored, id, newSeed) {
  // Retain resolved parameters even when the defaults for a preset change.
  const {groupId,variation,contextFrames:usedContext,...values} = structuredClone(saved);
  const clip = {...settings(restored),...values,id,variations:1};
  if (!clip.locked) {
    do { clip.seed = newSeed(); } while (clip.seed === saved.seed);
  }
  return clip;
}

export function graph(s,type) {
  const {width,height,length,action} = s;
  const offset = contextFrames(s);
  const c = offset ? s.continuation : null;
  const speech = c && !c.quiet && c.words
    ? [c.words.trim(),s.speech.trim()].filter(Boolean).join(" ") : s.speech;
  const voice = speech.trim() ? "The subject says exactly " + JSON.stringify(speech.trim()) + "." : s.recording ? "" : "No speech.";
  const placed = action.includes("[line]");
  const scene = placed ? action.replace("[line]",() => voice).replaceAll("[line]","") : action.trim()+(voice ? " "+voice : "");
  const ending = s.lastFrame ? " At "+((length-1)/s.fps).toFixed(2)+" seconds, the final frame matches <Picture 2>." : "";
  const active = activeLoras(s.loras);
  const triggers = triggerList(active).join(", ");
  const prompt = readyPrompt(action) ? action : [
    !offset && s.photo && "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced." + ending,
    "integrated_multimodal_description: [Shot 1] One continuous shot" + (s.photo && !offset ? " starting from <Picture 1>. " : ". ") + (c?.quiet ? "The clip begins in silence. " : "") + (triggers ? triggers+". " : "") + scene,
    !s.recording && "overall_soundscape: " + (s.background?.trim() || "Natural ambient sound") + ". " + (placed && speech.trim() ? "Dialogue as described in the shot." : voice),
    "non_diegetic_music: N/A"
  ].filter(Boolean).join("\n\n");
  const node = (class_type, inputs) => ({class_type, inputs});
  const chain = {};
  let model = ["4",0];
  function patch(id,classType,inputs) {
    chain[id] = node(classType,{model,...inputs});
    model = [id,0];
  }
  if (s.mode !== "quality") {
    patch("8","LoraLoaderModelOnly",{lora_name:s.mode === "fast" ? s.turbo : s.flex_fl_lora,strength_model:1});
  }
  active.forEach((row,i) => patch(String(30+i),"LoraLoaderModelOnly",{lora_name:row.file,strength_model:row.strength}));
  if (s.mode !== "fast" || s.shift_video !== 12 || s.shift_audio !== 3) patch("20","MiniMaxH3SigmaShift",{shift_video:s.shift_video,shift_audio:s.shift_audio});
  const scale = image => node("ImageScale",{image,upscale_method:"lanczos",width,height,crop:s.crop});
  const frames = {};
  if (s.photo && !offset) {
    chain[5] = node("LoadImage",{image:s.photo});
    chain[9] = scale(["5",0]);
    frames.first_frame = ["9",0];
  }
  if (s.photo && s.same) frames.last_frame = frames.first_frame;
  else if (s.photo && s.lastFrame) {
    chain[21] = node("LoadImage",{image:s.lastFrame});
    chain[22] = scale(["21",0]);
    frames.last_frame = ["22",0];
  }
  let latent = ["10",1];
  if (s.recording) {
    // Match the actual frame count. Append silence before trimming so even the
    // tail of a short recording is encoded and locked, never filled by H3.
    const duration = length / s.fps;
    chain.recording = node("LoadAudio",{audio:s.recording.file});
    chain.silence = node("EmptyAudio",{duration,sample_rate:32000,channels:2});
    chain.padded = node("AudioConcat",{audio1:["recording",0],audio2:["silence",0],direction:"after"});
    chain.fitted = node("TrimAudioDuration",{audio:["padded",0],start_index:0,duration});
    chain.encoded = node("VAEEncodeAudio",{audio:["fitted",0],vae:["2",0]});
    chain.lockMask = node("SolidMask",{value:0,width:Math.round(duration*40),height:2});
    chain.lockedAudio = node("SetLatentNoiseMask",{samples:["encoded",0],mask:["lockMask",0]});
    chain.joint = node("LTXVConcatAVLatent",{video_latent:latent,audio_latent:["lockedAudio",0]});
    latent = ["joint",0];
  }
  let conditioning = ["10",0];
  if (offset) {
    chain.source = node("LoadVideo",{file:"H3/Director/"+s.continuedFrom.file+" [output]"});
    chain.parts = node("GetVideoComponents",{video:["source",0]});
    chain.tail = node("ImageFromBatch",{image:["parts",0],batch_index:-offset,length:offset});
    chain.size = node("GetImageSize",{image:["parts",0]});
    chain.start = node("ComfyMathExpression",{expression:"(a - "+offset+") / "+s.fps,"values.a":["size",2]});
    chain.sound = node("TrimAudioDuration",{audio:["parts",1],start_index:["start",0],duration:offset/s.fps});
    // H3 center-crops the whole batch to the latent size with Lanczos.
    // Avoid a second resize even if the user switches aspect ratio.
    chain.guide = node("MiniMaxH3AddGuide",{positive:conditioning,latent,vae:["1",0],audio_vae:["2",0],
      image:["tail",0],audio:["sound",0],frame_idx:0});
    conditioning = ["guide",0];
    chain.trim = node("ImageFromBatch",{image:["15",0],batch_index:offset,length});
    chain.trimAudio = node("TrimAudioDuration",{audio:["14",0],start_index:offset/s.fps,duration:length/s.fps});
  }
  for (const [i,{file,time}] of [...(s.timedPhotos || [])].sort(byTime).entries()) {
    // Keep guide IDs separate from the variable-length numeric LoRA chain.
    const id = "moment"+i;
    chain[id+"Load"] = node("LoadImage",{image:file});
    chain[id+"Crop"] = scale([id+"Load",0]);
    chain[id] = node("MiniMaxH3AddGuide",{positive:conditioning,latent:["10",1],
      vae:["1",0],image:[id+"Crop",0],frame_idx:frameAt(time)+offset});
    conditioning = [id,0];
  }
  return {
    ...chain,
    1: node("VAELoader",{vae_name:s.video}),
    2: node("VAELoader",{vae_name:s.audio}),
    3: node("CLIPLoader",{clip_name:s.clip,type:"minimax",device:"default"}),
    4: node("UNETLoader",{unet_name:s.unet,weight_dtype:"default"}),
    6: node("KSamplerSelect",{sampler_name:s.sampler}),
    7: node("RandomNoise",{noise_seed:s.seed}),
    10: node("MiniMaxH3ImageToVideo",{clip:["3",0],vae:["1",0],...frames,prompt,width,height,length:internalFrames(s)}),
    11: s.sigmas ? node("ManualSigmas",{sigmas:s.sigmas.join(", ")}) : node("BasicScheduler",{model,scheduler:s.scheduler,steps:s.steps,denoise:1}),
    12: node("BasicGuider",{model,conditioning}),
    13: node("SamplerCustomAdvanced",{noise:["7",0],guider:["12",0],sampler:["6",0],sigmas:["11",0],latent_image:latent}),
    14: node("VAEDecodeAudio",{samples:["13",0],vae:["2",0]}),
    15: node("VAEDecode",{samples:["13",0],vae:["1",0]}),
    16: node("CreateVideo",{images:[offset?"trim":"15",0],audio:[offset?"trimAudio":"14",0],fps:s.fps,bit_depth:"auto",color_space:"sRGB",chroma_subsampling:"auto",codec:"none"}),
    // Director saves named clips itself, without SaveVideo's counter.
    ...(s.clipName ? {} : {17: node("SaveVideo",{video:["16",0],filename_prefix:"H3/Director/H3-"+s.id,format:"mp4","format.codec":"auto"})}),
    18: node(type,{video:[s.clipName ? "16" : "17",0]})
  };
}
