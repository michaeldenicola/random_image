// Prompt rules and the Partner page. Loaded ahead of gallery.js as one module.
const PARTNER_ALIAS={c:"chaos",s:"stylize",stylise:"stylize",aspect:"ar",version:"v",p:"profile",personalize:"profile",
  w:"weird",q:"quality"};
const PARTNER_SWITCH=["raw","hd","sd","draft","tile","thinking","edit"];

// Split a prompt into its description and settings. Accepts phone dashes and the repeated labels in old records.
function readPrompt(text){
  text=text.replace(/^\s*\/imagine\s+(prompt:)?\s*/i,"").replace(/(^|\s)[\u2014\u2013](?=[a-z]+(\s|$))/gi,"$1--");
  const found=[...text.matchAll(/(?:^|\s)--([a-z]+)(?=\s|$)/gi)],flags={};
  found.forEach((m,i)=>{
    const name=PARTNER_ALIAS[m[1].toLowerCase()]||m[1].toLowerCase();
    const value=text.slice(m.index+m[0].length,found[i+1]?.index).replace(/^[ \t]+/,"").split("\n")[0].trim();
    if(["sref","profile"].includes(name))flags[name]=[...new Set([...(flags[name]||[]),...value.split(/\s+/).filter(Boolean)])];
    else flags[name]=PARTNER_SWITCH.includes(name)&&!(name==="tile"&&value)?true:value;
  });
  return {text:(found.length?text.slice(0,found[0].index):text).replace(/\s+/g," ").trim(),flags};
}

// Old records repeat each setting without its dashes on the next line. Show each one once.
function tidyPrompt(text){
  return text.replace(/(--[a-z]+[^\n]*)\n ([^\n]*)/gi,(all,flag,label)=>flag.slice(2).trim()===label.trim()?flag:all)
    .replace(/\s*\n(?=--[a-z])/gi," ").trim();
}

