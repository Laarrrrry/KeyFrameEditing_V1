"use strict";
let activeProject,visualPlan,cleanState,approvals={};
const projectTitle=el("strong","New project"), projectBar=el("div","","projectBar");
const projectStatus=el("small",""), projectDialog=el("dialog","","projectDialog");
document.querySelector("header").after(projectBar);
document.body.append(projectDialog);
const stageNext={story:"visual",visual:"composition"}[stage];
function snapshotState(){
  return JSON.stringify([refs,currentPlan(),draft,visualPlan]);
}
function pending(){return cleanState&&cleanState!==snapshotState();}
window.addEventListener("beforeunload",e=>{if(pending()){e.preventDefault();e.returnValue="";}});
function button(name,fn){
  return action(name,async()=>{try{await fn();}catch(e){alert(e.message);}});
}
function titleProject(){
  projectTitle.textContent=activeProject?.name||"New project";
  const plan=currentPlan()||visualPlan;
  projectStatus.textContent=plan?plan.segments.map(x=>x.role).join(" → ")+" · "+plan.settings.layout:"Original highlight";
  projectStatus.title=projectStatus.textContent;
}
async function projectPlan(){
  if(timeline)return structuredClone(currentPlan());
  if(!visualPlan)return (await api("story",{index,settings:draft,refs})).plan;
  const p=structuredClone(visualPlan);
  for(const k of info.fields.visual)p.settings[k]=draft[k];
  return p;
}
function initProject(){
  const rec=info.project;
  if(rec){
    activeProject=rec;approvals=rec.approvals||{};
    if(!timeline){
      index=Math.max(0,info.clips.findIndex(x=>x.rank===(rec.plan.rank||rec.plan.candidate)));
      $("#clip").value=index;showClip();
    }
    const p=rec.plan;
    refs=Object.fromEntries(Object.entries(p.formats||{}).map(([k,v])=>[k,v.id]));
    $("#chosen").textContent=Object.values(p.formats||{}).map(label).join(" · ");
    if(timeline){
      stories.set(draftKey(),{plan:p,context:p.context});
      renderTracks();
      result.textContent="Project loaded · validate before preview";
    }else{
      visualPlan=p;
      selected=starters.find(x=>x.name===rec.preset);
      base={...p.settings};replaceDraft(base);shelf();
    }
  }
  titleProject();cleanState=snapshotState();
}
async function saveProject(next=stage,operation="save",approve=false){
  const plan=await projectPlan();
  if(!plan)throw Error("Select a clip first");
  let name=activeProject?.name;
  if(!name||operation!=="save"){
    name=prompt("Project name",name||[info.source,plan.formats?.story?.name,clip().event,"Rank "+clip().rank].filter(Boolean).join(" "));
    if(!name)return false;
  }
  if(pending()){
    if(stage!=="composition")delete approvals.visual;
    delete approvals.composition;
  }
  if(approve)approvals[stage]=true;
  const rec=await api("save-project",{name,approvals,previous:operation==="copy"?null:activeProject?.name,
    revision:activeProject?.revision,plan,refs,index,stage:next,preset:stage==="visual"?selected?.name:activeProject?.preset});
  activeProject=rec;dirty=false;cleanState=snapshotState();titleProject();notice("Saved "+rec.name);
  return true;
}
async function openProject(name,target,relink){
  if(pending()&&!confirm("Discard unsaved project changes?"))return;
  await api("open-project",{name,stage:target,relink});
  dirty=false;cleanState=null;location.reload();
}
async function recentProjects(){
  const rows=await api("projects");
  projectDialog.replaceChildren(button("Close",()=>projectDialog.close()),el("h2","Recent projects"));
  projectDialog.append(button("New Project",async()=>{
    if(!confirm("Start a fresh draft for this source? Unsaved changes will be discarded."))return;
    await api("new-project");cleanState=null;dirty=false;location.reload();
  }),button("Save As",()=>saveProject(stage,"copy")),button("Rename Project",()=>saveProject(stage,"rename")));
  for(const r of rows){
    const box=el("section");
    box.append(el("h2",r.name),el("p",[r.source,r.stage,r.status,r.modified,r.preset,...Object.values(r.formats),r.preview?"Cached preview":"No saved preview"].filter(Boolean).join(" · ")));
    box.append(button("Resume",()=>openProject(r.name)));
    for(const k of kinds.slice(0,3))box.append(button(title(k),()=>openProject(r.name,k)));
    box.append(button("Relink",()=>openProject(r.name,null,{input:prompt("Linux extraction directory"),analysis:prompt("Analysis report path (blank keeps current)"),analysis_json:prompt("Companion JSON (optional)")})));
    projectDialog.append(box);
  }
  if(!rows.length)projectDialog.append(el("p","No projects yet. Save a draft from any studio."));
  projectDialog.showModal();
}
async function example(replace){
  if(!refs[stage])throw Error("Create or select a custom "+stage+" format in Format Library first.");
  const plan=await projectPlan();
  const notes=prompt("Optional notes for this "+stage+" example",replace?.notes||"");
  if(notes===null)return;
  const focus=[];
  projectDialog.replaceChildren(el("h2","Save "+title(stage)+" Example"));
  if(stage==="story"){
    projectDialog.append(el("p","Imitate only selected aspects. Leave blank for the whole example."));
    for(const key of ["hook","context","payoff","arrangement","commentary","persistent","emoji"]){
      const wrap=el("label",title(key)),input=el("input");
      input.type="checkbox";input.value=key;input.checked=!!replace?.focus?.includes(key);
      wrap.prepend(input);projectDialog.append(wrap);focus.push(input);
    }
  }
  for(const state of ["draft","approved"])projectDialog.append(button("Save "+state+" example",async()=>{
    await api("example",{index,plan,stage,refs,notes,independent:true,replace:replace?.id,state,active:state==="approved",focus:focus.filter(x=>x.checked).map(x=>x.value)});
    projectDialog.close();notice("Example saved");
  }));
  projectDialog.append(button("Cancel",()=>projectDialog.close()));projectDialog.showModal();
}
projectBar.append(button("Open Project",recentProjects),projectTitle,projectStatus,
  button("Save Project",()=>saveProject()),button("Save "+title(stage)+" Example",()=>example()));
