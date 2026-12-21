# Single-page UI of the DXF -> Detect3D converter (served by server.py; no external files / CDNs - works offline).
PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>F&G Suite - DXF to Detect3D</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#f4f6f8;--panel:#fff;--ink:#1f2933;--mute:#6b7785;--line:#d9dee3;--acc:#c2410c;--acc2:#1864ab;--ok:#2b8a3e;--bad:#c92a2a}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13px/1.35 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg)}
#app{display:grid;grid-template-columns:360px 1fr;grid-template-rows:44px 1fr 300px;height:100vh}
header{grid-column:1/3;display:flex;align-items:center;gap:14px;padding:0 14px;background:#1f2933;color:#fff}
header b{font-size:15px}header .sub{color:#c7ced6;font-size:12px}header .grow{flex:1}
#side{grid-row:2/4;overflow:auto;background:var(--panel);border-right:1px solid var(--line);padding:8px 10px 30px}
#main{position:relative;overflow:hidden;background:#fff}
#bottom{background:var(--panel);border-top:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
canvas{display:block;width:100%;height:100%;cursor:grab}
details{border:1px solid var(--line);border-radius:6px;margin:8px 0;background:#fbfcfd}
summary{padding:7px 9px;font-weight:600;cursor:pointer;user-select:none}
summary .n{display:inline-block;width:20px;height:20px;border-radius:50%;background:var(--acc);color:#fff;text-align:center;line-height:20px;margin-right:6px;font-size:12px}
.sec{padding:4px 10px 10px}
label{display:block;color:var(--mute);font-size:12px;margin:6px 0 2px}
input[type=text],input[type=number],select{width:100%;padding:4px 6px;border:1px solid var(--line);border-radius:4px;font:inherit;background:#fff}
input[type=number]{padding:3px 4px}
button{font:inherit;padding:5px 10px;border:1px solid var(--line);border-radius:4px;background:#fff;cursor:pointer}
button:hover{border-color:#9aa5b1}button.p{background:var(--acc);color:#fff;border-color:var(--acc)}button.b{background:var(--acc2);color:#fff;border-color:var(--acc2)}
button.on{background:#fff4e6;border-color:var(--acc);color:var(--acc);font-weight:600}
.row{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.row>*{flex:1}.row>button{flex:0 0 auto}
.kv{font-size:12px;color:var(--mute)}.kv b{color:var(--ink)}
.hint{font-size:12px;color:var(--mute);margin:4px 0}
#tools{position:absolute;top:8px;left:8px;display:flex;gap:4px;flex-wrap:wrap;background:rgba(255,255,255,.92);padding:5px;border:1px solid var(--line);border-radius:6px}
#tools button{padding:4px 8px;font-size:12px}
#status{position:absolute;bottom:6px;left:8px;background:rgba(31,41,51,.85);color:#fff;padding:3px 8px;border-radius:4px;font-size:12px}
#legend{position:absolute;top:8px;right:8px;background:rgba(255,255,255,.92);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font-size:11px}
#legend span{display:inline-block;width:12px;height:9px;margin-right:4px;vertical-align:middle;border-radius:2px}
.tabs{display:flex;gap:2px;padding:4px 8px 0;border-bottom:1px solid var(--line);align-items:flex-end}
.tabs button{border-bottom:none;border-radius:5px 5px 0 0;background:#eef1f4}.tabs button.on{background:#fff;color:var(--ink);border-color:var(--line)}
.tabs .grow{flex:1}
.bulk{display:flex;gap:6px;align-items:center;padding:5px 8px;border-bottom:1px solid var(--line);flex-wrap:wrap;font-size:12px}
.bulk input,.bulk select{width:auto}
.tw{overflow:auto;flex:1;min-height:0}
table{border-collapse:collapse;width:100%;font-size:12px}
th,td{border-bottom:1px solid #edf0f2;padding:2px 4px;text-align:left;white-space:nowrap}
th{position:sticky;top:0;background:#f8f9fa;z-index:1;font-weight:600}
td input[type=number]{width:70px}td input[type=text]{width:110px}td select{width:auto}
tr.sel td{background:#fff4e6}tr.off td{color:#9aa5b1}
.badge{display:inline-block;padding:1px 6px;border-radius:9px;font-size:11px;color:#fff}.ok{background:var(--ok)}.bad{background:var(--bad)}
#toast{position:fixed;right:16px;bottom:16px;max-width:460px;background:#1f2933;color:#fff;padding:9px 12px;border-radius:6px;display:none;white-space:pre-wrap;z-index:9}
#toast.err{background:var(--bad)}
.layers td:first-child{max-width:150px;overflow:hidden;text-overflow:ellipsis}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px}
a{color:var(--acc2)}
</style></head><body>
<div id="app">
<header><b>F&G Mapping Suite</b><span class="sub">DXF &rarr; Detect3D (2D + 3D) &middot; local tool</span><span class="grow"></span>
<span class="sub" id="hdrfile">no drawing</span></header>

<aside id="side">
 <p class="hint" dir="rtl">افتح ملف DXF، حدّد الوحدات والـ window ونقطة الأصل، حدّد دور كل layer، اعمل Recognise، راجع العناصر ومصادر التسريب، وبعدين Export.</p>
 <details open id="d1"><summary><span class="n">1</span>Open drawing</summary><div class="sec">
  <label>DXF file on this PC (full path)</label>
  <div class="row"><input type="text" id="path" placeholder="C:\Projects\VR2\Valve_Room_2.dxf"><button class="p" onclick="openPath()">Open</button></div>
  <label>or upload</label><input type="file" id="upl" accept=".dxf" onchange="upload(this)">
  <div id="info" class="kv" style="margin-top:6px"></div>
  <p class="hint">DWG: in AutoCAD use SAVEAS &rarr; AutoCAD 2018 DXF first.</p>
 </div></details>

 <details id="d2"><summary><span class="n">2</span>Units, window &amp; origin</summary><div class="sec">
  <div class="row"><div><label>Drawing units</label><select id="units" onchange="setSettings({units:this.value})"></select></div>
  <div><label>Rotation (deg)</label><input type="number" id="rot" step="0.5" onchange="setSettings({rot_deg:+this.value})"></div></div>
  <div class="kv" id="unitsWhy"></div>
  <label>Plot window (only this part is used)</label>
  <div class="row"><button onclick="setMode('window')">Pick window</button><button onclick="clearWindow()">Use whole drawing</button></div>
  <label>Origin = local (0,0), e.g. fence SW corner</label>
  <div class="row"><button onclick="setMode('origin')">Pick origin</button></div>
  <div class="kv" id="frame"></div>
  <p class="hint">Local frame: metres, X = East, Y = North. Turn on Snap to pick exact corners.</p>
 </div></details>

 <details id="d3"><summary><span class="n">3</span>Layer roles</summary><div class="sec">
  <p class="hint">Guessed from layer names - fix them. <b>annotation</b> = 2D only, <b>hide</b> = removed.</p>
  <table class="layers"><thead><tr><th>Layer</th><th>#</th><th>Role</th></tr></thead><tbody id="layers"></tbody></table>
 </div></details>

 <details id="d4"><summary><span class="n">4</span>Defaults &amp; recognise</summary><div class="sec">
  <div class="row"><div><label>Pipe CL elevation (m)</label><input type="number" step="0.01" id="df_pipe_cl_z"></div>
  <div><label>Equipment height</label><input type="number" step="0.1" id="df_equipment_h"></div></div>
  <div class="row"><div><label>Building height</label><input type="number" step="0.1" id="df_building_h"></div>
  <div><label>Structure height</label><input type="number" step="0.1" id="df_structure_h"></div></div>
  <div class="row"><div><label>Vessel height</label><input type="number" step="0.1" id="df_vessel_h"></div>
  <div><label>Min vessel radius</label><input type="number" step="0.05" id="df_min_vessel_r"></div></div>
  <div class="row"><div><label>Min outline size (m)</label><input type="number" step="0.05" id="df_min_outline_m"></div>
  <div><label>Suspect pipe OD (m)</label><input type="number" step="0.05" id="df_suspect_pipe_od"></div></div>
  <p class="hint">Elevation texts (CL EL / B.O.P / T.O.P / EL) near a pipe and height texts (H= / TOS) inside an outline override the defaults.</p>
  <div class="row" style="margin-top:6px"><button class="p" onclick="recognise()">Recognise</button></div>
  <div id="recsum" class="kv" style="margin-top:6px"></div>
  <p class="hint">Re-running replaces all items and leak proposals.</p>
 </div></details>

 <details id="d5"><summary><span class="n">5</span>Review &amp; edit</summary><div class="sec">
  <p class="hint">Use the toolbar on the drawing: <b>Select</b> (click / drag a box), <b>Box</b> / <b>Polygon</b> to add equipment or buildings that were not found, <b>Pipe</b> for single-line pipes, <b>Leak</b> to add a leak source (snaps to the nearest pipe). Edit values in the tables below. Excluded items are not exported.</p>
  <p class="hint">The class of new Box / Polygon items and the size of new pipes are chosen in the toolbar.</p>
 </div></details>

 <details id="d6"><summary><span class="n">6</span>Export</summary><div class="sec">
  <label>Output folder</label><input type="text" id="outdir">
  <div class="row" style="margin-top:6px"><button class="p" onclick="doExport()">Export 2D + 3D</button></div>
  <div id="exp" style="margin-top:8px"></div>
  <p class="hint">Files: 2D local DXF, 3D obstructions DXF (3DFACE), Detect3D items xlsx (CAD Creation boxes + leak sources), items CSV, overlay check PNG, session JSON. Open the DXFs in AutoCAD and SAVEAS DWG if Detect3D needs DWG.</p>
 </div></details>

 <details id="d7"><summary><span class="n">&#8635;</span>Session</summary><div class="sec">
  <p class="hint">Saved automatically next to the outputs. Opening the same DXF again restores the work.</p>
  <label>Load a session JSON</label><div class="row"><input type="text" id="sesspath"><button onclick="loadSession()">Load</button></div>
 </div></details>
</aside>

<main id="main"><canvas id="cv"></canvas>
 <div id="tools">
  <button data-m="pan" onclick="setMode('pan')" title="Drag to pan, wheel to zoom">Pan</button>
  <button data-m="select" onclick="setMode('select')" title="Click / drag box; Shift adds">Select</button>
  <button data-m="box" onclick="setMode('box')" title="Drag a rectangle">Box</button>
  <button data-m="poly" onclick="setMode('poly')" title="Click points, double-click to finish">Polygon</button>
  <select id="newcls" title="class of new Box / Polygon items" style="width:auto;font-size:12px"><option>equipment</option><option>building</option><option>structure</option><option>vessel</option></select>
  <button data-m="pipe" onclick="setMode('pipe')" title="Click start and end">Pipe</button>
  <select id="newnps" title="size of new pipes" style="width:auto;font-size:12px"></select>
  <button data-m="leak" onclick="setMode('leak')" title="Click on a pipe">Leak</button>
  <button data-m="measure" onclick="setMode('measure')">Measure</button>
  <button onclick="fit()">Fit</button>
  <label style="display:flex;align-items:center;gap:3px;margin:0 4px;color:#1f2933"><input type="checkbox" id="snap" checked>Snap</label>
  <label style="display:flex;align-items:center;gap:3px;margin:0 4px;color:#1f2933"><input type="checkbox" id="showex" checked onchange="draw()">Excluded</label>
 </div>
 <div id="legend"></div>
 <div id="status">-</div>
</main>

<section id="bottom">
 <div class="tabs"><button id="tItems" class="on" onclick="tab('items')">Items</button><button id="tLeaks" onclick="tab('leaks')">Leak sources</button>
  <span class="grow"></span><span class="kv" id="counts" style="padding:0 8px 4px"></span></div>
 <div class="bulk" id="bulkItems">
  Show <select id="fcls" onchange="renderTable()"><option value="">all</option><option>pipe</option><option>valve</option><option>equipment</option><option>building</option><option>structure</option><option>vessel</option></select>
  <label style="margin:0"><input type="checkbox" id="fex" checked onchange="renderTable()"> excluded</label>
  &nbsp;|&nbsp; Selected (<span id="nsel">0</span>):
  <button onclick="bulk('include',true)">Include</button><button onclick="bulk('include',false)">Exclude</button>
  class <select id="bcls"><option>equipment</option><option>building</option><option>structure</option><option>vessel</option><option>pipe</option><option>valve</option></select><button onclick="bulkCls()">Set</button>
  Z/CL <input type="number" step="0.01" id="bz" style="width:70px"><button onclick="bulkZ()">Set</button>
  Height <input type="number" step="0.1" id="bh" style="width:70px"><button onclick="bulkH()">Set</button>
  <button onclick="delSel()">Delete</button><button onclick="clearSel()">Clear selection</button>
 </div>
 <div class="bulk" id="bulkLeaks" style="display:none">
  <button onclick="leakAll(true)">Confirm all</button><button onclick="leakAll(false)">Un-confirm all</button>
  <button onclick="leakDelUnconfirmed()">Delete un-confirmed</button><span class="hint">Only confirmed leak sources go to the 2D DXF and the xlsx as leak sources.</span>
 </div>
 <div class="tw"><table><thead id="th"></thead><tbody id="tb"></tbody></table></div>
</section>
</div>
<div id="toast"></div>

<script>
const $=id=>document.getElementById(id);
const CLS_COL={pipe:'#1971c2',valve:'#d7263d',equipment:'#f08c00',building:'#495057',structure:'#868e96',vessel:'#2f9e44'};
const ROLE_COL={auto:'#7d8a96',piping:'#4dabf7',equipment:'#ffa94d',building:'#343a40',structure:'#adb5bd',annotation:'#ced4da',hide:'#ffffff'};
const NPS={'1/2"':0.0213,'1"':0.0334,'1-1/2"':0.0483,'2"':0.0603,'3"':0.0889,'4"':0.1143,'6"':0.1683,'8"':0.2191,'10"':0.2731,'12"':0.3239,'14"':0.3556,'16"':0.4064,'18"':0.4572,'20"':0.508,'24"':0.6096,'30"':0.762,'36"':0.9144};
let S=null, G=null, V={cx:0,cy:0,k:1}, mode='pan', sel=new Set(), drag=null, draft=[], mouse=null, curTab='items', geoBB=null, saveT=null;
const cv=$('cv'), ctx=cv.getContext('2d');

function toast(t,err){const e=$('toast');e.textContent=t;e.className=err?'err':'';e.style.display='block';clearTimeout(e._t);e._t=setTimeout(()=>e.style.display='none',err?9000:3500)}
async function api(path,body,raw){
  const o=body===undefined?{}:{method:'POST',body:raw?body:JSON.stringify(body)};
  const r=await fetch(path,o); const j=await r.json();
  if(!r.ok||j.error){toast((j.error||'error')+(j.trace?'\n'+j.trace.split('\n').slice(-3).join('\n'):''),true);throw j}
  return j}
function setState(j){S=j; refreshSide(); renderTable(); draw()}
async function loadGeo(fitView){ if(!S||!S.open) return; G=await api('/api/geometry'); computeBB(); if(fitView) fit(); draw()}
function computeBB(){let x0=1e18,y0=1e18,x1=-1e18,y1=-1e18;for(const [l,f] of G.polys){for(let i=0;i<f.length;i+=2){const x=f[i],y=f[i+1];if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y}}geoBB=[x0,y0,x1,y1]}

// ---------------------------------------------------------------- side panel
async function init(){ const j=await api('/api/state'); setState(j); if(j.open){await loadGeo(true)}
  $('newnps').innerHTML=Object.keys(NPS).map(k=>`<option ${k=='2"'?'selected':''}>${k}</option>`).join('') }
async function openPath(){ const j=await api('/api/open',{path:$('path').value}); setState(j); await loadGeo(true); $('d2').open=true; toast('Opened '+j.name)}
async function upload(inp){ const f=inp.files[0]; if(!f) return; const buf=await f.arrayBuffer(); toast('Uploading '+f.name+' ...');
  const j=await api('/api/upload?name='+encodeURIComponent(f.name),buf,true); setState(j); await loadGeo(true); $('d2').open=true; toast('Opened '+j.name)}
async function setSettings(d){ const j=await api('/api/settings',d); setState(j); if('units' in d||'rot_deg' in d||'roles' in d) await loadGeo(true)}
async function clearWindow(){ setState(await api('/api/window',{clear:true})); draw()}
async function loadSession(){ setState(await api('/api/session/load',{path:$('sesspath').value})); await loadGeo(true)}
function refreshSide(){
  if(!S||!S.open){ $('info').innerHTML='Work folder: <b>'+(S?S.workdir:'')+'</b>'; return}
  $('hdrfile').textContent=S.source;
  const i=S.info; $('info').innerHTML=`<b>${S.name}</b><br>DXF ${i.dxfversion} &middot; $INSUNITS: ${i.insunits} &middot; ${i.n_entities} entities &middot; ${Object.keys(i.layers).length} layers`;
  $('units').innerHTML=S.units_all.map(u=>`<option ${u==S.settings.units?'selected':''}>${u}</option>`).join('');
  $('rot').value=S.settings.rot_deg||0; $('unitsWhy').textContent=i.units_reason;
  const w=S.settings.window; $('frame').innerHTML=`Origin (drawing units): <b>${(+S.settings.origin_x).toFixed(1)}, ${(+S.settings.origin_y).toFixed(1)}</b><br>Window: <b>${w&&w.length?w.map(v=>(+v).toFixed(0)).join(', '):'whole drawing'}</b>`;
  const lay=Object.keys(S.roles).sort(); $('layers').innerHTML=lay.map(l=>`<tr><td title="${l}"><span class="dot" style="background:${ROLE_COL[S.roles[l]]}"></span>${l}</td><td>${S.info.layers[l]||''}</td><td><select onchange="setRole('${l.replace(/'/g,"\\'")}',this.value)">${S.roles_all.map(r=>`<option ${r==S.roles[l]?'selected':''}>${r}</option>`).join('')}</select></td></tr>`).join('');
  for(const k in S.defaults){ const e=$('df_'+k); if(e) e.value=S.defaults[k]}
  $('outdir').value=S.out_dir||'';
  const n=c=>S.items.filter(x=>x.cls==c&&x.include).length;
  $('counts').textContent=`pipes ${n('pipe')} · valves ${n('valve')} · equipment ${n('equipment')} · buildings ${n('building')} · structures ${n('structure')} · vessels ${n('vessel')} · excluded ${S.items.filter(x=>!x.include).length} · leaks ${S.leaks.filter(l=>l.confirmed).length}/${S.leaks.length} confirmed`;
  $('legend').innerHTML=Object.entries(CLS_COL).map(([k,c])=>`<div><span style="background:${c}"></span>${k}</div>`).join('')+'<div><span style="background:#c92a2a"></span>leak (confirmed)</div><div><span style="border:1px solid #f08c00"></span>leak proposal</div>';
  if(S.last_export) showExport(S.last_export);
}
async function setRole(l,r){ const roles={};roles[l]=r; await setSettings({roles}) }
function readDefaults(){const d={};for(const k in S.defaults){const e=$('df_'+k);if(e&&e.value!=='')d[k]=+e.value}return d}
async function recognise(){ if(!S||!S.open) return toast('Open a DXF first',true);
  await api('/api/settings',{defaults:readDefaults()}); toast('Recognising ...');
  const j=await api('/api/recognise',{}); setState(j); const r=j.recognition;
  $('recsum').innerHTML=Object.entries(r).map(([k,v])=>`${k}: <b>${v}</b>`).join(' · '); $('d5').open=true; toast('Recognition done - review the items')}
async function doExport(){ toast('Exporting ...'); const j=await api('/api/export',{out_dir:$('outdir').value}); setState(j); toast(j.export.ok?'Export OK - all DXF checks passed':'Export finished with DXF check problems',!j.export.ok)}
function showExport(r){ const f=r.files, c=r.checks; const link=(k,t)=>f[k]?`<div><a href="/api/file?path=${encodeURIComponent(f[k])}" target="_blank">${t}</a></div>`:'';
  const chk=k=>c[k]?(c[k].ok?'<span class="badge ok">DXF check OK</span>':`<span class="badge bad">check: ${JSON.stringify(c[k])}</span>`):'';
  $('exp').innerHTML=link('2d_dxf','2D local DXF')+chk('2d')+link('3d_dxf','3D obstructions DXF')+chk('3d')+` <span class="kv">${c['3d']?c['3d'].items+' items, '+c['3d'].faces+' faces':''}</span>`+link('xlsx','Detect3D items (xlsx)')+link('csv','Items CSV')+link('png','Overlay check (PNG)')+link('session','Session JSON')+`<div class="kv">Folder: ${S.out_dir}</div>`}

// ---------------------------------------------------------------- canvas
function resize(){const r=$('main').getBoundingClientRect(); cv.width=r.width*devicePixelRatio; cv.height=r.height*devicePixelRatio; draw()}
window.addEventListener('resize',resize);
const W=()=>cv.width, H=()=>cv.height;
const sx=x=>(x-V.cx)*V.k+W()/2, sy=y=>H()/2-(y-V.cy)*V.k;
const wx=px=>(px-W()/2)/V.k+V.cx, wy=py=>(H()/2-py)/V.k+V.cy;
function fit(){ if(!geoBB) return; let [x0,y0,x1,y1]=geoBB; if(G&&G.window){const xs=G.window.map(p=>p[0]),ys=G.window.map(p=>p[1]);x0=Math.min(...xs);x1=Math.max(...xs);y0=Math.min(...ys);y1=Math.max(...ys)}
  V.cx=(x0+x1)/2;V.cy=(y0+y1)/2;V.k=Math.min(W()/((x1-x0)||1),H()/((y1-y0)||1))*0.92;draw()}
function draw(){ ctx.setTransform(1,0,0,1,0,0); ctx.fillStyle='#fff'; ctx.fillRect(0,0,W(),H()); if(!G||!S) return;
  const roleOf=li=>S.roles[G.layers[li]]||'auto'; const byRole={};
  for(const [li,f] of G.polys){const r=roleOf(li);(byRole[r]=byRole[r]||[]).push(f)}
  ctx.lineWidth=1*devicePixelRatio;
  for(const r in byRole){ if(r==='hide')continue; ctx.strokeStyle=ROLE_COL[r]; ctx.beginPath();
    for(const f of byRole[r]){ctx.moveTo(sx(f[0]),sy(f[1]));for(let i=2;i<f.length;i+=2)ctx.lineTo(sx(f[i]),sy(f[i+1]))} ctx.stroke()}
  if(G.window){ctx.setLineDash([8,5]);ctx.strokeStyle='#2b8a3e';ctx.lineWidth=1.5*devicePixelRatio;poly(G.window,true);ctx.stroke();ctx.setLineDash([])}
  const showEx=$('showex').checked;
  for(const it of S.items){ if(!it.include&&!showEx) continue; const c=CLS_COL[it.cls]||'#000';
    poly(it.fp,true); if(it.include){ctx.fillStyle=c+'66';ctx.fill();ctx.strokeStyle=c;ctx.lineWidth=1*devicePixelRatio;ctx.stroke()}
    else{ctx.setLineDash([4,4]);ctx.strokeStyle='#adb5bd';ctx.stroke();ctx.setLineDash([])}
    if(sel.has(it.id)){ctx.strokeStyle='#000';ctx.lineWidth=2.5*devicePixelRatio;ctx.stroke()} }
  ctx.font=(11*devicePixelRatio)+'px Segoe UI';
  for(const l of S.leaks){const x=sx(l.x),y=sy(l.y),c=l.confirmed?'#c92a2a':'#f08c00';ctx.beginPath();ctx.arc(x,y,5*devicePixelRatio,0,7);
    ctx.strokeStyle=c;ctx.lineWidth=1.8*devicePixelRatio;ctx.stroke();if(l.confirmed){ctx.fillStyle=c;ctx.fill()}ctx.fillStyle=c;ctx.fillText(l.tag,x+7*devicePixelRatio,y-6*devicePixelRatio)}
  // origin
  ctx.strokeStyle='#c92a2a';ctx.lineWidth=1.5*devicePixelRatio;const ox=sx(0),oy=sy(0),d=12*devicePixelRatio;ctx.beginPath();ctx.moveTo(ox-d,oy);ctx.lineTo(ox+d,oy);ctx.moveTo(ox,oy-d);ctx.lineTo(ox,oy+d);ctx.stroke();ctx.fillStyle='#c92a2a';ctx.fillText('0,0',ox+4,oy+14*devicePixelRatio);
  // drafts
  ctx.strokeStyle='#e8590c';ctx.lineWidth=1.5*devicePixelRatio;ctx.setLineDash([6,4]);
  if(drag&&drag.rect&&mouse){const a=drag.w,b=mouse;poly([[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]],true);ctx.stroke()}
  if(draft.length&&mouse){poly([...draft,mouse],mode==='poly');ctx.stroke(); if(mode==='measure'||mode==='pipe'){const a=draft[0];ctx.fillStyle='#e8590c';ctx.fillText(Math.hypot(mouse[0]-a[0],mouse[1]-a[1]).toFixed(3)+' m',sx(mouse[0])+8,sy(mouse[1])-8)}}
  ctx.setLineDash([]);
  if(mouse&&snapPt){ctx.strokeStyle='#e8590c';ctx.strokeRect(sx(snapPt[0])-5,sy(snapPt[1])-5,10,10)}
}
function poly(pts,close){ctx.beginPath();pts.forEach((p,i)=>i?ctx.lineTo(sx(p[0]),sy(p[1])):ctx.moveTo(sx(p[0]),sy(p[1])));if(close)ctx.closePath()}
let snapPt=null;
function snap(w){ snapPt=null; if(!$('snap').checked||!G) return w; const tol=8*devicePixelRatio/V.k; let best=tol,bp=null;
  for(const [li,f] of G.polys){ if((S.roles[G.layers[li]]||'auto')==='hide') continue; for(let i=0;i<f.length;i+=2){const d=Math.abs(f[i]-w[0])+Math.abs(f[i+1]-w[1]); if(d<best){best=d;bp=[f[i],f[i+1]]}}}
  if(bp){snapPt=bp;return bp} return w}
function evW(e){const r=cv.getBoundingClientRect();return [wx((e.clientX-r.left)*devicePixelRatio),wy((e.clientY-r.top)*devicePixelRatio)]}
cv.addEventListener('wheel',e=>{e.preventDefault();const w=evW(e),f=e.deltaY<0?1.2:1/1.2;V.k*=f;const w2=evW(e);V.cx+=w[0]-w2[0];V.cy+=w[1]-w2[1];draw()},{passive:false});
cv.addEventListener('mousedown',e=>{const w=evW(e); if(e.button===1||mode==='pan'){drag={pan:true,x:e.clientX,y:e.clientY,cx:V.cx,cy:V.cy};cv.style.cursor='grabbing';return}
  if(mode==='window'||mode==='box'||mode==='select') drag={rect:true,w:(mode==='select'?w:snap(w)),shift:e.shiftKey}});
cv.addEventListener('mousemove',e=>{let w=evW(e); if(drag&&drag.pan){V.cx=drag.cx-(e.clientX-drag.x)*devicePixelRatio/V.k;V.cy=drag.cy+(e.clientY-drag.y)*devicePixelRatio/V.k;draw();return}
  if(['origin','box','poly','pipe','leak','measure','window'].includes(mode)) w=snap(w); else snapPt=null; mouse=w;
  $('status').textContent=`X ${w[0].toFixed(3)}  Y ${w[1].toFixed(3)} m   |   mode: ${mode}`+(mode==='poly'?' (double-click to finish)':''); draw()});
cv.addEventListener('mouseup',async e=>{ if(!drag) return; const d=drag; drag=null; cv.style.cursor=mode==='pan'?'grab':'crosshair'; if(d.pan) return;
  const a=d.w,b=mouse||a; const small=Math.abs(a[0]-b[0])*V.k<4&&Math.abs(a[1]-b[1])*V.k<4;
  if(mode==='window'&&!small){setState(await api('/api/window',{x0:a[0],y0:a[1],x1:b[0],y1:b[1]}));await loadGeo(false);setMode('pan');toast('Window set')}
  else if(mode==='box'&&!small){addPrism([[a[0],a[1]],[b[0],a[1]],[b[0],b[1]],[a[0],b[1]]])}
  else if(mode==='select'){ if(!d.shift) sel.clear(); if(small) pickAt(b); else rectSel(a,b); renderTable(); draw()} });
cv.addEventListener('click',async e=>{ const w=mouse||evW(e);
  if(mode==='origin'){ if(!confirm('Set local (0,0) here? Existing items move with the drawing.'))return; setState(await api('/api/origin',{x:w[0],y:w[1]}));await loadGeo(true);setMode('pan');toast('Origin set')}
  else if(mode==='leak') addLeak(w);
  else if(mode==='poly') {draft.push(w);draw()}
  else if(mode==='pipe'||mode==='measure'){ if(!draft.length){draft=[w]} else { const a=draft[0]; draft=[]; if(mode==='pipe') addPipe(a,w); else toast('Distance '+Math.hypot(w[0]-a[0],w[1]-a[1]).toFixed(3)+' m  (dx '+(w[0]-a[0]).toFixed(3)+', dy '+(w[1]-a[1]).toFixed(3)+')')} draw()} });
cv.addEventListener('dblclick',e=>{ if(mode==='poly'&&draft.length>=3){ const pts=draft.slice(0, draft.length-1); draft=[]; if(pts.length>=3) addPrism(pts)} });
document.addEventListener('keydown',e=>{ if(e.target.tagName==='INPUT') return; if(e.key==='Escape'){draft=[];setMode('pan')} if(e.key==='Delete') delSel()});
function setMode(m){mode=m;draft=[];document.querySelectorAll('#tools button[data-m]').forEach(b=>b.classList.toggle('on',b.dataset.m===m));cv.style.cursor=m==='pan'?'grab':'crosshair';
  const tips={window:'Drag a rectangle around the plot',origin:'Click the origin point (snap on a corner)',box:'Drag a rectangle',poly:'Click points, double-click to finish',pipe:'Click start then end',leak:'Click on / near a pipe',select:'Click an item or drag a box (Shift = add)',measure:'Click two points'};
  if(tips[m]) toast(tips[m]); draw()}
function pip(x,y,p){let c=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const [xi,yi]=p[i],[xj,yj]=p[j];if((yi>y)!=(yj>y)&&x<(xj-xi)*(y-yi)/((yj-yi)||1e-12)+xi)c=!c}return c}
function pickAt(w){ const showEx=$('showex').checked; let hit=null,area=1e18;
  for(const it of S.items){ if(!it.include&&!showEx) continue; if(pip(w[0],w[1],it.fp)){const xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]);const a=(Math.max(...xs)-Math.min(...xs))*(Math.max(...ys)-Math.min(...ys));if(a<area){area=a;hit=it}}}
  if(hit){ if(sel.has(hit.id)) sel.delete(hit.id); else sel.add(hit.id); const row=document.querySelector(`tr[data-id="${hit.id}"]`); if(row) row.scrollIntoView({block:'nearest'})}}
function rectSel(a,b){const x0=Math.min(a[0],b[0]),x1=Math.max(a[0],b[0]),y0=Math.min(a[1],b[1]),y1=Math.max(a[1],b[1]);const showEx=$('showex').checked;
  for(const it of S.items){ if(!it.include&&!showEx) continue; if(it.fp.every(p=>p[0]>=x0&&p[0]<=x1&&p[1]>=y0&&p[1]<=y1)) sel.add(it.id)}}

// ---------------------------------------------------------------- edits
function nextId(pre){let n=1;const ids=new Set(S.items.map(i=>i.id));while(ids.has(pre+String(n).padStart(3,'0')))n++;return pre+String(n).padStart(3,'0')}
function fpOf(it){ if(it.kind==='pipe'){const L=Math.hypot(it.x2-it.x1,it.y2-it.y1)||1e-9,nx=-(it.y2-it.y1)/L*it.od/2,ny=(it.x2-it.x1)/L*it.od/2;return[[it.x1+nx,it.y1+ny],[it.x2+nx,it.y2+ny],[it.x2-nx,it.y2-ny],[it.x1-nx,it.y1-ny]]}
  if(it.kind==='valve') return [[it.x-it.lx/2,it.y-it.ly/2],[it.x+it.lx/2,it.y-it.ly/2],[it.x+it.lx/2,it.y+it.ly/2],[it.x-it.lx/2,it.y+it.ly/2]];
  if(it.kind==='vcyl'){const o=[];for(let t=0;t<24;t++)o.push([it.x+it.r*Math.cos(t/24*2*Math.PI),it.y+it.r*Math.sin(t/24*2*Math.PI)]);return o}
  return it.pts}
function blank(kind,cls){return {id:'',kind,cls,name:'',layer:'(drawn)',include:true,note:'drawn by user',x1:0,y1:0,x2:0,y2:0,z:0,od:0,nps:'',x:0,y:0,lx:0,ly:0,lz:0,r:0,z0:0,z1:0,pts:[]}}
function defH(cls){return +S.defaults[{equipment:'equipment_h',building:'building_h',structure:'structure_h',vessel:'vessel_h'}[cls]]||2.5}
function addPrism(pts){ const cls=$('newcls').value; let it;
  if(cls==='vessel'){const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);it=blank('vcyl','vessel');it.x=(Math.min(...xs)+Math.max(...xs))/2;it.y=(Math.min(...ys)+Math.max(...ys))/2;it.r=Math.min(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))/2;it.z1=defH('vessel');it.id=nextId('VS')}
  else{it=blank('prism',cls);it.pts=pts.map(p=>[+p[0].toFixed(4),+p[1].toFixed(4)]);it.z1=defH(cls);it.id=nextId({equipment:'EQ',building:'BLD',structure:'ST'}[cls])}
  it.name=it.id; it.fp=fpOf(it); S.items.push(it); sel=new Set([it.id]); changed(); toast(`${it.id} added (${cls}) - set its height in the table`)}
function addPipe(a,b){const it=blank('pipe','pipe');const n=$('newnps').value;it.x1=a[0];it.y1=a[1];it.x2=b[0];it.y2=b[1];it.od=NPS[n];it.nps=n;it.z=+S.defaults.pipe_cl_z;it.id=nextId('P');it.name=it.id+' '+n;it.fp=fpOf(it);S.items.push(it);sel=new Set([it.id]);changed();toast(it.id+' added')}
function segD(x,y,a,b){const dx=b[0]-a[0],dy=b[1]-a[1],L2=dx*dx+dy*dy||1e-12;let t=((x-a[0])*dx+(y-a[1])*dy)/L2;t=Math.max(0,Math.min(1,t));return [Math.hypot(x-(a[0]+t*dx),y-(a[1]+t*dy)),[a[0]+t*dx,a[1]+t*dy]]}
function addLeak(w){ let best=null; for(const it of S.items){ if(it.kind!=='pipe'||!it.include) continue; const [d,p]=segD(w[0],w[1],[it.x1,it.y1],[it.x2,it.y2]); if(d<1.0&&(!best||d<best[0])) best=[d,p,it]}
  let x=w[0],y=w[1],z=+S.defaults.pipe_cl_z; if(best){ if(best[0]>best[2].od/2){} z=best[2].z}
  let n=1; const tags=new Set(S.leaks.map(l=>l.tag)); while(tags.has('LS-'+String(n).padStart(2,'0'))) n++;
  S.leaks.push({tag:'LS-'+String(n).padStart(2,'0'),x:+x.toFixed(3),y:+y.toFixed(3),z:+z.toFixed(3),kind:'user',confirmed:true,note:best?'on '+best[2].name:'free point'}); changedLeaks(); tab('leaks')}
function changed(){ for(const it of S.items) it.fp=fpOf(it); renderTable(); draw(); clearTimeout(saveT); saveT=setTimeout(async()=>{const j=await api('/api/items',{items:S.items.map(({fp,...r})=>r)}); S.items=j.items; refreshSide()},500)}
function changedLeaks(){ renderTable(); draw(); clearTimeout(saveT); saveT=setTimeout(async()=>{const j=await api('/api/leaks',{leaks:S.leaks}); S.leaks=j.leaks; refreshSide()},400)}
function selItems(){return S.items.filter(i=>sel.has(i.id))}
function bulk(k,v){selItems().forEach(i=>i[k]=v);changed()}
function bulkCls(){const c=$('bcls').value;selItems().forEach(i=>{if((c==='pipe')!==(i.kind==='pipe'))return;if(c==='vessel'&&i.kind!=='vcyl')return;if(i.kind==='vcyl'&&c!=='vessel')return;i.cls=c});changed()}
function bulkZ(){const z=+$('bz').value;selItems().forEach(i=>{if(i.kind==='pipe'||i.kind==='valve')i.z=z;else{const h=i.z1-i.z0;i.z0=z;i.z1=z+h}});changed()}
function bulkH(){const h=+$('bh').value;selItems().forEach(i=>{if(i.kind==='prism'||i.kind==='vcyl')i.z1=i.z0+h});changed()}
function delSel(){ if(!sel.size) return; if(!confirm(`Delete ${sel.size} item(s)?`)) return; S.items=S.items.filter(i=>!sel.has(i.id)); sel.clear(); changed()}
function clearSel(){sel.clear();renderTable();draw()}
function leakAll(v){S.leaks.forEach(l=>l.confirmed=v);changedLeaks()}
function leakDelUnconfirmed(){S.leaks=S.leaks.filter(l=>l.confirmed);changedLeaks()}

// ---------------------------------------------------------------- tables
function tab(t){curTab=t;$('tItems').classList.toggle('on',t==='items');$('tLeaks').classList.toggle('on',t==='leaks');$('bulkItems').style.display=t==='items'?'flex':'none';$('bulkLeaks').style.display=t==='leaks'?'flex':'none';renderTable()}
const num=(v,step)=>`<input type="number" step="${step||0.01}" value="${(+v).toFixed(3)}">`;
function renderTable(){ if(!S||!S.open){$('th').innerHTML='';$('tb').innerHTML='';return} $('nsel').textContent=sel.size;
 if(curTab==='items'){
  $('th').innerHTML='<tr><th>sel</th><th>incl.</th><th>ID</th><th>class</th><th>name</th><th>layer</th><th>Z / CL (m)</th><th>OD / R (m)</th><th>Z0 (m)</th><th>Z1 top (m)</th><th>size L x W (m)</th><th>note</th><th></th></tr>';
  const fc=$('fcls').value, fex=$('fex').checked;
  $('tb').innerHTML=S.items.filter(i=>(!fc||i.cls===fc)&&(fex||i.include)).map(i=>{
   const xs=i.fp.map(p=>p[0]),ys=i.fp.map(p=>p[1]),L=(Math.max(...xs)-Math.min(...xs)).toFixed(2),Wd=(Math.max(...ys)-Math.min(...ys)).toFixed(2);
   const zc=(i.kind==='pipe'||i.kind==='valve')?`<td data-f="z">${num(i.z)}</td>`:'<td></td>';
   const odc=i.kind==='pipe'?`<td data-f="od">${num(i.od,0.001)} ${i.nps}</td>`:i.kind==='vcyl'?`<td data-f="r">${num(i.r)}</td>`:'<td></td>';
   const zz=(i.kind==='prism'||i.kind==='vcyl')?`<td data-f="z0">${num(i.z0)}</td><td data-f="z1">${num(i.z1)}</td>`:'<td></td><td></td>';
   const clsSel=(i.kind==='pipe'||i.kind==='valve'||i.kind==='vcyl')?i.cls:`<select data-f="cls">${['equipment','building','structure'].map(c=>`<option ${c===i.cls?'selected':''}>${c}</option>`).join('')}</select>`;
   return `<tr data-id="${i.id}" class="${sel.has(i.id)?'sel':''} ${i.include?'':'off'}"><td><input type="checkbox" data-f="sel" ${sel.has(i.id)?'checked':''}></td><td><input type="checkbox" data-f="include" ${i.include?'checked':''}></td><td>${i.id}</td><td>${clsSel}</td><td data-f="name"><input type="text" value="${i.name.replace(/"/g,'&quot;')}"></td><td title="${i.layer}">${i.layer.slice(0,18)}</td>${zc}${odc}${zz}<td>${L} x ${Wd}</td><td title="${i.note.replace(/"/g,'&quot;')}">${i.note.slice(0,60)}</td><td><button onclick="zoomTo('${i.id}')">zoom</button></td></tr>`}).join('');
 } else {
  $('th').innerHTML='<tr><th>confirmed</th><th>tag</th><th>kind</th><th>X (m)</th><th>Y (m)</th><th>Z (m)</th><th>note</th><th></th></tr>';
  $('tb').innerHTML=S.leaks.map((l,k)=>`<tr data-k="${k}" class="${l.confirmed?'':'off'}"><td><input type="checkbox" data-l="confirmed" ${l.confirmed?'checked':''}></td><td><input type="text" data-l="tag" value="${l.tag}"></td><td>${l.kind}</td><td><input type="number" step="0.01" data-l="x" value="${l.x}"></td><td><input type="number" step="0.01" data-l="y" value="${l.y}"></td><td><input type="number" step="0.01" data-l="z" value="${l.z}"></td><td title="${(l.note||'').replace(/"/g,'&quot;')}">${(l.note||'').slice(0,70)}</td><td><button onclick="zoomXY(${l.x},${l.y})">zoom</button> <button onclick="S.leaks.splice(${k},1);changedLeaks()">del</button></td></tr>`).join('');
 }}
$('tb').addEventListener('change',e=>{ const t=e.target; const tr=t.closest('tr'); if(!tr) return;
 if(curTab==='items'){ const it=S.items.find(i=>i.id===tr.dataset.id); const f=t.dataset.f||t.closest('td').dataset.f; if(!it||!f) return;
   if(f==='sel'){ t.checked?sel.add(it.id):sel.delete(it.id); renderTable(); draw(); return}
   if(f==='include') it.include=t.checked; else if(f==='cls') it.cls=t.value; else if(f==='name') it.name=t.value; else it[f]=+t.value;
   if(f==='od'){for(const [k,v] of Object.entries(NPS)) if(Math.abs(v-it.od)<0.003) it.nps=k}
   changed()}
 else { const l=S.leaks[+tr.dataset.k]; const f=t.dataset.l; if(!l||!f) return; l[f]=f==='confirmed'?t.checked:(f==='tag'?t.value:+t.value); changedLeaks()} });
function zoomTo(id){const it=S.items.find(i=>i.id===id);const xs=it.fp.map(p=>p[0]),ys=it.fp.map(p=>p[1]);V.cx=(Math.min(...xs)+Math.max(...xs))/2;V.cy=(Math.min(...ys)+Math.max(...ys))/2;V.k=Math.min(W()/(Math.max(...xs)-Math.min(...xs)+4),H()/(Math.max(...ys)-Math.min(...ys)+4));sel=new Set([id]);renderTable();draw()}
function zoomXY(x,y){V.cx=x;V.cy=y;V.k=Math.max(V.k,H()/8);draw()}

resize(); setMode('pan'); init();
</script></body></html>
"""
