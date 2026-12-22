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
  if(typeof draw==='function'&&S){ draw(); renderLayers()} if(typeof view!=='undefined'&&view!=='2d'&&typeof BUF!=='undefined'&&BUF) loadMesh(false)}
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
Object.assign(ICO,{poly:'M4 9l8-6 8 7-4 10H7z',circle:'M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16M12 12h8',wall:'M3 5h18v5H3zM3 14h18v5H3zM9 5v5M15 14v5',arcwall:'M4 19A15 15 0 0 1 19 4M9 20A10.500 10.500 0 0 1 20 9',drum:'M6 7h12M6 17h12M6 7a3 5 0 0 0 0 10M18 7a3 5 0 0 1 0 10',stairs:'M3 20h5v-5h5v-5h5V5h3',rack:'M5 21V6M19 21V6M3 6h18M8 3v3M12 3v3M16 3v3',zone:'M4 4h4M12 4h4M20 4v4M20 12v4M20 20h-4M12 20H8M4 20v-4M4 12V8',null:'M4 4h16v16H4zM4 4l16 16',mirror:'M12 3v18M9 7L3 17h6zM15 7l6 10h-6z',scale:'M4 20V10h10v10zM10 6h10v10M20 4l-6 6'});
Object.assign(ICO,{lib:'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM16.500 13v7M13 16.500h7',pline:'M3 19l5-9 6 4 6-9M3 19h.01M8 10h.01M14 14h.01M20 5h.01',arc:'M3 18A14 14 0 0 1 20 6M3 18h.01M20 6h.01',cons:'M3 20L20 3M3 20l3-1M20 3l-3 1M9 11l4 4',mark:'M12 4v16M4 12h16M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8',trim:'M6 8a2.500 2.500 0 1 0 0-5a2.500 2.500 0 1 0 0 5M6 21a2.500 2.500 0 1 0 0-5a2.500 2.500 0 1 0 0 5M8 7l12 10M8 17L20 7',extend:'M3 12h12M11 8l4 4-4 4M20 4v16',offset:'M4 20V10a6 6 0 0 1 6-6h10M9 20v-8a3 3 0 0 1 3-3h8',fillet:'M4 20V12A8 8 0 0 1 12 4h8',chamfer:'M4 20V12L12 4h8',break:'M3 12h6M15 12h6M10 7l-2 10M16 7l-2 10',join:'M3 12h7M14 12h7M12 12m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0',cut:'M3 4h18v16H3zM9 9h6v6H9z',opening:'M3 20h5V6h8v14h5M8 13h8'});
const RAIL=['Library',['lib','Library',''],'Trace',['select','Select','V'],['pick','Pick','P'],['walk','Walk','W'],['entity','Entity','E'],'Draw',['pline','Line','L'],['arc','Arc','A'],['poly','Polygon','G'],['box','Rect','R'],['circle','Circle','C'],['wall','Wall','B'],['arcwall','Arc wall',''],['drum','Drum','H'],['stairs','Stairs',''],['rack','Rack',''],['cons','Guide line',''],['mark','Marker',''],'Piping',['tpipe','Trace','T'],['route','Pipe','Q'],['cline','C-line','K'],['pipe2e','2 edges',''],['valve','Valve',''],['leak','Leak','I'],
 'Edit',['move','Move','M'],['copy','Copy','Shift+C'],['rotate','Rotate','O'],['mirror','Mirror','Shift+M'],['scale','Scale',''],['trim','Trim','X'],['extend','Extend','Shift+X'],['offset','Offset','Y'],['fillet','Fillet','U'],['chamfer','Chamfer','Shift+U'],['break','Break',''],['join','Join','J'],['cut','Cut out',''],['opening','Opening',''],['split','Split','S'],['level','Level','N'],['measure','Measure','D'],'Study',['zone','Zone','Z'],['null','Null zone',''],['window','Window',''],['origin','Origin','']];
