function renderStage(p,c,row,page){
  const s=p.settings;
  let tracks=page("Words & effects");
  tracks.append(el("h3","Transcript · select words, Shift for a range"));
  const bar=row(), selectedWords=new Set(), words=[];
  const search=editor(bar,"Find phrase",{},"query","");
  const filter=editor(bar,"Segment",{},"role","All",["All",...p.segments.map(x=>x.id)]);
  const buttons=row();
  let last;
  function paint(){
    words.forEach(({btn,t})=>btn.setAttribute("aria-pressed",String(selectedWords.has(t.id))));
  }
  function color(value){
    for(const {g,t,i,btn} of words) if(selectedWords.has(t.id)&&!g.locked){
      const patch=p.overrides[g.key]??={};
      const colors=patch.colors??={...g.colors};
      if(value) colors[i]=value; else delete colors[i];
      btn.style.color=value||p.settings.text_color;
    }
  }
  for(const pair of p.settings.palette.split(/\s+/).filter(Boolean)){
    const [name,hex]=pair.split("="), b=action(name,()=>color(hex));
    b.style.color=hex;buttons.append(b);
  }
  const custom=el("input"); custom.type="color";
  buttons.append(custom,action("Apply",()=>color(custom.value)),action("Reset color",()=>color(null)),
    action("Clear selection",()=>{selectedWords.clear();paint();}));
  const lines=[];
  for(const g of p.dialogue.filter(x=>!x.disabled)){
    const r=row(g.segment+" · "+g.start.toFixed(2)+"s");
    r.classList.add("words");lines.push({r,g});
    for(const [i,t] of g.tokens.entries()){
      const n=words.length;
      const btn=action(t.text,e=>{
        if(e.shiftKey&&last!==undefined){
          for(let j=Math.min(last,n);j<=Math.max(last,n);j++) selectedWords.add(words[j].t.id);
        }else if(selectedWords.has(t.id)) selectedWords.delete(t.id);else selectedWords.add(t.id);
        last=n;regionAt=t.start;paint();
        if(!$("#screen").hidden) $("#screen").currentTime=t.start;
      });
      btn.title=t.precision+" · "+t.start.toFixed(2)+"s";
      btn.classList.add("token");
      const v=p.overrides[g.key]?.colors||g.colors;
      const palette=Object.fromEntries(p.settings.palette.split(" ").map(x=>x.split("=")));
      btn.style.color=palette[v[i]]||v[i]||p.settings.text_color;
      words.push({g,t,i,btn});r.append(btn);
    }
  }
  search.oninput=filter.onchange=()=>lines.forEach(({r,g})=>r.hidden=
    (filter.value!=="All"&&filter.value!==g.segment)||!g.text.toLowerCase().includes(search.value.toLowerCase()));
  tracks.append(el("h3","Composition events"));
  const anchors=[...new Set(p.segments.map(s=>"role/"+s.role)),...Object.keys(p.anchors)];
  buttons.append(action("Preview selection",()=>runStory("region")),action("Add effect",()=>{
    const chosen=words.filter(w=>selectedWords.has(w.t.id));
    const first=chosen[0]?.t;
    p.events.push({id:crypto.randomUUID(),ref:first?.id||"",edge:"start",offset:0,action:"zoom",
      duration:first?chosen.at(-1).t.end-first.start:0.5,level:20});
    renderTracks();
  }));
  for(const event of p.events){
    const r=row(event.at==null?"Pending":event.at.toFixed(2)+"s");
    const lock=editor(r,"Locked",event,"locked",!!event.locked);
    lock.onchange=()=>{event.locked=lock.checked;renderTracks();};
    const ref=editor(r,"Anchor",event,"ref",event.ref,["",...anchors]);
    ref.options[0].textContent="Output zero";
    anchors.forEach((k,i)=>ref.options[i+1].textContent=k.startsWith("role/")?k:p.anchors[k].start.toFixed(2)+" · "+p.anchors[k].label);
    editor(r,"Edge",event,"edge",event.edge,["start","end"]);
    editor(r,"Action",event,"action",event.action,["zoom","focus","accent","music level","sfx"]);
    for(const key of ["offset","duration","level"]) editor(r,title(key),event,key,event[key]);
    if(event.locked) r.querySelectorAll("input,select").forEach(x=>x.disabled=x!==lock);
    else r.append(action("Delete",()=>{p.events=p.events.filter(e=>e!==event);renderTracks();}));
    r.append(action("Duplicate",()=>{p.events.push({...event,id:crypto.randomUUID(),locked:false});renderTracks();}),
      action("Preview",()=>{regionAt=(p.anchors[event.ref]?.[event.edge]||0)+event.offset;runStory("region");}));
  }
  tracks=page("Mix");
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
}
