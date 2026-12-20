"use strict";
const themeKey = "codex-board-theme";
const root = document.documentElement;
// Set the palette before the first paint, even when the saved theme is light.
function readTheme() {
  try { return localStorage.getItem(themeKey) === "light" ? "light" : "dark"; }
  catch { return "dark"; }
}
root.dataset.theme = readTheme();
document.addEventListener("DOMContentLoaded", startBoard, {once:true});

function startBoard() {
  const bridge=location.origin==="https://calico.invalid" && window.chrome?.webview;
  const notify=command=>{if(bridge)bridge.postMessage(command);};
  const calls=new Map();
  let next=0;
  const session = "calico-active-session";
  if (/^#[a-zA-Z0-9_-]{43}$/.test(location.hash)) {
    sessionStorage.setItem(session,location.hash.slice(1));
    history.replaceState(null,"","/");
  }
  const access=sessionStorage.getItem(session)||"";
  let installed="";
  const $ = selector => document.querySelector(selector);
  const paths = {
    compact: "M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M14 3v18",
    pin: "m15 3 6 6-3 1-4 5-.5 4.5-9-9L9 10l5-4 1-3ZM9 15l-6 6",
    sun: "M16.5 12a4.5 4.5 0 1 1-9 0 4.5 4.5 0 1 1 9 0M12 2v2M12 20v2M2 12h2M20 12h2M4.93 4.93l1.42 1.42M17.65 17.65l1.42 1.42M4.93 19.07l1.42-1.42M17.65 6.35l1.42-1.42",
    moon: "M20.8 14A9.2 9.2 0 0 1 10 3.2 9 9 0 1 0 20.8 14Z",
    refresh: "M20 11a8 8 0 1 0-2 6M20 4v7h-7",
    help: "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M9.5 9a2.5 2.5 0 1 1 3.7 2.2c-1 .6-1.2 1-1.2 2M12 16.5v.1",
    search: "M18.5 10.5a8 8 0 1 1-16 0 8 8 0 1 1 16 0M16.3 16.3l5 5",
    folder: "M3 6a2 2 0 0 1 2-2h5l2.3 2.5H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 10h18",
    chevron: "M6 9l6 6 6-6",
    sort: "M7 19V5M3 9l4-4 4 4M17 5v14m-4-4 4 4 4-4",
    chat: "M3 6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-8l-6 4v-5a3 3 0 0 1-1-2ZM8 9h8M8 12h5",
    go: "M6 18 18 6M6 6h12v12",
    close: "M6 6l12 12M18 6 6 18",
    add: "M12 5v14M5 12h14",
    reopen: "M3 10h12a6 6 0 0 1 0 12h-3M9 4l-6 6 6 6",
    lock: "M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm1 0V7a5 5 0 1 1 10 0v3M12 14v3"
  };
  function icon(type) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", paths[type]);
    svg.append(path);
    return svg;
  }
  document.querySelectorAll("[data-icon]").forEach(el => el.prepend(icon(el.dataset.icon)));
  const themeButton = $("#theme");
  function showTheme(theme) {
    root.dataset.theme = theme;
    notify(theme);
    const dark = theme === "dark";
    themeButton.replaceChildren(icon(dark ? "sun" : "moon"));
    themeButton.title = dark ? "Switch to light mode" : "Switch to dark mode";
    themeButton.setAttribute("aria-label", themeButton.title);
  }
  showTheme(root.dataset.theme);
  themeButton.onclick = () => {
    showTheme(root.dataset.theme === "dark" ? "light" : "dark");
    try { localStorage.setItem(themeKey, root.dataset.theme); }
    catch { toast("This browser can only keep the theme until you reload."); }
  };
  window.addEventListener("storage", event => {
    if (event.key === themeKey || event.key === null) showTheme(readTheme());
  });
  const tabs = [...document.querySelectorAll("[data-view]")];
  const search = $("#query"), project = $("#project"), sort = $("#sort"), list = $("#rows");
  const lines = {
    active: ["Active conversations", "Chats stay here until you close them. A new message brings them back."],
    closed: ["Closed for now", "Reopen a chat here or send a new message in Codex to bring it back."],
    all: ["All conversations", "Search every unarchived local Codex chat. Add any conversation to Active."]
  };
  function projectColor(name) {
    if (name === "No project") return "";
    const palette = ["lavender", "gold", "blue", "mint", "pink"];
    let color = 0;
    for (const ch of name) color = (color * 31 + ch.codePointAt(0)) % palette.length;
    return palette[color];
  }
  const collator = new Intl.Collator(undefined,{sensitivity:"base",numeric:true});
  let rows = [], view = "active", prior = "active", statusFilter = "", loading = false;
  let loaded = false, mutating = false, revision = 0, toastTimer, previous = "", projectsKey = "";
  const fmt = new Intl.DateTimeFormat(undefined,{month:"short",day:"numeric"});
  const words = value => value.trim().toLowerCase().normalize("NFKD").replace(/\p{M}/gu,"");
  function age(ms) {
    const minutes = Math.floor((Date.now() - ms)/60000);
    if (minutes < 1) return "Just now";
    if (minutes < 60) return minutes+" min ago";
    if (minutes < 1440) return Math.floor(minutes/60)+" hr ago";
    return fmt.format(ms);
  }
  function element(tag, cls, text) {
    const el=document.createElement(tag);
    if (cls) el.className=cls;
    if (text) el.textContent=text;
    return el;
  }
  function rowItem(row) {
    const li=element("li"), summary=element("div","summary");
    const attention=row.waiting==="approval"?"Check approval":row.waiting==="question"?"Question for you":"";
    const chat=element("button","chat"), status=element("span",attention?"status waiting":row.working?"status on":"status");
    chat.dataset.id=row.id;
    chat.dataset.action="open";
    chat.title="Open in Codex"+(row.state==="active"?"":" and add to Active");
    const labelText=attention||(row.working?"Working":"");
    chat.setAttribute("aria-label",chat.title+" · "+row.name+(labelText?" · "+labelText:""));
    status.title=attention?attention+" · Open in Codex to check":row.working?"Codex is working":"Conversation";
    status.setAttribute("aria-hidden","true");
    status.append(attention?"?":row.working?$(".waves").cloneNode(true):icon("chat"));
    const name=element("span","name",row.name);
    if (attention) name.append(element("span","attention",attention));
    const arrow=icon("go");
    arrow.classList.add("go");
    chat.append(status,name,arrow);
    summary.append(chat);
    const tag=element("span","tag "+projectColor(row.project));
    tag.append(icon("folder"),element("span","",row.project));
    tag.title=row.project;
    const time=element("time","time",age(row.activity));
    time.title=new Date(row.activity).toLocaleString();
    time.dateTime=new Date(row.activity).toISOString();
    const [action,label]=row.state==="active"?["close","Close for now"]:
                         row.state==="closed"?["reopen","Reopen"]:["add","Add"];
    const btn=element("button","action "+action);
    btn.dataset.action=action==="reopen"?"add":action;
    btn.dataset.id=row.id;
    btn.title=action==="close"?"Hide from Active and keep the original chat":"Add to Active";
    btn.setAttribute("aria-label",label+" · "+row.name);
    btn.append(icon(action),document.createTextNode(label));
    li.append(summary,tag,time,btn);
    return li;
  }
  function render() {
    const query=words(search.value).split(/\s+/).filter(Boolean);
    const projects=[...new Set(rows.map(r=>r.project))].sort(collator.compare);
    if (projectsKey!==JSON.stringify(projects)) {
      const original=project.value;
      projectsKey=JSON.stringify(projects);
      project.replaceChildren(new Option("All projects",""),...projects.map(name=>new Option(name,name)));
      project.value=projects.includes(original)?original:"";
    }
    const matches=rows.filter(r=>(!project.value||r.project===project.value)
      && (!query.length||query.every(q=>words(r.name+" "+r.project).includes(q))));
    const current=matches.filter(r=>view==="all"||r.state===view);
    const matchesStatus=r=>!statusFilter||r[statusFilter];
    function updateFilter(key, counter, label) {
      const button=$("#"+key), count=current.filter(r=>r[key]).length, selected=statusFilter===key;
      button.hidden=!count&&!selected;
      button.setAttribute("aria-pressed",String(selected));
      const text=count+" "+label+(selected?" ×":"");
      if ($(counter).textContent!==text) $(counter).textContent=text;
      button.title=selected?"Show all statuses":"Show "+label+" only";
      return count;
    }
    const waiting=updateFilter("waiting","#needs","waiting");
    updateFilter("working","#running","working");
    for (const tab of tabs) {
      const group=tab.dataset.view;
      tab.setAttribute("aria-pressed",String(view===group));
      tab.querySelector("span").textContent=matches.filter(r=>(group==="all"||r.state===group)&&matchesStatus(r)).length;
    }
    $("#title").textContent=lines[view][0];
    $("#line").textContent=lines[view][1];
    document.title=(waiting?"("+waiting+" waiting) ":"")+lines[view][0]+" · Calico";
    const shown=current.filter(matchesStatus);
    const stamp=r=>view==="all"?r.activity:r.order;
    shown.sort((a,b)=>{
      if (view==="active" && sort.value==="latest" && !!a.waiting!==!!b.waiting) return a.waiting?-1:1;
      if (sort.value==="name") return collator.compare(a.name,b.name);
      if (sort.value==="project"){
        const delta=collator.compare(a.project,b.project);
        if (delta) return delta;
      }
      return (stamp(b)-stamp(a))*(sort.value==="oldest"?-1:1)||collator.compare(a.name,b.name);
    });
    const key=JSON.stringify(shown);
    if (key!==previous) {
      previous=key;
      const focus=document.activeElement, inList=list.contains(focus);
      const index=inList?[...list.children].indexOf(focus.closest("li")):-1;
      list.replaceChildren(...shown.map(rowItem));
      if (inList) {
        const next=[...list.querySelectorAll("button")].find(b=>b.dataset.id===focus.dataset.id && b.dataset.action===focus.dataset.action)
          || list.children[Math.min(index,shown.length-1)]?.querySelector(".action") || tabs.find(t=>t.dataset.view===view);
        next.focus({preventScroll:true});
      }
    } else {
      list.querySelectorAll("time").forEach((el,i)=>{el.textContent=age(shown[i].activity);});
    }
    $("#empty").hidden=Boolean(shown.length);
    $(".columns").hidden=!shown.length;
    if (!shown.length) {
      const filtered=query.length||project.value||statusFilter;
      $("#empty h2").textContent=filtered?"No matching conversations":view==="closed"?"No chats closed yet":view==="active"?"All caught up":"No local conversations yet";
      $("#empty p").textContent=filtered?"Try a different search or clear your filters.":
        view==="closed"?"Chats you close on this board will appear here.":
        "Start a conversation in Codex or pick one from All chats.";
      $("#empty button").hidden=!filtered&&view==="all";
      $("#empty button").textContent=filtered?"Clear filters":"Show all chats";
    }
    const count=shown.length+" conversation"+(shown.length===1?"":"s");
    if ($("#count").textContent!==count) $("#count").textContent=count;
  }
  function switchView(v){
    view=v;
    prior=v;
    statusFilter="";
    render();
  }
  for(const tab of tabs) tab.onclick=()=>switchView(tab.dataset.view);
  search.oninput=()=>{
    if (search.value.trim() && !search.dataset.active) {
      prior=view; view="all"; statusFilter=""; search.dataset.active="yes";
    } else if(!search.value.trim() && search.dataset.active) {
      view=prior; delete search.dataset.active;
    }
    render();
  };
  project.onchange=()=>{statusFilter=""; render();};
  sort.onchange=render;
  for (const key of ["working","waiting"]) {
    $("#"+key).onclick=()=>{statusFilter=statusFilter===key?"":key;render();};
  }
  $("#empty button").onclick=()=>{
    const filters=statusFilter||project.value||search.value;
    search.value=""; delete search.dataset.active; project.value="";
    switchView(filters?prior:"all");
  };
  $("#help").onclick=()=> workHelp.showModal();
  const workHelp=$("dialog");
  $("#done").onclick=()=> workHelp.close();
  workHelp.onclick=e=>{if(e.target===workHelp&&e.target.getBoundingClientRect().top>e.clientY) workHelp.close();};
  document.addEventListener("keydown",e=>{
    if (workHelp.open||e.ctrlKey||e.altKey||e.metaKey) return;
    if (e.key==="/"&&e.target!==search) {e.preventDefault();search.focus();search.select();}
    if (e.key==="Escape"&&search.value) {search.value="";search.oninput();}
  });
  function toast(message,undo){
    clearTimeout(toastTimer);
    $(".toast span").textContent=message;
    $(".toast button").hidden=!undo;
    $(".toast button").onclick=undo||null;
    $(".toast").hidden=false;
    toastTimer=setTimeout(()=>{$(".toast").hidden=true;},6500);
  }
  function warn(msg) {
    $("#warning").textContent=msg;
    $("#warning").hidden=!msg;
  }
  function live(good){
    const el=$("#live");
    el.className=good?"good":"bad";
    el.textContent=good?"Live":"Offline";
    el.title=good?"Updated at "+new Date().toLocaleTimeString():"Retrying automatically";
  }
  async function api(data) {
    if (bridge) return new Promise((resolve,reject)=>{
      const seq=++next;
      const timer=setTimeout(()=>{calls.delete(seq);reject(new Error("The local reader did not respond."));},15000);
      calls.set(seq,value=>{
        clearTimeout(timer);calls.delete(seq);
        if(value.error) reject(new Error(value.error)); else resolve(value);
      });
      notify(JSON.stringify({seq,...(data||{action:"poll"})}));
    });
    const headers={"X-Board":access};
    const options={headers,cache:"no-store",signal:AbortSignal.timeout(8000)};
    if (data) {
      options.method="POST";
      options.body=JSON.stringify(data);
      headers["Content-Type"]="application/json";
    }
    const response=await fetch("/api/board",options);
    const json=await response.json();
    if (!response.ok || !Array.isArray(json.rows)) throw new Error(json.error||"Board unavailable");
    return json;
  }
  function accept(data){
    const u=data.updates;
    if (installed && u.version!==installed) { location.reload(); return; }
    installed=u.version;
    $("#version").textContent="Calico · v"+installed;
    $("#build").textContent="Version "+installed;
    $("#checkUpdates").disabled=u.busy;
    $("#automatic").checked=u.automatic;
    $("#automatic").disabled=u.busy;
    const updateText=/^Version [0-9.]+ installed\.$/.test(u.message)?"Version "+installed+" installed.":u.message;
    if ($("#updateState").textContent!==updateText) $("#updateState").textContent=updateText;
    rows=data.rows; loaded=true;
    $(".panel").setAttribute("aria-busy","false");
    live(true); warn(data.warnings.join(" ")); render();
  }
  async function refresh(manual=false) {
    if (loading||mutating) return;
    loading=true;
    const seq=revision;
    if (manual) $("#refresh").classList.add("busy");
    try {
      const data=await api();
      if (seq===revision) accept(data);
    } catch {
      if (seq!==revision) return;
      live(false);
      warn("Can’t refresh the board. "+(loaded?"Showing the last successful update. ":"")+"Open Calico Active Conversations from Start and check that Codex has a local conversation.");
      if (!loaded) $("#empty h2").textContent="Waiting for the local board";
    } finally {
      loading=false;
      setTimeout(()=>$("#refresh").classList.remove("busy"),350);
    }
  }
  async function act(row,action) {
    if (mutating) return;
    mutating=true; revision++;
    $(".toast").hidden=true;
    let failed=false;
    try {
      const data=await api({id:row.id,action,activity:row.activity});
      accept(data);
      if(action==="close") toast("Closed for now. Your chat is still in Codex.",()=>act(row,"add"));
      if(action==="add") toast(row.state==="closed"?"Reopened in Active.":"Added to Active.");
    } catch(e) {
      failed=true;
      toast(e.message==="Failed to fetch"?"Couldn’t connect. Reopen Active Conversations.":e.message);
    } finally {
      mutating=false;
      if (failed) refresh();
    }
  }
  list.onclick=e=>{
    const button=e.target.closest("button[data-id]");
    if (!button) return;
    const row=rows.find(r=>r.id===button.dataset.id);
    if(row) act(row,button.dataset.action);
  };
  $("#refresh").onclick=()=>refresh(true);
  $("#version").onclick=()=>workHelp.showModal();
  $("#checkUpdates").onclick=()=>act({},"check");
  $("#automatic").onchange=e=>act({},e.target.checked?"enable":"disable");
  if(bridge){
    $("#desktop").hidden=$("#compact").hidden=$("#pin").hidden=false;
    $("#help").title="Settings & help";
    $("#help").setAttribute("aria-label",$("#help").title);
    for(const id of ["pin","compact","tray","quit"]){
      $("#"+id).onclick=()=>{if(id==="tray"||id==="quit")workHelp.close();notify(id);};
    }
    const inputs={notifications:"notifications",startup:"startup",pin:"keepTop",compact:"smallView"};
    for(const [key,id] of Object.entries(inputs))$("#"+id).onchange=()=>notify(key);
    bridge.addEventListener("message",({data})=>{
      if(data.options){
        for(const [key,id] of Object.entries(inputs))$("#"+id).checked=data.options[key];
        for(const id of ["pin","compact"])$("#"+id).setAttribute("aria-pressed",String(data.options[id]));
        root.classList.toggle("compact",data.options.compact);
        $("#compact").title=data.options.compact?"Restore full window":"Compact view";
        $("#pin").title=data.options.pin?"Turn off always on top":"Always on top";
        return;
      }
      if(data.notice){toast(data.notice);return;}
      if(data.seq){calls.get(data.seq)?.(data.result);return;}
      if(!data.result||mutating)return;
      if(data.result.error){
        live(false);warn(data.result.error);
        if(!loaded)$("#empty h2").textContent="Waiting for the local board";
        else {
          rows=rows.map(r=>({...r,working:false,waiting:null}));
          statusFilter="";render();
        }
        return;
      }
      if(data.focusWaiting){
        workHelp.close();search.value=project.value="";delete search.dataset.active;
        view=prior="active";statusFilter="waiting";window.scrollTo(0,0);
      }
      accept(data.result);
    });
    notify("ready");
    return;
  }
  document.addEventListener("visibilitychange",()=>{if(!document.hidden) refresh();});
  window.addEventListener("focus",()=>refresh());
  setInterval(()=>{if(!document.hidden) refresh();},1000);
  refresh();
}