$('rail').innerHTML=RAIL.map(r=>typeof r==='string'?`<h5>${r}</h5>`:`<button data-m="${r[0]}" onclick="railTool('${r[0]}')" title="${MODE_T0(r[0])||r[1]}${r[2]?' ('+r[2]+')':''}">${ic(r[0])}<span>${r[1]}</span></button>`).join('');
function MODE_T0(m){ return ({lib:'Asset library: walls, tanks, equipment, piping, valves, zones and your presets',pick:'Pick inside a closed area',walk:'Walk along the edge lines',entity:'Take a closed polyline / circle',poly:'Polygon, or freehand by dragging',box:'Rectangle: corners, centre or rotated',circle:'Circle / vessel / sphere / riser',wall:'Wall with thickness',arcwall:'Curved wall',drum:'Horizontal drum',stairs:'Stairs / ramp',rack:'Pipe rack',tpipe:'Trace a pipe with one click',route:'Draw a pipe',cline:'Pipe along one centre line',pipe2e:'Pipe between two edge lines',valve:'Valve on a pipe',leak:'Leak source',level:'Set a level from a text',split:'Cut a surface in two',zone:'Detection zone',null:'Null zone (no coverage needed)',pline:'Line / smart polyline: solid, surface or guide line, with arcs',arc:'Arc',cons:'Construction line (reference only)',mark:'Point marker',trim:'Trim at the crossing lines',extend:'Extend to the next line',offset:'Parallel copy',fillet:'Round a corner',chamfer:'Cut a corner',break:'Break a line',join:'Join lines / merge surfaces',cut:'Cut an opening out of a surface',opening:'Door, window or louver in a wall',window:'Study window',origin:'Origin (0,0)'})[m]}
function railTool(m){ if(SURF_M.includes(m)) openStep(4); else if(PIPE_M.includes(m)) openStep(5); else if(['window','origin'].includes(m)) openStep(2); setMode(m)}
const STEPS=[[1,'Open'],[2,'Frame'],[3,'Layers'],[4,'Surfaces'],[5,'Piping'],[6,'3D check'],[7,'Export']];
$('nav').innerHTML=STEPS.map(([n,t])=>`<button id="nv${n}" onclick="navStep(${n})"><span class="n">${n}</span>${t}</button>`).join('');
function navStep(n){ openStep(n); sideTab(n===3?'layers':'steps'); if(n===6&&view==='2d') setView('split'); if(n===4&&['pan','select'].includes(mode)) setMode('pick'); if(n===5&&['pan','select'].includes(mode)) setMode('tpipe')}
const _openStep=openStep; openStep=function(n){ _openStep(n); for(const [k] of STEPS){ const b=$('nv'+k); if(b){ b.classList.toggle('on',k===n); b.classList.toggle('done',$('st'+k).classList.contains('done'))} } };
function sideTab(t){ for(const k of ['items','lib','leaks','layers','checks','steps']){ $('sb_'+k).classList.toggle('on',k===t); $('sp_'+k).classList.toggle('on',k===t)} renderList()}
function toggleTable(){ const b=$('bottom'); b.classList.toggle('min'); $('tg_tb').classList.toggle('on',!b.classList.contains('min')); $('tbtog').innerHTML=b.classList.contains('min')?'&#9650;':'&#9660;'; setTimeout(()=>{resize(); if(window.gl3dResize) gl3dResize()},0)}
function tgl(id){ const c=$(id); c.checked=!c.checked; $(id==='showtx'?'tg_tx':'tg_ex').classList.toggle('on',c.checked); draw(); renderList()}
function zoomBy(f){ V.k*=f; draw()}
function camPreset(p){ if(p==='fit') return loadMesh(true); const v={iso:[-0.9,0.62],top:[-Math.PI/2,1.565],front:[-Math.PI/2,0.08],side:[0,0.08]}[p];
  let a=v[0]; while(a-CT.az>Math.PI) a-=2*Math.PI; while(a-CT.az<-Math.PI) a+=2*Math.PI; CT.az=a; CT.el=v[1]; VEL.az=VEL.el=0; gl3dDraw()}