// A minor, or a character who is one, described in sexual terms. The partner doesn't build these.
function offLimits(text,rules){
  const has=list=>list.some(t=>/^[\x00-\x7f]+$/.test(t)?new RegExp("\\b"+t.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")+"\\b").test(text):text.includes(t));
  text=text.toLowerCase();
  const m=rules.minors;
  return (has(m.characters)||has(m.young)||/\b(?:[1-9]|1[0-7])[ -]?(?:years?[ -]old|y\/?o)\b/.test(text))&&has(m.suggestive);
}

// True for a style link whose image is gone.
const goneRef=(ref,rules)=>/^https:\/\/s\.mj\.run\//.test(ref)&&(rules.dead||[]).includes(ref.split("::")[0].slice(17));

// Write a prompt for one model and explain anything left out or changed.
function writePrompt(idea,flags,model,rules){
  if(offLimits(idea,rules))return {prompt:"",notes:["This describes someone under 18, or a character who is, in a sexual way, so the partner won't build it. Change the character or the wording."]};
  const notes=[],out=[],allow=new Set(model.allow);
  let text=idea.replace(/\s+/g," ").trim();
  if(!model.multi&&/::/.test(text)){
    text=text.replace(/\s*::\s*-?[\d.]*\s*/g,", ").replace(/[,\s]+$/,"").replace(/,\s*,/g,",");
    notes.push("This model doesn't use :: weights in the description, so they became commas.");
  }
  if(text)out.push(text);
  out.push(model.flag);
  const f={...flags};
  if(f.style==="raw"){f.raw=true;delete f.style}
  const gone=(f.sref||[]).filter(c=>goneRef(c,rules));
  if(gone.length){
    f.sref=f.sref.filter(c=>!gone.includes(c));
    notes.push("The image is gone behind "+gone.map(c=>c.replace("https://s.mj.run/","")).join(", ")+", so that style was left out. Use the original picture if you still have it.");
  }
  if(f.sref&&!f.sref.length)delete f.sref;
  for(const key of ["ar","chaos","stylize","weird","raw","sref","sw","sv","profile","iw","hd","draft","tile","seed","cref","cw","oref","ow","quality","stop","exp","thinking","edit","no","style"]){
    let value=f[key];
    if(value===undefined||value===""||value===false||value===null)continue;
    if(!allow.has(key)){
      const why=rules.retired[key];
      if(why!=="")notes.push((why||"--"+key+" isn't used by this model, so it was left out.").replace("{value}",value));
      continue;
    }
    if((key==="sw"||key==="sv")&&!f.sref)continue;
    if(key==="raw"){out.push(model.raw||"--raw");continue}
    if(key==="ar"){
      const m=String(value).match(/^(\d+(?:\.\d+)?)\s*[:x/]\s*(\d+(?:\.\d+)?)$/i);
      if(!m){notes.push("Write the shape as width:height, such as 2:3.");continue}
      const a=Number(m[1]),b=Number(m[2]);
      if(!a||!b||!Number.isInteger(a)||!Number.isInteger(b)){notes.push("The shape needs whole numbers above zero, such as 2:3.");continue}
      value=a+":"+b;
      if(f.hd&&allow.has("hd")&&Math.max(a/b,b/a)>4)notes.push("HD images stop at 4:1, so make the shape less extreme or turn HD off.");
    }
    const range=key==="iw"?model.iw&&[0,model.iw]:rules.limits[key];
    if(range){
      const n=Number(value);
      if(Number.isNaN(n)){notes.push("--"+key+" needs a number.");continue}
      value=Math.min(range[1],Math.max(range[0],n));
      if(value!==n)notes.push("--"+key+" goes from "+range[0]+" to "+range[1]+", so it is set to "+value+".");
    }
    if(key==="profile"&&!value.length){out.push("--profile");continue}
    out.push("--"+key+(value===true?"":" "+(Array.isArray(value)?value.join(" "):value)));
  }
  if(f.profile?.some(c=>/^m\d+/.test(c))&&f.sref&&(f.sw||f.sv))notes.push("Moodboards don't work with --sw or --sv. Remove one of them.");
  const known=["v","niji","sd","fast","relax","turbo","stealth","public","repeat","r","upbeta"];
  for(const key of Object.keys(f))if(f[key]!==undefined&&!rules.models.some(m=>m.allow.includes(key))&&key!=="style"&&!known.includes(key))
    notes.push("--"+key+" isn't a setting this page knows, so it was left out.");
  return {prompt:out.join(" "),notes:[...new Set(notes)]};
}

function partner({$,el,button,fmt,msg,saved,save,rules,view,useCode,ask,picture}){
  const label=m=>m.name||m.id,family=t=>String(t||"").toLowerCase().replace(/\.0$/,"");
  const dials=[["ar","Shape","2:3"],["stylize","Stylize","100"],["chaos","Chaos","0"],["weird","Weird","0"],
    ["sw","Style weight","100"],["sv","Style version","auto"],["no","Leave out","text, watermark"]];
  const toggles=[["raw","Raw"],["hd","HD"],["draft","Draft"],["tile","Tile"]];
  const inputs={},buttons={},seen={sref:{},profile:{}};
  let flags={},timer,ideas;
  if(!Array.isArray(saved.recipes))saved.recipes=[];
  rules.models.forEach((m,i)=>$("target").add(new Option(label(m),i)));
  if(rules.models[saved.target])$("target").value=saved.target;
  const model=()=>rules.models[Number($("target").value)];

  for(const [key,name,hint] of dials){
    const box=el("label",name),input=el("input");
    input.placeholder=hint;input.setAttribute("aria-label",name);
    if(!["ar","no"].includes(key))input.inputMode="numeric";
    input.oninput=()=>{flags[key]=input.value.trim();draw()};
    if(key==="no")box.className="wide";
    inputs[key]=input;box.append(input);$("dials").append(box);
  }
  for(const [key,name] of toggles){
    buttons[key]=button(name,()=>{flags[key]=!flags[key];draw()});$("switches").append(buttons[key]);
  }
  function draw(){
    const m=model();
    for(const [key] of dials){
      if(inputs[key].value.trim()!==String(flags[key]??""))inputs[key].value=flags[key]??"";
      inputs[key].parentElement.hidden=!m.allow.includes(key)||(["sw","sv"].includes(key)&&!flags.sref?.length);
    }
    for(const [key] of toggles){
      buttons[key].hidden=!m.allow.includes(key);buttons[key].setAttribute("aria-pressed",!!flags[key]);
    }
    $("chosen").replaceChildren();
    for(const [key,name] of [["sref","Style "],["profile","Profile "]])for(const code of flags[key]||[]){
      const chip=button(name+code.replace("https://s.mj.run/","")+" ×",()=>{
        flags[key]=flags[key].filter(c=>c!==code);if(!flags[key].length)delete flags[key];draw();
      },"chip");
      chip.setAttribute("aria-label","Remove "+name.toLowerCase()+code);$("chosen").append(chip);
    }
    const {prompt,notes}=writePrompt($("idea").value,flags,m,rules);
    // Profile codes from older models work on newer ones (Michael tested Niji 6 codes on 7 and 8), so only styles get this note.
    for(const code of prompt&&flags.sref||[]){
      const card=seen.sref[code.split("::")[0]];
      if(!card||card.target!==m.id||card.here||!/^[a-z0-9]+(::|$)/i.test(code))continue;
      notes.push("Style "+code+" hasn't been used on "+label(m)+" in your library, but it has on "+card.models.join(" and ")+
        ". It may look different"+(!flags.sv?". If it does, try style version 4.":"."));
    }
    // Keep "--name" on one line. The copied text is unchanged.
    $("copyPrompt").disabled=$("keep").disabled=!prompt;
    $("output").replaceChildren(...prompt.split(/(--[a-z]+)/).map(t=>el("span",t,t.startsWith("--")?"flag":"")));
    $("notes").replaceChildren(...notes.map(n=>el("li",n)));
    $("copyPrompt").textContent="Copy prompt";
    for(const b of $("ideas").querySelectorAll("[data-code]")){
      const have=(flags[b.dataset.kind]||[]).map(c=>c.split("::")[0]),on=b.dataset.code.split(" ").every(c=>have.includes(c));
      b.textContent=on?"Added ✓":"Add";b.classList.toggle("accent",on);
    }
  }
  const past=[];
  const keepLast=()=>{
    const now={text:$("idea").value,flags:JSON.stringify(flags)};
    const last=past[past.length-1];
    if((now.text.trim()||now.flags!=="{}")&&!(last&&last.text===now.text&&last.flags===now.flags))past.push(now);
    if(past.length>30)past.shift();
    $("undo").hidden=!past.length;
  };
  $("undo").onclick=()=>{
    const last=past.pop();if(!last)return;
    $("idea").value=last.text;flags=JSON.parse(last.flags);$("undo").hidden=!past.length;draw();ask();
  };
  const later=()=>{clearTimeout(timer);timer=setTimeout(ask,500)};
  function take(text){
    const read=readPrompt(text);
    if(!Object.keys(read.flags).length)return false;
    $("idea").value=read.text;flags=read.flags;return true;
  }
  $("idea").oninput=()=>{draw();later()};
  $("idea").onchange=()=>{if(take($("idea").value)){draw();msg("Settings read from your prompt");later()}};
  $("idea").onpaste=()=>setTimeout(()=>$("idea").onchange());
  $("target").onchange=()=>{saved.target=Number($("target").value);save();draw();later()};
  let surprise="";
  $("surprise").onclick=()=>{keepLast();surprise=Math.random().toString(36).slice(2);ask()};
  $("clear").onclick=()=>{keepLast();$("idea").value="";flags={};draw();ask()};
  function add(key,code){
    code=code.trim().replace(/^--(sref|profile|p)\s+/i,"");
    if(!code)return;
    flags[key]=[...new Set([...(flags[key]||[]),...code.split(/\s+/)])];draw();
  }
  for(const [id,key] of [["addSref","sref"],["addProfile","profile"]])$(id).onclick=()=>{add(key,$("addCode").value);$("addCode").value=""};
  $("addCode").onkeydown=e=>{if(e.key==="Enter")$(/--p|^[a-z][a-z0-9]{5,}$/i.test(e.target.value)&&!/^\d+$/.test(e.target.value)?"addProfile":"addSref").click()};
  $("copyPrompt").onclick=async()=>{
    try{await navigator.clipboard.writeText($("output").textContent);$("copyPrompt").textContent="Copied"}
    catch{
      const range=document.createRange();range.selectNodeContents($("output"));
      const sel=getSelection();sel.removeAllRanges();sel.addRange(range);msg("Press copy on the selected text");
    }
  };
  $("keep").onclick=()=>{
    const prompt=$("output").textContent;
    if(!$("idea").value.trim()&&!flags.sref&&!flags.profile){msg("Write something first");return}
    saved.recipes=[prompt,...saved.recipes.filter(p=>p!==prompt)].slice(0,200);save();kept();msg("Saved in this browser");
  };
  function kept(){
    $("kept").replaceChildren();
    if(!saved.recipes.length)return;
    $("kept").append(el("h2","Saved prompts"));
    for(const prompt of saved.recipes){
      const line=el("div","","keptRow");
      const remove=button("×",()=>{saved.recipes=saved.recipes.filter(p=>p!==prompt);save();kept()});
      remove.setAttribute("aria-label","Delete saved prompt");
      line.append(button(prompt,()=>{
        keepLast();
        const read=readPrompt(prompt),was=read.flags.niji?"niji "+read.flags.niji:"v"+read.flags.v;
        const i=rules.models.findIndex(m=>family(m.id)===was);
        if(i>=0)$("target").value=i;
        $("idea").value=read.text;flags=read.flags;draw();ask();
      },"text"),remove);
      $("kept").append(line);
    }
  }
  function strip(ids,cls="strip"){
    const s=el("div","",cls);
    for(const id of ids){const img=el("img");img.alt="";picture(img,id);s.append(img)}
    return s;
  }
  function block(title,hint){
    const s=el("div","","block");s.append(el("h2",title));if(hint)s.append(el("p",hint));$("ideas").append(s);return s;
  }
  function cards(title,hint,list,kind){
    if(!list.length)return;
    const grid=el("div","","cards");block(title,hint).append(grid);
    const here=label(model());
    for(const card of list){
      for(const code of card.codes)seen[kind][code]={...card,target:model().id};
      const bare=c=>c.split("::")[0],key=card.codes.join(" ");
      const box=el("div","","card"),line=el("div","","line"),b=button("Add",()=>{
        const have=(flags[kind]||[]).map(bare);
        if(card.codes.every(c=>have.includes(c))){
          flags[kind]=flags[kind].filter(c=>!card.codes.includes(bare(c)));if(!flags[kind].length)delete flags[kind];draw();
        }else add(kind,card.codes.filter(c=>!have.includes(c)).join(" "));
      });
      b.dataset.code=key;b.dataset.kind=kind;
      const look=kind==="sref"?button("",()=>useCode(card.codes[0]),"look"):el("div");
      if(kind==="sref")look.setAttribute("aria-label","See images with style "+card.codes[0]);
      look.append(strip(card.ids));
      line.append(el("b",card.codes.length>1?card.codes.length+" used together":key.replace("https://s.mj.run/","Image ")),b);
      const facts=[fmt(card.count)+(card.count===1?" image":" images"),card.here?fmt(card.here)+" on "+here:kind==="profile"?"from "+card.models.join(" and "):"not used on "+here+" yet",card.mine?"":"from Likes only"];
      box.append(look,line,el("small",facts.filter(Boolean).join(" · ")));grid.append(box);
    }
  }
  function show(d){
    ideas=d;surprise="";
    seen.sref={};seen.profile={};
    if(d.idea){$("idea").value=d.idea}
    $("ideas").replaceChildren();
    const typed=$("idea").value.trim();
    if(d.usual){
      const v=d.usual.values,s=block("Usual settings","The most common on "+label(model())+" across "+fmt(d.usual.count)+" "+(d.usual.basis==="close matches"?"images with similar prompts.":"of your own images."));
      s.append(button("Use "+Object.entries(v).map(([k,x])=>"--"+k+(x?" "+x:"")).join(" "),()=>{
        for(const [k,x] of Object.entries(v))flags[k]=x||true;draw();
      }));
    }
    if(typed&&!d.matches.length)block("Closest prompts","Nothing in your library uses these words yet. Try simpler ones.");
    if(d.matches.length){
      const grid=el("div","","near");block("Closest prompts","Open one to see its full prompt, or start from it.").append(grid);
      d.matches.forEach((id,i)=>{
        const box=el("div"),tile=button("",()=>view(i),"tile"),img=el("img");
        tile.setAttribute("aria-label","Open image "+(i+1));img.alt="";picture(img,id);tile.append(img);
        box.append(tile,button("Start from this",()=>{load(rowsById(id));ask()}));grid.append(box);
      });
    }
    if(d.phrases.length){
      const line=el("div","","bar");block("Details that go with it","Tap to add. These show up in similar prompts more than elsewhere.").append(line);
      for(const p of d.phrases)line.append(button("+ "+p,e=>{
        $("idea").value=$("idea").value.trim().replace(/,$/,"")+", "+p;e.currentTarget.remove();draw();
      },"chip"));
    }
    cards("Style codes",typed?"Ranked by how closely their prompts match yours.":"Your most used on this model.",d.styles,"sref");
    cards("Profile codes",!d.profilesKnown?"From older models. The library has no profile codes recorded for "+label(model())+" yet.":typed?"Ranked the same way.":"Your most used on this model.",d.profiles,"profile");
    const grid=el("div","","cards");block("Your starter styles","Tap one to add its wording and codes to your prompt.").append(grid);
    for(const r of d.recipes){
      const b=button("",()=>{
        keepLast();
        const typedNow=$("idea").value.trim();
        $("idea").value=typedNow&&!typedNow.includes(r.text)?typedNow+", "+r.text:r.text;
        // Add to what's already chosen instead of replacing it.
        for(const k of ["sref","profile"])if(r[k])add(k,r[k].join(" "));
        for(const k of ["sw","stylize"])if(r[k]&&!flags[k])flags[k]=r[k];
        draw();later();$("maker").scrollIntoView({block:"start"});
      },"card");
      b.append(strip(r.ids),el("b",r.name),el("small",r.note));grid.append(b);
    }
    draw();
  }
  let rowsById=()=>null;
  function load(row){
    if(!row)return;
    keepLast();
    const read=readPrompt(row.prompt||"");
    flags={...read.flags};
    for(const [k,v] of Object.entries(row.flags||{}))if(!["seed","v","niji"].includes(k))
      flags[k]=k==="sref"||k==="profile"?[...v]:v[v.length-1]===""?true:v[v.length-1];
    if(row.profiles?.length&&!row.flags?.profile)flags.profile=[...row.profiles];
    for(const k of ["seed","v","niji"])delete flags[k];
    $("idea").value=read.text;draw();
  }
  // One setting from an image, added to the prompt being written.
  function put(key,value){
    keepLast();
    if(key==="sref"||key==="profile")add(key,value);
    else{flags[key]=key==="style"&&value==="raw"?undefined:value===""?true:value;if(key==="style"&&value==="raw")flags.raw=true;draw()}
  }
  kept();draw();
  return {show,load,put,has:(key,value)=>["sref","profile"].includes(key)?(flags[key]||[]).some(c=>c.split("::")[0]===value.split("::")[0]):String(flags[key]===true?"":flags[key]??"\0")===value,
    find:fn=>{rowsById=fn},question:()=>({target:model().id,text:$("idea").value.trim(),surprise})};
}

