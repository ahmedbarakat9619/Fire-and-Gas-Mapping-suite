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
// undo / redo: one command = the complete model before it (see page_core.CommandStack)
const HIST=new FGCore.CommandStack(()=>plain(),s=>restore(s),200), UNDO=HIST.done, REDO=HIST.undone; var THM={cv:'#fff',ink:'#18212b',mute:'#66768a',sel:'#000',cv3:[.96,.97,.98]}, HIDE=new Set();
let route=[],xform=null,lastRow=null;
// the plan has three canvases: the DXF (cvu, cached bitmap), the model (cvi) and what follows the mouse (cv, on top).
// `ctx` is the layer that is being painted
const cv=$('cv'),cvi=$('cvi'),cvu=$('cvu'),TCTX=cv.getContext('2d'),ICTX=cvi.getContext('2d'),UCTX=cvu.getContext('2d'); let ctx=TCTX;

function toast(t,err){const e=$('toast');e.textContent=t;e.className=err?'err':'';e.style.display='block';clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',err?9000:3500)}
// what changes the drawing on the server and the automatic save go one after the other, never at the same time: a save that overtakes a
// command would put the drawing back to the state before it
const WIRE=/^\/api\/(open|upload|session\/load|settings|window|origin|recognise|suggest|leaks|convert|make|edit|doctor\/fix|items\/(convert|repair)|smart\/pick|asset\/(create|fit|update|assign|leaks))$/; let WIRED=0;
async function api(path,body,raw){ if(body===undefined||!WIRE.test(path.split('?')[0])||body&&body.preview) return api1(path,body,raw);
  if(savePending&&S&&S.open&&/open|upload|load/.test(path)) await flushSave(true).catch(()=>{});       // the last edits of the drawing that is put away
  while(SAVING) await SAVING.catch(()=>{}); WIRED++; try{ return await api1(path,body,raw)} finally{ setTimeout(()=>{ WIRED--; if(!WIRED&&savePending) queueSaveLater()})} }
async function api1(path,body,raw){
  const o=body===undefined?{}:{method:'POST',body:raw?body:JSON.stringify(body)};
  const r=await fetch(path,o); const j=await r.json();
  if(!r.ok||j.error){if(j.trace) console.warn(j.trace); toast((window.AR&&j.error_ar)||j.error||'error',true);throw j}
  return j}
// what the server holds of each item, as text: a save sends only the items that are different from it
const SRV={rev:0,by:new Map()}, itemStr=({fp,fpx,...r})=>JSON.stringify(r);
function synced(j){ SRV.rev=j.rev||0; SRV.by=new Map((j.items||[]).map(i=>[i.id,itemStr(i)]))}
function syncedPart(j){ if(!j.rev||j.base!==SRV.rev){ SRV.rev=0; return} SRV.rev=j.rev; for(const id of j.removed||[]) SRV.by.delete(id); for(const i of j.items||[]) SRV.by.set(i.id,itemStr(i))}
function setState(j){S=j; synced(j); CLS_COL=Object.assign({},j.cls_color||{}); for(const it of (S.items||[])) it.fp=it.fp||fpOf(it); refreshSide(); renderTable(); draw(); if(view!=='2d') mesh3dLater()}
function invalidateGraph(){graph=null;graphBusy=null;hover=null;snapRes=null}
async function loadGeo(fitView){ if(!S||!S.open) return; [G,TX]=await Promise.all([api('/api/geometry?all=1'),api('/api/texts?all=1').then(j=>j.texts)]); computeBB(); if(fitView) fit(); draw(); notifyApp()}
function computeBB(){ if(G.extents){ geoBB=G.extents.slice(); return} let x0=1e18,y0=1e18,x1=-1e18,y1=-1e18;for(const [l,f] of G.polys){for(let i=0;i<f.length;i+=2){const x=f[i],y=f[i+1];if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y}}geoBB=[x0,y0,x1,y1]}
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
async function afterOpen(j){ undoReset(); invalidateGraph(); setState(j); await loadGeo(true); openStep(S.items.length||frameDone()?4:2); setGuide(); toast('Opened '+j.name+(S.items.length?' - previous work restored':''))}
async function browseDxf(){ try{ const r=await fetch('/study/pick',{method:'POST',body:JSON.stringify({kind:'open',title:'Open drawing (DXF or DWG)',filters:[['Drawings','*.dxf;*.dwg'],['AutoCAD DXF','*.dxf'],['AutoCAD DWG','*.dwg']]})}); const j=await r.json();
  if(!j.native){ if(document.body.classList.contains('nodrw')) return $('upl').click(); toast('Type or paste the full path of the DXF, or use "or upload" below.'); $('path').focus(); return} if(j.path){ $('path').value=j.path; openPath()} }catch(e){} }
async function openPath(){ afterOpen(await api('/api/open',{path:$('path').value}))}
async function upload(inp){ const f=inp.files[0]; if(!f) return; const buf=await f.arrayBuffer(); toast('Uploading '+f.name+' ...');
  afterOpen(await api('/api/upload?name='+encodeURIComponent(f.name),buf,true))}
async function setSettings(d){ await flushSave(); if('units' in d||'rot_deg' in d) undoReset(); const j=await api('/api/settings',d); invalidateGraph(); setState(j); if('units' in d||'rot_deg' in d) await loadGeo(true); else if('roles' in d) notifyApp()}
function notifyApp(){ try{ if(window.parent!==window) window.parent.postMessage({type:'drawing-changed'},location.origin)}catch(e){} }
async function clearWindow(){ await flushSave(); invalidateGraph(); setState(await api('/api/window',{clear:true})); await loadGeo(true)}
async function loadSession(){ undoReset(); invalidateGraph(); setState(await api('/api/session/load',{path:$('sesspath').value})); await loadGeo(true); openStep(4)}
async function saveTol(){ await flushSave(); const sn=+$('tsnap').value/1000, gp=+$('tgap').value/1000; if(!(sn>0)) return toast('Snap must be > 0',true);
  invalidateGraph(); setState(await api('/api/settings',{defaults:{trace_snap:sn,trace_gap:gp,trace_ignore_piping:$('tpipe').checked?1:0}})); await ensureGraph(); toast('Trace graph rebuilt')}
const clsH=c=>{ const d=S&&S.defaults||{}; return {equipment:d.equipment_h,building:d.building_h,structure:d.structure_h,slab:d.slab_h,vessel:d.vessel_h,pit:d.pit_depth,roof:d.roof_h,custom:d.custom_h}[c]};
function clsDefaults(){ if(IDLE_M.includes(mode)&&sel.size) return;   // the strip shows a selected item: only its class changes
  const c=$('newcls').value.trim(), d=S?S.defaults:{}; if(c==='auto'){ $('newz0').value=$('newh').value=''; $('newz0').placeholder=$('newh').placeholder='auto'; return toolVals(false)} const h=clsH(c);
  if(h!==undefined){$('newh').value=(+h).toFixed(2)} $('newz0').value=c==='pit'?(-(+h||1)).toFixed(2):'0'; toolVals(false)}
function refreshSide(){
  if(!S||!S.open){ $('info').innerHTML='Work folder: <b>'+(S?S.workdir:'')+'</b>'; return}
  $('hdrfile').textContent='\u200e'+S.source;$('hdrfile').title=S.source;
  const i=S.info; $('info').innerHTML=`<b>${esc(S.name)}</b><br>DXF ${i.dxfversion} &middot; $INSUNITS: ${i.insunits} &middot; ${i.n_entities} entities &middot; ${Object.keys(i.layers).length} layers`;
  $('units').innerHTML=S.units_all.map(u=>`<option ${u==S.settings.units?'selected':''}>${u}</option>`).join('');
  $('rot').value=S.settings.rot_deg||0; $('unitsWhy').textContent=i.units_reason;
  const w=S.settings.window; $('frame').innerHTML=`Origin (drawing units): <b>${(+S.settings.origin_x).toFixed(1)}, ${(+S.settings.origin_y).toFixed(1)}</b><br>Window: <b>${w&&w.length?w.map(v=>(+v).toFixed(0)).join(', '):'whole drawing'}</b>`;
  renderLayers();
  { const all=[...new Set([...(S.classes||[]),'vessel','pipe',...S.items.map(i=>i.cls)])]; $('clslist').innerHTML=all.map(c=>`<option value="${esc(c)}">`).join('')+'<option value="auto">'; if(!$('newcls').value){$('newcls').value='auto';clsDefaults()} }
  for(const k of ['pipe_cl_z','min_vessel_r']){const e=$('df_'+k); if(e&&document.activeElement!==e) e.value=S.defaults[k]}
  if(document.activeElement!==$('tsnap')) $('tsnap').value=(S.defaults.trace_snap*1000).toFixed(1);
  if(document.activeElement!==$('tgap')) $('tgap').value=(S.defaults.trace_gap*1000).toFixed(0);
  $('tpipe').checked=(S.defaults.trace_ignore_piping===undefined?1:+S.defaults.trace_ignore_piping)>=0.5;
  $('outdir').value=S.out_dir||'';
  const surf=S.items.filter(x=>isSurf(x)&&!x.candidate), pipes=S.items.filter(x=>isPipe(x)&&!x.candidate), cand=S.items.filter(x=>x.candidate);
  $('counts').textContent=`${surf.filter(x=>x.include).length} surfaces · ${pipes.filter(x=>x.include).length} pipes/valves · ${S.leaks.filter(l=>l.confirmed).length} leaks · ${cand.length} candidates`;
  $('tb_cand').textContent=`Proposals${cand.length?' ('+cand.length+')':''}`;
  const done=(n,ok,txt)=>{$('st'+n).classList.toggle('done',!!ok);$('st'+n+'s').textContent=txt||''};
  done(1,S.open,S.name); done(2,frameDone(),frameDone()?'window set':''); done(3,true,'');
  done(4,surf.length,surf.length?surf.length+' surfaces':''); done(5,pipes.length||S.leaks.length,pipes.length?pipes.length+' pipes':''); done(6,false,'');
  done(7,S.last_export&&S.last_export.ok,S.last_export?(S.last_export.ok?'exported':'check!'):'');
  const leg=Object.entries(CLS_COL).filter(([k])=>!['pipe','valve'].includes(k)||true).map(([k,c])=>`<div><span style="background:${c}"></span>${k}</div>`).join('');
  $('legend').innerHTML=leg+'<div><span style="border:1.5px dashed #9c36b5"></span>candidate</div><div><span style="background:#e64980"></span>closed gap</div><div><span style="background:#c92a2a;border-radius:50%"></span>leak</div>';
  if(S.last_export) showExport(S.last_export); if(window.expOpts) expOpts();
}
async function setRole(l,r){ snapshot(); S.roles[l]=r; await saveLayers()}
// layer edits are drawn at once; the trace graph is rebuilt when a tool needs it
async function saveLayers(){ invalidateGraph(); draw(); renderLayers(); await setSettings({roles:S.roles,locked:S.locked||[]}); renderLayers(); if(!['select','pan'].includes(mode)) ensureGraph().catch(()=>{})}
// a very large drawing: the whole of it takes minutes, what is on the screen seconds
const HUGE=60000, onScreen=()=>[wx(0),wy(H()),wx(W()),wy(0)];
async function suggestRun(area){ if(!S||!S.open) return toast('Open a DXF first',true);
  if(!area&&view!=='3d'&&((S.info||{}).n_entities||0)>HUGE){ const v=await new Promise(res=>{ const all=['The whole drawing',()=>res(null)], win=['Only what is on the screen',()=>res(onScreen())]; notify('This drawing is very large: recognising all of it can take a few minutes.',{id:'huge',kind:'w',sticky:true,closed:()=>res(false),actions:[win,all]})}); if(v===false) return; area=v}
  snapshot(); await flushSave();
  await api('/api/settings',{defaults:{pipe_cl_z:+$('df_pipe_cl_z').value,min_vessel_r:+$('df_min_vessel_r').value}}); progOn('Recognising the drawing');
  let j; try{ j=await api('/api/suggest',area?{area}:{})} finally{ progOff()} if(j.cancelled) return toast('Cancelled: nothing was changed'); setState(j); const r=j.recognition;
  $('recsum').innerHTML=Object.entries(r).map(([k,v])=>`${k}: <b>${v}</b>`).join(' · '); sideTab('prop'); toast(r.candidates+' candidates - accept the good ones in the Proposals panel')}
// the folder dialog opens at the last folder; null = cancelled, undefined = no dialog on this computer (the typed folder is used)
async function pickOut(){ let j; try{ j=await (await fetch('/study/pick',{method:'POST',body:JSON.stringify({kind:'folder',title:tr('Choose the folder for the export files'),initial:S.last_folder||S.out_dir})})).json()}catch(e){ return undefined} return !j.native?undefined:j.path||null}
async function browseOut(){ if(!S||!S.open) return toast('Open a DXF first',true); const d=await pickOut(); if(d===undefined){ $('outdir').focus(); return toast('Type the folder in the box')} if(d) $('outdir').value=d; return d}
async function doExport(same){ if(!S||!S.open) return toast('Open a DXF first',true); let dir=$('outdir').value.trim(); if(same!==true){ const d=await pickOut(); if(d===null) return toast('Export cancelled: no folder was chosen'); if(d) dir=d} toast('Exporting ...'); await flushSave(); const j=await api('/api/export',{out_dir:dir}); setState(j); if(DWGBY&&dwgWanted()) dwgFiles(); toast(j.export.ok?'Export OK - all DXF checks passed':'Export finished with DXF check problems',!j.export.ok); return j}
// a DWG beside every DXF, made by the AutoCAD / ODA File Converter of this PC ('' = there is none)
let DWGBY=null, DWGASK='', DWGRUN=false; const dwgWanted=()=>{ try{ return localStorage.getItem('fg_dwg')!=='0'}catch(e){ return true} };
async function dwgAsk(){ if(DWGBY!==null) return; DWGBY=''; try{ const j=await (await fetch('/api/dwg')).json(); DWGBY=j.by||''; DWGASK=j.ask||''; if(window.expOpts) expOpts()}catch(e){ DWGBY=null} }
function dwgOpt(on){ try{ localStorage.setItem('fg_dwg',on?'1':'0')}catch(e){} if(on&&S.last_export&&!(S.last_export.dwg||[]).length) dwgFiles()}
async function dwgFiles(asked){ const e=S.last_export; if(!e||DWGRUN) return; DWGRUN=true; showExport(e); try{ const r=await (await fetch('/api/dwg',{method:'POST',body:JSON.stringify({asked:asked===true,files:Object.values(e.files).filter(f=>/\.dxf$/i.test(f))})})).json(); e.dwg=r.files||[]; e.dwgbad=(r.errors||[]).map(x=>window.AR?x.ar:x.en); if(r.error) e.dwgbad=[r.error]; if(e.dwg.length) toast(e.dwg.length+' DWG file(s) written')}catch(x){ e.dwgbad=[String(x)]} finally{ DWGRUN=false; if(S.last_export===e||S.last_export) showExport(Object.assign(S.last_export,{dwg:e.dwg,dwgbad:e.dwgbad}))} }
function showExport(r){ const f=r.files, c=r.checks; const link=(k,t)=>f[k]?`<div><a href="/api/file?path=${encodeURIComponent(f[k])}" target="_blank">${t}</a></div>`:'';
  const chk=k=>c[k]?(c[k].ok?'<span class="badge ok">DXF check OK</span>':`<span class="badge bad">check: ${esc(JSON.stringify(c[k]))}</span>`):'';
  $('exp').innerHTML=link('2d_dxf','2D local DXF')+chk('2d')+link('3d_dxf','3D obstructions DXF')+chk('3d')+link('3d_open_dxf','Semi-open and reference items (3D DXF, for viewing only)')+` <span class="kv">${c['3d']?c['3d'].items+' items, '+c['3d'].faces+' faces':''}</span>`+(r.dwg||[]).map(f=>`<div><a href="/api/file?path=${encodeURIComponent(f)}" target="_blank">${esc(f.split(/[\\/]/).pop())}</a></div>`).join('')+(DWGRUN?`<div class="kv">Making the DWG files …</div>`:'')+(r.dwgbad||[]).map(t=>`<div class="ck w">${esc(t)}</div>`).join('')+link('xlsx','Detect3D items (xlsx)')+link('csv','Items CSV')+link('png','Overlay check (PNG)')+link('session','Session JSON')+`<div class="kv">Folder: ${esc(S.out_dir)}</div>`}
async function closeTool(){ if(!await askBar('Save the session and close the program?','Close the program')) return; try{await flushSave()}catch(e){}
  try{await fetch('/api/shutdown',{method:'POST',body:'{}'})}catch(e){} $('closed').style.display='flex'}
function esc(t){return String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}

// ---------------------------------------------------------------- view / canvas
let CVR=null; function resize(){const r=$('v2').getBoundingClientRect(); if(!r.width) return;
  // a second row in the options strip or the opened table must not move the drawing under the mouse
  if(CVR&&S&&S.open&&CVR.width===r.width&&CVR.left===r.left&&Math.abs(CVR.height-r.height)>.5) V.cy-=((r.top+r.height/2)-(CVR.top+CVR.height/2))*DPR()/V.k; CVR=r; for(const c of [cvu,cvi,cv]){ c.width=r.width*DPR(); c.height=r.height*DPR()} UKEY=''; draw(); if(window.gl3dResize) gl3dResize()}
window.addEventListener('resize',resize);
const W=()=>cv.width, H=()=>cv.height;
const sx=x=>(x-V.cx)*V.k+W()/2, sy=y=>H()/2-(y-V.cy)*V.k;
const wx=px=>(px-W()/2)/V.k+V.cx, wy=py=>(H()/2-py)/V.k+V.cy;
function fit(){ if(!geoBB) return; let [x0,y0,x1,y1]=geoBB; if(G&&G.window){const xs=G.window.map(p=>p[0]),ys=G.window.map(p=>p[1]);x0=Math.min(...xs);x1=Math.max(...xs);y0=Math.min(...ys);y1=Math.max(...ys)}
  V.cx=(x0+x1)/2;V.cy=(y0+y1)/2;V.k=Math.min(W()/((x1-x0)||1),H()/((y1-y0)||1))*0.92;draw()}
function setView(v){view=v; for(const [id,k] of [['vt2','2d'],['vts','split'],['vt3','3d']]) $(id).classList.toggle('on',v===k);
  const w0=cv.width; $('v2').style.display=v==='3d'?'none':'block'; $('v3').style.display=v==='2d'?'none':'block'; resize(); if(w0&&cv.width&&v!=='3d') V.k*=cv.width/w0; if(window.gl3dResize) gl3dResize();
  if(v!=='2d'){openStep(6); gl3dShow()} draw(); setGuide()}
const isRef=it=>it.kind==='ref'||it.kind==='mark';   // construction lines and markers: never exported
const fpArea=it=>isRef(it)?0:fpInfo(it.fp).a-(it.holes||[]).reduce((a,h)=>a+Math.abs(areaOf(h)),0);
const isSurf=it=>it.kind==='asset'&&!['pipe','valve'].includes(it.cls)||it.kind==='prism'||it.kind==='vcyl'||it.kind==='sphere'||(it.kind==='run'&&it.cls!=='pipe');
const isPipe=it=>it.kind==='asset'&&['pipe','valve'].includes(it.cls)||it.kind==='pipe'||it.kind==='valve'||(it.kind==='run'&&it.cls==='pipe');
function zr(it){ if(it.kind==='run'){const zs=(it.path||[]).map(p=>p.length>2?p[2]:it.z);return [Math.min(...zs)-it.od/2,Math.max(...zs)+it.od/2]}
  if(it.kind==='ref'){const zs=(it.path||[]).map(p=>p.length>2?p[2]:it.z);return zs.length?[Math.min(...zs),Math.max(...zs)]:[it.z,it.z]} if(it.kind==='mark') return [it.z,it.z];
  if(it.kind==='sphere') return [it.z-it.r,it.z+it.r]; if(it.kind==='pipe') return [it.z-it.od/2,it.z+it.od/2]; if(it.kind==='valve') return [it.z-it.lz/2,it.z+it.lz/2]; return [it.z0,it.z1]}
function shapeOf(it){ if(it.kind==='run') return it.path.length===2&&Math.abs(it.path[0][2]-it.path[1][2])<1e-6&&it.cls!=='pipe'?'hcyl':'run'; return it.kind}
function runLen(it){let L=0;const P=it.path||[];for(let i=1;i<P.length;i++)L+=Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1],(P[i][2]||0)-(P[i-1][2]||0));return L}
function hashCol(t){let h=0;for(const c of String(t))h=(h*31+c.charCodeAt(0))>>>0;return 'hsl('+(h%360)+',55%,45%)'}
function colOf(it){return it.color||CLS_COL[it.cls]||toHex(hashCol(it.cls))}
function toHex(c){const d=document.createElement('canvas').getContext('2d');d.fillStyle=c;return d.fillStyle}
function areaOf(p){let a=0;for(let i=0,j=p.length-1;i<p.length;j=i++)a+=(p[j][0]*p[i][1]-p[i][0]*p[j][1]);return a/2}
// colours that would vanish on the background are adapted (the drawing itself is painted by page_view.py)
function lumOf(h){const [r,g,b]=hexRgb(h).map(v=>v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4));return 0.2126*r+0.7152*g+0.0722*b}
function readable(col,bg,min){ const L=(a,b)=>(Math.max(a,b)+0.05)/(Math.min(a,b)+0.05), lb=lumOf(bg); if(L(lumOf(col),lb)>=min) return col; let c=hexRgb(col); if(Math.max(...c)-Math.min(...c)<0.04){ const v=1-c[0]; c=[v,v,v]} const to=lb>0.4?0:1; for(let k=0;k<12;k++){ const h='#'+c.map(v=>Math.round(v*255).toString(16).padStart(2,'0')).join(''); if(L(lumOf(h),lb)>=min) return h; c=c.map(v=>v+(to-v)*0.25)} return to?'#ffffff':'#000000'}
const layerOn=l=>(S.roles[l]||'auto')!=='hide'&&(!SOLO||SOLO===l);
let SOLO='';
let DRAWQ=0, ITEMS_DIRTY=true, UKEY='';
const paintQ=()=>{ if(!DRAWQ) DRAWQ=requestAnimationFrame(()=>{DRAWQ=0; paintPlan()}) };
function draw(){ ITEMS_DIRTY=true; paintQ()}      // the model or the view changed
function drawTop(){ paintQ()}                      // only the mouse moved: the model layer is kept
function drawView(){ paintQ()}                     // only the view moved: the picture of the model goes along
function drawNow(){ ITEMS_DIRTY=true; paintPlan()}
function paintPlan(){ if(!G||!S||view==='3d'){ for(const c of [UCTX,ICTX,TCTX]) c.clearRect(0,0,W(),H()); UKEY=''; return} const d=DPR(), t0=performance.now();
  try{ ctx=UCTX; paintUnder(d); if(ITEMS_DIRTY||V.cx!==paintPlan.x||V.cy!==paintPlan.y||V.k!==paintPlan.k){ ctx=ICTX; ctx.setTransform(1,0,0,1,0,0); ctx.clearRect(0,0,W(),H()); clearTimeout(MIT);
      if(!ITEMS_DIRTY&&manyItems()) moveItems(d); else { MI=null; paintItems(d)} ITEMS_DIRTY=false; paintPlan.x=V.cx; paintPlan.y=V.cy; paintPlan.k=V.k}
    ctx=TCTX; ctx.setTransform(1,0,0,1,0,0); ctx.clearRect(0,0,W(),H()); paintTop(d)} finally{ ctx=TCTX} frameTick(performance.now()-t0)}
