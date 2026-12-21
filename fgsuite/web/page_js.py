# JavaScript of the plan view: state, trace tools (pick inside / walk edge / closed entity / box / split / level
# text), pipes, leaks, tables, undo. Embedded in page.py (no external files).
JS_MAIN = r"""
const $=id=>document.getElementById(id);
const DPR=()=>window.devicePixelRatio||1;
const ROLE_COL={auto:'#7d8a96',piping:'#4dabf7',equipment:'#ffa94d',building:'#343a40',structure:'#adb5bd',annotation:'#d0d5da',hide:'#ffffff'};
const NPS={'1/2"':0.0213,'3/4"':0.0267,'1"':0.0334,'1-1/2"':0.0483,'2"':0.0603,'3"':0.0889,'4"':0.1143,'6"':0.1683,'8"':0.2191,'10"':0.2731,'12"':0.3239,'14"':0.3556,'16"':0.4064,'18"':0.4572,'20"':0.508,'24"':0.6096,'30"':0.762,'36"':0.9144};
const PRE={building:'BLD',equipment:'EQ',structure:'ST',slab:'SL',pit:'PIT',roof:'RF',custom:'CU',vessel:'VS',pipe:'P',valve:'V'};
const SHAPE_LBL={prism:'extrusion (any outline)',vcyl:'vertical cylinder',hcyl:'horizontal cylinder',sphere:'sphere',riser:'vertical pipe / riser'};
const MODE_LBL={solid:'-',stack:'on top of',raise:'step of',hole:'hole in'};
const SNAP_MODES=['window','origin','walk','box','split','pipe','measure','pipe2e','route','move','copy','rotate'];
let S=null,G=null,TX=[],V={cx:0,cy:0,k:1},mode='pan',view='2d',sel=new Set(),drag=null,mouse=null,curTab='surf',geoBB=null,saveT=null;
let draft=[],batches=[],hover=null,snapRes=null,chainsPv=null,chainIdx=0,pipeP1=null,splitT=null,graph=null,graphBusy=null,justDragged=false,CLS_COL={};
let UNDO=[],REDO=[]; var THM={cv:'#fff',ink:'#18212b',mute:'#66768a',sel:'#000',cv3:[.96,.97,.98]}, HIDE=new Set();
let route=[],xform=null,lastRow=null;
const cv=$('cv'),ctx=cv.getContext('2d');

function toast(t,err){const e=$('toast');e.textContent=t;e.className=err?'err':'';e.style.display='block';clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',err?9000:3500)}
async function api(path,body,raw){
  const o=body===undefined?{}:{method:'POST',body:raw?body:JSON.stringify(body)};
  const r=await fetch(path,o); const j=await r.json();
  if(!r.ok||j.error){toast((j.error||'error')+(j.trace?'\n'+j.trace.split('\n').slice(-3).join('\n'):''),true);throw j}
  return j}
function setState(j){S=j; CLS_COL=Object.assign({},j.cls_color||{}); for(const it of (S.items||[])) it.fp=it.fp||fpOf(it); refreshSide(); renderTable(); draw(); if(view!=='2d') mesh3dLater()}
function invalidateGraph(){graph=null;graphBusy=null;hover=null;snapRes=null}
async function loadGeo(fitView){ if(!S||!S.open) return; G=await api('/api/geometry'); TX=(await api('/api/texts')).texts; computeBB(); if(fitView) fit(); draw(); try{ if(window.parent!==window) window.parent.postMessage({type:'drawing-changed'},location.origin)}catch(e){} }
function computeBB(){let x0=1e18,y0=1e18,x1=-1e18,y1=-1e18;for(const [l,f] of G.polys){for(let i=0;i<f.length;i+=2){const x=f[i],y=f[i+1];if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y}}geoBB=[x0,y0,x1,y1]}
async function ensureGraph(){ if(graph) return graph; if(graphBusy) return graphBusy; if(!S||!S.open) return null;
  guide('Building the trace graph of the window ... (once per window / layers / tolerances)');
  graphBusy=api('/api/trace/build',{}).then(j=>{graph=j;graphBusy=null;const s=j.stats;
    $('gstats').innerHTML=`${s.segments} segments &rarr; ${s.nodes} nodes, ${s.faces} closed areas, <b>${s.closures}</b> gaps closed (magenta) &middot; built in ${j.build_s} s`;
    setGuide();draw();return j}).catch(e=>{graphBusy=null;throw e}); return graphBusy}

// ---------------------------------------------------------------- steps / side panel
function openStep(n){for(let i=1;i<=7;i++)$('st'+i).classList.toggle('open',i===n)}
function frameDone(){const w=S.settings.window;return !!(w&&w.length)}
const EMBED=window.parent!==window;
async function toStudy(){ await flushSave(); window.parent.postMessage({type:'to-study'},location.origin)}
async function init(){ if(EMBED){ const x=document.querySelector('header button.x'); if(x) x.style.display='none'; $('tostudy').style.display=''} const j=await api('/api/state'); setState(j); if(j.open){await loadGeo(true); openStep(S.items.length||frameDone()?4:2)}
  $('newnps').innerHTML=Object.keys(NPS).map(k=>`<option ${k=='2"'?'selected':''}>${k}</option>`).join(''); setMode('pan')}
async function afterOpen(j){ undoReset(); invalidateGraph(); setState(j); await loadGeo(true); openStep(S.items.length||frameDone()?4:2); toast('Opened '+j.name+(S.items.length?' - previous work restored':''))}
async function browseDxf(){ try{ const r=await fetch('/study/pick',{method:'POST',body:JSON.stringify({kind:'open',title:'Open drawing (DXF)',filters:[['AutoCAD DXF','*.dxf']]})}); const j=await r.json();
  if(!j.native){ toast('Type or paste the full path of the DXF, or use "or upload" below.'); $('path').focus(); return} if(j.path){ $('path').value=j.path; openPath()} }catch(e){} }
async function openPath(){ afterOpen(await api('/api/open',{path:$('path').value}))}
async function upload(inp){ const f=inp.files[0]; if(!f) return; const buf=await f.arrayBuffer(); toast('Uploading '+f.name+' ...');
  afterOpen(await api('/api/upload?name='+encodeURIComponent(f.name),buf,true))}
async function setSettings(d){ await flushSave(); const j=await api('/api/settings',d); invalidateGraph(); setState(j); if('units' in d||'rot_deg' in d||'roles' in d) await loadGeo(true)}
async function clearWindow(){ await flushSave(); invalidateGraph(); setState(await api('/api/window',{clear:true})); await loadGeo(true)}
async function loadSession(){ undoReset(); invalidateGraph(); setState(await api('/api/session/load',{path:$('sesspath').value})); await loadGeo(true); openStep(4)}
async function saveTol(){ await flushSave(); const sn=+$('tsnap').value/1000, gp=+$('tgap').value/1000; if(!(sn>0)) return toast('Snap must be > 0',true);
  invalidateGraph(); setState(await api('/api/settings',{defaults:{trace_snap:sn,trace_gap:gp,trace_ignore_piping:$('tpipe').checked?1:0}})); await ensureGraph(); toast('Trace graph rebuilt')}
function clsDefaults(){ const c=$('newcls').value.trim(), d=S?S.defaults:{}; const h={equipment:d.equipment_h,building:d.building_h,structure:d.structure_h,slab:d.slab_h,pit:d.pit_depth,roof:d.roof_h,custom:d.custom_h}[c];
  if(h!==undefined){$('newh').value=(+h).toFixed(2)} $('newz0').value=c==='pit'?(-(+h||1)).toFixed(2):'0'}
function refreshSide(){
  if(!S||!S.open){ $('info').innerHTML='Work folder: <b>'+(S?S.workdir:'')+'</b>'; return}
  $('hdrfile').textContent='\u200e'+S.source;$('hdrfile').title=S.source;
  const i=S.info; $('info').innerHTML=`<b>${esc(S.name)}</b><br>DXF ${i.dxfversion} &middot; $INSUNITS: ${i.insunits} &middot; ${i.n_entities} entities &middot; ${Object.keys(i.layers).length} layers`;
  $('units').innerHTML=S.units_all.map(u=>`<option ${u==S.settings.units?'selected':''}>${u}</option>`).join('');
  $('rot').value=S.settings.rot_deg||0; $('unitsWhy').textContent=i.units_reason;
  const w=S.settings.window; $('frame').innerHTML=`Origin (drawing units): <b>${(+S.settings.origin_x).toFixed(1)}, ${(+S.settings.origin_y).toFixed(1)}</b><br>Window: <b>${w&&w.length?w.map(v=>(+v).toFixed(0)).join(', '):'whole drawing'}</b>`;
  const lay=Object.keys(S.roles).sort(); $('layers').innerHTML=lay.map(l=>`<tr><td title="${esc(l)}"><span class="dot" style="background:${ROLE_COL[S.roles[l]]}"></span>${esc(l)}</td><td>${S.info.layers[l]||''}</td><td><select data-layer="${esc(l)}" onchange="setRole(this.dataset.layer,this.value)">${S.roles_all.map(r=>`<option ${r==S.roles[l]?'selected':''}>${r}</option>`).join('')}</select></td></tr>`).join('');
  { const all=[...new Set([...(S.classes||[]),'vessel','pipe',...S.items.map(i=>i.cls)])]; $('clslist').innerHTML=all.map(c=>`<option value="${esc(c)}">`).join(''); if(!$('newcls').value){$('newcls').value='equipment';clsDefaults()} }
  for(const k of ['pipe_cl_z','min_vessel_r']){const e=$('df_'+k); if(e&&document.activeElement!==e) e.value=S.defaults[k]}
  if(document.activeElement!==$('tsnap')) $('tsnap').value=(S.defaults.trace_snap*1000).toFixed(1);
  if(document.activeElement!==$('tgap')) $('tgap').value=(S.defaults.trace_gap*1000).toFixed(0);
  $('tpipe').checked=(S.defaults.trace_ignore_piping===undefined?1:+S.defaults.trace_ignore_piping)>=0.5;
  $('outdir').value=S.out_dir||'';
  const surf=S.items.filter(x=>isSurf(x)&&!x.candidate), pipes=S.items.filter(x=>isPipe(x)&&!x.candidate), cand=S.items.filter(x=>x.candidate);
  $('counts').textContent=`${surf.filter(x=>x.include).length} surfaces · ${pipes.filter(x=>x.include).length} pipes/valves · ${S.leaks.filter(l=>l.confirmed).length} leaks · ${cand.length} candidates`;
  $('tb_cand').textContent=`Candidates${cand.length?' ('+cand.length+')':''}`;
  const done=(n,ok,txt)=>{$('st'+n).classList.toggle('done',!!ok);$('st'+n+'s').textContent=txt||''};
  done(1,S.open,S.name); done(2,frameDone(),frameDone()?'window set':''); done(3,true,'');
  done(4,surf.length,surf.length?surf.length+' surfaces':''); done(5,pipes.length||S.leaks.length,pipes.length?pipes.length+' pipes':''); done(6,false,'');
  done(7,S.last_export&&S.last_export.ok,S.last_export?(S.last_export.ok?'exported':'check!'):'');
  const leg=Object.entries(CLS_COL).filter(([k])=>!['pipe','valve'].includes(k)||true).map(([k,c])=>`<div><span style="background:${c}"></span>${k}</div>`).join('');
  $('legend').innerHTML=leg+'<div><span style="border:1.5px dashed #9c36b5"></span>candidate</div><div><span style="background:#e64980"></span>closed gap</div><div><span style="background:#c92a2a;border-radius:50%"></span>leak</div>';
  if(S.last_export) showExport(S.last_export);
}
async function setRole(l,r){ const roles={};roles[l]=r; await setSettings({roles}) }
async function suggestRun(){ if(!S||!S.open) return toast('Open a DXF first',true); snapshot(); await flushSave();
  await api('/api/settings',{defaults:{pipe_cl_z:+$('df_pipe_cl_z').value,min_vessel_r:+$('df_min_vessel_r').value}}); toast('Suggesting ...');
  const j=await api('/api/suggest',{}); setState(j); const r=j.recognition;
  $('recsum').innerHTML=Object.entries(r).map(([k,v])=>`${k}: <b>${v}</b>`).join(' · '); tab('cand'); toast(r.candidates+' candidates - accept the good ones in the Candidates tab')}
async function doExport(){ toast('Exporting ...'); await flushSave(); const j=await api('/api/export',{out_dir:$('outdir').value}); setState(j); toast(j.export.ok?'Export OK - all DXF checks passed':'Export finished with DXF check problems',!j.export.ok)}
function showExport(r){ const f=r.files, c=r.checks; const link=(k,t)=>f[k]?`<div><a href="/api/file?path=${encodeURIComponent(f[k])}" target="_blank">${t}</a></div>`:'';
  const chk=k=>c[k]?(c[k].ok?'<span class="badge ok">DXF check OK</span>':`<span class="badge bad">check: ${esc(JSON.stringify(c[k]))}</span>`):'';
  $('exp').innerHTML=link('2d_dxf','2D local DXF')+chk('2d')+link('3d_dxf','3D obstructions DXF')+chk('3d')+` <span class="kv">${c['3d']?c['3d'].items+' items, '+c['3d'].faces+' faces':''}</span>`+link('xlsx','Detect3D items (xlsx)')+link('csv','Items CSV')+link('png','Overlay check (PNG)')+link('session','Session JSON')+`<div class="kv">Folder: ${esc(S.out_dir)}</div>`}
async function closeTool(){ if(!confirm('Save the session and close the local tool?')) return; try{await flushSave()}catch(e){}
  try{await fetch('/api/shutdown',{method:'POST',body:'{}'})}catch(e){} $('closed').style.display='flex'}
function esc(t){return String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}

// ---------------------------------------------------------------- view / canvas
function resize(){const r=$('v2').getBoundingClientRect(); if(!r.width) return; cv.width=r.width*DPR(); cv.height=r.height*DPR(); draw(); if(window.gl3dResize) gl3dResize()}
window.addEventListener('resize',resize);
const W=()=>cv.width, H=()=>cv.height;
const sx=x=>(x-V.cx)*V.k+W()/2, sy=y=>H()/2-(y-V.cy)*V.k;
const wx=px=>(px-W()/2)/V.k+V.cx, wy=py=>(H()/2-py)/V.k+V.cy;
function fit(){ if(!geoBB) return; let [x0,y0,x1,y1]=geoBB; if(G&&G.window){const xs=G.window.map(p=>p[0]),ys=G.window.map(p=>p[1]);x0=Math.min(...xs);x1=Math.max(...xs);y0=Math.min(...ys);y1=Math.max(...ys)}
  V.cx=(x0+x1)/2;V.cy=(y0+y1)/2;V.k=Math.min(W()/((x1-x0)||1),H()/((y1-y0)||1))*0.92;draw()}
function setView(v){view=v; for(const [id,k] of [['vt2','2d'],['vts','split'],['vt3','3d']]) $(id).classList.toggle('on',v===k);
  const w0=cv.width; $('v2').style.display=v==='3d'?'none':'block'; $('v3').style.display=v==='2d'?'none':'block'; resize(); if(w0&&cv.width&&v!=='3d') V.k*=cv.width/w0; if(window.gl3dResize) gl3dResize();
  if(v!=='2d'){openStep(6); gl3dShow()} draw(); setGuide()}
const isSurf=it=>it.kind==='prism'||it.kind==='vcyl'||it.kind==='sphere'||(it.kind==='run'&&it.cls!=='pipe');
const isPipe=it=>it.kind==='pipe'||it.kind==='valve'||(it.kind==='run'&&it.cls==='pipe');
function zr(it){ if(it.kind==='run'){const zs=(it.path||[]).map(p=>p.length>2?p[2]:it.z);return [Math.min(...zs)-it.od/2,Math.max(...zs)+it.od/2]}
  if(it.kind==='sphere') return [it.z-it.r,it.z+it.r]; if(it.kind==='pipe') return [it.z-it.od/2,it.z+it.od/2]; if(it.kind==='valve') return [it.z-it.lz/2,it.z+it.lz/2]; return [it.z0,it.z1]}
function shapeOf(it){ if(it.kind==='run') return it.path.length===2&&Math.abs(it.path[0][2]-it.path[1][2])<1e-6&&it.cls!=='pipe'?'hcyl':'run'; return it.kind}
function runLen(it){let L=0;const P=it.path||[];for(let i=1;i<P.length;i++)L+=Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1],(P[i][2]||0)-(P[i-1][2]||0));return L}
function hashCol(t){let h=0;for(const c of String(t))h=(h*31+c.charCodeAt(0))>>>0;return 'hsl('+(h%360)+',55%,45%)'}
function colOf(it){return it.color||CLS_COL[it.cls]||toHex(hashCol(it.cls))}
function toHex(c){const d=document.createElement('canvas').getContext('2d');d.fillStyle=c;return d.fillStyle}
function areaOf(p){let a=0;for(let i=0,j=p.length-1;i<p.length;j=i++)a+=(p[j][0]*p[i][1]-p[i][0]*p[j][1]);return a/2}
let DRAWQ=0;
function draw(){ if(!DRAWQ) DRAWQ=requestAnimationFrame(()=>{DRAWQ=0; drawNow()}) }
function drawNow(){ ctx.setTransform(1,0,0,1,0,0); ctx.fillStyle=THM.cv; ctx.fillRect(0,0,W(),H()); if(!G||!S||view==='3d') return; const d=DPR();
  const roleOf=li=>S.roles[G.layers[li]]||'auto'; const byRole={};
  for(const [li,f] of G.polys){const r=roleOf(li);(byRole[r]=byRole[r]||[]).push(f)}
  ctx.lineWidth=1*d;
  for(const r of ['annotation','auto','structure','building','equipment','piping']){ if(!byRole[r])continue; ctx.strokeStyle=ROLE_COL[r]; ctx.beginPath();
    for(const f of byRole[r]){ctx.moveTo(sx(f[0]),sy(f[1]));for(let i=2;i<f.length;i+=2)ctx.lineTo(sx(f[i]),sy(f[i+1]))} ctx.stroke()}
  if($('showtx').checked&&TX.length){ ctx.fillStyle='#8a94a0'; ctx.textBaseline='alphabetic';
    for(const [t,x,y,h,rot] of TX){ const ph=h*V.k; if(ph<4) continue; const X=sx(x),Y=sy(y); if(X<-500||Y<-50||X>W()+50||Y>H()+50) continue;
      ctx.save(); ctx.translate(X,Y); ctx.rotate(-rot*Math.PI/180); ctx.font=Math.min(ph,60)+'px Segoe UI'; ctx.fillText(t,0,0); ctx.restore()}}
  if(G.window){ctx.setLineDash([8,5]);ctx.strokeStyle='#2b8a3e';ctx.lineWidth=1.5*d;poly(G.window,true);ctx.stroke();ctx.setLineDash([])}
  const showEx=$('showex').checked;
  const its=S.items.filter(it=>(it.include||showEx||it.candidate)&&!HIDE.has(it.cls)).slice().sort((a,b)=>Math.abs(areaOf(b.fp))-Math.abs(areaOf(a.fp)));
  ctx.font=(11*d)+'px Segoe UI';
  for(const it of its){ const c=colOf(it); poly(it.fp,true);
    if(it.candidate){ctx.fillStyle='#9c36b51a';ctx.fill();ctx.setLineDash([5,4]);ctx.strokeStyle='#9c36b5';ctx.lineWidth=1.3*d;ctx.stroke();ctx.setLineDash([])}
    else if(!it.include){ctx.setLineDash([4,4]);ctx.strokeStyle='#adb5bd';ctx.lineWidth=1*d;ctx.stroke();ctx.setLineDash([])}
    else{ctx.fillStyle=c+(it.mode==='hole'?'33':'55');ctx.fill();if(it.mode==='hole')ctx.setLineDash([6,3]);ctx.strokeStyle=c;ctx.lineWidth=1.3*d;ctx.stroke();ctx.setLineDash([])}
    if(sel.has(it.id)){ctx.strokeStyle=THM.sel;ctx.lineWidth=2.6*d;ctx.stroke()}
    if(it.kind==='run'&&it.path.length>1){ctx.strokeStyle=sel.has(it.id)?THM.sel:'#ffffffcc';ctx.lineWidth=1*d;ctx.setLineDash([6,3,1,3]);poly(it.path,false);ctx.stroke();ctx.setLineDash([]);
      for(let i=1;i<it.path.length;i++){const a=it.path[i-1],b=it.path[i];if(Math.hypot(b[0]-a[0],b[1]-a[1])<1e-6&&Math.abs(b[2]-a[2])>1e-6){ctx.beginPath();ctx.arc(sx(b[0]),sy(b[1]),Math.max(4*d,it.od/2*V.k),0,7);ctx.strokeStyle='#0b7285';ctx.lineWidth=2*d;ctx.stroke()}}}
    if(it.group&&sel.has(it.id)){}
    for(const q of it.closures||[]){ctx.strokeStyle='#e64980';ctx.lineWidth=3*d;ctx.beginPath();ctx.moveTo(sx(q[0]),sy(q[1]));ctx.lineTo(sx(q[2]),sy(q[3]));ctx.stroke()}
    if(isSurf(it)&&(it.include||it.candidate)){ const xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]); const wpx=(Math.max(...xs)-Math.min(...xs))*V.k, hpx=(Math.max(...ys)-Math.min(...ys))*V.k;
      if(wpx>60*d&&hpx>22*d){ const cx=xs.reduce((a,b)=>a+b)/xs.length, cy=ys.reduce((a,b)=>a+b)/ys.length; ctx.fillStyle=THM.ink; ctx.textAlign='center';
        ctx.fillText(it.name,sx(cx),sy(cy)-2*d); ctx.fillStyle=THM.mute; ctx.fillText((it.mode==='hole'?'bottom ':'top ')+(it.mode==='hole'?it.z0:it.z1).toFixed(2)+' m',sx(cx),sy(cy)+11*d); ctx.textAlign='left'}}}
  if(graph&&['pick','walk'].includes(mode)){ctx.strokeStyle='#e64980';ctx.lineWidth=2.5*d;ctx.beginPath();for(const q of graph.closures){ctx.moveTo(sx(q[0]),sy(q[1]));ctx.lineTo(sx(q[2]),sy(q[3]))}ctx.stroke()}
  const lblLeak=S.leaks.length<12||V.k>60*d;
  for(const l of S.leaks){const x=sx(l.x),y=sy(l.y),c=l.confirmed?'#c92a2a':'#f08c00';ctx.beginPath();ctx.arc(x,y,(l.confirmed?5:3.5)*d,0,7);
    ctx.strokeStyle=c;ctx.lineWidth=1.8*d;ctx.stroke();if(l.confirmed){ctx.fillStyle=c;ctx.fill()} if(l.confirmed||lblLeak){ctx.fillStyle=c;ctx.fillText(l.tag,x+7*d,y-6*d)}}
  ctx.strokeStyle='#c92a2a';ctx.lineWidth=1.5*d;const ox=sx(0),oy=sy(0),dd=12*d;ctx.beginPath();ctx.moveTo(ox-dd,oy);ctx.lineTo(ox+dd,oy);ctx.moveTo(ox,oy-dd);ctx.lineTo(ox,oy+dd);ctx.stroke();ctx.fillStyle='#c92a2a';ctx.fillText('0,0',ox+4,oy+14*d);
  // tool feedback
  if(mode==='pick'&&hover){poly(hover.pts,true);ctx.fillStyle='rgba(232,89,12,.22)';ctx.fill();ctx.strokeStyle='#e8590c';ctx.lineWidth=2*d;ctx.stroke();
    for(const q of hover.closures){ctx.strokeStyle='#e64980';ctx.lineWidth=4*d;ctx.beginPath();ctx.moveTo(sx(q[0]),sy(q[1]));ctx.lineTo(sx(q[2]),sy(q[3]));ctx.stroke()}}
  if(splitT){const it=S.items.find(i=>i.id===splitT);if(it){poly(it.fp,true);ctx.strokeStyle='#1864ab';ctx.lineWidth=3*d;ctx.stroke()}}
  const cur=curPt();
  ctx.strokeStyle='#e8590c';ctx.lineWidth=1.6*d;
  if(drag&&drag.rect&&cur){const a=drag.w,b=cur,cross=mode==='select'&&b[0]<a[0];poly([[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]],true);
    if(mode==='select'){ctx.fillStyle=cross?'rgba(47,158,68,.10)':'rgba(24,100,171,.10)';ctx.fill();ctx.strokeStyle=cross?'#2f9e44':'#1864ab'} if(cross||mode!=='select')ctx.setLineDash([6,4]);ctx.stroke();ctx.setLineDash([])}
  if(route.length){ctx.strokeStyle='#1971c2';ctx.lineWidth=2.5*d;poly(route,false);ctx.stroke(); if(cur&&!drag){ctx.setLineDash([6,4]);const a=route[route.length-1];ctx.beginPath();ctx.moveTo(sx(a[0]),sy(a[1]));ctx.lineTo(sx(cur[0]),sy(cur[1]));ctx.stroke();ctx.setLineDash([]);
      const L=Math.hypot(cur[0]-a[0],cur[1]-a[1]),ang=Math.atan2(cur[1]-a[1],cur[0]-a[0])*180/Math.PI;ctx.fillStyle='#1971c2';ctx.fillText(L.toFixed(3)+' m  '+ang.toFixed(1)+'°  Z '+a[2].toFixed(2),sx(cur[0])+10*d,sy(cur[1])+18*d)}
    for(let i=0;i<route.length;i++){const p=route[i];ctx.fillStyle='#1971c2';ctx.fillRect(sx(p[0])-3*d,sy(p[1])-3*d,6*d,6*d); if(i&&Math.abs(p[2]-route[i-1][2])>1e-6){ctx.fillText('↕ '+route[i-1][2].toFixed(2)+'→'+p[2].toFixed(2),sx(p[0])+8*d,sy(p[1])-8*d)}}}
  if(xform&&xform.base&&cur&&!drag){ const b=xform.base; ctx.strokeStyle='#e8590c';ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(sx(b[0]),sy(b[1]));ctx.lineTo(sx(cur[0]),sy(cur[1]));ctx.stroke();ctx.setLineDash([]);
    const ang=xform.kind==='rotate'?(xform.ref?Math.atan2(cur[1]-b[1],cur[0]-b[0])-Math.atan2(xform.ref[1]-b[1],xform.ref[0]-b[0]):0):0, dx=cur[0]-b[0],dy=cur[1]-b[1];
    if(xform.kind!=='rotate'||xform.ref){ ctx.strokeStyle='#e8590c';ctx.lineWidth=1.5*d; for(const it of selItems()){ poly(it.fp.map(p=>xform.kind==='rotate'?rotP(p,b,ang):[p[0]+dx,p[1]+dy]),true); ctx.stroke() }
      ctx.fillStyle='#e8590c'; ctx.fillText(xform.kind==='rotate'?(ang*180/Math.PI).toFixed(1)+'°':`dx ${dx.toFixed(3)}  dy ${dy.toFixed(3)} m`,sx(cur[0])+10*d,sy(cur[1])+18*d)}}
  if(draft.length){ poly(draft,false); ctx.stroke(); if(cur&&!drag){ctx.setLineDash([6,4]);const a=draft[draft.length-1];ctx.beginPath();ctx.moveTo(sx(a[0]),sy(a[1]));ctx.lineTo(sx(cur[0]),sy(cur[1]));ctx.stroke();ctx.setLineDash([]);
      const L=Math.hypot(cur[0]-a[0],cur[1]-a[1]),ang=Math.atan2(cur[1]-a[1],cur[0]-a[0])*180/Math.PI; ctx.fillStyle='#e8590c'; ctx.fillText(L.toFixed(3)+' m  '+ang.toFixed(1)+'°',sx(cur[0])+10*d,sy(cur[1])+18*d)}
    for(const p of draft){ctx.fillStyle='#e8590c';ctx.fillRect(sx(p[0])-2.5*d,sy(p[1])-2.5*d,5*d,5*d)}
    if(mode==='walk'&&draft.length>=3){ctx.strokeStyle='#2b8a3e';ctx.lineWidth=2*d;ctx.beginPath();ctx.arc(sx(draft[0][0]),sy(draft[0][1]),7*d,0,7);ctx.stroke()}}
  if(chainsPv&&chainsPv.length){const c=chainsPv[chainIdx%chainsPv.length];const st=draft[draft.length-1];ctx.strokeStyle='#2b8a3e';ctx.lineWidth=3*d;ctx.setLineDash([7,4]);poly([st,...c],false);ctx.stroke();ctx.setLineDash([])}
  if(pipeP1){ctx.strokeStyle='#1971c2';ctx.lineWidth=2*d;ctx.beginPath();ctx.arc(sx(pipeP1[0]),sy(pipeP1[1]),6*d,0,7);ctx.stroke()}
  drawGrips();
  if(snapRes&&(SNAP_MODES.includes(mode)||drag&&drag.grip)&&$('snap').checked) glyph(snapRes);
}
function glyph(s){const x=sx(s.x),y=sy(s.y),r=6*DPR();ctx.strokeStyle='#d9480f';ctx.lineWidth=2*DPR();ctx.beginPath();
  if(s.kind==='end'){ctx.rect(x-r,y-r,2*r,2*r)}
  else if(s.kind==='int'){ctx.moveTo(x-r,y-r);ctx.lineTo(x+r,y+r);ctx.moveTo(x+r,y-r);ctx.lineTo(x-r,y+r)}
  else if(s.kind==='mid'){ctx.moveTo(x,y-r);ctx.lineTo(x+r,y+r);ctx.lineTo(x-r,y+r);ctx.closePath()}
  else if(s.kind==='near'){ctx.moveTo(x-r,y-r);ctx.lineTo(x+r,y-r);ctx.lineTo(x-r,y+r);ctx.lineTo(x+r,y+r);ctx.closePath()}
  else if(s.kind==='perp'){ctx.moveTo(x-r,y+r);ctx.lineTo(x+r,y+r);ctx.moveTo(x,y+r);ctx.lineTo(x,y-r)}
  ctx.stroke(); ctx.fillStyle='#d9480f'; ctx.font=(10*DPR())+'px Segoe UI'; ctx.fillText(s.kind,x+r+3,y-r)}
function poly(pts,close){ctx.beginPath();pts.forEach((p,i)=>i?ctx.lineTo(sx(p[0]),sy(p[1])):ctx.moveTo(sx(p[0]),sy(p[1])));if(close)ctx.closePath()}
function evW(e){const r=cv.getBoundingClientRect();return [wx((e.clientX-r.left)*DPR()),wy((e.clientY-r.top)*DPR())]}
function curPt(){ if(!mouse) return null; if(snapRes&&$('snap').checked&&(SNAP_MODES.includes(mode)||drag&&drag.grip)&&snapRes.at&&Math.hypot(snapRes.at[0]-mouse[0],snapRes.at[1]-mouse[1])*V.k<14*DPR()) return [snapRes.x,snapRes.y];
  if($('ortho').checked&&draft.length){const a=draft[draft.length-1];return Math.abs(mouse[0]-a[0])>=Math.abs(mouse[1]-a[1])?[mouse[0],a[1]]:[a[0],mouse[1]]} return mouse}

// ---------------------------------------------------------------- server queries (throttled, one in flight)
let snapBusy=false,snapWant=null,pickBusy=false,pickWant=null;
function requestSnap(w){ if(!$('snap').checked||!graph){snapRes=null;return} snapWant=w; if(snapBusy) return; snapBusy=true; const q=snapWant; snapWant=null;
  fetch('/api/trace/snap',{method:'POST',body:JSON.stringify({x:q[0],y:q[1],r:12*DPR()/V.k,last:draft.length?draft[draft.length-1]:null})}).then(r=>r.json()).then(j=>{snapBusy=false;snapRes=j.snap;if(snapRes)snapRes.at=q;draw();if(snapWant)requestSnap(snapWant)}).catch(()=>{snapBusy=false})}
function requestPick(w){ if(!graph) return; pickWant=w; if(pickBusy) return; pickBusy=true; const q=pickWant; pickWant=null;
  fetch('/api/trace/pick',{method:'POST',body:JSON.stringify({x:q[0],y:q[1]})}).then(r=>r.json()).then(j=>{pickBusy=false;hover=j.face;draw();
    if(mode==='pick') $('status').textContent=hover?`area ${hover.area.toFixed(2)} m² · ${hover.pts.length} corners`+(hover.closures.length?` · ${hover.closures.length} gap(s) closed`:'')+` · ${j.ms} ms`:'no closed area here';
    if(pickWant)requestPick(pickWant)}).catch(()=>{pickBusy=false})}

// ---------------------------------------------------------------- mouse
cv.addEventListener('contextmenu',e=>e.preventDefault());
cv.addEventListener('wheel',e=>{e.preventDefault();const w=evW(e),f=Math.pow(1.0016,-e.deltaY*(e.deltaMode===1?33:1));V.k=Math.max(1e-4,Math.min(V.k*f,1e6));const w2=evW(e);V.cx+=w[0]-w2[0];V.cy+=w[1]-w2[1];draw()},{passive:false});
cv.addEventListener('mousedown',e=>{ hidePopup(); const w=evW(e); justDragged=false;
  if(e.button===0&&['select','pan'].includes(mode)){ const g=gripAt(w); if(g){ drag={grip:g,w,x:e.clientX,y:e.clientY,snap0:plain(),moved:false}; cv.style.cursor='move'; requestSnap(w); return} }
  if(e.button===0&&mode==='select'&&!e.shiftKey&&!e.ctrlKey&&!e.altKey){ const hit=itemAt(w); if(hit&&sel.has(hit.id)){ drag={body:true,w,last:w,x:e.clientX,y:e.clientY,snap0:plain(),moved:false}; cv.style.cursor='move'; return} }
  if(e.button===1||e.button===2||mode==='pan'){drag={pan:true,x:e.clientX,y:e.clientY,cx:V.cx,cy:V.cy,w,shift:e.shiftKey||e.ctrlKey,alt:e.altKey};cv.style.cursor='grabbing';return}
  if(['window','box','select'].includes(mode)) drag={rect:true,w:(mode==='select'?w:(curPt()||w)),shift:e.shiftKey||e.ctrlKey,alt:e.altKey,x:e.clientX,y:e.clientY}});
cv.addEventListener('mousemove',e=>{ const w=evW(e); mouse=w;
  if(drag&&(drag.grip||drag.body)){ if(Math.abs(e.clientX-drag.x)+Math.abs(e.clientY-drag.y)>2) drag.moved=true; if(!drag.moved) return;
    if(drag.grip){ requestSnap(w); const c=curPt()||w; applyGrip(drag.grip,c,e.shiftKey)} else { let c=w; if(e.shiftKey){ const dx=w[0]-drag.w[0],dy=w[1]-drag.w[1]; c=Math.abs(dx)>=Math.abs(dy)?[w[0],drag.w[1]]:[drag.w[0],w[1]]}
      const dx=c[0]-drag.last[0],dy=c[1]-drag.last[1]; for(const it of selItems()){ moveIt(it,dx,dy,0); it.fp=fpOf(it)} drag.last=c;
      $('status').textContent=`move dx ${(c[0]-drag.w[0]).toFixed(3)}  dy ${(c[1]-drag.w[1]).toFixed(3)} m  (Shift = straight)`}
    draw(); return}
  if(['select','pan'].includes(mode)&&!drag){ const g=gripAt(w); cv.style.cursor=g?(g.t==='mid'?'copy':'move'):(mode==='pan'?'grab':'crosshair'); if(g) $('status').textContent=g.tip||'' }
  if(drag&&drag.pan){V.cx=drag.cx-(e.clientX-drag.x)*DPR()/V.k;V.cy=drag.cy+(e.clientY-drag.y)*DPR()/V.k;if(Math.abs(e.clientX-drag.x)+Math.abs(e.clientY-drag.y)>3)justDragged=true;draw();return}
  if(SNAP_MODES.includes(mode)) requestSnap(w); else snapRes=null;
  if(mode==='pick') requestPick(w);
  if(mode!=='pick'){const c=curPt();$('status').textContent=`X ${c[0].toFixed(3)}  Y ${c[1].toFixed(3)} m`+(snapRes&&SNAP_MODES.includes(mode)&&$('snap').checked?'  ·  snap: '+snapRes.kind:'')}
  draw()});
cv.addEventListener('mouseup',async e=>{ if(!drag) return; const d=drag; drag=null; cv.style.cursor=mode==='pan'?'grab':'crosshair';
  if(d.grip||d.body){ if(d.moved){ justDragged=true; UNDO.push(d.snap0); if(UNDO.length>100) UNDO.shift(); REDO=[];
      if(d.body) detach(new Set(sel)); if(d.grip&&d.grip.it.kind==='prism') d.grip.it.outline=[]; changed(); toast(d.body?'Moved':'Edited - Ctrl+Z to undo')}
    else if(d.body){ sel.clear(); pickAt(d.w,true,e.altKey); renderTable(); draw() } return}
  if(d.pan){ if(mode==='pan'&&e.button===0&&!justDragged){ if(!d.shift) sel.clear(); pickAt(d.w,true,d.alt); renderTable(); draw()} return}
  const a=d.w,b=curPt()||a; const small=Math.abs(a[0]-b[0])*V.k<5&&Math.abs(a[1]-b[1])*V.k<5; if(!small) justDragged=true;
  if(mode==='window'&&!small){await flushSave();invalidateGraph();setState(await api('/api/window',{x0:a[0],y0:a[1],x1:b[0],y1:b[1]}));await loadGeo(false);toast('Window set - now pick the origin');setMode('origin')}
  else if(mode==='box'&&!small){addSurface([[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]],{src:'box'})}
  else if(mode==='select'){ if(!d.shift) sel.clear(); if(small) pickAt(b,true,d.alt); else rectSel(a,b,d.alt); renderTable(); draw()} });
cv.addEventListener('click',async e=>{ if(justDragged){justDragged=false;return} if(e.button!==0) return; const w=curPt()||evW(e), raw=evW(e);
  if(mode==='origin'){ if(S.items.length&&!confirm('Set local (0,0) here? Existing items move with the drawing.'))return; await flushSave(); invalidateGraph(); setState(await api('/api/origin',{x:w[0],y:w[1]}));await loadGeo(true);toast('Origin set - now trace the surfaces');openStep(4);setMode('pick')}
  else if(mode==='pick') await pickClick(raw);
  else if(mode==='walk') await walkClick(w);
  else if(mode==='entity') await entityClick(raw);
  else if(mode==='split') await splitClick(raw,w);
  else if(mode==='level') await levelClick(raw,e);
  else if(mode==='leak') addLeak(raw);
  else if(mode==='valve') addValve(raw);
  else if(mode==='pipe2e') await pipe2eClick(raw);
  else if(mode==='tpipe') await tracePipeClick(raw);
  else if(mode==='cline') await centrelineClick(raw);
  else if(mode==='route') routeClick(w);
  else if(mode==='move'||mode==='copy'||mode==='rotate') xformClick(w);
  else if(mode==='pipe'||mode==='measure'){ if(!draft.length){draft=[w]} else { const a=draft[0]; draft=[]; if(mode==='pipe') addPipe(a,w); else toast('Distance '+Math.hypot(w[0]-a[0],w[1]-a[1]).toFixed(3)+' m  (dx '+(w[0]-a[0]).toFixed(3)+', dy '+(w[1]-a[1]).toFixed(3)+')')} draw()} });
cv.addEventListener('dblclick',e=>{ if(mode==='walk'&&draft.length>=3){ finishWalk() } else if(mode==='route'&&route.length>=2){ finishRoute() }
  else if(['select','pan'].includes(mode)){ const g=gripAt(evW(e)); if(g&&g.t==='v') delVertex(g) } });

// ---------------------------------------------------------------- grips: edit the selected item in place
// prism: corners (drag; double-click = delete) + mid-edge (drag = new corner); cylinder / sphere: centre + radius;
// pipe run: bends (drag) + mid-leg (new bend); straight pipe: both ends; valve: centre
function gripsOf(it){ const g=[];
  if(it.kind==='prism'){ const P=it.pts; for(let i=0;i<P.length;i++){ const a=P[i],b=P[(i+1)%P.length]; g.push({t:'v',i,p:a,tip:'corner: drag to move, double-click to delete'}); g.push({t:'mid',i,p:[(a[0]+b[0])/2,(a[1]+b[1])/2],tip:'drag to add a corner'})} }
  else if(it.kind==='vcyl'||it.kind==='sphere'){ g.push({t:'c',p:[it.x,it.y],tip:'centre: drag to move'}); g.push({t:'r',p:[it.x+it.r,it.y],tip:'drag to change the radius'}) }
  else if(it.kind==='run'){ const P=it.path; const flat=[]; for(let i=0;i<P.length;i++){ if(i&&Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1])<1e-6) continue; flat.push(i)}
    flat.forEach((i,k)=>{ g.push({t:'pv',i,p:[P[i][0],P[i][1]],tip:'bend point: drag to move'+(flat.length>2?', double-click to delete':'')}); if(k<flat.length-1){ const j=flat[k+1]; g.push({t:'pmid',i,j,p:[(P[i][0]+P[j][0])/2,(P[i][1]+P[j][1])/2],tip:'drag to add a bend'}) } }) }
  else if(it.kind==='pipe'){ g.push({t:'e1',p:[it.x1,it.y1],tip:'pipe end'}); g.push({t:'e2',p:[it.x2,it.y2],tip:'pipe end'}) }
  else if(it.kind==='valve'){ g.push({t:'c',p:[it.x,it.y],tip:'valve: drag to move'}) }
  return g}
function gripItem(){ if(sel.size!==1||!S) return null; const it=S.items.find(i=>sel.has(i.id)); return it&&!it.candidate?it:null}
function gripAt(w){ const it=gripItem(); if(!it) return null; const R=8*DPR()/V.k; let best=null,bd=R;
  for(const g of gripsOf(it)){ const d=Math.hypot(g.p[0]-w[0],g.p[1]-w[1])*(g.t==='mid'||g.t==='pmid'?1.25:1); if(d<bd){bd=d;best=g} } if(best) best.it=it; return best}
function applyGrip(g,c,straight){ const it=g.it; c=[r4(c[0]),r4(c[1])];
  if(g.t==='v'){ if(straight){ const P=it.pts,n=P.length,a=P[(g.i-1+n)%n]; c=Math.abs(c[0]-a[0])>=Math.abs(c[1]-a[1])?[c[0],a[1]]:[a[0],c[1]]} it.pts[g.i]=c }
  else if(g.t==='mid'){ it.pts.splice(g.i+1,0,c); g.t='v'; g.i=g.i+1 }
  else if(g.t==='c'){ it.x=c[0]; it.y=c[1] }
  else if(g.t==='r'){ const r=Math.max(0.01,Math.hypot(c[0]-it.x,c[1]-it.y)); if(it.kind==='sphere'){const zb=it.z-it.r; it.r=r4(r); it.z=r4(zb+it.r)} else it.r=r4(r) }
  else if(g.t==='pv'){ const z=it.path[g.i][2], x0=it.path[g.i][0], y0=it.path[g.i][1]; for(const p of it.path) if(Math.abs(p[0]-x0)<1e-6&&Math.abs(p[1]-y0)<1e-6){p[0]=c[0];p[1]=c[1]} }
  else if(g.t==='pmid'){ const a=it.path[g.i],b=it.path[g.j]; it.path.splice(g.j,0,[c[0],c[1],(a[2]+b[2])/2]); g.t='pv'; g.i=g.j }
  else if(g.t==='e1'){ it.x1=c[0]; it.y1=c[1] } else if(g.t==='e2'){ it.x2=c[0]; it.y2=c[1] }
  it.fp=fpOf(it); $('status').textContent=`X ${c[0].toFixed(3)}  Y ${c[1].toFixed(3)} m`+(it.kind==='vcyl'||it.kind==='sphere'?`  ·  R ${(+it.r).toFixed(3)} m`:'')}
function delVertex(g){ const it=g.it; if(it.kind==='prism'){ if(it.pts.length<=3) return toast('A surface needs at least 3 corners',true); snapshot(); it.pts.splice(g.i,1); it.outline=[]; changed(); toast('Corner deleted')}
  else if(it.kind==='run'){ if(it.path.length<=2) return; snapshot(); const x0=it.path[g.i][0],y0=it.path[g.i][1]; it.path=it.path.filter(p=>!(Math.abs(p[0]-x0)<1e-6&&Math.abs(p[1]-y0)<1e-6)); if(it.path.length<2){ undo(); return} changed(); toast('Bend deleted')} }
function drawGrips(){ const it=gripItem(); if(!it||!['select','pan','move','copy','rotate'].includes(mode)) return; const d=DPR(), s=4.5*d;
  for(const g of gripsOf(it)){ const x=sx(g.p[0]),y=sy(g.p[1]); ctx.beginPath();
    if(g.t==='mid'||g.t==='pmid'){ ctx.arc(x,y,s*0.75,0,7); ctx.fillStyle=THM.cv; ctx.fill(); ctx.strokeStyle='#0284c7'; ctx.lineWidth=1.4*d; ctx.stroke() }
    else if(g.t==='r'){ ctx.moveTo(x,y-s*1.2);ctx.lineTo(x+s*1.2,y);ctx.lineTo(x,y+s*1.2);ctx.lineTo(x-s*1.2,y);ctx.closePath(); ctx.fillStyle='#0284c7'; ctx.fill(); ctx.strokeStyle='#fff'; ctx.lineWidth=1*d; ctx.stroke() }
    else { ctx.rect(x-s,y-s,2*s,2*s); ctx.fillStyle='#0284c7'; ctx.fill(); ctx.strokeStyle='#fff'; ctx.lineWidth=1.2*d; ctx.stroke() } } }

// ---------------------------------------------------------------- tools
const GUIDE={
 pan:'Drag to pan, wheel to zoom. Choose a tool on the left: <b>Pick inside</b> is the fastest way to trace a surface.',
 select:'Click an item (whole group; <kbd>Alt</kbd> = one item). Drag <b>left→right</b> = items fully inside, <b>right→left</b> = items touched. <kbd>Shift</kbd>/<kbd>Ctrl</kbd> add/remove · <kbd>Ctrl+A</kbd> all · <kbd>Ctrl+G</kbd> group · <kbd>M</kbd> move · <kbd>C</kbd> copy · <kbd>O</kbd> rotate · <kbd>Delete</kbd>.',
 tpipe:'<b>Click any line of a pipe</b> (edge or centre line): the whole run is followed through elbows, valves and flanges up to its ends / the header. Size and OD are read from the drawing. Z = "CL elevation".',
 cline:'Click a single-line pipe (centre line): it is followed up to the next branch (straight on through tees). Size from the "Size" list.',
 route:'Click the bends of the pipe route. Type <kbd>2.5</kbd> or <kbd>2.5&lt;90</kbd> for a leg, <kbd>Z</kbd> then a level (e.g. <kbd>z4.5</kbd>) for a vertical leg (riser / drop). <kbd>Enter</kbd> or double-click = finish, <kbd>Backspace</kbd> = undo a point.',
 move:'Select items first. Click the <b>base point</b>, then the <b>target</b> (snap works), or type <kbd>dx,dy</kbd> / <kbd>dx,dy,dz</kbd> and <kbd>Enter</kbd>.',
 copy:'Select items first. Click the <b>base point</b>, then each <b>target</b> (several copies); type <kbd>dx,dy[,dz]</kbd> for an exact offset. <kbd>Esc</kbd> ends.',
 rotate:'Select items first. Click the <b>centre</b>, then type the angle (degrees, counter-clockwise) and <kbd>Enter</kbd> - or click a reference point and the target point.',
 window:'Drag a rectangle around the study area (only this part is used).',
 origin:'Click the local (0,0) point - e.g. the SW corner of the fence (snap helps).',
 pick:'Move inside an area: the outline lights up. <b>Click</b> to add it as a surface. Magenta = a small gap that was closed. <kbd>Esc</kbd> stops.',
 walk:'Click the corners along the edge (snap: ■ end ✕ intersection △ mid ⧗ nearest ⊥ perpendicular). Lines are followed automatically up to a branch: <kbd>Tab</kbd> next branch, <kbd>Enter</kbd> take it. Type a length (or <kbd>2.5&lt;90</kbd>) and <kbd>Enter</kbd>. Close: click the start point or <kbd>C</kbd>. <kbd>Backspace</kbd> undoes a point. <kbd>F8</kbd> ortho.',
 entity:'Click on a closed polyline or a circle: it is taken as it is (circle = vertical cylinder).',
 box:'Drag a rectangle (snap on corners).',
 split:'1) Click inside the surface to split. 2) Click two points of the cut line.',
 level:'Select surfaces or pipes first, then click a level text (EL / TOS / H= / CL EL / B.O.P / T.O.P) and choose how to use it.',
 pipe2e:'Click the first edge line of the pipe, then the second one: the diameter and centre line are measured.',
 pipe:'Click the start, then the end of the centre line (size from the "Size" list).',
 valve:'Click on a pipe where the valve is.',
 leak:'Click on a pipe at the leak point (it takes the pipe elevation).',
 measure:'Click two points (<kbd>D</kbd>).'};
function guide(h){$('guide').innerHTML=h}
function setGuide(){ if(view==='3d') return guide('3D: left-drag rotate · right-drag pan · wheel zoom · click a solid to select it.'); if(!S||!S.open) return guide('Open a DXF to start.');
  let g=GUIDE[mode]||''; if(mode==='split'&&splitT) g='Now click two points of the cut line across <b>'+esc(splitT)+'</b>.'; if(mode==='pipe2e'&&pipeP1) g='Now click the <b>second</b> edge line.';
  if(xform&&xform.base) g=xform.kind==='rotate'?(xform.ref?'Click the target direction (or type the angle).':'Type the angle and <kbd>Enter</kbd>, or click a reference point.'):'Click the target point (or type <kbd>dx,dy[,dz]</kbd>).';
  if(['move','copy','rotate'].includes(mode)&&!sel.size) g='<b>Select items first</b> (click / drag with <kbd>V</kbd>), then press '+mode[0].toUpperCase()+'.'; guide(g)}
async function setMode(m){ if(['move','copy','rotate'].includes(m)&&!sel.size){toast('Select items first (V), then '+m,true);m='select'} mode=m; draft=[];batches=[];chainsPv=null;pipeP1=null;splitT=null;hover=null;route=[];xform=null;hideTyped();hidePopup();
  document.querySelectorAll('button[data-m]').forEach(b=>b.classList.toggle('on',b.dataset.m===m)); cv.style.cursor=m==='pan'?'grab':'crosshair';
  if(view==='3d'&&m!=='pan') setView('split');
  setGuide(); draw();
  if(S&&S.open&&(SNAP_MODES.includes(m)||['pick','entity','tpipe','cline','select'].includes(m))&&m!=='window'){ try{await ensureGraph()}catch(e){} }}
document.addEventListener('keydown',e=>{ const tag=e.target.tagName; if(tag==='INPUT'&&e.target.id!=='typedin'||tag==='SELECT'||tag==='TEXTAREA') return;
  if(e.target.id==='typedin'){ if(e.key==='Enter'){applyTyped();e.preventDefault()} else if(e.key==='Escape'){hideTyped()} return}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();return undo()}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='y'){e.preventDefault();return redo()}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'){e.preventDefault();return selectAll()}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='g'){e.preventDefault();return e.shiftKey?ungroupSel():groupSel()}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='d'){e.preventDefault();return dupSel()}
  if(e.ctrlKey||e.metaKey||e.altKey) return;
  if(e.key==='Escape'){ if(draft.length||pipeP1||splitT||route.length||(xform&&xform.base)){draft=[];batches=[];chainsPv=null;pipeP1=null;splitT=null;route=[];if(xform)xform.base=null,xform.ref=null;setGuide();draw()} else if(mode==='select'&&sel.size){clearSel()} else setMode('pan'); return}
  if(e.key==='F8'){e.preventDefault();$('ortho').checked=!$('ortho').checked;toast('Ortho '+($('ortho').checked?'on':'off'));return}
  if(e.key==='Tab'&&chainsPv&&chainsPv.length){e.preventDefault();chainIdx=(chainIdx+1)%chainsPv.length;draw();return}
  if((e.key==='Enter'||e.key===' ')&&mode==='walk'){e.preventDefault(); if(chainsPv&&chainsPv.length) acceptChain(); else if(draft.length>=3) finishWalk(); return}
  if(e.key==='Enter'&&mode==='route'){e.preventDefault(); return finishRoute()}
  if(e.key==='Backspace'&&mode==='route'&&route.length){e.preventDefault();route.pop();draw();return}
  if(e.key==='Backspace'&&mode==='walk'&&draft.length){e.preventDefault();const n=batches.pop()||1;draft.splice(draft.length-n,n);chainsPv=null;draw();return}
  if(e.key==='Delete'){return delSel()}
  if(/^[0-9.\-]$/.test(e.key)&&(['walk','pipe','measure'].includes(mode)&&draft.length||mode==='route'&&route.length||xform&&xform.base)){e.preventDefault();showTyped(e.key);return}
  const k=e.key.toLowerCase();
  if(mode==='route'&&k==='z'&&route.length){e.preventDefault();showTyped('z');return}
  if(mode==='walk'&&k==='c'&&draft.length>=3) return finishWalk();
  const map={p:'pick',w:'walk',e:'entity',b:'box',s:'split',l:'level',v:'select',d:'measure',t:'tpipe',k:'cline',r:'route',m:'move',c:'copy',o:'rotate'};
  if(map[k]){ openStep(['tpipe','cline','route'].includes(map[k])?5:4); return setMode(map[k])}
  if(k==='f'){ if(view==='3d') loadMesh(true); else fit()} });
function showTyped(ch){ const t=$('typed'); const c=mouse||draft[draft.length-1]||route[route.length-1]||(xform&&xform.base); t.style.left=Math.min(sx(c[0])/DPR()+14,$('main').clientWidth-170)+'px'; t.style.top=(sy(c[1])/DPR()+14)+'px'; t.style.display='block'; $('typedin').value=ch; $('typedin').focus()}
function hideTyped(){ $('typed').style.display='none'; $('typedin').blur()}
function applyTyped(){ const v=$('typedin').value.trim(); hideTyped();
  if(xform&&xform.base){ if(xform.kind==='rotate'){ const a=parseFloat(v); if(isNaN(a)) return toast('Type an angle in degrees',true); return doRotate(xform.base,a)}
    const q=v.split(/[ ,;]+/).map(Number); if(q.length<2||q.some(isNaN)) return toast('Type dx,dy or dx,dy,dz (metres)',true); return doMove(q[0],q[1],q[2]||0)}
  if(mode==='route'){ const zm=v.match(/^z\s*=?\s*(-?[0-9.]+)$/i); const a=route[route.length-1];
    if(zm){ route.push([a[0],a[1],+(+zm[1]).toFixed(4)]); $('newcl').value=zm[1]; return draw()}
    const m2=v.match(/^([0-9.]+)\s*(?:<\s*(-?[0-9.]+))?$/); if(!m2) return toast('Type a length, length<angle, or z<level> for a vertical leg',true);
    let ang; if(m2[2]!==undefined) ang=+m2[2]*Math.PI/180; else { const c=curPt()||[a[0]+1,a[1]]; ang=Math.atan2(c[1]-a[1],c[0]-a[0]) }
    route.push([+(a[0]+m2[1]*Math.cos(ang)).toFixed(4),+(a[1]+m2[1]*Math.sin(ang)).toFixed(4),a[2]]); return draw()}
  const m=v.match(/^([0-9.]+)\s*(?:<\s*(-?[0-9.]+))?$/); if(!m) return toast('Type a length, or length<angle (degrees from East, counter-clockwise)',true);
  const L=+m[1]; const a=draft[draft.length-1]; let ang; if(m[2]!==undefined) ang=+m[2]*Math.PI/180; else { const c=curPt()||[a[0]+1,a[1]]; ang=Math.atan2(c[1]-a[1],c[0]-a[0]) }
  const p=[+(a[0]+L*Math.cos(ang)).toFixed(4),+(a[1]+L*Math.sin(ang)).toFixed(4)];
  if(mode==='walk'){draft.push(p);batches.push(1);draw()} else { const a0=draft[0]; draft=[]; if(mode==='pipe') addPipe(a0,p); else toast('Distance '+L.toFixed(3)+' m'); draw()}}

async function pickClick(w){ if(!graph) await ensureGraph(); const j=await api('/api/trace/pick',{x:w[0],y:w[1]}); const f=j.face;
  if(!f) return toast('No closed area here. Try Walk edge, or raise "Close gaps up to" in Trace tolerances.',true);
  addSurface(f.pts,{src:'pick',closures:f.closures,area:f.area})}
async function walkClick(w){ if(draft.length>=3&&Math.hypot(w[0]-draft[0][0],w[1]-draft[0][1])*V.k<10*DPR()) return finishWalk();
  if(chainsPv){chainsPv=null}
  const p=[+w[0].toFixed(5),+w[1].toFixed(5)], last=draft[draft.length-1];
  if(last&&Math.hypot(p[0]-last[0],p[1]-last[1])*V.k<2) return;   // double click on the same corner
  draft.push(p); batches.push(1);
  const snapped=snapRes&&(snapRes.kind==='end'||snapRes.kind==='int')&&Math.abs(snapRes.x-w[0])<1e-9&&Math.abs(snapRes.y-w[1])<1e-9;
  if(draft.length>=2&&snapped&&graph&&$('walkfollow').checked){ const a=draft[draft.length-2], n0=draft.length;
    const j=await api('/api/trace/chains',{a,b:w,r:12*DPR()/V.k,avoid:draft.slice(0,-1)});
    if(draft.length!==n0||mode!=='walk') return;   // the user went on clicking meanwhile
    const ch=(j.chains||[]).filter(c=>c.length); if(ch.length===1) {chainsPv=ch;chainIdx=0;acceptChain(true)} else if(ch.length>1){chainsPv=ch;chainIdx=0;toast(ch.length+' branches: Tab = next, Enter = take it, or keep clicking')} }
  draw()}
function acceptChain(auto){ const c=chainsPv[chainIdx%chainsPv.length]; chainsPv=null; let added=0;
  for(const p of c){ if(draft.length>=3&&Math.hypot(p[0]-draft[0][0],p[1]-draft[0][1])<1e-4){ if(added) batches.push(added); return finishWalk() }
    if(draft.some(q=>Math.hypot(p[0]-q[0],p[1]-q[1])<1e-4)) break;   // never run over the outline already walked
    draft.push(p); added++ }
  if(added) batches.push(added); draw()}
// clean a hand-walked outline: duplicates, spikes (going back along a line), straight-through points; then check
// that it does not cross itself (a crossing outline makes a twisted surface)
function cleanOutline(pts,eps){ eps=eps||1e-4; let P=pts.map(p=>[+(+p[0]).toFixed(5),+(+p[1]).toFixed(5)]);
  for(let pass=0;pass<4;pass++){ const Q=[]; for(const p of P){ const l=Q[Q.length-1]; if(!l||Math.hypot(p[0]-l[0],p[1]-l[1])>eps) Q.push(p)}
    while(Q.length>1&&Math.hypot(Q[0][0]-Q[Q.length-1][0],Q[0][1]-Q[Q.length-1][1])<=eps) Q.pop();
    let changed=false; const R=[];
    for(let i=0;i<Q.length;i++){ const a=Q[(i-1+Q.length)%Q.length],b=Q[i],c=Q[(i+1)%Q.length];
      const ux=b[0]-a[0],uy=b[1]-a[1],vx=c[0]-b[0],vy=c[1]-b[1],lu=Math.hypot(ux,uy),lv=Math.hypot(vx,vy);
      if(lu<eps||lv<eps){changed=true;continue}
      const cr=(ux*vy-uy*vx)/(lu*lv), dt=(ux*vx+uy*vy)/(lu*lv);
      if(Math.abs(cr)<1e-4){ changed=true; continue }   // straight on (dt>0) or a spike back (dt<0)
      R.push(b)}
    P=R; if(!changed) break}
  return P}
function selfCross(P){ const n=P.length; const o=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  for(let i=0;i<n;i++){ const a=P[i],b=P[(i+1)%n]; for(let j=i+2;j<n;j++){ if(i===0&&j===n-1) continue; const c=P[j],d=P[(j+1)%n];
    const d1=o(a,b,c),d2=o(a,b,d),d3=o(c,d,a),d4=o(c,d,b); if(((d1>0&&d2<0)||(d1<0&&d2>0))&&((d3>0&&d4<0)||(d3<0&&d4>0))) return [i,j]}} return null}
function finishWalk(){ const raw=draft.slice(); const pts=cleanOutline(raw); chainsPv=null;
  if(pts.length<3){ return toast('The outline needs at least 3 corners that are not on one straight line',true)}
  const x=selfCross(pts); if(x){ draw(); const a=pts[x[0]],b=pts[x[1]];
    return toast(`The outline crosses itself near (${a[0].toFixed(2)}, ${a[1].toFixed(2)}) and (${b[0].toFixed(2)}, ${b[1].toFixed(2)}). Press Backspace to remove the last corners and walk again (or turn off "Follow lines").`,true)}
  draft=[];batches=[]; addSurface(pts,{src:'walk'}); draw()}
async function entityClick(w){ const j=await api('/api/trace/entity',{x:w[0],y:w[1],r:8*DPR()/V.k}); const en=j.entity;
  if(!en) return toast('No closed polyline / circle under the cursor',true);
  const shp=$('newshape').value;
  if(en.circle&&shp!=='prism'&&shp!=='vcyl'){ const [x,y,r]=en.circle; const o=[];for(let t=0;t<24;t++)o.push([x+r*Math.cos(t*Math.PI/12),y+r*Math.sin(t*Math.PI/12)]); return addShaped(o,shp,{src:'entity',layer:en.layer})}
  if(en.circle){ snapshot(); const [x,y,r]=en.circle; const cls=$('newcls').value; const it=blank('vcyl',cls==='equipment'?'vessel':cls); it.x=x;it.y=y;it.r=r;it.z0=+$('newz0').value;it.z1=it.z0+(+$('newh').value);it.layer=en.layer;it.src='entity';
    it.id=nextId(PRE[it.cls]||'CY');it.name=it.id;autoParent(it);S.items.push(it);sel=new Set([it.id]);changed();toast(`${it.id} added: vertical cylinder r=${r.toFixed(3)} m`);return}
  addSurface(en.pts,{src:'entity',layer:en.layer})}
async function splitClick(raw,w){ if(!splitT){ const it=itemAt(raw,i=>i.kind==='prism'&&!i.candidate); if(!it) return toast('Click inside a traced surface',true); splitT=it.id; sel=new Set([it.id]); setGuide(); renderTable(); draw(); return}
  draft.push(w); if(draft.length<2) return draw(); const [a,b]=draft; draft=[]; snapshot(); try{ await flushSave(); setState(await api('/api/trace/split',{id:splitT,a,b})); toast('Split done - set the height of each part in the table') }catch(e){UNDO.pop()} splitT=null; setGuide(); draw()}
async function pipe2eClick(raw){ if(!pipeP1){pipeP1=raw;setGuide();draw();return} const p1=pipeP1; pipeP1=null; setGuide();
  const j=await api('/api/trace/pipe_edges',{p1,p2:raw,r:10*DPR()/V.k}); const r=j.pipe; draw(); if(r.error) return toast(r.error,true);
  snapshot(); const it=blank('pipe','pipe'); Object.assign(it,{x1:r.x1,y1:r.y1,x2:r.x2,y2:r.y2,od:r.od_nps,nps:r.nps,z:+$('newcl').value,src:'edges'});
  it.id=nextId('P');it.name=it.id+' '+r.nps;it.note=`edges ${(r.od*1000).toFixed(0)} mm apart -> ${r.nps}`;S.items.push(it);sel=new Set([it.id]);changed();tab('pipe');toast(`${it.id}: ${r.nps} (measured ${(r.od*1000).toFixed(0)} mm), length ${r.length} m`)}
async function levelClick(raw,e){ const j=await api('/api/text_at',{x:raw[0],y:raw[1],r:6*DPR()/V.k}); const h=j.hit; if(!h) return toast('Click on a text',true);
  const lv=h.level; const items=selItems(); const surf=items.filter(isSurf), pipes=items.filter(isPipe);
  if(!lv) return toast(`"${h.text}" has no number I can use`,true);
  let html=`<div class="t">"${esc(h.text)}"</div><div class="kv">read as <b>${lv.kind}</b> = <b>${lv.value.toFixed(3)} m</b></div>`;
  const B=(fn,t,def)=>`<button class="${def?'p':''}" onclick="${fn};hidePopup()">${t}</button>`;
  if(surf.length){ const dh=lv.kind==='height'; html+=`<div style="margin-top:6px">${surf.length} selected surface(s):</div>`+B(`applyLevel('z1',${lv.value})`,'Top Z1',!dh)+B(`applyLevel('h',${lv.value})`,'Height',dh)+B(`applyLevel('z0',${lv.value})`,'Bottom Z0',false)}
  if(pipes.length){ html+=`<div style="margin-top:6px">${pipes.length} selected pipe(s)/valve(s):</div>`+B(`applyLevel('cl',${lv.value})`,'CL',['cl','el','number','grade'].includes(lv.kind))+B(`applyLevel('bop',${lv.value})`,'B.O.P',lv.kind==='bop'||lv.kind==='tos')+B(`applyLevel('top',${lv.value})`,'T.O.P',lv.kind==='top')}
  html+=`<div style="margin-top:6px">New surfaces:</div>`+B(`$('newh').value=${lv.value}`,'use as Height',false)+B(`$('newz0').value=${lv.value}`,'use as Z0',false)+B(`$('newcl').value=${lv.value}`,'use as pipe CL',false);
  if(!surf.length&&!pipes.length) html+=`<div class="hint">Tip: select surfaces or pipes first to set their level from this text.</div>`;
  showPopup(html,e)}
function showPopup(html,e){const p=$('popup');p.innerHTML=html+'<div style="text-align:right;margin-top:6px"><button onclick="hidePopup()">Close</button></div>';const r=$('main').getBoundingClientRect();p.style.left=Math.min(e.clientX-r.left+10,r.width-350)+'px';p.style.top=Math.min(e.clientY-r.top+10,r.height-220)+'px';p.style.display='block'}
function hidePopup(){$('popup').style.display='none'}
function applyLevel(how,v){ snapshot(); for(const it of selItems()){
  if(it.kind==='run'&&isPipe(it)){ const r=it.od/2, z=how==='bop'?v+r:how==='top'?v-r:v; moveIt(it,0,0,z-(it.path.length?it.path[0][2]:it.z)); continue}
  if(isSurf(it)&&!(it.kind==='prism'||it.kind==='vcyl')){ if(how==='z1') setZ0(it,v-(zr(it)[1]-zr(it)[0])); else if(how==='h') setH(it,v); else if(how==='z0') setZ0(it,v); continue}
  if(isSurf(it)){ if(how==='z1'){ if(it.mode==='hole') it.z0=v; else it.z1=Math.max(v,it.z0+0.01)} else if(how==='h'){ if(it.mode==='hole') it.z0=it.z1-v; else it.z1=it.z0+v} else if(how==='z0'){const h=it.z1-it.z0; it.z0=v; if(it.mode!=='hole') it.z1=v+h; if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent=''}} }
  else if(it.kind==='pipe'||it.kind==='valve'){ const r=(it.kind==='pipe'?it.od:it.lz)/2; it.z=how==='bop'?v+r:how==='top'?v-r:v } }
  changed(); toast('Level applied')}

// ---------------------------------------------------------------- selection
function pipLocal(x,y,p){let c=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const [xi,yi]=p[i],[xj,yj]=p[j];if((yi>y)!=(yj>y)&&x<(xj-xi)*(y-yi)/((yj-yi)||1e-12)+xi)c=!c}return c}
function itemAt(w,filter){ const showEx=$('showex').checked; let hit=null,area=1e18;
  for(const it of S.items){ if(filter&&!filter(it)) continue; if(!it.include&&!showEx&&!it.candidate||HIDE.has(it.cls)) continue; if(pipLocal(w[0],w[1],it.fp)){const a=Math.abs(areaOf(it.fp));if(a<area){area=a;hit=it}}} return hit}
function withGroups(ids){ const gs=new Set(S.items.filter(i=>ids.includes(i.id)&&i.group).map(i=>i.group)); return gs.size?S.items.filter(i=>ids.includes(i.id)||(i.group&&gs.has(i.group))).map(i=>i.id):ids}
function pickAt(w,toggle,single){ const hit=itemAt(w); if(!hit) return; const ids=single?[hit.id]:withGroups([hit.id]);
  if(toggle&&sel.has(hit.id)) ids.forEach(i=>sel.delete(i)); else ids.forEach(i=>sel.add(i)); showRow(hit); setGuide()}
function selectAll(){ if(!S||!S.open) return; const showEx=$('showex').checked; sel=new Set(S.items.filter(i=>!i.candidate&&(i.include||showEx)).map(i=>i.id)); renderTable(); draw(); toast(sel.size+' items selected'); setGuide()}
function selSameClass(){ const cl=new Set(selItems().map(i=>i.cls)); if(!cl.size) return toast('Select one item first',true); S.items.forEach(i=>{if(!i.candidate&&cl.has(i.cls))sel.add(i.id)}); renderTable(); draw(); toast(sel.size+' items selected')}
function invertSel(){ sel=new Set(S.items.filter(i=>!i.candidate&&!sel.has(i.id)).map(i=>i.id)); renderTable(); draw()}
function groupSel(){ if(sel.size<2) return toast('Select two or more items to group',true); snapshot(); let n=1; const gs=new Set(S.items.map(i=>i.group)); while(gs.has('G'+String(n).padStart(2,'0'))) n++;
  const g='G'+String(n).padStart(2,'0'); selItems().forEach(i=>i.group=g); changed(); toast(sel.size+' items grouped as '+g+' (rename it in the group column) - a click now selects the whole group, Alt+click = one item')}
function ungroupSel(){ snapshot(); selItems().forEach(i=>i.group=''); changed(); toast('Ungrouped')}
function showRow(it){ const t=it.candidate?'cand':isPipe(it)?'pipe':'surf'; if(curTab!==t&&curTab!=='leak') tab(t); else renderTable(); const row=document.querySelector(`tr[data-id="${CSS.escape(it.id)}"]`); if(row) row.scrollIntoView({block:'nearest'})}
function rectSel(a,b,single){const x0=Math.min(a[0],b[0]),x1=Math.max(a[0],b[0]),y0=Math.min(a[1],b[1]),y1=Math.max(a[1],b[1]);const showEx=$('showex').checked, cross=b[0]<a[0];
  const ins=p=>p[0]>=x0&&p[0]<=x1&&p[1]>=y0&&p[1]<=y1, R=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]], hit=[];
  const segX=(p,q,r,t)=>{const o=(a,b,c)=>Math.sign((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]));return o(p,q,r)!==o(p,q,t)&&o(r,t,p)!==o(r,t,q)};
  for(const it of S.items){ if(!it.include&&!showEx&&!it.candidate) continue; const fp=it.fp; if(!fp||!fp.length) continue;
    let ok; if(!cross) ok=fp.every(ins); else { ok=fp.some(ins)||R.some(c=>pipLocal(c[0],c[1],fp));
      if(!ok) for(let i=0;i<fp.length&&!ok;i++){const p=fp[i],q=fp[(i+1)%fp.length];for(let j=0;j<4&&!ok;j++) if(segX(p,q,R[j],R[(j+1)%4])) ok=true} }
    if(ok) hit.push(it.id)}
  (single?hit:withGroups(hit)).forEach(i=>sel.add(i)); if(hit.length) toast(hit.length+' item(s) '+(cross?'touched':'inside')); setGuide()}

// ---------------------------------------------------------------- items
function nextId(pre){let n=1;const ids=new Set(S.items.map(i=>i.id));while(ids.has(pre+String(n).padStart(3,'0')))n++;return pre+String(n).padStart(3,'0')}
function fpOf(it){ if(it.kind==='pipe'){const L=Math.hypot(it.x2-it.x1,it.y2-it.y1)||1e-9,nx=-(it.y2-it.y1)/L*it.od/2,ny=(it.x2-it.x1)/L*it.od/2;return[[it.x1+nx,it.y1+ny],[it.x2+nx,it.y2+ny],[it.x2-nx,it.y2-ny],[it.x1-nx,it.y1-ny]]}
  if(it.kind==='valve') return [[it.x-it.lx/2,it.y-it.ly/2],[it.x+it.lx/2,it.y-it.ly/2],[it.x+it.lx/2,it.y+it.ly/2],[it.x-it.lx/2,it.y+it.ly/2]];
  if(it.kind==='vcyl'||it.kind==='sphere'){const o=[];for(let t=0;t<24;t++)o.push([it.x+it.r*Math.cos(t/24*2*Math.PI),it.y+it.r*Math.sin(t/24*2*Math.PI)]);return o}
  if(it.kind==='run') return runOutline(it.path,it.od);
  return it.pts}
function runOutline(path,od){ const r=Math.max(od/2,1e-4); const P=[]; for(const p of path||[]) if(!P.length||Math.hypot(p[0]-P[P.length-1][0],p[1]-P[P.length-1][1])>1e-6) P.push([p[0],p[1]]);
  if(P.length<2){const c=P[0]||[0,0],o=[];for(let t=0;t<24;t++)o.push([c[0]+r*Math.cos(t*Math.PI/12),c[1]+r*Math.sin(t*Math.PI/12)]);return o}
  const u=(x,y)=>{const n=Math.hypot(x,y)||1;return [x/n,y/n]}; const L=[],R=[];
  for(let i=0;i<P.length;i++){ let nx,ny,k=1; const p=P[i];
    if(i===0||i===P.length-1){const d=i===0?u(P[1][0]-p[0],P[1][1]-p[1]):u(p[0]-P[i-1][0],p[1]-P[i-1][1]);nx=-d[1];ny=d[0]}
    else{const d1=u(p[0]-P[i-1][0],p[1]-P[i-1][1]),d2=u(P[i+1][0]-p[0],P[i+1][1]-p[1]);const m=u(-d1[1]-d2[1],d1[0]+d2[0]);nx=m[0];ny=m[1];k=1/Math.max(nx*-d1[1]+ny*d1[0],0.34)}
    L.push([p[0]+nx*r*k,p[1]+ny*r*k]);R.push([p[0]-nx*r*k,p[1]-ny*r*k])}
  return L.concat(R.reverse())}
function blank(kind,cls){return {id:'',kind,cls,name:'',layer:'(drawn)',include:true,note:'',x1:0,y1:0,x2:0,y2:0,z:0,od:0,nps:'',x:0,y:0,lx:0,ly:0,lz:0,r:0,z0:0,z1:0,pts:[],parent:'',mode:'solid',color:'',src:'',candidate:false,closures:[],path:[],bend:0,group:'',outline:[]}}
function insidePoly(inner,outer){ const xs=outer.map(p=>p[0]),ys=outer.map(p=>p[1]); const b=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)], t=1e-3;
  const cx=inner.reduce((a,p)=>a+p[0],0)/inner.length, cy=inner.reduce((a,p)=>a+p[1],0)/inner.length;
  for(const p of [...inner,[cx,cy]]){ if(p[0]<b[0]-t||p[0]>b[2]+t||p[1]<b[1]-t||p[1]>b[3]+t) return false; if(!pipLocal(p[0],p[1],outer)&&!onEdge(p,outer,t)) return false } return true}
function onEdge(p,poly,t){for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length];if(segD(p[0],p[1],a,b)[0]<=t)return true}return false}
function containing(fp,self){ let best=null,ba=1e18; for(const s of S.items){ if(s===self||s.kind!=='prism'||s.candidate||!s.include) continue; const a=Math.abs(areaOf(s.pts)); if(a<=Math.abs(areaOf(fp))+1e-9) continue; if(a<ba&&insidePoly(fp,s.pts)){ba=a;best=s}} return best}
function autoParent(it){ if(!$('autorel').checked) return; const p=containing(it.kind==='prism'?it.pts:fpOf(it),it); if(!p) return; it.parent=p.id; it.mode=(it.cls==='pit'&&it.kind==='prism')?'hole':'stack'}
function addSurface(pts,ex){ ex=ex||{}; pts=pts.map(p=>[+(+p[0]).toFixed(4),+(+p[1]).toFixed(4)]); const a=Math.abs(areaOf(pts)); if(a<1e-4) return toast('Area too small',true);
  const shp=$('newshape').value; if(shp!=='prism') return addShaped(pts,shp,ex);
  const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
  const dup=S.items.find(s=>s.kind==='prism'&&!s.candidate&&Math.abs(Math.abs(areaOf(s.pts))-a)<=a*0.002+1e-6&&Math.abs(Math.min(...s.pts.map(p=>p[0]))-Math.min(...xs))<1e-3&&Math.abs(Math.min(...s.pts.map(p=>p[1]))-Math.min(...ys))<1e-3);
  if(dup){ sel=new Set([dup.id]); showRow(dup); draw(); return toast(`Already traced as ${dup.id}`,true)}
  snapshot(); const cls=$('newcls').value; const it=blank('prism',cls); it.pts=pts; it.z0=+$('newz0').value; it.z1=it.z0+(+$('newh').value||0.1);
  it.src=ex.src||''; it.closures=ex.closures||[]; it.layer=ex.layer||'(traced)'; it.id=nextId(PRE[cls]||'SF'); it.name=it.id;
  it.note=(ex.closures&&ex.closures.length?ex.closures.length+' gap(s) closed; ':'')+ex.src;
  autoParent(it); S.items.push(it); sel=new Set([it.id]); changed(); tab('surf'); const r=S.items.find(i=>i.id===it.id);
  toast(`${it.id} added · ${cls} · ${a.toFixed(2)} m²`+(it.parent?` · ${MODE_LBL[it.mode]} ${it.parent}`:'')+` · Z ${r.z0.toFixed(2)} → ${r.z1.toFixed(2)} m`)}
function addPipe(a,b){snapshot();const it=blank('pipe','pipe');const n=$('newnps').value;it.x1=a[0];it.y1=a[1];it.x2=b[0];it.y2=b[1];it.od=NPS[n];it.nps=n;it.z=+$('newcl').value;it.src='centreline';it.id=nextId('P');it.name=it.id+' '+n;S.items.push(it);sel=new Set([it.id]);changed();tab('pipe');toast(it.id+' added')}
function segD(x,y,a,b){const dx=b[0]-a[0],dy=b[1]-a[1],L2=dx*dx+dy*dy||1e-12;let t=((x-a[0])*dx+(y-a[1])*dy)/L2;t=Math.max(0,Math.min(1,t));return [Math.hypot(x-(a[0]+t*dx),y-(a[1]+t*dy)),[a[0]+t*dx,a[1]+t*dy]]}
function nearestPipe(w,maxd){let best=null; for(const it of S.items){ if(!it.include||it.candidate) continue;
    if(it.kind==='pipe'){ const [d,p]=segD(w[0],w[1],[it.x1,it.y1],[it.x2,it.y2]); if(d<maxd&&(!best||d<best[0])) best=[d,p,it,it.z,[it.x2-it.x1,it.y2-it.y1]]}
    else if(it.kind==='run'){ const P=it.path; for(let i=1;i<P.length;i++){ const a=P[i-1],b=P[i]; const [d,p]=segD(w[0],w[1],a,b); if(d<maxd&&(!best||d<best[0])){ const L=Math.hypot(b[0]-a[0],b[1]-a[1]); const t=L>1e-9?Math.hypot(p[0]-a[0],p[1]-a[1])/L:0; best=[d,p,it,a[2]+t*(b[2]-a[2]),[b[0]-a[0],b[1]-a[1]]]} } } }
  return best}
function addLeak(w){ const best=nearestPipe(w,1.0); snapshot();
  let x=w[0],y=w[1],z=+$('newcl').value; if(best){x=best[1][0];y=best[1][1];z=best[3]}
  let n=1; const tags=new Set(S.leaks.map(l=>l.tag)); while(tags.has('LS-'+String(n).padStart(2,'0'))) n++;
  S.leaks.push({tag:'LS-'+String(n).padStart(2,'0'),x:+x.toFixed(3),y:+y.toFixed(3),z:+z.toFixed(3),kind:'user',confirmed:true,note:best?'on '+best[2].name:'free point'}); changedLeaks(); tab('leak')}
function addValve(w){ const best=nearestPipe(w,1.0); if(!best) return toast('Click on (or near) a pipe',true); snapshot(); const p=best[2],[x,y]=best[1];
  const along=Math.abs(best[4][0])>=Math.abs(best[4][1]), L=Math.max(0.3,p.od*2.2), Wd=p.od*1.6; const it=blank('valve','valve');
  Object.assign(it,{x:+x.toFixed(4),y:+y.toFixed(4),z:+best[3].toFixed(4),lx:along?L:Wd,ly:along?Wd:L,lz:Wd,src:'click',note:'on '+p.name}); it.id=nextId('V'); it.name=it.id; S.items.push(it); sel=new Set([it.id]); changed(); tab('pipe'); toast(it.id+' added on '+p.name)}

// ---------------------------------------------------------------- shapes, pipe runs, move / copy / rotate
function clsNow(){ return ($('newcls').value||'custom').trim()||'custom'}
async function addShaped(pts,shp,ex){ ex=ex||{}; const z0=+$('newz0').value, h=+$('newh').value||0.1; let cls=clsNow();
  if(shp==='riser'){ const j=await api('/api/fit',{pts,shape:'vcyl',z0,h}); const f=j.item; snapshot(); const it=blank('run','pipe');
    const od=2*f.r; let nps=''; for(const [k,v] of Object.entries(NPS)) if(Math.abs(v-od)<0.004) nps=k;
    Object.assign(it,{path:[[f.x,f.y,z0],[f.x,f.y,z0+h]],od:+(NPS[nps]||od).toFixed(4),nps:nps||('OD '+(od*1000).toFixed(0)+' mm'),z:z0,src:ex.src||'riser',layer:ex.layer||'(traced)'});
    it.id=nextId('P'); it.name=it.id+' riser'; S.items.push(it); sel=new Set([it.id]); changed(); tab('pipe'); return toast(`${it.id}: vertical pipe ${it.nps}, Z ${z0} → ${z0+h} m`)}
  const j=await api('/api/fit',{pts,shape:shp,z0,h}); const f=j.item; snapshot();
  if(shp==='vcyl'&&cls==='equipment') cls='vessel';
  const it=Object.assign(blank(f.kind,cls),f); it.outline=pts.map(p=>[+(+p[0]).toFixed(4),+(+p[1]).toFixed(4)]); it.src=ex.src||''; it.layer=ex.layer||'(traced)'; if(it.kind==='run') it.z=f.path[0][2];
  it.id=nextId(PRE[cls]||(f.kind==='sphere'?'SP':'CY')); it.name=it.id; it.note=SHAPE_LBL[shp]+' fitted to the outline';
  autoParent(it); if(it.parent&&it.kind!=='vcyl') it.mode='stack'; S.items.push(it); sel=new Set([it.id]); changed(); tab('surf');
  const zz=zr(S.items.find(i=>i.id===it.id)); toast(`${it.id} added · ${SHAPE_LBL[shp]} · ${cls} · Z ${zz[0].toFixed(2)} → ${zz[1].toFixed(2)} m`)}
function addRun(path2d,od,nps,src,note){ const z=+$('newcl').value; snapshot(); const it=blank('run','pipe');
  Object.assign(it,{path:path2d.map(p=>[p[0],p[1],p.length>2?p[2]:z]),od,nps,z,src,note:note||''}); it.id=nextId('P'); it.name=it.id+' '+nps;
  S.items.push(it); sel=new Set([it.id]); changed(); tab('pipe'); return it}
async function tracePipeClick(raw){ if(!graph) await ensureGraph(); guide('Following the pipe ...');
  const j=await api('/api/trace/pipe',{x:raw[0],y:raw[1],r:8*DPR()/V.k}); const r=j.pipe; setGuide(); if(r.error) return toast(r.error,true);
  const it=addRun(r.path,+(+r.od_nps).toFixed(4),r.nps,'trace',`traced: edges ${(r.od*1000).toFixed(0)} mm apart, ${r.gaps.length} fitting gap(s)`);
  let msg=`${it.id}: ${r.nps} · ${r.length.toFixed(2)} m · ${r.path.length-1} legs/bends`;
  if(r.gaps.length&&$('gapleaks').checked){ const tags=new Set(S.leaks.map(l=>l.tag)); let n=1;
    for(const g of r.gaps){ while(tags.has('LS-'+String(n).padStart(2,'0'))) n++; const t='LS-'+String(n).padStart(2,'0'); tags.add(t);
      S.leaks.push({tag:t,x:g.x,y:g.y,z:+$('newcl').value,kind:'fitting',confirmed:false,note:`fitting gap ${g.length} m on ${it.id} (valve / flange?)`})}
    changedLeaks(); msg+=` · ${r.gaps.length} leak proposals (valves/flanges) in the Leak sources tab`}
  const br=r.branches.filter(b=>!b.end_tee).length; if(br) msg+=` · ${br} branch(es) - click them to trace`; toast(msg)}
async function centrelineClick(raw){ if(!graph) await ensureGraph(); const j=await api('/api/trace/centreline',{x:raw[0],y:raw[1],r:8*DPR()/V.k}); const r=j.line;
  if(r.error) return toast(r.error,true); const n=$('newnps').value; const it=addRun(r.path,NPS[n],n,'centreline'); toast(`${it.id}: ${n} · ${r.length.toFixed(2)} m along the centre line`)}
function routeClick(w){ const z=route.length?route[route.length-1][2]:+$('newcl').value; const p=[+w[0].toFixed(4),+w[1].toFixed(4),z];
  if(route.length&&Math.hypot(p[0]-route[route.length-1][0],p[1]-route[route.length-1][1])*V.k<3) return; route.push(p); draw()}
function finishRoute(){ if(route.length<2) return toast('At least 2 points',true); const n=$('newnps').value, pts=route.slice(); route=[];
  const it=addRun(pts,NPS[n],n,'route'); it.bend=+$('newbend').value>0?+(+$('newbend').value*NPS[n]).toFixed(4):0; changed(); toast(`${it.id}: ${n} route, ${runLen(it).toFixed(2)} m`)}
function rotP(p,c,a){const co=Math.cos(a),si=Math.sin(a);return [c[0]+(p[0]-c[0])*co-(p[1]-c[1])*si,c[1]+(p[0]-c[0])*si+(p[1]-c[1])*co]}
const r4=v=>+(+v).toFixed(4);
function moveIt(it,dx,dy,dz){ it.x1=r4(it.x1+dx);it.x2=r4(it.x2+dx);it.y1=r4(it.y1+dy);it.y2=r4(it.y2+dy);it.x=r4(it.x+dx);it.y=r4(it.y+dy);it.z=r4(it.z+dz);it.z0=r4(it.z0+dz);it.z1=r4(it.z1+dz);
  it.pts=it.pts.map(p=>[r4(p[0]+dx),r4(p[1]+dy)]); it.path=(it.path||[]).map(p=>[r4(p[0]+dx),r4(p[1]+dy),r4((p[2]||0)+dz)]); it.closures=(it.closures||[]).map(q=>[q[0]+dx,q[1]+dy,q[2]+dx,q[3]+dy]); it.outline=(it.outline||[]).map(p=>[r4(p[0]+dx),r4(p[1]+dy)])}
function rotIt(it,c,a){ const R=p=>rotP(p,c,a).map(r4); [it.x1,it.y1]=R([it.x1,it.y1]);[it.x2,it.y2]=R([it.x2,it.y2]);[it.x,it.y]=R([it.x,it.y]);
  it.pts=it.pts.map(p=>R(p)); it.path=(it.path||[]).map(p=>[...R(p),p[2]]); it.closures=(it.closures||[]).map(q=>[...R([q[0],q[1]]),...R([q[2],q[3]])]); it.outline=(it.outline||[]).map(p=>R(p));
  if(it.kind==='valve'&&Math.abs(Math.sin(a))>0.7){const t=it.lx;it.lx=it.ly;it.ly=t}}
function detach(moved){ for(const i of S.items) if(moved.has(i.id)&&i.parent&&!moved.has(i.parent)&&i.mode!=='stack'){i.parent='';i.mode='solid'} }
function cloneSel(){ const map={}, gmap={}, out=[]; for(const it of selItems()){ const {fp,...rest}=it; const c=JSON.parse(JSON.stringify(rest)); c.id=nextId(PRE[c.cls]||(c.kind==='run'?'P':'CU')); map[it.id]=c.id;
    if(c.group){ gmap[c.group]=gmap[c.group]||(c.group+'-copy'); c.group=gmap[c.group]} if(/^[A-Z]+[0-9]{3}/.test(c.name)) c.name=c.name.replace(/^[A-Z]+[0-9]{3}/,c.id); S.items.push(c); out.push(c)}
  for(const c of out) if(c.parent&&map[c.parent]) c.parent=map[c.parent]; return out}
function doMove(dx,dy,dz){ snapshot(); let its=selItems(); if(mode==='copy'){ its=cloneSel(); } const ids=new Set(its.map(i=>i.id));
  for(const it of its) moveIt(it,dx,dy,dz||0); detach(ids); if(mode==='copy'){ /* keep copying from the same base */ } else xform.base=null;
  sel=new Set([...ids]); changed(); toast((mode==='copy'?'Copied ':'Moved ')+its.length+` item(s) by ${dx.toFixed(3)}, ${dy.toFixed(3)}${dz?', '+dz.toFixed(3):''} m`); setGuide()}
function doRotate(c,deg){ snapshot(); const a=deg*Math.PI/180; const ids=new Set(sel); for(const it of selItems()) rotIt(it,c,a); detach(ids); xform.base=null;xform.ref=null; changed(); toast(`Rotated ${ids.size} item(s) by ${deg.toFixed(2)}°`); setGuide()}
function xformClick(w){ if(!sel.size) return toast('Select items first',true); if(!xform) xform={kind:mode};
  if(!xform.base){ xform.base=w; setGuide(); if(mode==='rotate') showTyped(''); return draw()}
  if(mode==='rotate'){ if(!xform.ref){xform.ref=w;hideTyped();setGuide();return draw()} const b=xform.base; return doRotate(b,(Math.atan2(w[1]-b[1],w[0]-b[0])-Math.atan2(xform.ref[1]-b[1],xform.ref[0]-b[0]))*180/Math.PI)}
  doMove(w[0]-xform.base[0],w[1]-xform.base[1],0)}
function dupSel(){ if(!sel.size) return; snapshot(); const c=cloneSel(); for(const it of c) moveIt(it,1,1,0); sel=new Set(c.map(i=>i.id)); changed(); toast(c.length+' item(s) duplicated (offset 1 m) - press M to place them')}
async function convertSel(){ return convertTo(selItems().map(i=>i.id),$('bv_shape').value)}
async function convertTo(ids,shp){ ids=ids.filter(id=>{const i=S.items.find(x=>x.id===id);return i&&['prism','vcyl','sphere'].includes(i.kind)||i&&i.kind==='run'&&i.cls!=='pipe'});
  if(!ids.length) return toast('Select surfaces (not pipes) to change their shape',true); if(shp==='riser') return toast('A riser is a pipe: draw it with the Riser shape',true);
  snapshot(); const keep=new Set(sel); await flushSave(); setState(await api('/api/items/convert',{ids,shape:shp})); sel=new Set([...keep].filter(id=>S.items.some(i=>i.id===id))); renderTable(); draw(); toast(ids.length+' item(s) → '+SHAPE_LBL[shp])}
function bulkDz(){ const v=+$('bv_dz').value; if(!v) return toast('Type a ΔZ first',true); snapshot(); for(const it of selItems()){ moveIt(it,0,0,v); if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent=''} } changed(); toast('Moved up/down by '+v+' m')}
function setZ0(it,v){ const [a,b]=zr(it); if(isSurf(it)&&(it.kind==='prism'||it.kind==='vcyl')){const h=it.z1-it.z0;it.z0=v;if(it.mode!=='hole')it.z1=v+h;if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent=''}} else moveIt(it,0,0,v-a)}
function setH(it,v){ if(it.kind==='prism'||it.kind==='vcyl'){ if(it.mode==='hole') it.z0=it.z1-v; else it.z1=it.z0+v} else if(it.kind==='sphere'){const z0=it.z-it.r;it.r=v/2;it.z=z0+it.r} else if(it.kind==='run'){const z0=zr(it)[0];it.od=v;moveIt(it,0,0,z0-zr(it)[0])}}

// ---------------------------------------------------------------- relations (same rules as the server, for instant feedback)
function resolveLocal(){ const by={}; for(const i of S.items) by[i.id]=i; const st={};
  const visit=(it,d)=>{ if(st[it.id]===2) return; if(st[it.id]===1||d>200){it.parent='';it.mode='solid';return} st[it.id]=1; const p=it.parent?by[it.parent]:null;
    if(it.parent&&(!p||p===it||!(p.kind==='prism'||p.kind==='vcyl'))){it.parent=''} else if(p){ visit(p,d+1); if(it.parent){ const h=it.z1-it.z0;
      if(['run','sphere','pipe','valve'].includes(it.kind)){ it.mode='stack'; const dz=p.z1-zr(it)[0]; if(Math.abs(dz)>1e-6) moveIt(it,0,0,dz)}
      else if(it.mode==='stack'){it.z0=+p.z1.toFixed(4);it.z1=+(it.z0+Math.max(h,0)).toFixed(4)} else if(it.mode==='raise'){it.z0=+p.z0.toFixed(4)} else if(it.mode==='hole'){it.z1=+p.z1.toFixed(4)} } }
    if(!it.parent) it.mode='solid'; st[it.id]=2 };
  for(const i of S.items) visit(i,0)}
function descendants(id){const out=new Set([id]);let grow=true;while(grow){grow=false;for(const i of S.items){if(i.parent&&out.has(i.parent)&&!out.has(i.id)){out.add(i.id);grow=true}}}return out}

// ---------------------------------------------------------------- save / undo
function plain(){return JSON.stringify({items:S.items.map(({fp,...r})=>r),leaks:S.leaks})}
function snapshot(){ if(!S) return; UNDO.push(plain()); if(UNDO.length>100) UNDO.shift(); REDO=[]}
function undoReset(){UNDO=[];REDO=[]}
function restore(js){ const d=JSON.parse(js); S.items=d.items; S.leaks=d.leaks; for(const it of S.items) it.fp=fpOf(it); sel=new Set([...sel].filter(id=>S.items.some(i=>i.id===id))); renderTable(); draw(); refreshSide(); queueSave(true); if(view!=='2d') mesh3dLater()}
function undo(){ if(!UNDO.length) return toast('Nothing to undo'); REDO.push(plain()); restore(UNDO.pop()); toast('Undone')}
function redo(){ if(!REDO.length) return toast('Nothing to redo'); UNDO.push(plain()); restore(REDO.pop()); toast('Redone')}
let savePending=null, EDITV=0, SAVING=null;
function queueSave(leaksToo){ clearTimeout(saveT); EDITV++; savePending=savePending==='both'||leaksToo?'both':'items'; saveT=setTimeout(flushSave,400)}
// the server copy replaces the local one only when nothing was edited while it was on its way (no lost edits)
async function flushSave(){ clearTimeout(saveT); if(SAVING) await SAVING; if(!savePending||!S) return; const what=savePending; savePending=null; const v=EDITV;
  SAVING=(async()=>{ const j=await api('/api/items',{items:S.items.map(({fp,...r})=>r)}); if(what==='both'){await api('/api/leaks',{leaks:S.leaks})}
    $('warns').innerHTML=(j.warnings||[]).map(esc).join('<br>');
    if(EDITV===v&&!savePending){ const keepSel=sel; S.items=j.items; for(const it of S.items) it.fp=it.fp||fpOf(it); sel=keepSel; refreshSide(); renderTable(); draw()} })();
  try{ await SAVING } finally { SAVING=null } }
function changed(){ resolveLocal(); for(const it of S.items) it.fp=fpOf(it); renderTable(); refreshSide(); draw(); queueSave(false); if(view!=='2d') mesh3dLater()}
function changedLeaks(){ renderTable(); refreshSide(); draw(); queueSave(true)}
function selItems(){return S.items.filter(i=>sel.has(i.id))}
function bulk(k,v){snapshot();selItems().forEach(i=>i[k]=v);changed()}
function bulkNum(how){ const v=+$('bv_'+how).value; if($('bv_'+how).value==='') return toast('Type a value first',true); snapshot();
  for(const i of selItems()){ if(how==='cl'&&i.kind==='run'&&i.cls==='pipe'){ const z=i.path.length?i.path[0][2]:i.z; moveIt(i,0,0,v-z); continue}
    if(!isSurf(i)){ if(how==='cl'&&(i.kind==='pipe'||i.kind==='valve')) i.z=v; continue}
    if(!(i.kind==='prism'||i.kind==='vcyl')){ if(how==='z0') setZ0(i,v); else if(how==='h') setH(i,v); else if(how==='z1') setZ0(i,v-(zr(i)[1]-zr(i)[0])); continue}
    if(how==='z0'){const h=i.z1-i.z0;i.z0=v;if(i.mode!=='hole')i.z1=v+h;if(i.mode==='stack'||i.mode==='raise'){i.mode='solid';i.parent=''}}
    else if(how==='h'){ if(i.mode==='hole') i.z0=i.z1-v; else i.z1=i.z0+v } else if(how==='z1'){ if(i.mode==='hole') i.z0=v; else i.z1=v } }
  changed()}
function bulkCls(){const c=$('bv_cls').value.trim();if(!c)return toast('Type or choose a class',true);snapshot();selItems().forEach(i=>{if(i.kind!=='valve')i.cls=c});changed()}
function bulkNps(){const n=$('bv_nps').value;snapshot();selItems().forEach(i=>{if(i.kind==='pipe'||i.kind==='run'){i.nps=n;i.od=NPS[n];i.name=i.name.replace(/ [^ ]*"$/,'')+' '+n}});changed()}
function bulkBend(){const v=+$('bv_bend').value;snapshot();selItems().forEach(i=>{if(i.kind==='run')i.bend=v>0?+(v*i.od).toFixed(4):0});changed();toast(v>0?'Elbows: R = '+v+' D':'Elbows as drawn')}
function bulkParent(){ const ss=selItems().filter(isSurf); if(!ss.length) return toast('Select surfaces first',true); mode='parentpick'; document.querySelectorAll('button[data-m]').forEach(b=>b.classList.remove('on')); guide('Click the surface the selected one(s) sit on (or <kbd>Esc</kbd>).');
  cv.addEventListener('click',async function h(e){ cv.removeEventListener('click',h,true); const p=itemAt(evW(e),i=>i.kind==='prism'&&!i.candidate); setMode('select'); if(!p) return toast('No surface there',true);
    snapshot(); for(const i of selItems().filter(isSurf)){ if(descendants(i.id).has(p.id)||i===p) continue; i.parent=p.id; i.mode=(i.cls==='pit'&&i.kind==='prism')?'hole':'stack'} changed(); toast('Now on top of '+p.id)},true)}
function bulkSolo(){snapshot();selItems().forEach(i=>{i.parent='';i.mode='solid'});changed()}
function delSel(){ if(!sel.size) return; if(!confirm(`Delete ${sel.size} item(s)?`)) return; snapshot(); const del=new Set(sel); for(const i of S.items) if(del.has(i.parent)){i.parent='';i.mode='solid'} S.items=S.items.filter(i=>!del.has(i.id)); sel.clear(); changed()}
function clearSel(){sel.clear();renderTable();draw()}
function accept(ids){snapshot();for(const i of S.items) if(ids.has(i.id)) i.candidate=false;changed()}
function reject(ids){snapshot();S.items=S.items.filter(i=>!ids.has(i.id));for(const i of S.items) if(ids.has(i.parent)){i.parent='';i.mode='solid'} sel.clear();changed()}
function leakAll(v){snapshot();S.leaks.forEach(l=>l.confirmed=v);changedLeaks()}
function leakDelUnconfirmed(){snapshot();S.leaks=S.leaks.filter(l=>l.confirmed);changedLeaks()}

// ---------------------------------------------------------------- tables
function tab(t){curTab=t;for(const k of ['surf','pipe','leak','cand'])$('tb_'+k).classList.toggle('on',k===t);renderTable()}
const num=(v,step,f)=>`<input type="number" step="${step||0.01}" value="${(+v).toFixed(3)}" data-f="${f}">`;
function selTools(){ return `<span class="sep"></span><button onclick="selectAll()" title="Ctrl+A">All</button><button onclick="selSameClass()">Same class</button><button onclick="invertSel()">Invert</button><span class="sep"></span><button onclick="groupSel()" title="Ctrl+G - make one configuration">Group</button><button onclick="ungroupSel()" title="Ctrl+Shift+G">Ungroup</button><span class="sep"></span><button onclick="setMode('move')" title="M">Move</button><button onclick="setMode('copy')" title="C">Copy</button><button onclick="setMode('rotate')" title="O">Rotate</button> ΔZ <input type="number" step="0.05" id="bv_dz"><button onclick="bulkDz()">Shift</button>`}
function bulkBar(){ const n=sel.size, clsOpts=(S.classes||[]).map(c=>`<option>${c}</option>`).join('');
  if(curTab==='surf') return `Selected <b>${n}</b>: <button onclick="bulk('include',true)">Include</button><button onclick="bulk('include',false)">Exclude</button><span class="sep"></span>
   class <input id="bv_cls" list="clslist" style="width:90px"><button onclick="bulkCls()">Set</button> shape <select id="bv_shape">${Object.entries(SHAPE_LBL).filter(([k])=>k!=='riser').map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select><button onclick="convertSel()">Convert</button><span class="sep"></span>
   Z0 <input type="number" step="0.05" id="bv_z0"><button onclick="bulkNum('z0')">Set</button> Height <input type="number" step="0.05" id="bv_h"><button onclick="bulkNum('h')">Set</button> Top Z1 <input type="number" step="0.05" id="bv_z1"><button onclick="bulkNum('z1')">Set</button><span class="sep"></span>
   <button onclick="bulkParent()" title="click the surface they sit on">On top of…</button><button onclick="bulkSolo()">Independent</button><span class="sep"></span><button onclick="delSel()">Delete</button><button onclick="clearSel()">Clear selection</button>${selTools()}`;
  if(curTab==='pipe') return `Selected <b>${n}</b>: <button onclick="bulk('include',true)">Include</button><button onclick="bulk('include',false)">Exclude</button><span class="sep"></span>
   CL Z <input type="number" step="0.01" id="bv_cl"><button onclick="bulkNum('cl')">Set</button> size <select id="bv_nps">${Object.keys(NPS).map(k=>`<option>${k}</option>`).join('')}</select><button onclick="bulkNps()">Set</button> bend R <input type="number" step="0.5" id="bv_bend" title="elbow radius in pipe diameters (0 = as drawn)"><button onclick="bulkBend()">Set</button><span class="sep"></span><button onclick="delSel()">Delete</button><button onclick="clearSel()">Clear selection</button>${selTools()}`;
  if(curTab==='leak') return `<button onclick="leakAll(true)">Confirm all</button><button onclick="leakAll(false)">Un-confirm all</button><button onclick="leakDelUnconfirmed()">Delete un-confirmed</button><span class="hint">Only confirmed leak sources are exported.</span>`;
  return `Candidates from <b>Suggest</b> are not exported until accepted. <button onclick="accept(new Set([...sel].filter(i=>S.items.find(x=>x.id===i&&x.candidate))))">Accept selected</button><button onclick="reject(new Set([...sel].filter(i=>S.items.find(x=>x.id===i&&x.candidate))))">Reject selected</button><span class="sep"></span><button onclick="accept(new Set(S.items.filter(x=>x.candidate&&x.include).map(x=>x.id)))">Accept all included</button><button onclick="if(confirm('Reject all candidates?'))reject(new Set(S.items.filter(x=>x.candidate).map(x=>x.id)))">Reject all</button>`}
function renderTable(){ if(!S||!S.open){$('th').innerHTML='';$('tb').innerHTML='';$('bulk').innerHTML='';return}
 const keep={}; document.querySelectorAll('#bulk input,#bulk select').forEach(e=>keep[e.id]=e.value); $('bulk').innerHTML=bulkBar(); for(const k in keep){const e=$(k); if(e&&keep[k]!=='') e.value=keep[k]}
 const cb=(i)=>`<td><input type="checkbox" data-f="sel" ${sel.has(i.id)?'checked':''}></td>`;
 const allcb=`<th><input type="checkbox" title="select all rows" onclick="selRows(this.checked)"></th>`;
 const grp=(i)=>`<td><input type="text" data-f="group" value="${esc(i.group||'')}" style="width:54px" placeholder="-"></td>`;
 const shapeSel=(i)=>{ const cur=i.kind==='run'?'hcyl':i.kind; return `<select data-f="shape">${['prism','vcyl','hcyl','sphere'].map(k=>`<option value="${k}" ${k===cur?'selected':''}>${SHAPE_LBL[k]}</option>`).join('')}</select>`};
 const z=(i)=>`<button onclick="zoomTo('${i.id}')">zoom</button>`;
 if(curTab==='surf'){
  $('th').innerHTML='<tr>'+allcb+'<th>incl.</th><th>ID</th><th>name</th><th>class</th><th>shape</th><th>Z0 bottom</th><th>height</th><th>Z1 top</th><th>relation</th><th>parent</th><th>group</th><th>area m²</th><th>colour</th><th>from</th><th>note</th><th></th></tr>';
  const rows=S.items.filter(i=>isSurf(i)&&!i.candidate);
  const prisms=S.items.filter(i=>i.kind==='prism'&&!i.candidate);
  $('tb').innerHTML=rows.map(i=>{ const desc=descendants(i.id); const par=prisms.filter(p=>!desc.has(p.id));
   const rel=`<select data-f="mode">${(i.kind!=='prism'?['solid','stack']:['solid','stack','raise','hole']).map(m=>`<option value="${m}" ${m===i.mode?'selected':''}>${MODE_LBL[m]}</option>`).join('')}</select>`;
   const ps=`<select data-f="parent"><option value=""></option>${par.map(p=>`<option ${p.id===i.parent?'selected':''}>${esc(p.id)}</option>`).join('')}</select>`;
   const cls=`<input type="text" list="clslist" data-f="cls" value="${esc(i.cls)}" style="width:84px">`;
   const ar=(i.kind==='vcyl'||i.kind==='sphere')?Math.PI*i.r*i.r:Math.abs(areaOf(i.fp)); const [za,zb]=zr(i);
   return `<tr data-id="${esc(i.id)}" class="${sel.has(i.id)?'sel':''} ${i.include?'':'off'}">${cb(i)}<td><input type="checkbox" data-f="include" ${i.include?'checked':''}></td><td>${esc(i.id)}</td><td><input type="text" data-f="name" value="${esc(i.name)}"></td><td>${cls}</td><td>${shapeSel(i)}</td>
    <td>${num(za,0.05,'z0')}</td><td>${num(zb-za,0.05,'h')}</td><td>${num(zb,0.05,'z1')}</td><td>${rel}</td><td>${ps}</td>${grp(i)}<td>${ar.toFixed(2)}</td><td><input type="color" data-f="color" value="${i.color||CLS_COL[i.cls]||'#7048e8'}"></td><td title="${esc(i.layer)}">${esc(i.src||i.layer).slice(0,14)}</td><td title="${esc(i.note)}">${esc(i.note).slice(0,50)}</td><td>${z(i)}</td></tr>`}).join('')||'<tr><td colspan="17" class="hint">No surfaces yet - use <b>Pick inside</b>, <b>Walk edge</b>, <b>Closed entity</b> or <b>Box</b> (choose the <b>shape</b> first: extrusion, cylinder, sphere ...).</td></tr>';
 } else if(curTab==='pipe'){
  $('th').innerHTML='<tr>'+allcb+'<th>incl.</th><th>ID</th><th>name</th><th>kind</th><th>size</th><th>OD (m)</th><th>CL Z (m)</th><th>Z range</th><th>elbows R</th><th>length (m)</th><th>legs</th><th>group</th><th>note</th><th></th></tr>';
  const rows=S.items.filter(i=>isPipe(i)&&!i.candidate);
  $('tb').innerHTML=rows.map(i=>{ const isr=i.kind==='run', hasSize=isr||i.kind==='pipe'; const P=i.path||[]; const [za,zb]=zr(i);
    const legs=isr?(()=>{let v=0,h=0,sl=0;for(let k=1;k<P.length;k++){const dz=Math.abs(P[k][2]-P[k-1][2]),dh=Math.hypot(P[k][0]-P[k-1][0],P[k][1]-P[k-1][1]);if(dh<1e-6&&dz>1e-6)v++;else if(dz<1e-6)h++;else sl++}return `${h} horiz.${v?' · '+v+' vertical':''}${sl?' · '+sl+' sloped':''}`})():'';
    const kind=isr?(P.length>2?'run':'pipe'):i.kind;
    return `<tr data-id="${esc(i.id)}" class="${sel.has(i.id)?'sel':''} ${i.include?'':'off'}">${cb(i)}<td><input type="checkbox" data-f="include" ${i.include?'checked':''}></td><td>${esc(i.id)}</td><td><input type="text" data-f="name" value="${esc(i.name)}"></td><td>${kind}</td>
    <td>${hasSize?`<select data-f="nps">${Object.keys(NPS).concat(NPS[i.nps]?[]:[i.nps]).map(k=>`<option ${k===i.nps?'selected':''}>${esc(k)}</option>`).join('')}</select>`:''}</td><td>${hasSize?num(i.od,0.001,'od'):''}</td><td>${num(isr&&P.length?P[0][2]:i.z,0.01,'z')}</td><td>${za.toFixed(2)} → ${zb.toFixed(2)}</td>
    <td>${isr?`<input type="number" step="0.5" min="0" data-f="bendD" value="${i.bend>0?(i.bend/i.od).toFixed(1):0}" title="elbow radius in pipe diameters (0 = as drawn / as traced)">`:''}</td><td>${isr?runLen(i).toFixed(2):i.kind==='pipe'?Math.hypot(i.x2-i.x1,i.y2-i.y1).toFixed(2):''}</td><td>${legs}</td>${grp(i)}<td title="${esc(i.note)}">${esc(i.note).slice(0,60)}</td><td>${z(i)}</td></tr>`}).join('')||'<tr><td colspan="15" class="hint">No pipes yet - use <b>Trace pipe</b> (one click follows the whole run through elbows), <b>Route</b>, <b>Centre line</b> or <b>Pipe by edges</b> (step 5).</td></tr>';
 } else if(curTab==='leak'){
  $('th').innerHTML='<tr><th>confirmed</th><th>tag</th><th>kind</th><th>X (m)</th><th>Y (m)</th><th>Z (m)</th><th>note</th><th></th></tr>';
  $('tb').innerHTML=S.leaks.map((l,k)=>`<tr data-k="${k}" class="${l.confirmed?'':'off'}"><td><input type="checkbox" data-l="confirmed" ${l.confirmed?'checked':''}></td><td><input type="text" data-l="tag" value="${esc(l.tag)}"></td><td>${esc(l.kind)}</td><td><input type="number" step="0.01" data-l="x" value="${l.x}"></td><td><input type="number" step="0.01" data-l="y" value="${l.y}"></td><td><input type="number" step="0.01" data-l="z" value="${l.z}"></td><td title="${esc(l.note)}">${esc(l.note).slice(0,70)}</td><td><button onclick="zoomXY(${l.x},${l.y})">zoom</button> <button onclick="snapshot();S.leaks.splice(${k},1);changedLeaks()">del</button></td></tr>`).join('')||'<tr><td colspan="8" class="hint">No leak sources yet - use the <b>Leak source</b> tool (step 5).</td></tr>';
 } else {
  $('th').innerHTML='<tr><th></th><th>ID</th><th>kind</th><th>class</th><th>size</th><th>Z (m)</th><th>note</th><th></th></tr>';
  const rows=S.items.filter(i=>i.candidate);
  $('tb').innerHTML=rows.map(i=>{ const xs=i.fp.map(p=>p[0]),ys=i.fp.map(p=>p[1]); const L=(Math.max(...xs)-Math.min(...xs)).toFixed(2),Wd=(Math.max(...ys)-Math.min(...ys)).toFixed(2);
   const zz=(i.kind==='pipe'||i.kind==='valve')?'CL '+i.z.toFixed(2):i.z0.toFixed(2)+' → '+i.z1.toFixed(2);
   return `<tr data-id="${esc(i.id)}" class="cand ${sel.has(i.id)?'sel':''} ${i.include?'':'off'}">${cb(i)}<td>${esc(i.id)}</td><td>${i.kind}</td><td>${i.cls}</td><td>${L} x ${Wd}</td><td>${zz}</td><td title="${esc(i.note)}">${esc(i.note).slice(0,70)}</td><td><button onclick="accept(new Set(['${i.id}']))">accept</button><button onclick="reject(new Set(['${i.id}']))">reject</button>${z(i)}</td></tr>`}).join('')||'<tr><td colspan="8" class="hint">No candidates. "Suggest" (step 4) proposes items automatically; they wait here for your decision.</td></tr>';
 }}
// one field of one item (table, properties panel and top strip all go through here); returns false if nothing to do
function setField(it,f,v,el){
 if(f==='include') it.include=!!v; else if(f==='name') it.name=String(v); else if(f==='cls'){ const c=String(v).trim(); if(c&&it.kind!=='valve') it.cls=c } else if(f==='color') it.color=v; else if(f==='group') it.group=String(v).trim();
 else if(f==='bendD'){ if(it.kind==='run') it.bend=+v>0?+(+v*it.od).toFixed(4):0 }
 else if(f==='z'||f==='cl'){ if(it.kind==='run'){ const z0=it.path.length?it.path[0][2]:it.z; moveIt(it,0,0,+v-z0)} else if(it.kind==='pipe'||it.kind==='valve') it.z=+v; else return false }
 else if(['z0','h','z1'].includes(f)&&!(it.kind==='prism'||it.kind==='vcyl')){ if(isPipe(it)&&it.kind!=='run') return false; if(f==='z0') setZ0(it,+v); else if(f==='h') setH(it,+v); else setZ0(it,+v-(zr(it)[1]-zr(it)[0])) }
 else if(f==='nps'){ if(!(it.kind==='pipe'||it.kind==='run')||!v) return false; const old=it.nps; it.nps=v; if(NPS[v]){ const D=it.bend>0&&it.od>0?it.bend/it.od:0; it.od=NPS[v]; if(D) it.bend=+(D*it.od).toFixed(4)} if(old&&it.name.endsWith(' '+old)) it.name=it.name.slice(0,-old.length)+v }
 else if(f==='h'){ if(it.mode==='hole') it.z0=it.z1-(+v); else it.z1=it.z0+(+v) }
 else if(f==='z0'){ const h=it.z1-it.z0; it.z0=+v; if(it.mode!=='hole') it.z1=it.z0+h; if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent='';toast(it.id+' is now independent (its Z0 was typed)')} }
 else if(f==='z1'){ if(it.mode==='hole') it.z0=+v; else it.z1=Math.max(+v,it.z0+0.001) }
 else if(f==='mode'){ it.mode=v; if(it.mode!=='solid'&&!it.parent){ const p=containing(it.kind==='prism'?it.pts:fpOf(it),it); if(!p){it.mode='solid';toast('It is not inside another surface - choose the parent',true)} else it.parent=p.id} }
 else if(f==='parent'){ it.parent=v; if(it.parent&&it.mode==='solid') it.mode=(it.cls==='pit'&&it.kind==='prism')?'hole':'stack'; if(!it.parent) it.mode='solid' }
 else if(f==='r'){ if(!(it.kind==='vcyl'||it.kind==='sphere')||!(+v>0)) return false; if(it.kind==='sphere'){const zb=it.z-it.r; it.r=+v; it.z=zb+it.r} else it.r=+v }
 else if(f==='x'||f==='y'){ if(it.kind==='vcyl'||it.kind==='sphere'||it.kind==='valve') it[f]=+v; else return false }
 else if(f==='od'){ if(!(it.kind==='pipe'||it.kind==='run')||!(+v>0)) return false; it.od=+v; it.nps=''; for(const [k,q] of Object.entries(NPS)) if(Math.abs(q-it.od)<0.003) it.nps=k; if(!it.nps) it.nps='OD '+(it.od*1000).toFixed(0)+' mm' }
 else { it[f]=+v }
 return true}
$('tb').addEventListener('change',e=>{ const t=e.target; const tr=t.closest('tr'); if(!tr) return;
 if(curTab==='leak'){ const l=S.leaks[+tr.dataset.k]; const f=t.dataset.l; if(!l||!f) return; snapshot(); l[f]=f==='confirmed'?t.checked:(f==='tag'?t.value:+t.value); return changedLeaks()}
 const it=S.items.find(i=>i.id===tr.dataset.id); const f=t.dataset.f; if(!it||!f) return;
 if(f==='sel'){ t.checked?sel.add(it.id):sel.delete(it.id); renderTable(); draw(); return}
 if(f==='shape'){ sel=new Set([it.id]); return convertTo([it.id],t.value)}
 snapshot(); setField(it,f,t.type==='checkbox'?t.checked:t.value); changed()});
$('tb').addEventListener('click',e=>{ const tr=e.target.closest('tr'); if(!tr||!tr.dataset.id||e.target.closest('input,select,button')) return; const id=tr.dataset.id;
  if(e.shiftKey&&lastRow){ const ids=[...document.querySelectorAll('#tb tr[data-id]')].map(r=>r.dataset.id); const a=ids.indexOf(lastRow),b=ids.indexOf(id); if(a>=0&&b>=0){ for(let k=Math.min(a,b);k<=Math.max(a,b);k++) sel.add(ids[k]); renderTable(); draw(); return} }
  if(!e.ctrlKey&&!e.metaKey) sel.clear(); sel.has(id)?sel.delete(id):sel.add(id); lastRow=id; renderTable(); draw(); setGuide(); if(view!=='2d') gl3dDraw()});
function selRows(on){ for(const r of document.querySelectorAll('#tb tr[data-id]')) on?sel.add(r.dataset.id):sel.delete(r.dataset.id); renderTable(); draw(); setGuide()}
function zoomTo(id){const it=S.items.find(i=>i.id===id);const xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]);V.cx=(Math.min(...xs)+Math.max(...xs))/2;V.cy=(Math.min(...ys)+Math.max(...ys))/2;V.k=Math.min(W()/(Math.max(...xs)-Math.min(...xs)+4),H()/(Math.max(...ys)-Math.min(...ys)+4));sel=new Set([id]);if(view!=='2d')setView('2d');renderTable();draw()}
function zoomXY(x,y){V.cx=x;V.cy=y;V.k=Math.max(V.k,H()/8);if(view==='3d')setView('split');draw()}
"""
