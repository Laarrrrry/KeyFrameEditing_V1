"use strict";
const $ = s => document.querySelector(s);
const icons = {
  new:"M12 5v14M5 12h14", undo:"M4 10h10a6 6 0 0 1 0 12h-3M4 10l6-6M4 10l6 6",
  redo:"M20 10H10a6 6 0 0 0 0 12h3M20 10l-6-6M20 10l-6 6",
  copy:"M8 8h13v13H8zM4 16H3V3h13v1", save:"M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-7h9v7",
  reset:"M3 11a9 9 0 1 1 2 7M3 5v6h6", guides:"M7 2v20M17 2v20M2 7h20M2 17h20",
  compare:"M12 2v20M8 5H3v14h5M16 5h5v14h-5", play:"M6 4v16l13-8z", stop:"M5 5h14v14H5z",
  Captions:"M3 4h18v16H3zM7 10h4M14 10h3M7 15h10",
  Framing:"M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5M8 8h8v8H8z",
  Color:"M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20M12 2v20M12 7l4-4M12 12l7-7M12 17l9-9M13 21l8-8",
  "Peak effect":"M13 2 4 14h7l-1 8 10-12h-8z", Audio:"M3 10v4M8 5v14M13 2v20M18 7v10M23 10v4",
  Branding:"M5 4h14v17l-7-5-7 5z", check:"M4 12l5 5L20 6", format:"M6 2h12v20H6z"
};
function icon(name) {
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("aria-hidden","true");
  const path=document.createElementNS(svg.namespaceURI,"path");
  for (const [k,v] of Object.entries({d:icons[name]||icons.format,fill:["play","stop"].includes(name)?"currentColor":"none",
      stroke:"currentColor","stroke-linejoin":"round","stroke-linecap":"round","stroke-width":1.7})) path.setAttribute(k,v);
  svg.append(path);
  return svg;
}
for(const id of ["new","undo","redo","copy","save","reset","guides","compare","play"]) $("#"+id).prepend(icon(id));
function el(tag, text="", className="") {
  const node=document.createElement(tag);
  node.textContent=text;
  node.className=className;
  return node;
}
const token=location.hash.slice(1);
async function api(path, data={}) {
  const response=await fetch("/"+path,{method:"POST",headers:{"X-Studio-Key":token,"Content-Type":"application/json"},
    body:JSON.stringify(data)});
  if(!response.ok) throw Error(await response.text());
  return response.headers.get("Content-Type").startsWith("application/json") ? response.json() : response.blob();
}
function message(error) {
  $("#error").hidden=!error;
  $("#error").textContent=error?.message||"";
}
let toastTimer;
function notice(text) {
  $("#toast").hidden=false;
  $("#toast").textContent=text;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$("#toast").hidden=true,3200);
}
let info, defaults, draft, base, selected, starters, index=0, comparing=false, dirty=false;
let undo=[], redo=[];
const seek=$("#seek"), video=$("video"), dialog=$("#saveDialog");
const clip=()=>info.clips[index];
const time=t=>new Date(Math.round(t*100)*10).toISOString().slice(14,22);
const title=s=>s.replaceAll("_"," ").replace(/^./,m=>m.toUpperCase());
function templates() {
  const blocked=info.blocked;
  const plain={...defaults,layout:blocked.includes("blur")?"fit":"blur",captions:!blocked.includes("captions")};
  const looks=[
    ["Studio clean","Soft backdrop",{}],
    ["Impact","Full bleed",{layout:"fill",caps:true,font_size:96,outline:6,words:3,
      text_color:blocked.includes("gold")?"#FFFFFF":"#FFE361",punch:blocked.includes("accent")?0:9}],
    ["Split focus","Dual panel",{layout:"split",panel_fit:"fill",share:56,caption_y:52,words:3,
      caps:true,font_size:72,footage:info.split||clip().assets.footage[0]||"",text_color:"#EDFCFF"}],
    ["Editorial","Letterbox",{layout:"fit",background:"#211C1A",font:"Noto Serif",bold:false,
      font_size:68,outline:1,shadow:1,text_color:"#FFEFD6",caption_y:72,inset:30}]
  ];
  return looks.map(([name,label,patch],i)=>({name,label,settings:{...plain,...patch},art:i}));
}
function fill(input) {
  input.style.setProperty("--fill",100*(+input.value-input.min)/(input.max-input.min)+"%");
}
function blobTo(node, blob) {
  if(node.src) URL.revokeObjectURL(node.src);
  node.src=URL.createObjectURL(blob);
  node.hidden=false;
}
function updateTime() {
  $("#time").textContent=time(+seek.value);
  fill(seek);
}
function updatePlayback() {
  $("#play").replaceChildren(icon(video.hidden?"play":"stop"),video.hidden?
    "Preview "+Math.min(5,clip().duration).toFixed(clip().duration<5?1:0)+"s":"Back to frame");
  $("#live").textContent=video.hidden?"Live frame":"Video preview";
}
function stop() {
  if(video.hidden) return;
  video.pause();
  URL.revokeObjectURL(video.src);
  video.removeAttribute("src");
  video.hidden=true;
  $("#frame").hidden=false;
  updatePlayback();
}
function comparison() {
  return [...info.styles,...starters].find(s=>s.name===$("#against").value);
}
// Coalesce slider changes so a slow decode never queues a trail of old frames.
let serial=0, timer, busy=false, lastReference="";
function queue(delay=210) {
  stop();
  ++serial;
  clearTimeout(timer);
  timer=setTimeout(()=>preview(false),delay);
}
async function preview(movie) {
  if(busy) {
    clearTimeout(timer);
    timer=setTimeout(()=>preview(movie),120);
    return;
  }
  busy=true;
  const request=serial;
  const payload={index,at:+seek.value,settings:draft};
  $("#loading").hidden=false;
  $("#loading").textContent=movie?"Rendering preview…":"Updating frame…";
  message(null);
  try {
    const blob=await api(movie?"clip":"frame",payload);
    if(request!==serial) return;
    if(movie) {
      blobTo(video, blob);
      $("#frame").hidden=true;
      updatePlayback();
      video.play().catch(()=>{if(!video.hidden) notice("Press play in the video to start playback.");});
    } else {
      blobTo($("#frame"),blob);
      if(comparing) {
        const comparePayload={...payload,settings:comparison().settings};
        const key=JSON.stringify(comparePayload);
        if(key!==lastReference) {
          $("#reference").hidden=true;
          const reference=await api("frame",comparePayload);
          if(request!==serial) return;
          blobTo($("#reference"),reference);
          lastReference=key;
        }
        $("#reference").hidden=false;
      }
    }
  } catch(error) {
    if(request===serial) message(error);
  } finally {
    busy=false;
    $("#loading").hidden=true;
  }
}
function toggleCompare(on) {
  comparing=on;
  $("#compare").setAttribute("aria-pressed",String(on));
  $("#stage").classList.toggle("compare",on);
  $("#before").hidden=$(".stamp").hidden=!on;
}
function seekToPeak() {
  seek.value=Math.min(clip().duration,clip().peak+.06);
  updateTime();
  queue(0);
}
function showClip() {
  seek.max=clip().duration;
  $("#duration").textContent=time(clip().duration);
  $("#peak").style.left=100*clip().peak/clip().duration+"%";
  $("#format").replaceChildren(icon("format"),"9:16  ·  "+info.width+"p");
  $("#source").textContent=info.source;
  const platforms={youtube_shorts:"YouTube Shorts",instagram_reels:"Instagram Reels",tiktok:"TikTok"};
  $("#context").textContent=platforms[info.platform]+" · "+info.campaign;
  updatePlayback();
  seekToPeak();
}
function historyButtons() {
  $("#undo").disabled=!undo.length;
  $("#redo").disabled=!redo.length;
  dirty=JSON.stringify(draft)!==JSON.stringify(base);
  $("#title").textContent=selected?.name||"Untitled style";
  $("#status").textContent=dirty?"Edited":selected?.version?"v"+selected.version:"Draft";
  $("#save").lastChild.textContent=selected?.version&&!dirty?"Manage style":"Save style";
}
function change(key,value,record=true) {
  if(record) {
    undo.push({...draft});
    if(undo.length>100) undo.shift();
    redo=[];
  }
  draft[key]=value;
  historyButtons();
  visibility();
  queue();
}
function replaceDraft(value) {
  draft={...value};
  historyButtons();
  controls();
  queue(0);
}
function travel(from,to) {
  if(!from.length) return;
  to.push(draft);
  replaceDraft(from.pop());
}
function choose(s, force=false) {
  if(!force && dirty && !confirm("Discard unsaved adjustments?")) return;
  selected=s;
  undo=[]; redo=[];
  base=s?s.settings:{...starters[0].settings,layout:"fit"};
  replaceDraft(base);
  shelf();
}
function tile(s) {
  const button=el("button","","tile");
  const active=selected===s;
  button.setAttribute("aria-pressed",String(active));
  const thumb=el("span",s.settings.caps?"AA":"Aa","thumb art"+(s.art??["blur","fill","split","fit"].indexOf(s.settings.layout)));
  thumb.style.color=s.settings.text_color;
  const text=el("span","","description");
  text.append(el("span",s.name,"type"),el("em",s.label||("v"+s.version+" · "+(s.enabled?"Enabled":"Disabled"))));
  button.append(thumb,text);
  if(active) button.append(icon("check"));
  button.onclick=()=>choose(s);
  return button;
}
function shelf() {
  const saved=$("#saved");
  saved.replaceChildren();
  if(!info.styles.length) saved.append(el("p","Save a style to reuse it in your edits."));
  for(const s of info.styles) {
    saved.append(tile(s));
    if(s===selected && s.history?.length) {
      const versions=el("select");
      versions.id="history";
      versions.setAttribute("aria-label","Load older version");
      versions.add(new Option("Version history",""));
      for(const old of s.history.slice().reverse()) versions.add(new Option("Load v"+old.version,old.version));
      versions.onchange=()=>{
        if(versions.value) {
          undo.push(draft); redo=[];
          replaceDraft({...defaults,...s.history.find(v=>v.version===+versions.value).settings});
          versions.value="";
        }
      };
      saved.append(versions);
    }
  }
  $("#templates").replaceChildren(...starters.map(tile));
  const against=$("#against");
  against.replaceChildren();
  for(const s of [...info.styles,...starters]) against.add(new Option(s.name,s.name));
  against.value=selected?.version?selected.name:starters[selected===starters[0]?3:0].name;
}
function visibility() {
  const layout=draft.layout;
  const show=(list,yes)=>list.split(" ").forEach(k=>$("#field-"+k).hidden=!yes);
  show("share primary divider panel_fit footage",layout==="split");
  show("blur bg_light bg_sat",layout==="blur");
  show("background",layout==="fit"||layout==="split"||draft.inset>0);
  show("border_color",draft.border);
  show("music_level duck",draft.music);
  show("sfx_level",draft.sfx);
  show("fade_ms",draft.music||draft.sfx);
  show("font bold caps text_color outline_color font_size outline shadow words caption_x caption_y",draft.captions);
}
function field(key,[label,example,...limits]) {
  const input=el("input");
  const row=el("label",label);
  row.id="field-"+key;
  input.id=key==="context"?"story-context":key;
  row.htmlFor=input.id;
  if(typeof example==="boolean") {
    input.type="checkbox";
    input.setAttribute("role","switch");
    input.checked=draft[key];

    input.onchange=()=>change(key,input.checked);
    row.append(input);
  } else if(typeof example==="number") {
    row.className="control";
    const [min,max,step=1]=limits;
    const number=el("input");
    Object.assign(number,{type:"number",value:draft[key],min,max,step});
    number.setAttribute("aria-label",label+" value");
    Object.assign(input,{type:"range",min,max,step,value:draft[key]});
    fill(input);
    let first=true;
    input.oninput=()=>{
      change(key,+input.value,first);
      first=false;
      number.value=input.value;
      fill(input);
    };
    input.onchange=()=>first=true;
    number.onchange=()=>{
      input.value=number.value||draft[key];
      number.value=input.value;
      change(key,+input.value);
      fill(input);
    };
    row.append(number,input);
  } else if(["notes","text"].includes(limits[0])) {
    input.type="text";
    input.maxLength=limits[0]==="notes"?1500:20;
    input.placeholder="Optional";
    input.value=draft[key];
    let first=true;
    input.oninput=()=>{change(key,input.value,first);first=false;};
    input.onchange=()=>first=true;
    row.append(input);
  } else if(example.startsWith("#")) {
    const swatch=el("span","","swatch"), hex=el("span",draft[key].toUpperCase());
    input.type="color";
    input.value=draft[key];
    let first=true;
    input.oninput=()=>{
      hex.textContent=input.value.toUpperCase();
      change(key,input.value,first); first=false;
    };
    input.onchange=()=>first=true;
    swatch.append(hex,input);
    row.append(swatch);
  } else {
    const select=el("select");
    select.id=key;
    const choices=Array.isArray(limits[0])?limits[0]:["",...clip().assets[limits[0]]];
    for(const value of choices) select.add(new Option(value?title(value):"None",value));
    if(!choices.includes(draft[key])) select.add(new Option(draft[key]+" (unavailable)",draft[key]));
    select.value=draft[key];
    select.onchange=()=>{
      if(key==="layout" && select.value==="split" && !draft.footage && clip().assets.footage.length) {
        change(key,select.value);
        change("footage",clip().assets.footage[0],false);
        $("#footage").value=draft.footage;
      } else change(key,select.value);
    };
    row.append(select);
  }
  return row;
}
let activeGroup="Captions";
function controls() {
  const panel=$("#controls"), tabs=$("#groups"), scroll=panel.scrollTop;
  panel.replaceChildren();
  tabs.replaceChildren();
  for(const [group,fields] of Object.entries(info.controls)) {
    const tab=el("button",group);
    tab.prepend(icon(group));
    tab.setAttribute("aria-pressed",String(activeGroup===group));
    const body=el("div","","fields");
    body.hidden=activeGroup!==group;
    tab.onclick=()=>{
      activeGroup=group;
      controls();
      panel.scrollTop=0;
      $("#groups [aria-pressed=true]").focus({preventScroll:true});
    };
    tabs.append(tab);
    if(group==="Captions" && !clip().captions) body.append(el("p","This rank has no permitted timed text."));
    if(group==="Audio") body.append(el("p","Only eligible tracks appear. Levels are percentages of the approved manifest volume."));
    if(group==="Branding") body.append(el("p",info.overlays.length?"Campaign text · "+info.overlays.join(" / "):"This campaign has no text or watermark."));
    if(group==="Peak effect") {
      const jump=el("button","Jump to "+time(clip().peak)+" · "+clip().event,"secondary");
      jump.onclick=seekToPeak;
      body.append(jump);
    }
    for(const [key,schema] of Object.entries(fields)) body.append(field(key,schema));
    panel.append(body);
  }
  visibility();
  panel.scrollTop=scroll;
}
let updating=false;
function saveDialog(copy) {
  updating=!!selected?.version && !copy;
  const name=$("#name");
  name.readOnly=updating;
  name.value=updating?selected.name:((selected?.name||"").toLowerCase().replaceAll(" ","_")+(copy?"_copy":""));
  $("#saveHeading").textContent=copy?"Duplicate style":updating?"Manage "+selected.name:"Save style";
  $("#enabled").checked=updating && selected.enabled;
  $("#nameHint").textContent=updating?"Current version v"+selected.version+". Duplicate to use a different name.":"Use letters, numbers, underscores or hyphens. Start with a letter or number.";
  $("#commit").textContent=updating?(dirty?"Save v"+(selected.version+1):"Update availability"):"Save style";
  $("#saveError").textContent="";
  dialog.showModal();
  if(!updating) name.select();
}
$("#saveForm").onsubmit=async e=>{
  e.preventDefault();
  $("#commit").disabled=true;
  try {
    const result=await api("save",{name:$("#name").value.trim(),enabled:$("#enabled").checked,
      previous:updating?selected.revision:null, settings:draft,index});
    info.styles=result.styles;
    const saved=info.styles.find(s=>s.name===result.name);
    choose(saved,true);
    dialog.close();
    notice(saved.enabled?"Saved · --style "+saved.name:"Saved as disabled · Manage style to enable");
  } catch(error) {
    $("#saveError").textContent=error.message;
  } finally { $("#commit").disabled=false; }
};
async function init() {
  info=await api("state");
  $("#suggest").hidden=!info.ai;
  defaults=Object.fromEntries(Object.values(info.controls).flatMap(group=>Object.entries(group).map(([k,v])=>[k,v[1]])));
  info.clips.forEach((c,i)=>$("#clip").add(new Option("Rank "+c.rank+"   ·   "+c.duration.toFixed(2)+"s",i)));
  starters=templates();
  const current=info.styles.find(s=>s.name===info.current);
  choose(current||(info.split?starters[2]:starters[0]));
  showClip();
  $("#clip").onchange=e=>{
    index=+e.target.value;
    showClip(); controls();
  };
  $("#undo").onclick=()=>travel(undo,redo);
  $("#redo").onclick=()=>travel(redo,undo);
  $("#new").onclick=()=>choose(null);
  $("#reset").onclick=()=>{
    if(dirty) {undo.push(draft);redo=[];replaceDraft(base);}
  };
  $("#copy").onclick=()=>saveDialog(true);
  $("#save").onclick=()=>saveDialog(false);
  $("#cancel").onclick=()=>dialog.close();
  $("#against").onchange=()=>queue(0);
  $("#guides").onclick=()=>$("#guides").setAttribute("aria-pressed",String($("#stage").classList.toggle("guides")));
  $("#compare").onclick=()=>{toggleCompare(!comparing);queue(0);};
  $("#peak").onclick=seekToPeak;
  seek.oninput=()=>{updateTime();queue(120);};
  video.onerror=()=>{if(video.src) message(Error("Cannot play this MP4. Try a browser with H.264/AAC support."));};
  $("#play").onclick=()=>{
    if(!video.hidden) return stop();
    toggleCompare(false);
    ++serial;clearTimeout(timer);
    preview(true);
  };
  document.addEventListener("keydown",event=>{
    if(timeline.open||dialog.open||!(event.metaKey||event.ctrlKey)||event.target.type==="number") return;
    if(event.key.toLowerCase()==="z") {
      event.preventDefault();
      (event.shiftKey?$("#redo"):$("#undo")).click();
    }
    if(event.key==="s") {event.preventDefault();saveDialog(false);}
  });
  window.onbeforeunload=event=>{if(dirty){event.preventDefault();event.returnValue="";}};
}
init().catch(error=>{$("#loading").hidden=true;message(error);});

