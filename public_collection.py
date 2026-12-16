"""Read only the published image catalog. No AWS credentials or private imports."""
import base64
import gzip
import hashlib
import io
import json
import random
import re
import struct
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image, ImageOps

HOST = "inklungsbucket.s3.us-east-2.amazonaws.com"
MANIFEST = f"https://{HOST}/manifest/manifest.json.gz"
RECOVERED = f"https://{HOST}/manifest/recovered-v1.json.gz"


def public_image(url):
    u = urlsplit(url)
    return (u.scheme == "https" and u.netloc == HOST and not u.query and not u.fragment
            and (u.path.startswith(("/likes/", "/created/")) or
                 re.fullmatch(r"/recovered/v1/[0-9a-f]{64}\.(png|webp)",u.path) is not None)
            and ".." not in u.path and "%" not in u.path)


def references(prompt):
    return list(dict.fromkeys(code for group in re.findall(r"(?:^|\s)--sref\s+(.+?)(?=\s+--|$)",prompt,re.I|re.S)
                              for token in group.split() if (code:=token.split("::")[0]).isdigit()))


def read_manifest(url):
    r=requests.get(url,timeout=(6,30))
    r.raise_for_status()
    return json.loads(gzip.decompress(r.content) if r.content[:2]==b"\x1f\x8b" else r.content)["images"]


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
    def __init__(self, rows, ranks=None):
        self.images={}
        self.search={}
        self.codes=Counter()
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
            codes=references(text)
            self.images[ident]=dict(id=ident,url=x["url"],source=x["source"],date=date,model=model,
                 ratio=x.get("aspect_ratio") or "",seed=x.get("seed"),prompt=text,codes=codes)
            if x.get("recovered"):
                self.images[ident].update({k:x.get(k) for k in
                    ("recovered","output","kind","dimensions","omitted","catalog_prompt")})
                self.kinds[x["kind"]]+=1
            self.search[ident]=" ".join([ident,x.get("output",""),text,x.get("catalog_prompt") or ""]).casefold()
            self.codes.update(codes)
            self.sources[x["source"]]+=1
            if model:
                self.models[model]+=1
            if date:
                self.months[date[:7]]+=1
        if not self.images:
            raise ValueError("Empty catalog")
        self.neighbors={}
        if ranks:
            count,remainder=divmod(len(ranks),44)
            if remainder:
                raise ValueError("Incomplete visual index")
            mapping={hashlib.sha256(k.encode()).digest()[:12]:k for k in self.images}
            keys=[mapping.get(ranks[i:i+12]) for i in range(0,count*12,12)]
            for k,indices in zip(keys,struct.iter_unpack("<16H",ranks[count*12:])):
                if k:
                    self.neighbors[k]=[keys[i] for i in indices if i<count and keys[i]]
        self.stats=dict(total=len(self.images),models=dict(self.models.most_common()),
                        sources=dict(self.sources),months=dict(sorted(self.months.items(),reverse=True)),
                        codes=self.codes.most_common(),indexed=len(self.neighbors),
                        recovered=sum(self.kinds.values()),kinds=dict(self.kinds.most_common()))

    def page(self,q):
        terms=str(q.get("text",""))[:256].casefold().strip()
        mode=q.get("mode","Discover")
        base=self.images
        if mode=="Similar":
            base=self.neighbors.get(q.get("focus"),[])
        elif mode=="Saved":
            base=dict.fromkeys(k for k in q.get("ids",[])[:50000] if isinstance(k,str) and k in self.images)
        source,model,code,month,start,end=(q.get(k) for k in ("source","model","code","month","start","end"))
        def passes(k):
            x=self.images[k]
            return ((not source or x["source"]==source or (source=="recovered" and x.get("recovered")))
                and (not q.get("kind") or x.get("kind")==q["kind"]) and (not model or x["model"]==model)
                and (not month or x["date"].startswith(month))
                and (not start or x["date"]>=start) and (not end or x["date"] and x["date"]<=end)
                and (not code or code in x["codes"]) and (not terms or terms in self.search[k]))
        ids=[k for k in base if passes(k)]
        if mode=="Discover":
            random.Random(str(q.get("shuffle",""))[:48]).shuffle(ids)
        elif mode=="Gallery":
            ids.sort(key=lambda k:self.images[k]["date"],reverse=True)
        size=max(1,min(int(q.get("size",24)),100))
        offset=min(max(0,int(q.get("offset",0))),max(0,(len(ids)-1)//size*size))
        return dict(total=len(ids),offset=offset,rows=[dict(self.images[k],similar=bool(self.neighbors.get(k)))
                         for k in ids[offset:offset+size]])


@lru_cache(maxsize=1400)
def thumbnail(url):
    if not public_image(url):
        raise ValueError("Unsupported source")
    with requests.get(url,stream=True,timeout=(4,10),allow_redirects=False) as r:
        if r.status_code!=200:
            raise ValueError("Image unavailable")
        data=io.BytesIO()
        for chunk in r.iter_content(65536):
            if data.tell()+len(chunk)>12*1024*1024:
                raise ValueError("Oversize file")
            data.write(chunk)
    with Image.open(data) as im:
        if im.width*im.height>50000000:
            raise ValueError("Oversize image")
        im.thumbnail((400,540),Image.Resampling.LANCZOS)
        buff=io.BytesIO()
        ImageOps.exif_transpose(im).save(buff,"WEBP",quality=78)
    return "data:image/webp;base64,"+base64.b64encode(buff.getvalue()).decode()
