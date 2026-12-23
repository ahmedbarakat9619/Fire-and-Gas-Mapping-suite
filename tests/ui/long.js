// Recognition of a very large drawing: it asks for the part on the screen, tells how far it is and can be cancelled.
// node long.js URL DRAWING.dxf [HUGE [SHOTDIR]]   (HUGE: number of entities from which it asks)
const {chromium}=require('playwright'); const [,,URL_,DXF,LIM,SHOT]=process.argv;
(async()=>{
 const b=await chromium.launch(), p=await b.newPage({viewport:{width:1500,height:900}}), errs=[]; let bad=0; p.on('pageerror',e=>errs.push(e.message));
 const ok=(k,c,i)=>{ if(!c) bad++; console.log((c?'OK   ':'FAIL ')+k+(i===undefined?'':'  '+JSON.stringify(i).slice(0,400)))}, ev=(f,a)=>p.evaluate(f,a), wait=t=>p.waitForTimeout(t);
 if(LIM) await p.route('**/draw',async r=>{ const q=await r.fetch(); await r.fulfill({response:q,body:(await q.text()).replace('HUGE=60000','HUGE='+LIM)})});
 await p.goto(URL_+'draw'); await p.waitForFunction(()=>typeof S!=='undefined'&&S!==null); let t=Date.now();
 await ev(async d=>{ await afterOpen(await api('/api/open',{path:d})); setView('2d')},DXF); console.log('open',Date.now()-t);
 await ev(()=>{ const f=document.querySelector('#uq_ok'); if(f&&f.offsetParent) f.click()}); await wait(400);
 const ask=()=>p.waitForSelector('#ntf [data-n=huge]',{timeout:8000}), idle=()=>p.waitForFunction(()=>getComputedStyle($('prog')).display==='none'&&!SAVING,null,{timeout:240000}), n=()=>ev(()=>S.items.filter(i=>i.candidate).length);
 await ev(()=>{ const c=S.info; V.k*=6; drawNow(); suggestRun()}); await ask(); if(SHOT) await p.screenshot({path:SHOT+'/long_ask.png'});
 t=Date.now(); await p.click('#ntf [data-n=huge] button[data-i="0"]'); await wait(300); await idle(); const part=await n(), box=await ev(()=>onScreen()); console.log('screen only',Date.now()-t);
 ok('only the part on the screen is read',part>0&&await ev(b=>S.items.every(i=>{ const f=i.fp||[]; return !f.length||f.some(q=>q[0]>=b[0]-1&&q[0]<=b[2]+1&&q[1]>=b[1]-1&&q[1]<=b[3]+1)}),box),part);
 await ev(()=>{ suggestRun()}); await ask(); await p.click('#ntf [data-n=huge] button[data-i="1"]'); await p.waitForSelector('#progx',{state:'visible',timeout:60000}); if(SHOT) await p.screenshot({path:SHOT+'/long_prog.png'});
 const said=await ev(()=>$('progt').textContent); t=Date.now(); await p.click('#progx'); await idle(); ok('it tells what it does',/ - /.test(said),said); ok('Cancel ends it and changes nothing',await n()===part,[await n(),part,Date.now()-t]);
 t=Date.now(); await ev(()=>{ suggestRun()}); await ask(); await p.click('#ntf [data-n=huge] button[data-i="1"]'); await wait(300); await idle(); const all=await n(); console.log('whole',Date.now()-t); ok('the whole drawing',all>part,all);
 ok('no page errors',!errs.length,errs); await b.close(); process.exit(bad?1:0);
})().catch(e=>{ console.log('FAIL '+e.stack); process.exit(1)});
