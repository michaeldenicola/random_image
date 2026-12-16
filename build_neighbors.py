"""Offline publisher. Only hashes of public image identifiers and ranks are written."""
import hashlib
import json
import sqlite3
from pathlib import Path
from urllib.request import urlopen
import gzip
import numpy as np


def build(library, recovered=None):
    url = "https://inklungsbucket.s3.us-east-2.amazonaws.com/manifest/manifest.json.gz"
    with urlopen(url,timeout=35) as response:
        payload = response.read()
    rows = json.loads(gzip.decompress(payload) if payload.startswith(b"\x1f\x8b") else payload)["images"]
    db = sqlite3.connect((library/"niji_library.db").as_uri()+"?mode=ro",uri=True)
    lookup = {}
    for i,job,index,key,path,size,uploaded in db.execute(
            "SELECT id,job_id,image_index,s3_key,local_path,file_size,s3_uploaded_at FROM images"):
        ident = job if index is None else f"{job}_{index}"
        lookup[(ident,key)] = i,hashlib.sha256(repr((job,path,key,size,uploaded)).encode()).hexdigest()
    allowed = {lookup[r["image_id"],r["s3_key"]][0]:(r["image_id"],lookup[r["image_id"],r["s3_key"]][1]) for r in rows}
    assert len(allowed)==len(rows)<65536
    index = sqlite3.connect((library/"studio/visual-v1.sqlite").as_uri()+"?mode=ro",uri=True)
    keys, features = [], []
    for i,sig,vec in index.execute("SELECT id,sig,vec FROM vectors ORDER BY id"):
        if i in allowed and sig==allowed[i][1]:
            keys.append(hashlib.sha256(allowed[i][0].encode()).digest()[:12])
            features.append(np.frombuffer(vec,dtype="<f4"))
    assert len(keys)==len(set(keys))==len(allowed)
    if recovered:
        entries=json.loads((recovered/"web.json").read_text(encoding="utf-8"))
        vectors=sqlite3.connect((recovered/"features.sqlite").as_uri()+"?mode=ro",uri=True)
        for entry in entries:
            if "existing" in entry:
                continue
            filename=entry["url"].rsplit("/",1)[1]
            vec=vectors.execute("SELECT vec FROM vectors WHERE filename=?",(filename,)).fetchone()[0]
            keys.append(hashlib.sha256(entry["image_id"].encode()).digest()[:12])
            features.append(np.frombuffer(vec,dtype="<f4"))
        assert len(keys)==len(set(keys))<65536
    print(len(keys),"images",flush=True)
    matrix=np.stack(features)
    ranks=[]
    for start in range(0,len(matrix),256):
        score=matrix[start:start+256] @ matrix.T
        score[np.arange(len(score)),start+np.arange(len(score))]=-np.inf
        top=np.argpartition(-score,16,axis=1)[:,:16]
        order=np.argsort(-np.take_along_axis(score,top,axis=1),axis=1)
        ranks.append(np.take_along_axis(top,order,axis=1).astype("<u2"))
    Path("neighbors.bin").write_bytes(b"".join(keys)+np.vstack(ranks).tobytes())


if __name__=="__main__":
    import sys
    build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None)
