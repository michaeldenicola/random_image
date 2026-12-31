// Photo search. The image model runs here, in the visitor's browser, so the photo never leaves the device.
// Only the vectors it produces are sent to the site. Loaded ahead of gallery.js as one module.

// Runs in a worker, so the page stays responsive. Must not use anything from outside itself.
function photoWorker(){
  let session,ort;
  async function file(url,name,version,progress){
    const store=await self.caches?.open("ink-vision").catch(()=>null),key=url+"?v="+version;
    let response=await store?.match(key),bytes;
    if(response)bytes=new Uint8Array(await response.arrayBuffer());
    else{
      response=await fetch(key);
      if(!response.ok)throw Error("download");
      const parts=[],reader=response.body.getReader();
      for(let step;!(step=await reader.read()).done;){parts.push(step.value);progress(step.value.length)}
      bytes=new Uint8Array(await new Blob(parts).arrayBuffer());
      // A missing file comes back as the site's own page.
      if(bytes[0]===60)throw Error("download");
    }
    let out=bytes;
    if(bytes[0]===31&&bytes[1]===139)
      out=new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
    // Stored only after it unpacked, so a broken download is not kept.
    if(store&&!(await store.match(key)))await store.put(key,new Response(bytes)).catch(()=>{});
    return out;
  }
  async function start({base,version}){
    let done=0;
    const progress=n=>self.postMessage({done:done+=n});
    const store=await self.caches?.open("ink-vision").catch(()=>null);
    for(const old of await store?.keys()||[])if(!old.url.endsWith("?v="+version))await store.delete(old);
    const [code,wasm,model]=await Promise.all(["ort.mjs","ort.wasm.gz","model.onnx.gz"].map(n=>file(base+n,n,version,progress)));
    ort=await import(URL.createObjectURL(new Blob([code],{type:"text/javascript"})));
    ort.env.wasm.numThreads=1;ort.env.wasm.wasmBinary=wasm.buffer;
    session=await ort.InferenceSession.create(model,{executionProviders:["wasm"]});
  }
  let ready;
  self.onmessage=async({data})=>{
    try{
      if(data.base){ready=start(data);await ready;self.postMessage({ready:true});return}
      await ready;
      // One crop at a time, as in visual_index.py: the model's rounding depends on what shares a batch.
      const size=224*224*3,vector=[];
      for(let at=0;at<data.pixels.length;at+=size){
        const out=await session.run({pixels:new ort.Tensor("float32",data.pixels.subarray(at,at+size),[1,224,224,3])});
        vector.push(...out.vector.data);
      }
      self.postMessage({job:data.job,vector});
    }catch(error){self.postMessage({job:data.job,error:String(error?.message||error)})}
  };
}

