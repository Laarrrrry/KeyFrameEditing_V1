function renderTracks() {
  const {plan:p,context:c}=stories.get(draftKey()), s=p.settings;
  const pages=$("#pages");
  pages.replaceChildren();
  const panel=$("#tracks");
  panel.replaceChildren();
  let tracks;
  function page(name){
    tracks=el("section");
    const section=tracks;
    panel.append(section);
    const tab=action(name,()=>{
      activePage=name;
      for(const sibling of panel.children) sibling.hidden=sibling!==section;
      for(const button of pages.children) button.setAttribute("aria-pressed",String(button===tab));
    });
    pages.append(tab);
    if(!activePage) activePage=name;
    section.hidden=name!==activePage;
    tab.setAttribute("aria-pressed",String(!section.hidden));
    return section;
  }
  function row(label="") {
    const r=el("div",label,"row");
    tracks.append(r);
    return r;
  }
  const evidence=el("details");
  evidence.append(el("summary",(c.candidate?.id||"Legacy")+" · source "+c.window.join(" – ")+"s · peak "+c.highlight.peak+"s · evidence"),
                  el("pre",JSON.stringify(c,null,2)));
  $("#evidence").replaceChildren(evidence,el("p",p.assessment||""),el("p",p.review.join(" · ")));
  renderStage(p,c,row,page);
  page("Settings");
  for(const [group,fields] of Object.entries(info.controls)){
    const visible=Object.entries(fields).filter(([key])=>
      info.fields[stage].includes(key)&&!["music","sfx","editorial"].includes(key));
    if(!visible.length) continue;
    tracks.append(el("h3",group));
    const panel=row();
    for(const [key,[name,value,options,max,step]] of visible){
      const choices=Array.isArray(options)?options:clip().assets[options]?["",...clip().assets[options]]:null;
      const input=editor(panel,name,s,key,s[key]??value,choices);
      if(typeof options==="number"){input.min=options;input.max=max;input.step=step||1;}
    }
  }
  page("Review");
  const tools=row(p.approved_story?"Approved story":"Draft story");
  if(stage!=="story") tools.append(action("Approve & save example",()=>approve(true)),action("Save without guidance",()=>approve(false)));
  editor(tools,"Significant deviations",p,"override_notes",p.override_notes||"");

}
async function runStory(mode,card,imported) {
  if(mode==="suggest" && (!info.ai || !confirm(
    "Send selected transcript, analysis, campaign, plan, asset IDs and matching creative examples to "+
    info.ai.provider+" ("+info.ai.model+") at "+info.ai.root+"?"))) return;
  const plan=mode==="new"?null:imported||currentPlan();
  result.textContent="Checking plan…";
  document.body.inert=true;
  try {
    const settings=currentPlan()?.settings||draft;
    const data={index,settings,plan,card,destination:info.ai,stage,refs:mode!=="import"&&Object.keys(refs).length?refs:null};
    const route=mode==="new"&&stage==="story"?"draft":mode==="suggest"?"suggest":"story";
    const response=await api(route,data);
    if(mode==="suggest"&&!confirm(response.plan.assessment+"\n\nAccept proposed changes?")) return;
    if(mode==="import") {
      const versions=response.plan.formats||{};
      refs=Object.fromEntries(Object.entries(versions).map(([k,x])=>[k,x.id]));
      $("#chosen").textContent=Object.values(versions).map(label).join(" · ");
    }
    if(stage==="story") recordProposal(response.plan,mode,card,plan);
    stories.set(draftKey(),response);
    renderTracks();
    $("#screen").hidden=true;
    $("#screen").pause();
    result.textContent=response.duration_warning||"Validated · review the sequence before publishing";
    if(["movie","audio","quality","region"].includes(mode)) {
      result.textContent="Rendering preview…";
      blobTo($("#screen"),await renderProgress(mode,{index,plan:response.plan,at:mode==="region"?regionAt:0},result));
      result.textContent="Preview ready";
      const player=$("#screen");
      player.ontimeupdate=()=>{
        const t=player.currentTime+(mode==="region"?Math.max(0,regionAt-1):0);
        if(stage==="story") outputPosition(t);
        const active=response.plan.segments.find(x=>x.output_start<=t&&t<x.output_end);
        result.textContent=[active?.role,...[...response.plan.dialogue,...response.plan.editorial]
          .filter(x=>!x.disabled&&x.start<=t&&t<x.end).map(x=>x.text)].filter(Boolean).join(" · ");
      };
    }
    if(mode==="download") {
      const a=el("a");
      a.download="story-"+clip().rank+".json";
      a.href=URL.createObjectURL(new Blob([JSON.stringify(response.plan,null,2)],{type:"application/json"}));
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    }
    return true;
  } catch(e) { result.textContent=e.message+" · Previous edits retained"; }
  finally {document.body.inert=false;}
}
$("#rebuild").onclick=()=>{if(!currentPlan()||confirm("Replace this draft with the current style?")) runStory("new");};
$("#loadStory").onclick=()=>{
  if(currentPlan()&&!confirm("Replace the current plan with an imported draft?"))return;
  const file=el("input");file.type="file";file.accept=".json";
  file.onchange=async()=>{
    try {
      const imported=JSON.parse(await file.files[0].text());
      await runStory("import",undefined,imported);
    }
    catch(e) {result.textContent=e.message;}
  };
  file.click();
};
for(const k of ["suggest","movie","audio","quality","download","check"]) $("#"+k).onclick=()=>runStory(k);

