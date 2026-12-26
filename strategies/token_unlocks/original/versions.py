"""Evaluate every saved version of every schedule file -> data/versions.jsonl. No prices."""
import json,subprocess,os,re
from concurrent.futures import ThreadPoolExecutor
G=["git","-C","data/schedules.git"]
def run():
    log=subprocess.run(G+["log","--reverse","--format=@%H %ct","--name-status","--","protocols"],capture_output=True,text=True).stdout; V=[];h=t=None
    for l in log.split("\n"):
        if l.startswith("@"): h,t=l[1:].split(); continue
        p=l.split("\t")
        if len(p)>1: V.append(dict(path=p[-1],h=h,t=int(t),st=p[0][0],old=p[1] if p[0][0]=="R" else None))
    inp=[]
    q="".join(f"{v['h']}:{v['path']}\n" for v in V if v["st"]!="D"); out=subprocess.run(G+["cat-file","--batch"],input=q.encode(),capture_output=True).stdout; i=0
    for n,v in enumerate(V):
        if v["st"]=="D": continue
        j=out.index(b"\n",i); size=int(out[i:j].split()[-1]); src=out[j+1:j+1+size].decode("utf8","ignore"); i=j+2+size
        if v["path"].endswith(".ts"): inp.append(json.dumps(dict(id=n,src=src,now=v["t"])))
    def ev(b): 
        p=subprocess.run(["deno","run","--no-prompt","--no-remote","--no-npm","eval.ts"],input="\n".join(b),capture_output=True,text=True,timeout=100); return p.stdout.split("\n"),p.stderr[-300:]
    R={}
    with ThreadPoolExecutor(4) as ex:
        for o,e in ex.map(ev,[inp[k::8] for k in range(8)]):
            if e.strip(): print("stderr",e)
            for l in o:
                if l.startswith("{"): r=json.loads(l); R[r["id"]]=r
    with open("data/versions.jsonl","w") as f:
        for n,v in enumerate(V): f.write(json.dumps({**v,**R.get(n,{}),"id":n})+"\n")
    bad=[(V[n]["path"],r["error"]) for n,r in R.items() if "error" in r]; print("versions",len(V),"evaluated",len(R),"errors",len(bad)); print(bad[:8])
if __name__=="__main__": run()