// a large model while the view moves: one picture with a margin is shifted / scaled, and drawn sharp again when the view rests
let MI=null, MIC=null, MIT=0; const manyItems=()=>{ let n=0; for(const i of S.items) n+=6+(i.fp?i.fp.length:0); return n>1200};
function moveItems(d){ if(!MI){ const m=.25, w=Math.ceil(W()*(1+2*m)), h=Math.ceil(H()*(1+2*m)), c=MIC=MIC||document.createElement('canvas'); if(c.width!==w||c.height!==h){ c.width=w; c.height=h}
    ctx=c.getContext('2d'); ctx.setTransform(1,0,0,1,0,0); ctx.clearRect(0,0,w,h); ctx.setTransform(1,0,0,1,(w-W())/2,(h-H())/2); VPAD=m; try{ paintItems(d)} finally{ VPAD=0} MI={c,w,h,cx:V.cx,cy:V.cy,k:V.k}; ctx=ICTX}
  const s=V.k/MI.k, x=(MI.cx-V.cx)*V.k+W()/2-MI.w/2*s, y=H()/2-(MI.cy-V.cy)*V.k-MI.h/2*s; if((x>1||y>1||x+MI.w*s<W()-1||y+MI.h*s<H()-1)&&(MI.cx!==V.cx||MI.cy!==V.cy||MI.k!==V.k)){ MI=null; return moveItems(d)}   // beyond its margin
  ctx.drawImage(MI.c,s===1?Math.round(x):x,s===1?Math.round(y):y,MI.w*s,MI.h*s); MIT=setTimeout(draw,140)}
