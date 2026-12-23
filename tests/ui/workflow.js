// The whole way of a drawing with real mouse work: pick, shorten, pipe between two lines, walk round an area, 3D, export.
// node workflow.js URL DRAWING.dxf OUTFOLDER JSON [SHOTDIR]   (drawing: make_piping.make_station)
const {chromium}=require('playwright'); const [,,URL_,DXF,OUT,KS,SHOT]=process.argv, K=JSON.parse(KS);
(async()=>{
 const b=await chromium.launch(), p=await b.newPage({viewport:{width:1500,height:900}}), errs=[]; let bad=0; p.on('pageerror',e=>errs.push(e.message)); p.on('response',r=>{ if(r.status()>=400) errs.push('HTTP '+r.status()+' '+r.url())});
 const ok=(k,c,i)=>{ if(!c) bad++; console.log((c?'OK   ':'FAIL ')+k+(i===undefined||c?'':'  '+JSON.stringify(i).slice(0,500)))}, ev=(f,a)=>p.evaluate(f,a), wait=t=>p.waitForTimeout(t), near=(a,b,t=.02)=>Math.abs(a-b)<=t;
 await p.goto(URL_+'draw'); await p.waitForFunction(()=>typeof S!=='undefined'&&S!==null); await ev(async d=>{ await afterOpen(await api('/api/open',{path:d}))},DXF); await wait(300); await ev(async()=>{ setView('2d'); await regLoad(); await ensureGraph()}); await wait(300);
 // plan metres of make_piping.py -> model -> screen
 const O=await ev(()=>{ const s=S.settings, k=S.settings.unit_scale||.001; return [70-s.origin_x*k,30-s.origin_y*k]}), M=(x,y)=>[x+O[0],y+O[1]];
 const px=q=>ev(([x,y])=>{ const r=$('main').getBoundingClientRect(),d=DPR(); return [r.left+sx(x)/d,r.top+sy(y)/d]},q), idle=()=>p.waitForFunction(()=>!BUSY_(),null,{timeout:8000}).catch(()=>{});
 await ev(()=>{ window.BUSY_=()=>window.__n>0; window.__n=0; const f=api; api=async(...a)=>{ __n++; try{ return await f(...a)} finally{ __n--} } });
 const view=async(x0,y0,x1,y1)=>{ await ev(([a,b,c,d])=>{ V.cx=(a+c)/2; V.cy=(b+d)/2; V.k=Math.min(W()/(c-a),H()/(d-b)); draw()},[...M(x0,y0),...M(x1,y1)]); await wait(60)};
 const click=async(q,o)=>{ const s=await px(q); await p.mouse.move(s[0]-4,s[1]-3); await p.mouse.move(...s); await wait(90); await idle(); await p.mouse.click(s[0],s[1],o); await wait(120); await idle(); await wait(60)};
 const drag=async(a,b,mod)=>{ const q=await px(a), r=await px(b); await p.mouse.move(...q); await wait(40); if(mod) await p.keyboard.down(mod); await p.mouse.down(); for(let i=1;i<=4;i++) await p.mouse.move(q[0]+(r[0]-q[0])*i/4,q[1]+(r[1]-q[1])*i/4); await wait(60); await p.mouse.up(); if(mod) await p.keyboard.up(mod); await wait(120); await idle(); await wait(50)};
 const items=()=>ev(()=>S.items.filter(i=>!i.candidate)), last=async()=>{ const l=await items(); return l[l.length-1]||{}}, n=async()=>(await items()).length, said=()=>ev(()=>$('toast').textContent), key=async k=>{ await p.keyboard.press(k); await wait(90); await idle()};
 const pickIt=async id=>{ await ev(async i=>{ await setMode('select'); sel=new Set([i]); renderTable(); draw()},id); await wait(60)}, item=id=>ev(i=>S.items.find(q=>q.id===i),id);
 const grips=()=>ev(()=>gripsOf(gripItem()).map(g=>({t:g.t,k:g.k||'',sg:g.sg,p:[...g.p],end:g.end}))), grip=async(t,f=()=>true)=>(await grips()).find(g=>g.t===t&&f(g)), undoIt=async()=>{ await ev(()=>undo()); await wait(80); await idle()};
 const shot=async k=>{ if(SHOT) await p.screenshot({path:SHOT+'/flow_'+k+'.png'})};

 // ---------------------------------------------------------------- one line, picked once, complete
 await ev(()=>{ $('newcl').value='1.5'; $('newcl').dispatchEvent(new Event('change'))}); await view(-1,-3,9,7); await ev(()=>railTool('pick')); await wait(150);
 const X=K.up, V0=K.valve; await click(M(4.8,.05)); let l=await items(); ok('one click on a short spool = the whole line with its flanges and valve',l.map(i=>i.asset||i.nps).sort().join()==='16",flange,flange,v_check',l.map(i=>i.asset||i.nps)); const P=l.find(i=>i.kind==='run')||{}; await shot('line');
 for(const q of [[4.18,.3],[V0,.1],[X,3],[1,-.1]]) await click(M(...q)); ok('clicking its parts again adds nothing',await n()===4,await n());
 // ---------------------------------------------------------------- shorter from its end, and back
 await pickIt(P.id); const e=await grip('pend',g=>Math.hypot(g.p[0]-M(0,0)[0],g.p[1]-M(0,0)[1])<.1); ok('its open end has a grip',!!e,await grips()); if(e){ await drag(e.p,M(1.5,0)); let q=await item(P.id); const x=Math.min(...q.path.map(v=>v[0])); ok('dragging the end inwards makes it shorter',near(x,M(1.5,0)[0],.05),q.path); ok('the rest of the line stays',await n()===4&&near(q.path.reduce((a,b)=>Math.max(a,b[1]),-1e9),(P.path||[]).reduce((a,b)=>Math.max(a,b[1]),-1e9),.01),q.path); await undoIt(); q=await item(P.id); ok('undo brings it back',near(Math.min(...q.path.map(v=>v[0])),M(0,0)[0],.02),q.path)}
 // ---------------------------------------------------------------- the pipe between two lines
 await view(3,-1.5,7,.5); await ev(()=>setMode('pipe2e')); await wait(100); await click(M(4.8,-.6+.03)); await click(M(4.9,-.6-.03)); { const i=await last(); ok('two clicks = the 2" pipe between the lines',i.nps==='2"'&&Math.abs(Math.hypot(i.path[0][0]-i.path[i.path.length-1][0],i.path[0][1]-i.path[i.path.length-1][1])-2.7)<.03,[i.nps,i.path,await said()])}
 // ---------------------------------------------------------------- walk round a closed area
 const z=K.top, C=[[X-1.1,z],[X-1.1,z+3],[X+1.1,z+3],[X+1.1,z]]; await view(X-2.5,z-1.5,X+2.5,z+4); await ev(()=>setMode('walk')); await wait(100); const n0=await n(); for(const c of C) await click(M(...c)); await click(M(...C[0])); if(await n()===n0){ await key('Enter'); await wait(300); await idle()}
 { const i=await last(), A=await ev(p=>Math.abs(p.reduce((s,a,k)=>{ const b=p[(k+1)%p.length]; return s+a[0]*b[1]-b[0]*a[1]},0)/2),i.pts||[]); ok('walking round it gives exactly the area',await n()===n0+1&&near(A,2.2*3,.02),[A,i.pts,await said()])} await shot('walk');
 // ---------------------------------------------------------------- 3D and export into the chosen folder
 await ev(()=>setView('split')); await wait(900); ok('the 3D model has every part',await ev(()=>S.items.filter(i=>!i.candidate&&i.include).length)===6); await shot('split'); await ev(()=>setView('2d'));
 await ev(()=>doExport()); await p.waitForFunction(()=>S.last_export||/xport(ed|ing)/.test($('toast').textContent),null,{timeout:20000}).catch(()=>{}); await idle(); await wait(300); const fs=require('fs'), F=fs.existsSync(OUT)?fs.readdirSync(OUT):[]; ok('the export is in the folder of the dialog',F.some(f=>/3D/i.test(f)&&/dxf$/i.test(f))&&F.length>=4,[F,await said()]);
 await ev(()=>doExport(true)); await idle(); ok('again without asking',(fs.existsSync(OUT)?fs.readdirSync(OUT):[]).length>=F.length);
 ok('no page or server errors',!errs.length,errs);
 console.log(bad?bad+' FAILED':'ALL OK'); await b.close(); process.exit(bad?1:0);
})().catch(e=>{ console.log('FAIL crashed '+e.message); process.exit(1)});