// ---------------------------------------------------------------- contextual strip
const SURF_M=['pick','walk','entity','box','poly','circle','wall','arcwall','drum','stairs','rack','split','level','pline','arc','cons','mark'], PIPE_M=['tpipe','route','cline','pipe2e','valve','leak','pipe'];
const MODE_T={pan:'Pan',select:'Select',move:'Move',copy:'Copy',rotate:'Rotate',pick:'Draw surface · pick inside',walk:'Draw surface · walk edge',entity:'Draw surface · closed entity',box:'Draw surface · box',split:'Split surface',level:'Level from text',
 tpipe:'Trace pipe',route:'Route pipe',cline:'Centre-line pipe',pipe2e:'Pipe by edges',valve:'Insert valve',leak:'Leak source',measure:'Measure',window:'Pick study window',origin:'Pick origin (0,0)',parentpick:'Pick the parent surface'};
// the strip is also the property bar of the selection: it shows the selected item's values and a change applies
// to every selected item (shape, class, Z0, height / size, CL, elbows)
let STRIP_KEY='';
function ctxStrip(){ $('ctxt').textContent=MODE_T[mode]||mode; const its=S&&S.items?selItems():[], idle=['select','pan','move','copy','rotate','mirror','scale'].includes(mode);
  const hasS=its.some(isSurf), hasP=its.some(isPipe);
  $('g_surf').classList.toggle('on',SURF_M.includes(mode)||idle&&hasS); $('g_pipe').classList.toggle('on',PIPE_M.includes(mode)||idle&&hasP);
  $('lwalkfollow').style.display='none';
  $('g_sel').classList.toggle('on',idle&&sel.size>0); $('g_pick').classList.toggle('on',mode==='select'&&!sel.size); cvtPanel(); $('ctxsel').textContent=sel.size?sel.size+' selected':''; $('ctxdone').style.display=['pan','select'].includes(mode)?'none':'';
  $('ctxapply').textContent=its.length?'✎ edits the selection':'';
  // idle: the strip shows the selection. Tool armed: it holds the tool's own values, whatever was selected before
  const key=(idle?'':'tool')+[...sel].sort().join(','); if(key!==STRIP_KEY){ STRIP_KEY=key; if(idle) syncStrip(its)} }
const TOOLV={}, STRIP_F=['newshape','newcls','newz0','newh','newnps','newcl','newbend'];
function toolVals(restore){ for(const id of STRIP_F){ const e=$(id); if(!restore) TOOLV[id]=e.value; else if(TOOLV[id]!==undefined) e.value=TOOLV[id]} }
const IDLE_M=['select','pan','move','copy','rotate','mirror','scale'];
function syncStrip(its){ const sf=its.find(isSurf), pp=its.find(isPipe), act=document.activeElement;
  const setv=(id,v)=>{ const e=$(id); if(e&&e!==act&&v!==undefined&&v!==null&&!(typeof v==='number'&&isNaN(v))) e.value=v};
  if(sf){ const [a,b]=zr(sf); setv('newshape',shapeOf(sf)==='run'?'hcyl':shapeOf(sf)); setv('newcls',sf.cls); setv('newz0',a.toFixed(2)); setv('newh',(b-a).toFixed(2)) }
  if(pp){ if(NPS[pp.nps]) setv('newnps',pp.nps); setv('newcl',(pp.kind==='run'&&pp.path.length?pp.path[0][2]:pp.z).toFixed(2)); if(pp.kind==='run'){ const d=pp.bend>0?+(pp.bend/pp.od).toFixed(1):0; if([...$('newbend').options].some(o=>+o.value===d)) setv('newbend',String(d)) } } }
