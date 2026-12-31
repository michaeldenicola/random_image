"""Read only the published image catalog. No AWS credentials or private imports."""
import base64
import gzip
import hashlib
import io
import json
import random
import re
from collections import Counter
from datetime import date as calendar
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image, ImageOps

from visual import Visual

HOST = "inklungsbucket.s3.us-east-2.amazonaws.com"
MANIFEST = f"https://{HOST}/manifest/manifest.json.gz"
RECOVERED = f"https://{HOST}/manifest/recovered-v1.json.gz"


SETTINGS = f"https://{HOST}/manifest/style-settings-v1.json.gz"
VISUAL = f"https://{HOST}/manifest/visual-v2.bin"

# Created images stamped with the minute they were bulk imported, not the time they were made.
IMPORTED = ("2025-08-16 00:43","2025-08-16 05:09")


def job_link(x):
    job=x.get("output") or x.get("job_id","")
    idx=0 if x.get("output") else x.get("image_index")
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",job,re.I):
        return ""
    return f"https://nijijourney.com/jobs/{job}?index={idx if isinstance(idx,int) and idx>=0 else 0}"


def public_image(url):
    u = urlsplit(url)
    return (u.scheme == "https" and u.netloc == HOST and not u.query and not u.fragment
            and (u.path.startswith(("/likes/", "/created/")) or
                 re.fullmatch(r"/recovered/v1/[0-9a-f]{64}\.(png|webp)",u.path) is not None)
            and ".." not in u.path and "%" not in u.path)


def stored_thumb(url):
    """Address of the ready-made preview that niji_tools/thumbs.py uploads for this image."""
    return url.replace(f"https://{HOST}/",f"https://{HOST}/thumbs/v1/",1)+".webp"


def references(prompt):
    return list(dict.fromkeys(code for group in re.findall(r"(?:^|\s)--sref\s+(.+?)(?=\s+--|$)",prompt,re.I|re.S)
                              for token in group.split() if (code:=token.split("::")[0]).isdigit()))


def model_filter(name):
    """One version, or every version of "Niji" or "Midjourney". Images with no recorded version match neither."""
    if name=="Niji":
        return lambda model:model.startswith("Niji ")
    if name=="Midjourney":
        return lambda model:model[:1] in ("v","V")
    return lambda model:not name or model==name


def text_filter(query):
    """Match every word, in any order, at the start of a word. "Quoted text" matches exactly."""
    tests=[]
    for phrase,word in re.findall(r'"([^"]+)"|([^\s,"]+)',re.sub("[\u201c\u201d]",'"',query.casefold())):
        if phrase:
            tests.append(lambda text,part=phrase:part in text)
        elif word[0].isascii() and word[0].isalnum():
            # Plain substring check first: it rules out most images before the slower pattern.
            start=re.compile("(?<![a-z0-9])"+re.escape(word)).search
            tests.append(lambda text,part=word,start=start:part in text and start(text) is not None)
        else:
            tests.append(lambda text,part=word:part in text)
    return lambda text:all(test(text) for test in tests)


def read_manifest(url):
    r=requests.get(url,timeout=(6,30))
    r.raise_for_status()
    return json.loads(gzip.decompress(r.content) if r.content[:2]==b"\x1f\x8b" else r.content)["images"]


def read_visual(url,previous=None):
    """(ETag, index). The file is large, so it is only downloaded again after it changes."""
    r=requests.get(url,timeout=(6,60),headers={"If-None-Match":previous[0]} if previous else {})
    if previous and r.status_code==304:
        return previous
    r.raise_for_status()
    return r.headers.get("ETag",""),Visual(r.content)


def merge_recovered(base, extra):
    """An existing public match keeps its stable ID, source, URL and original prompt."""
    result={r["image_id"]:r for r in base}
    for r in extra:
        ident=r.get("existing") or r["image_id"]
        if r.get("existing"):
            if ident not in result:
                continue
            old=result[ident]
            merged=dict(old,catalog_prompt=old.get("prompt"))
            for k in ("model_version","seed","aspect_ratio","prompt","created_at"):
                if r.get(k):
                    merged[k]=r[k]
        else:
            if ident in result or r.get("source")!="recovered" or not public_image(r["url"]):
                raise ValueError("Unexpected recovery entry")
            merged=dict(r)
        result[ident]=dict(merged,recovered=True,output=r["job_id"],kind=r["kind"],
                           dimensions=r["dimensions"],omitted=r["omitted"])
    return list(result.values())


