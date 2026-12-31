import { api } from "../../scripts/api.js";

import { defaultModel } from "./writer_prompt.js";

const endpoint = "/bravikron/h3-director/downloads";
const live = state => ["running","checking","paused","retrying","cancelling"].includes(state);
function bytes(n) {
  const scale = n >= 1e9 ? 3 : n >= 1e6 ? 2 : n >= 1e3 ? 1 : 0;
  return (n/1000**scale).toFixed(scale ? 2 : 0)+" "+["B","KB","MB","GB"][scale];
}
const total = rows => bytes(rows.reduce((sum,item) => sum+item.size,0));

export function createDownloads({ui,el,t,models,fields,selects,library,reload}) {
  const review = el(ui,"dialog","","downloadDialog");
  const area = el(fields.parentElement,"div","","downloads");
  fields.after(area);
  const seed = el(library.popup,"div","","downloads");
  library.actions.before(seed);
  const status = [area,seed].map(parent => {
    const node = el(parent,"div","","transfer");
    node.setAttribute("role","status");
    return node;
  });
  const seedList = el(seed,"div");
  const modelList = el(area,"div");
  let info, transfer, timer, error = "", loading = false;
  const versions = new Set();
  const link = (parent,text,href) => {
    const a = el(parent,"a",text);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
  };
  async function call(data,path="") {
    const headers = {"X-Director":"downloads"};
    const opts = {headers,cache:"no-store"};
    if (data) {
      opts.method = "POST";
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(data);
    }
    const response = await api.fetchApi(endpoint+path,opts);
    if (!response.ok) {
      const problem = await response.json().catch(()=>({}));
      throw new Error(t[problem.error] || t.dlConnect);
    }
    return await response.json();
  }
  function button(parent,title,fn) {
    const b = el(parent,"button",title);
    b.type = "button";
    b.onclick = async event => {
      event.preventDefault();
      if (b.disabled) return;
      b.disabled = true;
      try { await fn(); }
      catch(e) { error = e.message; paint(); }
      finally { b.disabled = false; }
    };
    return b;
  }
  function showState() {
    for (const node of status) {
      node.replaceChildren();
      if (error) el(node,"small",error);
      const x = transfer;
      if (!x?.state) continue;
      if (["ready","restart","cancelled"].includes(x.state)) {
        el(node,"b",t["dl_"+x.state]);
        continue;
      }
      el(node,"div",x.index+" / "+x.count+" · "+x.name);
      if (x.state === "error") {
        el(node,"small",t[x.error] || t.dlConnect);
        const row = info?.items.find(i=>i.name === x.name);
        if (row) link(node,t.dlPage,row.page);
        if (row && !row.present && x.error !== "dlHash")
          button(node,t.retry,()=>reviewFiles([row]));
        button(node,t.cancel,()=>control("cancel"));
        continue;
      }
      const bar = el(node,"progress");
      bar.max = x.size;
      bar.value = x.done;
      const label = [t["dl_"+x.state],(100*x.done/x.size).toFixed(1)+"%"];
      if (x.speed > 0) {
        const sec = Math.ceil((x.size-x.done)/x.speed);
        label.push(bytes(x.speed)+"/s",t.left+" "+Math.floor(sec/60)+":"+String(sec%60).padStart(2,"0"));
      }
      el(node,"div",label.join(" · "));
      if (x.state==="paused") button(node,t.dlResume,()=>control("resume"));
      if (x.state==="running" || x.state==="retrying") button(node,t.dlPause,()=>control("pause"));
      button(node,t.cancel,()=>control("cancel"));
    }
  }
  function offer(parent,row) {
    link(parent,t.dlPage,row.page);
    if (row.verified && !live(transfer?.state))
      button(parent,t.dlDownload+" · "+bytes(row.size),()=>reviewFiles([row]));
  }
  function bulk(parent,rows) {
    const files = rows.filter(r=>r.verified);
    if (files.length > 1 && !live(transfer?.state))
      button(parent,t.dlAll+" · "+total(files),()=>reviewFiles(files));
  }
  function paint() {
    showState();
    fields.querySelectorAll(".modelDownload").forEach(n=>n.remove());
    seedList.replaceChildren();
    modelList.replaceChildren();
    if (!info) return;
    if (!info.extension) {
      el(seedList,"div",t.dlManager);
      link(seedList,t.dlExtensionPage,"https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler#-installation");
    } else {
      const missing = info.items.filter(r=>r.folder==="seedvr2" && !r.present);
      for (const row of missing) {
        const line = el(seedList,"div",row.name,"modelDownload");
        offer(line,row);
      }
      bulk(seedList,missing);
    }
    const h3 = [];
    for (const [field,select] of Object.entries(selects)) {
      if (!select.isConnected || select.value) continue;
      const row = info.items.find(r=>r.name===models[field][1]);
      if (!row || row.present) continue;
      h3.push(row);
      const line = el(select.parentElement,"div",row.name,"modelDownload");
      if (select.parentElement.hidden) modelList.append(line);
      offer(line,row);
    }
    bulk(modelList,h3);
    const writer = info.items.find(r=>r.name===defaultModel && !r.present);
    if (writer) offer(el(modelList,"div","Write with AI · "+writer.name,"modelDownload"),writer);
  }
  async function reviewFiles(rows) {
    error = "";
    const plan = await call({action:"plan",names:rows.map(r=>r.name)});
    review.replaceChildren();
    el(review,"strong",t.dlReview+" · "+total(plan.rows));
    for (const row of plan.rows) {
      const box = el(review,"div","","fileReview");
      el(box,"b",row.name);
      el(box,"div",bytes(row.size)+" · "+row.host);
      el(box,"div",row.path);
      el(box,"div",t.dlFree+" "+bytes(row.free));
      if (row.have) el(box,"div",t.dlPartial+" "+bytes(row.have));
      link(box,t.dlPage,row.page);
      link(box,t.dlLicense,row.license);
    }
    const h3 = plan.rows.find(file => rows.some(r => r.name === file.name && r.name !== defaultModel && r.folder !== "seedvr2"));
    let consent;
    if (h3) {
      const line = el(review,"label","","reuse");
      consent = el(line,"input");
      consent.type = "checkbox";
      consent.autocomplete = "off";
      consent.checked = false;
      const text = el(line,"span",t.dlH3Ack+" ");
      link(text,t.dlH3Link,h3.license);
      text.append(" · ");
      link(text,t.dlH3Request,"https://platform.minimax.io/h3-license");
    }
    const message = el(review,"small",plan.enough ? "" : t.dlSpace);
    const actions = el(review,"div","","tools");
    button(actions,t.cancel,()=>review.close());
    const confirm = button(actions,t.dlConfirm,async () => {
      if (consent) consent.disabled = true;
      try {
        transfer = await call({action:"start",token:plan.token});
        review.close();
        paint();
        schedule();
      } catch(e) { message.textContent = e.message; }
      finally { if (consent) consent.disabled = false; }
    });
    confirm.className = "primary";
    const updateConfirm = () => { confirm.disabled = !plan.enough || (consent && !consent.checked); };
    if (consent) consent.onchange = updateConfirm;
    updateConfirm();
    review.showModal();
  }
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(poll,700);
  }
  async function poll() {
    try {
      transfer = await call(null,"/status");
      error = "";
      await receive();
    } catch { error = t.dlConnect; showState(); schedule(); }
  }
  async function control(action) {
    error = "";
    transfer = await call({action,id:transfer.id});
    await receive();
  }
  async function receive() {
    showState();
    const completed = transfer?.completed || [];
    const key = transfer?.id+"/"+completed.length;
    if (completed.length && !versions.has(key)) {
      versions.add(key);
      await reload(completed);
      await library.refreshSeed();
    }
    if (live(transfer?.state)) schedule();
    else paint();
  }
  async function refresh() {
    if (loading) return;
    loading = true;
    try {
      info = await call();
      library.setSeedExtension(info.extension);
      transfer = info.transfer;
      error = "";
      if (transfer?.completed?.length) versions.add(transfer.id+"/"+transfer.completed.length);
      if (live(transfer?.state)) schedule();
    } catch(e) { info = null; error = e.message; }
    finally { loading = false; paint(); }
  }
  return {refresh,paint};
}