async function stripEdit(f){ const armed=!IDLE_M.includes(mode); const its=selItems(); if(armed||!its.length) toolVals(false); if(!its.length||armed&&its.length>1) return; const v=$({shape:'newshape',cls:'newcls',z0:'newz0',h:'newh',nps:'newnps',cl:'newcl',bendD:'newbend'}[f]).value;
  if(f==='shape') return convertTo(its.map(i=>i.id),v);
  const tgt=its.filter(i=>['nps','cl','bendD'].includes(f)?isPipe(i):isSurf(i)); if(!tgt.length) return;
  if((f==='z0'||f==='h'||f==='cl')&&(v===''||isNaN(+v))) return;
  snapshot(); let n=0; for(const it of tgt) if(setField(it,f,v)) n++; if(!n){ HIST.drop(); return} changed(); STRIP_KEY=''; toast(`${n} selected item(s) updated`)}
for(const [id,f] of [['newshape','shape'],['newcls','cls'],['newz0','z0'],['newh','h'],['newnps','nps'],['newcl','cl'],['newbend','bendD']]) $(id).addEventListener('change',()=>stripEdit(f));
const _setMode=setMode; setMode=async function(m){ const was=IDLE_M.includes(mode); if(!was) toolVals(false); else if(!IDLE_M.includes(m)) toolVals(true); const r=_setMode(m); ctxStrip(); return r};

// ---------------------------------------------------------------- class chips, item and leak lists
function renderChips(){ if(!S||!S.open){$('chips').innerHTML='';return} const n={}; for(const it of S.items) if(!it.candidate&&it.include) n[it.cls]=(n[it.cls]||0)+1;
  const cls=[...new Set(S.items.filter(i=>!i.candidate).map(i=>i.cls))].sort();
  $('chips').innerHTML=cls.map(c=>`<span class="chip ${HIDE.has(c)?'off':''}" data-c="${esc(c)}" title="show / hide ${esc(c)}"><i style="background:${CLS_COL[c]||toHex(hashCol(c))}"></i>${esc(c)} <b>${n[c]||0}</b></span>`).join('')+
   (S.leaks.length?`<span class="chip" onclick="sideTab('leaks')"><i style="background:#d6336c;border-radius:50%"></i>leaks <b>${S.leaks.filter(l=>l.confirmed).length}/${S.leaks.length}</b></span>`:'')}
