"""Frozen in prereg.sha256. usage: synth | A | B | old"""
import sys,os,json,math,numpy as np,pandas as pd
CE=os.path.expanduser("~/ladder/research/crypto_events/"); sys.path.insert(0,CE); import engine as E
D,H=E.D,E.H; E.GAP=.3
def simple(pe,px,hi,fund_bp,cost_bp): return (-1 if hi/pe-1>=.99 else -(px/pe-1)+fund_bp/1e4)-cost_bp/1e4
def one(p,t):
    te,tx=t-7*D,t+D; h=E.hblocks(p,te-H,tx+H); u=tx
    if te not in h: return None
    if tx not in h:
        k=[x for x in h if te<x<tx]
        if not k: return None
        u=max(k)
    r=E.trade_h(p,h,te,u)
    if r is None: return None
    hi=max(h[x][2] for x in h if te<=x<u); return dict(net=simple(r["pe"],r["px"],hi,r["fund"],r["cost_10000"]),log=r["net"],fund=r["fund"],cost=r["cost_10000"],up=hi/r["pe"]-1,stopped=u!=tx)
def basket(syms,dm,p,t):
    a,b=(t-7*D)//D*D,(t+D)//D*D; v=[-(dm[s][b][1]/dm[s][a][1]-1) for s in syms if s!=p and a in dm[s] and b in dm[s]]; return np.mean(v) if v else np.nan
def ts(v): v=np.asarray(v,float); return v.mean()/(v.std(ddof=1)/math.sqrt(len(v))) if len(v)>2 and v.std()>0 else float("nan")
def stat(q):
    w=q.groupby(q.t_u//(7*D)).net.mean(); return dict(n=len(q),coins=q.perp.nunique(),net=100*q.net.mean(),t_event=ts(q.net),t_week=ts(w),t=min(ts(q.net),ts(w)),median=100*q.net.median(),win=100*(q.net>0).mean(),vs_basket=100*(q.net-q.bk).mean(),t_vs=ts((q.net-q.bk).dropna()))
def judge(q):
    s=stat(q); c=[s["n"]>=40,s["net"]>0,s["t"]>=2,s["vs_basket"]>0]; return ("PASS" if all(c) else "FAIL"),c,s
def f(s): return " ".join(f"{k}={v:.2f}" if isinstance(v,float) else f"{k}={v}" for k,v in s.items())
def run(which):
    ev=pd.read_csv(f"data/events_{which}.csv")
    if which=="B": E.C=os.path.abspath("data/cacheB"); os.makedirs(E.C,exist_ok=True); E._LK=os.path.join(E.C,".rate")
    end=1798156800000 if which=="B" else 1790553600000
    syms=sorted(set(ev.perp)|set(pd.read_csv(CE+"res_unlock.csv",usecols=["sym"]).sym)); dm={}
    for s in syms: dm[s]={x[0]:x for x in E.kl(s,"1d",1788000000000,end)} if which=="B" else E.daily(s)
    R=[]
    for i,x in enumerate(ev.itertuples()):
        r=one(x.perp,int(x.t_u))
        if r: R.append(dict(perp=x.perp,t_u=int(x.t_u),size_pct=x.size_pct,bk=basket(syms,dm,x.perp,int(x.t_u)),**r))
        if i%40==0: print("done",i,"of",len(ev),flush=True)
    R=pd.DataFrame(R); R.to_csv(f"data/result_{which}.csv",index=False); report(R,which,len(ev))
def report(R,which,nev):
    print("SET",which,"priced",len(R),"of",nev,"stopped early",int(R.stopped.sum()))
    if which=="A": v,c,s=judge(R[R.size_pct>=10]); print("VERDICT A",v,c); print(" ",f(s))
    else: q=R[R.size_pct>=1]; s=stat(q); print("CHECK B","not usable" if len(q)<20 else "negative" if s["net"]<=0 else "positive"); print(" ",f(s))
    for m in (1,5,10):
        q=R[R.size_pct>=m]
        if len(q)>2: print(f">={m}%",f(stat(q)),"| log bp %.0f funding %.0f cost %.0f"%(q.log.mean(),q.fund.mean(),q.cost.mean()),"| no best 3 %.2f"%(100*np.sort(q.net)[:-3].mean()),"| coin mean %.2f t %.2f"%(100*q.groupby("perp").net.mean().mean(),ts(q.groupby("perp").net.mean())),"| worst %.0f%%"%(100*q.net.min()),"wiped out",int((q.up>=.99).sum()))
    q=R[R.size_pct>=(10 if which=="A" else 1)]; print("by year",{int(y):(len(g),round(100*g.net.mean(),2)) for y,g in q.groupby(pd.to_datetime(q.t_u,unit="ms").dt.year)})
def old():
    r=pd.read_csv(CE+"res_unlock.csv"); r=r[r.rule=="U1"].copy(); r["perp"]=r.sym; r["bk"]=np.nan; r["net"]=[simple(a,b,a*math.exp((m if m==m else 0)/1e4),u,c) for a,b,m,u,c in zip(r.pe,r.px,r.mae,r.fund,r.cost_10000)]
    for m in(1,5,10): print(f"OLD SET >={m}%",f(stat(r[r.size_pct>=m])))
def synth():
    for lab,mu in(("no effect",0),("5% effect",.05),("8% effect",.08)):
        o=[]
        for s in range(200):
            g=np.random.default_rng(s); n=59; t=np.sort(g.choice(np.arange(43),n))*7*D; b=g.normal(.02,.08,43)[(t//(7*D)).astype(int)]; o.append(judge(pd.DataFrame(dict(perp=[f"c{i%27}" for i in range(n)],t_u=t,net=b-.02+mu+g.normal(0,.17,n),bk=b-.02)))[0])
        print(lab,"pass rate %.0f%%"%(100*np.mean([x=="PASS" for x in o])))
    print("hand check: -10%% price, +0.5%% funding, 0.3%% cost -> %.3f; +120%% spike -> %.3f"%(simple(100,90,101,50,30),simple(100,90,220,50,30)))
if __name__=="__main__": {"synth":synth,"old":old}.get(sys.argv[1],lambda:run(sys.argv[1]))()
