"""Mobile-first Inklungs library. Everything here uses already published records."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
import runpy
import sys

import streamlit as st

ROOT=Path(__file__).parent
# The server keeps imported files in memory and misses an update if nobody has the site open.
# Drop a file that changed since it was loaded, and key the caches by VERSION so they follow it.
changed=lambda name:(ROOT/name).stat().st_mtime_ns
VERSION=((changed("partner.py"),changed("prompt_rules.json"),changed("dead_links.json")),(changed("style_collection.py"),changed("visual.py")))
for name,stamp in zip(("partner","style_collection"),VERSION):
    if name in sys.modules and getattr(sys.modules[name],"loaded_from",None)!=stamp:
        del sys.modules[name]
        if name=="style_collection":
            sys.modules.pop("visual",None)

import partner as partner_file
import style_collection as collection_file
from partner import Partner, RULES, profiles
from style_collection import Collection, MANIFEST, RECOVERED, SETTINGS, VISUAL, Visual, merge_recovered, read_manifest, read_visual, thumbnail

partner_file.loaded_from,collection_file.loaded_from=VERSION

COMPARE=(VERSION,changed("style_compare.py"))
if getattr(sys.modules.get("style_compare"),"loaded_from",COMPARE)!=COMPARE:
    del sys.modules["style_compare"]
import style_compare
style_compare.loaded_from=COMPARE

FAMILIES=(VERSION,changed("style_families.py"),changed("families.json"))
if getattr(sys.modules.get("style_families"),"loaded_from",FAMILIES)!=FAMILIES:
    del sys.modules["style_families"]
import style_families
style_families.loaded_from=FAMILIES

if st.query_params.get("classic")=="1":
    runpy.run_path(str(ROOT/"classic.py"),run_name="__main__")
    st.stop()

st.set_page_config(page_title="Inklungs · Discover", page_icon="🎲", layout="wide",
                   initial_sidebar_state="collapsed")
st.html("""<style>
.stMainBlockContainer{padding:3.7rem 0 0;max-width:100%}
[data-testid=stHeader]{background:transparent}
[data-testid=stAppViewContainer]{background:#111214}
</style>""")


@st.cache_resource(show_spinner=False)
def last_visual(version):
    return {}


def visual_index(version):
    local=ROOT/"visual-v2.bin"  # Only on a preview branch, to try an index before it is published.
    if local.exists():
        return Visual(local.read_bytes())
    kept=last_visual(version)
    try:
        kept["index"]=read_visual(VISUAL,kept.get("index"))
    except Exception:
        pass  # Keep the last good one. Without any, only photo search and Find similar are off.
    return kept["index"][1] if "index" in kept else None


@st.cache_resource(ttl=900,show_spinner=False)
def catalog(version):
    try:
        url=st.secrets.get("MANIFEST_URL",MANIFEST)
    except FileNotFoundError:
        url=MANIFEST
    base=read_manifest(url)
    visual=visual_index(version)
    try:
        settings=read_manifest(SETTINGS)
    except Exception:
        settings={}

    try:
        return Collection(merge_recovered(base,read_manifest(RECOVERED)),visual,settings)
    except Exception:
        return Collection(base,visual,settings)


@st.cache_resource(ttl=900,max_entries=1,show_spinner=False)
def partner(_library,loaded,version):
    return Partner(_library)


@st.cache_resource(ttl=900,max_entries=1,show_spinner=False)
def comparison(_library,loaded,version):
    return style_compare.Compare(_library)


@st.cache_resource(ttl=900,max_entries=1,show_spinner=False)
def families(_library,loaded,version):
    return style_families.Families(_library)


@st.cache_resource
def workers():
    return ThreadPoolExecutor(max_workers=4)


def build_preview(url):
    try:
        return thumbnail(url)
    except Exception:
        return ""


def respond(library,query):
    if not isinstance(query,dict):
        query={}
    seq=str(query.get("seq",""))[:80]
    if query.get("preview"):
        ids=[k for k in query["preview"][:6] if isinstance(k,str) and k in library.images]
        previews=workers().map(build_preview,[library.images[k]["url"] for k in ids])
        return dict(seq=seq,previews=dict(zip(ids,previews)))
    if query.get("mode")=="Partner":
        ideas=partner(library,id(library),VERSION).suggest(query)
        shown=[*ideas["matches"],*(k for group in ("styles","profiles","recipes") for card in ideas[group] for k in card["ids"])]
        return dict(seq=seq,stats=library.stats,ideas=ideas,total=len(ideas["matches"]),offset=0,
                    rows=[dict(library.images[k],similar=k in library.vectors,
                               profiles=profiles(library.images[k])) for k in dict.fromkeys(shown)])
    if query.get("mode")=="Compare":
        return dict(seq=seq,stats=library.stats,**comparison(library,id(library),COMPARE).page(query))
    if query.get("mode")=="Families":
        return dict(seq=seq,stats=library.stats,**families(library,id(library),FAMILIES).page(query))
    result=library.page(query)
    member=families(library,id(library),FAMILIES).member
    for row in result["rows"]:
        if "flags" in row:
            row["profiles"]=profiles(row)
        row["family"]=row["id"] in member
    return dict(seq=seq,stats=library.stats,**result)


try:
    library=catalog(VERSION)
except Exception:
    st.error("The public catalog is unavailable. Try reconnecting.")
    if st.button("Retry"):
        st.rerun()
    st.stop()

if "first_shuffle" not in st.session_state:
    st.session_state.first_shuffle=token_hex(8)
if not library.stats["recovered"]:
    st.warning("The recovered collection is temporarily unavailable. The main catalog is still here.")
component=st.components.v2.component("inklings_gallery",
    html=(ROOT/"gallery.html").read_text(encoding="utf8"),
    css=(ROOT/"gallery.css").read_text(encoding="utf8"),
    js=(ROOT/"photo.js").read_text(encoding="utf8")+(ROOT/"partner.js").read_text(encoding="utf8")+(ROOT/"compare.js").read_text(encoding="utf8")+(ROOT/"families.js").read_text(encoding="utf8")+(ROOT/"gallery.js").read_text(encoding="utf8"))
q=(st.session_state.get("ink_gallery") or {}).get("request") or {"shuffle":st.session_state.first_shuffle}
payload=respond(library,q)
payload["rules"]=RULES
# Browsers keep the image model until one of its files changes.
payload["vision"]="-".join(str((ROOT/"static/vision"/name).stat().st_size) for name in ("ort.mjs","ort.wasm.gz","model.onnx.gz"))
payload["first"]=st.session_state.first_shuffle
component(key="ink_gallery",data=payload,on_request_change=lambda: None)
