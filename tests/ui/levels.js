// Pipes drawn in 3D, made with real clicks in the page.  node levels.js URL DRAWING.dxf [SHOTDIR]   (drawing: tests/test_pipe_levels.py)
const {chromium}=require('playwright'); const [,,URL_,DXF,SHOT]=process.argv;
(async()=>{
 const b=await chromium.launch(), p=await b.newPage({viewport:{width:1500,height:900}}), errs=[]; let bad=0; p.on('pageerror',e=>errs.push(e.message)); p.on('response',r=>{ if(r.status()>=400) errs.push('HTTP '+r.status()+' '+r.url())});
 const ok=(k,c,i)=>{ if(!c) bad++; console.log((c?'OK   ':'FAIL ')+k+(i===undefined||c?'':'  '+JSON.stringify(i).slice(0,500)))}, ev=(f,a)=>p.evaluate(f,a), wait=t=>p.waitForTimeout(t);
 await p.goto(URL_+'draw'); await p.waitForFunction(()=>typeof S!=='undefined'&&S!==null); await ev(async d=>{ await afterOpen(await api('/api/open',{path:d}))},DXF); await wait(300);
 await ev(async()=>{ await setSettings({units:'mm'}); setView('2d'); fit()}); await wait(400);
 // place in the drawing (metres from its corner) -> screen
 const O=await ev(()=>{ const s=S.settings; return [50-s.origin_x/1000,20-s.origin_y/1000]});
 const at=async(x,y)=>{ const q=await ev(([x,y])=>{ const r=$('main').getBoundingClientRect(); return [r.left+sx(x),r.top+sy(y)]},[x+O[0],y+O[1]]); await p.mouse.move(q[0]-3,q[1]); await p.mouse.move(...q); await p.mouse.click(...q); await wait(450)};
 const last=()=>ev(()=>{ const i=S.items[S.items.length-1]; return i?{n:S.items.length,kind:i.kind,z:i.path.map(q=>q[2]),pz:i.z,note:i.note,layer:i.layer}:{n:0}}), said=()=>ev(()=>$('toast').textContent), rng=z=>[Math.min(...z),Math.max(...z)].join();
 await ev(()=>{ if(!PREF.adv) advToggle(); return setMode('cline')}); await wait(400); await ev(()=>{ $('newcl').value='1.7'}); ok('option is offered and on',await ev(()=>$('lzdwg').offsetParent!==null&&$('zdwg').checked));
 await at(12,0); let i=await last(); ok('sloping pipe',i.n===1&&rng(i.z)==='2.4,3',i); ok('the message says where the height is from',/2\.40 to 3\.00 m from the drawing/.test(await said()),await said());
 await at(3,5); i=await last(); ok('riser',i.z.length===4&&rng(i.z)==='1,4',i);
 for(const z of [3,4.5,6]){ await at(9,20); i=await last(); ok('tier '+z,rng(i.z)===z+','+z,i)}
 await at(3,25); i=await last(); ok('stops where the height jumps, and says so',rng(i.z)==='2,2'&&/no riser/.test(await said()),[i,await said()]);
 await at(6,50); i=await last(); ok('line at Z = 0: the typed height',rng(i.z)==='1.7,1.7'&&/as typed/.test(await said()),[i,await said()]);
 await ev(()=>{ $('zdwg').click()}); await at(3,30); i=await last(); ok('switched off: the typed height',rng(i.z)==='1.7,1.7',i); await ev(()=>{ $('zdwg').click()});
 await ev(()=>setMode('tpipe')); await at(12,40); i=await last(); ok('double-line pipe',rng(i.z)==='2.5,3',[i,await said()]);
 await ev(()=>setMode('cline')); await at(6,55); i=await last(); ok('stray line far below ground is pointed out',rng(i.z)==='-6.263,-6.263'&&/BELOW GROUND/.test(await said()),[i,await said()]);
 if(SHOT){ await ev(()=>{ setMode('select'); setView('split')}); await wait(900); await p.screenshot({path:SHOT+'/levels.png'}); await ev(()=>setView('2d')); await wait(300)}
 // drawing lines -> pipe, in the Convert panel
 await ev(async()=>{ setMode('select'); sel.clear(); S.items=[]; changed(); await flushSave(); const j=await api('/api/select',{how:'box',x0:-1e4,y0:-1e4,x1:1e4,y1:1e4,crossing:true}); const s=await api('/api/select',{how:'by_layer',ids:[j.ids[0]]}); DSEL=new Set(s.ids); (PREF.cvt=PREF.cvt||{}).type='pipe_run'; await regLoad(); dselChanged()}); await wait(500);
 ok('Convert offers it',await ev(()=>!!$('cv_lv')&&$('cv_lv').checked)); await ev(()=>cvtGo()); await wait(500); i=await last(); ok('converted with its height',i.kind==='run'&&rng(i.z)==='2.4,3',[i,await said()]);
 await ev(()=>{ document.activeElement.blur()}); await p.keyboard.press('Control+z'); await wait(400); ok('undo',(await last()).n===0);
 ok('no page errors',!errs.length,errs); await b.close(); process.exit(bad?1:0);
})().catch(e=>{ console.log('FAIL '+e.stack); process.exit(1)});
