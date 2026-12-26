// Runs old schedule files with NO permissions (no network, files, env). stdin: JSON lines {id, src}; stdout: JSON lines with sections.
// Anything that needs the network is marked dynamic and never called.
const P:any={year:31556926,month:2629743,week:604800,day:86400,hour:3600,minute:60};
for(const k of ["year","month","week","day"]) P[k+"s"]=(n:number)=>P[k]*n;
const s2t=(d:string,f="YYYY/MM/DD")=>{const g=f.toLowerCase();const p=(c:string)=>{let r=d.substring(g.indexOf(c),g.lastIndexOf(c)+1);if("dm".includes(c)&&r.length==1)r="0"+r;if(c=="y"&&r.length==2)r="20"+r;return r};return Math.floor(Date.parse(`${p("y")}-${p("m")}-${p("d")}T00:00:00.000Z`)/1000)};
const nt=(t:any,f?:string)=>typeof t=="number"?t:(f?s2t(t,f):Math.floor(new Date(t).getTime()/1000));
const lin=(a:any,b:any,q:number,f?:string)=>({type:"linear",start:nt(a,f),end:nt(b,f),amount:q});
const real:any={periodToSeconds:P,stringToTimestamp:s2t,normalizeTime:nt,readableToSeconds:(d:string)=>Math.floor(new Date(d).getTime()/1000),
 manualCliff:(a:any,q:number,f?:string)=>({type:"cliff",start:nt(a,f),amount:q}),manualStep:(a:any,d:any,n:number,q:number,f?:string)=>({type:"step",start:nt(a,f),stepDuration:nt(d,f),steps:n,amount:q}),manualLinear:lin,
 manualLog:(a:any,b:any,q:number,pl:number,pd:number,conv=true,first?:number,f?:string)=>{let r:any[]=[],s=nt(a,f),n=(nt(b,f)-s)/pl,w=100,sum=0;for(let i=1;i<n;i++){const x=first&&i==1?q*first/100:w*(1-pd/100);r.push(lin(s,s+pl,x));sum+=x;w=x;s+=pl}return conv?r.map(z=>({...z,amount:z.amount*q/sum})):r}};
globalThis.addEventListener("unhandledrejection",(e:any)=>e.preventDefault());let clock=0; real.unixTimestampNow=()=>clock;
const DYN=()=>({type:"dynamic"});
(globalThis as any).__real=real;(globalThis as any).__dyn=new Proxy({}, {get:()=>DYN});
const fix=(s:string)=>s.replace(/import\s+(type\s+)?([\w\s{},*$]+?)\s+from\s+["']([^"']+)["'];?/g,(_,ty,names,mod)=>{
  if(ty||/types\//.test(mod))return ""; const src=/adapters\/manual$|utils\/time$/.test(mod)?"__real":"__dyn"; const m=names.match(/\{([\s\S]*)\}/); let o="";
  if(m)for(const n of m[1].split(",").map((x:string)=>x.trim()).filter(Boolean)){const [a,b]=n.replace(/^type\s+/,"").split(/\s+as\s+/);o+=`const ${b||a}:any=(globalThis as any).${src}[${JSON.stringify(a)}]??(globalThis as any).__dyn.x;`}
  const d=names.replace(/\{[\s\S]*\}/,"").replace(/,/g,"").replace(/\*\s+as/,"").trim(); if(d)o+=`const ${d}:any=(globalThis as any).__dyn.x;`; return o});
const walk=(v:any,o:any)=>{if(v==null)return;if(Array.isArray(v))v.forEach(x=>walk(x,o));else if(typeof v=="object"&&["cliff","step","linear"].includes(v.type)&&!(v instanceof Promise))o.items.push(v);else o.dyn=true};
const t=await new Response(Deno.stdin.readable).text(); const enc=new TextEncoder();
for(const l of t.split("\n")){ if(!l)continue; const {id,src,now}=JSON.parse(l); let r:any={id};
  try{clock=now; const b=enc.encode(fix(src)); let bin="";b.forEach(c=>bin+=String.fromCharCode(c)); const m=(await import("data:application/typescript;base64,"+btoa(bin))).default;
    r.token=m.meta?.token; r.categories=m.categories; r.sections={}; for(const k of Object.keys(m)){if(["meta","categories","documented"].includes(k))continue;const o={items:[] as any[],dyn:false};walk(m[k],o);r.sections[k]=o}}
  catch(e){r.error=String(e).slice(0,160)} console.log(JSON.stringify(r)); }
