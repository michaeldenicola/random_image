// Design families: one idea followed from grid to grid. Loaded ahead of gallery.js as one module.
function familyTree({$,el,button,fmt,ask,picture,view,rowAt}){
  let chosen=null,offset=0,total=0,timer,listOffset=0;
  const several=(n,word)=>fmt(n)+" "+word+(n===1?"":"s");
  const day=text=>text?new Date(text+"T00:00:00Z").toLocaleDateString("en-US",{year:"numeric",month:"short",day:"numeric",timeZone:"UTC"}):"";
  const span=d=>d.first===d.last?day(d.first):day(d.first)+" – "+day(d.last);
  function open(id){if(!chosen)listOffset=offset;chosen=id;ask(0);$("ink").scrollIntoView()}
  function image(id){const img=el("img");img.alt="";picture(img,id);return img}
  function list(d){
    ({offset,total}=d);
    $("familyCards").replaceChildren(...d.families.cards.map(c=>{
      const card=button("",()=>open(c.id),"card"),strip=el("div","","strip");
      strip.append(...c.ids.map(image));card.title=c.title;
      card.append(strip,el("b",c.title,"said"),el("small",several(c.count,"picture")+" · "+several(c.grids,"grid")),el("small",span(c)));
      return card;
    }));
    if(!d.families.cards.length)$("familyCards").textContent="No matching families. Try fewer words.";
    $("familyRange").textContent=total?fmt(offset+1)+"–"+fmt(offset+d.families.cards.length)+" of "+fmt(total):"";
    $("familyPrev").disabled=!offset;$("familyNext").disabled=offset+d.families.cards.length>=total;
  }
  function tile(id){
    const r=rowAt(id),b=button("",()=>view(r.index),"tile"),img=image(id),shape=String(r.row.ratio||"").match(/^(\d+):(\d+)$/);
    if(shape&&+shape[1]&&+shape[2])img.style.aspectRatio=shape[1]+"/"+shape[2];
    b.setAttribute("aria-label","Open image: "+(r.row.prompt.slice(0,80)||r.row.model));b.append(img);return b;
  }
  function detail(f){
    const links=f.grids.filter(g=>g.source>=0).length;
    $("familyTitle").textContent=f.title;
    $("familySummary").textContent=several(f.grids.reduce((n,g)=>n+g.ids.length,0),"picture")+" in "+several(f.grids.length,"grid")+" · "+span(f);
    $("familyBody").replaceChildren(...f.grids.map((g,i)=>{
      const step=el("section","","step"),head=el("div","","line"),title=el("h2","Grid "+(i+1)),strip=el("div","","version");
      title.append(el("span",[day(g.date),g.model].filter(Boolean).join(" · ")));head.append(title);
      if(g.source>=0)head.append(el("small","✓ Confirmed: grew from grid "+(g.source+1),"proof"));
      else if(g.same)head.append(el("small","Related: same wording"));
      step.append(head);
      const before=f.grids[g.source>=0?g.source:i-1];
      if(g.prompt&&g.prompt!==f.title&&(!before||g.prompt!==before.prompt)){const p=el("p",g.prompt,"said");p.title=g.prompt;step.append(p)}
      strip.append(...g.ids.map(tile));step.append(strip);return step;
    }));
    $("familyKey").textContent="Pictures in one grid were made together. "+(f.grids.length<2?"":links?
      "“Confirmed” means the record shows it grew from that grid, directly or through steps not shown here. “Related” means only that the wording matches an earlier grid.":
      "These grids share a description. No record shows that one was made from another.");
  }
  $("familyBack").onclick=()=>{chosen=null;ask(listOffset);$("ink").scrollIntoView()};
  $("familyFind").oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>ask(0),250)};
  $("familySort").onchange=()=>ask(0);
  for(const [id,delta] of [["familyPrev",-12],["familyNext",12]])$(id).onclick=()=>{ask(offset+delta);$("ink").scrollIntoView()};
  return {
    reset(id=null){chosen=id;listOffset=0;$("familyFind").value="";$("familySort").value=""},
    question(){
      clearTimeout(timer);$("familyList").hidden=!!chosen;$("familyOne").hidden=!chosen;
      if(chosen)return {familyOf:chosen};
      $("familyRange").textContent="Loading…";
      return {text:$("familyFind").value.trim(),sort:$("familySort").value};
    },
    show(d){if(d.families.cards){$("familyList").hidden=false;$("familyOne").hidden=true;chosen=null;list(d)}else detail(d.families)}
  };
}