// area and box of an outline, kept as long as the outline is the same
let VPAD=0; const FPI=new WeakMap(); function fpInfo(fp){ let r=FPI.get(fp); if(!r||r.n!==fp.length||r.p!==fp[0]){ let x0=1e18,y0=1e18,x1=-1e18,y1=-1e18; for(const p of fp){ if(p[0]<x0)x0=p[0]; if(p[0]>x1)x1=p[0]; if(p[1]<y0)y0=p[1]; if(p[1]>y1)y1=p[1]} r={n:fp.length,p:fp[0],a:Math.abs(areaOf(fp)),b:[x0,y0,x1,y1]}; FPI.set(fp,r)} return r}
function paintItems(d){ const VX0=wx(-VPAD*W()-60*d),VX1=wx((1+VPAD)*W()+60*d),VY1=wy(-VPAD*H()-60*d),VY0=wy((1+VPAD)*H()+60*d), inView=it=>{ if(isRef(it)||!it.fp||!it.fp.length) return true; const b=fpInfo(it.fp).b, r=it.r||0; return b[0]-r<=VX1&&b[2]+r>=VX0&&b[1]-r<=VY1&&b[3]+r>=VY0};
  if(G.window){ctx.setLineDash([8,5]);ctx.strokeStyle='#2b8a3e';ctx.lineWidth=1.5*d;poly(G.window,true);ctx.stroke();ctx.setLineDash([])}
  const showEx=$('showex').checked;
  const its=S.items.filter(it=>(it.include||showEx||it.candidate)&&!hid(it)&&inView(it)).sort((a,b)=>fpArea(b)-fpArea(a));
  ctx.font=(11*d)+'px Segoe UI';
  for(const it of its){ const c=inkOf(it); if(isRef(it)){ paintRef(it,sel.has(it.id)?THM.sel:c,sel.has(it.id)?2.4:1.3); continue} itemPath(it);
    paintBody(it,c,d);
    if(sel.has(it.id)){ctx.strokeStyle=THM.sel;ctx.lineWidth=2.6*d;ctx.stroke()}
    if(it.fpx) libSym(it,sel.has(it.id)?THM.sel:it.include?c:'#adb5bd');
    if(it.kind==='run'&&it.path.length>1){ctx.strokeStyle=sel.has(it.id)?THM.sel:'#ffffffcc';ctx.lineWidth=1*d;ctx.setLineDash([6,3,1,3]);poly(it.path,false);ctx.stroke();ctx.setLineDash([]);
      for(let i=1;i<it.path.length;i++){const a=it.path[i-1],b=it.path[i];if(Math.hypot(b[0]-a[0],b[1]-a[1])<1e-6&&Math.abs(b[2]-a[2])>1e-6){ctx.beginPath();ctx.arc(sx(b[0]),sy(b[1]),Math.max(4*d,it.od/2*V.k),0,7);ctx.strokeStyle='#0b7285';ctx.lineWidth=2*d;ctx.stroke()}}}
    for(const q of it.closures||[]){ctx.strokeStyle='#e64980';ctx.lineWidth=3*d;ctx.beginPath();ctx.moveTo(sx(q[0]),sy(q[1]));ctx.lineTo(sx(q[2]),sy(q[3]));ctx.stroke()}
    if(isSurf(it)&&(it.include||it.candidate)){ const xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]); const wpx=(Math.max(...xs)-Math.min(...xs))*V.k, hpx=(Math.max(...ys)-Math.min(...ys))*V.k;
      if(wpx>60*d&&hpx>22*d){ const cx=xs.reduce((a,b)=>a+b)/xs.length, cy=ys.reduce((a,b)=>a+b)/ys.length; ctx.fillStyle=THM.ink; ctx.textAlign='center';
        ctx.fillText(it.name,sx(cx),sy(cy)-2*d); ctx.fillStyle=THM.mute; ctx.fillText((it.mode==='hole'?'bottom ':'top ')+(it.mode==='hole'?it.z0:zr(it)[1]).toFixed(2)+' m',sx(cx),sy(cy)+11*d); ctx.textAlign='left'}}}
  if(graph&&['pick','walk'].includes(mode)){ctx.strokeStyle='#e64980';ctx.lineWidth=2.5*d;ctx.beginPath();for(const q of graph.closures){ctx.moveTo(sx(q[0]),sy(q[1]));ctx.lineTo(sx(q[2]),sy(q[3]))}ctx.stroke()}
  const lblLeak=S.leaks.length<12||V.k>60*d;
  for(const l of S.leaks){const x=sx(l.x),y=sy(l.y),rj=leakState(l)==='rejected',c=l.confirmed?'#c92a2a':rj?'#868e96':'#f08c00'; if(!zIn(l.z)||rj&&!$('showex').checked&&LKF!=='rejected') continue; ctx.beginPath();ctx.arc(x,y,(l.confirmed?5:3.5)*d,0,7);
    ctx.strokeStyle=c;ctx.lineWidth=1.8*d;ctx.stroke();if(l.confirmed){ctx.fillStyle=c;ctx.fill()} if(l.confirmed||lblLeak){ctx.fillStyle=c;ctx.fillText(l.tag,x+7*d,y-6*d)}}
  paintOrigin(d)}
function paintTop(d){ ctx.font=(11*d)+'px Segoe UI';
  // tool feedback
  if(mode==='pick'&&hover){itemPath({fp:hover.pts,holes:hover.holes});ctx.fillStyle='rgba(232,89,12,.22)';ctx.fill('evenodd');ctx.strokeStyle='#e8590c';ctx.lineWidth=2*d;ctx.stroke();
    for(const q of hover.closures){ctx.strokeStyle='#e64980';ctx.lineWidth=4*d;ctx.beginPath();ctx.moveTo(sx(q[0]),sy(q[1]));ctx.lineTo(sx(q[2]),sy(q[3]));ctx.stroke()}}
  if(splitT){const it=S.items.find(i=>i.id===splitT);if(it){poly(it.fp,true);ctx.strokeStyle=THM.win;ctx.lineWidth=3*d;ctx.stroke()}}
  const cur=curPt();
  ctx.strokeStyle='#e8590c';ctx.lineWidth=1.6*d;
  if(drag&&drag.lasso){ const x0=drag.w[0],xs=drag.lasso.map(p=>p[0]),cross=isCross((Math.min(...xs)+Math.max(...xs))/2<x0); poly(drag.lasso,true); ctx.fillStyle=cross?'rgba(47,158,68,.10)':'rgba(24,100,171,.10)'; ctx.fill(); ctx.strokeStyle=cross?THM.cross:THM.win; if(cross) ctx.setLineDash([6,4]); ctx.stroke(); ctx.setLineDash([])}
  if(drag&&drag.rect&&cur){const a=drag.w,b=cur,cross=mode==='select'&&isCross(b[0]<a[0]);poly([[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]],true);
    if(mode==='select'){ctx.fillStyle=cross?'rgba(47,158,68,.10)':'rgba(24,100,171,.10)';ctx.fill();ctx.strokeStyle=cross?THM.cross:THM.win} if(cross||mode!=='select')ctx.setLineDash([6,4]);ctx.stroke();ctx.setLineDash([])}
  if(route.length){ctx.strokeStyle='#1971c2';ctx.lineWidth=2.5*d;poly(route,false);ctx.stroke(); if(cur&&!drag){ctx.setLineDash([6,4]);const a=route[route.length-1];ctx.beginPath();ctx.moveTo(sx(a[0]),sy(a[1]));ctx.lineTo(sx(cur[0]),sy(cur[1]));ctx.stroke();ctx.setLineDash([]);
      const L=Math.hypot(cur[0]-a[0],cur[1]-a[1]),ang=Math.atan2(cur[1]-a[1],cur[0]-a[0])*180/Math.PI;ctx.fillStyle='#1971c2';ctx.fillText(L.toFixed(3)+' m  '+ang.toFixed(1)+'°  Z '+a[2].toFixed(2),sx(cur[0])+10*d,sy(cur[1])+18*d)}
    for(let i=0;i<route.length;i++){const p=route[i];ctx.fillStyle='#1971c2';ctx.fillRect(sx(p[0])-3*d,sy(p[1])-3*d,6*d,6*d); if(i&&Math.abs(p[2]-route[i-1][2])>1e-6){ctx.fillText('↕ '+route[i-1][2].toFixed(2)+'→'+p[2].toFixed(2),sx(p[0])+8*d,sy(p[1])-8*d)}}}
  if(xform&&xform.base&&cur&&!drag){ const b=xform.base; ctx.strokeStyle='#e8590c';ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(sx(b[0]),sy(b[1]));ctx.lineTo(sx(cur[0]),sy(cur[1]));ctx.stroke();ctx.setLineDash([]);
    const ang=xform.kind==='rotate'?(xform.ref?Math.atan2(cur[1]-b[1],cur[0]-b[0])-Math.atan2(xform.ref[1]-b[1],xform.ref[0]-b[0]):0):0, dx=cur[0]-b[0],dy=cur[1]-b[1];
    if(xform.kind!=='rotate'||xform.ref){ ctx.strokeStyle='#e8590c';ctx.lineWidth=1.5*d; for(const it of selItems()){ const T=p=>xform.kind==='rotate'?rotP(p,b,ang):[p[0]+dx,p[1]+dy]; itemPath({kind:it.kind,closed:it.closed,fp:it.fp.map(T),holes:(it.holes||[]).map(h=>h.map(T))}); ctx.stroke() }
      ctx.fillStyle='#e8590c'; ctx.fillText(xform.kind==='rotate'?(ang*180/Math.PI).toFixed(1)+'°':`dx ${dx.toFixed(3)}  dy ${dy.toFixed(3)} m`,sx(cur[0])+10*d,sy(cur[1])+18*d)}}
  if(draft.length){ poly(draft,false); ctx.stroke(); if(cur&&!drag&&!(MAG&&MAG.pts)){ctx.setLineDash([6,4]);const a=draft[draft.length-1];ctx.beginPath();ctx.moveTo(sx(a[0]),sy(a[1]));ctx.lineTo(sx(cur[0]),sy(cur[1]));ctx.stroke();ctx.setLineDash([]);
      const L=Math.hypot(cur[0]-a[0],cur[1]-a[1]),ang=Math.atan2(cur[1]-a[1],cur[0]-a[0])*180/Math.PI; ctx.fillStyle='#e8590c'; ctx.fillText(L.toFixed(3)+' m  '+ang.toFixed(1)+'°',sx(cur[0])+10*d,sy(cur[1])+18*d)}
    for(const p of draft){ctx.fillStyle='#e8590c';ctx.fillRect(sx(p[0])-2.5*d,sy(p[1])-2.5*d,5*d,5*d)}
    if(mode==='walk'&&draft.length>=3){ctx.strokeStyle='#2b8a3e';ctx.lineWidth=2*d;ctx.beginPath();ctx.arc(sx(draft[0][0]),sy(draft[0][1]),7*d,0,7);ctx.stroke()}}
  if(chainsPv&&chainsPv.length){const c=chainsPv[chainIdx%chainsPv.length];const st=draft[draft.length-1];ctx.strokeStyle='#2b8a3e';ctx.lineWidth=3*d;ctx.setLineDash([7,4]);poly([st,...c],false);ctx.stroke();ctx.setLineDash([])}
  if(pipeP1){ctx.strokeStyle='#1971c2';ctx.lineWidth=2*d;ctx.beginPath();ctx.arc(sx(pipeP1[0]),sy(pipeP1[1]),6*d,0,7);ctx.stroke()}
  drawGrips(); if(window.paintDraft) paintDraft(); hud();
}
function glyph(s){const x=sx(s.x),y=sy(s.y),r=6*DPR();ctx.strokeStyle='#d9480f';ctx.lineWidth=2*DPR();ctx.beginPath();
  if(s.kind==='end'){ctx.rect(x-r,y-r,2*r,2*r)}
  else if(s.kind==='int'){ctx.moveTo(x-r,y-r);ctx.lineTo(x+r,y+r);ctx.moveTo(x+r,y-r);ctx.lineTo(x-r,y+r)}
  else if(s.kind==='mid'){ctx.moveTo(x,y-r);ctx.lineTo(x+r,y+r);ctx.lineTo(x-r,y+r);ctx.closePath()}
  else if(s.kind==='near'){ctx.moveTo(x-r,y-r);ctx.lineTo(x+r,y-r);ctx.lineTo(x-r,y+r);ctx.lineTo(x+r,y+r);ctx.closePath()}
  else if(s.kind==='perp'){ctx.moveTo(x-r,y+r);ctx.lineTo(x+r,y+r);ctx.moveTo(x,y+r);ctx.lineTo(x,y-r)}
  ctx.stroke(); ctx.fillStyle='#d9480f'; ctx.font=(10*DPR())+'px Segoe UI'; ctx.fillText(s.kind,x+r+3,y-r)}
