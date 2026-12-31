"""Visual index: one short description (vector) per public image, compared when someone asks.

niji_tools/visual_index.py writes the file. Layout, little-endian, for n images and d numbers each:
  8 bytes "INKVIS2\\n", uint32 n, uint32 d,
  n x 12 bytes  start of SHA-256(image_id)
  n x 8 bytes   start of MD5(stored thumbnail), so the publisher knows what changed
  n x d int8    vector
There is no built-in limit on n.
"""
import base64
import hashlib
import struct

import numpy as np

MAGIC=b"INKVIS2\n"
STEP=16384


class Visual:
    def __init__(self,raw):
        if raw[:8]!=MAGIC:
            raise ValueError("Not a visual index")
        count,self.size=struct.unpack_from("<II",raw,8)
        if not count or not self.size or len(raw)!=16+count*(20+self.size):
            raise ValueError("Incomplete visual index")
        self.rows={raw[16+i*12:28+i*12]:i for i in range(count)}
        if len(self.rows)!=count:
            raise ValueError("Repeated image in visual index")
        self.vectors=np.frombuffer(raw,np.int8,offset=16+count*20).reshape(count,self.size)
        self.scale=np.concatenate([1/np.maximum(np.linalg.norm(self.vectors[i:i+STEP].astype("f4"),axis=1),1)
                                   for i in range(0,count,STEP)])

    def row(self,ident):
        return self.rows.get(hashlib.sha256(ident.encode()).digest()[:12])

    def views(self,text):
        """Vectors sent by a browser: up to eight crops of one photo, as base64 int8."""
        try:
            raw=base64.b64decode(text,validate=True)
        except (TypeError,ValueError):
            return None
        if not raw or len(raw)%self.size or len(raw)>8*self.size:
            return None
        return np.frombuffer(raw,np.int8).reshape(-1,self.size)

    def rank(self,views,rows):
        """Positions in rows, closest first. An image scores by its best matching view."""
        views=views.astype("f4")
        views=(views/np.maximum(np.linalg.norm(views,axis=1,keepdims=True),1)).T
        rows=np.asarray(rows,dtype=np.int64)
        score=np.empty(len(rows),"f4")
        for i in range(0,len(rows),STEP):
            part=rows[i:i+STEP]
            score[i:i+STEP]=(self.vectors[part].astype("f4")@views).max(1)*self.scale[part]
        return np.argsort(-score,kind="stable")
