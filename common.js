"use strict";
const $ = s => document.querySelector(s);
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
let toastTimer;
function notice(text) {
  $("#toast").hidden=false;
  $("#toast").textContent=text;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$("#toast").hidden=true,3200);
}
let info, defaults, draft, base, selected, starters, index=0, comparing=false, dirty=false;
const clip=()=>info.clips[index];
const time=t=>new Date(Math.round(t*100)*10).toISOString().slice(14,22);
const title=s=>s.replaceAll("_"," ").replace(/^./,m=>m.toUpperCase());
function blobTo(node, blob) {
  if(node.src) URL.revokeObjectURL(node.src);
  node.src=URL.createObjectURL(blob);
  node.hidden=false;
}
// Each clip owns a draft. The server always rebuilds the output clock and speech.
const stories=new Map(), timeline=$("#timeline"), tracks=$("#tracks"), result=$("#result");
const stage=document.body.dataset.site;
let refs={},library={},examples=[],regionAt=0;
const draftKey=()=>JSON.stringify([index,selected?.name,selected?.version,refs.story,refs.visual,refs.composition,refs.combined]);
const currentPlan=()=>stories.get(draftKey())?.plan;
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
    if(result && !workspace.open) result.textContent="Changes pending · validate to update timing and preview";
  };
  wrap.append(input);
  row.append(wrap);
  return input;
}
const workspace=$("#workspace"), content=$("#content"), kinds=["story","visual","composition","combined"];
const label=x=>x?x.name+" v"+x.version+(x.archived?" (archived)":""):"Unassigned";
function section(text=""){
  const node=el("div",text,"row");content.append(node);return node;
}
function inspect(label,obj){
  const d=el("details");d.append(el("summary",label),el("pre",JSON.stringify(obj,null,2)));return d;
}
function download(name,data){
  const a=el("a");a.download=name;
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
async function safe(fn){
  try {$("#warning").textContent="";await fn();}
  catch(e){$("#warning").textContent=e.message;}
}
function control(r,name,fn){r.append(action(name,()=>safe(fn)));}
function selectFormat(r,kind,value,archived=false){
  const select=el("select"),wrap=el("label",title(kind));
  select.add(new Option("Select "+kind,""));
  for(const x of Object.values(library)) if(x.kind===kind&&(!x.archived||archived||x.id===value))
    select.add(new Option(label(x),x.id));
  select.value=value||"";wrap.append(select);r.append(wrap);return select;
}
async function applyVersions(next,loaded){
  const old=currentPlan(),previousRefs=refs,previousDraft=draft;
  const changes=Object.entries(next).filter(([k,id])=>k!=="combined"&&refs[k]!==id).map(([,id])=>library[id]?.settings);
  if(timeline && old && !loaded && refs.story!==next.story){
    if(!confirm("Apply format settings to the existing cuts? Generate separately to replace them."))return;
    loaded=structuredClone(old);
    Object.assign(loaded.settings,...changes);
    loaded.resolved=false;
  }
  const base=refs.story===next.story?old:null;
  refs=next;
  const settings=Object.assign({},draft,...changes);
  replaceDraft(settings);
  $("#chosen").textContent=Object.values(refs).map(id=>label(library[id])).join(" · ");
  workspace.close();
  if(!timeline) return;
  if(loaded||base&&!currentPlan()){
    const plan=structuredClone(loaded||base);
    if(!loaded) Object.assign(plan.settings,...changes);
    if(!loaded||loaded===old)plan.resolved=false;
    if(!await runStory("story",undefined,plan)){
      refs=previousRefs;draft=previousDraft;
      $("#chosen").textContent=Object.values(refs).map(id=>label(library[id])).join(" · ");
    }
  } else if(currentPlan()) renderTracks();
  else runStory("new");
}
async function openWorkspace(mode){
  if(!workspace.open)workspace.showModal();
  content.replaceChildren();
  workspace.classList.toggle("newStory",mode==="newStory");
  $("#warning").textContent="";
  if(mode==="newStory"){
    $("#heading").textContent="New story format";
    storyFormatForm().focus();
    return;
  }
  $("#heading").textContent=mode==="formats"?"Format Library":"Analytics & Insights";
  await safe(async()=>{
    const catalog=await api("library");
    library=catalog.items;examples=catalog.examples;
    if(mode==="formats")formatPanel();else await analyticsPanel();
  });
}
function storyFormatForm(){
  const form=el("form","","row"), label=el("label","Format name");
  const name=el("input"), save=el("button","Create format","primary");
  name.required=true;
  name.maxLength=80;
  name.placeholder="e.g. Quick highlights";
  label.append(name);
  form.append(label,save);
  content.append(form);
  form.onsubmit=event=>{
    event.preventDefault();
    if(save.disabled)return;
    safe(async()=>{
      if(!name.value.trim())throw Error("Enter a format name");
      save.disabled=true;
      try{
        const plan=stage==="story"?currentPlan():null;
        const cuts=plan?.segments.map(({role,start,end})=>({role,start,end}));
        const entry=await api("format",{kind:"story",name:name.value.trim(),cuts});
        library[entry.id]=entry;
        if(stage==="story"){
          const next={...refs,story:entry.id};
          delete next.combined;
          await applyVersions(next,plan);
        }else{
          await openWorkspace("formats");
          $("#storySelection").value=entry.id;
        }
        notice("Created "+entry.name);
      }finally{save.disabled=false;}
    });
  };
  return name;
}
function formatPanel(){
  content.append(el("h3","New story format"));
  storyFormatForm();
  if(stage==="visual"){
    content.append(el("h3","Core Presets · select, then save a new version without a parent"));
    const presets=section();
    for(const v of starters)control(presets,v.name,()=>{choose(v);workspace.close();});
  }
  content.append(el("h3","My Formats"));

  const r=section(),selectors={};
  for(const k of kinds) selectors[k]=selectFormat(r,k,refs[k]);
  selectors.story.id="storySelection";
  const components=()=>Object.fromEntries(kinds.slice(0,3).map(k=>[k,selectors[k].value]).filter(x=>x[1]));
  selectors.combined.onchange=()=>{
    const x=library[selectors.combined.value];
    if(x) for(const [k,id] of Object.entries(x.refs))selectors[k].value=id;
  };
  for(const k of kinds.slice(0,3))selectors[k].onchange=()=>selectors.combined.value="";
  control(r,"Apply selection",()=>applyVersions({...components(),...(selectors.combined.value?{combined:selectors.combined.value}:{})}));
  const advanced=el("details");
  advanced.append(el("summary","Advanced · edit settings, manage versions and backups"));
  content.append(advanced);
  content.append(el("p","Save components from the current inspector or open clip. Select a parent to create a version. Duplicate to start a separate family."));
  const form=section(), values={target:{}};
  const kind=editor(form,"Library",values,"kind",stage,kinds);
  const name=editor(form,"Name",values,"name","");
  const notes=editor(form,"Description / changes",values,"notes","");
  const instructions=editor(form,"Creative instructions",values,"instructions","");
  const principles={},principleRow=section();
  for(const k of ["objective","hook","context","payoff","pacing","commentary","opening_card","opening","buildup","reaction"])
    principles[k]=editor(principleRow,title(k),{},k,"",k==="opening"?["Format default","Payoff preview"]:["buildup","reaction"].includes(k)?["","Include"]:null);
  const targets=section(),fields={};
  for(const k of ["category","audience","countries","demographics","platforms","objective","campaigns"])
    fields[k]=editor(targets,title(k),values.target,k,"");
  const list=el("div");content.append(list);
  const parentRow=section();
  let parent;
  function refresh(){
    principleRow.hidden=kind.value!=="story";
    list.replaceChildren();parentRow.replaceChildren();
    parent=selectFormat(parentRow,kind.value,selectors[kind.value].value,true);
    const populate=()=>{
      const item=library[parent.value];
      for(const [k,input] of Object.entries(principles)) input.value=item?.principles?.[k]??(k==="opening"?"Format default":"");
      name.value=item?.name||"";notes.value=item?.notes||"";instructions.value=item?.instructions||"";
      for(const k in fields)fields[k].value=item?.target[k]||"";
      if(item)list.replaceChildren(inspect("Selected version",item));
    };
    parent.onchange=populate;populate();
  }
  kind.onchange=refresh;refresh();
  async function save(duplicate,restore){
    const previous=library[parent.value];
    if(!name.value.trim())throw Error("Enter a format name");
    if(restore&&!previous)throw Error("Select a parent version");
    const rules=(currentPlan()?.events||[]).filter(e=>e.ref.startsWith("role/")).map(({ref,edge,offset,level,duration,action})=>({ref,edge,offset,level,duration,action}));
    const payload={principles:restore?previous.principles:Object.fromEntries(Object.entries(principles).map(([k,v])=>[k,v.value])),rules:restore?(previous.rules||[]):rules,kind:kind.value,name:name.value,notes:notes.value,instructions:instructions.value,
      target:Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value])),
      refs:restore?previous.refs:components(),parent:parent.value||null,duplicate,
      settings:restore?previous.settings:timeline&&currentPlan()?currentPlan().settings:draft};
    const entry=await api("format",payload);
    library[entry.id]=entry;
    const next=entry.kind==="combined"?{...entry.refs,combined:entry.id}:{...components(),[entry.kind]:entry.id};
    const loaded=timeline&&!restore?currentPlan():null;
    applyVersions(next,loaded);
  }
  const buttons=section();
  control(buttons,"Save version",()=>save(false,false));
  control(buttons,"Duplicate saved version",()=>save(true,true));
  control(buttons,"Restore as new version",()=>save(false,true));
  control(buttons,"Archive / restore",async()=>{
    await api("archive",{id:parent.value,archive:!library[parent.value].archived});await openWorkspace("formats");
  });
  control(buttons,"Compare",()=>{
    const a=library[parent.value],b=library[selectors[kind.value].value];
    list.replaceChildren(inspect("Parent",a),inspect("Selection",b));
    for(const k of Object.keys(a.settings))if(a.settings[k]!==b.settings[k])
      list.append(el("p",k+" · "+a.settings[k]+" → "+b.settings[k]));
  });
  control(buttons,"Export library",()=>download("formats.json",{items:library,examples}));
  control(buttons,"Import backup",()=>{
    const file=el("input");file.type="file";
    file.onchange=()=>safe(async()=>{await api("restore",JSON.parse(await file.files[0].text()));await openWorkspace("formats");});
    file.click();
  });
  while(advanced.nextSibling)advanced.append(advanced.nextSibling);
  content.append(el("h3","My Examples"));
  const exampleFilter=el("select");
  exampleFilter.add(new Option("All examples",""));
  for(const item of Object.values(library))if(item.kind!=="combined")
    exampleFilter.add(new Option(title(item.kind)+" · "+label(item),item.id));
  content.append(exampleFilter);
  const exampleRows=[];
  exampleFilter.onchange=()=>exampleRows.forEach(([id,row])=>row.hidden=!!exampleFilter.value&&id!==exampleFilter.value);
  for(const e of examples){
    const row=section(label(library[e.format])+" · "+e.plan.video+" · "+(e.plan.rank||e.plan.candidate)+(e.plan.approved_story?" · Approved story":"")+(e.active?" · Example":" · Guidance off"));
    exampleRows.push([e.format,row]);
    row.append(el("small",e.state||"draft"),inspect("Inspect",e));
    if(e.kind===stage&&refs[stage]===e.format)control(row,"Replace from current draft",()=>example(e));
    if(!timeline && e.plan.approved_story) control(row,"Preview story with current look",async()=>{
      const plan=structuredClone(e.plan);
      for(const k of info.fields.visual) plan.settings[k]=draft[k];
      const player=el("video");player.controls=true;player.width=250;
      blobTo(player,await api("movie",{index,plan}));row.append(player);
    });
    if(timeline) control(row,"Load clip",()=>{
      if(!currentPlan()||confirm("Replace the current draft with this saved clip?"))
        return applyVersions(Object.fromEntries(Object.entries(e.plan.formats).map(([k,x])=>[k,x.id])),e.plan);
    });
    const dest=selectFormat(row,e.kind,e.format);
    for(const active of [true,false])control(row,active?"Approve / reclassify":"Archive",async()=>{
      await api("classify",{id:e.id,format:dest.value,active});await openWorkspace("formats");
    });
  }
  if(info.scopes.includes("advisor"))control(section(),"Ask about selected format examples",async()=>{
    if(!confirm("Send matching examples to "+info.ai.root+"?"))return;
    const answer=await api("advise",{example_format:parent.value,question:prompt("Ask about this version","Identify recurring creative principles")||"Summarize examples",settings:draft,destination:info.ai});
    list.append(inspect("Proposed principles",answer));
  });
}
$("#dismiss").onclick=()=>workspace.close();
$("#formats").onclick=()=>openWorkspace("formats");
$("#insights").onclick=()=>openWorkspace("insights");
async function analyticsPanel(){
  const filters={},query={filters,group:"combined"},r=section();
  editor(r,"Group by",query,"group","combined",kinds);
  for(const k of ["since","through","minimum","maximum"])editor(r,k==="minimum"?"Min seconds":k==="maximum"?"Max seconds":title(k),query,k,"");
  for(const k of ["platform","period","category","creator","audience","observed_country","demographics","country","target","source","overrides"])
    editor(r,k==="country"?"Target country":k==="audience"?"Metric scope":title(k),filters,k,"");
  const versions=section();
  for(const k of kinds){
    const select=selectFormat(versions,k,"",true);
    select.onchange=()=>{const x=library[select.value];filters[k]=x?x.name+" v"+x.version+" · "+x.id:"";};
  }
  const buttons=section(),table=el("div");
  content.append(el("p","Grouped by version, platform, period, metric scope, source, definition and observed country. Values show mean / median (n). Country share does not measure country-specific retention. Observational results can reflect selection and timing."),table);
  const metrics="views impressions watch_seconds viewed_pct completion_pct likes comments shares saves followers engagement_pct audience_pct revenue".split(" ");
  async function refresh(){
    const data=await api("compare",query);
    table.replaceChildren();
    const cols=metrics.filter(k=>data.summary.some(s=>s[k]));
    const grid=el("table"),head=el("tr");
    for(const k of ["Group","Videos",...cols])head.append(el("th",title(k)));
    grid.append(head);
    for(const s of data.summary){
      const tr=el("tr");tr.append(el("td",s.group.filter(Boolean).join(" · ")),el("td",s.videos));
      for(const k of cols){
        const v=s[k];tr.append(el("td",v?v.mean+" / "+v.median+" ("+v.n+")":"—"));
      }
      grid.append(tr);
    }
    table.append(data.summary.length?grid:el("p","No comparable measurements in this selection."));
    for(const row of data.rows)table.append(inspect(row.video+" · "+row.period+" · retention and events",row));
    table.append(inspect("All snapshots",data.history));
    return data;
  }
  control(buttons,"Compare",refresh);
  const data=await refresh();
  if(info.scopes.includes("advisor"))control(buttons,"Ask advisor",async()=>{
    const question=prompt("Question about filtered records to send to "+info.ai.root);
    if(question) {
      const answer=await api("advise",{...query,question,destination:info.ai});
      table.prepend(inspect("Advisory findings",answer),action("Save notes",()=>download("advice.json",{question,query,answer})));
    }
  });
  content.append(el("h3","Record publication measurements"),el("p","Use ISO dates, a consistent period such as 24h, and overall or an explicit metric scope. Retention uses space-separated seconds=percent pairs. Leave unknown fields blank."));
  const record={audience:"overall",source:"manual"},form=section();
  const variants=editor(form,"Render",record,"variant_id","",["",...data.renders.map(x=>x.variant_id)]);
  data.renders.forEach((x,i)=>variants.options[i+1].textContent=x.variant_id+" · "+x.combined);
  for(const k of ["video","published","measured","period","audience","source","definition","category","creator","observed_country","demographics","traffic","retention","notes",...metrics])
    editor(form,title(k),record,k,record[k]||"");
  control(form,"Record snapshot",async()=>{await api("metrics",{record});await refresh();});
  control(form,"Import CSV",()=>{
    const file=el("input");file.type="file";file.accept=".csv";
    file.onchange=()=>safe(async()=>{await api("metrics",{csv:await file.files[0].text()});await refresh();});
    file.click();
  });
  content.append(inspect("Registered renders",data.renders));
}
