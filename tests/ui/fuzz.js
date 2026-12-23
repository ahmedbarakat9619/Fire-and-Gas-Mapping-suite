// Many edits in any order, some at the same time: the page, the server and the file on the disk always hold the same drawing.
//   node fuzz.js URL DXF PART(seed) ...
const {chromium}=require('playwright'); const [,,URL_,DXF,SEED]=process.argv;
(async()=>{
 const b=await chromium.launch(); const p=await b.newPage({viewport:{width:1300,height:800}}); const errs=[]; let bad=0;
 p.on('pageerror',e=>errs.push(e.message)); p.on('response',r=>{ if(r.status()>=500) errs.push(r.status()+' '+r.url())});
 const ok=(k,c,i)=>{ if(!c) bad++; console.log((c?'OK   ':'FAIL ')+k+(c?'':'  '+JSON.stringify(i).slice(0,900)))};
 // a large drawing: the answer to a command comes later than the automatic save
 await p.route('**/api/edit',async r=>{ const a=await r.fetch(); await new Promise(z=>setTimeout(z,Math.random()*700)); await r.fulfill({response:a})});
 await p.goto(URL_+'draw'); await p.waitForFunction(()=>typeof S!=='undefined'&&S!==null);
 const r=await p.evaluate(async([dxf,seed])=>{
  let q=+seed||1; const rnd=()=>(q=(q*1103515245+12345)%2147483648)/2147483648, pick=l=>l[Math.floor(rnd()*l.length)], sleep=ms=>new Promise(r=>setTimeout(r,ms)), log=[], out=[]; let run=[];
  await afterOpen(await api('/api/open',{path:dxf})); const I=o=>Object.assign(blank(o.kind,o.cls),o); let n=0;
  const box=()=>{ const x=rnd()*30,y=rnd()*20,w=1+rnd()*4,h=1+rnd()*4; return I({id:'N'+(++n),kind:'prism',cls:pick(['equipment','building','wall']),name:'N'+n,pts:[[x,y],[x+w,y],[x+w,y+h],[x,y+h]],z0:0,z1:1+rnd()*4})};
  const pipe=()=>{ const x=rnd()*30,y=rnd()*20; return I({id:'N'+(++n),kind:'run',cls:'pipe',name:'P'+n,od:.2,path:[[x,y,1],[x+5,y,1],[x+5,y+4,1]],bend:0})};
  const live=()=>S.items.filter(i=>i.include), some=k=>{ const l=live(),o=new Set(); for(let i=0;i<k&&l.length;i++) o.add(pick(l).id); return [...o]};
  const A={add:()=>{HIST.mark('Draw'); S.items.push(rnd()<.6?box():pipe()); changed(); queueSave()},
   child:()=>{ const l=live().filter(i=>i.kind==='prism'); if(!l.length) return; const m=pick(l), a=m.pts[0]; HIST.mark('Draw'); const c=box(); c.pts=[[a[0]+.2,a[1]+.2],[a[0]+.7,a[1]+.2],[a[0]+.7,a[1]+.7],[a[0]+.2,a[1]+.7]]; c.parent=m.id; c.mode=pick(['hole','on']); S.items.push(c); changed(); queueSave()},
   height:()=>{ for(const id of some(2)){ const i=S.items.find(i=>i.id===id); HIST.mark('Height'); i.z1=+(i.z0+1+rnd()*5).toFixed(2)} changed(); queueSave()},
   name:()=>{ const id=some(1)[0]; if(!id) return; HIST.mark('Name'); S.items.find(i=>i.id===id).name='R'+Math.floor(rnd()*99); changed(); queueSave()},
   del:()=>{ sel=new Set(some(1)); delSel()}, undo:()=>undo(), redo:()=>redo(),
   offset:()=>editCmd('offset',{d:.3},some(1)), array:()=>editCmd('array',{kind:'rect',nx:2,ny:1,dx:6,dy:0},some(1)), flip:()=>editCmd('flip',{},some(1)), simplify:()=>editCmd('simplify',{tol:.05},some(2)),
   align:()=>editCmd('align',{how:'left'},some(3)), join:()=>editCmd('join',{},some(2)), flush:()=>flushSave(), order:()=>{ HIST.mark('Order'); S.items.reverse(); changed(); queueSave()}};
  const K=Object.keys(A), strip=o=>{ const {fp,...r}=o; return r}, canon=l=>l.map(i=>{ const o={}; for(const k of Object.keys(i).sort()) if(k!=='fp') o[k]=i[k]; return JSON.stringify(o)});
  for(let i=0;i<6;i++) A.add();
  const T0=performance.now();
  for(let i=0;performance.now()-T0<32000&&i<260;i++){ const k=pick(K); log.push(k); const w=Promise.resolve().then(A[k]).catch(e=>{ if(!(e&&e.error)) out.push(k+': '+(e&&e.message||e))}); run.push(w); if(rnd()<.5) await w; if(rnd()<.3) await sleep(rnd()*450);
   if(i%20===19){ await Promise.all(run); run=[]; while(CMDN) await CMDW; await sleep(0); await flushSave(); while(SAVING) await SAVING; const s=await api('/api/state'); const a=canon(S.items), c=canon(s.items); if(a.length!==c.length||a.some((x,j)=>x!==c[j])){ const j=a.findIndex((x,j)=>x!==c[j]); out.push('step '+i+' '+log.slice(-20).join()+' PAGE '+(a[j]||'none').slice(0,300)+' SERVER '+(c[j]||'none').slice(0,300)); break} } }
  await Promise.all(run); while(CMDN) await CMDW; const last=S.items[0]; if(last){ last.note='last edit'; queueSave()} const before=canon(S.items); await afterOpen(await api('/api/open',{path:dxf})); const after=canon(S.items); return {out,steps:log.length,n:before.length,same:before.length===after.length&&before.every((x,j)=>x===after[j]),diff:[before.find((x,j)=>x!==after[j]),after.find((x,j)=>x!==before[j])]}},[DXF,SEED]);
 ok(`page and server hold the same after ${r.steps} edits (${r.n} items)`,!r.out.length,r.out); ok('and so does the file on the disk',r.same,r.diff); ok('no errors on the page',!errs.length,errs.slice(0,5));
 console.log(bad?bad+' FAILED':'ALL PASSED'); await b.close(); process.exit(bad?1:0)})().catch(e=>{ console.log('FAIL '+e.message); process.exit(1)});
