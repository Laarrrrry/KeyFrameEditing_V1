"use strict";
const player=$("#original"), scrub=$("#scrub"), mode=$("#mode");
const colors={hook:"#ae5011",context:"#245ba6",buildup:"#7546ab",payoff:"#227340",reaction:"#087474"};
const reviews=new Map();
const review=()=>reviews.get(index);
let position=0,offset=0,serial=0,a,b,focusId,stopAt,audioOnly=false,view=[0,1],lines=[];
const stamp=t=>new Date(Math.round(t*1000)).toISOString().slice(11,23);
const fail=e=>result.textContent=e.message;
const transcriptClock=$("#transcriptClock");
let storyLines=[];
transcriptClock.onchange=showTranscript;
function showTranscript(){
  const arranged=transcriptClock.value==="story";
  const list=arranged?storyLines:lines;
  $("#transcriptHint").textContent=arranged?"Output seconds · click to inspect":"Shift-click a range";
  $("#transcript").replaceChildren(...list.map(x=>x.button));
  if(!list.length)$("#transcript").textContent=arranged?"No timed speech in these cuts.":"No timed transcript available.";
  highlightTranscript(arranged?($("#screen").hidden?0:$("#screen").currentTime):position);
}
function followTranscript(clock){
  if(transcriptClock.value===clock)return;
  transcriptClock.value=clock;
  showTranscript();
}
function highlightTranscript(t){
  if(transcriptPanel.hidden)return;
  const list=transcriptClock.value==="story"?storyLines:lines;
  for(const {part,button} of list){
    const active=t>=part.start&&t<part.end;
    if(active&&!button.classList.contains("speaking")&&!$("#transcript").matches(":hover"))
      $("#transcript").scrollTop=button.offsetTop-list[0].button.offsetTop-70;
    button.classList.toggle("speaking",active);
  }
}
function arrangedTranscript(p){
  const rows=[];
  let frames=0;
  for(const cut of p.segments){
    const start=frames/30;
    frames+=Math.round((cut.end-cut.start)*30);
    for(const {part} of lines){
      const source=Math.max(part.start,cut.start);
      const a=start+(source-cut.start), b=Math.min(frames/30,start+(Math.min(part.end,cut.end)-cut.start));
      if(b<=a)continue;
      const button=action([a.toFixed(2),cut.role,part.text].join(" · "),()=>{
        const preview=$("#screen");
        if(!preview.hidden&&preview.src){preview.pause();preview.currentTime=a;}
        else {focusId=cut.id;seekSource(source);highlightTranscript(a);}
      });
      rows.push({part:{start:a,end:b},button});
    }
  }
  storyLines=rows;
  if(transcriptClock.value==="story")showTranscript();
}
const transcriptPanel=$("#transcriptPanel"), transcriptToggle=$("#toggleTranscript");
transcriptToggle.onclick=()=>{
  transcriptPanel.hidden=!transcriptPanel.hidden;
  $("#sourceDesk").classList.toggle("noTranscript",transcriptPanel.hidden);
  transcriptToggle.setAttribute("aria-expanded",String(!transcriptPanel.hidden));
  transcriptToggle.textContent=transcriptPanel.hidden?"Show transcript":"Hide transcript";
  if(!transcriptPanel.hidden)showTranscript();
};
function updateCaptionButton(settings){
  const button=$("#storyCaptions");
  const rule=info.required?"required":info.blocked.includes("captions")?"blocked":"";
  button.disabled=!!rule;
  button.textContent="Video captions · "+(settings.captions?"On":"Off")+(rule?" ("+rule+")":"");
  button.setAttribute("aria-pressed",String(settings.captions));
}
$("#storyCaptions").onclick=async()=>{
  const plan=currentPlan();
  if(!plan){
    draft.captions=!draft.captions;
    updateCaptionButton(draft);
    await runStory("new");
    return;
  }
  const next=structuredClone(plan);
  next.settings.captions=!next.settings.captions;
  if(!next.settings.captions&&Object.keys(next.overrides||{}).length){
    if(!confirm("Turning off video captions clears dialogue corrections and colors. Continue?"))return;
    next.overrides={};
  }
  delete next.approved_story;
  if(await runStory("story",null,next)){
    review().edited=true;
    $("#handoff").textContent="";
  }
};
function seekSource(t,play=false,end){
  stopAt=end;
  t=Math.max(0,Math.min(info.duration-.01,t));
  position=t;
  tick();
  if(player.src && t>=offset && t<offset+player.duration-.02){
    player.currentTime=t-offset;
    if(play)player.play().catch(fail);else player.pause();
    return;
  }
  loadChunk(t,play);
}
async function loadChunk(t,play){
  const ticket=++serial;
  player.pause();
  if(player.src)URL.revokeObjectURL(player.src);
  player.removeAttribute("src");
  player.load();
  try{
    const blob=await api("source",{index,at:t,audio:audioOnly});
    if(ticket!==serial)return;
    offset=t;
    player.onloadedmetadata=()=>{
      player.playbackRate=+$("#speed").value;
      if(play)player.play().catch(fail);
    };
    blobTo(player,blob);
  }catch(e){if(ticket===serial)fail(e);}
}
player.onended=()=>{
  const next=offset+player.duration;
  if(next<info.duration-.1 && (stopAt==null||next<stopAt))loadChunk(next,true);
};
player.ontimeupdate=()=>{
  if(!player.currentSrc||!player.src)return;
  position=offset+player.currentTime;
  if(stopAt!=null && position>=stopAt){player.pause();stopAt=null;}
  tick();
};
player.onplay=()=>{$("#screen").pause();followTranscript("source");};
$("#screen").onplay=()=>{player.pause();followTranscript("story");};
function tick(){
  $("#clock").textContent=stamp(position)+" / "+stamp(info.duration);
  scrub.value=position;
  scrub.style.setProperty("--fill",100*position/info.duration+"%");
  if($("#needle")) $("#needle").style.left=percent(position)+"%";
  if(transcriptClock.value==="source")highlightTranscript(position);
}
scrub.oninput=()=>{player.pause();position=+scrub.value;tick();};
scrub.onchange=()=>seekSource(+scrub.value);
$("#speed").onchange=e=>player.playbackRate=+e.target.value;
$("#listen").onclick=e=>{
  audioOnly=!audioOnly;
  e.target.textContent=audioOnly?"Video":"Audio only";
  player.style.height=audioOnly?"65px":"";
  loadChunk(position,!player.paused);
};
$("#prev").onclick=()=>seekSource(position-1/30);
$("#next").onclick=()=>seekSource(position+1/30);
function marks(){ $("#marks").textContent=[a,b].map(x=>x==null?"…":stamp(x)).join(" – "); }
$("#markA").onclick=()=>{a=position;marks();};
$("#markB").onclick=()=>{b=position;marks();};
function changed(){
  const p=currentPlan();
  review().edited=true;delete p.approved_story;
  $("#screen").pause();$("#screen").hidden=true;
  $("#handoff").textContent="";
  result.textContent="Edited · validate to update captions and events";
  renderTracks();
}
for(const [role,color] of Object.entries(colors)){
  const button=action(title(role),()=>{
    if(!currentPlan()||!(b-a>=.1))return fail(Error("Mark a start and a later end first."));
    focusId=crypto.randomUUID();
    currentPlan().segments.push({role,start:a,end:b,id:focusId,transition:"cut"});
    changed();
  });
  button.style.setProperty("--role",color);
  $("#roles").append(button);
}
function sourceTools(c){
  const h=c.highlight;
  const events=[["Highlight",h.start],["Peak",h.peak],["End",h.end],["Context starts",c.window[0]],["Context ends",c.window[1]]];
  for(const e of h.signals||[])events.push([e.metric,e.matched_content_peak??e.peak]);
  for(const k of ["hooks","payoffs"])for(const i of c.candidate?.[k]||[])events.push([k,c.rows[i]?.start]);
  $("#events").replaceChildren();
  for(const [name,t] of events)if(Number.isFinite(t))
    $("#events").append(action(name+" "+t.toFixed(1),()=>seekSource(t)));
  const parts=Object.values(c.rows).flatMap(x=>x.parts);
  let first;
  lines=(parts.length?parts:c.fallback).map((part,i)=>{
    const button=action(part.start.toFixed(2)+" · "+part.text,event=>{
      if(first==null||!event.shiftKey)first=i;
      a=lines[Math.min(i,first)].part.start;b=lines[Math.max(i,first)].part.end;
      marks();seekSource(a);
      lines.forEach(x=>x.button.setAttribute("aria-pressed",String(x.part.start>=a&&x.part.end<=b)));
    });
    return {part,button};
  });
  $("#transcript").replaceChildren(...lines.map(x=>x.button));
  if(!lines.length)$("#transcript").textContent="No timed transcript available.";
  view=c.window;
  seekSource(h.start);
  drawReview();
}
function selectCut(x){
  focusId=x.id;seekSource(x.start);drawReview();
}
const percent=t=>100*(t-view[0])/(view[1]-view[0]);
function range(start,end){view=[start,end];drawReview();}
$("#all").onclick=()=>range(0,info.duration);
$("#window").onclick=()=>range(...review().context.window);
$("#zoom").onclick=()=>range(Math.max(0,position-4),Math.min(info.duration,position+4));
function outputPosition(t){
  if(transcriptClock.value==="story")highlightTranscript(t);
  for(const [i,node] of [...$("#order").children].entries()){
    const x=currentPlan().segments[i];
    node.classList.toggle("playing",!!x&&x.output_start<=t&&t<x.output_end);
  }
  $("#total").textContent="Final story · "+stamp(t)+" / "+stamp(currentPlan().duration);
}
function drawReview(){
  const p=currentPlan(),c=review()?.context;
  if(p)updateCaptionButton(p.settings);
  if(!p||!c)return;
  const cuts=p.segments,lanes=$("#lanes"),order=$("#order"),tools=$("#selection");
  lanes.replaceChildren();order.replaceChildren();tools.replaceChildren();
  $("#chosen").textContent="Selected · "+label(p.formats?.story);
  for(const {button,part} of lines){
    const roles=cuts.filter(x=>x.start<part.end&&x.end>part.start).map(x=>x.role);
    button.textContent=[part.start.toFixed(2),part.speaker,part.text.replace(/^>>\s*/,""),...roles].filter(Boolean).join(" · ");
    button.title=part.precision||"Cue";
  }
  arrangedTranscript(p);
  function lane(name,start,end,x){
    const row=el("div","","lane");
    const at=e=>view[0]+(view[1]-view[0])*(e.clientX-row.getBoundingClientRect().left)/row.clientWidth;
    row.onclick=e=>seekSource(at(e));
    lanes.append(row);
    if(start>view[1]||end<view[0])return;
    const bar=action(name,e=>{e.stopPropagation();if(x)selectCut(x);else seekSource(at(e));});
    bar.style.left=Math.max(0,percent(start))+"%";
    bar.style.width=Math.max(.4,Math.min(100,percent(end))-Math.max(0,percent(start)))+"%";
    bar.title=name+" · "+stamp(start)+" – "+stamp(end);
    row.append(bar);
    if(!x)return;
    paint(bar,x);
    for(const key of ["start","end"]){
      const handle=el("i");
      handle.onpointerdown=e=>{
        e.stopPropagation();handle.setPointerCapture(e.pointerId);
        handle.onpointermove=ev=>{
          const t=Math.max(0,Math.min(info.duration,at(ev)));
          if(key==="start"?t<=x.end-.1:t>=x.start+.1)x[key]=+t.toFixed(3);
          bar.style.left=percent(x.start)+"%";bar.style.width=(percent(x.end)-percent(x.start))+"%";
$("#marks").textContent=key+" "+stamp(x[key]);
        };
        handle.onlostpointercapture=()=>{handle.onpointermove=null;focusId=x.id;marks();changed();};
      };
      bar.append(handle);
    }
  }
  function paint(bar,x){
    bar.style.setProperty("--role",colors[x.role]||"#555");
    bar.classList.add("cut");
    if(p.approved_story)bar.classList.add("approved");
    if(focusId===x.id)bar.classList.add("picked");
  }
  const ruler=el("div",stamp(view[0])+" — "+stamp(view[1])+" · Gray = unused · "+(p.approved_story?"Approved":p.prediction?.proposal?"Proposed / edited":"Draft"));
  lanes.append(ruler);
  lane("Highlight",c.highlight.start,c.highlight.end);
  lane("Peak",c.highlight.peak,c.highlight.peak);
  for(const e of c.highlight.signals||[]){
    const t=e.matched_content_peak??e.peak;
    if(Number.isFinite(t))lane(e.metric,e.start??t,e.end??t);
  }
  let frames=0;
  cuts.forEach((x,i)=>{
    const count=Math.round((x.end-x.start)*30);
    frames+=count;
    lane((i+1)+" "+x.role,x.start,x.end,x);
    const button=action((i+1)+" "+x.role+" · "+(count/30).toFixed(2)+"s",()=>selectCut(x));
    button.style.flexGrow=Math.max(0,count);
    paint(button,x);order.append(button);
    if(x.id===focusId){
      tools.append(el("strong",x.role+" "+stamp(x.start)+" – "+stamp(x.end)));
      for(const k of ["start","end"])tools.append(action("Go to "+k,()=>seekSource(x[k])),
        action("Set "+k,()=>{x[k]=position;changed();}));
      tools.append(action("Play segment",()=>seekSource(x.start,true,x.end)));
      for(const d of [-1,1])tools.append(action(d<0?"Earlier":"Later",()=>{
        if(cuts[i+d]){cuts.splice(i,1);cuts.splice(i+d,0,x);reorderStory(p);}
      }));
    }
  });
  $("#total").textContent="Final story · "+(frames/30).toFixed(2)+"s";
  const labelTrack=$("#labelTrack");
  labelTrack.replaceChildren();
  let cursor=0;
  const ranges=new Map(cuts.map(x=>{
    const start=cursor;cursor+=Math.round((x.end-x.start)*30)/30;
    return [x.id,[start,cursor]];
  }));
  p.editorial.forEach((item,i)=>{
    let start=item.start,end=item.end;
    if(item.timing==="entire"){start=0;end=cursor;}
    if(item.timing==="segment")[start,end]=ranges.get(item.segment)||[0,0];
    if(item.timing==="event"&&p.anchors[item.anchor]){start=p.anchors[item.anchor].start+item.offset;end=start+item.length;}
    const bar=action(end<=start?"Reassign label":item.text||"New label",()=>{
      [...$("#pages").children].find(x=>x.textContent==="Commentary").click();
      $("#label-"+i)?.scrollIntoView({block:"center"});
    });
    bar.style.marginLeft=100*start/cursor+"%";
    bar.style.width=(end<=start?100:100*(end-start)/cursor)+"%";
    labelTrack.append(bar);
  });
  const needle=el("div");needle.id="needle";lanes.append(needle);tick();
}