// outline with its openings (fill it with 'evenodd'); an open construction line stays open
function itemPath(it){ if(it.kind==='vcyl'||it.kind==='sphere'){ ctx.beginPath(); ctx.arc(sx(it.x),sy(it.y),Math.max(.1,it.r*V.k),0,7); ctx.closePath(); return} poly(it.fp,!(it.kind==='ref'&&!it.closed)); for(const h of it.holes||[]) if(h.length){ polyTo(h); ctx.closePath()} }
function paintRef(it,c,w){ const d=DPR(); ctx.strokeStyle=c; ctx.lineWidth=w*d; if(it.kind==='mark'){ const x=sx(it.x),y=sy(it.y),r=6*d; ctx.beginPath(); ctx.moveTo(x-r,y);ctx.lineTo(x+r,y);ctx.moveTo(x,y-r);ctx.lineTo(x,y+r); ctx.moveTo(x+r*.6,y);ctx.arc(x,y,r*.6,0,7); ctx.stroke(); if(it.name){ ctx.fillStyle=c; ctx.fillText(it.name,x+8*d,y-6*d)} return}
  ctx.setLineDash([10*d,4*d,2*d,4*d]); itemPath(it); ctx.stroke(); ctx.setLineDash([])}
function poly(pts,close){ctx.beginPath();polyTo(pts);if(close)ctx.closePath()}
// corners closer than half a pixel to the last one add nothing to the picture
function polyTo(pts){ const n=pts.length; let u=0,v=0; for(let i=0;i<n;i++){ const x=sx(pts[i][0]), y=sy(pts[i][1]); if(!i) ctx.moveTo(x,y); else if(n>12&&i<n-1&&Math.abs(x-u)<.5&&Math.abs(y-v)<.5) continue; else ctx.lineTo(x,y); u=x; v=y}}
let curPt,requestSnap,evW,xformClick,bulkParent,delSel,renderLayers=()=>{};   // set in page_draw.py

// ---------------------------------------------------------------- server queries (throttled, one in flight)
let snapBusy=false,snapWant=null,pickBusy=false,pickWant=null;
// (requestPick / pickClick: page_cad.py)

// ---------------------------------------------------------------- grips: edit the selected item in place
// prism: corners (drag; double-click = delete) + mid-edge (drag = new corner); cylinder / sphere: centre + radius;
// pipe run: bends (drag) + mid-leg (new bend); straight pipe: both ends; valve: centre
function gripsOf(it){ const g=[];
  if(it.kind==='prism'&&!(it.ctrl||[]).length){ const P=it.pts; for(let i=0;i<P.length;i++){ const a=P[i],b=P[(i+1)%P.length]; g.push({t:'v',i,p:a,tip:'corner: drag to move, double-click to delete'}); g.push({t:'mid',i,p:[(a[0]+b[0])/2,(a[1]+b[1])/2],tip:'drag to add a corner'})} }
  else if(it.kind==='vcyl'||it.kind==='sphere'){ g.push({t:'c',p:[it.x,it.y],tip:'centre: drag to move'}); g.push({t:'r',p:[it.x+it.r,it.y],tip:'drag to change the radius'}) }
  else if(it.kind==='run'){ const P=it.path; const flat=[]; for(let i=0;i<P.length;i++){ if(i&&Math.hypot(P[i][0]-P[i-1][0],P[i][1]-P[i-1][1])<1e-6) continue; flat.push(i)}
    flat.forEach((i,k)=>{ g.push({t:'pv',i,p:[P[i][0],P[i][1]],tip:'bend point: drag to move'+(flat.length>2?', double-click to delete':'')}); if(k<flat.length-1){ const j=flat[k+1]; g.push({t:'pmid',i,j,p:[(P[i][0]+P[j][0])/2,(P[i][1]+P[j][1])/2],tip:'drag to add a bend'}) } }) }
  else if(it.kind==='pipe'){ g.push({t:'e1',p:[it.x1,it.y1],tip:'pipe end'}); g.push({t:'e2',p:[it.x2,it.y2],tip:'pipe end'}) }
  else if(it.kind==='valve'){ g.push({t:'c',p:[it.x,it.y],tip:'valve: drag to move'}) }
  return g}
function gripItem(){ if(sel.size!==1||!S) return null; const it=S.items.find(i=>sel.has(i.id)); return it&&!it.candidate?it:null}
function gripAt(w){ const it=gripItem(); if(!it) return null; const R=tolW(8); let best=null,bd=R;
  for(const g of gripsOf(it)){ const d=Math.hypot(g.p[0]-w[0],g.p[1]-w[1])*(g.t==='mid'||g.t==='pmid'?1.25:1); if(d<bd){bd=d;best=g} } if(best) best.it=it; return best}
function applyGrip(g,c,straight){ { const n=S.items.find(i=>i.id===g.it.id); g.b=g.b||[g.t,g.i]; if(n&&n!==g.it){ g.it=n; [g.t,g.i]=g.b} }   // an answer that came during the drag may have replaced the item
  const it=g.it; c=[r4(c[0]),r4(c[1])];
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
function drawGrips(){ const it=gripItem(), quick=['pick','tpipe','pipe2e'].includes(mode); if(!it||!quick&&!['select','pan','move','copy','rotate'].includes(mode)) return; const d=DPR(), s=4.5*d;
  for(const g of gripsOf(it)){ if(quick&&g.t!=='pend'&&g.t!=='pext') continue; const x=sx(g.p[0]),y=sy(g.p[1]); ctx.beginPath(); if(g.t==='rot'){ if(drag&&drag.grip&&drag.grip.t!=='rot') continue; ctx.strokeStyle='#0284c7'; ctx.lineWidth=1.3*d; ctx.moveTo(sx(g.top[0]),sy(g.top[1])); ctx.lineTo(x,y+6*d); ctx.stroke(); ctx.beginPath(); ctx.arc(x,y,6*d,0,7); ctx.fillStyle=THM.cv; ctx.fill(); ctx.stroke(); ctx.beginPath(); ctx.arc(x,y,2*d,0,7); ctx.fillStyle='#0284c7'; ctx.fill(); continue} if(g.t==='pend'){ const u=g.E.u, k=(a,b)=>[x+(a*u[0]-b*u[1])*d,y-(a*u[1]+b*u[0])*d], L=(...q)=>{ q.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p))}; ctx.arc(x,y,7.5*d,0,7); ctx.fillStyle='#fff'; ctx.fill(); ctx.strokeStyle='#0284c7'; ctx.lineWidth=2*d; ctx.stroke(); ctx.beginPath(); L(k(-4.6,0),k(4.6,0)); L(k(2,2.6),k(4.6,0),k(2,-2.6)); L(k(-2,2.6),k(-4.6,0),k(-2,-2.6)); ctx.lineWidth=1.6*d; ctx.stroke(); continue}
    if(g.t==='pext'){ ctx.arc(x,y,6*d,0,7); ctx.fillStyle='#0284c7'; ctx.fill(); ctx.beginPath(); ctx.strokeStyle='#fff'; ctx.lineWidth=1.6*d; ctx.moveTo(x-3.2*d,y);ctx.lineTo(x+3.2*d,y);ctx.moveTo(x,y-3.2*d);ctx.lineTo(x,y+3.2*d); ctx.stroke(); continue} if(g.t==='cm'||g.t==='hc'){ ctx.strokeStyle='#0284c7'; ctx.lineWidth=2*d; ctx.moveTo(x-6*d,y);ctx.lineTo(x+6*d,y);ctx.moveTo(x,y-6*d);ctx.lineTo(x,y+6*d); ctx.stroke(); continue}
    if(g.t==='mid'||g.t==='pmid'){ ctx.arc(x,y,s*0.75,0,7); ctx.fillStyle=THM.cv; ctx.fill(); ctx.strokeStyle='#0284c7'; ctx.lineWidth=1.4*d; ctx.stroke() }
    else if(g.t==='r'||g.t==='bul'||g.di){ ctx.moveTo(x,y-s*1.2);ctx.lineTo(x+s*1.2,y);ctx.lineTo(x,y+s*1.2);ctx.lineTo(x-s*1.2,y);ctx.closePath(); ctx.fillStyle='#0284c7'; ctx.fill(); ctx.strokeStyle='#fff'; ctx.lineWidth=1*d; ctx.stroke() }
    else { ctx.rect(x-s,y-s,2*s,2*s); ctx.fillStyle='#0284c7'; ctx.fill(); ctx.strokeStyle='#fff'; ctx.lineWidth=1.2*d; ctx.stroke() } } }

