"""Point-in-time unlock events from schedule versions. No prices.
An event counts if the version in force one day before entry (entry = unlock - 7 days) contained it."""
import json,os,re,glob,bisect,collections
CE=os.path.expanduser("~/ladder/research/crypto_events/"); DAY=86400; EXC={"noncirculating","burned"}; END=1774051200   # 2026-03-21, copy ends
n=lambda s:re.sub(r"[^a-z0-9]","",str(s).lower())
def expand(it):
    """unlock instants (t, amount) of one item; linear items give none"""
    if it["type"]=="cliff": return [] if it.get("isUnlock") is False else [(it["start"],it["amount"])]
    if it["type"]=="step": return [(it["start"]+(i+1)*it["stepDuration"],it["amount"]) for i in range(int(it["steps"]))]
    return []
def cum(it,t):
    if it["type"]=="cliff": return it["amount"] if it["start"]<=t else 0
    if it["type"]=="step": d=it["stepDuration"] or 1; return it["amount"]*max(0,min(int(it["steps"]),int((t-it["start"])//d)))
    a,b=it["start"],it["end"]; return it["amount"]*min(1,max(0,(t-a)/(b-a))) if b>a else (it["amount"] if t>=a else 0)
def load():
    V=collections.defaultdict(list)
    for l in open("data/versions.jsonl"):
        v=json.loads(l); k=n(os.path.splitext(v["path"][10:].split("/")[0])[0])
        if v["st"]=="R" and v.get("old"): o=n(os.path.splitext(v["old"][10:].split("/")[0])[0]); V[k]=V[o]+V[k] if o!=k else V[k]
        V[k].append(v)
    return V
def today():
    """current dataset per file: excluded labels, unlocked series by label, token; used for token names and for network-based sections (past values only)"""
    pm={h[5]:h for h in json.load(open(CE+"raw/ll_perp_map.json"))}; T={}
    for f in glob.glob(CE+"raw/ll/*.json"):
        try: a=json.load(open(f))
        except Exception: continue
        tok=(a.get("metadata") or {}).get("token"); T[n(os.path.basename(f)[:-5])]=dict(token=tok,perp=pm.get(tok,[None]*3)[2],cats=a.get("categories") or {},file=f)
    bytok={d["token"]:k for k,d in T.items() if d["perp"]}; return T,bytok,pm
_S={}
def series(f):
    if f not in _S: _S[f]={s["label"].lower():([p["timestamp"] for p in s["data"]],[p["unlocked"] for p in s["data"]]) for s in (json.load(open(f)).get("documentedData") or {}).get("data",[])}
    return _S[f]
def build(V,T,bytok,pm,lag=DAY,stats=None):
    out=[]; C=stats if stats is not None else collections.Counter()
    for k,vs in V.items():
        vs=sorted(vs,key=lambda v:v["t"]); tokens=[v.get("token") for v in vs if isinstance(v.get("token"),str)]; tk=T.get(k)
        if not (tk and tk["perp"]):
            m=[t for t in tokens if t in bytok]; tk=T[bytok[m[-1]]] if m else None
        if not tk: C["file without a Binance perp"]+=1; continue
        for i,v in enumerate(vs):
            a=v["t"]+lag+7*DAY; b=(vs[i+1]["t"]+lag if i+1<len(vs) else END)+7*DAY      # unlock times this version decides
            if v["st"]=="D" or "error" in v or "sections" not in v: C["version unusable"]+=1; continue
            cats=v.get("categories") or tk["cats"]; bad={x.lower() for c,ls in cats.items() if c in EXC for x in ls}; ev=collections.defaultdict(float); t0={}
            sec={s:o for s,o in v["sections"].items() if s.lower() not in bad}
            for o in sec.values():
                for it in o["items"]:
                    if it.get("start") is None or it.get("amount") is None: continue
                    for t,q in expand(it):
                        if a<=t<b and q>0: d=int(t//DAY); ev[d]+=q; t0[d]=min(t0.get(d,9e18),t)
            for d,q in ev.items():
                t=t0[d]; circ=0; miss=False
                for s,o in sec.items():
                    circ+=sum(cum(it,t-DAY) for it in o["items"] if it.get("start") is not None and it.get("amount") is not None)
                    if o["dyn"]:
                        z=series(tk["file"]).get(s.lower()); j=bisect.bisect_right(z[0],min(t-7*DAY,1e12))-1 if z else -1
                        if z is None: miss=True
                        elif j>=0: circ+=z[1][j]
                if circ<=0: C["no supply yet"]+=1; continue
                if miss and q/circ>=.01: C["network section not known, dropped"]+=1; continue
                out.append(dict(perp=tk["perp"],file=k,t_u=int(t//3600*3600*1000),size_pct=100*q/circ,commit=v["h"][:8],made=v["t"]))
    out.sort(key=lambda r:(r["perp"],r["t_u"])); ded=[];seen=set()
    for r in out:
        z=(r["perp"],r["t_u"]//(DAY*1000))
        if z not in seen: seen.add(z); ded.append(r)
    keep=[];last={}
    for r in ded:
        if r["size_pct"]<1: continue
        if r["perp"] in last and r["t_u"]-last[r["perp"]]<30*DAY*1000: continue
        last[r["perp"]]=r["t_u"]; keep.append(r)
    return keep
if __name__=="__main__":
    import pandas as pd
    V=load(); T,bt,pm=today(); C=collections.Counter(); E=pd.DataFrame(build(V,T,bt,pm,stats=C)); ob=json.load(open(CE+"raw/onboard.json")); D=864e5
    ok=[bool(ob.get(p) and ob[p]["first"] and ob[p]["first"]<=t-7*D and (not ob[p]["last"] or ob[p]["last"]>=t+D)) for p,t in zip(E.perp,E.t_u)]; E=E[ok]; E.to_csv("data/events_A.csv",index=False); print(dict(C)); 
    for m in(1,5,10): q=E[E.size_pct>=m]; print(f">={m}%",len(q),"coins",q.perp.nunique(),"weeks",(q.t_u//(7*D)).nunique())
    O=pd.read_csv(CE+"events_unlock_all.csv"); O=O[O.size_pct>=1]; key={(p,int(t//D)):s for p,t,s in zip(O.perp,O.t_u,O.size_pct)}
    near=lambda p,t:next((key[(p,int(t//D)+j)] for j in(0,1,-1) if (p,int(t//D)+j) in key),None)
    B=E[E.size_pct>=10]; h=[near(p,t) for p,t in zip(B.perp,B.t_u)]; print(">=10% events also in the edited data (within 1 day, >=1%):",sum(x is not None for x in h),"of",len(B)); print("by year",pd.to_datetime(B.t_u,unit="ms").dt.year.value_counts().sort_index().to_dict())
    print(B.assign(now=h,day=pd.to_datetime(B.t_u,unit="ms").dt.date)[["perp","day","size_pct","now","commit"]].round(1).to_string(index=False))