$('chips').addEventListener('click',e=>{ const c=e.target.closest('[data-c]'); if(!c) return; const k=c.dataset.c; HIDE.has(k)?HIDE.delete(k):HIDE.add(k); renderChips(); draw(); renderList()});
let LQ='', LC='', LF='';
function renderList(){ if(!S||!S.open){ $('sp_items').innerHTML='<div class="hint" style="padding:14px">Open a DXF (Setup → 1).</div>'; $('sp_leaks').innerHTML=''; return}
  $('sb_items').textContent=`Items (${S.items.filter(i=>!i.candidate).length})`;
  if($('sp_items').classList.contains('on')){
    const showEx=$('showex').checked; const q=LQ.toLowerCase();
    const its=S.items.filter(i=>(LF==='cand'?i.candidate:!i.candidate)&&(i.include||showEx||LF==='ex')&&(!LC||i.cls===LC)&&(LF==='bad'?(S.issues||{})[i.id]:LF==='ex'?!i.include:LF==='lock'?i.lock:LF==='open'?occOf(i)!=='solid':true)&&(!q||(i.name+' '+i.cls+' '+(i.layer||'')+' '+(i.note||'')+' '+(i.nps||'')).toLowerCase().includes(q)));
    const cls=[...new Set(S.items.map(i=>i.cls))].sort();
    const hd=$('lhd'); if(!hd){ $('sp_items').innerHTML=`<div id="props"></div><div class="lhd" id="lhd"><input type="text" id="lq" placeholder="Search name, class, layer, size…"><div class="row"><select id="lc"></select><select id="lf" title="filter"><option value="">Any state</option><option value="bad">With a problem</option><option value="cand">Unconfirmed proposals</option><option value="ex">Excluded</option><option value="open">See-through</option><option value="lock">Locked</option></select><button onclick="selectAll()" title="Ctrl+A">All</button><button onclick="clearSel()">None</button></div></div><div id="lbody"></div>`;
      $('lq').oninput=()=>{LQ=$('lq').value;renderList()}; $('lc').onchange=()=>{LC=$('lc').value;renderList()}; $('lf').onchange=()=>{LF=$('lf').value;renderList()} }
    $('lc').innerHTML=`<option value="">All classes (${S.items.filter(i=>!i.candidate).length})</option>`+cls.map(c=>`<option ${c===LC?'selected':''} value="${esc(c)}">${esc(c)}</option>`).join('');
    const z=it=>{const [a,b]=zr(it);return `${a.toFixed(2)}–${b.toFixed(2)} m`};
    const sub=it=>isPipe(it)?(it.nps||'')+(it.kind==='run'?` · ${runLen(it).toFixed(1)} m`:''):it.asset&&LT(it.asset)?LT(it.asset).label.split(' (')[0]+(it.group?' · '+it.group:''):it.candidate&&it.rec_type?recT(it)+' '+Math.round(it.conf*100)+' %':(SHAPE_LBL[shapeOf(it)]||it.kind).split(' (')[0]+(it.group?' · '+it.group:'');
    $('lbody').innerHTML=its.slice(0,800).map(it=>`<div class="li ${sel.has(it.id)?'sel':''} ${it.include?'':'off'}" data-id="${esc(it.id)}"><span class="d" style="background:${colOf(it)}"></span><div style="min-width:0"><div class="nm">${(S.issues||{})[it.id]?'<span style="color:var(--bad)" title="'+esc(S.issues[it.id][0].text)+'">⚠</span> ':''}${esc(it.name)}</div><div class="sub">${esc(it.cls)} · ${esc(sub(it))}</div></div>
      <span class="z">${z(it)}</span>${it.lock?'<button class="ib" data-a="unlock" title="locked - click to unlock">🔒</button>':''}${it.candidate?'<button class="ib" data-a="acc" title="accept this proposal">✓</button>':''}<button class="ib" data-a="inc" title="${it.include?'exclude':'include'}">${it.include?'<svg class="i" viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>':'<svg class="i" viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3 3.6M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a9.7 9.7 0 0 0 5.4-1.6"/></svg>'}</button>
      <button class="ib" data-a="del" title="delete"><svg class="i" viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg></button></div>`).join('')+(its.length>800?`<div class="hint" style="padding:8px">${its.length-800} more – use the search.</div>`:'')+(its.length?'':'<div class="hint" style="padding:14px">No items yet: draw with the tools on the left.</div>');
    renderProps()}
  else if($('sp_leaks').classList.contains('on')){
    $('sp_leaks').innerHTML=leakPanel()}
  ctxStrip()}
function confirmAllLeaks(){}   // page_lib.py
$('side').addEventListener('click',e=>{ const li=e.target.closest('.li'); if(!li) return; const a=e.target.closest('[data-a]'); a&&e.stopPropagation();
  if(li.dataset.zone!==undefined) return; if(li.dataset.leak!==undefined){ const l=S.leaks[+li.dataset.leak]; if(!a){ LSEL=LSEL===+li.dataset.leak?-1:+li.dataset.leak; if(LSEL>=0) zoomXY(l.x,l.y); renderList(); return} snapshot('Leak source'); const k=+li.dataset.leak; if(a.dataset.a==='conf') leakSet(l,'confirmed'); else if(a.dataset.a==='rej') leakSet(l,'rejected'); else { S.leaks.splice(k,1); LSEL=-1} changed(); return}
  const id=li.dataset.id, it=S.items.find(i=>i.id===id); if(!it) return;
  if(a&&a.dataset.a==='inc'){ snapshot(); it.include=!it.include; changed(); return} if(a&&a.dataset.a==='unlock'){ snapshot(); it.lock=false; changed(); return} if(a&&a.dataset.a==='acc') return accept(new Set([id])); if(a&&a.dataset.a==='del'){ sel=new Set([id]); delSel(); return}
  if(e.shiftKey||e.ctrlKey){ sel.has(id)?sel.delete(id):sel.add(id)} else sel=new Set([id]); renderTable(); draw(); if(view!=='2d') gl3dDraw(); ctxStrip()});