// ---------------------------------------------------------------- tools
const GUIDE={
 pan:'Drag to pan, wheel to zoom. Choose a tool, then click on the drawing.',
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
async function setMode(m){ if(['move','copy','rotate'].includes(m)&&!sel.size){toast('Select items first (V), then '+m,true);m='select'} mode=m; draft=[];batches=[];chainsPv=null;pipeP1=null;splitT=null;hover=null;route=[];xform=null;hidePopup();
  document.querySelectorAll('button[data-m]').forEach(b=>b.classList.toggle('on',b.dataset.m===m)); cv.style.cursor=m==='pan'?'grab':'crosshair';
   setGuide(); draw();
  if(S&&S.open&&(SNAP_MODES.includes(m)||['pick','entity','tpipe','cline','select','leak','valve'].includes(m))&&m!=='window'){ try{await ensureGraph()}catch(e){} }}
async function walkClick(w){ if(draft.length>=3&&Math.hypot(w[0]-draft[0][0],w[1]-draft[0][1])<tolW(10)) return finishWalk();
  if(chainsPv){chainsPv=null}
  const p=[+w[0].toFixed(5),+w[1].toFixed(5)], last=draft[draft.length-1];
  if(last&&Math.hypot(p[0]-last[0],p[1]-last[1])<tolW(1.5)) return;   // double click on the same corner
  // a click on a corner that is already in the outline goes back to it (the line was followed too far)
  const back=draft.findIndex(q=>Math.hypot(p[0]-q[0],p[1]-q[1])<1e-4); if(back>0){ batches=[]; draft=draft.slice(0,back+1); for(let i=0;i<draft.length;i++) batches.push(1); toast('Back to this corner'); return draw()}
  draft.push(p); batches.push(1);
  const snapped=AIM&&(AIM.kind==='end'||AIM.kind==='int')&&Math.abs(AIM.p[0]-w[0])<1e-9&&Math.abs(AIM.p[1]-w[1])<1e-9;
  if(draft.length>=2&&snapped&&graph&&$('walkfollow').checked){ const a=draft[draft.length-2], n0=draft.length;
    const j=await api('/api/trace/chains',{a,b:w,r:tolW(12),avoid:draft.slice(0,-1)});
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
    const d1=o(a,b,c),d2=o(a,b,d),d3=o(c,d,a),d4=o(c,d,b); if(((d1>0&&d2<0)||(d1<0&&d2>0))&&((d3>0&&d4<0)||(d3<0&&d4>0))) return [i,j]}}
  for(let i=0;i<n;i++) for(let j=0;j<n;j++){ if(j===i||(j+1)%n===i) continue; if(segD(P[i][0],P[i][1],P[j],P[(j+1)%n])[0]<1e-5) return [i,j]}   // a corner on another side
  return null}
// small loops (a corner clicked a little too far, a line walked to and fro) are cut off; null = the loops are large
function untangle(P){ const A=q=>Math.abs(FGCore.geo.area(q.map(p=>[p[0],p[1],0]))); let lost=0; const all=A(P); for(let n=0;n<60;n++){ const x=selfCross(P); if(!x) return P; let [i,j]=x; if(i>j) [i,j]=[j,i]; const a=P[i],b=P[(i+1)%P.length],c=P[j],d=P[(j+1)%P.length]; let q=FGCore.geo.lineX(a,b,c,d); if(!q||segD(q[0],q[1],a,b)[0]>1e-3||segD(q[0],q[1],c,d)[0]>1e-3){ const near=[[a,c,d],[b,c,d],[c,a,b],[d,a,b]].map(([p,u,v])=>[segD(p[0],p[1],u,v)[0],p]).sort((u,v)=>u[0]-v[0])[0]; q=near[1]} q=[r5(q[0]),r5(q[1])];
    const U=cleanOutline([q,...P.slice(i+1,j+1)]), V=cleanOutline([...P.slice(0,i+1),q,...P.slice(j+1)]), u=U.length>2?A(U):0, v=V.length>2?A(V):0, k=u>v?U:V; if(k.length<3||k.length>=P.length+1) return null; lost+=Math.min(u,v); if(lost>.08*Math.max(u,v)) return null; P=k} return null}
function finishWalk(){ const raw=draft.slice(); let pts=cleanOutline(raw); chainsPv=null; if(pts.length>=3) pts=untangle(pts)||pts;
  if(pts.length<3){ return toast('The outline needs at least 3 corners that are not on one straight line',true)}
  const x=selfCross(pts); if(x){ draw(); const a=pts[x[0]],b=pts[x[1]];
    return toast(`The outline crosses itself near (${a[0].toFixed(2)}, ${a[1].toFixed(2)}) and (${b[0].toFixed(2)}, ${b[1].toFixed(2)}). Press Backspace to remove the last corners and walk again (or turn off "Follow lines").`,true)}
  draft=[];batches=[]; addSurface(pts,{src:'walk'}); draw()}
async function entityClick(w){ const j=await api('/api/trace/entity',{x:w[0],y:w[1],r:tolW(8)}); const en=j.entity;
  if(!en) return toast('No closed polyline / circle under the cursor',true);
  const shp=$('newshape').value;
  if(en.circle&&shp!=='prism'&&shp!=='vcyl'){ const [x,y,r]=en.circle; const o=[];for(let t=0;t<24;t++)o.push([x+r*Math.cos(t*Math.PI/12),y+r*Math.sin(t*Math.PI/12)]); return addShaped(o,shp,{src:'entity',layer:en.layer})}
  if(en.circle&&autoCls()) return smartPut({circle:en.circle,layer:en.layer,src:'entity'});
  if(en.circle){ snapshot(); const [x,y,r]=en.circle; const cls=clsNow(); const it=blank('vcyl',cls==='equipment'?'vessel':cls); it.x=x;it.y=y;it.r=r;it.z0=pz0();it.z1=it.z0+ph();it.layer=en.layer;it.src='entity';
    it.id=nextId(PRE[it.cls]||'CY');it.name=it.id;autoParent(it);S.items.push(it);sel=new Set([it.id]);changed();toast(`${it.id} added: vertical cylinder r=${r.toFixed(3)} m`);return}
  addSurface(en.pts,{src:'entity',layer:en.layer})}
async function splitClick(raw,w){ if(!splitT){ const it=itemAt(raw,i=>i.kind==='prism'&&!i.candidate); if(!it) return toast('Click inside a traced surface',true); splitT=it.id; sel=new Set([it.id]); setGuide(); renderTable(); draw(); return}
  draft.push(w); if(draft.length<2) return draw(); const [a,b]=draft; draft=[]; snapshot(); try{ await flushSave(); setState(await api('/api/trace/split',{id:splitT,a,b})); toast('Split done - set the height of each part in the table'); splitT=null}catch(e){HIST.drop()} setGuide(); draw()}
// pipe between two lines: the line under the cursor lights up, then the pipe is shown before the second click
let P2E=null, P2B=false, P2W=null;
function pipe2eHover(w){ if(!graph) return; P2W=w; if(P2B) return; P2B=true; (async()=>{ try{ while(P2W&&mode==='pipe2e'){ const q=P2W, a=pipeP1; P2W=null; const j=await (await fetch('/api/trace/edges',{method:'POST',body:JSON.stringify(a?{p1:a,p2:q,r:tolW(10)}:{p1:q,r:tolW(10)})})).json(); if(mode!=='pipe2e'||a!==pipeP1) continue; P2E={...j,first:a&&P2E&&P2E.first||null}; draw()} }catch(e){} finally{ P2B=false } })()}
function paintP2e(cur){ if(mode!=='pipe2e'||!P2E) return; const d=DPR(), ln=(P,c,w)=>{ if(!P||P.length<2) return; ctx.strokeStyle=c; ctx.lineWidth=w*d; poly(P,false); ctx.stroke()}; ln(P2E.first,'#2b8a3e',3); if(!pipeP1) return ln(P2E.edge,'#0ea5e9',3); const r=P2E.pipe; if(!r) return; if(r.error) return cur&&tag(r.error,sx(cur[0])+14*d,sy(cur[1])+22*d,'#868e96');
  const it={kind:'run',cls:'pipe',path:r.path.map(p=>[p[0],p[1],0]),od:r.od_nps,bend:0}; it.fp=fpOf(it); for(const e of r.edges) ln(e,'#2b8a3e',2.4); itemPath(it); ctx.fillStyle='rgba(232,89,12,.2)'; ctx.fill('evenodd'); ctx.strokeStyle=TC; ctx.lineWidth=1.6*d; ctx.stroke(); if(cur) tag(`${r.nps} · ${(r.od*1000).toFixed(0)} mm · ${r.length.toFixed(2)} m`,sx(cur[0])+14*d,sy(cur[1])+22*d,TC)}
async function pipe2eClick(raw){ if(!graph) await ensureGraph(); if(!pipeP1){ const j=await (await fetch('/api/trace/edges',{method:'POST',body:JSON.stringify({p1:raw,r:tolW(10)})})).json(); if(!j.edge) return toast('Click on an edge line of the pipe',true); pipeP1=raw; P2E={first:j.edge}; setGuide(); draw(); return}
  const p1=pipeP1, j=await api('/api/trace/pipe_edges',{p1,p2:raw,r:tolW(10),levels:$('zdwg').checked}), r=j.pipe; if(r.error){ toast(r.error,true); return draw()}   // the first line stays chosen
  pipeP1=null; P2E=null; setGuide(); await levelTo(r,r.od_nps); const it=addRun(r.path,+(+r.od_nps).toFixed(4),r.nps,'edges',`edges ${(r.od*1000).toFixed(0)} mm apart -> ${r.nps}${r.levels?' · height from the drawing':''}`); toast(`${it.id}: ${r.nps} (measured ${(r.od*1000).toFixed(0)} mm), length ${(+r.length).toFixed(2)} m${zSays(r)}`)}
async function levelClick(raw,e){ const j=await api('/api/text_at',{x:raw[0],y:raw[1],r:tolW(6)}); const h=j.hit; if(!h) return toast('Click on a text',true);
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
let itemAt;   // set in page_draw.py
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

// ---------------------------------------------------------------- items
function nextId(pre){let n=1;const ids=new Set(S.items.map(i=>i.id));while(ids.has(pre+String(n).padStart(3,'0')))n++;return pre+String(n).padStart(3,'0')}
function fpOf(it){ if(it.kind==='pipe'){const L=Math.hypot(it.x2-it.x1,it.y2-it.y1)||1e-9,nx=-(it.y2-it.y1)/L*it.od/2,ny=(it.x2-it.x1)/L*it.od/2;return[[it.x1+nx,it.y1+ny],[it.x2+nx,it.y2+ny],[it.x2-nx,it.y2-ny],[it.x1-nx,it.y1-ny]]}
  if(it.kind==='valve') return [[it.x-it.lx/2,it.y-it.ly/2],[it.x+it.lx/2,it.y-it.ly/2],[it.x+it.lx/2,it.y+it.ly/2],[it.x-it.lx/2,it.y+it.ly/2]];
  if(it.kind==='vcyl'||it.kind==='sphere'){const o=[];for(let t=0;t<24;t++)o.push([it.x+it.r*Math.cos(t/24*2*Math.PI),it.y+it.r*Math.sin(t/24*2*Math.PI)]);return o}
  if(it.kind==='run') return runOutline(it.path,it.od); if(it.kind==='ref') return it.path.map(p=>[p[0],p[1]]); if(it.kind==='mark') return [[it.x,it.y]];
  return it.pts}
function runOutline(path,od){ const r=Math.max(od/2,1e-4); const P=[]; for(const p of path||[]) if(!P.length||Math.hypot(p[0]-P[P.length-1][0],p[1]-P[P.length-1][1])>1e-6) P.push([p[0],p[1]]);
  if(P.length<2){const c=P[0]||[0,0],o=[];for(let t=0;t<24;t++)o.push([c[0]+r*Math.cos(t*Math.PI/12),c[1]+r*Math.sin(t*Math.PI/12)]);return o}
  const u=(x,y)=>{const n=Math.hypot(x,y)||1;return [x/n,y/n]}; const L=[],R=[];
  for(let i=0;i<P.length;i++){ let nx,ny,k=1; const p=P[i];
    if(i===0||i===P.length-1){const d=i===0?u(P[1][0]-p[0],P[1][1]-p[1]):u(p[0]-P[i-1][0],p[1]-P[i-1][1]);nx=-d[1];ny=d[0]}
    else{const d1=u(p[0]-P[i-1][0],p[1]-P[i-1][1]),d2=u(P[i+1][0]-p[0],P[i+1][1]-p[1]);const m=u(-d1[1]-d2[1],d1[0]+d2[0]);nx=m[0];ny=m[1];k=1/Math.max(nx*-d1[1]+ny*d1[0],0.34)}
    L.push([p[0]+nx*r*k,p[1]+ny*r*k]);R.push([p[0]-nx*r*k,p[1]-ny*r*k])}
  return L.concat(R.reverse())}
function blank(kind,cls){return {id:'',kind,cls,name:'',layer:'(drawn)',include:true,note:'',x1:0,y1:0,x2:0,y2:0,z:0,od:0,nps:'',x:0,y:0,lx:0,ly:0,lz:0,r:0,z0:0,z1:0,pts:[],parent:'',mode:'solid',color:'',src:'',candidate:false,asset:'',params:{},rot:0,flip:false,occ:'',policy:'',closures:[],path:[],bend:0,group:'',outline:[],ctrl:[],holes:[],closed:false}}
function insidePoly(inner,outer){ const xs=outer.map(p=>p[0]),ys=outer.map(p=>p[1]); const b=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)], t=1e-3;
  const cx=inner.reduce((a,p)=>a+p[0],0)/inner.length, cy=inner.reduce((a,p)=>a+p[1],0)/inner.length;
  for(const p of [...inner,[cx,cy]]){ if(p[0]<b[0]-t||p[0]>b[2]+t||p[1]<b[1]-t||p[1]>b[3]+t) return false; if(!pipLocal(p[0],p[1],outer)&&!onEdge(p,outer,t)) return false } return true}
