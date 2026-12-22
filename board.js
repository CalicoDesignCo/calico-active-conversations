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
    upgrade: "M12 16V3m-6 6 6-6 6 6M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
    note: "M6 4h11a2 2 0 0 1 2 2v9l-5 5H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM14 20v-5h5M8 9h7M8 12h4M8 2v4M15 2v4",
    grip: "M9 5h.1M15 5h.1M9 12h.1M15 12h.1M9 19h.1M15 19h.1",
    stack: "m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5",
    gear: "M10 3h4l.6 2.2 2 .9 2-1.1 2.6 3.5-1.7 1.8.2 2.7 1.8 1.6-2.2 3.8-2.4-.7-2.2 1.2L14 21h-4l-.7-2.1-2.2-1.2-2.4.7-2.2-3.8L4.3 13l.2-2.7-1.7-1.8L5.4 5l2 1.1 2-.9ZM15.2 12a3.2 3.2 0 1 1-6.4 0 3.2 3.2 0 0 1 6.4 0",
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
  const notes=bridge?makeNotepad(bridge,list,icon,toast):null;
  const lines = {
    active: ["Active conversations", "Chats stay here until you close them. A new message brings them back."],
    closed: ["Closed for now", "Reopen a chat here or send a new message in Codex to bring it back."],
    all: ["All conversations", "Search every unarchived local Codex chat. Add any conversation to the board."]
  };
  function projectColor(name) {
    if (name === "No project") return "";
    const palette = ["lavender", "gold", "blue", "mint", "pink"];
    let color = 0;
    for (const ch of name) color = (color * 31 + ch.codePointAt(0)) % palette.length;
    return palette[color];
  }
  const collator = new Intl.Collator(undefined,{sensitivity:"base",numeric:true});
  let sections=[], activeCollapsed=false;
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
    const attention=row.waiting==="approval"?"Check approval":row.waiting==="question"?"Question for you":
      row.check?(row.check.reason==="tool"?"Check Codex for a prompt":"Check status · No recent activity"):"";
    const chat=element("button","chat"), status=element("span",row.waiting?"status waiting":row.check?"status checking":row.working?"status on":"status");
    chat.dataset.id=row.id;
    chat.dataset.action="open";
    const destination=sections.find(s=>s.id===row.section)?.name||"Active";
    chat.title="Open in Codex"+(row.state==="active"?"":" and show in "+destination);
    const labelText=attention||(row.working?"Working":"");
    chat.setAttribute("aria-label",chat.title+" · "+row.name+(labelText?" · "+labelText:""));
    status.title=attention?attention+" · Open in Codex to check":row.working?"Codex is working":"Conversation";
    status.setAttribute("aria-hidden","true");
    status.append(row.waiting?"?":row.check?"!":row.working?$(".waves").cloneNode(true):icon("chat"));
    if (row.check) {
      const note="No progress recorded since "+new Date(row.check.since).toLocaleString()+". Open Codex to see if it needs you.";
      status.title=chat.title=note;
    }
    const name=element("span","name",row.name);
    if (attention) name.append(element("span",row.check?"attention caution":"attention",attention));
    const arrow=icon("go");
    arrow.classList.add("go");
    chat.append(status,name,arrow);
    if (sections.length) {
      const grip=tool("grip chatGrip","grip","Move conversation · "+row.name);
      grip.title=(view==="active"&&!statusFilter?"Drag or click":"Click")+" to move conversation";
      grip.dataset.id=row.id;
      grip.dataset.action="move";
      grip.setAttribute("aria-haspopup","dialog");
      summary.append(grip);
    }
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
    btn.title=action==="close"?"Hide from the board and remember the section":
      action==="reopen"?"Reopen in "+destination:"Add to "+destination;
    btn.setAttribute("aria-label",(action==="close"?label:btn.title)+" · "+row.name);
    btn.append(icon(action),document.createTextNode(label));
    li.append(summary,notes?notes.project(row,tag):tag,time,btn);
    return li;
  }
  function tool(cls, symbol, label) {
    const button=element("button","icon "+cls);
    button.type="button";
    button.title=label;
    button.setAttribute("aria-label",label);
    button.append(icon(symbol));
    return button;
  }
  function boardSections() {
    return [{id:"",name:"Active",collapsed:activeCollapsed},...sections];
  }
  function groupItem(section,items) {
    const {id,name,collapsed}=section;
    const block=element("section","group"+(id?"":" fixed"));
    block.dataset.section=id;
    const head=element("div","groupHead"), title=element("h2","",name);
    title.id="heading-"+(id||"active");
    title.title=name;
    block.setAttribute("aria-labelledby",title.id);
    if (id) {
      const grip=tool("grip orderGrip","grip","Drag to reorder or click for section settings · "+name);
      grip.dataset.op="settings";
      head.append(grip);
    } else {
      const marker=element("span","activeMark");
      marker.append(icon("stack"));
      head.append(marker);
    }
    head.append(title,element("span","groupCount",String(items.length)));
    const signals=element("div","miniSignals");
    for (const [key,label] of [["waiting","waiting"],["check","to check"],["working","working"]]) {
      const count=items.filter(r=>r[key]).length;
      if (!count) continue;
      const signal=element("span","mini "+key,String(count));
      signal.title=count+" "+label;
      signal.setAttribute("aria-label",signal.title);
      signal.prepend(key==="working"?$(".waves").cloneNode(true):element("b","",key==="check"?"!":"?"));
      signals.append(signal);
    }
    head.append(signals);
    if (id) {
      const settings=tool("settings","gear","Section settings · "+name);
      settings.dataset.op="settings";
      settings.setAttribute("aria-haspopup","dialog");
      head.append(settings);
    }
    const toggle=tool("toggle","chevron",(collapsed?"Expand ":"Collapse ")+name);
    const body=element("div","groupBody");
    body.id="body-"+(id||"active");
    body.hidden=collapsed;
    toggle.dataset.op="toggle";
    toggle.setAttribute("aria-controls",body.id);
    toggle.setAttribute("aria-expanded",String(!collapsed));
    head.append(toggle);
    if (items.length) {
      const ul=element("ul");
      ul.append(...items.map(rowItem));
      body.append(ul);
    } else {
      body.append(element("p","dropHint",project.value||search.value.trim()?"No matching conversations here.":
        id?"Drag conversations here":"Drag conversations here to return them to Active"));
    }
    block.append(head,body);
    return block;
  }
  function drawRows(shown,grouped) {
    const focus=document.activeElement, inList=list.contains(focus);
    const activeId=focus.closest(".group")?.dataset.section;
    const index=inList?[...list.querySelectorAll("li")].indexOf(focus.closest("li")):-1;
    $(".panel").classList.toggle("grouped",grouped);
    if (grouped) {
      const bySection=new Map(boardSections().map(s=>[s.id,[]]));
      for (const row of shown) (bySection.get(row.section)||bySection.get("")).push(row);
      list.replaceChildren(...boardSections().map(s=>groupItem(s,bySection.get(s.id))));
    } else {
      const ul=element("ul");
      ul.append(...shown.map(rowItem));
      list.replaceChildren(ul);
    }
    const writing=notes?.reattach(focus);
    if (inList&&!writing) {
      const next=[...list.querySelectorAll("button")].find(b=>b.offsetWidth && (focus.dataset.id?
        b.dataset.id===focus.dataset.id && b.dataset.action===focus.dataset.action :
        b.dataset.op===focus.dataset.op && b.closest(".group")?.dataset.section===activeId && b.className===focus.className));
      (next || [...list.querySelectorAll(".action")].filter(b=>b.offsetWidth)[index] ||
        tabs.find(t=>t.dataset.view===view)).focus({preventScroll:true});
    }
  }
  function render() {
    if(drag)return;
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
    const matchesStatus=r=>statusFilter==="alerts"?(r.waiting||r.check):!statusFilter||r[statusFilter];
    function updateFilter(key, counter, label) {
      const button=$("#"+key), count=current.filter(r=>r[key]).length;
      const selected=statusFilter===key||(statusFilter==="alerts"&&key!=="working");
      button.hidden=!count&&!selected;
      button.setAttribute("aria-pressed",String(selected));
      const text=count+" "+label+(selected?" ×":"");
      if ($(counter).textContent!==text) $(counter).textContent=text;
      button.title=selected?"Show all statuses":key==="check"?"Show tasks to check":"Show "+label+" only";
      return count;
    }
    const waiting=updateFilter("waiting","#needs","waiting");
    const checks=updateFilter("check","#checks","to check");
    updateFilter("working","#running","working");
    for (const tab of tabs) {
      const group=tab.dataset.view;
      tab.setAttribute("aria-pressed",String(view===group));
      tab.querySelector("span").textContent=matches.filter(r=>(group==="all"||r.state===group)&&matchesStatus(r)).length;
    }
    $("#title").textContent=lines[view][0];
    $("#line").textContent=view==="active"&&sections.length?
      "Drag chats between sections. Each chat stays in its section until you move it.":lines[view][1];
    document.title=(waiting+checks?"("+(waiting+checks)+" alerts) ":"")+lines[view][0]+" · Calico";
    const shown=current.filter(matchesStatus);
    const stamp=r=>view==="all"?r.activity:r.order;
    shown.sort((a,b)=>{
      if (view==="active" && sort.value==="latest") {
        const rank=r=>r.waiting?2:r.check?1:0;
        if (rank(a)!==rank(b)) return rank(b)-rank(a);
      }
      if (sort.value==="name") return collator.compare(a.name,b.name);
      if (sort.value==="project"){
        const delta=collator.compare(a.project,b.project);
        if (delta) return delta;
      }
      return (stamp(b)-stamp(a))*(sort.value==="oldest"?-1:1)||collator.compare(a.name,b.name);
    });
    const filtered=query.length||project.value||statusFilter;
    const grouped=view==="active"&&sections.length>0&&!statusFilter&&(shown.length>0||!filtered);
    const key=JSON.stringify([view,shown,sections,activeCollapsed,grouped]);
    if (key!==previous) {
      previous=key;
      drawRows(shown,grouped);
    } else {
      list.querySelectorAll("time").forEach(el=>{el.textContent=age(Date.parse(el.dateTime));});
    }
    $("#empty").hidden=grouped||Boolean(shown.length);
    $(".columns").hidden=!shown.length||grouped;
    if (!shown.length&&!grouped) {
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
  for (const key of ["working","waiting","check"]) {
    $("#"+key).onclick=e=>{statusFilter=e.currentTarget.getAttribute("aria-pressed")==="true"?"":key;render();};
  }
  $("#empty button").onclick=()=>{
    const filters=statusFilter||project.value||search.value;
    search.value=""; delete search.dataset.active; project.value="";
    switchView(filters?prior:"all");
  };
  $("#help").onclick=()=> workHelp.showModal();
  const workHelp=$("#helpDialog");
  const news=$("#newsDialog"),badge=$("#updateBadge");
  let newsShown=false;
  function openNews(){
    if(news.open)return;
    notes?.lock();
    newsShown=true;
    news.showModal();
    $("#dismissNews").focus({preventScroll:true});
  }
  function readNews(){
    notify("readNews");
    news.close();
  }
  $("#showNews").onclick=openNews;
  $("#closeNews").onclick=$("#dismissNews").onclick=readNews;
  news.oncancel=e=>{e.preventDefault();readNews();};
  function openUpdates(){
    notes?.lock();endDrag();
    if(news.open)news.close();
    editor.close();mover.close();
    if(!workHelp.open)workHelp.showModal();
    workHelp.scrollTop=0;
    (badge.hidden?$("#checkUpdates"):$("#installUpdate")).focus({preventScroll:true});
  }
  badge.onclick=openUpdates;
  $("#done").onclick=()=> workHelp.close();
  workHelp.onclick=e=>{if(e.target===workHelp&&e.target.getBoundingClientRect().top>e.clientY) workHelp.close();};
  document.addEventListener("keydown",e=>{
    if ($("dialog[open]")||e.target.closest(".notepad")||drag||e.ctrlKey||e.altKey||e.metaKey) return;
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
    $("#newsVersion").textContent="v"+installed;
    badge.hidden=$("#offer").hidden=!u.available;
    badge.title="Update available · v"+u.available;
    badge.setAttribute("aria-label",badge.title);
    $("#offerVersion").textContent="Version "+u.available+" is available";
    $("#installUpdate").disabled=u.busy;
    const seconds=Math.max(0,Math.ceil(u.installAt-Date.now()/1000));
    $("#updatePlan").textContent=u.installing?"Verifying the update before the board restarts.":
      u.automatic&&u.installAt?"Automatic installation starts in "+seconds+"s. Turn it off below to wait.":
      "Install when you’re ready. The board will restart.";
    $("#checkUpdates").disabled=u.busy;
    $("#automatic").checked=u.automatic;
    $("#automatic").disabled=u.busy;
    const updateText=/^Version [0-9.]+ installed\.$/.test(u.message)?"Version "+installed+" installed.":u.message;
    if ($("#updateState").textContent!==updateText) $("#updateState").textContent=updateText;
    rows=data.rows; sections=data.sections||[]; activeCollapsed=!!data.activeCollapsed; loaded=true;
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
  async function change(command,dialog) {
    if (mutating) return false;
    mutating=true; revision++;
    $(".toast").hidden=true;
    if(dialog)dialogError(dialog);
    try {
      accept(await api(command));
      return true;
    } catch(e) {
      const msg=e.message==="Failed to fetch"?"Couldn’t connect. Reopen Active Conversations.":e.message;
      if(dialog?.open)dialogError(dialog,msg);else toast(msg);
      return false;
    } finally {
      mutating=false;
    }
  }
  async function act(row,action) {
    if(!await change({id:row.id,action,activity:row.activity}))return;
    if(action==="close")toast("Closed for now. Your chat is still in Codex.",()=>act(row,"add"));
    if(action==="add"){
      const current=rows.find(r=>r.id===row.id);
      const destination=sections.find(s=>s.id===current?.section)?.name||"Active";
      toast((row.state==="older"?"Added to ":"Reopened in ")+destination+".");
    }
  }
  const editor=$("#sectionDialog"), mover=$("#moveDialog"), field=$("#sectionName");
  let editing=null, removing=false;
  const saveButton=$("#sectionForm .primary"), warning=$("#sectionWarning");
  function dialogError(dialog,message="") {
    const error=dialog.querySelector(".failure");
    error.textContent=message;
    error.hidden=!message;
  }
  for(const dialog of [editor,mover]) {
    dialog.querySelector(".dismiss").onclick=()=>dialog.close();
    dialog.addEventListener("click",e=>{
      if(e.target!==dialog) return;
      const r=dialog.getBoundingClientRect();
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom) dialog.close();
    });
  }
  function sectionControls() {
    const index=sections.findIndex(s=>s.id===editing?.id);
    $("#orderControls").hidden=!editing||sections.length<2;
    $("#moveEarlier").disabled=index<=0;
    $("#moveLater").disabled=index<0||index===sections.length-1;
    $("#removeSection").hidden=!editing||removing;
    $("#sectionFields").hidden=field.disabled=removing;
    warning.hidden=!removing;
    $("#sectionTitle").textContent=removing?"Remove section?":editing?"Section settings":"Add section";
    saveButton.textContent=removing?"Remove section":editing?"Save changes":"Add section";
    saveButton.classList.toggle("danger",removing);
    dialogError(editor);
  }
  function showEditor(section=null) {
    editing=section;
    removing=false;
    field.value=section?.name||"";
    sectionControls();
    editor.showModal();
    field.focus();
    field.select();
  }
  $("#newSection").onclick=()=>showEditor();
  $("#sectionForm .cancel").onclick=()=>{
    if (!removing) return editor.close();
    removing=false;
    sectionControls();
    $("#removeSection").focus();
  };
  $("#removeSection").onclick=()=>{
    const members=rows.filter(r=>r.section===editing.id);
    const count=members.filter(r=>r.state==="active").length;
    removing=true;
    warning.textContent="Remove “"+editing.name+"” from this board? "+
      (count?(count===1?"One conversation":count+" conversations")+" will return to Active. ":"")+
      (members.some(r=>r.state==="closed")?"Closed chats will stay closed and return to Active when reopened. ":"")+
      "No conversations or folders will be deleted from Codex.";
    sectionControls();
    $("#sectionForm .cancel").focus();
  };
  function showGroup(id,selector=".toggle") {
    const group=[...list.querySelectorAll(".group")].find(g=>g.dataset.section===id);
    if(group){
      group.scrollIntoView({block:"nearest"});
      group.querySelector(selector)?.focus({preventScroll:true});
    }
  }
  $("#sectionForm").onsubmit=async e=>{
    e.preventDefault();
    const action=removing?"remove_section":editing?"rename_section":"create_section";
    const section=editing?.id, name=field.value.trim();
    if(!removing&&!name) {field.focus();return dialogError(editor,"Enter a section name.");}
    if(!await change({action,section,name},editor))return;
    editor.close();
    if(action==="create_section"){
      search.value=project.value="";delete search.dataset.active;
      switchView("active");
      showGroup(sections.at(-1).id,".settings");
    } else if(action==="remove_section"){
      $("#newSection").focus({preventScroll:true});
      toast("Section removed. All conversations are still in Codex.");
    } else showGroup(section,".settings");
  };
  function reorder(section,position,dialog) {
    return change({action:"reorder_section",section,position},dialog);
  }
  for(const [selector,delta] of [["#moveEarlier",-1],["#moveLater",1]]){
    $(selector).onclick=async()=>{
      const index=sections.findIndex(s=>s.id===editing.id);
      if(await reorder(editing.id,index+delta,editor))sectionControls();
    };
  }
  async function moveChat(row,section,dialog) {
    const dest=boardSections().find(s=>s.id===section);
    if (!dest) return;
    if(await change({action:"move_chat",id:row.id,activity:row.activity,section},dialog)){
      if(dialog)dialog.close();
      toast("Moved to "+dest.name+".");
      if(dialog)showGroup(section);
    }
  }
  function chooseDestination(row) {
    $("#moveName").textContent=row.name;
    dialogError(mover);
    $("#destinations").replaceChildren(...boardSections().map(s=>{
      const button=element("button","",s.name);
      button.disabled=row.state==="active"&&(row.section||"")===s.id;
      if(button.disabled)button.append(element("small","","Current"));
      button.onclick=()=>moveChat(row,s.id,mover);
      return button;
    }));
    mover.showModal();
  }
  // Pointer capture keeps drag data inside the board, including in WebView2.
  let drag=null, suppressClick=false;
  function clearDrop() {
    for(const item of list.querySelectorAll(".drop,.before,.after"))item.classList.remove("drop","before","after");
  }
  function dragFrame() {
    if(!drag?.moving)return;
    const {x,y,source,chat}=drag;
    const edge=52, dy=y<edge?y-edge:y>innerHeight-edge?y-innerHeight+edge:0;
    if(dy)window.scrollBy(0,Math.sign(dy)*Math.min(21,Math.ceil(Math.abs(dy)/2)));
    const ghost=drag.ghost;
    ghost.style.left=Math.max(5,Math.min(x+12,innerWidth-ghost.offsetWidth-5))+"px";
    ghost.style.top=Math.max(5,Math.min(y+14,innerHeight-ghost.offsetHeight-5))+"px";
    let target=document.elementFromPoint(x,y)?.closest(".group");
    // A section may also be dropped in the gap between two other sections.
    if(!chat&&!target) {
      const bounds=list.getBoundingClientRect();
      if(x>=bounds.left&&x<=bounds.right&&y>=bounds.top&&y<=bounds.bottom+16) {
        const above=y<source.getBoundingClientRect().top;
        const groups=[...list.querySelectorAll(".group:not(.fixed)")];
        target=above?groups.find(g=>g.getBoundingClientRect().top>=y):
          groups.reverse().find(g=>g.getBoundingClientRect().bottom<=y);
      }
    }
    if(drag.target!==target) {
      clearDrop();
      drag.target=target;
      drag.destination=null;
      if(target && target!==source) {
        if(chat) {
          target.classList.add("drop");
          drag.destination=target.dataset.section;
        } else if(target.dataset.section) {
          const groups=[...list.querySelectorAll(".group:not(.fixed)")];
          drag.destination=groups.indexOf(target);
          target.classList.add(drag.destination<groups.indexOf(source)?"before":"after");
        }
      }
    }
    if(dy)drag.frame=requestAnimationFrame(dragFrame);
  }
  function endDrag(commit=false) {
    if(!drag)return;
    const d=drag;
    drag=null;
    if(d.node.hasPointerCapture(d.pointer))d.node.releasePointerCapture(d.pointer);
    if(d.moving) {
      cancelAnimationFrame(d.frame);
      d.ghost.remove();
      d.item.classList.remove("dragSource");
      root.classList.remove("dragging");
      clearDrop();
      suppressClick=true;
      if(commit&&d.destination!==null) {
        if(d.chat)moveChat(d.chat,d.destination);
        else reorder(d.source.dataset.section,d.destination);
      }
    }
    render();
  }
  list.addEventListener("pointerdown",e=>{
    suppressClick=false;
    if(!e.isPrimary||e.button!==0||drag||mutating)return;
    const source=e.target.closest(".group");
    if(!source||e.target.closest(".action,.settings,.toggle,.noteButton,.notepad"))return;
    const li=e.target.closest("li"),head=e.target.closest(".groupHead");
    if(!li&&(!head||!source.dataset.section||sections.length<2))return;
    if(e.pointerType==="touch"&&!e.target.closest(".grip"))return;
    const chat=li?rows.find(r=>r.id===li.querySelector(".chat").dataset.id):null;
    const node=e.target.closest("button")||li||head;
    node.setPointerCapture(e.pointerId);
    drag={source,chat,item:li||source,node,pointer:e.pointerId,x:e.clientX,y:e.clientY,destination:null};
  });
  list.addEventListener("pointermove",e=>{
    if(!drag||e.pointerId!==drag.pointer)return;
    if(!drag.moving){
      if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<5)return;
      drag.moving=true;
      drag.ghost=element("div","dragGhost",drag.chat?.name||drag.source.querySelector("h2").textContent);
      document.body.append(drag.ghost);
      root.classList.add("dragging");
      drag.item.classList.add("dragSource");
      $(".toast").hidden=true;
    }
    drag.x=e.clientX;drag.y=e.clientY;
    cancelAnimationFrame(drag.frame);
    dragFrame();
  });
  list.addEventListener("pointerup",e=>{
    if(drag?.pointer!==e.pointerId)return;
    if(drag.moving) {
      drag.x=e.clientX;drag.y=e.clientY;
      cancelAnimationFrame(drag.frame);
      dragFrame();
    }
    endDrag(true);
  });
  for(const event of ["pointercancel","lostpointercapture"])list.addEventListener(event,e=>{
    if(drag?.pointer===e.pointerId)endDrag();
  });
  window.addEventListener("blur",()=>endDrag());
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&drag){e.preventDefault();endDrag();}
  });
  list.addEventListener("click",e=>{
    if(suppressClick&&e.detail){e.preventDefault();e.stopImmediatePropagation();suppressClick=false;}
  },true);
  list.onclick=e=>{
    const button=e.target.closest("button");
    if(!button||button.closest(".notepad"))return;
    if(button.dataset.op){
      const section=boardSections().find(s=>s.id===button.closest(".group").dataset.section);
      if(!section)return;
      if(button.dataset.op==="settings")showEditor(section);
      else change({action:"collapse_section",section:section.id,collapsed:!section.collapsed});
      return;
    }
    const row=rows.find(r=>r.id===button.dataset.id);
    if(!row)return;
    if(button.dataset.action==="note")notes.toggle(button);
    else if(button.dataset.action==="move")chooseDestination(row);
    else act(row,button.dataset.action);
  };
  $("#refresh").onclick=()=>refresh(true);
  $("#version").onclick=()=>workHelp.showModal();
  $("#checkUpdates").onclick=()=>act({},"check");
  $("#installUpdate").onclick=()=>act({},"install");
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
          rows=rows.map(r=>({...r,working:false,waiting:null,check:null}));
          statusFilter="";render();
        }
        return;
      }
      if(data.focusWaiting){
        notes.lock();news.close();
        endDrag();workHelp.close();editor.close();mover.close();search.value=project.value="";delete search.dataset.active;
        view=prior="active";sort.value="latest";
        const alerts=data.result.rows.filter(r=>r.state==="active"&&(r.waiting||r.check));
        statusFilter=alerts.length===0?"":alerts.every(r=>r.waiting)?"waiting":alerts.every(r=>r.check)?"check":"alerts";
        window.scrollTo(0,0);
      }
      accept(data.result);
      if(data.focusUpdate)openUpdates();
      else if(data.news&&!newsShown&&!data.focusWaiting&&!drag&&!$("dialog[open]")&&!$(".notepad"))openNews();
    });
    notify("ready");
    notes.init();
    return;
  }
  document.addEventListener("visibilitychange",()=>{if(!document.hidden) refresh();});
  window.addEventListener("focus",()=>refresh());
  setInterval(()=>{if(!document.hidden) refresh();},1000);
  refresh();
}