$('side').addEventListener('dblclick',e=>{ const li=e.target.closest('.li[data-id]'); if(li) zoomTo(li.dataset.id)});
let SEL3='';
const _renderTable=renderTable; renderTable=function(){ _renderTable(); renderList(); const k=[...sel].join(','); if(k!==SEL3){ SEL3=k; if(view!=='2d'&&BUF){ sel3d(); gl3dDraw()} } };
let OPENED=false; const _refreshSide=refreshSide; refreshSide=function(){ _refreshSide(); renderChips(); if(S&&S.open&&!OPENED){ OPENED=true; setTimeout(()=>sideTab('items'),0)} if(S&&S.open){ $('hdrfile').textContent=S.name+'.dxf'; $('vunits').textContent=S.settings.units+' → m'} for(const [k] of STEPS){const b=$('nv'+k); if(b) b.classList.toggle('done',$('st'+k).classList.contains('done'))} };
{ const ro=new ResizeObserver(()=>{ resize(); if(window.gl3dResize) gl3dResize()}); ro.observe($('main')); ro.observe($('v2')); new ResizeObserver(()=>$('main').style.setProperty('--row2',Math.max(0,$('ctx').offsetHeight-40)+'px')).observe($('ctx'))}
setTimeout(()=>{ if(!S||!S.open) openStep(1); ctxStrip(); renderList(); if(!S||!S.open) sideTab('steps')},0);

