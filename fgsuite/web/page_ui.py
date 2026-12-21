# Studio layout of the drawing tool: top step bar, icon tool rail, contextual properties strip, 2D / split / 3D,
# inspector (items / leaks / setup), light + dark themes. Loaded after page_js.py and page_3d.py.
JS_UI = r"""
// ---------------------------------------------------------------- theme
THM={}; HIDE=new Set();
function cssv(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim()}
function hexRgb(h){h=h.replace('#','');if(h.length===3)h=h.split('').map(c=>c+c).join('');const n=parseInt(h,16);return [(n>>16&255)/255,(n>>8&255)/255,(n&255)/255]}
function applyTheme(){ let t='light'; try{t=localStorage.getItem('fg_theme')||'light'}catch(e){} document.documentElement.dataset.theme=t; const dark=t==='dark';
  THM={cv:cssv('--cv')||'#fff',ink:cssv('--ink'),mute:cssv('--mute'),sel:dark?'#38bdf8':'#0b1220'}; THM.cv3=hexRgb(dark?'#0f151c':'#f4f6f9');
  Object.assign(ROLE_COL,dark?{auto:'#6b7a8c',building:'#c3ccd6',structure:'#5d6b7c',annotation:'#334155',piping:'#4dabf7',equipment:'#ffa94d'}
                                :{auto:'#7d8a96',building:'#343a40',structure:'#adb5bd',annotation:'#d0d5da',piping:'#4dabf7',equipment:'#ffa94d'});
  if(typeof draw==='function'&&S) draw(); if(window.gl3dDrawIfOpen) gl3dDrawIfOpen()}
function toggleTheme(){ const t=document.documentElement.dataset.theme==='dark'?'light':'dark'; try{localStorage.setItem('fg_theme',t)}catch(e){} applyTheme()}
window.addEventListener('storage',e=>{ if(e.key==='fg_theme') applyTheme()});
applyTheme();

// ---------------------------------------------------------------- icons / rail / steps
const ICO={select:'M5 3l14 8-6 1.5L10 19z',pan:'M8 11V5a1.5 1.5 0 0 1 3 0v5M11 10V3.5a1.5 1.5 0 0 1 3 0V10M14 10V5a1.5 1.5 0 0 1 3 0v8a7 7 0 0 1-7 7h-.5A6.5 6.5 0 0 1 4 15.6L3 13a1.5 1.5 0 0 1 2.6-1.4L8 14',
 move:'M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3',copy:'M9 9h11v11H9zM5 15H4V4h11v1',rotate:'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7',
 pick:'M4 4h16v16H4zM12 8v8M8 12h8',walk:'M5 19l5-12 5 7 4-9M5 19h.01M10 7h.01M15 14h.01M19 5h.01',entity:'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18',box:'M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10',
 split:'M4 20L20 4M6 4h4M4 6v4M14 20h4M20 14v4',level:'M4 20h16M7 20V8M12 20V4M17 20v-9',tpipe:'M3 7h8a5 5 0 0 1 5 5v9M3 11h8a1 1 0 0 1 1 1v9',route:'M4 20V9a3 3 0 0 1 3-3h10M14 3l3 3-3 3M17 20h3',
 cline:'M3 12h18M3 12h.01M21 12h.01',pipe2e:'M3 8h18M3 16h18M8 8v8',valve:'M4 7v10l8-5zM20 7v10l-8-5zM12 12V4M9 4h6',leak:'M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z',
 measure:'M3 17L17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2',window:'M4 4h16v16H4zM4 9h16',origin:'M12 3v18M3 12h18M12 12m-3 0a3 3 0 1 0 6 0a3 3 0 1 0-6 0'};
const ic=k=>`<svg class="i" viewBox="0 0 24 24"><path d="${ICO[k]||''}"/></svg>`;
const RAIL=[['select','Select','V'],['pan','Pan','Esc'],null,['pick','Pick','P'],['walk','Walk','W'],['entity','Entity','E'],['box','Box','B'],['split','Split','S'],['level','Level','L'],null,
 ['tpipe','Trace pipe','T'],['route','Route','R'],['cline','C-line','K'],['pipe2e','Edges',''],['valve','Valve',''],['leak','Leak',''],null,['move','Move','M'],['copy','Copy','C'],['rotate','Rotate','O'],['measure','Measure','D'],null,['window','Window',''],['origin','Origin','']];
$('rail').innerHTML=RAIL.map(r=>r?`<button data-m="${r[0]}" onclick="railTool('${r[0]}')" title="${r[1]}${r[2]?' ('+r[2]+')':''}">${ic(r[0])}<span>${r[1]}</span></button>`:'<div class="sep"></div>').join('');
function railTool(m){ if(['pick','walk','entity','box','split','level'].includes(m)) openStep(4); else if(['tpipe','route','cline','pipe2e','valve','leak'].includes(m)) openStep(5); else if(['window','origin'].includes(m)) openStep(2); setMode(m)}
const STEPS=[[1,'Open'],[2,'Frame'],[3,'Layers'],[4,'Surfaces'],[5,'Piping'],[6,'3D check'],[7,'Export']];
$('nav').innerHTML=STEPS.map(([n,t])=>`<button id="nv${n}" onclick="navStep(${n})"><span class="n">${n}</span>${t}</button>`).join('');
function navStep(n){ openStep(n); sideTab('steps'); if(n===6&&view==='2d') setView('split'); if(n===4&&['pan','select'].includes(mode)) setMode('pick'); if(n===5&&['pan','select'].includes(mode)) setMode('tpipe')}
const _openStep=openStep; openStep=function(n){ _openStep(n); for(const [k] of STEPS){ const b=$('nv'+k); if(b){ b.classList.toggle('on',k===n); b.classList.toggle('done',$('st'+k).classList.contains('done'))} } };
function sideTab(t){ for(const k of ['items','leaks','steps']){ $('sb_'+k).classList.toggle('on',k===t); $('sp_'+k).classList.toggle('on',k===t)} renderList()}
function toggleTable(){ const b=$('bottom'); b.classList.toggle('min'); $('tg_tb').classList.toggle('on',!b.classList.contains('min')); $('tbtog').innerHTML=b.classList.contains('min')?'&#9650;':'&#9660;'; setTimeout(()=>{resize(); if(window.gl3dResize) gl3dResize()},0)}
function tgl(id){ const c=$(id); c.checked=!c.checked; $(id==='showtx'?'tg_tx':'tg_ex').classList.toggle('on',c.checked); draw(); renderList()}
function zoomBy(f){ V.k*=f; draw()}
function camPreset(p){ if(p==='fit') return loadMesh(true); const v={iso:[-0.9,0.75],top:[-Math.PI/2,1.553],front:[-Math.PI/2,0.05],side:[0,0.05]}[p]; CAM.az=v[0]; CAM.el=v[1]; gl3dDraw()}

// ---------------------------------------------------------------- contextual strip
const SURF_M=['pick','walk','entity','box','split','level'], PIPE_M=['tpipe','route','cline','pipe2e','valve','leak','pipe'];
const MODE_T={pan:'Pan',select:'Select',move:'Move',copy:'Copy',rotate:'Rotate',pick:'Draw surface · pick inside',walk:'Draw surface · walk edge',entity:'Draw surface · closed entity',box:'Draw surface · box',split:'Split surface',level:'Level from text',
 tpipe:'Trace pipe',route:'Route pipe',cline:'Centre-line pipe',pipe2e:'Pipe by edges',valve:'Insert valve',leak:'Leak source',measure:'Measure',window:'Pick study window',origin:'Pick origin (0,0)',parentpick:'Pick the parent surface'};
function ctxStrip(){ $('ctxt').textContent=MODE_T[mode]||mode; $('g_surf').classList.toggle('on',SURF_M.includes(mode)); $('g_pipe').classList.toggle('on',PIPE_M.includes(mode));
  $('g_sel').classList.toggle('on',['select','pan','move','copy','rotate'].includes(mode)&&sel.size>0); $('ctxsel').textContent=sel.size?sel.size+' selected':''; $('ctxdone').style.display=['pan','select'].includes(mode)?'none':''}
const _setMode=setMode; setMode=async function(m){ const r=_setMode(m); ctxStrip(); return r};

// ---------------------------------------------------------------- class chips, item and leak lists
function renderChips(){ if(!S||!S.open){$('chips').innerHTML='';return} const n={}; for(const it of S.items) if(!it.candidate&&it.include) n[it.cls]=(n[it.cls]||0)+1;
  const cls=[...new Set(S.items.filter(i=>!i.candidate).map(i=>i.cls))].sort();
  $('chips').innerHTML=cls.map(c=>`<span class="chip ${HIDE.has(c)?'off':''}" data-c="${esc(c)}" title="show / hide ${esc(c)}"><i style="background:${CLS_COL[c]||toHex(hashCol(c))}"></i>${esc(c)} <b>${n[c]||0}</b></span>`).join('')+
   (S.leaks.length?`<span class="chip" onclick="sideTab('leaks')"><i style="background:#d6336c;border-radius:50%"></i>leaks <b>${S.leaks.filter(l=>l.confirmed).length}/${S.leaks.length}</b></span>`:'')}
$('chips').addEventListener('click',e=>{ const c=e.target.closest('[data-c]'); if(!c) return; const k=c.dataset.c; HIDE.has(k)?HIDE.delete(k):HIDE.add(k); renderChips(); draw(); renderList()});
let LQ='', LC='';
function renderList(){ if(!S||!S.open){ $('sp_items').innerHTML='<div class="hint" style="padding:14px">Open a DXF (Setup → 1).</div>'; $('sp_leaks').innerHTML=''; return}
  if($('sp_items').classList.contains('on')){
    const showEx=$('showex').checked; const q=LQ.toLowerCase();
    const its=S.items.filter(i=>!i.candidate&&(i.include||showEx)&&(!LC||i.cls===LC)&&(!q||(i.name+' '+i.cls+' '+(i.layer||'')+' '+(i.note||'')+' '+(i.nps||'')).toLowerCase().includes(q)));
    const cls=[...new Set(S.items.map(i=>i.cls))].sort();
    const hd=$('lhd'); if(!hd){ $('sp_items').innerHTML=`<div class="lhd" id="lhd"><input type="text" id="lq" placeholder="Search name, class, layer, size…"><div class="row"><select id="lc"></select><button onclick="selectAll()" title="Ctrl+A">All</button><button onclick="clearSel()">None</button></div></div><div id="lbody"></div>`;
      $('lq').oninput=()=>{LQ=$('lq').value;renderList()}; $('lc').onchange=()=>{LC=$('lc').value;renderList()} }
    $('lc').innerHTML=`<option value="">All classes (${S.items.filter(i=>!i.candidate).length})</option>`+cls.map(c=>`<option ${c===LC?'selected':''} value="${esc(c)}">${esc(c)}</option>`).join('');
    const z=it=>{const [a,b]=zr(it);return `${a.toFixed(2)}–${b.toFixed(2)} m`};
    const sub=it=>isPipe(it)?(it.nps||'')+(it.kind==='run'?` · ${runLen(it).toFixed(1)} m`:''):(SHAPE_LBL[shapeOf(it)]||it.kind).split(' (')[0]+(it.group?' · '+it.group:'');
    $('lbody').innerHTML=its.slice(0,800).map(it=>`<div class="li ${sel.has(it.id)?'sel':''} ${it.include?'':'off'}" data-id="${esc(it.id)}"><span class="d" style="background:${colOf(it)}"></span><div style="min-width:0"><div class="nm">${esc(it.name)}</div><div class="sub">${esc(it.cls)} · ${esc(sub(it))}</div></div>
      <span class="z">${z(it)}</span><button class="ib" data-a="inc" title="${it.include?'exclude':'include'}">${it.include?'<svg class="i" viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>':'<svg class="i" viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3 3.6M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a9.7 9.7 0 0 0 5.4-1.6"/></svg>'}</button>
      <button class="ib" data-a="del" title="delete"><svg class="i" viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg></button></div>`).join('')+(its.length>800?`<div class="hint" style="padding:8px">${its.length-800} more – use the search.</div>`:'')+(its.length?'':'<div class="hint" style="padding:14px">No items yet: draw with the tools on the left.</div>');
    $('sb_items').textContent=`Items (${S.items.filter(i=>!i.candidate).length})`}
  else if($('sp_leaks').classList.contains('on')){
    $('sp_leaks').innerHTML=`<div class="lhd"><div class="row"><button onclick="confirmAllLeaks()">Confirm all</button><button onclick="setMode('leak')">+ Add on a pipe</button></div></div>`+S.leaks.map((l,i)=>`<div class="li ${l.confirmed?'':'off'}" data-leak="${i}"><span class="d" style="background:${l.confirmed?'#d6336c':'#fab005'}"></span><div><div class="nm">${esc(l.tag)}</div><div class="sub">${esc(l.kind)}${l.note?' · '+esc(l.note):''}</div></div>
      <span class="z">Z ${(+l.z).toFixed(2)}</span><button class="ib" data-a="conf" title="${l.confirmed?'unconfirm':'confirm'}">${l.confirmed?'✓':'?'}</button><button class="ib" data-a="ldel" title="delete"><svg class="i" viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg></button></div>`).join('')+(S.leaks.length?'':'<div class="hint" style="padding:14px">No leak sources. Trace pipe proposes them at valves / flanges, or use the Leak tool.</div>')}
  $('sb_leaks').textContent=`Leaks (${S.leaks.filter(l=>l.confirmed).length}/${S.leaks.length})`; ctxStrip()}
function confirmAllLeaks(){ snapshot(); S.leaks.forEach(l=>l.confirmed=true); changed()}
$('side').addEventListener('click',e=>{ const li=e.target.closest('.li'); if(!li) return; const a=e.target.closest('[data-a]'); a&&e.stopPropagation();
  if(li.dataset.leak!==undefined){ const l=S.leaks[+li.dataset.leak]; if(!a){ zoomXY(l.x,l.y); return} snapshot(); if(a.dataset.a==='conf') l.confirmed=!l.confirmed; else S.leaks.splice(+li.dataset.leak,1); changed(); return}
  const id=li.dataset.id, it=S.items.find(i=>i.id===id); if(!it) return;
  if(a&&a.dataset.a==='inc'){ snapshot(); it.include=!it.include; changed(); return} if(a&&a.dataset.a==='del'){ sel=new Set([id]); delSel(); return}
  if(e.shiftKey||e.ctrlKey){ sel.has(id)?sel.delete(id):sel.add(id)} else sel=new Set([id]); renderTable(); draw(); if(view!=='2d') gl3dDraw(); ctxStrip()});
$('side').addEventListener('dblclick',e=>{ const li=e.target.closest('.li[data-id]'); if(li) zoomTo(li.dataset.id)});
const _renderTable=renderTable; renderTable=function(){ _renderTable(); renderList()};
let OPENED=false; const _refreshSide=refreshSide; refreshSide=function(){ _refreshSide(); renderChips(); if(S&&S.open&&!OPENED){ OPENED=true; setTimeout(()=>sideTab('items'),0)} if(S&&S.open){ $('hdrfile').textContent=S.name+'.dxf'; $('vunits').textContent=S.settings.units+' → m'} for(const [k] of STEPS){const b=$('nv'+k); if(b) b.classList.toggle('done',$('st'+k).classList.contains('done'))} };
new ResizeObserver(()=>{ resize(); if(window.gl3dResize) gl3dResize()}).observe($('main'));
setTimeout(()=>{ openStep(1); ctxStrip(); renderList(); if(!S||!S.open) sideTab('steps')},0);
"""
