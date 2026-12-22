"use strict";

// The local Windows host handles DPAPI and the clipboard. A passphrase
// adds an inner encryption layer whose key stays in the editor.
function makeNotepad(bridge,list,icon,toast) {
  let next=0, current=null, idle, tail=Promise.resolve(), pending=0;
  const calls=new Map(), saved=new Set();
  const encode=new TextEncoder();
  const lookup=(s,q)=>s.panel.querySelector(q);
  const post=(op,data={},request=0)=>bridge.postMessage("pad:"+JSON.stringify({request,op,...data}));
  function request(op,data={}) {
    return new Promise((resolve,reject)=>{
      const id=++next;
      const timeout=setTimeout(()=>{calls.delete(id);reject(new Error("No response"));},10000);
      calls.set(id,m=>{
        clearTimeout(timeout);
        if(m.failed)reject(new Error("Local operation failed"));
        else resolve(m.value);
      });
      post(op,data,id);
    });
  }
  bridge.addEventListener("message",({data})=>{
    if(data.lockNotes)lock();
    if(data.pad){
      calls.get(data.pad)?.(data);
      calls.delete(data.pad);
    }
  });
  // The key is non-exportable and lives only while this note is open.
  const random=n=>crypto.getRandomValues(new Uint8Array(n));
  function join(a,b) {
    const result=new Uint8Array(a.length+b.length);
    result.set(a);result.set(b,a.length);
    return result;
  }
  function base64(bytes) {
    let text="";
    for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(text);
  }
  const unpack=value=>Uint8Array.from(atob(value),c=>c.charCodeAt(0));
  const params=(iv,id)=>({name:"AES-GCM",iv,additionalData:encode.encode("Calico/notes/v1/"+id),tagLength:128});
  async function derive(password,salt) {
    let material;
    try {material=await crypto.subtle.importKey("raw",password,"PBKDF2",false,["deriveKey"]);}
    finally {password.fill(0);}
    return crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt,iterations:600000},
      material,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
  }
  async function seal(key,id,bytes) {
    const iv=random(12);
    try{return join(iv,new Uint8Array(await crypto.subtle.encrypt(params(iv,id),key,bytes)));}
    finally{bytes.fill(0);}
  }
  async function unseal(key,id,record) {
    return new Uint8Array(await crypto.subtle.decrypt(params(record.slice(0,12),id),key,record.slice(12)));
  }
  function updateButton(button) {
    const id=button.dataset.id, exists=saved.has(id), open=current?.id===id;
    button.classList.toggle("hasNote",exists);
    button.setAttribute("aria-expanded",String(open));
    button.title=open?"Close and lock note":exists?"Open private note":"Add private note";
    button.setAttribute("aria-label",button.title+" · "+button.dataset.label);
    if(open)button.setAttribute("aria-controls","note-"+id);
    else button.removeAttribute("aria-controls");
  }
  function refreshButtons() {
    list.querySelectorAll(".noteButton").forEach(updateButton);
  }
  function init(){
    request("index").then(ids=>{
      for(const id of ids)saved.add(id);
      refreshButtons();
    }).catch(()=>toast("Couldn’t check for saved notes. Open a notepad to retry."));
  }
  function project(row,tag) {
    const cell=document.createElement("div"), button=document.createElement("button");
    cell.className="projectCell";
    button.className="icon noteButton";button.type="button";
    button.dataset.id=row.id;
    button.dataset.action="note";
    button.dataset.label=row.name;
    button.append(icon("note"));
    updateButton(button);
    cell.append(button,tag);
    return cell;
  }
  function error(s,text="") {
    const el=lookup(s,".padError");
    el.textContent=text;el.hidden=!text;
  }
  function state(s,text) {
    lookup(s,".padState").textContent=text;
  }
  function tick() {
    clearTimeout(idle);
    if(current)idle=setTimeout(lock,120000);
  }
  function lock(restore=false) {
    const s=current;
    if(!s)return;
    current=null;
    clearTimeout(idle);
    s.key=null;
    s.panel.querySelectorAll("input,textarea").forEach(el=>{el.value="";});
    s.panel.remove();
    refreshButtons();
    if(restore&&s.button.isConnected)s.button.focus({preventScroll:true});
    // Let the unobscured board paint before re-enabling window captures.
    requestAnimationFrame(()=>requestAnimationFrame(()=>{if(!current)post("shield",{enabled:false});}));
  }
  function reattach(focus) {
    const s=current;
    if(!s)return false;
    const editing=s.panel.contains(focus);
    const button=[...list.querySelectorAll(".noteButton")].find(b=>b.dataset.id===s.id);
    if(!button||button.closest("[hidden]")){lock();return false;}
    s.button=button;
    button.closest("li").append(s.panel);
    if(editing)focus.focus({preventScroll:true});
    return editing;
  }
  window.addEventListener("blur",()=>lock());
  document.addEventListener("visibilitychange",()=>{if(document.hidden)lock();});
  window.addEventListener("pagehide",()=>lock());
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&current&&!document.querySelector("dialog[open]")){
      e.preventDefault();e.stopImmediatePropagation();lock(true);
    }
  });

  // Serialize edits, including a clear made while the previous save is pending.
  // Keep note data out of board commands, the chat reader, browser storage and logs.
  function save(s,input) {
    if(current!==s||!s.editing)return;
    const id=s.id, revision=++s.revision, removing=!input.value;
    error(s);state(s,removing?"Deleting…":"Saving…");
    lookup(s,".padCopy").disabled=removing;
    if(!pending++)post("busy",{enabled:true});
    const locked=!!s.key,salt=s.salt;
    const plain=removing?null:encode.encode(input.value);
    const encrypted=locked&&!removing?seal(s.key,id,plain).then(data=>join(salt,data)).catch(()=>null):null;
    lookup(s,".padProtect").disabled=true;
    if(removing)editor(s,""); // replace the field to discard its undo history
    tail=tail.then(async()=>{
      try {
        if(removing){
          await request("clear",{id});
          saved.delete(id);
        }else{
          const data=locked?await encrypted:plain;
          if(!data)throw new Error("Sealing failed");
          if(revision!==s.revision)return;
          await request("write",{id,locked,blob:base64(data)});
          saved.add(id);
        }
        refreshButtons();
        if(current===s&&revision===s.revision)state(s,removing?"Deleted":savedLabel(s));
      }catch{
        const message=removing?"Couldn’t delete the saved note. Reopen and try again.":
          "Couldn’t save the note. Check available space and edit to retry.";
        if(current===s&&revision===s.revision){state(s,"Failed");error(s,message);}
        else if(revision===s.revision)toast(message);
      }finally{
        if(plain)plain.fill(0);
        if(current===s&&revision===s.revision)lookup(s,".padProtect").disabled=false;
        if(!--pending)post("busy",{enabled:false});
      }
    });
  }
  async function copy(s,field,selectionOnly) {
    if(current!==s||!s.editing)return;
    const selected=field.value.slice(field.selectionStart,field.selectionEnd);
    const text=selected||(selectionOnly?"":field.value);
    if(!text)return;
    try{
      await request("copy",{id:s.id,text});
      if(current!==s)return;
      const label=lookup(s,".padCopy");
      label.textContent="Copied · 30s";
      setTimeout(()=>{if(s===current)label.textContent="Copy";},2200);
    }catch{if(current===s)error(s,"Couldn’t copy. Try again when the clipboard is free.");}
  }
  function editor(s,text) {
    const input=document.createElement("textarea");
    input.setAttribute("aria-label","Private note for this conversation");
    input.placeholder="Write a note or paste a prompt…";
    input.setAttribute("autocomplete","off");input.autocapitalize="off";
    input.setAttribute("autocorrect","off");input.spellcheck=false;
    input.maxLength=32768;input.rows=4;
    input.value=text;
    input.oninput=()=>save(s,input);
    input.oncopy=e=>{e.preventDefault();copy(s,input,true);};
    input.oncut=e=>{e.preventDefault();error(s,"Use Copy, then delete the text when you’re ready.");};
    input.ondragstart=e=>e.preventDefault();
    lookup(s,".padEditor").replaceChildren(input);
    const button=lookup(s,".padCopy");
    button.disabled=!text;button.textContent="Copy";
    button.onclick=()=>copy(s,input,false);
    input.focus({preventScroll:true});
  }
  function protection(s) {
    lookup(s,".padProtect").textContent=s.key?"Remove passphrase":"Add passphrase";
    lookup(s,".padLock").textContent=s.key?"Lock":"Close";
    lookup(s,".padTools span").textContent=s.key?"Clear all text to delete.":
      "Clear text to delete. Add a passphrase before entering sensitive text.";
  }
  function display(s,text) {
    s.editing=true;
    lookup(s,".padGate").hidden=true;
    lookup(s,".padBody").hidden=false;
    protection(s);
    state(s,text?savedLabel(s):s.key?"Passphrase ready":"Windows encryption");
    editor(s,text);tick();
  }
  function savedLabel(s) {
    return s.key?"Saved · Passphrase":"Saved · Windows";
  }
  function gate(s,mode,record) {
    const form=lookup(s,".padGate"),pass=lookup(s,".padPass"),confirm=lookup(s,".padConfirm input");
    const submit=lookup(s,".padSubmit"),cancel=lookup(s,".padCancel");
    const creating=mode==="add", removing=mode==="remove";
    error(s);tick();
    state(s,creating?"Add protection":removing?"Change protection":"Locked");
    lookup(s,".padBody").hidden=true;
    lookup(s,".padIntro").textContent=creating?
      "Choose a passphrase for this note only. Use at least 15 characters. If you forget it, this note can’t be recovered.":
      removing?"Remove this note’s passphrase? It will stay encrypted on this PC, but software running as your Windows user could open it.":
      "Enter this note’s passphrase to unlock it. Switching away closes the notepad.";
    pass.parentElement.hidden=pass.disabled=removing;
    confirm.parentElement.hidden=confirm.disabled=!creating;
    confirm.required=creating;
    pass.value=confirm.value="";
    submit.textContent=creating?"Set passphrase":removing?"Remove passphrase":"Unlock";
    submit.disabled=false;
    cancel.onclick=()=>{
      if(!s.editing)return lock(true);
      pass.value=confirm.value="";
      form.hidden=true;
      error(s);
      lookup(s,".padBody").hidden=false;
      const input=lookup(s,"textarea");
      state(s,input.value?savedLabel(s):s.key?"Passphrase ready":"Windows encryption");
      input.focus({preventScroll:true});
    };
    form.onsubmit=async e=>{
      e.preventDefault();
      if(current!==s||submit.disabled)return;
      error(s);
      if(creating&&(pass.value.trim().length<15||pass.value!==confirm.value)){
        error(s,pass.value.trim().length<15?"Use at least 15 characters. Try several unrelated words.":"The passphrases don’t match.");
        confirm.value="";pass.focus();return;
      }
      const bytes=encode.encode(pass.value);
      pass.value=confirm.value="";
      submit.disabled=cancel.disabled=pass.disabled=confirm.disabled=true;
      state(s,creating?"Protecting…":removing?"Updating…":"Unlocking…");
      try {
        const salt=removing?null:creating?random(16):record.slice(0,16);
        const key=removing?null:await derive(bytes,salt);
        if(current!==s)return;
        if(mode==="unlock"){
          const plain=await unseal(key,s.id,record.slice(16));
          try {
            if(current!==s)return;
            const text=new TextDecoder("utf-8",{fatal:true}).decode(plain);
            s.key=key;s.salt=salt;display(s,text);
          }finally{plain.fill(0);}
        }else{
          s.key=key;s.salt=salt;
          const input=lookup(s,"textarea");
          form.hidden=true;
          lookup(s,".padBody").hidden=false;
          protection(s);
          if(input.value)save(s,input);
          else state(s,key?"Passphrase ready":"Windows encryption");
          input.focus({preventScroll:true});
        }
      }catch{
        if(current===s){
          state(s,"Locked");
          error(s,"Couldn’t unlock the note. Check the passphrase. The saved note is unchanged.");
          pass.disabled=false;pass.focus();
        }
      }finally{
        submit.disabled=cancel.disabled=false;
      }
    };
    form.hidden=false;
    (removing?cancel:pass).focus({preventScroll:true});
    s.panel.scrollIntoView({block:"nearest"});
  }
  async function toggle(button) {
    const id=button.dataset.id;
    if(current?.id===id){lock(true);return;}
    lock();
    const panel=document.querySelector("#padTemplate").content.firstElementChild.cloneNode(true);
    const s={id,button,panel,key:null,revision:0,editing:false};
    current=s;tick();
    panel.id="note-"+id;
    lookup(s,".padBar strong").prepend(icon("lock"));
    lookup(s,".padLock").onclick=()=>lock(true);
    lookup(s,".padProtect").onclick=()=>gate(s,s.key?"remove":"add");
    for(const name of ["pointerdown","keydown","input","wheel"])panel.addEventListener(name,tick);
    panel.addEventListener("dragstart",e=>e.preventDefault());
    button.closest("li").append(panel);
    refreshButtons();
    post("shield",{enabled:true});
    try{
      await tail;
      if(current!==s)return;
      const record=await request("read",{id:s.id});
      if(current!==s)return;
      if(!crypto.subtle)throw new Error("Crypto unavailable");
      if(record?.locked)gate(s,"unlock",unpack(record.blob));
      else if(record){
        const plain=unpack(record.blob);
        try{display(s,new TextDecoder("utf-8",{fatal:true}).decode(plain));}
        finally{plain.fill(0);}
      }else display(s,"");
      panel.scrollIntoView({block:"nearest"});
    }catch{
      if(current===s){
        state(s,"Locked");
        error(s,"Can’t open this note safely. No saved text was overwritten.");
      }
    }
  }
  return {project,reattach,toggle,lock,init};
}
