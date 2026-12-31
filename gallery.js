export default function(component){
  const {parentElement,data,setStateValue}=component;
  const $=id=>parentElement.querySelector("#"+id);
  const app=$("ink");
  if(app.receive){app.receive(data);return}
  const el=(tag,text="",cls="")=>{
    const e=document.createElement(tag);e.textContent=text;e.className=cls;return e;
  };
  const button=(label,fn,cls="")=>{
    const b=el("button",label,cls);b.onclick=fn;return b;
  };
  const fmt=n=>n.toLocaleString("en-US");
  const fields=["source","kind","month","model","code","start","end"];
  const nav=[...app.querySelectorAll("nav button")];
  const storage="ink.public.v1";
  let saved={boards:[{name:"Pinned",ids:[]}],light:false,compact:true};
  try{saved=JSON.parse(localStorage.getItem(storage))||saved}catch{}
  const boards=saved.boards;
  let mode="Discover",board=0,shuffle=data.first,offset=0,total=0,rows=[],stats,focus="",active=0;
  let request="",waiting="",queryTimer,backState,toastTimer,cols=0,sheet=null;
  let day="",years=[];  // Today page: "MM-DD" when browsing another day, and the years on show.
  const previews=new Map(),visible=new Set(),missing=new Set();
  const msg=text=>{
    clearTimeout(toastTimer);
    $("toast").textContent=text;$("toast").hidden=false;
    toastTimer=setTimeout(()=>$("toast").hidden=true,3000);
  };
  const save=()=>{try{localStorage.setItem(storage,JSON.stringify(saved))}
    catch{msg("Browser storage unavailable. Export before closing.")}};
  function theme(){
    app.classList.toggle("light",saved.light);
    $("theme").textContent=saved.light?"☾ Dark":"☼ Light";
    $("quality").textContent=saved.compact?"Compact previews":"Original quality";
    $("quality").title="Switch preview quality";
  }
  theme();
  $("theme").onclick=()=>{saved.light=!saved.light;theme();save()};
  $("quality").onclick=()=>{saved.compact=!saved.compact;theme();save();render()};
  const nonce=()=>Math.random().toString(36).slice(2);
  function send(q){setStateValue("request",q)}
  const tab=()=>nav.forEach(b=>b.classList.toggle("on",b.textContent===(["Compare","Families"].includes(mode)?"Styles":mode)));
  function updateBoards(){
    $("board").replaceChildren(...boards.map((b,i)=>new Option(b.name+" ("+b.ids.length+")",i)));
    $("board").value=board;
    $("rename").hidden=$("delete").hidden=!board;
    $("saveTo").replaceChildren(...boards.slice(1).map((b,i)=>new Option(b.name,i+1)),new Option("+ New board","new"));
    if(board)$("saveTo").value=board;
  }
  function create(name){
    name=name?.trim().slice(0,70);
    if(!name)return;
    const old=boards.findIndex(b=>b.name===name);
    if(old>=0)return old;
    boards.push({name,ids:[]});save();return boards.length-1;
  }
  $("board").onchange=()=>{board=Number($("board").value);updateBoards();query()};
  $("newBoard").onclick=()=>{
    const i=create(prompt("Board name"));if(i===undefined)return;
    board=i;updateBoards();query();
  };
  $("rename").onclick=()=>{
    const name=prompt("Rename board",boards[board].name)?.trim().slice(0,70);
    if(name&&!boards.some(b=>b.name===name)){boards[board].name=name;save();updateBoards()}
  };
  $("delete").onclick=()=>{
    if(board&&confirm("Delete this board from this browser?")){
      boards.splice(board,1);board=0;save();updateBoards();query();
    }
  };
  $("export").onclick=()=>{
    const a=el("a");a.href=URL.createObjectURL(new Blob([JSON.stringify({boards})],{type:"application/json"}));
    a.download="inklungs-boards.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  };
  $("import").onclick=()=>$("boardFile").click();
  $("boardFile").onchange=async()=>{
    const file=$("boardFile").files[0];if(!file)return;
    try{
      if(file.size>5000000)throw Error();
      const list=JSON.parse(await file.text()).boards;
      if(!Array.isArray(list)||list.length>500||list.some(b=>typeof b.name!=="string"||!b.name.trim()||
          !Array.isArray(b.ids)||b.ids.some(k=>typeof k!=="string"||k.length>200)))throw Error();
      for(const b of list){
        const target=boards[create(b.name)];target.ids=[...new Set([...target.ids,...b.ids])];
      }
      save();updateBoards();query();msg("Boards merged on this device");
    }catch{msg("Choose an exported Inklungs board file")}
    $("boardFile").value="";
  };
  function toggle(i,id){
    const list=boards[i].ids,at=list.indexOf(id);
    if(at<0)list.unshift(id);else list.splice(at,1);
    save();
    for(const b of app.querySelectorAll(".star"))if(b.dataset.key===id)star(b,id);
    $("pin").textContent=boards[0].ids.includes(id)?"Unpin":"Pin";
    if(mode==="Saved"&&!$("viewer").open){updateBoards();query(offset)}
  }
  function star(b,id){
    const on=boards[0].ids.includes(id);
    b.textContent=on?"★":"☆";b.dataset.key=id;
    b.classList.toggle("pinned",on);b.setAttribute("aria-label",on?"Unpin":"Pin");b.setAttribute("aria-pressed",on);
  }
  function options(id,values){
    $(id).length=1;
    values.forEach(v=>$(id).add(new Option(v,v)));
  }
  function setStats(s){
    if(stats)return;
    stats=s;
    options("model",Object.keys(s.models));
    // Every version at once. After "All models", ahead of the single versions.
    ["Niji","Midjourney"].forEach((name,i)=>$("model").add(new Option("All "+name,name),i+1));
    options("month",Object.keys(s.months));
    options("kind",Object.keys(s.kinds));
    for(const [label,n] of [["Images",s.total],["Created",s.sources.created],["Likes",s.sources.likes],["New recoveries",s.sources.recovered]]){
      const d=el("div",label);d.append(el("b",fmt(n||0)));$("numbers").append(d);
    }
    const summary=el("p",fmt(s.indexed)+" visually indexed · "+fmt(s.recovered)+" recovered records including "+fmt(s.recovered-(s.sources.recovered||0))+" existing matches.");
    summary.style.gridColumn="1 / -1";$("numbers").append(summary);
    for(const [label,counts] of [["Models",s.models],["By month",s.months]]){
      const chart=el("div","","chart");chart.append(el("b",label));
      for(const [name,n] of Object.entries(counts)){
        const d=el("div"),meter=el("meter");meter.max=Math.max(...Object.values(counts));meter.value=n;
        d.append(button(name+" · "+fmt(n),()=>{reset();$(label==="Models"?"model":"month").value=name;section("Gallery")}),meter);
        chart.append(d);
      }
      $("numbers").append(chart);
    }
    $("styleSummary").textContent=fmt(s.styleCount)+" references across "+fmt(s.styled)+" images · Select a card to browse its images.";
  }
  function codes(cards){
    $("codes").replaceChildren();
    for(const {code,count,ids,models} of cards){
      const b=button("",()=>useCode(code,$("styleSource").value));
      const strip=el("div","","strip");
      for(const id of ids){
        const image=el("img");
        const r=rows.find(r=>r.id===id);
        source(image,r);
        image.alt="";strip.append(image);observer.observe(image);
      }
      const line=el("div","","line");
      line.append(el("b",code.replace("https://s.mj.run/","")),el("span",fmt(count)+(count===1?" image":" images")));
      b.title=code;
      b.append(strip,line,el("small",[code.startsWith("https:")?"Image":"--sref",...models].join(" · ")));
      $("codes").append(b);
    }
    if(!cards.length)$("codes").textContent="No matching references";
    $("styleRange").textContent=total?fmt(offset+1)+"–"+fmt(offset+cards.length)+" of "+fmt(total):"";
    $("stylePrev").disabled=!offset;$("styleNext").disabled=offset+cards.length>=total;
  }
  function useCode(code,source=""){
    if($("viewer").open)$("viewer").close();
    reset();$("source").value=source;$("code").value=code;section("Gallery");$("options").hidden=false;
  }
  $("findCode").oninput=()=>{clearTimeout(queryTimer);queryTimer=setTimeout(()=>query(),250)};
  for(const id of ["styleType","styleSort","styleSource"])$(id).onchange=()=>query();
  for(const [id,delta] of [["stylePrev",-12],["styleNext",12]])$(id).onclick=()=>{query(offset+delta);app.scrollIntoView()};
  function reset(){for(const id of [...fields,"search"])$(id).value=""}
  function section(name,start=0){
    clearTimeout(queryTimer);mode=name;tab();
    for(const id of ["stats","styles","partner","compare","families"])$(id).hidden=name.toLowerCase()!==id;
    $("library").hidden=["Stats","Styles","Partner","Compare","Families"].includes(name);
    $("boards").hidden=name!=="Saved";
    $("shuffle").hidden=!["Discover","Today"].includes(name);
    $("dayBar").hidden=name!=="Today";
    $("photo").hidden=name!=="Photo";$("search").placeholder=name==="Photo"?"Add words, such as cyberpunk":"Search prompts or job IDs";
    $("similarBar").hidden=name!=="Similar";
    $("recovered").hidden=["Similar","Photo"].includes(name)||!stats.recovered;
    $("tools").hidden=["Similar","Today"].includes(name);
    if($("tools").hidden)$("options").hidden=true;
    $("title").textContent=name==="Today"?dayName():name;
    $("caption").textContent=name==="Saved"?"ON THIS DEVICE":name==="Gallery"?"NEWEST FIRST":name==="Photo"?"CLOSEST FIRST":"INKLUNGS / "+fmt(stats.total)+" IMAGES";
    if(name==="Saved")updateBoards();
    if(name!=="Stats")query(start);
    else{request="";observer.disconnect();visible.clear()}
    app.scrollIntoView();
  }
  nav.forEach(b=>b.onclick=()=>{reset();day="";section(b.textContent)});
  const localDate=()=>{const d=new Date();return [d.getFullYear(),d.getMonth()+1,d.getDate()].map(n=>String(n).padStart(2,"0")).join("-")};
  // 2024 is a leap year, so stepping through days includes February 29.
  const dayDate=(step=0)=>{const [m,d]=(day||localDate().slice(5)).split("-").map(Number);return new Date(Date.UTC(2024,m-1,d+step))};
  const dayName=()=>dayDate().toLocaleDateString("en-US",{month:"long",day:"numeric",timeZone:"UTC"});
  function goDay(to){day=to===localDate().slice(5)?"":to;section("Today")}
  for(const [id,step] of [["dayBack",-1],["dayOn",1]])$(id).onclick=()=>goDay(dayDate(step).toISOString().slice(5,10));
  $("dayNow").onclick=()=>goDay("");
  for(const b of $("similarModel").children)b.onclick=()=>{$("model").value=b.value;query()};
  $("daySource").onchange=()=>{$("source").value=$("daySource").value;query()};
  function yearHead({date,count,start}){
    const ago=Number(localDate().slice(0,4))-Number(date.slice(0,4)),shown=(years.find(y=>y.start>start)?.start??rows.length)-start;
    const head=el("div","","line year"),title=el("h2",date.slice(0,4));
    title.append(el("span",(ago<1?"Earlier this year":ago===1?"1 year ago":ago+" years ago")+" · "+fmt(count)+(count===1?" image":" images")));
    head.append(title);
    if(count>shown)head.append(button("See all "+fmt(count),()=>{$("start").value=$("end").value=date;section("Gallery");$("options").hidden=false}));
    return head;
  }
  $("filters").onclick=()=>$("options").hidden=!$("options").hidden;
  $("reset").onclick=()=>{reset();query()};
  $("recovered").onclick=()=>{
    $("source").value=$("source").value==="recovered"?"":"recovered";
    $("kind").value="";
    query();
  };
  $("kind").onchange=()=>{if($("kind").value)$("source").value="recovered";query()};
  $("shuffle").onclick=()=>{shuffle=nonce();query()};
  $("refresh").onclick=()=>location.reload();
  $("columns").onchange=render;
  for(const id of [...fields,"size"])if(id!=="kind")$(id).onchange=()=>{
    if(id==="source")$("kind").value="";
    query();
  };
  $("search").oninput=()=>{clearTimeout(queryTimer);queryTimer=setTimeout(()=>query(),300)};
  function query(start=0){
    clearSheet();
    clearTimeout(queryTimer);
    observer.disconnect();visible.clear();waiting="";
    request=nonce();
    const q={seq:request,mode,offset:start,shuffle,size:Number($("size").value),text:$("search").value.trim(),focus};
    if(mode==="Styles"){
      $("styleRange").textContent="Loading…";
      send({...q,text:$("findCode").value.trim(),styleType:$("styleType").value,styleSource:$("styleSource").value,sort:$("styleSort").value});
      return;
    }
    if(mode==="Partner"){send({...q,...maker.question()});return}
    if(mode==="Compare"){send({...q,...versions.question()});return}
    if(mode==="Families"){send({...q,...tree.question()});return}
    if(mode==="Saved")q.ids=boards[board].ids;
    if(mode==="Photo"){
      q.photo=photo.vectors();
      if(!q.photo){  // Nothing to compare yet, so there is nothing to ask the server.
        request="";rows=[];offset=total=0;render();
        $("count").textContent="";$("prev").hidden=$("next").hidden=true;return;
      }
    }
    if(mode==="Today"){
      q.today=localDate();q.day=day||q.today.slice(5);
      $("title").textContent=dayName();$("dayNow").disabled=!day;$("daySource").value=$("source").value;
    }
    for(const k of fields)q[k]=$(k).value;
    for(const b of $("similarModel").children)b.setAttribute("aria-pressed",b.value===q.model);
    $("filters").textContent=fields.some(k=>q[k])?"Filters •":"Filters";
    $("count").textContent="Finding images…";
    send(q);
  }
  $("top").onclick=()=>app.scrollIntoView();
  for(const [id,dir] of [["prev",-1],["next",1]])$(id).onclick=()=>{
    query(offset+Number($("size").value)*dir);app.scrollIntoView();
  };
  function source(img,r){
    // Right after an update the cached catalog can lack "thumb" for up to 15 minutes.
    const thumb=r.thumb||r.url.replace(".amazonaws.com/",".amazonaws.com/thumbs/v1/")+".webp";
    img.dataset.key=r.id;img.dataset.url=r.url;img.dataset.thumb=thumb;
    img.onerror=()=>{
      if(img.getAttribute("src")===thumb){
        // No stored preview yet. Ask the server to make one.
        missing.add(r.id);img.removeAttribute("src");
        if(img.isConnected)observer.observe(img);
      }else if(img.hasAttribute("src"))img.alt="Preview unavailable";
    };
  }
  function preview(img){
    const k=img.dataset.key;
    const src=!saved.compact?img.dataset.url:!missing.has(k)?img.dataset.thumb:previews.get(k);
    if(src){
      img.src=src;
      observer.unobserve(img);visible.delete(img);
    }
  }
  const observer=new IntersectionObserver(entries=>{
    for(const {target,isIntersecting} of entries){
      if(!isIntersecting||!target.isConnected)visible.delete(target);
      else{visible.add(target);preview(target)}
    }
    pump();
  },{rootMargin:"600px"});
  function pump(){
    if(waiting||request)return;
    if(sheet&&sheet.every(r=>previews.get(r.id)?.startsWith("data:"))){
      const batch=sheet;sheet=null;
      drawSheet(batch).catch(()=>{clearSheet();msg("Could not prepare the sheet. Please retry.")});
    }
    if(!sheet&&!saved.compact)return;
    const ids=sheet?sheet.filter(r=>!previews.get(r.id)?.startsWith("data:")).slice(0,6).map(r=>r.id):
      [...visible].filter(i=>i.isConnected&&!i.hasAttribute("src")).slice(0,6).map(i=>i.dataset.key);
    if(!ids.length)return;
    waiting=nonce();send({seq:waiting,preview:ids});
  }
  function clearSheet(){
    sheet=null;
    $("download").hidden=true;
    $("download").removeAttribute("href");
    $("sheet").disabled=false;
    $("sheet").textContent="Prepare offline sheet";
  }
  $("sheetRange").onchange=clearSheet;
  $("sheet").onclick=()=>{
    if(request||!rows.length)return;
    const index=Number($("sheetRange").value);
    clearSheet();
    sheet=rows.slice(index,index+12);
    $("sheet").disabled=true;
    $("sheet").textContent="Preparing…";
    pump();
  };
  async function drawSheet(batch){
    const range=$("sheetRange").value,items=rows;
    const canvas=document.createElement("canvas");
    const columns=Math.min(3,batch.length);
    canvas.width=columns*420+20;canvas.height=90+Math.ceil(batch.length/columns)*560;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="#111214";ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.fillStyle="#fffefa";ctx.font="bold 28px system-ui";
    ctx.fillText("Inklungs  /  "+boards[board].name,20,49,canvas.width-40);
    await Promise.all(batch.map(async(r,i)=>{
      const image=new Image();image.src=previews.get(r.id);await image.decode();
      const scale=Math.min(400/image.width,540/image.height);
      const w=image.width*scale,h=image.height*scale;
      ctx.drawImage(image,20+i%columns*420+(400-w)/2,70+Math.floor(i/columns)*560+(540-h)/2,w,h);
    }));
    if(items!==rows||request||range!==$("sheetRange").value)return;
    $("download").href=canvas.toDataURL("image/jpeg",.92);
    $("download").hidden=false;
    $("sheet").textContent="Ready";
  }
  function render(){
    if(["Styles","Stats","Partner","Compare","Families"].includes(mode))return;
    observer.disconnect();visible.clear();
    const grid=$("grid");grid.replaceChildren();
    cols=Number($("columns").value)||Number(getComputedStyle(app).getPropertyValue("--cols"))||4;
    grid.style.setProperty("--cols",cols);
    let stacks,first=0;
    const lanes=()=>grid.append(...stacks=Array.from({length:cols},()=>el("div","","stack")));
    if(mode!=="Today")lanes();
    if(!rows.length&&mode==="Photo"&&!photo.vectors()){grid.replaceChildren();return}
    if(!rows.length){grid.replaceChildren(el("p",mode==="Saved"?"No matching saves. Tap the star on an image to pin it.":mode==="Today"?"No images from this day. Try another day or source.":"No matches. Try fewer words or reset the filters."));return}
    rows.forEach((r,i)=>{
      const year=mode==="Today"&&years.find(y=>y.start===i);
      if(year){grid.append(yearHead(year));lanes();first=i}
      const card=el("article"),tile=button("",()=>view(i),"tile"),image=el("img"),pin=button("",()=>toggle(0,r.id),"star");
      image.alt=r.prompt||"Open image";source(image,r);
      tile.setAttribute("aria-label","Open image "+(i+1));tile.append(image);star(pin,r.id);
      card.append(tile,pin,el("small",[r.recovered?"Recovered":r.source,r.model].filter(Boolean).join(" / ")));
      stacks[(i-first)%cols].append(card);
      observer.observe(image);
    });
  }
  const resize=new ResizeObserver(()=>{
    if(cols&&!$("columns").value&&Number(getComputedStyle(app).getPropertyValue("--cols"))!==cols)render();
  });
  resize.observe(app);

  function saveLabel(){
    const b=boards[Number($("saveTo").value)];
    $("add").textContent=b?.ids.includes(rows[active].id)?"Remove":"Add";
  }
  function view(i){
    active=i;
    const r=rows[i];
    if(!$("viewer").open)$("viewer").showModal();
    $("viewer").scrollTop=0;
    $("job").hidden=!r.jobUrl;$("job").href=r.jobUrl||"";
    $("large").src=r.url;$("original").href=r.url;
    $("label").textContent=[r.recovered?"Recovered":r.source,r.kind,r.date].filter(Boolean).join(" / ");
    $("identifier").textContent=r.output||r.id;
    $("redaction").hidden=!r.omitted;
    $("catalogPrompt").hidden=!r.catalog_prompt||r.catalog_prompt===r.prompt;
    $("catalogPrompt").open=false;
    $("catalogPrompt").querySelector("p").textContent=r.catalog_prompt||"";
    $("pin").textContent=boards[0].ids.includes(r.id)?"Unpin":"Pin";
    $("similar").disabled=!r.similar;$("familyOfThis").hidden=!r.family;
    $("previous").disabled=i===0;$("following").disabled=i===rows.length-1;
    $("prompt").textContent=tidyPrompt(r.prompt||"")||"No public prompt recorded.";
    $("copy").disabled=$("build").disabled=!r.prompt||offLimits(r.prompt,data.rules);$("copy").disabled=!r.prompt;$("copy").textContent="Copy prompt";
    const flags=r.flags||{};
    $("dna").replaceChildren();
    if(r.dimensions)$("dna").append(el("span",r.dimensions.join(" × ")));
    for(const text of [r.model,flags.ar?"":r.ratio,r.seed!=null?"Seed "+r.seed:""])if(text)$("dna").append(el("span",text));
    // Tap a setting to add it to the prompt in Partner.
    const chip=(name,value,label)=>{
      const b=button("",()=>{maker.put(name,value);mark();msg("Added to your prompt in Partner")},"add");
      const mark=()=>{b.textContent=(maker.has(name,value)?"✓ ":"+ ")+label};
      b.title="Add to your prompt in Partner";mark();return b;
    };
    const usable=["profile","stylize","chaos","weird","raw","sw","sv","iw","tile"];
    const shown={...flags};
    if(!shown.profile&&r.profiles?.length)shown.profile=r.profiles;
    for(const [name,values] of Object.entries(shown)){
      if(["ar","seed","niji","v","sref"].includes(name))continue;
      if(name==="profile")for(const code of values)$("dna").append(chip(name,code,"--profile "+code));
      else if(usable.includes(name))$("dna").append(chip(name,values[values.length-1],("--"+name+" "+values[values.length-1]).trim()));
      else $("dna").append(el("span","--"+name+" "+values.join(" ")));
    }
    if(flags.ar)$("dna").append(chip("ar",flags.ar[0],"--ar "+flags.ar[0]));
    if(!Object.keys(flags).length)for(const match of r.prompt.matchAll(/--(chaos|c|s|stylize|sw|cw|weird|w)\s+(\d+)/gi)){
      $("dna").append(el("span","--"+match[1]+" "+match[2]));
    }
    $("refs").replaceChildren();
    const refs=flags.sref||r.codes;
    $("copyRef").hidden=!refs.length;$("copyRef").textContent="Copy --sref";
    $("copyRef").onclick=async()=>{
      try{await navigator.clipboard.writeText("--sref "+refs.join(" "));$("copyRef").textContent="Copied"}
      catch{msg("Clipboard unavailable. Select the reference text instead.")}
    };
    for(const ref of refs){
      const code=ref.split("::")[0];
      const group=el("div","","refGroup");
      const gone=goneRef(ref,data.rules);
      group.append(gone?el("span","--sref "+ref+" · image no longer available","gone"):chip("sref",ref,"--sref "+ref),button("See images",()=>useCode(code)));
      if(!gone&&/^https:\/\/s\.mj\.run\/[\w-]+$/.test(code)){
        const link=el("a","Open ref ↗");link.href=code;link.target="_blank";link.rel="noreferrer";group.append(link);
      }
      $("refs").append(group);
    }
    updateBoards();saveLabel();
  }
  $("saveTo").onchange=saveLabel;
  $("add").onclick=()=>{
    let i=$("saveTo").value;
    if(i==="new"){
      i=create(prompt("Board name"));if(!i)return;
      updateBoards();$("saveTo").value=i;
    }
    toggle(Number(i),rows[active].id);saveLabel();
  };
  $("pin").onclick=()=>toggle(0,rows[active].id);
  $("copy").onclick=async()=>{
    try{await navigator.clipboard.writeText(tidyPrompt(rows[active].prompt));$("copy").textContent="Copied"}
    catch{
      const range=document.createRange();range.selectNodeContents($("prompt"));
      const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
      $("copy").textContent="Select text to copy";
    }
  };
  $("close").onclick=()=>$("viewer").close();
  $("viewer").onclose=()=>{if(mode==="Saved"&&!request){updateBoards();query(offset)}};
  $("previous").onclick=()=>view(active-1);
  $("following").onclick=()=>view(active+1);
  $("viewer").onkeydown=e=>{
    if(e.target.tagName==="SELECT")return;
    if(e.key==="ArrowLeft")$("previous").click();
    if(e.key==="ArrowRight")$("following").click();
  };
  let touch;
  $("art").ontouchstart=e=>{touch=e.touches.length===1?e.touches[0]:null};
  $("art").ontouchend=e=>{
    if(!touch)return;
    const dx=e.changedTouches[0].clientX-touch.clientX,dy=e.changedTouches[0].clientY-touch.clientY;
    if(Math.abs(dx)>55&&Math.abs(dx)>2*Math.abs(dy))$(dx>0?"previous":"following").click();
    touch=null;
  };
  $("similar").onclick=()=>{
    if(mode!=="Similar")backState={mode,offset,values:[...fields,"search"].map(id=>$(id).value)};
    const keep=mode==="Similar"?$("model").value:"";  // Going from one similar image to the next keeps the choice.
    focus=rows[active].id;$("viewer").close();reset();$("model").value=keep;section("Similar");
  };
  $("back").onclick=()=>{
    [...fields,"search"].forEach((id,i)=>$(id).value=backState.values[i]);
    section(backState.mode,backState.offset);
  };
  app.receive=d=>{
    if(d.previews){
      if(d.seq!==waiting)return;
      waiting="";
      for(const [id,uri] of Object.entries(d.previews)){
        if(!uri&&sheet?.some(r=>r.id===id)){
          clearSheet();msg("A preview is unavailable. Retry the sheet when online.");
        }
        const row=rows.find(r=>r.id===id);
        if(row)previews.set(id,uri||row.url);
        if(previews.size>150)previews.delete(previews.keys().next().value);
      }
      for(const img of visible)preview(img);
      pump();return;
    }
    if(d.seq!==request)return;
    request="";setStats(d.stats);rows=d.rows;offset=d.offset;total=d.total;
    if(d.ideas){maker.show(d.ideas);return}
    if(d.compare){versions.show(d);return}
    if(d.families){tree.show(d);return}
    if(d.cards){codes(d.cards);return}
    $("recovered").hidden=["Similar","Today","Photo"].includes(mode)||!stats.recovered;
    $("recovered").classList.toggle("accent",$("source").value==="recovered");
    $("recovered").setAttribute("aria-pressed",$("source").value==="recovered");
    $("sheetRange").replaceChildren();
    for(let i=0;i<rows.length;i+=12)$("sheetRange").add(new Option("Images "+(offset+i+1)+"–"+(offset+Math.min(rows.length,i+12)),i));
    $("sheet").disabled=!rows.length;
    $("caption").textContent=mode==="Saved"?"ON THIS DEVICE":mode==="Gallery"?"NEWEST FIRST":mode==="Photo"?"CLOSEST FIRST":"INKLUNGS / "+fmt(stats.total)+" IMAGES";
    $("count").textContent=total?fmt(offset+1)+"–"+fmt(offset+rows.length)+" of "+fmt(total):"No images";
    $("prev").disabled=!offset;
    $("next").disabled=offset+rows.length>=total;
    $("prev").hidden=$("next").hidden=mode==="Today";
    if(mode==="Today"){
      // Right after an update the cached catalog can lack this page for up to 15 minutes.
      years=d.years||[];if(!d.years)rows=[];
      $("caption").textContent="ON THIS DAY";
      $("count").textContent=!d.years?"This page is still being updated. Try again in a few minutes.":
        (total?fmt(total)+(total===1?" image":" images")+" made on this day":"No images")+
        (d.unsure?" · "+fmt(d.unsure)+" more left out because only their import date is known":"");
    }
    render();
  };
  const photo=photoSearch({$,msg,version:data.vision,changed:()=>{if(mode==="Photo")query()}});
  app.addEventListener("dragover",e=>{if(mode==="Photo")e.preventDefault()});
  app.addEventListener("drop",e=>{if(mode==="Photo"){e.preventDefault();photo.open(e.dataTransfer.files[0])}});
  const maker=partner({$,el,button,fmt,msg,saved,save,rules:data.rules,view,useCode,
    ask:()=>{if(mode==="Partner")query()},
    picture:(img,id)=>{source(img,rows.find(r=>r.id===id));observer.observe(img)}});
  maker.find(id=>rows.find(r=>r.id===id));
  const versions=comparer({$,el,button,fmt,view,useCode,
    ask:start=>{if(mode==="Compare")query(start)},
    rowAt:id=>{const index=rows.findIndex(r=>r.id===id);return {index,row:rows[index]}},
    picture:(img,id)=>{source(img,rows.find(r=>r.id===id));observer.observe(img)}});
  $("compareOpen").onclick=()=>{versions.reset();section("Compare")};
  const tree=familyTree({$,el,button,fmt,view,
    ask:start=>{if(mode==="Families")query(start)},
    rowAt:id=>{const index=rows.findIndex(r=>r.id===id);return {index,row:rows[index]}},
    picture:(img,id)=>{source(img,rows.find(r=>r.id===id));observer.observe(img)}});
  $("familyOpen").onclick=()=>{tree.reset();section("Families")};
  $("familyClose").onclick=()=>section("Styles");
  $("familyOfThis").onclick=()=>{const id=rows[active].id;$("viewer").close();reset();tree.reset(id);section("Families")};
  $("compareClose").onclick=()=>section("Styles");
  $("build").onclick=()=>{const r=rows[active];$("viewer").close();maker.load(r);section("Partner")};
  tab();
  if(data.seq)query();else app.receive(data);
}
