import { api } from "../../scripts/api.js";
import { runText, cancelText } from "./get_text.js";
import { defaultModel, instructionText, instructions, writerGraph } from "./writer_prompt.js";
import { savedDefaults } from "./writer_defaults.js";

async function local(body,signal) {
  const response = await api.fetchApi("/bravikron/h3-director/writer",{
    method:body ? "POST" : "GET", signal,
    headers:{"X-Director":"writer","Content-Type":"application/json"},
    body:JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || response.statusText);
  return result;
}

export function createWriter({ui,el,t,minimize,action,read,write,remove,uuid,current,models}) {
  const label = action.parentElement;
  const launch = el(label.parentElement,"button","Write with AI","insert");
  const undo = el(label.parentElement,"button","Undo","insert");
  label.before(launch,undo);
  undo.hidden = true;
  const panel = el(ui,"dialog","","upscaleOptions writer");
  panel.setAttribute("aria-label",launch.textContent);
  minimize(el(panel,"strong",launch.textContent));
  const idea = el(el(panel,"label","Your idea"),"textarea");
  idea.rows = 3;
  idea.placeholder = "Describe what happens in any language.";
  const select = el(el(panel,"label","Model"),"select");
  const download = el(panel,"button","Download Qwen3-VL 4B in Models");
  const hint = el(panel,"div","","hint");
  const personal = el(panel,"details");
  el(personal,"summary","Your own instructions");
  const extra = el(personal,"textarea");
  extra.setAttribute("aria-label","Your own instructions");
  extra.rows = 3;
  extra.value = read(".writerExtra") || "";
  extra.oninput = () => write(".writerExtra",extra.value);
  const reset = el(personal,"button","Reset");
  const advanced = el(panel,"details");
  el(advanced,"summary","Advanced");
  const template = el(el(advanced,"label","Instructions"),"textarea");
  template.rows = 8;
  const saved = read(".writerInstructions");
  if (saved === instructions || savedDefaults.has(saved)) restoreInstructions();
  else template.value = saved || instructions;
  template.oninput = () => {
    if (template.value === instructions) remove(".writerInstructions");
    else write(".writerInstructions",template.value);
  };
  function restoreInstructions() {
    template.value = instructions;
    remove(".writerInstructions");
  }
  el(advanced,"button","Restore instructions").onclick = restoreInstructions;
  reset.onclick = () => {
    extra.value = "";
    extra.oninput();
    restoreInstructions();
  };
  const error = el(panel,"small");
  error.setAttribute("role","alert");
  const result = el(el(panel,"label","Description"),"textarea");
  result.rows = 6;
  const tools = el(panel,"div","","tools");
  const generate = el(tools,"button","Write","primary");
  const use = el(tools,"button","Use","primary");
  const cancel = el(tools,"button",t.cancel);
  let rows = [], pending, previous, seed, discovery, generated;
  function sync() {
    const row = rows[select.selectedIndex];
    const waiting = !!pending;
    hint.textContent = row && !row.vision ? "Text only. This model cannot see photos." : "";
    select.disabled = waiting || !rows.length;
    idea.disabled = personal.inert = advanced.inert = result.disabled = waiting;
    download.disabled = waiting;
    generate.disabled = waiting || !row || !idea.value.trim();
    generate.textContent = waiting ? "Writing…" : generated ? "Try again" : "Write";
    use.hidden = result.parentElement.hidden = !generated;
    use.disabled = waiting || !result.value.trim();
  }
  idea.oninput = result.oninput = sync;
  select.onchange = () => {
    const row = rows[select.selectedIndex];
    if (row) {
      write(".writerModel",{provider:row.provider,name:row.name});
      download.hidden = true;
    }
    sync();
  };
  launch.onclick = async () => {
    const request = discovery = new AbortController();
    rows = [];
    select.replaceChildren();
    error.textContent = "Looking for local models…";
    result.value = "";
    generated = false;
    download.hidden = true;
    sync();
    panel.showModal();
    idea.focus();
    try {
      const list = await local(undefined,AbortSignal.any([request.signal,AbortSignal.timeout(10000)]));
      if (request.signal.aborted) return;
      rows = list;
      for (const row of rows) el(select,"option",row.provider+" · "+row.name);
      const saved = read(".writerModel");
      const preferred = rows.findIndex(r=>r.provider===saved?.provider && r.name===saved?.name);
      const fallback = rows.findIndex(r=>r.provider==="ComfyUI" && r.name.split(/[\\/]/).pop()===defaultModel);
      download.hidden = preferred >= 0 || fallback >= 0;
      select.selectedIndex = preferred >= 0 ? preferred : Math.max(0,fallback);
      error.textContent = "";
      sync();
    } catch (e) { if (!request.signal.aborted) error.textContent = e.message; }
  };
  function close() {
    discovery?.abort();
    const task = pending;
    if (task) {
      pending = null;
      if (task.controller) {
        task.controller.abort();
        local({id:task.id,cancel:true}).catch(()=>{});
      } else cancelText(task).catch(()=>{});
    }
    panel.close();
  }
  panel.oncancel = e => { e.preventDefault(); close(); };
  cancel.onclick = close;
  download.onclick = () => { close(); models(); };
  generate.onclick = async () => {
    if (pending || generate.disabled) return;
    const task = pending = {id:uuid()};
    error.textContent = "";
    sync();
    try {
      const {provider,name:model,vision} = rows[select.selectedIndex];
      const s = current();
      const images = vision ? [s.photo,s.lastFrame].filter(Boolean) : [];
      const seconds = s.expert?.length == null ? s.seconds : +(s.length/s.fps).toFixed(3);
      const prompt = instructionText(template.value.trim() || instructions,idea.value.trim(),seconds,images.length,extra.value);
      seed = seed == null ? crypto.getRandomValues(new Uint32Array(1))[0] : (seed+1) >>> 0;
      let text;
      if (provider === "ComfyUI") {
        text = await runText(task,writerGraph(model,prompt,seed,images),"writer",t);
      } else {
        task.controller = new AbortController();
        const signal = AbortSignal.any([task.controller.signal,AbortSignal.timeout(360000)]);
        ({text} = await local({id:task.id,provider,model,prompt,seed,images},signal));
      }
      if (task !== pending) return;
      if (!text?.trim()) throw new Error(t.textEmpty);
      result.value = text;
      generated = true;
    } catch(e) {
      if (task === pending) error.textContent = e.message;
    } finally {
      if (task === pending) { pending = null; sync(); }
    }
  };
  function replace(text) {
    action.value = text;
    action.oninput();
    action.focus();
  }
  use.onclick = () => {
    previous = action.value;
    close();
    replace(result.value);
    undo.hidden = false;
  };
  undo.onclick = () => replace(previous);
  return {launch,close,reset:()=>{ undo.hidden = true; }};
}