function onEdge(p,poly,t){for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length];if(segD(p[0],p[1],a,b)[0]<=t)return true}return false}
function containing(fp,self){ let best=null,ba=1e18; for(const s of S.items){ if(s===self||s.kind!=='prism'||s.candidate||!s.include) continue; const a=Math.abs(areaOf(s.pts)); if(a<=Math.abs(areaOf(fp))+1e-9) continue; if(a<ba&&insidePoly(fp,s.pts)){ba=a;best=s}} return best}
function autoParent(it){ if(!$('autorel').checked) return; const p=containing(it.kind==='prism'?it.pts:fpOf(it),it); if(!p) return; it.parent=p.id; it.mode=(it.cls==='pit'&&it.kind==='prism')?'hole':'stack'}
function addSurface(pts,ex){ ex=ex||{}; pts=pts.map(p=>[+(+p[0]).toFixed(4),+(+p[1]).toFixed(4)]); const a=Math.abs(areaOf(pts)); if(a<1e-6) return toast('Area too small',true);
  const shp=$('newshape').value; if(shp!=='prism') return addShaped(pts,shp,ex); if(autoCls()) return smartPut({pts,holes:ex.holes,closures:ex.closures,ctrl:ex.ctrl,layer:ex.layer,src:ex.src});
  const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
  const dup=S.items.find(s=>s.kind==='prism'&&!s.candidate&&Math.abs(Math.abs(areaOf(s.pts))-a)<=a*0.002+1e-6&&Math.abs(Math.min(...s.pts.map(p=>p[0]))-Math.min(...xs))<1e-3&&Math.abs(Math.min(...s.pts.map(p=>p[1]))-Math.min(...ys))<1e-3);
  if(dup){ sel=new Set([dup.id]); showRow(dup); draw(); return toast(`Already traced as ${dup.id}`,true)}
  snapshot(); const cls=clsNow(); const it=blank('prism',cls); it.pts=pts; it.holes=(ex.holes||[]).map(h=>h.map(p=>[r4(p[0]),r4(p[1])])); it.ctrl=ex.ctrl||[]; it.z0=pz0(); it.z1=it.z0+ph();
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
const autoCls=()=>$('newcls').value.trim().toLowerCase()==='auto';
function clsNow(){ return autoCls()?'equipment':($('newcls').value||'custom').trim()||'custom'}
async function addShaped(pts,shp,ex){ ex=ex||{}; const z0=pz0(), h=ph(); let cls=clsNow();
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
  const j=await api('/api/trace/pipe',{x:raw[0],y:raw[1],r:tolW(8),levels:$('zdwg').checked,fits:$('autofit').checked}); const r=j.pipe; setGuide(); if(r.error) return toast(r.error,true);
  if(r.same) return pickOld(r.same); await levelTo(r,r.od_nps);
  const it=addRun(r.path,+(+r.od_nps).toFixed(4),r.nps,'trace',`traced: edges ${(r.od*1000).toFixed(0)} mm apart, ${r.gaps.length} fitting gap(s)${r.levels?' · height from the drawing':''}`);
  let msg=`${it.id}: ${r.nps} · ${r.length.toFixed(2)} m · ${r.path.length-1} legs/bends${zSays(r)}${r.fits_say||''}`;
  if((r.fits||[]).length){ for(const f of r.fits){ const q=S.items.length, pre=f.id.replace(/\d+$/,''), n=nextId(pre); f.name=String(f.name||'').replace(f.id,n); f.id=n; if(!r.levels) moveIt(f,0,0,r.path[0][2]-f.z); S.items.push(f)} sel=new Set([it.id,...r.fits.map(f=>f.id)]); changed()}
  if(r.gaps.length&&$('gapleaks').checked){ const tags=new Set(S.leaks.map(l=>l.tag)); let n=1;
    for(const g of r.gaps){ while(tags.has('LS-'+String(n).padStart(2,'0'))) n++; const t='LS-'+String(n).padStart(2,'0'); tags.add(t);
      S.leaks.push({tag:t,x:g.x,y:g.y,z:g.z!==undefined?g.z:+$('newcl').value,kind:'fitting',confirmed:false,note:`fitting gap ${g.length} m on ${it.id} (valve / flange?)`})}
    changedLeaks(); msg+=` · ${r.gaps.length} leak proposals (valves/flanges) in the Leak sources tab`}
  const br=r.branches.filter(b=>!b.end_tee).length; if(br) msg+=` · ${br} branch(es) - click them to trace`; toast(msg)}
// what the height of a new pipe comes from, for its message
function zSays(r){ if(!r.levels) return r.why?` · CL ${r.path[0][2].toFixed(2)} m: ${r.why} ${r.from}`: ` · CL ${(+$('newcl').value).toFixed(2)} m as typed`; const [a,b]=r.levels, s=(r.steps||[])[0]; return ` · CL ${b-a<.005?a.toFixed(2):a.toFixed(2)+' to '+b.toFixed(2)} m from the drawing`+(a<-.005?' · BELOW GROUND: check it':'')+(r.more?` · ${r.more} more above it: click again`:'')+(s?` · stopped at ${s.z.toFixed(2)} m: the next line is at ${s.to.toFixed(2)} m with no riser drawn`:'')}
async function centrelineClick(raw){ if(!graph) await ensureGraph(); const j=await api('/api/trace/centreline',{x:raw[0],y:raw[1],r:tolW(8),levels:$('zdwg').checked}); const r=j.line;
  if(r.error) return toast(r.error,true); await levelTo(r,NPS[$('newnps').value]); const n=$('newnps').value; const it=addRun(r.path,NPS[n],n,'centreline',r.levels?'height from the drawing':''); toast(`${it.id}: ${n} · ${r.length.toFixed(2)} m along the centre line${zSays(r)}`)}
function routeClick(w){ const z=route.length?route[route.length-1][2]:+$('newcl').value; const p=[+w[0].toFixed(4),+w[1].toFixed(4),z];
  if(route.length&&Math.hypot(p[0]-route[route.length-1][0],p[1]-route[route.length-1][1])<tolW(2)) return; route.push(p); draw()}
async function finishRoute(){ let lw=''; if(route.length<2) return toast('At least 2 points',true); if(route.every(p=>p[2]===route[0][2])&&route[0][2]===+$('newcl').value&&$('newcl2').value.trim()===''){ const q=route, l=await levelOf(q,NPS[$('newnps').value]); if(route!==q) return; for(const p of q) p[2]=l.z; if(l.from) lw=` · CL ${l.z.toFixed(2)} m (${l.why} ${l.from})`} const n=$('newnps').value, pts=route.slice(); route=[];
  const od0=parseLen($('newod').value), ins=toNum($('newins').value), z2=parseLen($('newcl2').value), od=(od0>0?od0:NPS[n])+(ins>0?2*ins/1000:0), flat=pts.every(p=>p[2]===pts[0][2]);
  if(!isNaN(z2)&&flat){ let L=0; const D=pts.map((p,i)=>L+=i?Math.hypot(p[0]-pts[i-1][0],p[1]-pts[i-1][1]):0), z1=pts[0][2]; pts.forEach((p,i)=>{p[2]=r4(z1+(z2-z1)*D[i]/L)})}   // an even slope along the route
  const it=addRun(pts,od,od0>0?'OD '+Math.round(od0*1000)+' mm':n,'route'); if(ins>0) it.note=(it.note?it.note+' · ':'')+'insulation '+ins+' mm'; it.bend=+$('newbend').value>0?+(+$('newbend').value*od).toFixed(4):0; changed(); toast(`${it.id}: ${n} route, ${runLen(it).toFixed(2)} m`+lw)}
function rotP(p,c,a){const co=Math.cos(a),si=Math.sin(a);return [c[0]+(p[0]-c[0])*co-(p[1]-c[1])*si,c[1]+(p[0]-c[0])*si+(p[1]-c[1])*co]}
const r4=v=>+(+v).toFixed(4);
function moveIt(it,dx,dy,dz){ it.x1=r4(it.x1+dx);it.x2=r4(it.x2+dx);it.y1=r4(it.y1+dy);it.y2=r4(it.y2+dy);it.x=r4(it.x+dx);it.y=r4(it.y+dy);it.z=r4(it.z+dz);it.z0=r4(it.z0+dz);it.z1=r4(it.z1+dz);
  it.pts=it.pts.map(p=>[r4(p[0]+dx),r4(p[1]+dy)]); it.path=(it.path||[]).map(p=>[r4(p[0]+dx),r4(p[1]+dy),r4((p[2]||0)+dz)]); it.closures=(it.closures||[]).map(q=>[q[0]+dx,q[1]+dy,q[2]+dx,q[3]+dy]); it.outline=(it.outline||[]).map(p=>[r4(p[0]+dx),r4(p[1]+dy)]); it.holes=(it.holes||[]).map(h=>h.map(p=>[r4(p[0]+dx),r4(p[1]+dy)])); it.ctrl=(it.ctrl||[]).map(p=>[r4(p[0]+dx),r4(p[1]+dy),p[2]||0])}
function rotIt(it,c,a){ const R=p=>rotP(p,c,a).map(r4); [it.x1,it.y1]=R([it.x1,it.y1]);[it.x2,it.y2]=R([it.x2,it.y2]);[it.x,it.y]=R([it.x,it.y]);
  it.pts=it.pts.map(p=>R(p)); it.path=(it.path||[]).map(p=>[...R(p),p[2]]); it.closures=(it.closures||[]).map(q=>[...R([q[0],q[1]]),...R([q[2],q[3]])]); it.outline=(it.outline||[]).map(p=>R(p)); it.holes=(it.holes||[]).map(h=>h.map(p=>R(p))); it.ctrl=(it.ctrl||[]).map(p=>[...R(p),p[2]||0]);
  if(it.kind==='valve'&&Math.abs(Math.sin(a))>0.7){const t=it.lx;it.lx=it.ly;it.ly=t}}
function detach(moved){ for(const i of S.items) if(moved.has(i.id)&&i.parent&&!moved.has(i.parent)&&i.mode!=='stack'){i.parent='';i.mode='solid'} }
function cloneSel(){ const map={}, gmap={}, out=[]; for(const it of selItems()){ const {fp,...rest}=it; const c=JSON.parse(JSON.stringify(rest)); c.id=nextId(PRE[c.cls]||(c.kind==='run'?'P':'CU')); map[it.id]=c.id;
    if(c.group){ gmap[c.group]=gmap[c.group]||(c.group+'-copy'); c.group=gmap[c.group]} if(/^[A-Z]+[0-9]{3}/.test(c.name)) c.name=c.name.replace(/^[A-Z]+[0-9]{3}/,c.id); S.items.push(c); out.push(c)}
  for(const c of out) if(c.parent&&map[c.parent]) c.parent=map[c.parent]; return out}
function doMove(dx,dy,dz){ snapshot(); let its=selItems(); if(mode==='copy'){ its=cloneSel(); } const ids=new Set(its.map(i=>i.id));
  for(const it of its) moveIt(it,dx,dy,dz||0); detach(ids); if(mode==='copy'){ /* keep copying from the same base */ } else xform.base=null;
  sel=new Set([...ids]); changed(); toast((mode==='copy'?'Copied ':'Moved ')+its.length+` item(s) by ${dx.toFixed(3)}, ${dy.toFixed(3)}${dz?', '+dz.toFixed(3):''} m`); setGuide()}
function doRotate(c,deg){ snapshot(); const a=deg*Math.PI/180; const ids=new Set(sel); for(const it of selItems()) rotIt(it,c,a); detach(ids); xform.base=null;xform.ref=null; changed(); toast(`Rotated ${ids.size} item(s) by ${deg.toFixed(2)}°`); setGuide()}
function dupSel(){ if(!sel.size) return; snapshot(); const c=cloneSel(); for(const it of c) moveIt(it,1,1,0); sel=new Set(c.map(i=>i.id)); changed(); toast(c.length+' item(s) duplicated (offset 1 m) - press M to place them')}
async function convertSel(){ return convertTo(selItems().map(i=>i.id),$('bv_shape').value)}
async function convertTo(ids,shp){ ids=ids.filter(id=>{const i=S.items.find(x=>x.id===id);return i&&['prism','vcyl','sphere'].includes(i.kind)||i&&i.kind==='run'&&i.cls!=='pipe'});
  if(!ids.length) return toast('Select surfaces (not pipes) to change their shape',true); if(shp==='riser') return toast('A riser is a pipe: draw it with the Riser shape',true);
  const keep=new Set(sel); await HIST.transact('Change shape',async()=>{ await flushSave(); setState(await api('/api/items/convert',{ids,shape:shp}))}); sel=new Set([...keep].filter(id=>S.items.some(i=>i.id===id))); renderTable(); draw(); toast(ids.length+' item(s) → '+SHAPE_LBL[shp])}
function bulkDz(){ const v=+$('bv_dz').value; if(!v) return toast('Type a ΔZ first',true); snapshot(); for(const it of selItems()){ moveIt(it,0,0,v); if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent=''} } changed(); toast('Moved up/down by '+v+' m')}
function setZ0(it,v){ const [a,b]=zr(it); if(isSurf(it)&&(it.kind==='prism'||it.kind==='vcyl')){const h=it.z1-it.z0;it.z0=v;if(it.mode!=='hole')it.z1=v+h;if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent=''}} else moveIt(it,0,0,v-a)}
function setH(it,v){ if(it.kind==='asset') assetH(it,v); else if(it.kind==='prism'||it.kind==='vcyl'){ if(it.mode==='hole') it.z0=it.z1-v; else it.z1=it.z0+v} else if(it.kind==='sphere'){const z0=it.z-it.r;it.r=v/2;it.z=z0+it.r} else if(it.kind==='run'){const z0=zr(it)[0];it.od=v;moveIt(it,0,0,z0-zr(it)[0])}}

