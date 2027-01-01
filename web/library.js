import { api } from "../../scripts/api.js";

export function clipStats(item,render,video) {
  const s = item.settings, dims = item.upscale || s;
  const w = video?.videoWidth || dims?.width, h = video?.videoHeight || dims?.height;
  const seconds = video?.duration || (dims?.frames || s?.length)/(dims?.fps || s?.fps);
  const elapsed = Math.round(render || item.upscale?.total_seconds);
  return [w && h && w+"×"+h, Number.isFinite(seconds) && seconds.toFixed(1)+" s",
    elapsed >= 0 && Math.floor(elapsed/60)+":"+String(elapsed%60).padStart(2,"0")].filter(Boolean).join(" · ");
}

export function createLibrary({t,el,main,ui,read,write,request,fail,clearError,restore,continueClip,submit,isBusy,remember,onProgress}) {
  const isAI = item => item?.upscale?.method === "ai" || !!item?.upscale?.dit;
  const badge = item => t.hd + " · " + (isAI(item) ? (item.upscale.strength ?? 100)+"%" : t.quick);
  // "Name", or "Name 2" when the saved file has a number.
  const clipTitle = item => {
    const name = item.settings?.clipName;
    if (typeof name !== "string" || !name) return "";
    const number = item.file.startsWith(name) && item.file.slice(name.length).match(/^ (\d+)(?= 1080p|\.mp4$)/);
    return name + (number ? number[0] : "");
  };
  const panel = el(main,"aside","","viewer");
  const empty = el(panel,"div",t.noSelection,"empty");
  const player = el(panel,"video");
  player.hidden = true;
  player.playsInline = true;
  player.preload = "metadata";
  player.setAttribute("aria-label",t.player);
  const controls = el(panel,"div","","controls");
  const play = el(controls,"button",t.play);
  const position = el(controls,"input");
  Object.assign(position,{type:"range",min:0,max:1,step:0.01,value:0,title:t.seek});
  const time = el(controls,"span","0:00");
  const sound = el(controls,"button",t.mute);
  const volume = el(controls,"input");
  Object.assign(volume,{type:"range",min:0,max:1,step:0.05,value:1,title:t.volume});
  const fullscreen = el(controls,"button","⛶");
  fullscreen.title = t.fullscreen;
  fullscreen.setAttribute("aria-label",t.fullscreen);
  const toggle = () => {
    if (player.paused) player.play().catch(fail);
    else player.pause();
  };
  play.onclick = player.onclick = toggle;
  player.onplay = () => { play.textContent = t.pause; };
  player.onpause = () => { play.textContent = t.play; };
  player.onloadedmetadata = () => {
    player.style.setProperty("--ratio",player.videoWidth/player.videoHeight);
    position.max = player.duration;
  };
  player.ontimeupdate = () => {
    position.value = player.currentTime;
    time.textContent = duration(player.currentTime*1000);
  };
  position.oninput = () => { player.currentTime = Number(position.value); };
  sound.onclick = () => { player.muted = !player.muted; };
  volume.oninput = () => { player.volume = Number(volume.value); player.muted = false; };
  player.onvolumechange = () => {
    sound.textContent = player.muted ? t.unmute : t.mute;
    volume.value = player.muted ? 0 : player.volume;
  };
  fullscreen.onclick = () => {
    const action = ui.fullscreenElement ? document.exitFullscreen() : panel.requestFullscreen();
    action.catch(fail);
  };
  const caption = el(panel,"div","","caption");
  const buttons = el(panel,"div","","tools");
  const use = el(buttons,"button",t.use);
  const next = el(buttons,"button",t.continue);
  next.title = t.continueHint;
  const joinTools = el(buttons,"div","","joinTools");
  const join = el(joinTools,"button",t.join);
  join.title = t.joinHint;
  const pauseLabel = el(joinTools,"label");
  pauseLabel.title = t.shortenHint;
  const shorten = el(pauseLabel,"input");
  shorten.type = "checkbox";
  shorten.checked = false;
  el(pauseLabel,"span",t.shortenStillPause);
  let joining = false;
  join.onclick = async () => {
    if (!selected?.canJoin || joining || deleting || isBusy()) return;
    const {file,revision} = selected;
    joining = true;
    clearError();
    update();
    try {
      const body = {file,revision};
      if (shorten.checked) body.shortenStillPause = true;
      const {file:output,reused} = await request("/bravikron/h3-director/join",body);
      await refresh(output,reused ? body : null);
    } catch (e) { fail(e); }
    finally { joining = false; update(); }
  };
  next.onclick = async () => {
    try { await continueClip(selected); } catch (e) { fail(e); }
  };
  const quality = el(buttons,"button",t.sameQuality);
  const upscale = el(buttons,"button",t.upscale);
  const reason = el(panel,"div","","hint");
  reason.setAttribute("role","status");
  const meter = el(main.firstElementChild,"div","","meter");
  const bar = el(meter,"progress");
  bar.max = 100;
  const stats = el(meter,"div");
  const library = el(ui,"section","","library");
  const title = el(library,"div","","libraryTitle");
  el(title,"b",t.recent);
  const loadClip = el(title,"button",t.loadClip);
  const redo = el(title,"button",t.redo);
  redo.title = t.redoHint;
  redo.onclick = () => submit("redo",selected);
  const remove = el(title,"button",t.delete,"delete");
  let deleting = false;
  const folder = el(title,"button",t.folder);
  const rail = el(library,"div","","rail");
  let actionNotice = "";
  let selected, unavailable = "", serial = 0, clock = null;
  let progress = read(".progress"), viewerRevision = 0;
  const url = file => api.apiURL("/view?"+new URLSearchParams({filename:file,subfolder:"H3/Director",type:"output"}));
  function update() {
    const s = selected?.settings;
    empty.hidden = !!selected;
    controls.hidden = player.hidden = caption.hidden = buttons.hidden = reason.hidden = !selected;
    remove.hidden = !s;
    loadClip.disabled = remove.disabled = isBusy() || deleting || joining;
    use.disabled = !s || isBusy() || !!selected?.joined;
    next.disabled = use.disabled || deleting;
    redo.hidden = !s || !!selected.joined || !!selected.upscale;
    redo.disabled = redo.hidden || next.disabled || joining;
    joinTools.hidden = join.hidden = !selected?.canJoin;
    shorten.disabled = join.disabled = joining || deleting || isBusy();
    join.textContent = joining ? t.joining : t.join;
    quality.hidden = !s || !["fast","pika"].includes(s.mode);
    quality.disabled = isBusy();
    const why = selected?.available === false ? (selected.upscale ? t.noOriginal : t.noSource) : "";
    const messages = [why,selected?.joinNotice,actionNotice];
    const saved = selected?.shortenedFrames;
    if (!why && Number.isInteger(saved) && s?.fps > 0 && (saved || !selected.joinNotice)) {
      messages.push(saved ? t.shortened.replace("{seconds}",(saved/s.fps).toFixed(2))
        .replace("{frames}",saved) : t.noPause);
    }
    if (selected?.joined) messages.push(t.continueOriginal);
    reason.textContent = messages.filter(Boolean).join("\n");
    upscale.disabled = !selected || !!why || isBusy() || !!(selected.joined && selected.upscale);
    upscale.textContent = isAI(selected) ? t.adjust : t.upscale;
    upscale.title = why;
  }
  function select(item,autoplay=false) {
    if (item?.file !== selected?.file) { shorten.checked = false; actionNotice = ""; }
    selected = item;
    play.textContent = t.play;
    position.value = 0;
    time.textContent = "00:00";
    for (const button of rail.querySelectorAll("button")) {
      button.setAttribute("aria-pressed",String(button.dataset.file === item?.file));
    }
    if (!item) {
      player.pause();
      player.removeAttribute("src");
      player.load();
      caption.textContent = t.noSelection;
    } else {
      write(".selected",item.file);
      player.pause();
      player.src = url(item.file);
      const s = item.settings;
      const dimensions = item.upscale || s;
      player.style.setProperty("--ratio",dimensions?.width / dimensions?.height || 1);
      caption.textContent = [clipTitle(item),item.upscale ? badge(item) : "",s && t[s.mode],
        dimensions && dimensions.width+" × "+dimensions.height,
        s && !item.joined && t.seed+" "+s.seed,new Date(item.time).toLocaleString("en-GB")].filter(Boolean).join(" · ");
      if (autoplay) player.play().catch(e => { if (e.name !== "AbortError") fail(e); });
    }
    update();
  }
  function clearViewer(running) {
    viewerRevision++;
    const snapshot = {selected,progress,wanted:read(".selected")};
    write(".selected","");
    select(null);
    if (!running) finish();
    return snapshot;
  }
  function restoreViewer(snapshot) {
    viewerRevision++;
    if (!progress && snapshot.progress?.done) {
      progress = snapshot.progress;
      write(".progress",progress);
      show();
    }
    const file = snapshot.selected?.file ?? snapshot.wanted;
    write(".selected",file);
    if (!file || [...rail.querySelectorAll("button")].some(b=>b.dataset.file === file))
      select(snapshot.selected);
  }
  async function refresh(preferred,reopened=null,elapsed) {
    const token = ++serial, viewer = viewerRevision;
    try {
      const query = reopened ? "?preferred="+encodeURIComponent(preferred) : "";
      const {items,seed,maxCost} = await request("/bravikron/h3-director/clips"+query);
      // Key measurements by the MP4 revision so a reused filename never inherits a time.
      const timings = read(".renderSeconds") || {};
      const target = items.find(item=>item.file===preferred);
      if (elapsed > 0 && target?.revision) {
        timings[target.revision] = elapsed;
        write(".renderSeconds",timings);
      }
      if (token !== serial) return;
      remember(maxCost);
      unavailable = seed.reason || "";
      rail.replaceChildren();
      for (const item of items) {
        const button = el(rail,"button");
        button.dataset.file = item.file;
        button.title = item.file;
        const frame = el(button,"div","","preview");
        const thumb = el(frame,"video");
        const render = timings[item.revision];
        const stats = el(button,"div",clipStats(item,render),"clipStats");
        thumb.muted = true;
        thumb.playsInline = true;
        thumb.preload = "metadata";
        thumb.src = url(item.file)+"#t=0.1";
        const s = item.settings;
        const dims = item.upscale || s;
        const stamp = new Date(item.time).toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit"});
        const label = item.upscale ? badge(item) : (item.joined ? t.joined : t[s?.mode] || t.clip);
        const name = clipTitle(item);
        button.title = [name,label,stamp,item.file].filter(Boolean).join(" · ");
        button.setAttribute("aria-label",button.title);
        thumb.style.aspectRatio = dims?.width / dims?.height || 1;
        thumb.onloadedmetadata = () => {
          thumb.style.aspectRatio = thumb.videoWidth/thumb.videoHeight;
          stats.textContent = clipStats(item,render,thumb);
        };
        const text = el(frame,"span",name ? "" : label);
        if (name) {
          el(text,"b",name);
          el(text,"small",label);
        }
        button.onclick = () => select(item,true);
      }
      if (!items.length) el(rail,"div",t.noClips,"hint");
      const wanted = (viewer === viewerRevision && preferred) || read(".selected");
      const match = items.find(item => item.file === wanted);
      if (viewer === viewerRevision && reopened && match) {
        const joinNotice = reopened.shortenStillPause && !match.shortenedFrames ? t.noPauseReused : t.alreadyJoined;
        select({...match,joinNotice});
      } else select(wanted === "" ? null : match || items[0]);
    } catch(e) { fail(e); }
  }
  remove.onclick = async () => {
    if (!selected || isBusy() || deleting) return;
    const {file,revision} = selected;
    if (!window.confirm(t.confirmDelete.replace("{file}",() => file))) return;
    deleting = true;
    update();
    // Release the player and thumbnail file handles before deleting on Windows.
    player.pause();
    for (const media of [player,...rail.querySelectorAll("video")]) {
      media.removeAttribute("src");
      media.load();
    }
    try {
      const result = await api.fetchApi("/bravikron/h3-director/delete",{
        method:"POST", headers:{"Content-Type":"application/json","X-Director":"delete"},
        body:JSON.stringify({file,revision})
      });
      if (!result.ok) throw new Error(await result.text());
      write(".selected",null);
    } catch (e) { fail(e); }
    finally { deleting = false; await refresh(); update(); }
  };
  folder.onclick = async () => {
    try {
      const res = await api.fetchApi("/bravikron/h3-director/folder",{
        method:"POST",headers:{"X-Director":"folder"}
      });
      if (!res.ok) throw new Error(await res.text());
    } catch(e) { fail(e); }
  };
  use.onclick = async () => {
    try { await restore(selected.settings); } catch(e) { fail(e); }
  };
  quality.onclick = () => submit("quality",selected);
  const popup = el(ui,"dialog","","upscaleOptions");
  const heading = el(popup,"strong",t.upscaleTitle);
  const methods = el(popup,"div","","row");
  const quick = el(methods,"button",t.quick);
  const ai = el(methods,"button",t.ai);
  const explanation = el(popup,"div","","hint");
  const sizes = el(popup,"div","","row");
  el(sizes,"span",t.aiSize);
  const balanced = el(sizes,"button",t.balanced);
  const full = el(sizes,"button",t.full);
  const sizeHint = el(popup,"div","","hint");
  let size;
  balanced.onclick = () => { size = "balanced"; chooseMethod(method); };
  full.onclick = () => { size = "full"; chooseMethod(method); };
  const mix = el(popup,"label",t.mix);
  const percent = el(mix,"output");
  const strength = el(mix,"input");
  Object.assign(strength,{type:"range",min:"0",max:"100",step:"1"});
  strength.title = t.tip_mix;
  strength.setAttribute("aria-label",t.mix);
  const reuseLine = el(popup,"label","","reuse");
  const reuse = el(reuseLine,"input");
  reuseLine.title = t.tip_reuse;
  reuse.type = "checkbox";
  el(reuseLine,"span",t.reuse);
  const warning = el(popup,"div","","hint");
  const actions = el(popup,"div","","tools");
  el(actions,"button",t.cancel).onclick = () => popup.close();
  const start = el(actions,"button",t.startUpscale,"primary");
  let target, method, missingExtension = false;
  function setSeedExtension(installed) {
    missingExtension = !installed;
    if (popup.open) chooseMethod(method);
  }
  function chooseMethod(value) {
    method = value;
    const neural = method === "ai";
    const cached = target.reuse && reuse.checked;
    quick.setAttribute("aria-pressed",String(!neural));
    ai.setAttribute("aria-pressed",String(neural));
    ai.disabled = !!target.joined || (!!unavailable && !target.reuse);
    mix.hidden = !neural;
    percent.textContent = strength.value+"%";
    reuseLine.hidden = !neural || !target.reuse;
    reuse.disabled = !!unavailable;
    const active = neural && Number(strength.value) > 0;
    sizes.hidden = sizeHint.hidden = !active || cached;
    balanced.setAttribute("aria-pressed", String(size === "balanced"));
    full.setAttribute("aria-pressed", String(size === "full"));
    sizeHint.textContent = size === "balanced" ? t.balancedHelp : t.fullHelp;
    start.textContent = active && cached ? t.adjust : t.startUpscale;
    explanation.textContent = neural ? t.aiHelp : t.quickHelp;
    const reason = missingExtension ? t.noSeed : unavailable;
    warning.textContent = active && cached ? t.detailReady : neural && !active ? t.reuseHint : reason;
  }
  quick.onclick = () => chooseMethod("quick");
  ai.onclick = () => chooseMethod("ai");
  strength.oninput = reuse.onchange = () => chooseMethod(method);
  upscale.onclick = () => {
    target = selected;
    player.pause();
    heading.textContent = isAI(target) ? t.adjust : t.upscaleTitle;
    strength.value = isAI(target) ? target.upscale.strength ?? 100 : 40;
    size = target.upscale?.ai_size || "balanced";
    reuse.checked = !!target.reuse;
    chooseMethod(!target.joined && (target.reuse || (isAI(target) && !unavailable)) ? "ai" : "quick");
    popup.showModal();
  };
  start.onclick = () => {
    popup.close();
    if (target !== selected || isBusy()) return;
    const saved = method === "ai" && reuse.checked && Number(strength.value) > 0;
    submit("upscale",{...target,options:{method,strength:Number(strength.value),
      reuse:saved,ai_size:saved ? target.detailSize : size}});
  };

  const duration = ms => {
    const seconds = Math.max(0,Math.floor(ms/1000));
    return [Math.floor(seconds/60),seconds%60].map(n => String(n).padStart(2,"0")).join(":");
  };
  function show() {
    meter.hidden = !progress;
    if (!progress) { onProgress?.(null); bar.value = 0; stats.textContent = ""; return; }
    const {value,max,start,end,up,done} = progress;
    const percent = done ? 100 : max ? Math.min(99,Math.floor(value*100/max)) : 0;
    bar.value = percent;
    onProgress?.(percent);
    if (up && done) {
      stats.textContent = start != null && end != null
        ? t.finished+" · "+duration(end-start) : t.finished;
      return;
    }
    if (up && progress.part) {
      const remaining = progress.remaining == null ? null : Math.max(0,
        progress.remaining*1000 - (Date.now()-progress.reportedAt));
      stats.textContent = [percent+"%",t.part.replace("{n}",progress.part).replace("{of}",progress.parts),
        t[progress.stage],start ? t.elapsed+" "+duration((end || Date.now())-start) : "",
        remaining >= 1000 ? t.left+" "+duration(remaining) : ""].filter(Boolean).join(" · ");
      return;
    }
    stats.textContent = [percent+"%", progress.frames ? progress.frames+t.frames : "", max ? (up ? t.framesLabel : t.step)+" "+value+" / "+max : "",
      start ? t.elapsed+" "+duration((end || Date.now())-start) : ""].filter(Boolean).join(" · ");
  }
  function begin(id) {
    if (progress?.id !== id) {
      const submitted = read(".submitted");
      progress = {id,value:0,frames:submitted?.frames,max:submitted?.steps || 0,up:!!submitted?.up};
      write(".progress",progress);
    }
    if (!clock && !progress.done) clock = setInterval(show,1000);
    show();
  }
  function report(id,value,max) {
    if (progress?.id !== id || progress.done) return;
    progress.start ||= Date.now();
    if (max && value >= progress.value) Object.assign(progress,{value,max});
    write(".progress",progress);
    show();
  }
  api.addEventListener("progress",({detail:d}) => {
    if (String(d.node) === "13" && !progress?.up) report(d.prompt_id,d.value,d.max);
  });
  api.addEventListener("execution_start",({detail:d}) => {
    if (read(".job") === d.prompt_id) { begin(d.prompt_id); report(d.prompt_id); }
  });
  async function poll(id) {
    begin(id);
    report(id);
    try {
      const state = await request("/bravikron/h3-director/progress?id="+encodeURIComponent(id));
      if (state.part && progress?.id === id && !progress.done) {
        Object.assign(progress,{part:state.part,parts:state.parts,stage:state.stage,
          remaining:state.remaining,reportedAt:Date.now()});
      }
      report(id,state.value,state.max);
    } catch { /* Live socket events still work without polling. */ }
  }
  function finish(file,messages=[]) {
    clearInterval(clock);
    clock = null;
    if (file) {
      const stamp = event => messages.find(([name]) => name === event)?.[1]?.timestamp;
      const start = stamp("execution_start"), end = stamp("execution_success");
      if (progress) {
        Object.assign(progress,{done:true,end:Date.now(),value:progress.max});
        if (Number.isFinite(start) && Number.isFinite(end) && end >= start)
          Object.assign(progress,{start,end});
      }
      refresh(file,null,(end-start)/1000);
    } else progress = null;
    write(".progress",progress);
    show();
  }
  function close() {
    player.pause();
    popup.close();
    clearInterval(clock);
    clock = null;
  }
  show(); update();
  async function refreshSeed() {
    const {seed} = await request("/bravikron/h3-director/clips");
    unavailable = seed.reason || "";
    if (popup.open) chooseMethod(method);
    update();
  }
  return {notice:message=>{ actionNotice = message; update(); },loadClip,clearViewer,restoreViewer,update,refresh,close,begin,poll,finish,popup,actions,refreshSeed,setSeedExtension};
}