async function approve(active){
  const plan=currentPlan();
  if(!plan)return;
  const notes=prompt("Creative notes (optional)","");
  if(notes===null)return;
  try{
    const evaluation=prompt("Optional evaluation · acceptable / adjust / mismatch","");
    const response=await api("approve",{index,plan,stage,refs,active,notes,evaluation});
    stories.set(draftKey(),response);renderTracks();
    result.textContent=active?"Approved example saved":"Saved without AI guidance";
  }catch(e){result.textContent=e.message;}
}

let activePage;
function replaceDraft(settings){
  draft={...settings};
}
async function init(){
  info=await api("state");
  defaults=Object.fromEntries(Object.values(info.controls).flatMap(group=>Object.entries(group).map(([k,v])=>[k,v[1]])));
  selected=info.styles.find(s=>s.name===info.current);
  replaceDraft({...defaults,arrangement:"story",layout:info.blocked.includes("blur")?"fit":"blur",
    captions:!info.blocked.includes("captions"),...(info.split?{layout:"split",footage:info.split}:{}),...selected?.settings});
  if(stage==="story"&&info.required)draft.captions=true;
  $("#suggest").hidden=!info.scopes.includes(stage);
  info.clips.forEach((c,i)=>$("#clip").add(new Option("Rank "+c.rank+" · "+c.duration.toFixed(2)+"s",i)));
  $("#clip").onchange=e=>{
    if(pending()&&!confirm("Switch candidates with unsaved work?")){e.target.value=index;return;}
    if(stage==="story")review().refs=refs;
    index=+e.target.value;activeProject=null;titleProject();
    if(stage==="story")refs=review()?.refs||{};
    if(stage==="story") startReview();
    $("#screen").pause();
    $("#screen").hidden=true;
    $("#pages").replaceChildren();
    $("#evidence").replaceChildren();
    tracks.replaceChildren();
    result.textContent="";
    if(currentPlan()) renderTracks(); else runStory("new");
  };
  if(info.project){
    index=Math.max(0,info.clips.findIndex(x=>x.rank===(info.project.plan.rank||info.project.plan.candidate)));
    $("#clip").value=index;
  }
  if(stage==="story") startReview();
  if(!info.project)await runStory("new");
  initProject();
}
init().catch(e=>result.textContent=e.message);