if(stage!=="story")projectBar.append(button("Approve "+title(stage),()=>saveProject(stage,"save",true)));
if(stageNext)projectBar.append(button("Save & Continue to "+title(stageNext),async()=>{
  if(await saveProject(stageNext))await openProject(activeProject.name,stageNext);
}));
else projectBar.append(button("Final Render",async()=>{
  if(await saveProject()){
    result.textContent="Rendering · see terminal for progress";
    const r=await renderProgress("final",activeProject,result);result.textContent=r.path;
  }
}));
async function projectPreview(route){
  const p=await projectPlan();
  const at=route==="quick"?Math.max(0,Math.min(p.duration-.1,Number(prompt("Sample start in output seconds","0")))):0;
  const player=el("video");player.controls=true;
  const status=el("p",route==="quality"?"Full quality · slower encode":"Rendering "+route);
  projectDialog.replaceChildren(button("Close",()=>{player.pause();projectDialog.close();}),status,player);
  projectDialog.showModal();
  try{
    blobTo(player,await renderProgress(route,{index,plan:p,at,refs},status));
    status.textContent=title(route)+" preview";
  }catch(e){status.textContent=e.message;}
}
async function renderProgress(route,data,status){
  let done=false;
  const timer=setInterval(async()=>{
    const v=await api("progress");
    if(!done&&v.phase===(route==="final"?"Final render":route))status.textContent=v.phase+" · "+v.percent+"% · "+v.elapsed+"s elapsed · ~"+(v.remaining??"…")+"s left · "+v.location;
  },700);
  try{return await api(route,data);}
  finally{done=true;clearInterval(timer);}
}
if(stage==="visual"){
  for(const [key,name] of [["quick","Story 5s"],["movie","Full draft"],["quality","Full quality"]])
    $(".tools .actions").prepend(button(name,()=>projectPreview(key)));
}
