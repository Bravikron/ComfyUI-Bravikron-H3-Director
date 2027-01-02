// Read only MP4 box headers and the mdta entry ComfyUI writes for h3_director.
// Never decode the movie, upload it, or execute the archived workflow.
const maxRecord = 8_000_000;
const text = new TextDecoder("utf-8",{fatal:true});
function check(ok) {
  if (!ok) throw new Error("Invalid Director clip");
}

async function box(parent, wanted, start=0) {
  for (let i=0, pos=start; pos<parent.size; i++) {
    check(i<256);
    const header = new DataView(await parent.slice(pos,pos+16).arrayBuffer());
    let size = header.getUint32(0), skip = 8;
    if (size === 1) { size = Number(header.getBigUint64(8)); skip = 16; }
    if (!size) size = parent.size-pos;
    check(size >= skip && size <= parent.size-pos);
    const key = typeof wanted === "number" ? header.getUint32(4) :
      String.fromCharCode(...new Uint8Array(header.buffer,4,4));
    if (key === wanted) return parent.slice(pos+skip,pos+size);
    pos += size;
  }
}

async function embedded(file) {
  const movie = await box(file,"moov");
  check(movie);
  const user = await box(movie,"udta");
  const meta = await box(user || movie,"meta");
  if (!meta) return;
  const keys = await box(meta,"keys",4);
  if (!keys) return;
  check(keys.size <= maxRecord);
  const names = new DataView(await keys.arrayBuffer());
  const count = names.getUint32(4);
  check(count<=4096);
  for (let i=1, pos=8; i<=count; i++) {
    const length = names.getUint32(pos);
    check(length>=8 && pos+length<=keys.size);
    const name = text.decode(new Uint8Array(names.buffer,pos+8,length-8));
    if (name === "h3_director") {
      const list = await box(meta,"ilst",4);
      const data = await box(await box(list,i),"data");
      check(data.size<=maxRecord);
      return JSON.parse(text.decode(await data.slice(8).arrayBuffer()));
    }
    pos += length;
  }
}

// A matching filename alone cannot identify a local MP4 with metadata disabled.
async function sidecar(file, request, view) {
  const {items} = await request("/bravikron/h3-director/clips?preferred="+encodeURIComponent(file.name));
  const item = items.find(row=>row.file===file.name && row.settings && !row.joined);
  check(item);
  const response = await view("/view?"+new URLSearchParams({filename:file.name,subfolder:"H3/Director",type:"output"}));
  const reader = response.body.getReader();
  let pos = 0;
  try {
    check(response.ok && Number(response.headers.get("content-length"))===file.size);
    while (pos<file.size) {
      const {done,value} = await reader.read();
      check(!done && value.length && pos+value.length<=file.size);
      const bytes = new Uint8Array(await file.slice(pos,pos+value.length).arrayBuffer());
      check(value.every((byte,i)=>bytes[i]===byte));
      pos += value.length;
    }
  } finally { await reader.cancel(); }
  return item.settings;
}

const safeName = name => typeof name==="string" && !/[:\0]/.test(name) &&
  name.split(/[\\/]/).every(part=>part && part!=="." && part!=="..");
const photo = path => safeName(path) && /^H3Director\/[^/\\]+\.(png|jpe?g|webp)$/i.test(path);
function validate(s) {
  check(s && JSON.stringify(s).length <= 1_000_000);
  for (const key of ["seconds","gpu","fps"]) check(s[key]===undefined || Number.isFinite(s[key]) && s[key]>0);
  check(typeof s?.id==="string" && /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(s.id));
  check(["fast","pika","quality"].includes(s.mode) && typeof s.action==="string");
  check(Number.isSafeInteger(s.seed) && [s.width,s.height,s.length].every(n=>Number.isInteger(n) && n>0));
  check(s.format===undefined || ["9:16","16:9","2:3","1:1"].includes(s.format));
  check(s.size===undefined || ["small","medium","large","xl"].includes(s.size));
  check(s.variations===undefined || [1,2,4].includes(s.variations));
  for (const key of ["photo","lastPhoto","lastFrame"]) check(s[key]==null || s[key]==="" || photo(s[key]));
  for (const key of ["unet","clip","video","audio","turbo","flex_fl_lora"]) check(s[key]==null || s[key]==="" || safeName(s[key]));
  for (const key of ["action","speech","background","clipName"]) check(s[key]===undefined || typeof s[key]==="string");
  if (s.continuation != null) {
    const c = s.continuation;
    check(photo(c.photo) && typeof c.words === "string" && typeof c.hasWords === "boolean");
    if (c.digest) check(/^[a-f0-9]{64}$/.test(c.digest) && typeof c.quiet === "boolean" &&
      (!s.continuedFrom || (safeName(s.continuedFrom.file) && !/[\\/]/.test(s.continuedFrom.file))));
  }
  if (s.recording) check(safeName(s.recording.file) && !s.recording.file.includes("..")
    && /^audio\/(?:[^/\\]+\/)?[^/\\]+\.(wav|mp3|m4a|flac)$/i.test(s.recording.file)
    && Number.isFinite(s.recording.duration) && s.recording.duration>0);
  if (s.timedPhotos!==undefined) check(Array.isArray(s.timedPhotos) && s.timedPhotos.length<=3 &&
    s.timedPhotos.every(p=>photo(p.file) && Number.isFinite(p.time)));
  if (s.loras!==undefined) check(Array.isArray(s.loras) && s.loras.length<=256 && s.loras.every(row=>
    (row.file==="" || safeName(row.file)) && Number.isFinite(row.strength) &&
    (row.trigger===undefined || typeof row.trigger==="string")));
  if (s.expert!==undefined) {
    check(s.expert && typeof s.expert==="object" && !Array.isArray(s.expert));
    for (const [k,v] of Object.entries(s.expert))
      check(["sampler","scheduler"].includes(k) ? typeof v==="string" :
        ["steps","width","height","shift_video","shift_audio","length"].includes(k) && Number.isFinite(v));
  }
  for (const key of ["same","locked","nearestFrames","gpuChosen"])
    check(s[key]===undefined || typeof s[key]==="boolean");
  check(!Object.hasOwn(s,"__proto__") && !Object.hasOwn(s,"constructor"));
  return s;
}

// Older ComfyUI prompts contain bare Python float constants in is_changed.
function parseRecord(source) {
  let quoted = false;
  return JSON.parse(source.replace(/\\[\s\S]|"|NaN|-?Infinity/g, token => {
    if (token === '"') quoted = !quoted;
    return quoted || token === '"' || token.startsWith("\\") ? token : "null";
  }));
}

export async function clipSettings(file,request,view) {
  if (/\.json$/i.test(file.name)) {
    check(file.size<=maxRecord);
    const record = parseRecord(await file.text());
    check(record.version===1 && !record.joined && typeof record.file==="string" && /\.mp4$/i.test(record.file));
    // Director saves its own output node in the sidecar, including early releases.
    check(record.prompt && Object.values(record.prompt).some(node=>node?.class_type==="BravikronH3Director"));
    return validate(record.settings);
  }
  check(/\.mp4$/i.test(file.name));
  const saved = await embedded(file);
  return validate(saved ?? await sidecar(file,request,view));
}
