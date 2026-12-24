// Opens every generated stress drawing in the real page.  node stress.js URL LIST.json [SHOTDIR]
//   LIST: [[path, name, {layer: colour}, {name: box}, [layer names]], ...]
// The lines must be there, painted in the three themes, and pure white / black layers must differ from the paper.
const {chromium}=require('playwright'), fs=require('fs'); const [,,URL_,LIST,SHOT]=process.argv;
(async()=>{
 const b=await chromium.launch(), p=await b.newPage({viewport:{width:1440,height:900}}), errs=[]; let bad=0;
 p.on('pageerror',e=>errs.push('PAGE '+e.message)); p.on('console',m=>{ if(m.type()==='error') errs.push('CONSOLE '+m.text())}); p.on('response',r=>{ if(r.status()>=400) errs.push('HTTP '+r.status()+' '+r.url())}); p.on('dialog',d=>{ errs.push('DIALOG '+d.message()); d.accept()});
 const ok=(k,c,i)=>{ if(!c) bad++; console.log((c?'OK   ':'FAIL ')+k+(i===undefined||c?'':'  '+JSON.stringify(i).slice(0,400)))};
 await p.goto(URL_+'draw'); await p.waitForFunction(()=>typeof S!=='undefined'&&S!==null,null,{timeout:15000});
 for(const [path,name,colours,boxes,layers] of JSON.parse(fs.readFileSync(LIST,'utf8'))){
  await p.evaluate(async d=>{ await afterOpen(await api('/api/open',{path:d}))},path); await p.waitForTimeout(250);
  const notes=await p.evaluate(()=>[(S.info.warnings||[]).some(w=>w.code==='units'),!!($('ntf').querySelector('[data-n=units]')||$('askd')&&$('askd').querySelector('.uql')),(S.info.warnings||[]).some(w=>['unread','xref','hatch','stray'].includes(w.code)),!!$('ntf').querySelector('[data-n=file]')]); ok(name+': the messages belong to this drawing',notes[0]===notes[1]&&notes[2]===notes[3],notes);
  const names=await p.evaluate(()=>[G.polys.length,...G.layers]); ok(name+': lines in the page',names[0]>0,names[0]);
  if(layers.length) ok(name+': layer names',layers.every(l=>names.includes(l)),names);
  for(const t of ['dark','light','blue']){
   const r=await p.evaluate(async([t,colours,boxes])=>{ setTheme(t); PREF.cad=true; drawNow(); await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
    const lum=(r,g,b)=>{ const f=v=>{ v/=255; return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)}; return .2126*f(r)+.7152*f(g)+.0722*f(b)}, h=hexRgb(THM.cv).map(v=>v*255), bg=lum(...h), C=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    const best=(x0,y0,w,hh)=>{ const d=UCTX.getImageData(x0,y0,w,hh).data; let m=1,n=0; for(let i=0;i<d.length;i+=4){ const a=d[i+3]/255; if(a<.05) continue; const c=C(lum(...[0,1,2].map(k=>d[i+k]*a+h[k]*(1-a))),bg); if(c>1.3) n++; if(c>m) m=c} return [m,n]};
    const out={ink:best(0,0,UCTX.canvas.width,UCTX.canvas.height)[1]};
    for(const l in colours){ const q=boxes[l]; out[l]=best(Math.round(sx(q[0]))-2,Math.round(sy((q[1]+q[3])/2))-2,5,5)[0]} return out},[t,colours,boxes]);
   ok(name+': painted, '+t,r.ink>200,r.ink); for(const l in colours) ok(name+': '+l+' '+colours[l]+' is visible, '+t+' ('+r[l].toFixed(1)+':1)',r[l]>=2.5,r[l]);
   if(SHOT&&t==='dark') await p.screenshot({path:SHOT+'/stress_'+name.replace(/\W+/g,'_')+'.png'});
  }
 }
 ok('no page errors, no dialogs',!errs.length,errs); await b.close(); process.exit(bad?1:0);
})().catch(e=>{ console.log('FAIL '+e.stack); process.exit(1)});