function photoSearch({$,msg,version,changed}){
  const picture=document.createElement("canvas"),view=$("photoCanvas"),SIZE=224;
  let worker,loaded=false,job=0,frame=null,vectors="",drag=null;
  const say=text=>{$("photoStatus").textContent=text};
  function failed(error){
    worker?.terminate();worker=null;loaded=false;
    say(error==="download"?"The image model did not download. Check your connection, then choose the photo again."
      :"This browser could not analyze the photo. Try an up-to-date Safari, Chrome or Firefox.");
  }
  function load(){
    if(worker)return;
    say("Getting the image model ready…");
    try{
      const code=URL.createObjectURL(new Blob(["("+photoWorker+")()"],{type:"text/javascript"}));
      worker=new Worker(code,{type:"module"});
    }catch{failed("");return}
    worker.onerror=e=>{e.preventDefault();failed("")};
    worker.onmessage=({data})=>{
      if(data.error){failed(data.error);return}
      if(data.done)say("Downloading the image model, once per device: "+(data.done/1e6).toFixed(0)+" of about 22 MB");
      if(data.ready){loaded=true;say(picture.width?"Looking at your photo…":"Ready")}
      if(data.vector&&data.job===job){
        // Same rounding as the stored index.
        const raw=Int8Array.from(data.vector,v=>Math.max(-127,Math.min(127,Math.round(v*254))));
        vectors=btoa(String.fromCharCode(...new Uint8Array(raw.buffer)));
        say("Drag on the photo to search just one part of it.");changed();
      }
    };
    worker.postMessage({base:new URL("app/static/vision/",location.origin+location.pathname.replace(/[^/]*$/,"")).href,version});
  }
  // Halve large areas step by step. One big jump makes jagged input on some phones.
  function shrink(x,y,w,h){
    let from=picture;
    while(w>SIZE*2&&h>SIZE*2){
      const half=document.createElement("canvas");half.width=Math.round(w/2);half.height=Math.round(h/2);
      half.getContext("2d").drawImage(from,x,y,w,h,0,0,half.width,half.height);
      from=half;x=y=0;w=half.width;h=half.height;
    }
    const out=document.createElement("canvas");out.width=out.height=SIZE;
    const ctx=out.getContext("2d",{willReadFrequently:true});ctx.imageSmoothingQuality="high";
    ctx.drawImage(from,x,y,w,h,0,0,SIZE,SIZE);
    return ctx.getImageData(0,0,SIZE,SIZE).data;
  }
  function analyze(){
    vectors="";load();if(!worker)return;
    if(loaded)say("Looking at your photo…");
    const f=frame||{x:0,y:0,w:picture.width,h:picture.height},side=Math.min(f.w,f.h);
    const inner=part=>[f.x+f.w*(1-part)/2,f.y+f.h*(1-part)/2,f.w*part,f.h*part];
    // The whole photo and tighter crops, because a table or a frame around the art throws off the match.
    const areas=[inner(1),inner(.8),inner(.6),[f.x+(f.w-side)/2,f.y+(f.h-side)/2,side,side]];
    const pixels=new Float32Array(areas.length*SIZE*SIZE*3);
    let at=0;
    for(const area of areas){
      const data=shrink(...area);
      for(let i=0;i<data.length;i+=4){pixels[at++]=data[i];pixels[at++]=data[i+1];pixels[at++]=data[i+2]}
    }
    worker.postMessage({job:++job,pixels},[pixels.buffer]);
  }
  function show(on){
    view.hidden=$("photoClear").hidden=!on;$("photoIntro").hidden=on;
    if(!on)$("photoWhole").hidden=true;
  }
  function draw(){
    view.width=picture.width;view.height=picture.height;
    const ctx=view.getContext("2d");ctx.drawImage(picture,0,0);
    $("photoWhole").hidden=!frame;
    if(!frame)return;
    ctx.fillStyle="#000a";ctx.fillRect(0,0,view.width,view.height);
    ctx.drawImage(picture,frame.x,frame.y,frame.w,frame.h,frame.x,frame.y,frame.w,frame.h);
    ctx.strokeStyle="#ff794d";ctx.lineWidth=Math.max(2,view.width/150);ctx.strokeRect(frame.x,frame.y,frame.w,frame.h);
  }
  async function open(file){
    if(!file)return;
    const url=URL.createObjectURL(file),image=new Image();
    try{image.src=url;await image.decode();if(!image.naturalWidth)throw Error()}
    catch{msg("Could not open that file. Choose a JPEG, PNG or WebP picture.");return}
    finally{URL.revokeObjectURL(url)}
    const scale=Math.min(1,1280/Math.max(image.naturalWidth,image.naturalHeight));
    picture.width=Math.max(1,Math.round(image.naturalWidth*scale));picture.height=Math.max(1,Math.round(image.naturalHeight*scale));
    const ctx=picture.getContext("2d");ctx.fillStyle="#e1e1e1";ctx.fillRect(0,0,picture.width,picture.height);
    ctx.imageSmoothingQuality="high";ctx.drawImage(image,0,0,picture.width,picture.height);
    frame=null;vectors="";show(true);draw();changed();analyze();
  }
  for(const [button,input] of [["photoTake","photoCamera"],["photoPick","photoFile"]]){
    $(button).onclick=()=>{$(input).click();load()};  // The model can download while the photo is taken.
    $(input).onchange=()=>{open($(input).files[0]);$(input).value=""};
  }
  $("photoWhole").onclick=()=>{frame=null;draw();analyze()};
  $("photoClear").onclick=()=>{
    job++;vectors="";frame=null;picture.width=picture.height=0;show(false);say("");changed();
  };
  const spot=e=>{
    const box=view.getBoundingClientRect();
    return {x:Math.max(0,Math.min(view.width,(e.clientX-box.left)*view.width/box.width)),
      y:Math.max(0,Math.min(view.height,(e.clientY-box.top)*view.height/box.height))};
  };
  view.onpointerdown=e=>{drag={from:spot(e),old:frame};view.setPointerCapture(e.pointerId)};
  view.onpointermove=e=>{
    if(!drag)return;
    const to=spot(e),a=drag.from;
    frame={x:Math.min(a.x,to.x),y:Math.min(a.y,to.y),w:Math.max(1,Math.abs(a.x-to.x)),h:Math.max(1,Math.abs(a.y-to.y))};draw();
  };
  view.onpointerup=view.onpointercancel=e=>{
    if(!drag)return;
    const old=drag.old,small=!frame||frame.w<view.width/12||frame.h<view.height/12;
    drag=null;
    // A tap or a tiny drag keeps the earlier area.
    if(small||e.type==="pointercancel"){frame=old;draw()}else analyze();
  };
  return {open,vectors:()=>vectors};
}
