import { api } from "../../scripts/api.js";
import { app } from "../../scripts/app.js";

// Serialize through ComfyUI so links, reroutes, widgets and bypasses resolve
// exactly as they do for Run. Only walk upstream from the prompt socket.
function textGraph(output, id, type, invalid) {
  const sink = output[id];
  const link = sink?.inputs?.prompt;
  const isLink = value => Array.isArray(value) && value.length === 2 && typeof value[0] === "string" &&
    Number.isInteger(value[1]) && Object.hasOwn(output,value[0]);
  if (sink?.class_type !== type || !isLink(link)) throw new Error(invalid);
  const prompt = Object.create(null);
  prompt[id] = {...sink,inputs:{prompt:link}};
  const pending = [link];
  while (pending.length) {
    const [key] = pending.pop();
    if (String(key) === id) throw new Error(invalid);
    if (Object.hasOwn(prompt,key)) continue;
    const node = output[key];
    prompt[key] = node;
    pending.push(...Object.values(node.inputs).filter(isLink));
  }
  return prompt;
}

async function call(path, body, signal = AbortSignal.timeout(15000)) {
  const options = {cache:"no-store",signal};
  if (body) Object.assign(options,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(body)});
  const response = await api.fetchApi(path,options);
  const data = await response.json();
  if (!response.ok) {
    const issue = Object.values(data.node_errors || {})[0]?.errors?.[0] || data.error;
    throw new Error(issue?.details || issue?.message || issue || response.statusText);
  }
  return data;
}

async function queue(signal) {
  const q = await call("/queue",null,signal);
  return [...q.queue_running,...q.queue_pending];
}

function pause(signal) {
  return new Promise(resolve => {
    const timer = setTimeout(done,750);
    function done() {
      clearTimeout(timer);
      signal.removeEventListener("abort",done);
      resolve();
    }
    signal.addEventListener("abort",done,{once:true});
    if (signal.aborted) done();
  });
}

// Each successful read ends the outage. Retry the same endpoint so a healthy
// queue cannot reset the deadline for an unreachable history endpoint.
async function poll(read, signal, lost) {
  const deadline = performance.now() + 120000;
  while (!signal.aborted) {
    const remaining = Math.ceil(deadline - performance.now());
    if (remaining <= 0) throw new Error(lost);
    try {
      const timeout = AbortSignal.timeout(Math.min(15000,remaining));
      return await read(AbortSignal.any([signal,timeout]));
    } catch {
      if (signal.aborted) return;
      if (performance.now() >= deadline) throw new Error(lost);
      await pause(signal);
    }
  }
}

export async function cancelText(task) {
  task.cancelled = true;
  task.stopPreparing?.();
  task.polling?.abort();
  if (task.queued) await call("/api/jobs/"+task.id+"/cancel",{});
}

export async function getText(task,node,type,t) {
  const graph = app.rootGraph || app.graph;
  const id = String(node.id);
  if (node.graph && node.graph !== graph) throw new Error(t.textLink);
  // A widget on the canvas may serialize asynchronously, before any HTTP request.
  let timer, serialized;
  const timeout = new Promise((resolve,reject) => {
    task.stopPreparing = resolve;
    timer = setTimeout(() => reject(new Error(t.textLost)),15000);
  });
  try {
    serialized = await Promise.race([app.graphToPrompt(graph),timeout]);
  } finally {
    clearTimeout(timer);
    delete task.stopPreparing;
  }
  if (task.cancelled) return;
  const prompt = textGraph(serialized.output,id,type,t.textLink);
  return runText(task,prompt,id,t);
}

export async function runText(task,prompt,id,t) {
  if ((await queue()).length) throw new Error(t.textBusy);
  if (task.cancelled) return;
  const result = await call("/prompt",{
    client_id:api.clientId,prompt_id:task.id,prompt,partial_execution_targets:[id],
    extra_data:{extra_pnginfo:{director_text_request:task.id}}
  });
  if (result.prompt_id !== task.id) throw new Error(t.textLost);
  task.queued = true;
  if (task.cancelled) return cancelText(task);
  task.polling = new AbortController();
  const {signal} = task.polling;
  // History also covers cached nodes and a missed websocket notification.
  const path = "/history/"+task.id;
  while (!task.cancelled) {
    const jobs = await poll(queue,signal,t.textLost);
    if (task.cancelled) return;
    if (!jobs.some(item => item[1] === task.id)) {
      const records = await poll(s => call(path,null,s),signal,t.textLost);
      if (task.cancelled) return;
      const history = records[task.id];
      if (!history) throw new Error(t.textLost);
      for (const [kind,detail] of history.status?.messages || []) {
        if (kind === "execution_interrupted") throw new Error(t.textStopped);
        if (kind === "execution_error")
          throw new Error(detail.exception_message || detail.exception_type || t.textLost);
      }
      const text = history.outputs?.[id]?.director_action?.[0];
      if (typeof text !== "string" || !text.trim()) throw new Error(t.textEmpty);
      return text;
    }
    await pause(signal);
  }
}
