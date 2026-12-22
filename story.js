// Keep the editable dialogue on the same occurrence as its audio between validations.
function reorderStory(plan){
  let frames=0;
  const shifts=new Map();
  for(const cut of plan.segments){
    const start=frames/30;
    shifts.set(cut.id,start-(cut.output_start??start));
    frames+=cut.frames??Math.round((cut.end-cut.start)*30);
    cut.output_start=start;
    cut.output_end=frames/30;
  }
  for(const line of plan.dialogue){
    const shift=shifts.get(line.segment);
    if(!shift)continue;
    const patch=plan.overrides[line.key];
    for(const key of ["start","end"]){
      line[key]+=shift;
      if(patch?.[key]!=null)patch[key]+=shift;
    }
    for(const word of line.words||[]){word[1]+=shift;word[2]+=shift;}
  }
  plan.dialogue.sort((a,b)=>a.start-b.start);
  $("#transcriptClock").value="story";
  changed();
}
function renderStage(p,c,row,page){
  const s=p.settings;
  let tracks=page("Sequence");
  tracks.append(el("h3","Source segments · "+p.duration.toFixed(2)+"s output"));
  const cuts=p.segments;
  drawReview();
  if(info.ai) editor(row(),"Lock cuts for AI",p,"lock_cuts",p.lock_cuts??false);
  else tracks.append(el("p","AI off · Configure in Python → AI settings"));
  const duplicate=x=>({...x,id:crypto.randomUUID()});
  cuts.forEach((x,i)=>{
    const r=row((i+1)+" · "+(x.output_start??0).toFixed(2)+"s →");
    editor(r,"Role",x,"role",x.role);
    r.append(action("Inspect",()=>selectCut(x)));
    for(const k of ["start","end"]) editor(r,title(k),x,k,x[k]);
    editor(r,"Transition",x,"transition",x.transition,["cut","fade"]);
    if(s.segment_accent) editor(r,"Source accent",x,"accent",x.accent??0);
    r.append(action("Mark",()=>{
      const label=prompt("Narrative event name");
      if(label) (x.markers??=[]).push({label,id:crypto.randomUUID(),source:x.start});
      renderTracks();
    }));
    for(const mark of x.markers||[]){
      editor(r,mark.label,mark,"source",mark.source);
      r.append(action("Remove marker",()=>{x.markers=x.markers.filter(m=>m!==mark);renderTracks();}));
    }
    function move(j) {
      if(j>=0&&j<cuts.length) {cuts.splice(j,0,...cuts.splice(i,1));reorderStory(p);}
    }
    r.append(action("↑",()=>move(i-1)),action("↓",()=>move(i+1)),
      action("Duplicate",()=>{cuts.splice(i+1,0,duplicate(x));renderTracks();}),
      action("Remove",()=>{cuts.splice(i,1);renderTracks();}));
  });
  row().append(action("Add segment",()=>{cuts.push(duplicate({role:"context",start:c.window[0],end:c.window[0]+2,transition:"cut"}));renderTracks();}),
    action("Chronological",()=>{cuts.sort((a,b)=>a.start-b.start);reorderStory(p);}),
    action("Confirm output timing",()=>{delete p.mapping;result.textContent="Output positions retained. Validate again.";}));
  function caption(item,i,card) {
    const r=row(card?"Card "+(i+1):item.segment+" · "+item.precision);
    if(card)r.id="label-"+i;
    const patch=()=>card?item:(p.overrides[item.key]??={});
    const get=k=>card?item[k]:(p.overrides[item.key]?.[k]??item[k]);
    function edit(k,value,choices) {
      return editor(r,title(k),item,k,get(k)??value,choices,v=>patch()[k]=v);
    }
    const text=edit("text","");
    if(card){
      const picker=el("details");
      picker.append(el("summary","Insert emoji"));
      for(const emoji of ["😂","😭","💀","🤯","🔥","😳","🥶","👀","🤡","🗿","💯","🚨","🤣","❤️","😱","👏","😅","🤦","🤷","😍"])
        picker.append(action(emoji,()=>{
          text.setRangeText(emoji,text.selectionStart,text.selectionEnd,"end");
          text.focus();item.text=text.value;invalidate();
        }));
      r.append(picker);
      edit("emoji_scale",100);
      const timing=editor(r,"Duration",item,"timing",item.timing||"legacy",["entire","segment","custom","event","legacy"],v=>{
        item.timing=v;
        delete item.origin;
        if(v==="segment")item.segment||=p.segments[0]?.id;
        else delete item.segment;
        if(v==="event"){item.anchor||="segment/"+p.segments[0]?.id;item.length??=1;item.offset??=0;}
        invalidate();renderTracks();
      });
      ["Entire Video","Selected segment","Custom duration","Event","Original timing"].forEach((label,i)=>timing.options[i].textContent=label);
      if(item.timing==="event"){
        const keys=Object.keys(p.anchors||{}).filter(k=>!k.startsWith("card/"));
        const anchor=edit("anchor","",["",...keys]);
        keys.forEach((key,i)=>anchor.options[i+1].textContent=p.anchors[key].label+" · "+p.anchors[key].start.toFixed(2));
        edit("offset",0);edit("length",1);
      }
    }
    if(!card||!item.timing||["custom","legacy"].includes(item.timing))
      for(const k of ["start","end"]){
        const field=edit(k,0);
        if(card)r.append(action("Mark "+k,()=>{
          const video=$("#screen");
          if(!video.src)return fail(Error("Preview the arranged story and pause at the desired time."));
          item[k]=field.value=video.currentTime;invalidate();
        }));
      }
    if(card){
      edit("purpose","context",s.purposes.split(",").map(v=>v.trim()));
      if(!item.timing||["legacy","segment"].includes(item.timing)){
      const attach=editor(r,"Attach",item,"segment",item.segment||"",["",...p.segments.map(x=>x.id)],v=>{
        item.segment=v; delete item.origin;
      });
      attach.options[0].textContent="Choose segment";
      }
      r.append(action("Preview label",()=>runStory("movie")));
    }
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
    if(card) r.append(action("Duplicate",()=>{p.editorial.push({...structuredClone(item),id:crypto.randomUUID()});renderTracks();}),
      action("Remove",()=>{p.editorial.splice(i,1);renderTracks();}),
      ...(info.scopes.includes("story")&&!item.locked&&["mixed","AI"].includes(s.editorial)
        ?[action("Rewrite",()=>runStory("suggest",i))]:[]));
    else r.append(action("Restore",()=>{delete p.overrides[item.key];runStory("story");}));
  }
  tracks=page("Commentary");
  tracks.append(el("h3","Commentary · output seconds"));
  const cards=row();
  editor(cards,"Mode",s,"editorial",s.editorial,info.controls.Commentary.editorial[2]);
  cards.append(action("Add card",()=>{
    if(s.editorial==="off") s.editorial="manual";
    p.editorial.push({timing:"custom",start:0,end:Math.min(2,p.duration),text:"",purpose:s.purposes.split(",")[0].trim()});
    renderTracks();
  }));
  p.editorial.forEach((item,i)=>caption(item,i,true));
  tracks=page("Dialogue");
  tracks.append(el("h3","Dialogue · output seconds"));
  row().append(action("Clear all corrections",()=>{p.overrides={};runStory("story");}));
  p.dialogue.forEach((item,i)=>caption(item,i,false));
}