class Collection:
    def __init__(self, rows, visual=None, settings=None):
        self.images={}
        self.search={}
        self.styles={}
        self.unsure=set()
        self.models=Counter()
        self.months=Counter()
        self.sources=Counter()
        self.kinds=Counter()
        for x in rows:
            ident=x.get("image_id") or x["job_id"]
            if not public_image(x["url"]) or ident in self.images:
                raise ValueError("Unexpected catalog URL or repeated image ID")
            text=x.get("prompt") or ""
            model=x.get("model_version") or ""
            date=(x.get("created_at") or "")[:10]
            flags=(settings or {}).get(ident,{})
            if flags.get("niji"):
                model="Niji "+flags["niji"][0]
            elif flags.get("v"):
                model="v"+flags["v"][0]
            refs=flags.get("sref") or references(text)
            codes=list(dict.fromkeys(ref.split("::")[0] for ref in refs))
            if x["source"]=="created" and (x.get("created_at") or "")[:16].replace("T"," ") in IMPORTED:
                self.unsure.add(ident)
            self.images[ident]=dict(id=ident,url=x["url"],source=x["source"],date=date,model=model,
                 ratio=flags.get("ar",[x.get("aspect_ratio") or ""])[0],
                 seed=flags.get("seed",[x.get("seed")])[0],prompt=text,codes=codes,
                 flags=flags,jobUrl=job_link(x))
            if x.get("recovered"):
                self.images[ident].update({k:x.get(k) for k in
                    ("recovered","output","kind","dimensions","omitted","catalog_prompt")})
                self.kinds[x["kind"]]+=1
            self.search[ident]=" ".join([ident,x.get("output",""),text," ".join(codes),x.get("catalog_prompt") or ""]).casefold()
            for code in codes:
                self.styles.setdefault(code,[]).append(ident)
            self.sources[x["source"]]+=1
            if model:
                self.models[model]+=1
            if date:
                self.months[date[:7]]+=1
        if not self.images:
            raise ValueError("Empty catalog")
        self.visual=visual
        self.vectors={k:row for k in self.images if (row:=visual.row(k)) is not None} if visual else {}
        self.stats=dict(total=len(self.images),models=dict(self.models.most_common()),
                        sources=dict(self.sources),months=dict(sorted(self.months.items(),reverse=True)),
                        styleCount=len(self.styles),styled=sum(bool(x["codes"]) for x in self.images.values()),indexed=len(self.vectors),
                        recovered=sum(self.kinds.values()),kinds=dict(self.kinds.most_common()))

    def closest(self,views,ids,limit):
        ids=[k for k in ids if k in self.vectors]
        return [ids[i] for i in self.visual.rank(views,[self.vectors[k] for k in ids])[:limit]] if ids else []

    def page(self,q):
        terms=str(q.get("text",""))[:256].casefold().strip()
        mode=q.get("mode","Discover")
        base=self.images
        if mode=="Styles":
            source=q.get("styleSource")
            kind=q.get("styleType")
            cards=[]
            for code,ids in self.styles.items():
                if terms not in code.casefold() or (kind and (kind=="url")!=code.startswith("https://")):
                    continue
                if source:
                    ids=[k for k in ids if self.images[k]["source"]==source or
                         (source=="recovered" and self.images[k].get("recovered"))]
                if ids:
                    cards.append((code,ids))
            cards.sort(key=lambda pair:len(pair[1]),reverse=q.get("sort")!="least")
            offset=max(0,min(int(q.get("offset",0)),max(0,(len(cards)-1)//12*12)))
            page=cards[offset:offset+12]
            rows={k:dict(id=k,url=self.images[k]["url"],thumb=stored_thumb(self.images[k]["url"])) for _,ids in page for k in ids[:3]}
            return dict(total=len(cards),offset=offset,rows=list(rows.values()),
                        cards=[dict(code=c,count=len(ids),ids=ids[:3],
                            models=list(dict.fromkeys(self.images[i]["model"] for i in ids if self.images[i]["model"]))[:3])
                            for c,ids in page])
        if mode=="Similar":
            focus=q.get("focus")
            base=[k for k in self.vectors if k!=focus] if focus in self.vectors else []
        elif mode=="Photo":
            views=self.visual.views(q.get("photo")) if self.visual else None
            base=self.vectors if views is not None else []
        elif mode=="Saved":
            base=dict.fromkeys(k for k in q.get("ids",[])[:50000] if isinstance(k,str) and k in self.images)
        source,model,code,month,start,end=(q.get(k) for k in ("source","model","code","month","start","end"))
        matches,wanted=text_filter(terms),model_filter(model)
        def passes(k):
            x=self.images[k]
            return ((not source or x["source"]==source or (source=="recovered" and x.get("recovered")))
                and (not q.get("kind") or x.get("kind")==q["kind"]) and wanted(x["model"])
                and (not month or x["date"].startswith(month))
                and (not start or x["date"]>=start) and (not end or x["date"] and x["date"]<=end)
                and (not code or code in x["codes"]) and (not terms or matches(self.search[k])))
        ids=[k for k in base if passes(k)]
        if mode=="Today":
            return self.on_this_day(q,ids)
        if mode=="Discover":
            random.Random(str(q.get("shuffle",""))[:48]).shuffle(ids)
        elif mode=="Gallery":
            ids.sort(key=lambda k:self.images[k]["date"],reverse=True)
        elif mode=="Similar" and ids:
            ids=self.closest(self.visual.vectors[[self.vectors[focus]]],ids,96)
        elif mode=="Photo" and ids:
            ids=self.closest(views,ids,240)
        size=max(1,min(int(q.get("size",24)),100))
        offset=min(max(0,int(q.get("offset",0))),max(0,(len(ids)-1)//size*size))
        return dict(total=len(ids),offset=offset,rows=[dict(self.images[k],similar=k in self.vectors,
                              thumb=stored_thumb(self.images[k]["url"]))
                         for k in ids[offset:offset+size]])

    def on_this_day(self,q,ids,size=12):
        """Images made on one calendar day before the visitor's today, newest year first, a few from each."""
        today,day=str(q.get("today","")),str(q.get("day",""))
        if not re.fullmatch(r"\d{4}-\d\d-\d\d",today):
            today=calendar.today().isoformat()
        if not re.fullmatch(r"\d\d-\d\d",day):
            day=today[5:]
        found=[k for k in ids if self.images[k]["date"][5:]==day and self.images[k]["date"]<today]
        dates={}
        for k in found:
            if k not in self.unsure:
                dates.setdefault(self.images[k]["date"],[]).append(k)
        years,rows=[],[]
        for date,made in sorted(dates.items(),reverse=True):
            random.Random(str(q.get("shuffle",""))[:48]+date).shuffle(made)
            years.append(dict(date=date,count=len(made),start=len(rows)))
            rows+=[dict(self.images[k],similar=k in self.vectors,
                        thumb=stored_thumb(self.images[k]["url"])) for k in made[:size]]
        return dict(total=sum(y["count"] for y in years),offset=0,rows=rows,years=years,
                    unsure=sum(k in self.unsure for k in found))


def download(url):
    with requests.get(url,stream=True,timeout=(4,10),allow_redirects=False) as r:
        if r.status_code!=200:
            raise ValueError("Image unavailable")
        data=io.BytesIO()
        for chunk in r.iter_content(65536):
            if data.tell()+len(chunk)>12*1024*1024:
                raise ValueError("Oversize file")
            data.write(chunk)
    return data


@lru_cache(maxsize=1400)
def thumbnail(url):
    """Preview as a data URI, for offline sheets and images without a stored preview."""
    if not public_image(url):
        raise ValueError("Unsupported source")
    try:
        ready=download(stored_thumb(url)).getvalue()
    except (ValueError,requests.RequestException):
        ready=b""
    if ready[:4]==b"RIFF":
        return "data:image/webp;base64,"+base64.b64encode(ready).decode()
    data=download(url)
    with Image.open(data) as im:
        if im.width*im.height>50000000:
            raise ValueError("Oversize image")
        im.thumbnail((400,540),Image.Resampling.LANCZOS)
        buff=io.BytesIO()
        ImageOps.exif_transpose(im).save(buff,"WEBP",quality=78)
    return "data:image/webp;base64,"+base64.b64encode(buff.getvalue()).decode()