// ---------------------------------------------------------------- relations (same rules as the server, for instant feedback)
function resolveLocal(){ const by={}; for(const i of S.items) by[i.id]=i; const st={};
  const visit=(it,d)=>{ if(st[it.id]===2) return; if(st[it.id]===1||d>200){it.parent='';it.mode='solid';return} st[it.id]=1; const p=it.parent?by[it.parent]:null;
    if(it.parent&&(!p||p===it||!['prism','vcyl','asset'].includes(p.kind))){it.parent=''} else if(p){ visit(p,d+1); if(it.parent){ const h=it.z1-it.z0;
      if(['run','sphere','pipe','valve','asset'].includes(it.kind)){ it.mode='stack'; const dz=p.z1-zr(it)[0]; if(Math.abs(dz)>1e-6) moveIt(it,0,0,dz)}
      else if(it.mode==='stack'){it.z0=+p.z1.toFixed(4);it.z1=+(it.z0+Math.max(h,0)).toFixed(4)} else if(it.mode==='raise'){it.z0=+p.z0.toFixed(4)} else if(it.mode==='hole'){it.z1=+p.z1.toFixed(4)} } }
    if(!it.parent) it.mode='solid'; st[it.id]=2 };
  for(const i of S.items) visit(i,0)}
// the height of a library item is one of its parameters; the server gives the exact top back
function assetH(it,v){ const k=['H','h'].find(k=>it.params&&it.params[k]!==undefined); if(!k||!(v>0)){ toast(it.name+': its height comes from its own sizes (see its properties)',true); return false} const d=v-(it.z1-it.z0); it.params={...it.params,[k]:r4(Math.max(.01,+it.params[k]+d))}; it.z1=r4(it.z0+v); return true}
function descendants(id){const out=new Set([id]);let grow=true;while(grow){grow=false;for(const i of S.items){if(i.parent&&out.has(i.parent)&&!out.has(i.id)){out.add(i.id);grow=true}}}return out}

// ---------------------------------------------------------------- save / undo
function plain(){return JSON.stringify({items:S.items.map(({fp,...r})=>r),leaks:S.leaks,zones:S.zones||[],levels:S.levels||[],bridges:S.bridges||[],roles:S.roles,locked:S.locked||[]})}
function snapshot(label){ if(S) HIST.mark(label||MODE_T[mode]||mode)}
function undoReset(){ HIST.clear()}
function restore(js){ const d=JSON.parse(js); GHOST=null; const br=JSON.stringify(d.bridges||[])!==JSON.stringify(S.bridges||[]); S.bridges=d.bridges||[]; S.items=d.items; S.leaks=d.leaks; S.zones=d.zones; S.levels=d.levels; const lay=JSON.stringify([d.roles,d.locked])!==JSON.stringify([S.roles,S.locked||[]]); S.roles=d.roles; S.locked=d.locked; for(const it of S.items) it.fp=fpOf(it); sel=new Set([...sel].filter(id=>S.items.some(i=>i.id===id))); renderTable(); draw(); refreshSide(); queueSave(true); if(br) bridgesChanged(); if(lay) saveLayers(); if(view!=='2d') mesh3dLater()}
function undo(){ if(CMDN) return CMDW.then(undo); if(drag) return dragCancel(); if(drafting()&&undoPoint()) return; const l=HIST.undo(); toast(l===null?'Nothing to undo':'Undone: '+l)}
function redo(){ if(drag) return; if(CMDN) return CMDW.then(redo); if(drafting()) cancelTool(); const l=HIST.redo(); toast(l===null?'Nothing to redo':'Redone: '+l)}
let savePending=null, EDITV=0, SAVING=null;
function queueSaveLater(){ clearTimeout(saveT); saveT=setTimeout(()=>flushSave().catch(()=>{}),400)}
function queueSave(leaksToo){ clearTimeout(saveT); EDITV++; savePending=savePending==='both'||leaksToo?'both':'items'; saveMark('dirty'); saveT=setTimeout(()=>flushSave().catch(()=>{}),400)}
// the server copy replaces the local one only when nothing was edited while it was on its way and nothing is being dragged:
// a grip holds the item it moves, so a new copy under it would lose the edit
async function flushSave(inner){ clearTimeout(saveT); for(;;){ if(SAVING) await SAVING; else if(WIRED) await new Promise(r=>setTimeout(r,8)); else if(!inner&&CMDN) await CMDW; else break} if(!savePending||!S) return; savePending=null; const v=EDITV; saveMark('saving');
  SAVING=(async()=>{ const rest={leaks:S.leaks,zones:S.zones||[],levels:S.levels||[],bridges:S.bridges||[]}; let j=null;
    if(SRV.rev){ const part=[], order=[]; for(const it of S.items){ order.push(it.id); if(SRV.by.get(it.id)!==itemStr(it)){ const {fp,fpx,...r}=it; part.push(r)} }
      j=await api('/api/items',{delta:true,base:SRV.rev,order,items:part,...rest}); if(j.resend) j=null; else { const keep=new Set(order); for(const id of [...SRV.by.keys()]) if(!keep.has(id)) SRV.by.delete(id); for(const i of j.items) SRV.by.set(i.id,itemStr(i)); SRV.rev=j.rev} }
    const all=!j; if(all){ j=await api('/api/items',{items:S.items.map(({fp,fpx,...r})=>r),...rest}); synced(j)}
    const k=o=>JSON.stringify([o.issues||[],!!o.export_stale,o.zone_issues||[]]), news=k(j)!==k(S); S.issues=j.issues; S.export_stale=j.export_stale; S.zone_issues=j.zone_issues; $('warns').innerHTML=(j.warnings||[]).map(esc).join('<br>');
    if(EDITV===v&&!savePending&&!drag&&!(window.glBusy&&glBusy())){ let same=!all&&!news&&JSON.stringify([S.leaks,S.zones||[]])===JSON.stringify([j.leaks,j.zones]); S.leaks=j.leaks; S.zones=j.zones;
      if(all) S.items=j.items; else { const by=new Map(j.items.map(i=>[i.id,i])); S.items=S.items.map(i=>{ const n=by.get(i.id); if(!n) return i; if(!n.fpx&&!i.fpx&&itemStr(n)===itemStr(i)) return i; same=false; return n})}
      for(const it of S.items) it.fp=it.fp||fpOf(it); if(!same){ refreshSide(); renderTable(); draw()} } })();
  try{ await SAVING; saveMark(savePending?'dirty':'saved') }catch(e){ savePending=savePending||'items'; saveMark('error'); throw e } finally { SAVING=null } }
function saveMark(s){ SAVEST=s; if(window.statusBar) statusBar()} let SAVEST='saved';
function changed(){ resolveLocal(); for(const it of S.items) it.fp=fpOf(it); renderTable(); refreshSide(); draw(); queueSave(false); if(view!=='2d') mesh3dLater(); FG.emit('model',{items:S.items.length})}
function changedLeaks(){ leakSel.clear(); renderTable(); refreshSide(); draw(); queueSave(true)}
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
function bulkSolo(){snapshot();selItems().forEach(i=>{i.parent='';i.mode='solid'});changed()}
function clearSel(){sel.clear();renderTable();draw()}
function accept(ids){snapshot();for(const i of S.items) if(ids.has(i.id)) i.candidate=false;changed()}
function reject(ids){snapshot();S.items=S.items.filter(i=>!ids.has(i.id));for(const i of S.items) if(ids.has(i.parent)){i.parent='';i.mode='solid'} sel.clear();changed()}
function leakAll(v){snapshot();S.leaks.forEach(l=>l.confirmed=v);changedLeaks()}
function leakDelUnconfirmed(){snapshot();S.leaks=S.leaks.filter(l=>l.confirmed);changedLeaks()}

// ---------------------------------------------------------------- tables
function tab(t){curTab=t;for(const k of ['surf','box','pipe','leak','cand','log'])$('tb_'+k).classList.toggle('on',k===t);renderTable()}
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
  return `Candidates from <b>Suggest</b> are not exported until accepted. <button onclick="accept(new Set([...sel].filter(i=>S.items.find(x=>x.id===i&&x.candidate))))">Accept selected as they are</button><button class="p" onclick="acceptAs([...sel])">Accept selected as recognised</button><button onclick="reject(new Set([...sel].filter(i=>S.items.find(x=>x.id===i&&x.candidate))))">Reject selected</button><span class="sep"></span><button onclick="accept(new Set(S.items.filter(x=>x.candidate&&x.include).map(x=>x.id)))">Accept all included</button><button onclick="reject(new Set(S.items.filter(x=>x.candidate).map(x=>x.id)))">Reject all</button>`}