function recordProposal(p,kind,card,previous){
  if(kind==="import")return;
  if(kind==="suggest"&&card==null&&!previous?.prediction?.proposal)
    p.prediction={proposal:snapshot(p),proposed_format:refs.story,suggested:review()?.match?.id};
}
function snapshot(p){
  return {cuts:p.segments.map(x=>[x.role,x.start,x.end,x.transition]),
    cards:p.editorial.filter(x=>!x.disabled).map(x=>[x.text,x.start,x.end,x.purpose,x.segment||null])};
}
function showMetrics(data){
  const panel=$("#metrics");
  panel.textContent="First review per source video · oldest to newest";
  for(const [key,rows] of Object.entries(data.metrics)){
    panel.append(el("h3",label(data.items.find(x=>x.id===key))+" · "+rows.length+" videos"));
    for(const k of new Set(rows.flatMap(Object.keys))){
      const values=rows.filter(r=>k in r).map(r=>r[k]);
      const avg=values.reduce((a,b)=>a+Number(b),0)/values.length;
      panel.append(el("p",k+" · "+(k==="seconds"?avg.toFixed(1)+"s":Math.round(avg*100)+"%")+" ("+values.length+")"));
    }
  }
}
async function refreshReview(ask=false){
  const state=review();
  if(ask&&!confirm("Send source evidence, format definitions and match summaries to "+info.ai.root+"?"))return;
  const data=await api("review",{index,manual:mode.value!=="local"&&!ask,destination:ask?info.ai:null});
  if(state!==review())return;
  Object.assign(state,data);
  if(!state.ready){state.ready=true;sourceTools(data.context);}
  const match=data.match;
  $("#recommend").textContent=match?.reason||"Choose your story format";
  const panel=$("#choices");panel.replaceChildren();
  const ordered=match?match.alternatives.map(m=>data.items.find(x=>x.id===m.id)):data.items;
  for(const item of ordered.sort((x,y)=>Number(y.id===match?.id)-Number(x.id===match?.id))){
    const suggested=item.id===match?.id;
    const button=action((suggested?"Accept · ":"")+label(item),()=>generate(item));
    const note=item.notes||match?.alternatives.find(x=>x.id===item.id)?.reason;
    if(note)button.append(el("small",note));
    button.setAttribute("aria-pressed",String(suggested));
    panel.append(button);
  }
  showMetrics(data);
}
function startReview(){
  updateCaptionButton(currentPlan()?.settings||draft);
  lines=[];storyLines=[];transcriptClock.value="source";
  $("#transcriptHint").textContent="Shift-click a range";
  $("#transcript").textContent="Loading transcript…";
  scrub.max=info.duration;
  if(!reviews.has(index))reviews.set(index,{started:Date.now()});
  review().ready=false;
  a=b=focusId=null;marks();
  $("#reason").value="";$("#handoff").textContent="";
  $("#lanes").replaceChildren();$("#order").replaceChildren();$("#selection").replaceChildren();
  mode.querySelector('[value="ai"]').disabled=!info.scopes.includes("story");
  refreshReview().catch(fail);
}
async function generate(item){
  if(!item)return fail(Error("Choose a format above first."));
  const old=currentPlan();
  if(old&&(old.prediction||old.approved_story||old.editorial.length||old.events.length||review().edited||Object.keys(old.overrides).length)
    &&!confirm("Replace the current plan, including edits and events, with a new proposal?"))return;
  document.body.inert=true;
  try{
    $("#handoff").textContent="";
    const next={...refs,story:item.id};delete next.combined;
    const response=await api("propose",{index,refs:next,settings:old?.settings||draft,aiProposal:mode.value==="ai"});
    const p=response.plan;
    p.prediction={suggested:review().match?.id,classification:review().match,proposed_format:item.id,proposal:snapshot(p)};
    refs=next;
    stories.set(draftKey(),response);review().edited=false;
    activePage="Sequence";renderTracks();
    $("#screen").pause();$("#screen").hidden=true;
    result.textContent=response.duration_warning||"Local proposal ready · review cuts and timing";
    if(mode.value==="ai"&&info.scopes.includes("story")){
      p.settings.arrangement="AI";
      delete p.prediction.proposal;
      await runStory("suggest");
      currentPlan().prediction.proposal??=snapshot(p);
    }
  }catch(e){fail(e);}finally{document.body.inert=false;}
}
mode.onchange=()=>{$("#classify").hidden=mode.value!=="ai";refreshReview().catch(fail);};
$("#classify").onclick=()=>refreshReview(true).catch(fail);
$("#create").onclick=()=>openWorkspace("newStory");
$("#generate").onclick=()=>generate(review().items.find(x=>x.id===refs.story));
$("#complete").onclick=async()=>{
  if(!refs.story&&$("#example").checked)return fail(Error("Select a Story format to save an example."));
  document.body.inert=true;
  try{
    const plan=currentPlan();
    plan.prediction??={suggested:review().match?.id};
    const response=await api("approve",{index,plan,stage,refs,complete:true,active:$("#example").checked,
      notes:$("#reason").value,seconds:Math.round((Date.now()-review().started)/1000)});
    stories.set(draftKey(),response);renderTracks();
    result.textContent="Story approved";
    $("#handoff").textContent="Use Save & Continue to Visual to carry this storyboard forward.";
    if(index+1<info.clips.length)$("#handoff").append(action("Continue to next candidate",()=>{
      $("#clip").value=index+1;$("#clip").dispatchEvent(new Event("change"));
    }));
    if(await saveProject())result.textContent="Approved and saved";
    await refreshReview();
  }catch(e){fail(e);}finally{document.body.inert=false;}
};
function invalidate(){
  review().edited=true;
  if(currentPlan())delete currentPlan().approved_story;
  $("#screen").pause();$("#screen").hidden=true;
  $("#handoff").textContent="";
  drawReview();
}
$("#tracks").addEventListener("change",invalidate);
$("#tracks").addEventListener("click",e=>{
  if(e.target.closest("button") && e.target.textContent!=="Inspect")invalidate();
},true);
$("#workspace").addEventListener("close",()=>refreshReview().catch(fail));