// Each clip owns a draft. The server always rebuilds the output clock and speech.
const stories=new Map(), timeline=$("#timeline"), tracks=$("#tracks"), result=$("#result");
const currentPlan=()=>stories.get(index)?.plan;
function action(name,fn) {
  const button=el("button",name,"secondary");
  button.onclick=fn;
  return button;
}
function editor(row,label,obj,key,value,choices,onedit) {
  const wrap=el("label",label);
  const input=el(choices?"select":key==="text"?"textarea":"input");
  if(choices) for(const v of choices) input.add(new Option(v,v));
  if(typeof value==="boolean") {
    input.type="checkbox";
    input.checked=value;
  } else {
    if(typeof value==="number") { input.type="number"; input.step="any"; }
    input.value=value;
  }
  input.onchange=()=>{
    const val=input.type==="checkbox"?input.checked:input.type==="number"?input.valueAsNumber:input.value;
    if(onedit) onedit(val); else obj[key]=val;
    result.textContent="Changes pending · validate to update timing and preview";
  };
  wrap.append(input);
  row.append(wrap);
  return input;
}
function renderTracks() {
  const {plan:p,context:c}=stories.get(index), s=p.settings;
  tracks.replaceChildren();
  function row(label="") {
    const r=el("div",label,"row");
    tracks.append(r);
    return r;
  }
  const evidence=el("details");
  evidence.append(el("summary",(c.candidate?.id||"Legacy")+" · source "+c.window.join(" – ")+"s · peak "+c.highlight.peak+"s · evidence"),
                  el("pre",JSON.stringify(c,null,2)));
  tracks.append(evidence,el("p",p.assessment||""),el("p",p.review.join(" · ")));
  tracks.append(el("h3","Source segments · "+p.duration.toFixed(2)+"s output"));
  const cuts=p.segments;
  if(info.ai) editor(row(),"Lock cuts for AI",p,"lock_cuts",p.lock_cuts??false);
  else tracks.append(el("p","AI off · Configure in Python → AI settings"));
  const duplicate=x=>({...x,id:crypto.randomUUID()});
  cuts.forEach((x,i)=>{
    const r=row((i+1)+" · "+(x.output_start??0).toFixed(2)+"s →");
    editor(r,"Role",x,"role",x.role);
    for(const k of ["start","end"]) editor(r,title(k),x,k,x[k]);
    editor(r,"Transition",x,"transition",x.transition,["cut","fade"]);
    if(s.segment_accent) editor(r,"Source accent",x,"accent",x.accent??0);
    function move(j) {
      if(j>=0&&j<cuts.length) {cuts.splice(j,0,...cuts.splice(i,1));renderTracks();}
    }
    r.append(action("↑",()=>move(i-1)),action("↓",()=>move(i+1)),
      action("Duplicate",()=>{cuts.splice(i+1,0,duplicate(x));renderTracks();}),
      action("Remove",()=>{cuts.splice(i,1);renderTracks();}));
  });
  row().append(action("Add segment",()=>{cuts.push(duplicate({role:"context",start:c.window[0],end:c.window[0]+2,transition:"cut"}));renderTracks();}),
    action("Chronological",()=>{cuts.sort((a,b)=>a.start-b.start);renderTracks();}),
    action("Confirm output timing",()=>{delete p.mapping;result.textContent="Output positions retained. Validate again.";}));
  tracks.append(el("h3","Output cues · seconds from first frame"));
  const cues=row();
  for(const k of ["effect","sfx","music_start","music_end","footage_start","footage_end"]) {
    const input=editor(cues,title(k),p.cues,k,p.cues[k]??0,null,v=>{
      if(Number.isNaN(v)) delete p.cues[k]; else p.cues[k]=v;
    });
    if(!(k in p.cues)) input.value="";
    input.placeholder="Auto";
  }
  const assets=row();
  for(const k of ["music","sfx","footage"]) editor(assets,title(k),s,k,s[k],["",...clip().assets[k]]);
  for(const k of ["music_level","sfx_level","punch","accent","effect_ms","repeat"]) editor(assets,title(k),s,k,s[k]);
  editor(assets,"Payoff preview",s,"preview_payoff",s.preview_payoff);
  function caption(item,i,card) {
    const r=row(card?"Card "+(i+1):item.segment+" · "+item.precision);
    const patch=()=>card?item:(p.overrides[item.key]??={});
    const get=k=>card?item[k]:(p.overrides[item.key]?.[k]??item[k]);
    function edit(k,value,choices) {
      return editor(r,title(k),item,k,get(k)??value,choices,v=>patch()[k]=v);
    }
    const text=edit("text","");
    for(const k of ["start","end"]) edit(k,0);
    if(card) edit("purpose","context",s.purposes.split(",").map(v=>v.trim()));
    edit("disabled",false);
    edit("locked",false);
    const more=el("details"), body=el("div","","row");
    more.append(el("summary","Appearance and word colors"),body);
    for(const [k,v,options] of [
      ["font",card?s.card_font:s.font,info.controls.Captions.font[2]],
      ["font_size",card?s.card_size:s.font_size],["caption_x",card?48:s.caption_x],
      ["caption_y",card?s.card_y:s.caption_y],["text_color",card?s.card_color:s.text_color],
      ["animation",card?s.card_animation:s.animation,["none","fade","pop"]]
    ]) editor(body,title(k),item,k,get(k)??v,options,val=>patch()[k]=val);
    const colors=()=>patch().colors??={...get("colors")};
    const color=el("input");color.type="color";color.value="#ffe361";
    body.append(el("p","Select words in the text field, then apply a color."),color,
      action("Color selection",()=>{
        [...text.value.matchAll(/\S+/g)].forEach((m,j)=>{
          if(m.index<text.selectionEnd&&m.index+m[0].length>text.selectionStart) colors()[j]=color.value;
        });
        renderTracks();
      }),action("Clear colors",()=>{patch().colors={};renderTracks();}),
      el("p",JSON.stringify(get("colors")||{})));
    r.append(more);
    if(card) r.append(action("Duplicate",()=>{p.editorial.push(structuredClone(item));renderTracks();}),
      action("Remove",()=>{p.editorial.splice(i,1);renderTracks();}),
      ...(info.ai&&!item.locked&&["mixed","AI"].includes(s.editorial)
        ?[action("Rewrite",()=>runStory("suggest",i))]:[]));
    else r.append(action("Restore",()=>{delete p.overrides[item.key];runStory("story");}));
  }
  tracks.append(el("h3","Commentary · output seconds"));
  const cards=row();
  editor(cards,"Mode",s,"editorial",s.editorial,info.controls.Commentary.editorial[2]);
  cards.append(action("Add card",()=>{
    if(s.editorial==="off") s.editorial="manual";
    p.editorial.push({start:0,end:Math.min(2,p.duration),text:"",purpose:s.purposes.split(",")[0].trim()});
    renderTracks();
  }));
  p.editorial.forEach((item,i)=>caption(item,i,true));
  tracks.append(el("h3","Dialogue · output seconds"));
  row().append(action("Clear all corrections",()=>{p.overrides={};runStory("story");}));
  p.dialogue.forEach((item,i)=>caption(item,i,false));
}
async function runStory(mode,card,imported) {
  if(mode==="suggest" && (!info.ai || !confirm(
    "Send selected transcript, analysis, campaign, plan, asset IDs and feedback summary to "+
    info.ai.provider+" ("+info.ai.model+") at "+info.ai.root+"?"))) return;
  const plan=mode==="new"?null:imported||currentPlan();
  result.textContent="Checking plan…";
  timeline.inert=true;
  try {
    const data={index,settings:draft,plan,card,destination:info.ai};
    const response=await api(mode==="suggest"?"suggest":"story",data);
    stories.set(index,response);
    renderTracks();
    $("#screen").hidden=true;
    $("#screen").pause();
    result.textContent="Validated · review the sequence before publishing";
    if(mode==="movie") {
      result.textContent="Rendering preview…";
      blobTo($("#screen"),await api("movie",{index,plan:response.plan}));
      result.textContent="Preview ready";
    }
    if(mode==="download") {
      const a=el("a");
      a.download="story-"+clip().rank+".json";
      a.href=URL.createObjectURL(new Blob([JSON.stringify(response.plan,null,2)],{type:"application/json"}));
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    }
  } catch(e) { result.textContent=e.message+" · Previous edits retained"; }
  finally {timeline.inert=false;}
}
$("#story").onclick=()=>{
  stop();timeline.showModal();tracks.replaceChildren();result.textContent="";$("#screen").hidden=true;
  if(currentPlan()) renderTracks(); else runStory("new");
};
$("#exit").onclick=()=>timeline.close();
timeline.onclose=()=>$("#screen").pause();
$("#rebuild").onclick=()=>{if(!currentPlan()||confirm("Replace this draft with the current style?")) runStory("new");};
$("#loadStory").onclick=()=>{
  const file=el("input");file.type="file";file.accept=".json";
  file.onchange=async()=>{
    try { await runStory("story",undefined,JSON.parse(await file.files[0].text())); }
    catch(e) {result.textContent=e.message;}
  };
  file.click();
};
for(const k of ["suggest","movie","download","check"]) $("#"+k).onclick=()=>runStory(k);