function renderTable(){ if(!S||!S.open){$('th').innerHTML='';$('tb').innerHTML='';$('bulk').innerHTML='';return} if($('bottom').classList.contains('min')) return; if(curTab==='box'||curTab==='log') return drawerOwn();
 const keep={}; document.querySelectorAll('#bulk input,#bulk select').forEach(e=>keep[e.id]=e.value); $('bulk').innerHTML=bulkBar(); for(const k in keep){const e=$(k); if(e&&keep[k]!=='') e.value=keep[k]}
 const cb=(i)=>`<td><input type="checkbox" data-f="sel" ${sel.has(i.id)?'checked':''}></td>`;
 const allcb=`<th><input type="checkbox" title="select all rows" onclick="selRows(this.checked)"></th>`;
 const grp=(i)=>`<td><input type="text" data-f="group" value="${esc(i.group||'')}" style="width:54px" placeholder="-"></td>`;
 const shapeSel=(i)=>{ if(i.kind==='asset') return esc((LT(i.asset)||{label:i.asset}).label.split(' (')[0]); const cur=i.kind==='run'?'hcyl':i.kind; return `<select data-f="shape">${['prism','vcyl','hcyl','sphere'].map(k=>`<option value="${k}" ${k===cur?'selected':''}>${SHAPE_LBL[k]}</option>`).join('')}</select>`};
 const z=(i)=>`<button onclick="zoomTo('${i.id}')">zoom</button>`;
 if(curTab==='surf'){
  $('th').innerHTML='<tr>'+allcb+'<th>incl.</th><th>ID</th><th>name</th><th>class</th><th>shape</th><th>Z0 bottom</th><th>height</th><th>Z1 top</th><th>relation</th><th>parent</th><th>group</th><th>area m²</th><th>colour</th><th>from</th><th>note</th><th></th></tr>';
  const rows=S.items.filter(i=>isSurf(i)&&!i.candidate);
  const prisms=S.items.filter(i=>i.kind==='prism'&&!i.candidate);
  $('tb').innerHTML=rows.map(i=>{ const desc=descendants(i.id); const par=prisms.filter(p=>!desc.has(p.id));
   const rel=`<select data-f="mode">${(i.kind!=='prism'?['solid','stack']:['solid','stack','raise','hole']).map(m=>`<option value="${m}" ${m===i.mode?'selected':''}>${MODE_LBL[m]}</option>`).join('')}</select>`;
   const ps=`<select data-f="parent"><option value=""></option>${par.map(p=>`<option ${p.id===i.parent?'selected':''}>${esc(p.id)}</option>`).join('')}</select>`;
   const cls=`<input type="text" list="clslist" data-f="cls" value="${esc(i.cls)}" style="width:84px">`;
   const ar=(i.kind==='vcyl'||i.kind==='sphere')?Math.PI*i.r*i.r:fpArea(i); const [za,zb]=zr(i);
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
  $('th').innerHTML='<tr><th></th><th>ID</th><th>kind</th><th>class</th><th>size</th><th>Z (m)</th><th>recognised as</th><th>note</th><th></th></tr>';
  const rows=S.items.filter(i=>i.candidate);
  $('tb').innerHTML=rows.map(i=>{ const xs=i.fp.map(p=>p[0]),ys=i.fp.map(p=>p[1]); const L=(Math.max(...xs)-Math.min(...xs)).toFixed(2),Wd=(Math.max(...ys)-Math.min(...ys)).toFixed(2);
   const zz=(i.kind==='pipe'||i.kind==='valve')?'CL '+i.z.toFixed(2):i.z0.toFixed(2)+' → '+i.z1.toFixed(2);
   return `<tr data-id="${esc(i.id)}" class="cand ${sel.has(i.id)?'sel':''} ${i.include?'':'off'}">${cb(i)}<td>${esc(i.id)}</td><td>${i.kind}</td><td>${i.cls}</td><td>${L} x ${Wd}</td><td>${zz}</td><td title="${esc(i.reason)}">${i.rec_type?`<b>${esc(recT(i))}</b> ${Math.round(i.conf*100)} % <span class="hint">${esc(i.reason)}</span>`:''}</td><td title="${esc(i.note)}">${esc(i.note).slice(0,70)}</td><td>${i.rec_type?`<button class="p" title="as a library item with its own parameters" onclick="acceptAs(['${i.id}'])">as ${esc(recT(i).split(' (')[0].toLowerCase())}</button>`:''}<button onclick="accept(new Set(['${i.id}']))">as it is</button><button onclick="reject(new Set(['${i.id}']))">reject</button>${z(i)}</td></tr>`}).join('')||'<tr><td colspan="9" class="hint">No candidates. "Suggest" (step 4) proposes items automatically; they wait here for your decision.</td></tr>';
 }}
// one field of one item (table, properties panel and top strip all go through here); returns false if nothing to do
function setField(it,f,v,el){
 if(f==='include') it.include=!!v; else if(f==='occlude') setOcc(it,v?'solid':'porous'); else if(f==='rot'){ if(it.kind!=='asset'||follower(it)) return false; rotIt(it,[it.x,it.y],(toNum(v)-it.rot)*Math.PI/180) } else if(f==='name') it.name=String(v); else if(f==='stream'){ if(!isPipe(it)&&!isEq(it)) return false; it.stream=v} else if(f==='press'||f==='temp'){ if(!isEq(it)) return false; const x=toNum(v); if(String(v).trim()!==''&&isNaN(x)) return false; it[f]=String(v).trim()===''?null:x} else if(f==='eq_type'){ if(v==='?'||!mayEq(it)) return false; it.eq_type=v} else if(f==='cls'){ const c=String(v).trim(); if(c&&it.kind!=='valve') it.cls=c } else if(f==='color') it.color=v; else if(f==='group') it.group=String(v).trim();
 else if(f==='bendD'){ if(it.kind==='run') it.bend=+v>0?+(+v*it.od).toFixed(4):0 }
 else if(f==='z'||f==='cl'){ if(it.kind==='asset') moveIt(it,0,0,+v-it.z); else if(it.kind==='run'){ const z0=it.path.length?it.path[0][2]:it.z; moveIt(it,0,0,+v-z0)} else if(it.kind==='pipe'||it.kind==='valve') it.z=+v; else return false }
 else if(['z0','h','z1'].includes(f)&&!(it.kind==='prism'||it.kind==='vcyl')){ if(isPipe(it)&&!['run','asset'].includes(it.kind)) return false; if(it.kind==='asset'&&f==='h') return assetH(it,+v); if(f==='z0') setZ0(it,+v); else if(f==='h') setH(it,+v); else setZ0(it,+v-(zr(it)[1]-zr(it)[0])) }
 else if(f==='nps'){ if(!(it.kind==='pipe'||it.kind==='run')||!v) return false; const old=it.nps; it.nps=v; if(NPS[v]){ const D=it.bend>0&&it.od>0?it.bend/it.od:0; it.od=NPS[v]; if(D) it.bend=+(D*it.od).toFixed(4)} if(old&&it.name.endsWith(' '+old)) it.name=it.name.slice(0,-old.length)+v }
 else if(f==='h'){ if(it.mode==='hole') it.z0=it.z1-(+v); else it.z1=it.z0+(+v) }
 else if(f==='z0'){ const h=it.z1-it.z0; it.z0=+v; if(it.mode!=='hole') it.z1=it.z0+h; if(it.mode==='stack'||it.mode==='raise'){it.mode='solid';it.parent='';toast(it.id+' is now independent (its Z0 was typed)')} }
 else if(f==='z1'){ if(it.mode==='hole') it.z0=+v; else it.z1=Math.max(+v,it.z0+0.001) }
 else if(f==='mode'){ it.mode=v; if(it.mode!=='solid'&&!it.parent){ const p=containing(it.kind==='prism'?it.pts:fpOf(it),it); if(!p){it.mode='solid';toast('It is not inside another surface - choose the parent',true)} else it.parent=p.id} }
 else if(f==='parent'){ it.parent=v; if(it.parent&&it.mode==='solid') it.mode=(it.cls==='pit'&&it.kind==='prism')?'hole':'stack'; if(!it.parent) it.mode='solid' }
 else if(f==='r'){ if(!(it.kind==='vcyl'||it.kind==='sphere')||!(+v>0)) return false; if(it.kind==='sphere'){const zb=it.z-it.r; it.r=+v; it.z=zb+it.r} else it.r=+v }
 else if(f==='x'||f==='y'){ if(it.kind==='asset'&&!follower(it)) moveIt(it,f==='x'?+v-it.x:0,f==='y'?+v-it.y:0,0); else if(it.kind==='vcyl'||it.kind==='sphere'||it.kind==='valve') it[f]=+v; else return false }
 else if(f==='od'){ if(!(it.kind==='pipe'||it.kind==='run')||!(+v>0)) return false; it.od=+v; it.nps=''; for(const [k,q] of Object.entries(NPS)) if(Math.abs(q-it.od)<0.003) it.nps=k; if(!it.nps) it.nps='OD '+(it.od*1000).toFixed(0)+' mm' }
 else { it[f]=+v }
 return true}
$('tb').addEventListener('change',e=>{ const t=e.target; const tr=t.closest('tr'); if(!tr) return;
 if(curTab==='leak'){ const l=S.leaks[+tr.dataset.k]; const f=t.dataset.l; if(!l||!f) return; snapshot(); if(f==='confirmed') leakSet(l,t.checked?'confirmed':'pending'); else { l[f]=f==='tag'?t.value:+t.value; if(f!=='tag') l.anchor=''} return changedLeaks()}
 const it=S.items.find(i=>i.id===tr.dataset.id); const f=t.dataset.f; if(!it||!f) return;
 if(f==='sel'){ t.checked?sel.add(it.id):sel.delete(it.id); renderTable(); draw(); return}
 if(f==='shape'){ sel=new Set([it.id]); return convertTo([it.id],t.value)}
 snapshot(); setField(it,f,t.type==='checkbox'?t.checked:t.value); changed()});
$('tb').addEventListener('click',e=>{ const tr=e.target.closest('tr'); if(!tr||!tr.dataset.id||e.target.closest('input,select,button')) return; const id=tr.dataset.id;
  if(e.shiftKey&&lastRow){ const ids=[...document.querySelectorAll('#tb tr[data-id]')].map(r=>r.dataset.id); const a=ids.indexOf(lastRow),b=ids.indexOf(id); if(a>=0&&b>=0){ for(let k=Math.min(a,b);k<=Math.max(a,b);k++) sel.add(ids[k]); renderTable(); draw(); return} }
  if(!e.ctrlKey&&!e.metaKey) sel.clear(); sel.has(id)?sel.delete(id):sel.add(id); lastRow=id; renderTable(); draw(); setGuide(); if(view!=='2d') gl3dDraw()});
function selRows(on){ for(const r of document.querySelectorAll('#tb tr[data-id]')) on?sel.add(r.dataset.id):sel.delete(r.dataset.id); renderTable(); draw(); setGuide()}
function zoomTo(id){const it=S.items.find(i=>i.id===id);const xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]);V.cx=(Math.min(...xs)+Math.max(...xs))/2;V.cy=(Math.min(...ys)+Math.max(...ys))/2;V.k=Math.min(W()/(Math.max(...xs)-Math.min(...xs)+4),H()/(Math.max(...ys)-Math.min(...ys)+4));sel=new Set([id]);renderTable();draw(); focus3d([it])}
function zoomXY(x,y){V.cx=x;V.cy=y;V.k=Math.max(V.k,H()/8);draw()}
"""
