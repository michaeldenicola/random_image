"""Mobile-first Inklungs library. Everything here uses already published records."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
import runpy

import streamlit as st

from partner import Partner, RULES, profiles
from style_collection import Collection, MANIFEST, RECOVERED, SETTINGS, merge_recovered, read_manifest, thumbnail

ROOT=Path(__file__).parent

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


@st.cache_resource(ttl=900,show_spinner=False)
def catalog():
    try:
        url=st.secrets.get("MANIFEST_URL",MANIFEST)
    except FileNotFoundError:
        url=MANIFEST
    base=read_manifest(url)
    ranks=(ROOT/"neighbors.bin").read_bytes()
    try:
        settings=read_manifest(SETTINGS)
    except Exception:
        settings={}

    try:
        return Collection(merge_recovered(base,read_manifest(RECOVERED)),ranks,settings)
    except Exception:
        return Collection(base,ranks,settings)


@st.cache_resource(ttl=900,max_entries=1,show_spinner=False)
def partner(_library,loaded):
    return Partner(_library)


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
        ideas=partner(library,id(library)).suggest(query)
        shown=[*ideas["matches"],*(k for group in ("styles","profiles","recipes") for card in ideas[group] for k in card["ids"])]
        return dict(seq=seq,stats=library.stats,ideas=ideas,total=len(ideas["matches"]),offset=0,
                    rows=[dict(library.images[k],similar=bool(library.neighbors.get(k)),
                               profiles=profiles(library.images[k])) for k in dict.fromkeys(shown)])
    result=library.page(query)
    for row in result["rows"]:
        if "flags" in row:
            row["profiles"]=profiles(row)
    return dict(seq=seq,stats=library.stats,**result)


try:
    library=catalog()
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
    js=(ROOT/"partner.js").read_text(encoding="utf8")+(ROOT/"gallery.js").read_text(encoding="utf8"))
q=(st.session_state.get("ink_gallery") or {}).get("request") or {"shuffle":st.session_state.first_shuffle}
payload=respond(library,q)
payload["rules"]=RULES
payload["first"]=st.session_state.first_shuffle
component(key="ink_gallery",data=payload,on_request_change=lambda: None)
