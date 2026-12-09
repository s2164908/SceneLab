import sys, json, statistics
from pathlib import Path
import numpy as np
from scenelab.verify_v2 import shadows as S
ep=Path(sys.argv[1]); rid=sys.argv[2]; cam=sys.argv[3]
frames=json.loads((ep/"capture/frames.json").read_text())
res={}
for s in frames["samples"]:
    if s["camera"]!=cam or "probe" not in s["kind"]: continue
    w,h=s["width"],s["height"]; sun=s["sun_forward"]
    view=np.array(s["world_to_camera"]).reshape(4,4); proj=np.array(s["projection"]).reshape(4,4)
    shadowed,support=S._probe(ep/"capture"/s["file"])
    parts=S.logged_parts(s,rid)
    for i,p in enumerate(parts):
        c=S._parts_to_pixels([p],sun,view,proj,(w,h),0.05,True)
        m=S._mask(c,w,h)&support
        if m.sum()<30: continue
        res.setdefault(f"{i}:{p.id.split('/')[-1]}",[]).append(float((m&shadowed).sum()/m.sum()))
for k,v in res.items(): print(f"{k:20s} n={len(v):3d} min={min(v):.3f} med={statistics.median(v):.3f}")