// ---------------------------------------------------------------- properties of the selection (inspector)
function renderProps(){ const host=$('props'); if(!host) return; const its=selItems().filter(i=>!i.candidate); if(!its.length){ host.innerHTML=''; host.className=''; return}
  if(host.contains(document.activeElement)&&host.dataset.key===[...sel].join(',')) return;  // do not rebuild under the cursor
  host.dataset.key=[...sel].join(','); host.className='props'; const one=its.length===1?its[0]:null, sf=its.filter(isSurf), pp=its.filter(isPipe);
  const f=(lbl,fld,val,step,extra)=>`<div><label>${lbl}</label><input data-p="${fld}" type="text" ${step?'data-len':''} value="${val===undefined||val===null?'':val}" ${extra||''}></div>`;
  const common=(fn,k)=>{ const v=its.map(fn); return v.every(x=>x===v[0])?v[0]:''};
  let h=`<div class="ph"><span class="d" style="width:10px;height:10px;border-radius:3px;background:${one?colOf(one):'#888'}"></span><b>${one?esc(one.name||one.id):its.length+' items'}</b><span class="kv">${one?esc(one.id)+' · '+esc(one.asset&&LT(one.asset)?LT(one.asset).label:SHAPE_LBL[shapeOf(one)]||one.kind):sf.length+' surfaces · '+pp.length+' pipes'}</span></div>`;
  if(one) h+=`<div class="pg two">${f('Name','name',esc(one.name))}<div><label>Class</label><input data-p="cls" list="clslist" value="${esc(one.cls)}"></div></div>`;
  else h+=`<div class="pg two"><div><label>Class (all)</label><input data-p="cls" list="clslist" value="${esc(common(i=>i.cls))}"></div><div></div></div>`;
  if(its.some(i=>i.kind==='asset')){ const as=its.filter(i=>!isRef(i)); h+=`<div class="pg" style="margin-top:6px">${f(its.every(i=>i.kind==='asset')&&its.every(i=>Math.abs(i.z-zr(i)[0])>1e-6)?'Bottom (m)':'Z0 bottom (m)','z0',common(i=>zr(i)[0].toFixed(2)),0.05)}<div><label>Height</label><input disabled value="${common(i=>(zr(i)[1]-zr(i)[0]).toFixed(2))}"></div><div><label>Top</label><input disabled value="${common(i=>zr(i)[1].toFixed(2))}"></div></div>`;
      if(one&&!follower(one)) h+=`<div class="pg" style="margin-top:6px">${f('X','x',(+one.x).toFixed(3),0.01)}${f('Y','y',(+one.y).toFixed(3),0.01)}${f('Turned °','rot',+(+one.rot).toFixed(2))}</div>`;
      if(one){ const desc=descendants(one.id); h+=`<div class="pg two" style="margin-top:6px"><div><label>Sits on</label><select data-p="parent"><option value="">ground / independent</option>${S.items.filter(p=>['prism','vcyl','asset'].includes(p.kind)&&!p.candidate&&!desc.has(p.id)).map(p=>`<option value="${esc(p.id)}" ${p.id===one.parent?'selected':''}>${esc(p.name||p.id)}</option>`).join('')}</select></div><div></div></div>`} }
  else if(sf.length){ const z0=common(i=>zr(i)[0].toFixed(2)), hh=common(i=>(zr(i)[1]-zr(i)[0]).toFixed(2)), z1=common(i=>zr(i)[1].toFixed(2));
    const shp=common(i=>shapeOf(i)==='run'?'hcyl':shapeOf(i));
    h+=`<div class="pg" style="margin-top:6px">${f('Z0 bottom (m)','z0',z0,0.05)}${f('Height (m)','h',hh,0.05)}${f('Z1 top (m)','z1',z1,0.05)}</div>
      <div class="pg two" style="margin-top:6px"><div><label>Shape</label><select data-p="shape">${shp?'':'<option value="">(mixed)</option>'}${['prism','vcyl','hcyl','sphere'].map(k=>`<option value="${k}" ${k===shp?'selected':''}>${SHAPE_LBL[k]}</option>`).join('')}</select></div>`;
    if(one&&isSurf(one)){ const desc=descendants(one.id), par=S.items.filter(p=>p.kind==='prism'&&!p.candidate&&!desc.has(p.id));
      h+=`<div><label>Sits on</label><select data-p="parent"><option value="">ground / independent</option>${par.map(p=>`<option value="${esc(p.id)}" ${p.id===one.parent?'selected':''}>${esc(p.name||p.id)}</option>`).join('')}</select></div></div>`;
      if(one.parent) h+=`<div class="pg two" style="margin-top:6px"><div><label>Relation</label><select data-p="mode">${(one.kind!=='prism'?['stack']:['stack','raise','hole']).map(m=>`<option value="${m}" ${m===one.mode?'selected':''}>${MODE_LBL[m]} ${esc(one.parent)}</option>`).join('')}</select></div><div></div></div>`;
    } else h+='<div></div></div>';
    if(one&&(one.kind==='vcyl'||one.kind==='sphere')) h+=`<div class="pg" style="margin-top:6px">${f('Centre X','x',(+one.x).toFixed(3),0.01)}${f('Centre Y','y',(+one.y).toFixed(3),0.01)}${f('Radius (m)','r',(+one.r).toFixed(3),0.01)}</div>`;
    if(one&&one.kind==='prism') h+=`<div class="tip">${(one.ctrl||[]).length||one.pts.length} corners${(one.holes||[]).length?' · '+one.holes.length+' opening(s)':''} · ${fpArea(one).toFixed(2)} m² — drag the blue corners in the plan, a round mid-point adds a corner, the round handle above turns it. Right-click a corner or side: delete, exact position, line ↔ arc.</div>`}
  if(one&&isRef(one)) h+=`<div class="pg" style="margin-top:6px">${f('Z (m)','z0',zr(one)[0].toFixed(3))}<div><label>Length</label><input disabled value="${one.kind==='ref'?refLen(one).toFixed(3)+' m':''}"></div><div></div></div><div class="tip">Reference only: snaps work on it, it is not exported and blocks nothing. ${one.kind==='ref'?'<button onclick="cvtOpen()">Convert to…</button>':''}</div>`;
  if(one&&(one.holes||[]).length) h+=`<div class="pa"><button onclick="editCmd('fill')">Close the opening(s)</button></div>`;
  if(pp.length){ const cl=common(i=>(i.kind==='run'&&i.path.length?i.path[0][2]:i.z).toFixed(2)), nps=common(i=>i.nps), od=common(i=>(+i.od).toFixed(4));
    h+=`<div class="pg" style="margin-top:6px"><div><label>Size</label><select data-p="nps">${nps&&NPS[nps]?'':`<option value="">${esc(nps||'(mixed)')}</option>`}${Object.keys(NPS).map(k=>`<option ${k===nps?'selected':''}>${k}</option>`).join('')}</select></div>${f('OD (m)','od',od,0.001)}${f('CL Z (m)','cl',cl,0.01)}</div>`;
    if(pp.some(i=>i.kind==='run')){ const bd=common(i=>i.kind==='run'?(i.bend>0?(i.bend/i.od).toFixed(1):'0'):''); h+=`<div class="pg" style="margin-top:6px">${f('Elbow R (×D)','bendD',bd,0.5,'min="0"')}<div><label>Length</label><input disabled value="${one&&one.kind==='run'?runLen(one).toFixed(2)+' m':''}"></div><div></div></div>`}
    if(one&&one.kind==='run') h+=`<div class="tip">Drag the bend points in the plan, drag a round mid-point to add a bend, double-click a bend to delete it.</div>`}
  h+=`<div class="pa"><label style="display:flex;gap:5px;align-items:center;margin:0 8px 0 0"><input type="checkbox" data-p="include" ${its.every(i=>i.include)?'checked':''}> include</label>
    ${one?`<input type="color" data-p="color" value="${one.color||CLS_COL[one.cls]||'#7048e8'}" title="colour" style="width:30px;padding:0;height:24px">`:''}
    <button onclick="setMode('move')">Move</button><button onclick="setMode('rotate')">Rotate</button><button onclick="dupSel()">Duplicate</button><button onclick="zoomSel()">Zoom</button><button onclick="delSel()">Delete</button></div>`;
  host.innerHTML=h}
