// Side-by-side page: one code, one column per Niji version. Loaded ahead of gallery.js as one module.
function comparer({$,el,button,fmt,ask,picture,view,rowAt,useCode}){
  let chosen=null,more=12,offset=0,total=0,timer,listOffset=0;
  const short=code=>code.replace("https://s.mj.run/","");
  const flag=kind=>kind==="profile"?"--profile":"--sref";
  const images=n=>fmt(n)+(n===1?" image":" images");
  function open(kind,code){chosen={kind,code};more=12;listOffset=offset;ask(0);$("ink").scrollIntoView()}
  function image(id){const img=el("img");img.alt="";picture(img,id);return img}
  function list(d){
    ({offset,total}=d);
    $("compareCards").replaceChildren(...d.compare.cards.map(c=>{
      const card=button("",()=>open(c.kind,c.codes[0]),"card"),strip=el("div","","strip"),line=el("div","","line");
      card.title=c.codes.join(" ");
      c.ids.forEach(id=>strip.append(id?image(id):el("span")));
      line.append(el("b",short(c.codes[0])),el("span",c.codes.length>1?"+"+(c.codes.length-1)+" used with it":""));
      card.append(strip,line,el("small",flag(c.kind)+" · "+c.versions.map(v=>v.name+": "+fmt(v.count)).join(" · ")));
      if(c.shared)card.append(el("small","✓ Has a matching prompt","same"));
      return card;
    }));
    if(!d.compare.cards.length)$("compareCards").textContent="No matching codes";
    $("compareRange").textContent=total?fmt(offset+1)+"–"+fmt(offset+d.compare.cards.length)+" of "+fmt(total):"";
    $("comparePrev").disabled=!offset;$("compareNext").disabled=offset+d.compare.cards.length>=total;
  }
  function tile(id){
    const r=rowAt(id),b=button("",()=>view(r.index),"tile"),img=image(id),shape=String(r.row.ratio||"").match(/^(\d+):(\d+)$/);
    // Keep the shape before the picture loads, so "Show more" doesn't move the page.
    if(shape&&+shape[1]&&+shape[2])img.style.aspectRatio=shape[1]+"/"+shape[2];
    b.setAttribute("aria-label","Open image: "+(r.row.prompt.slice(0,80)||r.row.model));b.append(img);return b;
  }
  function columns(groups,versions){
    const line=el("div","","versions");line.style.setProperty("--n",versions.length);
    groups.forEach((ids,i)=>{
      const cell=el("div","","version");cell.setAttribute("role","group");cell.setAttribute("aria-label",versions[i].name);
      cell.append(...ids.map(tile));
      if(!ids.length)cell.append(el("small","None"));
      line.append(cell);
    });
    return line;
  }
  function detail(c){
    const head=el("div","","versions heads"),out=[],many=c.versions.length;
    head.style.setProperty("--n",many);
    for(const v of c.versions){const cell=el("div");cell.append(el("b",v.name),el("small",images(v.count)));head.append(cell)}
    $("compareCode").textContent=c.codes.map(short).join(" + ");
    $("compareKind").textContent=flag(c.kind)+(c.codes.length>1?" · always used together":"");
    $("compareAll").hidden=c.kind!=="sref";$("compareAll").onclick=()=>useCode(c.codes[0]);
    if(c.shared.length){
      out.push(el("h2","Same prompt"),el("p","The description is identical. Other settings and codes can still differ."));
      for(const s of c.shared){const p=el("p",s.prompt,"said");p.title=s.prompt;out.push(p,columns(s.ids,c.versions))}
    }
    if(c.others.some(ids=>ids.length)){
      out.push(el("h2",c.shared.length?"Other prompts":"Different prompts"),
        el("p",c.shared.length?"More images with this code.":"No prompt was used on more than one version, so compare the overall look."),columns(c.others,c.versions));
    }
    $("compareBody").replaceChildren(head,...out);
    $("compareMore").hidden=!c.more;$("compareMore").textContent="Show more";$("compareMore").disabled=false;
  }
  function screen(){$("compareList").hidden=!!chosen;$("compareOne").hidden=!chosen}
  $("compareBack").onclick=()=>{chosen=null;ask(listOffset);$("ink").scrollIntoView()};
  $("compareMore").onclick=()=>{more+=24;$("compareMore").textContent="Loading…";$("compareMore").disabled=true;ask(0)};
  $("compareFind").oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>ask(0),250)};
  $("compareType").onchange=()=>ask(0);
  for(const [id,delta] of [["comparePrev",-12],["compareNext",12]])$(id).onclick=()=>{ask(offset+delta);$("ink").scrollIntoView()};
  return {
    reset(){chosen=null;$("compareFind").value=$("compareType").value=""},
    question(){
      clearTimeout(timer);screen();
      if(!chosen){$("compareRange").textContent="Loading…";return {text:$("compareFind").value.trim(),compareType:$("compareType").value}}
      return {compareType:chosen.kind,compareCode:chosen.code,more};
    },
    show(d){if(d.compare.cards)list(d);else detail(d.compare)}
  };
}
