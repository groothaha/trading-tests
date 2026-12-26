"""Set B: unlocks listed as future in the DefiLlama snapshot saved 2026-10-04 00:12 KST/UTC file time. No prices."""
import json,gzip,collections,pandas as pd,os
from events import CE,EXC,DAY
D=864e5; pm={h[5]:h for h in json.load(open(CE+"raw/ll_perp_map.json"))}; ob=json.load(open(CE+"raw/onboard.json"))
J=json.load(gzip.open(CE+"live/data/unlock_snap/20261004_0012_emissionsIndex.json.gz")); L=next(v for v in J.values() if isinstance(v,list)); A=pd.Timestamp("2026-10-11 12:00").value/1e6; Z=pd.Timestamp("2026-12-23 08:00").value/1e6; out=[]
for p in L:
    h=pm.get(p.get("token")); c=p.get("circSupply") or 0
    if not h or not c: continue
    ev=collections.defaultdict(float); t0={}
    for e in p.get("unlockEvents") or []:
        q=sum((x.get("amount") or 0) for x in e.get("cliffAllocations") or [] if str(x.get("category","")).lower() not in EXC); d=int(e["timestamp"]//DAY)
        if q>0: ev[d]+=q; t0[d]=min(t0.get(d,9e18),e["timestamp"])
    last=-1e18
    for d in sorted(ev):
        t=t0[d]//3600*3600*1000; s=100*ev[d]/c
        if s<1 or t-last<30*D: continue
        last=t; f=ob.get(h[2],{}).get("first")
        if A<=t<=Z and f and f<=t-7*D: out.append(dict(perp=h[2],t_u=int(t),size_pct=s))
E=pd.DataFrame(out).drop_duplicates(["perp","t_u"]).sort_values(["perp","t_u"]); E.to_csv("data/events_B.csv",index=False)
for m in(1,5,10): q=E[E.size_pct>=m]; print(f">={m}%",len(q),"coins",q.perp.nunique(),"weeks",(q.t_u//(7*D)).nunique())