$('sp_items').addEventListener('change',e=>{ const t=e.target.closest('[data-p]'); if(!t||!$('props').contains(t)) return; const f=t.dataset.p; const its=selItems(); if(!its.length) return;
  if(f==='shape'){ if(t.value) convertTo(its.map(i=>i.id),t.value); return}
  if(t.dataset.len!==undefined&&(t.value===''||isNaN(+t.value))) return;
  snapshot(); let n=0; for(const it of its) if(setField(it,f,t.type==='checkbox'?t.checked:t.value)) n++; if(!n){ HIST.drop(); return toast('That does not apply to the selected item(s)',true)}
  $('props').dataset.key=''; STRIP_KEY=''; changed()});
function zoomSel(){ const its=selItems(); if(!its.length) return; let x0=1e18,y0=1e18,x1=-1e18,y1=-1e18; for(const it of its) for(const p of it.fp){x0=Math.min(x0,p[0]);x1=Math.max(x1,p[0]);y0=Math.min(y0,p[1]);y1=Math.max(y1,p[1])}
  V.cx=(x0+x1)/2; V.cy=(y0+y1)/2; V.k=Math.min(W()/(x1-x0+4),H()/(y1-y0+4)); if(view==='3d') setView('split'); draw(); if(window.focus3d) focus3d(its)}
"""
